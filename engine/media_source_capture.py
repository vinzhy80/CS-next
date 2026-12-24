"""Authorized direct-media URL acquisition and bounded media preparation.

This module does not bypass platform access controls and does not claim that
prepared frames/audio have been semantically inspected by an AI model. It
retrieves direct public media files using the SSRF-hardened pinned transport
from source_capture, validates them with FFprobe, and prepares timestamped
visual/audio inputs for a multimodal agent.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import socket
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from engine.assets import import_asset
from engine.projects import _project_dir, get_project
from engine.references import get_reference, update_reference
from engine.source_capture import (
    MAX_REDIRECTS, _open_pinned_connection, _parse_public_http_url,
    _validated_pinned_addresses, SourceCaptureError,
)
from engine.workspaces import WorkspaceError, _now

MAX_DIRECT_MEDIA_BYTES = 96 * 1024 * 1024
MAX_VIDEO_DURATION_SECONDS = 600
MAX_SCENE_FRAMES = 8
MAX_TOTAL_FRAMES = 12
MAX_FRAME_EDGE = 768
MAX_AUDIO_BYTES = 4 * 1024 * 1024
FFMPEG_ENV = "CSNEXT_FFMPEG"
FFPROBE_ENV = "CSNEXT_FFPROBE"

_MEDIA_TYPES = {
    "image/jpeg": ("image", ".jpg"),
    "image/png": ("image", ".png"),
    "image/webp": ("image", ".webp"),
    "image/gif": ("image", ".gif"),
    "video/mp4": ("video", ".mp4"),
    "video/webm": ("video", ".webm"),
    "video/quicktime": ("video", ".mov"),
    "audio/mpeg": ("audio", ".mp3"),
    "audio/mp3": ("audio", ".mp3"),
    "audio/wav": ("audio", ".wav"),
    "audio/x-wav": ("audio", ".wav"),
    "audio/ogg": ("audio", ".ogg"),
    "audio/flac": ("audio", ".flac"),
    "audio/x-flac": ("audio", ".flac"),
    "audio/mp4": ("audio", ".m4a"),
    "audio/aac": ("audio", ".aac"),
}

_MAGIC = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"RIFF", "riff"),
    (b"\x1aE\xdf\xa3", "video/webm"),
    (b"OggS", "audio/ogg"),
    (b"fLaC", "audio/flac"),
    (b"ID3", "audio/mpeg"),
)


def _binary(kind: str, default: str) -> str:
    value = os.environ.get(kind, "").strip()
    return value or default


def _sniff(path: Path, declared: str) -> tuple[str, str]:
    with path.open("rb") as stream:
        head = stream.read(64)
    actual = ""
    for magic, media_type in _MAGIC:
        if head.startswith(magic):
            actual = media_type
            break
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        actual = "audio/wav"
    elif head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        actual = "image/webp"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if declared.startswith("video/") or brand in {b"isom", b"iso2", b"mp41", b"mp42", b"avc1", b"qt  ", b"M4V "}:
            actual = "video/mp4"
        elif declared.startswith("audio/") or brand in {b"M4A ", b"M4B "}:
            actual = "audio/mp4"
    if head.startswith(b"\x1aE\xdf\xa3"):
        actual = "video/webm"
    if not actual and declared == "image/webp" and head[0:4] == b"RIFF" and head[8:12] == b"WEBP":
        actual = "image/webp"
    if not actual and len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0:
        actual = "audio/mpeg"
    if actual == "riff" or not actual:
        raise SourceCaptureError("Format media tidak dikenali dari signature file")
    if declared in _MEDIA_TYPES and actual != declared:
        # Containers may be served with a generic or imprecise audio/video MIME.
        if not (declared == "application/octet-stream" or
                declared.startswith("application/") or
                (declared.startswith("audio/") and actual.startswith("audio/")) or
                (declared.startswith("video/") and actual.startswith("video/"))):
            raise SourceCaptureError("MIME sumber tidak cocok dengan signature file")
    if actual not in _MEDIA_TYPES:
        raise SourceCaptureError("Format media belum didukung")
    return actual, _MEDIA_TYPES[actual][1]


def _download_direct(
    url: str, destination: Path, *, timeout: float, max_bytes: int,
    resolver=socket.getaddrinfo, connection_factory=_open_pinned_connection,
) -> dict[str, Any]:
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or not 1 <= max_bytes <= MAX_DIRECT_MEDIA_BYTES:
        raise SourceCaptureError("Batas ukuran media tidak valid")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 30:
        raise SourceCaptureError("Timeout media tidak valid")
    current_url = url
    seen_https = False
    redirects = 0
    conn = None
    started = time.monotonic()
    digest = hashlib.sha256()
    copied = 0
    try:
        while True:
            parsed, host, port = _parse_public_http_url(current_url)
            if parsed.scheme == "https":
                seen_https = True
            elif seen_https:
                raise SourceCaptureError("Pengalihan HTTPS ke HTTP ditolak")
            pinned = _validated_pinned_addresses(host, port, resolver)
            conn = connection_factory(parsed.scheme, host, port, timeout=float(timeout), pinned_addresses=pinned)
            target = parsed.path or "/"
            if parsed.query:
                target += "?" + parsed.query
            conn.request("GET", target, headers={
                "User-Agent": "CS-next-Media/1.0",
                "Accept": ", ".join(sorted(_MEDIA_TYPES)),
                "Accept-Encoding": "identity",
            })
            response = conn.getresponse()
            location = response.headers.get("Location")
            if response.status in {301, 302, 303, 307, 308} and location:
                redirects += 1
                if redirects > MAX_REDIRECTS:
                    raise SourceCaptureError("Batas pengalihan media terlampaui")
                current_url = urljoin(current_url, location)
                response.close()
                conn.close()
                conn = None
                continue
            if response.status < 200 or response.status >= 300:
                raise SourceCaptureError(f"HTTP media gagal: {response.status}")
            content_type = (response.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type not in _MEDIA_TYPES and content_type not in {"application/octet-stream", "binary/octet-stream"}:
                raise SourceCaptureError("URL tidak mengirim file media langsung; halaman/platform ini memerlukan konektor resmi atau unggahan pengguna")
            declared = response.headers.get("Content-Length")
            if declared:
                try:
                    declared_size = int(declared)
                except ValueError as exc:
                    raise SourceCaptureError("Content-Length media tidak valid") from exc
                if declared_size <= 0 or declared_size > max_bytes:
                    raise SourceCaptureError("Ukuran media melampaui batas atau tidak valid")
            flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(destination, flags, 0o600)
            try:
                with os.fdopen(fd, "wb") as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        copied += len(chunk)
                        if copied > max_bytes:
                            raise SourceCaptureError("Ukuran media melampaui batas")
                        digest.update(chunk)
                        output.write(chunk)
                    output.flush()
                    os.fsync(output.fileno())
            except Exception:
                try:
                    destination.unlink()
                except OSError:
                    pass
                raise
            if copied <= 0 or (declared and copied != declared_size):
                raise SourceCaptureError("Ukuran media aktual tidak cocok dengan Content-Length")
            actual_type, _suffix = _sniff(destination, content_type)
            if content_type.startswith(("image/", "video/", "audio/")) and actual_type.split("/", 1)[0] != content_type.split("/", 1)[0]:
                raise SourceCaptureError("Jenis media aktual berbeda dari Content-Type sumber")
            return {
                "requested_url": url, "final_url": current_url,
                "http_status": response.status, "declared_content_type": content_type,
                "content_type": actual_type, "size_bytes": copied,
                "sha256": digest.hexdigest(), "redirects": redirects,
                "captured_at": _now(), "duration_ms": round((time.monotonic() - started) * 1000),
                "capture_state": "captured",
            }
    except SourceCaptureError:
        raise
    except (http.client.HTTPException, TimeoutError, OSError, ValueError) as exc:
        raise SourceCaptureError(f"Gagal mengambil media: {exc}") from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass


def _run(command: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(command, capture_output=True, timeout=timeout,
                                check=False, stdin=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        raise WorkspaceError("FFmpeg/FFprobe belum tersedia di runtime CS-next") from exc
    except subprocess.TimeoutExpired as exc:
        raise WorkspaceError("Pemeriksaan media melewati batas waktu") from exc
    except OSError as exc:
        raise WorkspaceError("Tool pemrosesan media tidak dapat dijalankan") from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace")[-1200:]
        raise WorkspaceError("Pemrosesan media gagal: " + (detail or "proses keluar dengan error"))
    return result


def _probe(path: Path) -> dict[str, Any]:
    result = _run([
        _binary(FFPROBE_ENV, "ffprobe"), "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ], timeout=45)
    try:
        payload = json.loads(result.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise WorkspaceError("Metadata FFprobe bukan JSON valid") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("streams"), list):
        raise WorkspaceError("FFprobe tidak mengembalikan daftar stream")
    return payload


def _safe_duration(probe: dict[str, Any]) -> float:
    fmt = probe.get("format") if isinstance(probe.get("format"), dict) else {}
    candidates: list[float] = []
    try:
        candidates.append(float(fmt.get("duration")))
    except (TypeError, ValueError):
        pass
    streams = probe.get("streams") if isinstance(probe.get("streams"), list) else []
    for stream in streams:
        if not isinstance(stream, dict):
            continue
        try:
            candidates.append(float(stream.get("duration")))
        except (TypeError, ValueError):
            continue
    valid = [value for value in candidates if value > 0]
    duration = max(valid, default=0.0)
    if not 0 < duration <= MAX_VIDEO_DURATION_SECONDS:
        raise WorkspaceError(f"Durasi media harus di atas 0 dan maksimal {MAX_VIDEO_DURATION_SECONDS} detik")
    return duration


def _public_asset(record: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(record, dict):
        return None
    allowed = ("id", "title", "asset_type", "mime_type", "size_bytes", "sha256", "tags", "created_at")
    return {key: record[key] for key in allowed if key in record}

def _import(
    workspace_id: str, project_id: str, path: Path, title: str, asset_type: str,
    *, description: str, tags: list[str],
) -> dict[str, Any]:
    return import_asset(
        workspace_id, project_id, str(path), title,
        asset_type=asset_type, description=description, tags=tags,
    )


def _extract_video(
    workspace_id: str, project_id: str, source_path: Path, source_asset: dict[str, Any],
    probe: dict[str, Any], work_dir: Path, reference_id: str,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None, dict[str, Any]]:
    duration = _safe_duration(probe)
    streams = [item for item in probe["streams"] if isinstance(item, dict)]
    video_streams = [item for item in streams if item.get("codec_type") == "video"]
    audio_streams = [item for item in streams if item.get("codec_type") == "audio"]
    if not video_streams:
        raise WorkspaceError("File video tidak memiliki video stream")
    video = video_streams[0]
    width, height = video.get("width"), video.get("height")
    if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
        raise WorkspaceError("Dimensi video tidak valid")

    frame_dir = work_dir / "frames"
    frame_dir.mkdir(mode=0o700)
    fixed_dir = work_dir / "fixed"
    fixed_dir.mkdir(mode=0o700)
    fixed_times = sorted(set([0.0, duration * 0.25, duration * 0.5, duration * 0.75, max(0.0, duration - 0.25)]))
    frame_specs: list[tuple[float, Path, str]] = []
    for index, timestamp in enumerate(fixed_times):
        frame_path = fixed_dir / f"fixed-{index:02d}.jpg"
        _run([
            _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error",
            "-ss", f"{timestamp:.3f}", "-i", str(source_path),
            "-frames:v", "1", "-vf", f"scale='min({MAX_FRAME_EDGE},iw)':-2",
            "-q:v", "8", str(frame_path),
        ], timeout=45)
        if frame_path.is_file() and frame_path.stat().st_size > 0:
            frame_specs.append((timestamp, frame_path, "fixed_coverage"))

    # Detect every scene-change timestamp without creating an unbounded number of files.
    detect = _run([
        _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "info",
        "-i", str(source_path), "-vf", "select='gt(scene,0.20)',showinfo",
        "-an", "-f", "null", "-",
    ], timeout=180)
    detect_logs = detect.stderr.decode("utf-8", errors="replace")
    scene_times = [float(value) for value in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", detect_logs)]
    unique_scene_times: list[float] = []
    for timestamp in scene_times:
        if all(abs(timestamp - prior) > 0.75 for prior in unique_scene_times):
            unique_scene_times.append(timestamp)
    scene_times = unique_scene_times
    remaining = max(0, MAX_TOTAL_FRAMES - len(frame_specs))
    if len(scene_times) > MAX_SCENE_FRAMES:
        # Keep temporal coverage across the detected changes, but mark it partial.
        picks = [scene_times[round(index * (len(scene_times) - 1) / max(1, MAX_SCENE_FRAMES - 1))]
                 for index in range(MAX_SCENE_FRAMES)]
    else:
        picks = scene_times
    picks = [timestamp for timestamp in picks if all(abs(timestamp - prior[0]) > 0.75 for prior in frame_specs)]
    picks = picks[:min(MAX_SCENE_FRAMES, remaining)]
    for index, timestamp in enumerate(picks):
        frame_path = frame_dir / f"scene-{index:02d}.jpg"
        _run([
            _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error",
            "-ss", f"{timestamp:.3f}", "-i", str(source_path),
            "-frames:v", "1", "-vf", f"scale='min({MAX_FRAME_EDGE},iw)':-2",
            "-q:v", "6", str(frame_path),
        ], timeout=45)
        if frame_path.is_file() and frame_path.stat().st_size > 0:
            frame_specs.append((timestamp, frame_path, "scene_change"))
    frame_specs.sort(key=lambda item: item[0])
    covered_scene_count = sum(
        1 for timestamp in scene_times
        if any(abs(timestamp - frame[0]) <= 0.75 for frame in frame_specs)
    )
    scene_sampling_state = (
        "complete_scene_change_sampling"
        if covered_scene_count == len(scene_times) and len(frame_specs) >= len(fixed_times)
        else "partial_scene_change_sampling"
    )
    if not frame_specs:
        raise WorkspaceError("FFmpeg tidak menghasilkan frame video yang dapat diperiksa")


    frames: list[dict[str, Any]] = []
    for timestamp, frame_path, method in frame_specs[:MAX_TOTAL_FRAMES]:
        asset = _import(
            workspace_id, project_id, frame_path,
            f"Frame referensi {timestamp:.2f}s",
            "image",
            description=f"Frame aktual dari video asset {source_asset['id']}; timestamp sumber {timestamp:.3f}s; metode {method}.",
            tags=["reference-frame", reference_id, f"timestamp-{timestamp:.3f}"],
        )
        frames.append({
            "asset_id": asset["id"], "timestamp_seconds": round(timestamp, 3),
            "sampling_method": method, "width": MAX_FRAME_EDGE,
        })

    audio_asset = None
    audio_status = "no_audio_stream"
    if audio_streams:
        audio_path = work_dir / "audio.mp3"
        _run([
            _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error",
            "-i", str(source_path), "-map", "0:a:0", "-vn", "-ac", "1",
            "-ar", "24000", "-c:a", "libmp3lame", "-b:a", "48k",
            "-t", str(MAX_VIDEO_DURATION_SECONDS), str(audio_path),
        ], timeout=180)
        if not audio_path.is_file() or not 0 < audio_path.stat().st_size <= MAX_AUDIO_BYTES:
            raise WorkspaceError("Audio proxy tidak tersedia atau melampaui batas 4 MB")
        audio_asset = _import(
            workspace_id, project_id, audio_path,
            f"Audio referensi {reference_id[:8]}", "audio",
            description=f"Audio track hasil ekstraksi dari video asset {source_asset['id']}; mono 24 kHz; durasi sumber maksimum {duration:.3f}s.",
            tags=["reference-audio", reference_id],
        )
        audio_status = "extracted"
    coverage = {
        "duration_seconds": round(duration, 3),
        "video_stream": {
            "codec": video.get("codec_name", ""), "width": width, "height": height,
            "frame_rate": video.get("r_frame_rate", ""),
        },
        "audio_stream_count": len(audio_streams),
        "visual": {
            "state": scene_sampling_state,
            "frames": frames,
            "detected_scene_change_count": len(scene_times),
            "covered_scene_change_count": covered_scene_count,
            "sampled_scene_change_count": sum(1 for item in frames if item["sampling_method"] == "scene_change"),
            "scene_change_threshold": 0.20,
            "max_scene_frames": MAX_SCENE_FRAMES,
            "max_total_frames": MAX_TOTAL_FRAMES,
            "notice": "Frames are inspection inputs, not proof that an AI model has visually analyzed them.",
        },
        "audio": {
            "state": audio_status,
            "asset_id": audio_asset["id"] if audio_asset else None,
            "coverage_seconds": round(duration, 3) if audio_asset else 0,
            "notice": "Audio proxy is an inspection input, not proof that an AI model has listened to it.",
        },
    }
    return frames, audio_asset, coverage


def capture_reference_media(
    workspace_id: str, project_id: str, reference_id: str, *,
    timeout: float = 15.0, max_bytes: int = MAX_DIRECT_MEDIA_BYTES,
) -> dict[str, Any]:
    """Download one direct media URL, validate it, and prepare multimodal inputs.

    Social platform pages, login-gated streams, DRM, and non-direct media URLs
    are intentionally not bypassed. They require an authorized connector or
    user upload. The returned state never claims semantic AI inspection.
    """
    get_project(workspace_id, project_id)
    reference = get_reference(workspace_id, project_id, reference_id)
    source_url = reference.get("source_url", "")
    if not source_url:
        raise WorkspaceError("Referensi belum memiliki URL")
    media_root = _project_dir(workspace_id, project_id) / "media"
    if media_root.is_symlink():
        raise WorkspaceError("Direktori Media tidak aman")
    media_root.mkdir(mode=0o700, exist_ok=True)
    if media_root.resolve(strict=True).parent != _project_dir(workspace_id, project_id):
        raise WorkspaceError("Direktori Media tidak aman")
    work_root = media_root / "inspection_tmp"
    if work_root.is_symlink():
        raise WorkspaceError("Direktori sementara media tidak aman")
    work_root.mkdir(mode=0o700, exist_ok=True)
    if work_root.resolve(strict=True).parent != media_root.resolve(strict=True):
        raise WorkspaceError("Direktori sementara media tidak aman")

    try:
        with tempfile.TemporaryDirectory(prefix="url-media-", dir=work_root) as temp_name:
            work_dir = Path(temp_name)
            downloaded = work_dir / "source.bin"
            capture = _download_direct(source_url, downloaded, timeout=timeout, max_bytes=max_bytes)
            actual_type, suffix = _sniff(downloaded, capture["content_type"])
            if downloaded.suffix != suffix:
                renamed = downloaded.with_suffix(suffix)
                os.replace(downloaded, renamed)
                downloaded = renamed
            probe = _probe(downloaded)
            asset_type = _MEDIA_TYPES[actual_type][0]
            source_asset = _import(
                workspace_id, project_id, downloaded,
                reference.get("title") or f"Referensi {asset_type}",
                asset_type,
                description=f"Diakuisisi dari URL referensi {source_url}. MIME aktual {actual_type}. Hak penggunaan belum diverifikasi.",
                tags=["reference-source", reference_id, "rights-unverified"],
            )
            streams = [item for item in probe.get("streams", []) if isinstance(item, dict)]
            frames: list[dict[str, Any]] = []
            audio_asset = None
            if asset_type == "video":
                frames, audio_asset, coverage = _extract_video(
                    workspace_id, project_id, downloaded, source_asset,
                    probe, work_dir, reference_id,
                )
            elif asset_type == "image":
                from engine.media_preparation import prepare_image_preview
                visual = prepare_image_preview(
                    workspace_id, project_id, downloaded, source_asset, work_dir, reference_id,
                )
                coverage = {"visual": visual, "audio": {"state": "not_applicable"}}
            else:
                from engine.media_preparation import prepare_audio_preview
                audio = prepare_audio_preview(
                    workspace_id, project_id, downloaded, source_asset, work_dir, reference_id,
                )
                coverage = {"visual": {"state": "not_applicable"}, "audio": audio}
            inspection = {
                "schema_version": 1, "inspection_id": str(uuid.uuid4()),
                "state": "prepared_for_multimodal_agent",
                "semantic_analysis_state": "not_started",
                "source": capture,
                "source_asset_id": source_asset["id"],
                "source_asset_type": asset_type,
                "source_reference_type": reference.get("source_type", ""),
                "source_asset_sha256": source_asset["sha256"],
                "ffprobe": {
                    "format_name": (probe.get("format") or {}).get("format_name", ""),
                    "duration": (probe.get("format") or {}).get("duration"),
                    "stream_types": [item.get("codec_type") for item in streams],
                },
                "coverage": coverage,
                "rights_state": "unknown",
                "created_at": _now(),
                "limitations": [
                    "Direct media file only; social platform pages and protected streams are not bypassed.",
                    "Acquisition does not grant publication or reuse rights.",
                    "Extracted frames/audio are not semantic AI analysis until a multimodal model consumes them.",
                ],
            }
            previous_analysis = reference.get("analysis") if isinstance(reference.get("analysis"), dict) else {}
            attempts = previous_analysis.get("media_capture_attempts", [])
            if not isinstance(attempts, list):
                attempts = []
            attempts = (attempts + [{
                "state": "captured", "failure_code": None, "error": "",
                "captured_at": _now(), "source_sha256": capture["sha256"],
                "source_asset_id": source_asset["id"],
            }])[-10:]
            saved = update_reference(
                workspace_id, project_id, reference_id,
                analysis={**previous_analysis, "media_inspection": inspection, "media_capture_attempts": attempts},
            )
            return {
                "reference": saved,
                "inspection": inspection,
                "source_asset": _public_asset(source_asset),
                "frame_assets": frames,
                "audio_asset": _public_asset(audio_asset),
                "semantic_analysis_state": "not_started",
            }
    except (SourceCaptureError, WorkspaceError) as exc:
        message = str(exc)[:500]
        lower = message.casefold()
        if "http media gagal: 401" in lower or "http media gagal: 403" in lower:
            failure_code = "ACCESS_RESTRICTED"
        elif "host/ip yang tidak diizinkan" in lower or "pengalihan https ke http" in lower:
            failure_code = "ACCESS_BLOCKED"
        elif "http media gagal: 404" in lower:
            failure_code = "SOURCE_UNAVAILABLE"
        elif "file media langsung" in lower:
            failure_code = "NOT_DIRECT_MEDIA_URL"
        elif "url media tidak valid" in lower or "url sumber tidak valid" in lower:
            failure_code = "URL_INVALID"
        elif "format media" in lower or "mime sumber" in lower:
            failure_code = "UNSUPPORTED_MEDIA_FORMAT"
        elif "melampaui batas" in lower or "batas ukuran" in lower:
            failure_code = "SIZE_LIMIT"
        elif "ffmpeg" in lower or "ffprobe" in lower or "pemrosesan media" in lower:
            failure_code = "MEDIA_PROCESSING_FAILED"
        else:
            failure_code = "MEDIA_CAPTURE_FAILED"
        try:
            latest = get_reference(workspace_id, project_id, reference_id)
            previous = latest.get("analysis") if isinstance(latest.get("analysis"), dict) else {}
            prior_inspection = previous.get("media_inspection")
            if isinstance(prior_inspection, dict):
                prior_source = prior_inspection.get("source")
                prior_url = prior_source.get("requested_url") if isinstance(prior_source, dict) else None
                if prior_url != source_url:
                    # Missing provenance is not evidence that the old inspection
                    # belongs to the current URL. Preserve it, but fail closed.
                    stale_reason = (
                        "The reference URL changed and the latest media capture failed."
                        if prior_url else
                        "The previous inspection has no source URL provenance; its match to the current URL cannot be verified."
                    )
                    previous = {
                        **previous,
                        "media_inspection": {
                            **prior_inspection,
                            "state": "stale_source",
                            "stale_reason": stale_reason,
                            "stale_at": _now(),
                        },
                    }
            attempts = previous.get("media_capture_attempts", [])
            if not isinstance(attempts, list):
                attempts = []
            attempts = (attempts + [{
                "state": "failed", "failure_code": failure_code, "error": message,
                "attempted_at": _now(), "source_url": source_url,
            }])[-10:]
            update_reference(
                workspace_id, project_id, reference_id,
                analysis={**previous, "media_capture_attempts": attempts},
            )
        except Exception:
            # Preserve the original acquisition/processing error if recording also fails.
            pass
        raise
