"""Bounded media rendering and QC for project media assets.

Rendering shells out to FFmpeg/FFprobe with a fixed allowlist of operations.
Rendered output is imported as a new project Media Asset and the QC result is
recorded with the input/output checksums. Nothing is rendered silently: a
missing FFmpeg binary or a failed QC check is reported as a domain error.
"""
from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any, Iterator

from engine.assets import get_asset, import_asset, open_asset_stream
from engine.projects import _project_dir, get_project
from engine.workspaces import WorkspaceError, _now

RENDER_OPERATIONS = ("image_scale", "image_crop", "video_trim", "video_speed", "video_crop")
NONVIDEO_DELIVERABLES = ("image", "carousel", "document")
SUPPORTED_TIMELINE_DELIVERABLES = frozenset({"video", "audio", *NONVIDEO_DELIVERABLES})
TIMELINE_RENDER_KIND = "csnext_timeline_render"
MAX_TIMELINE_CLIPS = 100
MAX_DIMENSION = 4096
MIN_DIMENSION = 16
MAX_DURATION_SECONDS = 3600.0
PREVIEW_DEFAULT_DURATION_MS = 5_000
PREVIEW_MAX_DURATION_MS = 15_000
PREVIEW_MIN_DURATION_MS = 500
PREVIEW_MAX_DIMENSION = 640
RENDER_TIMEOUT_SECONDS = 300
BACKGROUND_PATTERN = re.compile(r"^(?:[a-z]{3,12}|#[0-9a-fA-F]{6})$")
COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")
FFMPEG_ENV = "CSNEXT_FFMPEG"
FFPROBE_ENV = "CSNEXT_FFPROBE"
AUDIO_PEAK_CEILING_DBFS = -0.1
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def _binary(env_name: str, default: str) -> str:
    value = os.environ.get(env_name, "").strip()
    return value or default


def _render_root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "renders"
    if root.is_symlink():
        raise WorkspaceError("Direktori render tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi render tidak aman")
    return root.resolve(strict=True)


def _render_id(value: Any) -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value, re.I
    ):
        raise WorkspaceError("ID render tidak valid")
    return value.lower()


def _int_option(options: dict[str, Any], key: str, *, required: bool = False) -> int | None:
    value = options.get(key)
    if value is None:
        if required:
            raise WorkspaceError(f"Opsi {key} wajib diisi")
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise WorkspaceError(f"Opsi {key} harus berupa bilangan bulat")
    if value < MIN_DIMENSION or value > MAX_DIMENSION:
        raise WorkspaceError(f"Opsi {key} harus di antara {MIN_DIMENSION} dan {MAX_DIMENSION}")
    return value


def _coordinate_option(options: dict[str, Any], key: str) -> int:
    value = options.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value > MAX_DIMENSION:
        raise WorkspaceError(f"Opsi {key} harus berupa koordinat bulat non-negatif")
    return value


def _float_option(
    options: dict[str, Any], key: str, *, minimum: float, maximum: float, required: bool = False,
) -> float | None:
    value = options.get(key)
    if value is None:
        if required:
            raise WorkspaceError(f"Opsi {key} wajib diisi")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WorkspaceError(f"Opsi {key} harus berupa angka")
    number = float(value)
    if number != number or number < minimum or number > maximum:
        raise WorkspaceError(f"Opsi {key} harus di antara {minimum} dan {maximum}")
    return number


def _normalize_options(operation: str, options: Any) -> dict[str, Any]:
    if options is None:
        options = {}
    if not isinstance(options, dict):
        raise WorkspaceError("Opsi render harus berupa objek")
    if operation == "image_scale":
        if set(options) - {"width", "height"}:
            raise WorkspaceError("Opsi image_scale hanya menerima width dan height")
        width = _int_option(options, "width")
        height = _int_option(options, "height")
        if width is None and height is None:
            raise WorkspaceError("image_scale membutuhkan width atau height")
        return {"width": width, "height": height}
    if operation in {"image_crop", "video_crop"}:
        if set(options) != {"x", "y", "width", "height"}:
            raise WorkspaceError(f"Opsi {operation} wajib berisi x, y, width, dan height")
        x = _coordinate_option(options, "x")
        y = _coordinate_option(options, "y")
        width = _int_option(options, "width", required=True)
        height = _int_option(options, "height", required=True)
        return {"x": x, "y": y, "width": width, "height": height}
    if operation == "video_trim":
        if set(options) - {"start_seconds", "duration_seconds", "width", "height"}:
            raise WorkspaceError("Opsi video_trim tidak dikenal")
        start = _float_option(options, "start_seconds", minimum=0.0, maximum=MAX_DURATION_SECONDS)
        duration = _float_option(
            options, "duration_seconds", minimum=0.1, maximum=MAX_DURATION_SECONDS, required=True
        )
        width = _int_option(options, "width")
        height = _int_option(options, "height")
        return {
            "start_seconds": start or 0.0,
            "duration_seconds": duration,
            "width": width,
            "height": height,
        }
    if operation == "video_speed":
        if set(options) - {"speed_factor", "width", "height"}:
            raise WorkspaceError("Opsi video_speed hanya menerima speed_factor, width, dan height")
        speed = _float_option(options, "speed_factor", minimum=0.5, maximum=2.0, required=True)
        width = _int_option(options, "width")
        height = _int_option(options, "height")
        return {"speed_factor": speed, "width": width, "height": height}
    raise WorkspaceError(f"Operasi render harus salah satu dari: {', '.join(RENDER_OPERATIONS)}")


def _scale_filter(width: int | None, height: int | None) -> str | None:
    if width is not None and height is not None:
        return f"scale={width}:{height}:force_original_aspect_ratio=decrease"
    if width is not None:
        return f"scale={width}:-2"
    if height is not None:
        return f"scale=-2:{height}"
    return None


class RenderCancelled(WorkspaceError):
    """Raised when a render job is cancelled before an output is imported."""


_RENDER_CANCEL: contextvars.ContextVar[threading.Event | None] = contextvars.ContextVar(
    "csnext_render_cancel", default=None,
)


@contextlib.contextmanager
def render_cancel_scope(cancel_event: threading.Event) -> Iterator[None]:
    """Bind one cancellation event to every FFmpeg/FFprobe call in this context."""
    token = _RENDER_CANCEL.set(cancel_event)
    try:
        yield
    finally:
        _RENDER_CANCEL.reset(token)


def _run(command: list[str], *, timeout: int) -> subprocess.CompletedProcess:
    cancel = _RENDER_CANCEL.get()
    if cancel is not None and cancel.is_set():
        raise RenderCancelled("Render dibatalkan")
    try:
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
        )
    except FileNotFoundError as exc:
        raise WorkspaceError("FFmpeg/FFprobe tidak tersedia untuk rendering media") from exc
    except OSError as exc:
        raise WorkspaceError("Proses render media tidak dapat dijalankan") from exc
    deadline = time.monotonic() + max(0.1, float(timeout))
    try:
        while True:
            if cancel is not None and cancel.is_set():
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
                raise RenderCancelled("Render dibatalkan")
            try:
                stdout, stderr = process.communicate(timeout=0.05)
                return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
            except subprocess.TimeoutExpired:
                if time.monotonic() >= deadline:
                    process.kill()
                    process.communicate()
                    raise WorkspaceError("Proses render media melewati batas waktu")
    finally:
        if process.poll() is None:
            process.kill()
            try:
                process.communicate(timeout=1)
            except Exception:
                pass


def _probe(path: Path) -> dict[str, Any]:
    result = _run(
        [
            _binary(FFPROBE_ENV, "ffprobe"), "-v", "error", "-print_format", "json",
            "-show_format", "-show_streams", str(path),
        ],
        timeout=60,
    )
    if result.returncode != 0:
        raise WorkspaceError("FFprobe gagal membaca hasil render")
    try:
        payload = json.loads(result.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise WorkspaceError("Keluaran FFprobe tidak valid") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("streams"), list):
        raise WorkspaceError("Keluaran FFprobe tidak memuat stream media")
    return payload


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _evaluate_qc(
    path: Path, operation: str, options: dict[str, Any], probe: dict[str, Any],
) -> dict[str, Any]:
    size = path.stat().st_size
    if size <= 0:
        raise WorkspaceError("QC media gagal: file hasil render kosong")
    streams = [item for item in probe.get("streams", []) if isinstance(item, dict)]
    video_streams = [item for item in streams if item.get("codec_type") == "video"]
    if not video_streams:
        raise WorkspaceError("QC media gagal: hasil render tidak memuat stream gambar/video")
    stream = video_streams[0]
    width = stream.get("width")
    height = stream.get("height")
    if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
        raise WorkspaceError("QC media gagal: dimensi hasil render tidak valid")
    requested_width = options.get("width")
    requested_height = options.get("height")
    if operation in {"image_crop", "video_crop"} and (width != requested_width or height != requested_height):
        raise WorkspaceError("QC media gagal: dimensi hasil crop tidak sesuai permintaan")
    if requested_width is not None and width > requested_width:
        raise WorkspaceError("QC media gagal: lebar hasil render melebihi batas")
    if requested_height is not None and height > requested_height:
        raise WorkspaceError("QC media gagal: tinggi hasil render melebihi batas")
    fmt = probe.get("format") if isinstance(probe.get("format"), dict) else {}
    duration = None
    raw_duration = fmt.get("duration")
    if isinstance(raw_duration, str):
        try:
            duration = float(raw_duration)
        except ValueError:
            duration = None
    if operation in {"video_trim", "video_speed", "video_crop"}:
        if duration is None or duration <= 0:
            raise WorkspaceError("QC media gagal: durasi video hasil render tidak valid")
        if operation in {"video_trim", "video_crop"}:
            expected = float(options["duration_seconds"]) if operation == "video_trim" else float(options["source_duration_seconds"])
            tolerance = max(0.75, expected * 0.05)
        else:
            expected = float(options["source_duration_seconds"]) / float(options["speed_factor"])
            tolerance = max(1.0, expected * 0.08)
        if abs(duration - expected) > tolerance:
            raise WorkspaceError("QC media gagal: durasi hasil render tidak sesuai permintaan")
    return {
        "passed": True,
        "size_bytes": size,
        "sha256": _sha256_file(path),
        "width": width,
        "height": height,
        "duration_seconds": duration,
        "video_codec": stream.get("codec_name", ""),
        "format_name": fmt.get("format_name", ""),
        "stream_count": len(streams),
    }


def _validate_crop_bounds(probe: dict[str, Any], options: dict[str, Any]) -> None:
    streams = [item for item in probe.get("streams", []) if isinstance(item, dict)]
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    if video is None:
        raise WorkspaceError("Sumber crop tidak memiliki stream gambar/video")
    source_width, source_height = video.get("width"), video.get("height")
    if (
        not isinstance(source_width, int) or not isinstance(source_height, int)
        or options["x"] + options["width"] > source_width
        or options["y"] + options["height"] > source_height
    ):
        raise WorkspaceError("Area crop berada di luar batas dimensi sumber")


