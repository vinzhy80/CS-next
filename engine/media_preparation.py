"""Decode actual image/audio source files into bounded multimodal inspection inputs."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from engine.media_source_capture import (
    MAX_AUDIO_BYTES, MAX_FRAME_EDGE, MAX_VIDEO_DURATION_SECONDS,
    _binary, _import, _probe, _run, _safe_duration,
)
from engine.workspaces import WorkspaceError


def prepare_image_preview(workspace_id: str, project_id: str, source_path: Path,
                          source_asset: dict[str, Any], work_dir: Path,
                          reference_id: str) -> dict[str, Any]:
    """Decode the original image pixels into a bounded JPEG inspection asset."""
    preview_path = work_dir / "image-preview.jpg"
    _run([
        _binary("CSNEXT_FFMPEG", "ffmpeg"), "-hide_banner", "-loglevel", "error",
        "-i", str(source_path), "-frames:v", "1",
        "-vf", f"scale='min({MAX_FRAME_EDGE},iw)':-2", "-q:v", "8",
        str(preview_path),
    ], timeout=45)
    if not preview_path.is_file() or not 0 < preview_path.stat().st_size <= 350 * 1024:
        raise WorkspaceError("Preview gambar aktual tidak berhasil dibuat")
    asset = _import(
        workspace_id, project_id, preview_path,
        f"Preview visual referensi {reference_id[:8]}", "image",
        description=f"Preview hasil decode dari gambar asset {source_asset['id']}; bukan thumbnail dari metadata halaman.",
        tags=["reference-image-preview", reference_id],
    )
    probe = _probe(preview_path)
    streams = [item for item in probe["streams"] if isinstance(item, dict) and item.get("codec_type") == "video"]
    stream = streams[0] if streams else {}
    return {
        "state": "image_pixels_decoded", "asset_id": source_asset["id"],
        "preview_asset_id": asset["id"], "width": stream.get("width"),
        "height": stream.get("height"),
        "notice": "Preview berasal dari decode file gambar aktual; AI visual analysis belum dijalankan.",
    }


def prepare_audio_preview(workspace_id: str, project_id: str, source_path: Path,
                          source_asset: dict[str, Any], work_dir: Path,
                          reference_id: str) -> dict[str, Any]:
    """Decode the audio signal and produce a bounded mono 24 kHz MP3 proxy."""
    probe = _probe(source_path)
    duration = _safe_duration(probe)
    streams = [item for item in probe["streams"] if isinstance(item, dict) and item.get("codec_type") == "audio"]
    if not streams:
        raise WorkspaceError("File audio tidak memiliki audio stream")
    proxy_path = work_dir / "audio-preview.mp3"
    _run([
        _binary("CSNEXT_FFMPEG", "ffmpeg"), "-hide_banner", "-loglevel", "error",
        "-i", str(source_path), "-map", "0:a:0", "-vn", "-ac", "1",
        "-ar", "24000", "-c:a", "libmp3lame", "-b:a", "48k",
        "-t", str(MAX_VIDEO_DURATION_SECONDS), str(proxy_path),
    ], timeout=180)
    if not proxy_path.is_file() or not 0 < proxy_path.stat().st_size <= MAX_AUDIO_BYTES:
        raise WorkspaceError("Audio proxy tidak tersedia atau melampaui batas 4 MB")
    asset = _import(
        workspace_id, project_id, proxy_path,
        f"Audio preview referensi {reference_id[:8]}", "audio",
        description=f"Audio proxy dari audio asset {source_asset['id']}; mono 24 kHz; durasi {duration:.3f}s.",
        tags=["reference-audio-preview", reference_id],
    )
    return {
        "state": "audio_signal_prepared", "asset_id": source_asset["id"],
        "preview_asset_id": asset["id"], "coverage_seconds": round(duration, 3),
        "notice": "Proxy berasal dari audio signal aktual; AI audio analysis belum dijalankan.",
    }
