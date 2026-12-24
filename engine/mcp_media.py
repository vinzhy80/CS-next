"""Build MCP multimodal content blocks from persisted, validated media assets."""
from __future__ import annotations

import base64
import json
from typing import Any

from engine.assets import open_asset_stream
from engine.references import get_reference
from engine.workspaces import WorkspaceError

MAX_IMAGE_BLOCK_BYTES = 350 * 1024
MAX_AUDIO_BLOCK_BYTES = 4 * 1024 * 1024


def reference_media_content(workspace_id: str, project_id: str, reference_id: str) -> list[dict[str, Any]]:
    reference = get_reference(workspace_id, project_id, reference_id)
    analysis = reference.get("analysis") if isinstance(reference.get("analysis"), dict) else {}
    inspection = analysis.get("media_inspection") if isinstance(analysis.get("media_inspection"), dict) else None
    if not inspection or inspection.get("state") != "prepared_for_multimodal_agent":
        raise WorkspaceError("Referensi belum memiliki media inspection siap. Jalankan reference.capture_media terlebih dahulu.")
    coverage = inspection.get("coverage") if isinstance(inspection.get("coverage"), dict) else {}
    visual = coverage.get("visual") if isinstance(coverage.get("visual"), dict) else {}
    audio = coverage.get("audio") if isinstance(coverage.get("audio"), dict) else {}
    image_items: list[dict[str, Any]] = []
    preview_id = visual.get("preview_asset_id")
    if isinstance(preview_id, str):
        image_items.append({"asset_id": preview_id, "timestamp_seconds": None, "kind": "decoded_image"})
    frames = visual.get("frames") if isinstance(visual.get("frames"), list) else []
    for frame in frames:
        if isinstance(frame, dict) and isinstance(frame.get("asset_id"), str):
            image_items.append({
                "asset_id": frame["asset_id"],
                "timestamp_seconds": frame.get("timestamp_seconds"),
                "kind": frame.get("sampling_method", "video_frame"),
            })

    blocks: list[dict[str, Any]] = [{
        "type": "text",
        "text": json.dumps({
            "reference_id": reference["id"],
            "source_url": reference.get("source_url", ""),
            "source_type": reference.get("source_type", ""),
            "inspection_state": inspection.get("state"),
            "semantic_analysis_state": inspection.get("semantic_analysis_state"),
            "duration_seconds": coverage.get("duration_seconds"),
            "visual_frame_manifest": image_items,
            "audio_manifest": {
                "state": audio.get("state"),
                "coverage_seconds": audio.get("coverage_seconds"),
                "asset_id": audio.get("asset_id") or audio.get("preview_asset_id"),
            },
            "rights_state": inspection.get("rights_state", "unknown"),
            "instruction": (
                "Inspect every attached image/audio block. Use original-media timestamps. "
                "Do not infer unseen scenes between sampled frames. Separate direct observations, "
                "interpretations, and unknowns. Extraction does not mean semantic analysis has already happened."
            ),
        }, ensure_ascii=False),
    }]

    for item in image_items:
        stream, asset = open_asset_stream(workspace_id, project_id, item["asset_id"])
        try:
            payload = stream.read(MAX_IMAGE_BLOCK_BYTES + 1)
        finally:
            stream.close()
        if len(payload) > MAX_IMAGE_BLOCK_BYTES:
            blocks.append({"type": "text", "text": f"Image asset {item['asset_id']} omitted: exceeds bounded 350 KiB inspection payload."})
            continue
        mime = asset.get("mime_type", "")
        if mime not in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
            blocks.append({"type": "text", "text": f"Image asset {item['asset_id']} omitted: unsupported MIME {mime}."})
            continue
        blocks.append({
            "type": "text",
            "text": f"Visual evidence: {item['kind']}; original timestamp={item['timestamp_seconds']} seconds; asset_id={item['asset_id']}.",
        })
        blocks.append({
            "type": "image", "data": base64.b64encode(payload).decode("ascii"),
            "mimeType": mime,
        })

    audio_id = audio.get("asset_id") or audio.get("preview_asset_id")
    if isinstance(audio_id, str) and audio_id:
        stream, asset = open_asset_stream(workspace_id, project_id, audio_id)
        try:
            payload = stream.read(MAX_AUDIO_BLOCK_BYTES + 1)
        finally:
            stream.close()
        mime = asset.get("mime_type", "")
        if len(payload) <= MAX_AUDIO_BLOCK_BYTES and mime in {"audio/mpeg", "audio/wav", "audio/ogg", "audio/mp4"}:
            blocks.append({
                "type": "text",
                "text": f"Audio evidence: actual extracted audio proxy; coverage={audio.get('coverage_seconds')} seconds; asset_id={audio_id}.",
            })
            blocks.append({
                "type": "audio", "data": base64.b64encode(payload).decode("ascii"),
                "mimeType": mime,
            })
        else:
            blocks.append({"type": "text", "text": "Audio payload omitted: it exceeds the 4 MiB bounded payload or has an unsupported MIME type."})
    return blocks