def render_media(
    workspace_id: str, project_id: str, asset_id: Any, *, operation: Any, options: Any = None,
) -> dict[str, Any]:
    if operation not in RENDER_OPERATIONS:
        raise WorkspaceError(f"Operasi render harus salah satu dari: {', '.join(RENDER_OPERATIONS)}")
    normalized = _normalize_options(operation, options)
    asset = get_asset(workspace_id, project_id, asset_id, verify_file=True)
    asset_type = asset.get("asset_type")
    if operation in {"image_scale", "image_crop"} and asset_type != "image":
        raise WorkspaceError(f"{operation} membutuhkan Media Asset bertipe image")
    if operation in {"video_trim", "video_speed", "video_crop"} and asset_type != "video":
        raise WorkspaceError(f"{operation} membutuhkan Media Asset bertipe video")

    root = _render_root(workspace_id, project_id, create=True)
    render_id = str(uuid.uuid4())
    with tempfile.TemporaryDirectory(prefix="csnext-render-") as tmp:
        tmp_dir = Path(tmp)
        source_stream, _ = open_asset_stream(workspace_id, project_id, asset["id"])
        input_name = asset.get("file_name", "input")
        suffix = Path(str(input_name)).suffix.lower()
        input_path = tmp_dir / f"input{suffix if suffix and len(suffix) <= 12 else '.bin'}"
        digest = hashlib.sha256()
        with source_stream, open(input_path, "wb") as output:
            for chunk in iter(lambda: source_stream.read(1024 * 1024), b""):
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != asset.get("sha256"):
            raise WorkspaceError("Checksum Media Asset input tidak cocok sebelum render")
        if operation in {"image_scale", "image_crop"}:
            if operation == "image_crop":
                _validate_crop_bounds(_probe(input_path), normalized)
            out_suffix = suffix if suffix in IMAGE_SUFFIXES else ".png"
            output_path = tmp_dir / f"output{out_suffix}"
            video_filter = (
                f"crop={normalized['width']}:{normalized['height']}:{normalized['x']}:{normalized['y']}"
                if operation == "image_crop"
                else _scale_filter(normalized["width"], normalized["height"])
            )
            command = [
                _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-i", str(input_path), "-vf", video_filter, "-frames:v", "1", str(output_path),
            ]
        elif operation == "video_trim":
            output_path = tmp_dir / "output.mp4"
            command = [
                _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-ss", f"{normalized['start_seconds']}", "-i", str(input_path),
                "-t", f"{normalized['duration_seconds']}",
            ]
            scale = _scale_filter(normalized["width"], normalized["height"])
            if scale:
                command.extend(["-vf", scale])
            command.extend(["-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-movflags", "+faststart", str(output_path)])
        elif operation == "video_crop":
            input_probe = _probe(input_path)
            input_format = input_probe.get("format") if isinstance(input_probe.get("format"), dict) else {}
            try:
                source_duration = float(input_format.get("duration"))
            except (TypeError, ValueError):
                source_duration = 0.0
            if not 0 < source_duration <= MAX_DURATION_SECONDS:
                raise WorkspaceError("Durasi sumber video tidak valid atau melebihi batas render")
            normalized["source_duration_seconds"] = source_duration
            _validate_crop_bounds(input_probe, normalized)
            output_path = tmp_dir / "output.mp4"
            video_filter = f"crop={normalized['width']}:{normalized['height']}:{normalized['x']}:{normalized['y']}"
            command = [
                _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-i", str(input_path), "-vf", video_filter,
                "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac",
                "-movflags", "+faststart", str(output_path),
            ]
        else:
            input_probe = _probe(input_path)
            input_format = input_probe.get("format") if isinstance(input_probe.get("format"), dict) else {}
            try:
                source_duration = float(input_format.get("duration"))
            except (TypeError, ValueError):
                source_duration = 0.0
            if not 0 < source_duration <= MAX_DURATION_SECONDS:
                raise WorkspaceError("Durasi sumber video tidak valid atau melebihi batas render")
            normalized["source_duration_seconds"] = source_duration
            input_streams = [item for item in input_probe.get("streams", []) if isinstance(item, dict)]
            has_audio = any(item.get("codec_type") == "audio" for item in input_streams)
            speed = float(normalized["speed_factor"])
            output_path = tmp_dir / "output.mp4"
            command = [
                _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-i", str(input_path),
            ]
            scale = _scale_filter(normalized["width"], normalized["height"])
            video_filter = f"setpts=PTS/{speed}"
            if scale:
                video_filter += f",{scale}"
            if has_audio:
                tempo_parts = []
                remaining = speed
                while remaining < 0.5:
                    tempo_parts.append("atempo=0.5")
                    remaining /= 0.5
                while remaining > 2.0:
                    tempo_parts.append("atempo=2.0")
                    remaining /= 2.0
                tempo_parts.append(f"atempo={remaining:.8g}")
                command.extend([
                    "-filter_complex", f"[0:v]{video_filter}[v];[0:a]{','.join(tempo_parts)}[a]",
                    "-map", "[v]", "-map", "[a]",
                ])
            else:
                command.extend(["-vf", video_filter, "-an"])
            command.extend([
                "-c:v", "libx264", "-preset", "veryfast",
                "-c:a", "aac", "-movflags", "+faststart", str(output_path),
            ])
        result = _run(command, timeout=RENDER_TIMEOUT_SECONDS)
        if result.returncode != 0 or not output_path.is_file():
            raise WorkspaceError("FFmpeg gagal merender media")
        probe = _probe(output_path)
        qc = _evaluate_qc(output_path, operation, normalized, probe)
        output_title = f"Render {asset.get('title', 'media')}"[:240]
        output_asset = import_asset(
            workspace_id, project_id, str(output_path), output_title,
            asset_type="image" if operation in {"image_scale", "image_crop"} else "video",
            description=f"Hasil render {operation} dari asset {asset['id']}",
        )
    record = {
        "schema_version": 1,
        "id": render_id,
        "kind": "csnext_media_render",
        "workspace_id": workspace_id,
        "project_id": project_id,
        "operation": operation,
        "options": normalized,
        "input": {
            "asset_id": asset["id"],
            "title": asset.get("title", ""),
            "asset_type": asset_type,
            "sha256": asset.get("sha256", ""),
        },
        "output": {
            "asset_id": output_asset["id"],
            "title": output_asset["title"],
            "asset_type": output_asset["asset_type"],
            "mime_type": output_asset.get("mime_type", ""),
            "size_bytes": output_asset["size_bytes"],
            "sha256": output_asset["sha256"],
        },
        "qc": qc,
        "created_at": _now(),
    }
    path = root / f"{render_id}.json"
    fd, temporary = tempfile.mkstemp(prefix=".render-", suffix=".tmp", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass
    return record


def _read_render(root: Path, render_id: str, *, kind: str = "csnext_media_render") -> tuple[dict[str, Any], Path]:
    if root.is_symlink() or not root.exists():
        raise WorkspaceError("Render tidak ditemukan")
    if not root.is_dir() or root.resolve(strict=True).parent != root.parent:
        raise WorkspaceError("Lokasi render tidak aman")
    path = root / f"{render_id}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != root.resolve(strict=True):
        raise WorkspaceError("Render tidak ditemukan atau tidak aman")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data render rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("kind") != kind:
        raise WorkspaceError("Data render tidak valid")
    return record, path


def _write_render_record(root: Path, record: dict[str, Any]) -> None:
    path = root / f"{record['id']}.json"
    fd, temporary = tempfile.mkstemp(prefix=".render-", suffix=".tmp", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _copy_asset_input(workspace_id: str, project_id: str, asset: dict[str, Any], path: Path) -> None:
    source_stream, _ = open_asset_stream(workspace_id, project_id, asset["id"])
    digest = hashlib.sha256()
    with source_stream, open(path, "wb") as output:
        for chunk in iter(lambda: source_stream.read(1024 * 1024), b""):
            digest.update(chunk)
            output.write(chunk)
    if digest.hexdigest() != asset.get("sha256"):
        raise WorkspaceError("Checksum Media Asset input tidak cocok sebelum render")


def _probe_dimensions(probe: dict[str, Any]) -> tuple[int, int]:
    streams = [item for item in probe.get("streams", []) if isinstance(item, dict)]
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    width = video.get("width") if video else None
    height = video.get("height") if video else None
    if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
        raise WorkspaceError("Dimensi sumber media untuk timeline tidak dapat dibaca")
    return width, height


def _probe_duration(probe: dict[str, Any]) -> float:
    fmt = probe.get("format") if isinstance(probe.get("format"), dict) else {}
    try:
        return float(fmt.get("duration"))
    except (TypeError, ValueError):
        return 0.0


def _even_dimension(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not MIN_DIMENSION <= value <= MAX_DIMENSION or value % 2:
        raise WorkspaceError(f"{field} timeline harus bilangan bulat genap {MIN_DIMENSION}–{MAX_DIMENSION}")
    return value


def _resolve_timeline_dimensions(
    width: Any, height: Any, settings: dict[str, Any], probe: dict[str, Any],
) -> tuple[int, int]:
    source_width, source_height = _probe_dimensions(probe)
    raw_width = width if width is not None else settings.get("width")
    raw_height = height if height is not None else settings.get("height")
    if raw_width is None and raw_height is None:
        raw_width, raw_height = source_width, source_height
    elif raw_width is None:
        raw_width = round(int(raw_height) * source_width / source_height)
    elif raw_height is None:
        raw_height = round(int(raw_width) * source_height / source_width)
    return _even_dimension(raw_width, "Lebar"), _even_dimension(raw_height, "Tinggi")


def _preview_duration(value: Any) -> int:
    if value is None:
        return PREVIEW_DEFAULT_DURATION_MS
    if (
        isinstance(value, bool) or not isinstance(value, int)
        or not PREVIEW_MIN_DURATION_MS <= value <= PREVIEW_MAX_DURATION_MS
    ):
        raise WorkspaceError(
            f"Durasi preview harus bilangan bulat {PREVIEW_MIN_DURATION_MS}-{PREVIEW_MAX_DURATION_MS} ms"
        )
    return value


def _preview_timeline_data(data: dict[str, Any], limit_ms: int) -> dict[str, Any]:
    """Copy edit data with every track trimmed to the preview prefix.

    Clips that start at or after the limit are dropped. The clip that crosses
    the limit is shortened, its fades and source range are clamped, boundary
    transitions are clamped to the shortened clips, and the last kept clip
    loses its outgoing transition because no next clip follows it.
    """
    copy = json.loads(json.dumps(data))
    tracks = copy.get("tracks")
    if not isinstance(tracks, list):
        return copy
    for track in tracks:
        if not isinstance(track, dict) or not isinstance(track.get("clips"), list):
            continue
        kept: list[dict[str, Any]] = []
        for raw in track["clips"]:
            if not isinstance(raw, dict):
                continue
            clip = raw
            start = clip.get("start_ms")
            duration = clip.get("duration_ms")
            if isinstance(start, bool) or not isinstance(start, int) or start < 0:
                kept.append(clip)
                continue
            if start >= limit_ms:
                continue
            if isinstance(duration, int) and not isinstance(duration, bool):
                new_duration = min(duration, limit_ms - start)
                if new_duration < 1:
                    continue
                if new_duration != duration:
                    clip["duration_ms"] = new_duration
                    source_in = clip.get("source_in_ms", 0) or 0
                    source_out = clip.get("source_out_ms")
                    if (
                        isinstance(source_in, int) and not isinstance(source_in, bool)
                        and isinstance(source_out, int) and not isinstance(source_out, bool)
                        and source_in + new_duration < source_out
                    ):
                        clip["source_out_ms"] = source_in + new_duration
                    props = clip.get("properties")
                    if isinstance(props, dict):
                        for key in ("fade_in_ms", "fade_out_ms"):
                            fade = props.get(key)
                            if isinstance(fade, int) and not isinstance(fade, bool) and fade > new_duration:
                                props[key] = new_duration
                        fade_in = props.get("fade_in_ms", 0)
                        fade_out = props.get("fade_out_ms", 0)
                        if (
                            isinstance(fade_in, int) and not isinstance(fade_in, bool)
                            and isinstance(fade_out, int) and not isinstance(fade_out, bool)
                            and fade_in + fade_out > new_duration
                        ):
                            props["fade_out_ms"] = max(0, new_duration - fade_in)
                    keyframes = clip.get("keyframes")
                    if isinstance(keyframes, list):
                        clip["keyframes"] = [
                            frame for frame in keyframes
                            if isinstance(frame, dict)
                            and isinstance(frame.get("time_ms"), int)
                            and not isinstance(frame.get("time_ms"), bool)
                            and 0 <= frame["time_ms"] <= new_duration
                        ]
            kept.append(clip)
        for index in range(len(kept) - 1):
            left, right = kept[index], kept[index + 1]
            transition = None
            if isinstance(left.get("transition_out"), dict):
                transition = left.get("transition_out")
            elif isinstance(right.get("transition_in"), dict):
                transition = right.get("transition_in")
            if not isinstance(transition, dict):
                continue
            raw_td = transition.get("duration_ms")
            left_d = left.get("duration_ms")
            right_d = right.get("duration_ms")
            if (
                isinstance(raw_td, int) and not isinstance(raw_td, bool)
                and isinstance(left_d, int) and not isinstance(left_d, bool)
                and isinstance(right_d, int) and not isinstance(right_d, bool)
            ):
                cap = min(left_d, right_d)
                if raw_td > cap:
                    transition["duration_ms"] = max(1, cap)
        if kept and isinstance(kept[-1].get("transition_out"), dict):
            kept[-1].pop("transition_out", None)
        track["clips"] = kept
    return copy


def _clip_keyframes(
    clip: dict[str, Any], allowed: dict[str, tuple[float, float]], duration_ms: int,
) -> dict[str, list[dict[str, Any]]]:
    """Validate and group clip keyframes by the properties this render can execute."""
    frames = clip.get("keyframes")
    if not frames:
        return {}
    if not isinstance(frames, list):
        raise WorkspaceError("Keyframe clip tidak valid")
    grouped: dict[str, list[dict[str, Any]]] = {}
    for frame in frames:
        if not isinstance(frame, dict):
            raise WorkspaceError("Keyframe clip tidak valid")
        prop = frame.get("property")
        if not isinstance(prop, str) or prop not in allowed:
            raise WorkspaceError(
                f"Keyframe properti {prop} belum didukung untuk clip {clip.get('clip_type')} pada render timeline"
            )
        time_ms = frame.get("time_ms")
        if isinstance(time_ms, bool) or not isinstance(time_ms, int) or not 0 <= time_ms <= duration_ms:
            raise WorkspaceError("Waktu keyframe clip tidak valid")
        value = frame.get("value")
        low, high = allowed[prop]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or not low <= float(value) <= high:
            raise WorkspaceError(f"Nilai keyframe {prop} tidak valid")
        interpolation = frame.get("interpolation", "linear")
        if interpolation not in {"hold", "linear", "ease_in", "ease_out", "ease_in_out"}:
            raise WorkspaceError("Interpolasi keyframe tidak didukung")
        grouped.setdefault(prop, []).append(
            {"time_ms": time_ms, "value": float(value), "interpolation": interpolation}
        )
    for frames_list in grouped.values():
        frames_list.sort(key=lambda item: item["time_ms"])
    return grouped


def _keyframe_expr(frames: list[dict[str, Any]], offset_seconds: float, variable: str = "t") -> str:
    """Build an FFmpeg expression for one keyframed numeric property.

    Each keyframe's interpolation describes the segment from that keyframe to
    the next one. Before the first keyframe the first value holds; after the
    last keyframe the last value holds.
    """
    def fmt(value: float) -> str:
        return f"{value:.4f}"

    expr = fmt(frames[-1]["value"])
    for index in range(len(frames) - 2, -1, -1):
        current = frames[index]
        following = frames[index + 1]
        t0 = offset_seconds + current["time_ms"] / 1000.0
        t1 = offset_seconds + following["time_ms"] / 1000.0
        span = t1 - t0
        if span <= 0:
            segment = fmt(following["value"])
        else:
            progress = f"clip(({variable}-{t0:.4f})/{span:.4f},0,1)"
            mode = current["interpolation"]
            if mode == "hold":
                eased = None
            elif mode == "ease_in":
                eased = f"pow({progress},2)"
            elif mode == "ease_out":
                eased = f"(1-pow(1-{progress},2))"
            elif mode == "ease_in_out":
                eased = f"if(lt({progress},0.5),2*pow({progress},2),1-2*pow(1-{progress},2))"
            else:
                eased = progress
            if eased is None:
                segment = fmt(current["value"])
            else:
                segment = (
                    f"({fmt(current['value'])}+({fmt(following['value'])}-{fmt(current['value'])})*{eased})"
                )
        expr = f"if(lt({variable},{t1:.4f}),{segment},{expr})"
    first_seconds = offset_seconds + frames[0]["time_ms"] / 1000.0
    return f"if(lt({variable},{first_seconds:.4f}),{fmt(frames[0]['value'])},{expr})"


def _measure_audio_levels(path: Path) -> tuple[float, float]:
    result = _run(
        [
            _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-nostdin", "-i", str(path),
            "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-",
        ],
        timeout=60,
    )
    text = result.stderr.decode("utf-8", errors="replace")
    mean = re.search(r"mean_volume:\s*(-?[0-9.]+)\s*dB", text)
    peak = re.search(r"max_volume:\s*(-?[0-9.]+)\s*dB", text)
    if result.returncode != 0 or not mean or not peak:
        raise WorkspaceError("QC timeline gagal: level audio hasil render tidak dapat diukur")
    return float(mean.group(1)), float(peak.group(1))


def _measure_integrated_loudness(path: Path) -> float:
    result = _run(
        [
            _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-nostdin", "-i", str(path),
            "-af", "loudnorm=print_format=json", "-f", "null", "-",
        ],
        timeout=60,
    )
    text = result.stderr.decode("utf-8", errors="replace")
    match = re.search(r'"input_i"\s*:\s*"(-?[0-9.]+)"', text)
    if result.returncode != 0 or not match:
        raise WorkspaceError("QC timeline gagal: loudness audio hasil render tidak dapat diukur")
    return float(match.group(1))


def _clip_audio_params(clip: dict[str, Any], duration_ms: int) -> tuple[float, int, int]:
    properties = clip.get("properties") if isinstance(clip.get("properties"), dict) else {}
    gain = properties.get("gain_db", 0.0)
    if isinstance(gain, bool) or not isinstance(gain, (int, float)) or not -60.0 <= float(gain) <= 24.0:
        raise WorkspaceError("gain_db clip audio tidak valid")
    fades: list[int] = []
    for key in ("fade_in_ms", "fade_out_ms"):
        value = properties.get(key, 0)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= duration_ms:
            raise WorkspaceError(f"{key} clip audio tidak valid")
        fades.append(value)
    if fades[0] + fades[1] > duration_ms:
        raise WorkspaceError("Total fade clip audio melebihi durasi clip")
    return float(gain), fades[0], fades[1]


def _audio_chain(
    index: int, clip_seconds: float, start_seconds: float, delay_ms: int, clip: dict[str, Any],
) -> str:
    """Build the trim, gain, fade, and delay filter chain for one audio clip."""
    gain, fade_in, fade_out = _clip_audio_params(clip, clip["duration_ms"])
    adjust = ""
    gain_keyframes = _clip_keyframes(
        clip, {"gain_db": (-60.0, 24.0)}, clip["duration_ms"]
    ).get("gain_db")
    if gain_keyframes:
        db_expr = _keyframe_expr(gain_keyframes, 0.0, "t")
        adjust += f",volume=volume='pow(10,({db_expr})/20)':eval=frame"
    elif gain:
        adjust += f",volume={gain:g}dB"
    if fade_in:
        adjust += f",afade=t=in:st=0:d={fade_in / 1000.0:.3f}"
    if fade_out:
        fade_start = max(0.0, clip_seconds - fade_out / 1000.0)
        adjust += f",afade=t=out:st={fade_start:.3f}:d={fade_out / 1000.0:.3f}"
    return (
        f"[{index}:a]atrim=start={start_seconds:.3f}:duration={clip_seconds:.3f},"
        f"asetpts=PTS-STARTPTS,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
        f"{adjust},adelay={delay_ms}|{delay_ms}[a{index}]"
    )


def _audio_tail(mix_prefix: str, expected_duration: float, loudness_target: float | None = None) -> str:
    tail = f"{mix_prefix}apad,atrim=duration={expected_duration:.3f}"
    if loudness_target is not None:
        tail += f",loudnorm=I={loudness_target:g}:TP=-1.5:LRA=11,aresample=48000"
    return f"{tail},asetpts=PTS-STARTPTS[aout]"


def _audio_mix_tail(
    labels: list[str], expected_duration: float, loudness_target: float | None = None,
) -> str:
    """Mix audio labels when there is more than one, then pad and trim to the timeline."""
    mix = (
        f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:"
        f"dropout_transition=0:normalize=0,"
        if len(labels) > 1 else f"{labels[0]}"
    )
    return _audio_tail(mix, expected_duration, loudness_target)


def _mix_audio_entries(
    entries: list[dict[str, str]], expected_duration: float, ducking: dict[str, Any] | None,
    loudness_target: float | None, filters: list[str],
) -> dict[str, Any]:
    """Mix audio labels, optionally ducking music tracks under the other sources."""
    labels = [f"[{entry['label']}]" for entry in entries]
    info: dict[str, Any] = {"enabled": bool(ducking and ducking.get("enabled")), "applied": False}
    if info["enabled"] and isinstance(ducking, dict):
        music_ids = set(ducking.get("music_track_ids") or [])
        music = [f"[{entry['label']}]" for entry in entries if entry.get("track_id") in music_ids]
        talk = [f"[{entry['label']}]" for entry in entries if entry.get("track_id") not in music_ids]
        info.update({"music_track_ids": sorted(music_ids)})
        if music and talk:
            def _submix(group: list[str], out: str) -> str:
                if len(group) > 1:
                    filters.append(
                        f"{''.join(group)}amix=inputs={len(group)}:duration=longest:"
                        f"dropout_transition=0:normalize=0[{out}]"
                    )
                else:
                    filters.append(f"{group[0]}anull[{out}]")
                return f"[{out}]"

            music_label = _submix(music, "duckmusic")
            talk_label = _submix(talk, "dtalk")
            filters.append(f"{talk_label}asplit=2[duck_key][duck_mix]")
            filters.append(
                f"{music_label}[duck_key]sidechaincompress="
                f"threshold={ducking.get('threshold', 0.05):g}:ratio={ducking.get('ratio', 8.0):g}:"
                f"attack={ducking.get('attack_ms', 20.0):g}:release={ducking.get('release_ms', 300.0):g}:"
                f"makeup={ducking.get('makeup', 1.0):g}[ducked]"
            )
            mix = (
                "[duck_mix][ducked]amix=inputs=2:duration=longest:"
                "dropout_transition=0:normalize=0,"
            )
            filters.append(_audio_tail(mix, expected_duration, loudness_target))
            info.update({
                "applied": True, "threshold": ducking.get("threshold", 0.05),
                "ratio": ducking.get("ratio", 8.0), "attack_ms": ducking.get("attack_ms", 20.0),
                "release_ms": ducking.get("release_ms", 300.0), "makeup": ducking.get("makeup", 1.0),
            })
            return info
        info["skipped_reason"] = (
            "Tidak ada sumber audio pada track musik yang dikonfigurasi" if not music
            else "Tidak ada sumber audio lain untuk memicu ducking"
        )
    filters.append(_audio_mix_tail(labels, expected_duration, loudness_target))
    return info


def _prepare_audio_clip(
    workspace_id: str, project_id: str, raw_clip: Any, tmp_dir: Path, index: int,
    *, limit_ms: int | None = None,
) -> dict[str, Any]:
    """Validate one audio-track clip and copy its asset input into the render directory."""
    if not isinstance(raw_clip, dict) or raw_clip.get("clip_type") != "audio":
        raise WorkspaceError("Track audio hanya boleh berisi clip audio untuk render timeline")
    start_ms = raw_clip.get("start_ms")
    duration_ms = raw_clip.get("duration_ms")
    if isinstance(start_ms, bool) or not isinstance(start_ms, int) or start_ms < 0:
        raise WorkspaceError("Posisi awal clip audio tidak valid")
    if isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 1:
        raise WorkspaceError("Durasi clip audio tidak valid")
    if limit_ms is not None and start_ms + duration_ms > limit_ms:
        raise WorkspaceError("Clip audio berada di luar durasi timeline")
    asset = get_asset(workspace_id, project_id, raw_clip.get("asset_id"), verify_file=True)
    if asset.get("asset_type") != "audio":
        raise WorkspaceError("Asset clip audio harus bertipe audio")
    suffix = Path(str(asset.get("file_name", "input"))).suffix.lower()
    input_path = tmp_dir / f"audio{index}{suffix if suffix and len(suffix) <= 12 else '.bin'}"
    _copy_asset_input(workspace_id, project_id, asset, input_path)
    probe = _probe(input_path)
    if not any(
        isinstance(item, dict) and item.get("codec_type") == "audio"
        for item in probe.get("streams", [])
    ):
        raise WorkspaceError("Media Asset clip audio tidak memiliki stream audio")
    source_duration = _probe_duration(probe)
    if not 0 < source_duration <= MAX_DURATION_SECONDS:
        raise WorkspaceError("Durasi sumber audio clip timeline tidak valid")
    source_in_ms = raw_clip.get("source_in_ms", 0) or 0
    if source_in_ms / 1000.0 + duration_ms / 1000.0 > source_duration + 0.05:
        raise WorkspaceError("Rentang sumber clip audio melebihi durasi Media Asset")
    source_out_ms = raw_clip.get("source_out_ms")
    if source_out_ms is not None and source_in_ms + duration_ms > source_out_ms:
        raise WorkspaceError("Durasi clip audio melebihi rentang sumber clip")
    return {"clip": raw_clip, "asset": asset, "path": input_path, "probe": probe}


def _overlay_params(clip: dict[str, Any]) -> tuple[float, float, float, float]:
    properties = clip.get("properties") if isinstance(clip.get("properties"), dict) else {}
    defaults = {"scale": 0.35, "x": 0.6, "y": 0.6, "opacity": 1.0}
    values: dict[str, float] = {}
    for key, default in defaults.items():
        value = properties.get(key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise WorkspaceError(f"{key} clip overlay tidak valid")
        number = float(value)
        low, high = ((0.05, 1.0) if key == "scale" else (0.0, 1.0))
        if number != number or not low <= number <= high:
            raise WorkspaceError(f"{key} clip overlay tidak valid")
        values[key] = number
    return values["scale"], values["x"], values["y"], values["opacity"]


def _text_overlay_params(clip: dict[str, Any], out_height: int) -> dict[str, Any]:
    properties = clip.get("properties") if isinstance(clip.get("properties"), dict) else {}
    text = properties.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        raise WorkspaceError("Teks clip overlay tidak valid")
    font_size = properties.get("font_size", max(12, min(300, round(out_height * 0.07))))
    if isinstance(font_size, bool) or not isinstance(font_size, int) or not 8 <= font_size <= 300:
        raise WorkspaceError("font_size clip teks tidak valid")
    result: dict[str, Any] = {"text": text, "font_size": font_size, "font_color": "#ffffff",
                              "box": False, "box_color": "#000000", "align": "left"}
    for key in ("font_color", "box_color"):
        if key in properties:
            value = properties[key]
            if not isinstance(value, str) or not COLOR_PATTERN.match(value):
                raise WorkspaceError(f"{key} clip teks tidak valid")
            result[key] = value.lower()
    if "box" in properties:
        if not isinstance(properties["box"], bool):
            raise WorkspaceError("box clip teks tidak valid")
        result["box"] = properties["box"]
    if "align" in properties:
        if properties["align"] not in {"left", "center", "right"}:
            raise WorkspaceError("align clip teks tidak valid")
        result["align"] = properties["align"]
    for key in ("x", "y", "opacity"):
        value = properties.get(key, 0.8 if key == "y" else (0.0 if key == "x" else 1.0))
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise WorkspaceError(f"{key} clip teks tidak valid")
        number = float(value)
        if number != number or not 0.0 <= number <= 1.0:
            raise WorkspaceError(f"{key} clip teks tidak valid")
        result[key] = number
    return result


def _ass_time(ms: int) -> str:
    centis = max(0, ms // 10)
    hours, rest = divmod(centis, 360000)
    minutes, rest = divmod(rest, 6000)
    seconds, centis = divmod(rest, 100)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{centis:02d}"


def _ass_color(color: str, opacity: float = 1.0) -> str:
    alpha = max(0, min(255, round((1.0 - opacity) * 255)))
    red, green, blue = color[1:3], color[3:5], color[5:7]
    return f"&H{alpha:02X}{blue.upper()}{green.upper()}{red.upper()}"


def _build_ass_document(out_width: int, out_height: int, items: list[dict[str, Any]]) -> str:
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {out_width}", f"PlayResY: {out_height}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
    ]
    events: list[str] = []
    for index, item in enumerate(items):
        style = f"T{index}"
        border_style = 3 if item["box"] else 1
        outline = max(2, round(item["font_size"] * 0.25)) if item["box"] else max(1, round(item["font_size"] * 0.06))
        primary = _ass_color(item["font_color"], item["opacity"])
        outline_color = _ass_color(item["box_color"], item["opacity"] * 0.75 if item["box"] else item["opacity"])
        back = _ass_color("#000000", 0.0)
        lines.append(
            f"Style: {style},DejaVu Sans,{item['font_size']},{primary},{primary},{outline_color},{back},"
            f"0,0,0,0,100,100,0,0,{border_style},{outline},0,7,0,0,0,1"
        )
        alignment = {"left": 7, "center": 8, "right": 9}[item["align"]]
        text = item["text"].replace("\n", "\\N")
        events.append(
            f"Dialogue: 0,{_ass_time(item['start_ms'])},{_ass_time(item['start_ms'] + item['duration_ms'])},"
            f"{style},,0,0,0,,{{\\an{alignment}\\pos({item['pixel_x']},{item['pixel_y']})}}{text}"
        )
    lines.extend(["", "[Events]",
                  "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text", *events, ""])
    return "\n".join(lines)


def _evaluate_timeline_qc(
    path: Path, *, width: int, height: int, expected_duration: float, clip_count: int,
    probe: dict[str, Any], audio_expected: bool = False, audio_source_count: int = 0,
    overlay_count: int = 0, text_count: int = 0, visual_track_count: int = 1,
    transition_count: int = 0, loudness_target_lufs: float | None = None,
) -> dict[str, Any]:
    size = path.stat().st_size
    if size <= 0:
        raise WorkspaceError("QC timeline gagal: file hasil render kosong")
    streams = [item for item in probe.get("streams", []) if isinstance(item, dict)]
    video_streams = [item for item in streams if item.get("codec_type") == "video"]
    if not video_streams:
        if width == 0 and height == 0:
            stream = {}
        else:
            raise WorkspaceError("QC timeline gagal: hasil render tidak memuat stream video")
    else:
        stream = video_streams[0]
    if width and height and (stream.get("width") != width or stream.get("height") != height):
        raise WorkspaceError("QC timeline gagal: dimensi hasil render tidak sesuai timeline")
    duration = _probe_duration(probe)
    if duration <= 0:
        raise WorkspaceError("QC timeline gagal: durasi hasil render tidak valid")
    tolerance = max(0.75, expected_duration * 0.05)
    if abs(duration - expected_duration) > tolerance:
        raise WorkspaceError("QC timeline gagal: durasi hasil render tidak sesuai timeline")
    audio_streams = [item for item in streams if item.get("codec_type") == "audio"]
    if audio_expected and not audio_streams:
        raise WorkspaceError("QC timeline gagal: audio hasil render tidak ditemukan")
    audio_mean = None
    audio_peak = None
    audio_clipping = False
    audio_integrated = None
    if audio_streams:
        audio_mean, audio_peak = _measure_audio_levels(path)
        audio_clipping = audio_peak > AUDIO_PEAK_CEILING_DBFS
        if audio_clipping:
            raise WorkspaceError(
                f"QC timeline gagal: audio clipping terdeteksi (puncak {audio_peak:.1f} dBFS)"
            )
        if loudness_target_lufs is not None:
            audio_integrated = _measure_integrated_loudness(path)
            if abs(audio_integrated - loudness_target_lufs) > 3.0:
                raise WorkspaceError(
                    f"QC timeline gagal: loudness {audio_integrated:.1f} LUFS di luar target "
                    f"{loudness_target_lufs:g} LUFS"
                )
    elif loudness_target_lufs is not None:
        raise WorkspaceError("QC timeline gagal: target loudness diminta tetapi audio hasil render tidak ditemukan")
    fmt = probe.get("format") if isinstance(probe.get("format"), dict) else {}
    return {
        "passed": True,
        "size_bytes": size,
        "sha256": _sha256_file(path),
        "width": width,
        "height": height,
        "duration_seconds": duration,
        "expected_duration_seconds": expected_duration,
        "clip_count": clip_count,
        "overlay_count": overlay_count,
        "text_count": text_count,
        "visual_track_count": visual_track_count,
        "transition_count": transition_count,
        "has_audio": bool(audio_streams),
        "audio_expected": audio_expected,
        "audio_source_count": audio_source_count,
        "audio_codec": audio_streams[0].get("codec_name", "") if audio_streams else "",
        "audio_mean_dbfs": audio_mean,
        "audio_peak_dbfs": audio_peak,
        "audio_clipping": audio_clipping,
        "audio_integrated_lufs": audio_integrated,
        "audio_loudness_target_lufs": loudness_target_lufs,
        "video_codec": stream.get("codec_name", ""),
        "format_name": fmt.get("format_name", ""),
        "stream_count": len(streams),
    }


def _base_visual_track(tracks: list[Any]) -> tuple[dict[str, Any], list[dict[str, Any]], int]:
    visual_types = {"video", "image"}
    candidates = [
        track for track in tracks
        if isinstance(track, dict) and track.get("track_type") in visual_types
        and track.get("enabled", True) and track.get("clips")
    ]
    if not candidates:
        raise WorkspaceError("Edit Project belum memiliki clip visual untuk dirender")
    candidates.sort(key=lambda item: item.get("order", 0))
    track = candidates[0]
    clips = sorted(
        [clip for clip in track.get("clips", []) if isinstance(clip, dict)],
        key=lambda clip: clip.get("start_ms", 0),
    )
    if not clips:
        raise WorkspaceError("Track visual tidak memiliki clip video atau gambar")
    if any(clip.get("clip_type") not in {"video", "image"} for clip in clips):
        raise WorkspaceError("Track visual dasar hanya mendukung clip video atau gambar")
    if len(clips) > MAX_TIMELINE_CLIPS:
        raise WorkspaceError(f"Render timeline maksimal {MAX_TIMELINE_CLIPS} clip")
    cursor = 0
    for clip in clips:
        if clip.get("start_ms") != cursor:
            raise WorkspaceError(
                "Timeline harus kontigu mulai 0 detik: clip tidak boleh tumpang tindih atau memiliki celah"
            )
        duration_ms = clip.get("duration_ms")
        if isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 1:
            raise WorkspaceError("Durasi clip timeline tidak valid")
        cursor += duration_ms
    return track, clips, cursor


def _nonvideo_settings(data: dict[str, Any]) -> tuple[str, int | None, int | None]:
    settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    background = settings.get("background", "black")
    if not isinstance(background, str) or not BACKGROUND_PATTERN.match(background):
        raise WorkspaceError("Warna latar timeline tidak valid")
    return background, settings.get("width"), settings.get("height")


def _frame_keyframe_value(
    frames: list[dict[str, Any]] | None, time_ms: int, default: float,
) -> float:
    """Evaluate a validated keyframe list at one relative clip time."""
    if not frames:
        return default
    if time_ms <= frames[0]["time_ms"]:
        return float(frames[0]["value"])
    for index in range(len(frames) - 1):
        current = frames[index]
        following = frames[index + 1]
        if time_ms < following["time_ms"]:
            span = following["time_ms"] - current["time_ms"]
            progress = 0.0 if span <= 0 else (time_ms - current["time_ms"]) / span
            mode = current["interpolation"]
            if mode == "hold":
                eased = 0.0
            elif mode == "ease_in":
                eased = progress ** 2
            elif mode == "ease_out":
                eased = 1.0 - (1.0 - progress) ** 2
            elif mode == "ease_in_out":
                eased = 2 * progress ** 2 if progress < 0.5 else 1.0 - 2 * (1.0 - progress) ** 2
            else:
                eased = progress
            return float(current["value"]) + (float(following["value"]) - float(current["value"])) * eased
    return float(frames[-1]["value"])


def _frame_overlay_items(
    workspace_id: str, project_id: str, tracks: list[Any], base: dict[str, Any],
    tmp_dir: Path, out_width: int, out_height: int, frame_abs_ms: int, timeline_end_ms: int,
) -> tuple[list[dict[str, Any]], int, int]:
    """Validate and resolve overlay/text layers active at one timeline frame."""
    items: list[dict[str, Any]] = []
    active_tracks: set[str] = set()
    overlay_types = {"video", "image", "graphics", "text", "captions"}
    overlay_tracks = [
        item for item in tracks
        if isinstance(item, dict) and item is not base and item.get("track_type") in overlay_types
        and item.get("enabled", True) and item.get("clips")
    ]
    overlay_tracks.sort(key=lambda item: (item.get("order", 0), str(item.get("id", ""))))
    for overlay_track in overlay_tracks:
        overlay_clips = sorted(
            [clip for clip in overlay_track.get("clips", []) if isinstance(clip, dict)],
            key=lambda clip: clip.get("start_ms", 0),
        )
        for clip in overlay_clips:
            clip_type = clip.get("clip_type")
            start_ms = clip.get("start_ms")
            duration_ms = clip.get("duration_ms")
            if isinstance(start_ms, bool) or not isinstance(start_ms, int) or start_ms < 0:
                raise WorkspaceError("Posisi awal clip overlay tidak valid")
            if isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 1:
                raise WorkspaceError("Durasi clip overlay tidak valid")
            if start_ms + duration_ms > timeline_end_ms:
                raise WorkspaceError("Clip overlay berada di luar durasi timeline")
            if not start_ms <= frame_abs_ms < start_ms + duration_ms:
                continue
            relative_ms = frame_abs_ms - start_ms
            if clip_type == "text":
                _clip_keyframes(clip, {}, duration_ms)
                params = _text_overlay_params(clip, out_height)
                pixel_x = max(0, min(out_width - 1, round(params["x"] * out_width)))
                pixel_y = max(0, min(out_height - 1, round(params["y"] * out_height)))
                items.append({
                    "kind": "text", "clip": clip, "track_id": overlay_track.get("id", ""),
                    "start_ms": start_ms, "duration_ms": duration_ms, "offset_ms": relative_ms,
                    "text": params["text"], "font_size": params["font_size"],
                    "font_color": params["font_color"], "box": params["box"],
                    "box_color": params["box_color"], "align": params["align"],
                    "x": params["x"], "y": params["y"], "opacity": params["opacity"],
                    "pixel_x": pixel_x, "pixel_y": pixel_y,
                })
                active_tracks.add(str(overlay_track.get("id", "")))
                continue
            if clip_type not in {"video", "image", "graphic"}:
                raise WorkspaceError(f"Jenis clip overlay {clip_type} tidak didukung untuk render")
            if clip.get("asset_id") is None:
                raise WorkspaceError("Clip overlay media wajib terhubung ke Media Asset")
            asset = get_asset(workspace_id, project_id, clip.get("asset_id"), verify_file=True)
            expected_type = "video" if clip_type == "video" else "image"
            if asset.get("asset_type") != expected_type:
                raise WorkspaceError(f"Asset clip overlay harus bertipe {expected_type}")
            index = len(items)
            suffix = Path(str(asset.get("file_name", "input"))).suffix.lower()
            input_path = tmp_dir / f"still-overlay-{index}{suffix if suffix and len(suffix) <= 12 else '.bin'}"
            _copy_asset_input(workspace_id, project_id, asset, input_path)
            probe = _probe(input_path)
            source_width, source_height = _probe_dimensions(probe)
            source_in_ms = clip.get("source_in_ms", 0) or 0
            seek_ms = source_in_ms + relative_ms
            if clip_type == "video":
                source_duration = _probe_duration(probe)
                if not 0 < source_duration <= MAX_DURATION_SECONDS:
                    raise WorkspaceError("Durasi sumber video clip overlay tidak valid")
                if source_in_ms / 1000.0 + duration_ms / 1000.0 > source_duration + 0.05:
                    raise WorkspaceError("Rentang sumber clip overlay melebihi durasi Media Asset")
                source_out_ms = clip.get("source_out_ms")
                if source_out_ms is not None and source_in_ms + duration_ms > source_out_ms:
                    raise WorkspaceError("Durasi clip overlay melebihi rentang sumber clip")
            scale, x, y, opacity = _overlay_params(clip)
            keyframes = _clip_keyframes(
                clip, {"x": (0.0, 1.0), "y": (0.0, 1.0), "opacity": (0.0, 1.0)}, duration_ms,
            )
            x = _frame_keyframe_value(keyframes.get("x"), relative_ms, x)
            y = _frame_keyframe_value(keyframes.get("y"), relative_ms, y)
            opacity = _frame_keyframe_value(keyframes.get("opacity"), relative_ms, opacity)
            overlay_width = int(round(out_width * scale))
            if overlay_width % 2:
                overlay_width += 1
            overlay_width = max(2, min(out_width, overlay_width))
            overlay_height = int(round(overlay_width * source_height / source_width))
            if overlay_height % 2:
                overlay_height += 1
            overlay_height = max(2, min(out_height, overlay_height))
            items.append({
                "kind": "media", "clip_type": clip_type, "clip": clip, "asset": asset,
                "path": input_path, "track_id": overlay_track.get("id", ""),
                "start_ms": start_ms, "duration_ms": duration_ms, "offset_ms": relative_ms,
                "source_in_ms": source_in_ms, "seek_ms": seek_ms,
                "scale": scale, "x": x, "y": y, "opacity": opacity,
                "overlay_width": overlay_width, "overlay_height": overlay_height,
                "pixel_x": max(0, min(out_width - overlay_width, round(x * out_width))),
                "pixel_y": max(0, min(out_height - overlay_height, round(y * out_height))),
            })
            active_tracks.add(str(overlay_track.get("id", "")))
    media_count = sum(1 for item in items if item["kind"] == "media")
    text_count = len(items) - media_count
    return items, media_count, text_count, len(active_tracks)


def _frame_overlay_records(
    items: list[dict[str, Any]], frame_time_ms: int, *, slide_index: int | None = None,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for item in items:
        clip = item["clip"]
        base_record: dict[str, Any] = {
            "track_id": item["track_id"], "clip_id": clip.get("id", ""),
            "start_ms": item["start_ms"], "duration_ms": item["duration_ms"],
            "frame_time_ms": frame_time_ms, "offset_ms": item["offset_ms"],
        }
        if slide_index is not None:
            base_record["slide_index"] = slide_index
        if item["kind"] == "text":
            records.append({
                **base_record, "kind": "text", "text": item["text"],
                "font_size": item["font_size"], "font_color": item["font_color"],
                "box": item["box"], "box_color": item["box_color"], "align": item["align"],
                "x": item["x"], "y": item["y"], "opacity": item["opacity"],
                "pixel_x": item["pixel_x"], "pixel_y": item["pixel_y"],
            })
        else:
            records.append({
                **base_record, "kind": "media", "clip_type": item["clip_type"],
                "asset_id": item["asset"]["id"], "source_in_ms": item["source_in_ms"],
                "seek_ms": item["seek_ms"], "scale": item["scale"],
                "x": item["x"], "y": item["y"], "opacity": item["opacity"],
                "width": item["overlay_width"], "height": item["overlay_height"],
                "pixel_x": item["pixel_x"], "pixel_y": item["pixel_y"],
            })
    return records


def _render_clip_frame(
    workspace_id: str, project_id: str, clip: dict[str, Any], tmp_dir: Path, name: str,
    out_width: int, out_height: int, background: str, frame_abs_ms: int,
) -> dict[str, Any]:
    """Render one frame of a base visual clip to a PNG and check its dimensions."""
    asset = get_asset(workspace_id, project_id, clip.get("asset_id"), verify_file=True)
    expected_type = "video" if clip["clip_type"] == "video" else "image"
    if asset.get("asset_type") != expected_type:
        raise WorkspaceError(f"Asset clip timeline harus bertipe {expected_type}")
    suffix = Path(str(asset.get("file_name", "input"))).suffix.lower()
    input_path = tmp_dir / f"still-{name}{suffix if suffix and len(suffix) <= 12 else '.bin'}"
    _copy_asset_input(workspace_id, project_id, asset, input_path)
    probe = _probe(input_path)
    source_width, source_height = _probe_dimensions(probe)
    source_in_ms = clip.get("source_in_ms", 0) or 0
    source_out_ms = clip.get("source_out_ms")
    offset_ms = frame_abs_ms - int(clip.get("start_ms", 0))
    if offset_ms < 0 or offset_ms >= int(clip.get("duration_ms", 0)):
        raise WorkspaceError("Waktu frame berada di luar clip")
    command = [_binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    if clip["clip_type"] == "video":
        source_duration = _probe_duration(probe)
        if not 0 < source_duration <= MAX_DURATION_SECONDS:
            raise WorkspaceError("Durasi sumber video clip timeline tidak valid")
        if source_in_ms / 1000.0 + clip["duration_ms"] / 1000.0 > source_duration + 0.05:
            raise WorkspaceError("Rentang sumber clip melebihi durasi Media Asset")
        if source_out_ms is not None and source_in_ms + clip["duration_ms"] > source_out_ms:
            raise WorkspaceError("Durasi clip melebihi rentang sumber clip")
        frame_seconds = (source_in_ms + offset_ms) / 1000.0
        command.extend(["-ss", f"{frame_seconds:.3f}"])
    command.extend(["-i", str(input_path)])
    chain = (
        f"scale={out_width}:{out_height}:force_original_aspect_ratio=decrease"
        f",pad={out_width}:{out_height}:(ow-iw)/2:(oh-ih)/2:color={background},format=rgb24"
    )
    output_path = tmp_dir / f"{name}.png"
    command.extend(["-vf", chain, "-frames:v", "1", "-update", "1", str(output_path)])
    rendered = _run(command, timeout=RENDER_TIMEOUT_SECONDS)
    if rendered.returncode != 0 or not output_path.is_file() or output_path.stat().st_size <= 0:
        raise WorkspaceError("FFmpeg gagal merender frame still")
    output_probe = _probe(output_path)
    frame_width, frame_height = _probe_dimensions(output_probe)
    if (frame_width, frame_height) != (out_width, out_height):
        raise WorkspaceError("QC still gagal: dimensi frame hasil render tidak sesuai timeline")
    return {
        "path": output_path, "asset": asset, "width": frame_width, "height": frame_height,
        "source_width": source_width, "source_height": source_height,
        "frame_time_ms": offset_ms,
        "size_bytes": output_path.stat().st_size, "sha256": _sha256_file(output_path),
    }


def _composite_frame(
    base_path: Path, overlay_items: list[dict[str, Any]], tmp_dir: Path, name: str,
    out_width: int, out_height: int,
) -> dict[str, Any]:
    """Composite active media/text overlays onto one base PNG frame."""
    command = [_binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    command.extend(["-i", str(base_path)])
    filters: list[str] = ["[0:v]format=rgba[basev]"]
    next_input = 1
    current = "basev"
    mix_index = 0
    for item in overlay_items:
        if item["kind"] != "media":
            continue
        if item["clip_type"] == "video":
            command.extend(["-ss", f"{item['seek_ms'] / 1000.0:.3f}"])
        command.extend(["-i", str(item["path"])])
        filters.append(
            f"[{next_input}:v]scale={item['overlay_width']}:{item['overlay_height']},format=rgba,"
            f"colorchannelmixer=aa={item['opacity']:.3f}[ov{mix_index}]"
        )
        filters.append(
            f"[{current}][ov{mix_index}]overlay=x={item['pixel_x']}:y={item['pixel_y']}:"
            f"format=auto:shortest=1[mix{mix_index}]"
        )
        current = f"mix{mix_index}"
        mix_index += 1
        next_input += 1
    text_items = [item for item in overlay_items if item["kind"] == "text"]
    if text_items:
        ass_items = [
            {**item, "start_ms": 0, "duration_ms": 1000} for item in text_items
        ]
        ass_path = tmp_dir / f"{name}.ass"
        ass_path.write_text(_build_ass_document(out_width, out_height, ass_items), encoding="utf-8")
        ass_filter_path = str(ass_path).replace("\\", "\\\\").replace(":", "\\:")
        fonts_dir = os.environ.get("CSNEXT_FONTS_DIR", "").strip()
        ass_options = f"filename={ass_filter_path}"
        if fonts_dir:
            escaped_fonts = fonts_dir.replace("\\", "\\\\").replace(":", "\\:")
            ass_options += f":fontsdir={escaped_fonts}"
        filters.append(f"[{current}]ass={ass_options}[out]")
    else:
        filters.append(f"[{current}]null[out]")
    output_path = tmp_dir / f"{name}-composite.png"
    command.extend([
        "-filter_complex", ";".join(filters), "-map", "[out]",
        "-frames:v", "1", "-update", "1", str(output_path),
    ])
    rendered = _run(command, timeout=RENDER_TIMEOUT_SECONDS)
    if rendered.returncode != 0 or not output_path.is_file() or output_path.stat().st_size <= 0:
        raise WorkspaceError("FFmpeg gagal mengomposisikan overlay still")
    probe = _probe(output_path)
    width, height = _probe_dimensions(probe)
    if (width, height) != (out_width, out_height):
        raise WorkspaceError("QC still gagal: dimensi frame hasil komposisi tidak sesuai timeline")
    return {
        "path": output_path, "width": width, "height": height,
        "size_bytes": output_path.stat().st_size, "sha256": _sha256_file(output_path),
    }


def _render_nonvideo_deliverable(
    workspace_id: str, project_id: str, edit: dict[str, Any], data: dict[str, Any], *,
    deliverable: str, preview: bool, preview_ms: int | None, width: Any, height: Any,
    still_time_ms: Any,
) -> dict[str, Any]:
    """Render a still image, carousel archive, or Markdown document deliverable."""
    tracks = data.get("tracks") if isinstance(data.get("tracks"), list) else []
    settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    background, settings_width, settings_height = _nonvideo_settings(data)
    root = _render_root(workspace_id, project_id, create=True)
    render_id = str(uuid.uuid4())
    edit_title = str(edit.get("title", "Edit Project"))
    if deliverable == "document":
        lines: list[str] = [f"# {edit_title}", ""]
        notes = str(data.get("notes") or "").strip()
        if notes:
            lines.extend([notes, ""])
        clip_rows: list[dict[str, Any]] = []
        text_rows: list[dict[str, Any]] = []
        ordered_tracks = sorted(
            [track for track in tracks if isinstance(track, dict)], key=lambda item: item.get("order", 0)
        )
        timeline_end = 0
        for track in ordered_tracks:
            if not track.get("enabled", True):
                continue
            for clip in sorted(
                [item for item in track.get("clips", []) if isinstance(item, dict)],
                key=lambda item: item.get("start_ms", 0),
            ):
                start_ms = int(clip.get("start_ms", 0) or 0)
                duration_ms = int(clip.get("duration_ms", 0) or 0)
                timeline_end = max(timeline_end, start_ms + duration_ms)
                properties = clip.get("properties") if isinstance(clip.get("properties"), dict) else {}
                if clip.get("clip_type") == "text":
                    text = str(properties.get("text") or "").strip()
                    if text:
                        text_rows.append({
                            "track_id": track.get("id", ""), "clip_id": clip.get("id", ""),
                            "start_ms": start_ms, "duration_ms": duration_ms, "text": text,
                        })
                    continue
                asset_title = ""
                asset_id = str(clip.get("asset_id") or "")
                if asset_id:
                    asset = get_asset(workspace_id, project_id, asset_id)
                    asset_title = str(asset.get("title") or "")
                clip_rows.append({
                    "track_id": track.get("id", ""), "track_type": track.get("track_type", ""),
                    "clip_id": clip.get("id", ""), "clip_type": clip.get("clip_type", ""),
                    "asset_id": asset_id, "asset_title": asset_title,
                    "title": str(clip.get("title") or "") or asset_title or str(clip.get("clip_type", "clip")),
                    "start_ms": start_ms, "duration_ms": duration_ms,
                    "notes": str(clip.get("notes") or "").strip(),
                })
        lines.append(f"- Revisi edit: {edit.get('revision')}")
        lines.append(f"- Deliverable: document")
        lines.append(f"- Durasi timeline: {timeline_end / 1000.0:.2f} detik ({timeline_end} ms)")
        lines.append(f"- Jumlah bagian media: {len(clip_rows)}")
        lines.append(f"- Jumlah lapisan teks: {len(text_rows)}")
        lines.append("")
        lines.append("## Bagian")
        lines.append("")
        for index, row in enumerate(clip_rows, start=1):
            start_seconds = row["start_ms"] / 1000.0
            end_seconds = (row["start_ms"] + row["duration_ms"]) / 1000.0
            lines.append(f"### {index}. {row['title']}")
            lines.append("")
            lines.append(f"- Jenis: {row['clip_type']}")
            lines.append(f"- Waktu: {row['start_ms']}–{row['start_ms'] + row['duration_ms']} ms ({start_seconds:.2f}–{end_seconds:.2f} detik)")
            if row["asset_id"]:
                lines.append(f"- Sumber: {row['asset_title'] or '-'} (`{row['asset_id']}`)")
            if row["notes"]:
                lines.append(f"- Catatan clip: {row['notes']}")
            lines.append("")
        if text_rows:
            lines.append("## Lapisan teks")
            lines.append("")
            for row in text_rows:
                lines.append(
                    f"- [{row['start_ms']}–{row['start_ms'] + row['duration_ms']} ms] {row['text']}"
                )
            lines.append("")
        body = "\n".join(lines).rstrip() + "\n"
        body_bytes = body.encode("utf-8")
        with tempfile.TemporaryDirectory(prefix="csnext-document-") as tmp:
            output_path = Path(tmp) / "document.md"
            output_path.write_bytes(body_bytes)
            asset = import_asset(
                workspace_id, project_id, str(output_path), f"Dokumen {edit_title}"[:240],
                asset_type="document",
                description=f"Dokumen Edit Project {edit['id']} revisi {edit.get('revision')}",
            )
        qc = {
            "passed": True,
            "size_bytes": len(body_bytes),
            "sha256": hashlib.sha256(body_bytes).hexdigest(),
            "width": 0, "height": 0,
            "duration_seconds": timeline_end / 1000.0,
            "clip_count": len(clip_rows),
            "overlay_count": 0,
            "text_count": len(text_rows),
            "visual_track_count": 0,
            "transition_count": 0,
            "has_audio": False, "audio_expected": False, "audio_source_count": 0,
            "video_codec": "", "stream_count": 0,
            "word_count": len(body.split()),
        }
        record = {
            "schema_version": 1, "id": render_id, "kind": TIMELINE_RENDER_KIND,
            "workspace_id": workspace_id, "project_id": project_id,
            "operation": "timeline_document", "edit_project_id": edit["id"],
            "edit_title": edit_title, "rendered_revision": edit.get("revision"),
            "deliverable_type": "document", "preview": bool(preview),
            "preview_duration_ms": preview_ms,
            "settings": {"format": "markdown"},
            "visual_track_count": 0, "overlay_count": 0, "text_count": len(text_rows),
            "transition_count": 0, "overlays": [],
            "clips": clip_rows, "text_layers": text_rows,
            "audio_included": False, "audio_sources": [],
            "limitations": [
                "Render document menghasilkan dokumen Markdown dari susunan timeline, catatan, dan lapisan teks.",
                "Dokumen tidak merender frame video atau gambar; aset tetap dirujuk lewat ID.",
                "Teks tidak ditafsirkan ulang atau ditulis ulang oleh sistem.",
            ],
            "output": {
                "asset_id": asset["id"], "title": asset["title"],
                "asset_type": asset["asset_type"], "mime_type": asset.get("mime_type", ""),
                "size_bytes": asset["size_bytes"], "sha256": asset["sha256"],
            },
            "qc": qc, "created_at": _now(),
        }
        _write_render_record(root, record)
        return record

    base_track, clips, cursor = _base_visual_track(tracks)
    if still_time_ms is None:
        still_time = 0
    else:
        if isinstance(still_time_ms, bool) or not isinstance(still_time_ms, int) or still_time_ms < 0:
            raise WorkspaceError("still_time_ms harus bilangan bulat tidak negatif")
        still_time = still_time_ms
    if still_time >= cursor:
        raise WorkspaceError("still_time_ms berada di luar durasi timeline")
    del settings_width, settings_height
    with tempfile.TemporaryDirectory(prefix="csnext-still-") as tmp:
        tmp_dir = Path(tmp)
        prepared: list[dict[str, Any]] = []
        for index, clip in enumerate(clips):
            asset = get_asset(workspace_id, project_id, clip.get("asset_id"), verify_file=True)
            expected_type = "video" if clip["clip_type"] == "video" else "image"
            if asset.get("asset_type") != expected_type:
                raise WorkspaceError(f"Asset clip timeline harus bertipe {expected_type}")
            suffix = Path(str(asset.get("file_name", "input"))).suffix.lower()
            input_path = tmp_dir / f"source{index}{suffix if suffix and len(suffix) <= 12 else '.bin'}"
            _copy_asset_input(workspace_id, project_id, asset, input_path)
            probe = _probe(input_path)
            source_width, source_height = _probe_dimensions(probe)
            source_in_ms = clip.get("source_in_ms", 0) or 0
            source_out_ms = clip.get("source_out_ms")
            if clip["clip_type"] == "video":
                source_duration = _probe_duration(probe)
                if not 0 < source_duration <= MAX_DURATION_SECONDS:
                    raise WorkspaceError("Durasi sumber video clip timeline tidak valid")
                if source_in_ms / 1000.0 + clip["duration_ms"] / 1000.0 > source_duration + 0.05:
                    raise WorkspaceError("Rentang sumber clip melebihi durasi Media Asset")
                if source_out_ms is not None and source_in_ms + clip["duration_ms"] > source_out_ms:
                    raise WorkspaceError("Durasi clip melebihi rentang sumber clip")
            prepared.append({
                "clip": clip, "asset": asset, "probe": probe,
                "source_width": source_width, "source_height": source_height,
            })
        out_width, out_height = _resolve_timeline_dimensions(
            width, height, settings, prepared[0]["probe"],
        )
        if preview and (out_width > PREVIEW_MAX_DIMENSION or out_height > PREVIEW_MAX_DIMENSION):
            scale = min(PREVIEW_MAX_DIMENSION / out_width, PREVIEW_MAX_DIMENSION / out_height)
            out_width = max(2, (int(out_width * scale) // 2) * 2)
            out_height = max(2, (int(out_height * scale) // 2) * 2)
        if deliverable == "image":
            clip_index = next(
                i for i, item in enumerate(prepared)
                if item["clip"]["start_ms"] <= still_time < item["clip"]["start_ms"] + item["clip"]["duration_ms"]
            )
            item = prepared[clip_index]
            frame = _render_clip_frame(
                workspace_id, project_id, item["clip"], tmp_dir, "still",
                out_width, out_height, background, still_time,
            )
            overlay_items, media_overlay_count, text_overlay_count, overlay_track_count = _frame_overlay_items(
                workspace_id, project_id, tracks, base_track, tmp_dir,
                out_width, out_height, still_time, cursor,
            )
            if overlay_items:
                composited = _composite_frame(
                    frame["path"], overlay_items, tmp_dir, "still", out_width, out_height,
                )
                frame["path"] = composited["path"]
                frame["width"] = composited["width"]
                frame["height"] = composited["height"]
                frame["size_bytes"] = composited["size_bytes"]
                frame["sha256"] = composited["sha256"]
            overlay_records = _frame_overlay_records(overlay_items, still_time)
            visual_track_count = 1 + overlay_track_count
            output_title = (
                f"Preview Still {edit_title}" if preview else f"Still {edit_title}"
            )[:240]
            asset = import_asset(
                workspace_id, project_id, str(frame["path"]), output_title, asset_type="image",
                description=f"Frame {still_time} ms Edit Project {edit['id']} revisi {edit.get('revision')}",
            )
            qc = {
                "passed": True, "size_bytes": frame["size_bytes"], "sha256": frame["sha256"],
                "width": frame["width"], "height": frame["height"],
                "duration_seconds": 0.0, "clip_count": 1,
                "overlay_count": media_overlay_count, "text_count": text_overlay_count,
                "visual_track_count": visual_track_count,
                "transition_count": 0, "has_audio": False, "audio_expected": False,
                "audio_source_count": 0, "video_codec": "png", "stream_count": 1,
                "still_time_ms": still_time,
            }
            record = {
                "schema_version": 1, "id": render_id, "kind": TIMELINE_RENDER_KIND,
                "workspace_id": workspace_id, "project_id": project_id,
                "operation": "timeline_still", "edit_project_id": edit["id"],
                "edit_title": edit_title, "rendered_revision": edit.get("revision"),
                "deliverable_type": "image", "preview": bool(preview),
                "preview_duration_ms": preview_ms,
                "settings": {"width": out_width, "height": out_height, "background": background},
                "still_time_ms": still_time,
                "visual_track_count": visual_track_count,
                "overlay_count": media_overlay_count, "text_count": text_overlay_count,
                "transition_count": 0, "overlays": overlay_records,
                "clips": [{
                    "track_id": base_track.get("id", ""), "clip_id": item["clip"].get("id", ""),
                    "clip_type": item["clip"]["clip_type"], "asset_id": item["asset"]["id"],
                    "start_ms": item["clip"]["start_ms"], "duration_ms": item["clip"]["duration_ms"],
                    "source_in_ms": item["clip"].get("source_in_ms", 0) or 0,
                    "source_out_ms": item["clip"].get("source_out_ms"),
                    "frame_time_ms": frame["frame_time_ms"],
                }],
                "audio_included": False, "audio_sources": [],
                "limitations": [
                    "Render still menghasilkan satu gambar PNG dari clip visual dasar pada still_time_ms.",
                    "Overlay media dan lapisan teks yang aktif pada still_time_ms ikut dikomposisikan; keyframe scale dan teks belum dijalankan.",
                    "Overlay video diambil pada frame sumber yang sesuai waktu still.",
                ] + (["Preview dibatasi resolusi 640 px; bukan hasil final."] if preview else []),
                "output": {
                    "asset_id": asset["id"], "title": asset["title"],
                    "asset_type": asset["asset_type"], "mime_type": asset.get("mime_type", ""),
                    "size_bytes": asset["size_bytes"], "sha256": asset["sha256"],
                },
                "qc": qc, "created_at": _now(),
            }
            _write_render_record(root, record)
            return record
        # carousel: one still slide per base visual clip, bundled in a deterministic ZIP.
        slides: list[dict[str, Any]] = []
        overlay_records: list[dict[str, Any]] = []
        overlay_clip_ids: set[str] = set()
        overlay_track_ids: set[str] = set()
        text_clip_ids: set[str] = set()
        for index, item in enumerate(prepared):
            clip = item["clip"]
            frame_abs_ms = int(clip["start_ms"]) + int(clip["duration_ms"]) // 2
            frame = _render_clip_frame(
                workspace_id, project_id, clip, tmp_dir, f"slide-{index + 1:02d}",
                out_width, out_height, background, frame_abs_ms,
            )
            overlay_items, _media_count, _text_count, _track_count = _frame_overlay_items(
                workspace_id, project_id, tracks, base_track, tmp_dir,
                out_width, out_height, frame_abs_ms, cursor,
            )
            if overlay_items:
                composited = _composite_frame(
                    frame["path"], overlay_items, tmp_dir, f"slide-{index + 1:02d}",
                    out_width, out_height,
                )
                frame["path"] = composited["path"]
                frame["width"] = composited["width"]
                frame["height"] = composited["height"]
                frame["size_bytes"] = composited["size_bytes"]
                frame["sha256"] = composited["sha256"]
            for record_item in _frame_overlay_records(overlay_items, frame_abs_ms, slide_index=index + 1):
                overlay_records.append(record_item)
                if record_item["kind"] == "text":
                    text_clip_ids.add(record_item["clip_id"])
                else:
                    overlay_clip_ids.add(record_item["clip_id"])
                overlay_track_ids.add(record_item["track_id"])
            slide_asset = import_asset(
                workspace_id, project_id, str(frame["path"]),
                f"Slide {index + 1} {edit_title}"[:240], asset_type="image",
                description=f"Slide carousel {index + 1} Edit Project {edit['id']} revisi {edit.get('revision')}",
            )
            slides.append({
                "index": index + 1, "clip_id": clip.get("id", ""),
                "source_asset_id": item["asset"]["id"], "slide_asset_id": slide_asset["id"],
                "start_ms": clip["start_ms"], "duration_ms": clip["duration_ms"],
                "frame_time_ms": frame_abs_ms, "width": frame["width"], "height": frame["height"],
                "size_bytes": frame["size_bytes"], "sha256": frame["sha256"],
                "_path": frame["path"],
            })
        manifest = {
            "kind": "csnext_carousel", "title": edit_title,
            "edit_project_id": edit["id"], "revision": edit.get("revision"),
            "width": out_width, "height": out_height, "slide_count": len(slides),
            "slides": [{k: v for k, v in slide.items() if not k.startswith("_")} for slide in slides],
        }
        zip_path = tmp_dir / "carousel.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for slide in slides:
                info = zipfile.ZipInfo(
                    f"slides/slide-{slide['index']:02d}.png", date_time=(1980, 1, 1, 0, 0, 0),
                )
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive.writestr(info, Path(slide["_path"]).read_bytes())
            info = zipfile.ZipInfo("manifest.json", date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8"))
        output_title = (f"Preview Carousel {edit_title}" if preview else f"Carousel {edit_title}")[:240]
        asset = import_asset(
            workspace_id, project_id, str(zip_path), output_title, asset_type="project_file",
            description=f"Arsip carousel Edit Project {edit['id']} revisi {edit.get('revision')}: {len(slides)} slide",
        )
        zip_sha = _sha256_file(zip_path)
        public_slides = [{k: v for k, v in slide.items() if not k.startswith("_")} for slide in slides]
        visual_track_count = 1 + len(overlay_track_ids)
        qc = {
            "passed": True, "size_bytes": zip_path.stat().st_size, "sha256": zip_sha,
            "width": out_width, "height": out_height,
            "duration_seconds": cursor / 1000.0, "clip_count": len(prepared),
            "slide_count": len(public_slides),
            "overlay_count": len(overlay_clip_ids), "text_count": len(text_clip_ids),
            "visual_track_count": visual_track_count,
            "transition_count": 0, "has_audio": False, "audio_expected": False,
            "audio_source_count": 0, "video_codec": "png", "stream_count": len(slides),
        }
        record = {
            "schema_version": 1, "id": render_id, "kind": TIMELINE_RENDER_KIND,
            "workspace_id": workspace_id, "project_id": project_id,
            "operation": "timeline_carousel", "edit_project_id": edit["id"],
            "edit_title": edit_title, "rendered_revision": edit.get("revision"),
            "deliverable_type": "carousel", "preview": bool(preview),
            "preview_duration_ms": preview_ms,
            "settings": {"width": out_width, "height": out_height, "background": background},
            "slide_count": len(public_slides), "slides": public_slides,
            "visual_track_count": visual_track_count,
            "overlay_count": len(overlay_clip_ids), "text_count": len(text_clip_ids),
            "transition_count": 0, "overlays": overlay_records,
            "clips": [{
                "track_id": base_track.get("id", ""), "clip_id": slide["clip_id"],
                "clip_type": prepared[slide["index"] - 1]["clip"]["clip_type"],
                "asset_id": slide["source_asset_id"], "start_ms": slide["start_ms"],
                "duration_ms": slide["duration_ms"],
            } for slide in public_slides],
            "audio_included": False, "audio_sources": [],
            "limitations": [
                "Render carousel menghasilkan satu slide PNG per clip visual dasar di tengah clip, dalam satu arsip ZIP.",
                "Overlay media dan lapisan teks yang aktif pada waktu tengah tiap slide ikut dikomposisikan; keyframe scale dan teks belum dijalankan.",
                "Tiap slide juga diimpor sebagai Media Asset gambar terpisah.",
            ] + (["Preview dibatasi resolusi 640 px; bukan hasil final."] if preview else []),
            "output": {
                "asset_id": asset["id"], "title": asset["title"],
                "asset_type": asset["asset_type"], "mime_type": asset.get("mime_type", ""),
                "size_bytes": asset["size_bytes"], "sha256": asset["sha256"],
            },
            "qc": qc, "created_at": _now(),
        }
        _write_render_record(root, record)
        return record


def render_edit_project(
    workspace_id: str, project_id: str, edit_id: Any, *, width: Any = None, height: Any = None,
    preview: bool = False, preview_duration_ms: Any = None, still_time_ms: Any = None,
) -> dict[str, Any]:
    """Render one Edit Project timeline to a new asset.

    Video deliverables use one contiguous video/image base track rendered in
    sequence. Adjacent base clips may use transition_out/transition_in for xfade
    crossfades. Higher enabled visual tracks are composited as overlays
    (images/graphics/video) or timed text/caption layers. Base video audio and
    audio tracks are mixed. Audio deliverables mix the enabled audio tracks to
    one AAC file. Image deliverables render one PNG frame, carousel renders one
    PNG per base clip in a ZIP, and document renders a Markdown document. Output
    is imported as a new asset.
    """
    from engine.editing import get_edit_project

    edit = get_edit_project(workspace_id, project_id, edit_id)
    if edit.get("status") == "archived":
        raise WorkspaceError("Edit Project yang diarsipkan tidak dapat dirender")
    data = edit.get("data") if isinstance(edit.get("data"), dict) else {}
    if not isinstance(preview, bool):
        raise WorkspaceError("preview harus berupa boolean")
    preview_ms = _preview_duration(preview_duration_ms) if preview else None
    deliverable = data.get("deliverable_type", "video")
    if deliverable not in SUPPORTED_TIMELINE_DELIVERABLES:
        raise WorkspaceError(
            "Render timeline hanya mendukung deliverable video, audio, image, carousel, atau document"
        )
    if preview and deliverable in {"video", "audio"}:
        data = _preview_timeline_data(data, preview_ms)
    tracks = data.get("tracks") if isinstance(data.get("tracks"), list) else []
    if deliverable in NONVIDEO_DELIVERABLES:
        return _render_nonvideo_deliverable(
            workspace_id, project_id, edit, data, deliverable=deliverable,
            preview=preview, preview_ms=preview_ms, width=width, height=height,
            still_time_ms=still_time_ms,
        )
    if deliverable == "audio":
        audio_tracks = [
            track for track in tracks
            if isinstance(track, dict) and track.get("track_type") == "audio"
            and track.get("enabled", True) and not track.get("muted", False) and track.get("clips")
        ]
        if not audio_tracks:
            raise WorkspaceError("Edit Project audio belum memiliki track audio aktif")
        if any(
            isinstance(track, dict) and track.get("track_type") != "audio"
            and track.get("clips") and not track.get("muted", False)
            for track in tracks
        ):
            raise WorkspaceError("Timeline audio tidak boleh memuat track visual aktif")
        audio_specs: list[tuple[dict[str, Any], str]] = []
        timeline_end_ms = 0
        for audio_track in audio_tracks:
            track_clips = sorted(
                [clip for clip in audio_track.get("clips", []) if isinstance(clip, dict)],
                key=lambda clip: clip.get("start_ms", 0),
            )
            cursor_ms = 0
            for clip in track_clips:
                if clip.get("clip_type") != "audio":
                    raise WorkspaceError("Track audio hanya boleh berisi clip audio untuk render timeline")
                if clip.get("start_ms") != cursor_ms:
                    raise WorkspaceError("Timeline audio harus kontigu mulai 0 detik pada setiap track")
                duration_ms = clip.get("duration_ms")
                if isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 1:
                    raise WorkspaceError("Durasi clip timeline tidak valid")
                cursor_ms += duration_ms
                audio_specs.append((clip, audio_track.get("id", "")))
            timeline_end_ms = max(timeline_end_ms, cursor_ms)
        if not audio_specs:
            raise WorkspaceError("Track audio tidak memiliki clip audio")
        audio_clips = [clip for clip, _track_id in audio_specs]
        expected_duration = timeline_end_ms / 1000.0
        if expected_duration > MAX_DURATION_SECONDS:
            raise WorkspaceError("Durasi timeline melebihi batas render")
        if len(audio_clips) > MAX_TIMELINE_CLIPS:
            raise WorkspaceError(f"Render timeline maksimal {MAX_TIMELINE_CLIPS} clip")
        settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
        if "frame_rate" in settings:
            raise WorkspaceError("Edit Project audio tidak boleh memakai frame_rate")
        loudness_target = settings.get("loudness_target_lufs")
        if loudness_target is not None:
            if (
                isinstance(loudness_target, bool) or not isinstance(loudness_target, (int, float))
                or loudness_target != loudness_target or not -40.0 <= float(loudness_target) <= -5.0
            ):
                raise WorkspaceError("loudness_target_lufs timeline tidak valid")
            loudness_target = float(loudness_target)
        ducking = settings.get("ducking") if isinstance(settings.get("ducking"), dict) else None
        clip_track_ids: dict[str, str] = {}
        for audio_track in audio_tracks:
            for raw_clip in audio_track.get("clips", []):
                if isinstance(raw_clip, dict):
                    clip_track_ids[raw_clip.get("id")] = audio_track.get("id", "")
        root = _render_root(workspace_id, project_id, create=True)
        render_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory(prefix="csnext-audio-") as tmp:
            tmp_dir = Path(tmp)
            prepared_audio = [
                _prepare_audio_clip(
                    workspace_id, project_id, clip, tmp_dir, index, limit_ms=timeline_end_ms,
                )
                for index, (clip, _track_id) in enumerate(audio_specs)
            ]
            filters: list[str] = []
            entries: list[dict[str, str]] = []
            for index, item in enumerate(prepared_audio):
                clip = item["clip"]
                filters.append(_audio_chain(
                    index, clip["duration_ms"] / 1000.0,
                    (clip.get("source_in_ms", 0) or 0) / 1000.0, clip["start_ms"], clip,
                ))
                entries.append({
                    "label": f"a{index}", "track_id": audio_specs[index][1],
                })
            ducking_info = _mix_audio_entries(
                entries, expected_duration, ducking, loudness_target, filters,
            )
            command = [_binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
            for item in prepared_audio:
                command.extend(["-i", str(item["path"])])
            output_path = tmp_dir / "output.m4a"
            command.extend([
                "-filter_complex", ";".join(filters), "-map", "[aout]",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output_path),
            ])
            rendered = _run(command, timeout=RENDER_TIMEOUT_SECONDS)
            if rendered.returncode != 0 or not output_path.is_file():
                raise WorkspaceError("FFmpeg gagal merender audio timeline")
            probe = _probe(output_path)
            qc = _evaluate_timeline_qc(
                output_path, width=0, height=0, expected_duration=expected_duration,
                clip_count=len(audio_clips), probe=probe, audio_expected=True,
                audio_source_count=len(audio_clips), loudness_target_lufs=loudness_target,
            )
            asset_title = (
                f"Preview Audio {edit.get('title', 'Edit Project')}" if preview
                else f"Audio {edit.get('title', 'Edit Project')}"
            )
            asset = import_asset(
                workspace_id, project_id, str(output_path),
                asset_title[:240],
                asset_type="audio",
                description=(
                    f"Preview audio {preview_ms} ms Edit Project {edit['id']} revisi {edit.get('revision')}"
                    if preview else f"Hasil render audio Edit Project {edit['id']} revisi {edit.get('revision')}"
                ),
            )
        record = {
            "schema_version": 1,
            "id": render_id,
            "kind": TIMELINE_RENDER_KIND,
            "workspace_id": workspace_id,
            "project_id": project_id,
            "operation": "timeline_audio",
            "edit_project_id": edit["id"],
            "edit_title": edit.get("title", ""),
            "rendered_revision": edit.get("revision"),
            "deliverable_type": "audio",
            "settings": {},
            "visual_track_count": 0,
            "overlay_count": 0,
            "text_count": 0,
            "transition_count": 0,
            "overlays": [],
            "clips": [
                {"track_id": clip_track_ids.get(clip.get("id"), ""), "clip_id": clip.get("id", ""),
                 "clip_type": "audio", "asset_id": "", "start_ms": clip.get("start_ms", 0),
                 "duration_ms": clip.get("duration_ms", 0),
                 "source_in_ms": clip.get("source_in_ms", 0) or 0,
                 "source_out_ms": clip.get("source_out_ms")}
                for clip in audio_clips
            ],
            "audio_included": True,
            "audio_source_count": len(audio_clips),
            "audio_mix": {"ducking": ducking_info, "loudness_target_lufs": loudness_target},
            "preview": bool(preview),
            "preview_duration_ms": preview_ms,
            "limitations": [
                "Render audio hanya memisahkan stream audio dan tidak menghasilkan stream video.",
                "Keyframe gain_db per clip dijalankan; transisi dan compositing visual tidak berlaku untuk audio.",
            ] + (["Preview dibatasi durasi dan kualitas draf; bukan hasil final."] if preview else []),
            "output": {
                "asset_id": asset["id"],
                "title": asset["title"],
                "asset_type": asset["asset_type"],
                "mime_type": asset.get("mime_type", ""),
                "size_bytes": asset["size_bytes"],
                "sha256": asset["sha256"],
            },
            "qc": qc,
            "created_at": _now(),
        }
        _write_render_record(root, record)
        return record

    visual_types = {"video", "image"}
    overlay_types = {"video", "image", "graphics", "text", "captions"}
    base_candidates = [
        track for track in tracks
        if isinstance(track, dict) and track.get("track_type") in visual_types
        and track.get("enabled", True) and track.get("clips")
    ]
    if not base_candidates:
        raise WorkspaceError("Edit Project belum memiliki clip visual untuk dirender")
    base_candidates.sort(key=lambda item: item.get("order", 0))
    track = base_candidates[0]
    overlay_tracks = [
        item for item in tracks
        if isinstance(item, dict) and item is not track and item.get("track_type") in overlay_types
        and item.get("enabled", True) and item.get("clips")
    ]
    overlay_tracks.sort(key=lambda item: (item.get("order", 0), str(item.get("id", ""))))
    clips = sorted(
        [clip for clip in track["clips"] if isinstance(clip, dict)],
        key=lambda clip: clip.get("start_ms", 0),
    )
    if not clips:
        raise WorkspaceError("Track visual tidak memiliki clip video atau gambar")
    if any(clip.get("clip_type") not in {"video", "image"} for clip in clips):
        raise WorkspaceError("Track visual dasar hanya mendukung clip video atau gambar")
    if len(clips) > MAX_TIMELINE_CLIPS:
        raise WorkspaceError(f"Render timeline maksimal {MAX_TIMELINE_CLIPS} clip")
    cursor = 0
    for clip in clips:
        if clip.get("start_ms") != cursor:
            raise WorkspaceError("Timeline harus kontigu mulai 0 detik: clip tidak boleh tumpang tindih atau memiliki celah")
        duration_ms = clip.get("duration_ms")
        if isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 1:
            raise WorkspaceError("Durasi clip timeline tidak valid")
        cursor += duration_ms
    # Detect per-boundary transitions between base clips.
    boundary_transitions: list[float] = []
    for i in range(len(clips) - 1):
        transition = None
        if isinstance(clips[i].get("transition_out"), dict):
            transition = clips[i].get("transition_out")
        elif isinstance(clips[i + 1].get("transition_in"), dict):
            transition = clips[i + 1].get("transition_in")
        td = 0.0
        if isinstance(transition, dict):
            raw_td = transition.get("duration_ms", 0)
            if isinstance(raw_td, bool) or not isinstance(raw_td, int) or raw_td < 1:
                raise WorkspaceError("Durasi transisi tidak valid")
            td = raw_td / 1000.0
            if td > clips[i]["duration_ms"] / 1000.0 or td > clips[i + 1]["duration_ms"] / 1000.0:
                raise WorkspaceError("Durasi transisi melebihi durasi clip")
        boundary_transitions.append(td)
    has_transitions = any(td > 0 for td in boundary_transitions)
    transition_count = sum(1 for td in boundary_transitions if td > 0)
    base_new_start_ms: list[int] = [0]
    for i in range(1, len(clips)):
        td_ms = int(round(boundary_transitions[i - 1] * 1000.0))
        base_new_start_ms.append(base_new_start_ms[-1] + clips[i - 1]["duration_ms"] - td_ms)
    orig_start_ms: list[int] = [0]
    for i in range(1, len(clips)):
        orig_start_ms.append(orig_start_ms[-1] + clips[i - 1]["duration_ms"])

    def _map_timeline_time(value_ms: int) -> int:
        if not clips:
            return value_ms
        for i in range(len(clips)):
            o_start = orig_start_ms[i]
            o_end = o_start + clips[i]["duration_ms"]
            if value_ms < o_end or i == len(clips) - 1:
                return base_new_start_ms[i] + (value_ms - o_start)
        return base_new_start_ms[-1] + clips[-1]["duration_ms"]
    transition_total_ms = int(round(sum(boundary_transitions) * 1000.0))
    expected_duration = (cursor - transition_total_ms) / 1000.0
    if expected_duration <= 0:
        raise WorkspaceError("Durasi timeline setelah transisi tidak valid")
    if expected_duration > MAX_DURATION_SECONDS:
        raise WorkspaceError("Durasi timeline melebihi batas render")
    settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    frame_rate = settings.get("frame_rate", 30.0)
    if isinstance(frame_rate, bool) or not isinstance(frame_rate, (int, float)) or not 1 <= frame_rate <= 240:
        raise WorkspaceError("frame_rate timeline tidak valid")
    background = settings.get("background", "black")
    if not isinstance(background, str) or not BACKGROUND_PATTERN.match(background):
        raise WorkspaceError("Warna latar timeline tidak valid")
    loudness_target = settings.get("loudness_target_lufs")
    if loudness_target is not None:
        if (
            isinstance(loudness_target, bool) or not isinstance(loudness_target, (int, float))
            or loudness_target != loudness_target or not -40.0 <= float(loudness_target) <= -5.0
        ):
            raise WorkspaceError("loudness_target_lufs timeline tidak valid")
        loudness_target = float(loudness_target)
    ducking = settings.get("ducking") if isinstance(settings.get("ducking"), dict) else None
    requested_width = width if width is not None else settings.get("width")
    requested_height = height if height is not None else settings.get("height")
    if requested_width is not None:
        _even_dimension(requested_width, "Lebar")
    if requested_height is not None:
        _even_dimension(requested_height, "Tinggi")

    audio_tracks = [
        item for item in tracks
        if isinstance(item, dict) and item.get("track_type") == "audio"
        and item.get("enabled", True) and not item.get("muted", False) and item.get("clips")
    ]
    visual_muted = bool(track.get("muted", False))

    root = _render_root(workspace_id, project_id, create=True)
    render_id = str(uuid.uuid4())
    with tempfile.TemporaryDirectory(prefix="csnext-timeline-") as tmp:
        tmp_dir = Path(tmp)
        prepared: list[dict[str, Any]] = []
        for index, clip in enumerate(clips):
            asset = get_asset(workspace_id, project_id, clip.get("asset_id"), verify_file=True)
            expected_type = "video" if clip["clip_type"] == "video" else "image"
            if asset.get("asset_type") != expected_type:
                raise WorkspaceError(f"Asset clip timeline harus bertipe {expected_type}")
            suffix = Path(str(asset.get("file_name", "input"))).suffix.lower()
            input_path = tmp_dir / f"clip{index}{suffix if suffix and len(suffix) <= 12 else '.bin'}"
            _copy_asset_input(workspace_id, project_id, asset, input_path)
            probe = _probe(input_path)
            source_width, source_height = _probe_dimensions(probe)
            source_in_ms = clip.get("source_in_ms", 0) or 0
            source_out_ms = clip.get("source_out_ms")
            if clip["clip_type"] == "video":
                source_duration = _probe_duration(probe)
                if not 0 < source_duration <= MAX_DURATION_SECONDS:
                    raise WorkspaceError("Durasi sumber video clip timeline tidak valid")
                start_seconds = source_in_ms / 1000.0
                clip_seconds = clip["duration_ms"] / 1000.0
                if start_seconds + clip_seconds > source_duration + 0.05:
                    raise WorkspaceError("Rentang sumber clip melebihi durasi Media Asset")
                if source_out_ms is not None and source_in_ms + clip["duration_ms"] > source_out_ms:
                    raise WorkspaceError("Durasi clip melebihi rentang sumber clip")
            prepared.append({
                "clip": clip, "asset": asset, "path": input_path, "probe": probe,
                "source_width": source_width, "source_height": source_height,
                "has_audio_stream": clip["clip_type"] == "video" and any(
                    isinstance(item, dict) and item.get("codec_type") == "audio"
                    for item in probe.get("streams", [])
                ),
            })
        prepared_audio: list[dict[str, Any]] = []
        for audio_track in audio_tracks:
            for raw_clip in audio_track.get("clips", []):
                item = _prepare_audio_clip(
                    workspace_id, project_id, raw_clip, tmp_dir, len(prepared_audio),
                    limit_ms=cursor,
                )
                item["track_id"] = audio_track.get("id", "")
                prepared_audio.append(item)
        out_width, out_height = _resolve_timeline_dimensions(
            width, height, settings, prepared[0]["probe"]
        )
        if preview and (out_width > PREVIEW_MAX_DIMENSION or out_height > PREVIEW_MAX_DIMENSION):
            scale = min(PREVIEW_MAX_DIMENSION / out_width, PREVIEW_MAX_DIMENSION / out_height)
            out_width = max(2, (int(out_width * scale) // 2) * 2)
            out_height = max(2, (int(out_height * scale) // 2) * 2)
        overlay_items: list[dict[str, Any]] = []
        for overlay_track in overlay_tracks:
            overlay_clips = sorted(
                [clip for clip in overlay_track.get("clips", []) if isinstance(clip, dict)],
                key=lambda clip: clip.get("start_ms", 0),
            )
            for clip in overlay_clips:
                clip_type = clip.get("clip_type")
                start_ms = clip.get("start_ms")
                duration_ms = clip.get("duration_ms")
                if isinstance(start_ms, bool) or not isinstance(start_ms, int) or start_ms < 0:
                    raise WorkspaceError("Posisi awal clip overlay tidak valid")
                if isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 1:
                    raise WorkspaceError("Durasi clip overlay tidak valid")
                if start_ms + duration_ms > cursor:
                    raise WorkspaceError("Clip overlay berada di luar durasi timeline")
                if clip_type == "text":
                    _clip_keyframes(clip, {}, duration_ms)
                    params = _text_overlay_params(clip, out_height)
                    pixel_x = max(0, min(out_width - 1, round(params["x"] * out_width)))
                    pixel_y = max(0, min(out_height - 1, round(params["y"] * out_height)))
                    overlay_items.append({
                        "kind": "text", "clip": clip, "track_id": overlay_track.get("id", ""),
                        "start_ms": _map_timeline_time(int(start_ms)), "duration_ms": duration_ms,
                        **params, "pixel_x": pixel_x, "pixel_y": pixel_y,
                    })
                    continue
                if clip_type not in {"video", "image", "graphic"}:
                    raise WorkspaceError(f"Jenis clip overlay {clip_type} tidak didukung untuk render")
                if clip.get("asset_id") is None:
                    raise WorkspaceError("Clip overlay media wajib terhubung ke Media Asset")
                asset = get_asset(workspace_id, project_id, clip.get("asset_id"), verify_file=True)
                expected_type = "video" if clip_type == "video" else "image"
                if asset.get("asset_type") != expected_type:
                    raise WorkspaceError(f"Asset clip overlay harus bertipe {expected_type}")
                index = len(prepared) + len(overlay_items)
                suffix = Path(str(asset.get("file_name", "input"))).suffix.lower()
                input_path = tmp_dir / f"overlay{index}{suffix if suffix and len(suffix) <= 12 else '.bin'}"
                _copy_asset_input(workspace_id, project_id, asset, input_path)
                probe = _probe(input_path)
                source_width, source_height = _probe_dimensions(probe)
                source_in_ms = clip.get("source_in_ms", 0) or 0
                if clip_type == "video":
                    source_duration = _probe_duration(probe)
                    if not 0 < source_duration <= MAX_DURATION_SECONDS:
                        raise WorkspaceError("Durasi sumber video clip overlay tidak valid")
                    if source_in_ms / 1000.0 + duration_ms / 1000.0 > source_duration + 0.05:
                        raise WorkspaceError("Rentang sumber clip overlay melebihi durasi Media Asset")
                    source_out_ms = clip.get("source_out_ms")
                    if source_out_ms is not None and source_in_ms + duration_ms > source_out_ms:
                        raise WorkspaceError("Durasi clip overlay melebihi rentang sumber clip")
                scale, x, y, opacity = _overlay_params(clip)
                overlay_keyframes = _clip_keyframes(
                    clip, {"x": (0.0, 1.0), "y": (0.0, 1.0), "opacity": (0.0, 1.0)}, duration_ms,
                )
                overlay_width = int(round(out_width * scale))
                if overlay_width % 2:
                    overlay_width += 1
                overlay_width = max(2, min(out_width, overlay_width))
                overlay_height = int(round(overlay_width * source_height / source_width))
                if overlay_height % 2:
                    overlay_height += 1
                overlay_height = max(2, min(out_height, overlay_height))
                has_audio_stream = clip_type == "video" and any(
                    isinstance(st, dict) and st.get("codec_type") == "audio"
                    for st in probe.get("streams", [])
                )
                overlay_items.append({
                    "kind": "media", "clip_type": clip_type, "clip": clip,
                    "asset": asset, "path": input_path, "track_id": overlay_track.get("id", ""),
                    "start_ms": _map_timeline_time(int(start_ms)), "duration_ms": duration_ms, "source_in_ms": source_in_ms,
                    "has_audio_stream": has_audio_stream,
                    "scale": scale, "x": x, "y": y, "opacity": opacity,
                    "keyframes": overlay_keyframes,
                    "overlay_width": overlay_width, "overlay_height": overlay_height,
                    "pixel_x": max(0, min(out_width - overlay_width, round(x * out_width))),
                    "pixel_y": max(0, min(out_height - overlay_height, round(y * out_height))),
                })
        if len(overlay_items) > MAX_TIMELINE_CLIPS:
            raise WorkspaceError(f"Render timeline maksimal {MAX_TIMELINE_CLIPS} clip overlay")

        command = [
            _binary(FFMPEG_ENV, "ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        ]
        filters: list[str] = []
        concat_inputs = ""
        for index, item in enumerate(prepared):
            clip = item["clip"]
            clip_seconds = clip["duration_ms"] / 1000.0
            if clip["clip_type"] == "image":
                command.extend(["-loop", "1", "-t", f"{clip_seconds:.3f}", "-i", str(item["path"])])
                chain = "setpts=PTS-STARTPTS"
            else:
                command.extend(["-i", str(item["path"])])
                start_seconds = (clip.get("source_in_ms", 0) or 0) / 1000.0
                chain = f"trim=start={start_seconds:.3f}:duration={clip_seconds:.3f},setpts=PTS-STARTPTS"
            chain += (
                f",scale={out_width}:{out_height}:force_original_aspect_ratio=decrease"
                f",pad={out_width}:{out_height}:(ow-iw)/2:(oh-ih)/2:color={background}"
                f",fps={float(frame_rate):g},format=yuv420p,setsar=1"
            )
            filters.append(f"[{index}:v]{chain}[v{index}]")
            concat_inputs += f"[v{index}]"
        if has_transitions:
            current = "[v0]"
            cumulative = clips[0]["duration_ms"] / 1000.0
            for i in range(1, len(prepared)):
                td = boundary_transitions[i - 1]
                xfade_name = "fade"
                transition_obj = None
                if isinstance(clips[i - 1].get("transition_out"), dict):
                    transition_obj = clips[i - 1].get("transition_out")
                elif isinstance(clips[i].get("transition_in"), dict):
                    transition_obj = clips[i].get("transition_in")
                if isinstance(transition_obj, dict):
                    xfade_name = str(transition_obj.get("type", "fade"))
                offset = cumulative - td
                if offset < 0:
                    offset = 0.0
                filters.append(
                    f"{current}[v{i}]xfade=transition={xfade_name}:duration={td:.3f}:offset={offset:.3f}[xf{i}]"
                )
                current = f"[xf{i}]"
                cumulative = cumulative + clips[i]["duration_ms"] / 1000.0 - td
            filters.append(f"{current}null[basev]" if False else f"{current}copy[basev]")
        else:
            filters.append(f"{concat_inputs}concat=n={len(prepared)}:v=1:a=0[basev]")
        next_input = len(prepared)
        for item in overlay_items:
            if item["kind"] != "media":
                continue
            item["input_index"] = next_input
            next_input += 1
            dur_seconds = item["duration_ms"] / 1000.0
            if item["clip_type"] == "image":
                command.extend(["-loop", "1", "-t", f"{dur_seconds:.3f}", "-i", str(item["path"])])
            else:
                command.extend(["-i", str(item["path"])])
        current_label = "basev"
        mix_index = 0
        for item in overlay_items:
            if item["kind"] != "media":
                continue
            index = item["input_index"]
            dur_seconds = item["duration_ms"] / 1000.0
            start_seconds = item["start_ms"] / 1000.0
            end_seconds = start_seconds + dur_seconds
            if item["clip_type"] == "image":
                chain = "setpts=PTS-STARTPTS"
            else:
                source_start = (item.get("source_in_ms", 0) or 0) / 1000.0
                chain = f"trim=start={source_start:.3f}:duration={dur_seconds:.3f},setpts=PTS-STARTPTS"
            overlay_keyframes = item.get("keyframes") or {}
            opacity_frames = overlay_keyframes.get("opacity")
            if opacity_frames:
                opacity_expr = _keyframe_expr(opacity_frames, 0.0, "T")
                opacity_filter = (
                    f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*({opacity_expr})'"
                )
            else:
                opacity_filter = f"colorchannelmixer=aa={item['opacity']:.3f}"
            chain += (
                f",scale={item['overlay_width']}:{item['overlay_height']},format=rgba,"
                f"{opacity_filter},"
                f"setpts=PTS-STARTPTS+{start_seconds:.3f}/TB"
            )
            filters.append(f"[{index}:v]{chain}[ov{mix_index}]")
            x_frames = overlay_keyframes.get("x")
            y_frames = overlay_keyframes.get("y")
            if x_frames or y_frames:
                x_value = _keyframe_expr(x_frames, start_seconds, "t") if x_frames else f"{item['x']:.4f}"
                y_value = _keyframe_expr(y_frames, start_seconds, "t") if y_frames else f"{item['y']:.4f}"
                x_arg = f"max(0,min({out_width}-{item['overlay_width']},({x_value})*{out_width}))"
                y_arg = f"max(0,min({out_height}-{item['overlay_height']},({y_value})*{out_height}))"
                filters.append(
                    f"[{current_label}][ov{mix_index}]overlay=x='{x_arg}':y='{y_arg}':"
                    f"eof_action=pass:shortest=0:enable='between(t,{start_seconds:.3f},{end_seconds:.3f})'[mix{mix_index}]"
                )
            else:
                filters.append(
                    f"[{current_label}][ov{mix_index}]overlay=x={item['pixel_x']}:y={item['pixel_y']}:"
                    f"eof_action=pass:shortest=0:enable='between(t,{start_seconds:.3f},{end_seconds:.3f})'[mix{mix_index}]"
                )
            current_label = f"mix{mix_index}"
            mix_index += 1
        text_items = [item for item in overlay_items if item["kind"] == "text"]
        if text_items:
            ass_path = tmp_dir / "overlays.ass"
            ass_path.write_text(_build_ass_document(out_width, out_height, text_items), encoding="utf-8")
            ass_filter_path = str(ass_path).replace("\\", "\\\\").replace(":", "\\:")
            fonts_dir = os.environ.get("CSNEXT_FONTS_DIR", "").strip()
            ass_options = f"filename={ass_filter_path}"
            if fonts_dir:
                escaped_fonts = fonts_dir.replace("\\", "\\\\").replace(":", "\\:")
                ass_options += f":fontsdir={escaped_fonts}"
            filters.append(f"[{current_label}]ass={ass_options}[out]")
        else:
            filters.append(f"[{current_label}]null[out]")
        audio_labels: list[str] = []
        audio_entries: list[dict[str, str]] = []
        audio_sources: list[dict[str, Any]] = []

        for index, item in enumerate(prepared):
            if visual_muted or not item.get("has_audio_stream"):
                continue
            clip = item["clip"]
            start_seconds = (clip.get("source_in_ms", 0) or 0) / 1000.0
            clip_start_ms = base_new_start_ms[index]
            audio_filters_chain = _audio_chain(
                index, clip["duration_ms"] / 1000.0, start_seconds, clip_start_ms, clip
            )
            gain, fade_in, fade_out = _clip_audio_params(clip, clip["duration_ms"])
            filters.append(audio_filters_chain)
            audio_labels.append(f"[a{index}]")
            audio_entries.append({"label": f"a{index}", "track_id": track.get("id", "")})
            audio_sources.append({
                "kind": "video_clip", "track_id": track.get("id", ""),
                "clip_id": clip.get("id", ""), "asset_id": item["asset"]["id"],
                "start_ms": clip_start_ms, "duration_ms": clip["duration_ms"],
                "source_in_ms": clip.get("source_in_ms", 0) or 0,
                "gain_db": gain, "fade_in_ms": fade_in, "fade_out_ms": fade_out,
            })
        for offset, item in enumerate(prepared_audio):
            index = next_input + offset
            command.extend(["-i", str(item["path"])])
            clip = item["clip"]
            start_seconds = (clip.get("source_in_ms", 0) or 0) / 1000.0
            mapped_start_ms = _map_timeline_time(int(clip.get("start_ms", 0) or 0))
            filters.append(_audio_chain(
                index, clip["duration_ms"] / 1000.0, start_seconds, mapped_start_ms, clip
            ))
            gain, fade_in, fade_out = _clip_audio_params(clip, clip["duration_ms"])
            audio_labels.append(f"[a{index}]")
            audio_entries.append({"label": f"a{index}", "track_id": item["track_id"]})
            audio_sources.append({
                "kind": "audio_clip", "track_id": item["track_id"],
                "clip_id": clip.get("id", ""), "asset_id": item["asset"]["id"],
                "start_ms": mapped_start_ms, "duration_ms": clip["duration_ms"],
                "source_in_ms": clip.get("source_in_ms", 0) or 0,
                "gain_db": gain, "fade_in_ms": fade_in, "fade_out_ms": fade_out,
            })
        for item in overlay_items:
            if item.get("kind") != "media" or item.get("clip_type") != "video" or not item.get("has_audio_stream"):
                continue
            clip = item["clip"]
            index = item["input_index"]
            start_seconds = (item.get("source_in_ms", 0) or 0) / 1000.0
            delay_ms = int(item.get("start_ms", 0) or 0)
            filters.append(_audio_chain(
                index, item["duration_ms"] / 1000.0, start_seconds, delay_ms, clip
            ))
            gain, fade_in, fade_out = _clip_audio_params(clip, item["duration_ms"])
            audio_labels.append(f"[a{index}]")
            audio_entries.append({"label": f"a{index}", "track_id": item["track_id"]})
            audio_sources.append({
                "kind": "overlay_video_clip", "track_id": item["track_id"],
                "clip_id": clip.get("id", ""), "asset_id": item["asset"]["id"],
                "start_ms": delay_ms, "duration_ms": item["duration_ms"],
                "source_in_ms": item.get("source_in_ms", 0) or 0,
                "gain_db": gain, "fade_in_ms": fade_in, "fade_out_ms": fade_out,
            })
        audio_expected = bool(audio_labels)
        ducking_info = {"enabled": bool(ducking and ducking.get("enabled")), "applied": False}
        if audio_expected:
            ducking_info = _mix_audio_entries(
                audio_entries, expected_duration, ducking, loudness_target, filters,
            )
        output_path = tmp_dir / "output.mp4"
        command.extend(["-filter_complex", ";".join(filters), "-map", "[out]"])
        if audio_expected:
            command.extend([
                "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output_path),
            ])
        else:
            command.extend([
                "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-movflags", "+faststart", str(output_path),
            ])
        result = _run(command, timeout=RENDER_TIMEOUT_SECONDS)
        if result.returncode != 0 or not output_path.is_file():
            raise WorkspaceError("FFmpeg gagal merender timeline")
        probe = _probe(output_path)
        overlay_records = []
        for item in overlay_items:
            clip = item["clip"]
            base_record = {
                "track_id": item["track_id"], "clip_id": clip.get("id", ""),
                "start_ms": item["start_ms"], "duration_ms": item["duration_ms"],
            }
            if item["kind"] == "text":
                overlay_records.append({
                    **base_record, "kind": "text", "text": item["text"],
                    "font_size": item["font_size"], "font_color": item["font_color"],
                    "box": item["box"], "box_color": item["box_color"], "align": item["align"],
                    "x": item["x"], "y": item["y"], "opacity": item["opacity"],
                    "pixel_x": item["pixel_x"], "pixel_y": item["pixel_y"],
                })
            else:
                overlay_records.append({
                    **base_record, "kind": "media", "clip_type": item["clip_type"],
                    "asset_id": item["asset"]["id"], "source_in_ms": item["source_in_ms"],
                    "scale": item["scale"], "x": item["x"], "y": item["y"],
                    "opacity": item["opacity"], "width": item["overlay_width"],
                    "height": item["overlay_height"], "pixel_x": item["pixel_x"],
                    "pixel_y": item["pixel_y"],
                    "keyframed_properties": sorted(key for key in (item.get("keyframes") or {})),
                    "keyframe_count": sum(
                        len(frames) for frames in (item.get("keyframes") or {}).values()
                    ),
                })
        media_overlay_count = sum(1 for item in overlay_items if item["kind"] == "media")
        text_overlay_count = len(overlay_items) - media_overlay_count
        visual_track_count = 1 + sum(1 for item in overlay_tracks if item.get("clips"))
        qc = _evaluate_timeline_qc(
            output_path, width=out_width, height=out_height,
            expected_duration=expected_duration, clip_count=len(prepared), probe=probe,
            audio_expected=audio_expected, audio_source_count=len(audio_sources),
            overlay_count=media_overlay_count, text_count=text_overlay_count,
            visual_track_count=visual_track_count, transition_count=transition_count,
            loudness_target_lufs=loudness_target,
        )
        output_title = (
            f"Preview {edit.get('title', 'Edit Project')}" if preview
            else f"Timeline {edit.get('title', 'Edit Project')}"
        )[:240]
        output_asset = import_asset(
            workspace_id, project_id, str(output_path), output_title, asset_type="video",
            description=(
                f"Preview {preview_ms} ms Edit Project {edit['id']} revisi {edit.get('revision')}"
                if preview else f"Hasil render timeline Edit Project {edit['id']} revisi {edit.get('revision')}"
            ),
        )
    record = {
        "schema_version": 1,
        "id": render_id,
        "kind": TIMELINE_RENDER_KIND,
        "workspace_id": workspace_id,
        "project_id": project_id,
        "operation": "timeline_sequence",
        "edit_project_id": edit["id"],
        "edit_title": edit.get("title", ""),
        "rendered_revision": edit.get("revision"),
        "deliverable_type": "video",
        "preview": bool(preview),
        "preview_duration_ms": preview_ms,
        "settings": {"width": out_width, "height": out_height, "frame_rate": float(frame_rate), "background": background},
        "visual_track_count": visual_track_count,
        "overlay_count": media_overlay_count,
        "text_count": text_overlay_count,
        "transition_count": transition_count,
        "overlays": overlay_records,
        "clips": [
            {
                "track_id": track.get("id", ""),
                "clip_id": item["clip"].get("id", ""),
                "clip_type": item["clip"]["clip_type"],
                "asset_id": item["asset"]["id"],
                "start_ms": item["clip"]["start_ms"],
                "duration_ms": item["clip"]["duration_ms"],
                "source_in_ms": item["clip"].get("source_in_ms", 0) or 0,
                "source_out_ms": item["clip"].get("source_out_ms"),
            }
            for item in prepared
        ],
        "audio_included": bool(audio_expected and qc.get("has_audio")),
        "audio_sources": audio_sources,
        "audio_mix": {"ducking": ducking_info, "loudness_target_lufs": loudness_target},
        "limitations": [
            "Render timeline menggabungkan satu track visual dasar berurutan.",
            "Track visual di atasnya dikomposisikan sebagai overlay media (skala, posisi, opacity) atau lapisan teks/caption berbasis waktu.",
            "Audio dari clip video (termasuk overlay video) dan track audio yang tidak di-mute dicampur ke output dengan gain dan fade per clip; ducking dan target loudness mengikuti pengaturan edit.",
            "Keyframe dijalankan untuk x, y, dan opacity overlay media serta gain_db clip audio/video; keyframe scale dan teks belum dijalankan.",
        ] + (["Preview dibatasi durasi dan kualitas draf; bukan hasil final."] if preview else []),
        "output": {
            "asset_id": output_asset["id"],
            "title": output_asset["title"],
            "asset_type": output_asset["asset_type"],
            "mime_type": output_asset.get("mime_type", ""),
            "size_bytes": output_asset["size_bytes"],
            "sha256": output_asset["sha256"],
        },
        "qc": qc,
        "created_at": _now(),
    }
    _write_render_record(root, record)
    return record


def verify_timeline_render(workspace_id: str, project_id: str, render_id: Any) -> dict[str, Any]:
    from engine.editing import get_edit_project

    normalized_id = _render_id(render_id)
    root = _render_root(workspace_id, project_id)
    record, _ = _read_render(root, normalized_id, kind=TIMELINE_RENDER_KIND)
    if (
        record.get("workspace_id") != workspace_id
        or record.get("project_id") != project_id
        or record.get("id") != normalized_id
    ):
        raise WorkspaceError("Render timeline tidak cocok dengan Project")
    output = record.get("output") if isinstance(record.get("output"), dict) else {}
    asset = get_asset(workspace_id, project_id, output.get("asset_id"), verify_file=True)
    if asset.get("sha256") != output.get("sha256") or asset.get("size_bytes") != output.get("size_bytes"):
        raise WorkspaceError("Checksum Media Asset hasil render timeline tidak cocok dengan catatan render")
    qc = record.get("qc") if isinstance(record.get("qc"), dict) else {}
    if qc.get("passed") is not True:
        raise WorkspaceError("Catatan QC render timeline tidak valid")
    rendered_revision = record.get("rendered_revision")
    current_revision = None
    try:
        current = get_edit_project(workspace_id, project_id, record.get("edit_project_id"))
        current_revision = current.get("revision")
    except WorkspaceError:
        current_revision = None
    return {
        "kind": "csnext_timeline_render_verification",
        "id": normalized_id,
        "workspace_id": workspace_id,
        "project_id": project_id,
        "verified": True,
        "operation": record.get("operation", ""),
        "edit_project_id": record.get("edit_project_id", ""),
        "rendered_revision": rendered_revision,
        "current_revision": current_revision,
        "stale": current_revision is not None and current_revision != rendered_revision,
        "deliverable_type": record.get("deliverable_type", "video"),
        "audio_included": bool(record.get("audio_included")),
        "slide_count": int(record.get("slide_count", 0)),
        "still_time_ms": record.get("still_time_ms"),
        "overlay_count": int(record.get("overlay_count", 0)),
        "text_count": int(record.get("text_count", 0)),
        "visual_track_count": int(record.get("visual_track_count", 1)),
        "transition_count": int(record.get("transition_count", 0)),
        "output_asset_id": asset["id"],
        "sha256": asset.get("sha256", ""),
        "size_bytes": asset.get("size_bytes", 0),
        "qc": {
            "passed": True,
            "width": qc.get("width"),
            "height": qc.get("height"),
            "duration_seconds": qc.get("duration_seconds"),
            "clip_count": qc.get("clip_count", 0),
            "slide_count": qc.get("slide_count", 0),
            "overlay_count": qc.get("overlay_count", 0),
            "text_count": qc.get("text_count", 0),
            "visual_track_count": qc.get("visual_track_count", 1),
            "transition_count": qc.get("transition_count", 0),
            "has_audio": bool(qc.get("has_audio")),
            "audio_expected": bool(qc.get("audio_expected")),
            "audio_source_count": qc.get("audio_source_count", 0),
            "audio_codec": qc.get("audio_codec", ""),
            "audio_mean_dbfs": qc.get("audio_mean_dbfs"),
            "audio_peak_dbfs": qc.get("audio_peak_dbfs"),
            "audio_clipping": bool(qc.get("audio_clipping", False)),
            "video_codec": qc.get("video_codec", ""),
            "stream_count": qc.get("stream_count", 0),
        },
    }


def verify_render(workspace_id: str, project_id: str, render_id: Any) -> dict[str, Any]:
    normalized_id = _render_id(render_id)
    root = _render_root(workspace_id, project_id)
    record, _ = _read_render(root, normalized_id)
    if (
        record.get("workspace_id") != workspace_id
        or record.get("project_id") != project_id
        or record.get("id") != normalized_id
    ):
        raise WorkspaceError("Render tidak cocok dengan Project")
    output = record.get("output") if isinstance(record.get("output"), dict) else {}
    asset = get_asset(workspace_id, project_id, output.get("asset_id"), verify_file=True)
    if asset.get("sha256") != output.get("sha256") or asset.get("size_bytes") != output.get("size_bytes"):
        raise WorkspaceError("Checksum Media Asset hasil render tidak cocok dengan catatan render")
    qc = record.get("qc") if isinstance(record.get("qc"), dict) else {}
    if qc.get("passed") is not True:
        raise WorkspaceError("Catatan QC render tidak valid")
    return {
        "kind": "csnext_media_render_verification",
        "id": normalized_id,
        "workspace_id": workspace_id,
        "project_id": project_id,
        "verified": True,
        "operation": record.get("operation", ""),
        "output_asset_id": asset["id"],
        "sha256": asset.get("sha256", ""),
        "size_bytes": asset.get("size_bytes", 0),
        "qc": {
            "passed": True,
            "width": qc.get("width"),
            "height": qc.get("height"),
            "duration_seconds": qc.get("duration_seconds"),
            "video_codec": qc.get("video_codec", ""),
            "stream_count": qc.get("stream_count", 0),
        },
    }
