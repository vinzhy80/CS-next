"""Build MCP multimodal content blocks from persisted, validated media assets."""
from __future__ import annotations

import base64
import hashlib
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
    source_type = str(reference.get("source_type", "")).casefold()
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

    delivered_visual: list[str] = []
    omitted_visual: list[dict[str, str]] = []
    if source_type in {"video", "image"} and not image_items:
        omitted_visual.append({"asset_id": "", "reason": "visual reference has no image/frame payload available"})
    delivered_audio: list[str] = []
    omitted_audio: list[dict[str, str]] = []
    blocks: list[dict[str, Any]] = [{
        "type": "text",
        "text": json.dumps({
            "reference_id": reference["id"],
            "source_url": reference.get("source_url", ""),
            "inspection_fingerprint": hashlib.sha256(
                json.dumps(inspection, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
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
            "payload_delivery": {},
            "rights_state": inspection.get("rights_state", "unknown"),
            "analysis_contract": {
                "required_sections": [
                    "coverage_and_limitations",
                    "visual_observations",
                    "audio_observations",
                    "timeline_and_av_relationship",
                    "editing_and_pacing",
                    "story_structure_and_delivery",
                    "interpretations_with_evidence",
                    "unknowns_and_confidence",
                    "transferable_techniques",
                ],
                "evidence_rules": [
                    "Attach original-media timestamps to every time-specific observation.",
                    "Label each statement as observation, interpretation, or unknown.",
                    "Never infer unseen scenes between sampled frames.",
                    "Do not claim speech, music, ambience, or sound effects unless actually audible in the supplied audio.",
                    "Compare audio and visual events only where their timestamps overlap; state when synchronization cannot be established.",
                    "State the actual visual and audio coverage and disclose missing or omitted payloads.",
                    "Treat transcripts and metadata as supplementary, not substitutes for inspecting supplied media.",
                ],
                "confidence": "Use high, medium, or low with a short evidence-based reason; do not invent precision.",
            },
            "instruction": (
                "Perform semantic inspection of every attached image/audio block now, not merely extraction or a text summary. "
                "Return the analysis_contract sections in order. Describe visual composition, subjects, actions, objects, "
                "setting, on-screen text, shot changes, transitions, pacing, and audible speech/music/ambience/SFX only "
                "to the extent directly supported by supplied media. Preserve original timestamps. Separate observation "
                "from interpretation and unknowns. Do not infer unseen scenes or claim a modality was inspected when "
                "its payload is absent. Extraction does not mean semantic analysis has already happened."
            ),
        }, ensure_ascii=False),
    }]

    for item in image_items:
        try:
            stream, asset = open_asset_stream(workspace_id, project_id, item["asset_id"])
            try:
                payload = stream.read(MAX_IMAGE_BLOCK_BYTES + 1)
            finally:
                stream.close()
        except (WorkspaceError, OSError):
            reason = "asset unavailable or failed integrity validation"
            omitted_visual.append({"asset_id": item["asset_id"], "reason": reason})
            blocks.append({"type": "text", "text": f"Image asset {item['asset_id']} omitted: {reason}."})
            continue
        if not payload or len(payload) > MAX_IMAGE_BLOCK_BYTES:
            reason = "empty image payload" if not payload else "exceeds bounded 350 KiB inspection payload"
            omitted_visual.append({"asset_id": item["asset_id"], "reason": reason})
            blocks.append({"type": "text", "text": f"Image asset {item['asset_id']} omitted: {reason}."})
            continue
        mime = asset.get("mime_type", "")
        if mime not in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
            reason = f"unsupported MIME {mime}"
            omitted_visual.append({"asset_id": item["asset_id"], "reason": reason})
            blocks.append({"type": "text", "text": f"Image asset {item['asset_id']} omitted: {reason}."})
            continue
        blocks.append({
            "type": "text",
            "text": f"Visual evidence: {item['kind']}; original timestamp={item['timestamp_seconds']} seconds; asset_id={item['asset_id']}.",
        })
        blocks.append({
            "type": "image", "data": base64.b64encode(payload).decode("ascii"),
            "mimeType": mime,
        })
        delivered_visual.append(item["asset_id"])

    audio_id = audio.get("asset_id") or audio.get("preview_asset_id")
    audio_state = str(audio.get("state", "")).strip().casefold()
    if isinstance(audio_id, str) and audio_id:
        try:
            stream, asset = open_asset_stream(workspace_id, project_id, audio_id)
            try:
                payload = stream.read(MAX_AUDIO_BLOCK_BYTES + 1)
            finally:
                stream.close()
        except (WorkspaceError, OSError):
            reason = "asset unavailable or failed integrity validation"
            omitted_audio.append({"asset_id": audio_id, "reason": reason})
            blocks.append({"type": "text", "text": f"Audio payload omitted: {reason}."})
        else:
            mime = asset.get("mime_type", "")
            normalized_mime = "audio/wav" if mime == "audio/x-wav" else mime
            if payload and len(payload) <= MAX_AUDIO_BLOCK_BYTES and normalized_mime in {"audio/mpeg", "audio/wav", "audio/ogg", "audio/mp4"}:
                blocks.append({
                    "type": "text",
                    "text": f"Audio evidence: actual extracted audio proxy; coverage={audio.get('coverage_seconds')} seconds; asset_id={audio_id}.",
                })
                blocks.append({
                    "type": "audio", "data": base64.b64encode(payload).decode("ascii"),
                    "mimeType": normalized_mime,
                })
                delivered_audio.append(audio_id)
            else:
                reason = "empty audio payload" if not payload else ("exceeds bounded 4 MiB inspection payload" if len(payload) > MAX_AUDIO_BLOCK_BYTES else f"unsupported MIME {mime}")
                omitted_audio.append({"asset_id": audio_id, "reason": reason})
                blocks.append({"type": "text", "text": f"Audio payload omitted: {reason}."})
    elif audio_state in {"extracted", "complete", "completed"}:
        omitted_audio.append({"asset_id": "", "reason": "coverage reports extracted audio but no audio asset is available"})
        blocks.append({"type": "text", "text": "Audio payload omitted: coverage reports extracted audio but no audio asset is available."})
    elif source_type == "video" and audio_state != "no_audio_stream":
        omitted_audio.append({"asset_id": "", "reason": "video audio coverage must explicitly report extracted audio or no_audio_stream"})
        blocks.append({"type": "text", "text": "Audio payload omitted: video audio coverage is missing or unrecognized."})
    elif source_type == "audio" and audio_state not in {"extracted", "complete", "completed"}:
        omitted_audio.append({"asset_id": "", "reason": "audio reference has no extracted audio asset"})
        blocks.append({"type": "text", "text": "Audio payload omitted: audio reference has no extracted audio asset."})

    payload_delivery = {
        "visual": {
            "state": "partial" if omitted_visual else ("delivered" if delivered_visual else "not_applicable"),
            "expected_assets": len(image_items) if image_items else (1 if source_type in {"video", "image"} else 0),
            "delivered_assets": len(delivered_visual),
            "omitted": omitted_visual,
        },
        "audio": {
            "state": "partial" if omitted_audio else ("delivered" if delivered_audio else "not_applicable"),
            "expected_assets": 1 if (isinstance(audio_id, str) and audio_id) or omitted_audio else 0,
            "delivered_assets": len(delivered_audio),
            "omitted": omitted_audio,
        },
    }
    payload_delivery["overall_state"] = "partial" if omitted_visual or omitted_audio else "complete"
    manifest = json.loads(blocks[0]["text"])
    manifest["payload_delivery"] = payload_delivery
    blocks[0]["text"] = json.dumps(manifest, ensure_ascii=False)
    return blocks
