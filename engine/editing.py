"""Project-scoped, non-destructive edit projects and timeline revisions.

This module stores an editable sequence model. It does not claim to render media;
rendering remains a separate operation that consumes an explicitly approved plan.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.assets import get_asset
from engine.file_lock import serialized_update
from engine.projects import _project_dir, get_project
from engine.workspaces import WorkspaceError, _now

EDITABLE_DELIVERABLES = frozenset({
    "video", "audio", "image", "animation", "carousel", "document", "custom",
})
TRACK_TYPES = frozenset({"video", "audio", "image", "text", "graphics", "captions"})
CLIP_TYPES = frozenset({"video", "audio", "image", "text", "graphic"})
MAX_TRACKS = 32
MAX_CLIPS_PER_TRACK = 500
MAX_REVISIONS = 50
MAX_TIMELINE_MS = 24 * 60 * 60 * 1000
MIN_GAIN_DB = -60.0
MAX_GAIN_DB = 24.0
CLIP_AUDIO_PROPERTIES = frozenset({"gain_db", "fade_in_ms", "fade_out_ms"})
VISUAL_CLIP_PROPERTIES = frozenset({"x", "y", "scale", "opacity"})
TEXT_CLIP_PROPERTIES = frozenset({"text", "font_size", "font_color", "box", "box_color", "align"})
HEX_COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_TEXT_LENGTH = 500
_UNSET = object()
TRANSITION_TYPES = frozenset({
    "fade", "fadeblack", "fadewhite", "distance", "wipeleft", "wiperight",
    "wipeup", "wipedown", "slideleft", "slideright", "slideup", "slidedown",
    "circlecrop", "rectcrop", "circleopen", "circleclose", "dissolve",
    "pixelize", "diagtl", "diagtr", "diagbl", "diagbr", "hlslice", "hrslice",
    "vuslice", "vdslice", "hblur", "fadegrays", "squeezeh", "squeezev",
    "zoomin", "hlwind", "hrwind", "vuwind", "vdwind", "coverleft", "coverright",
    "coverup", "coverdown", "revealleft", "revealright", "revealup", "revealdown",
})
CLIP_COMPATIBILITY = {
    "video": {"video", "image", "graphic"},
    "audio": {"audio"},
    "image": {"image", "graphic"},
    "text": {"text"},
    "graphics": {"graphic", "image", "text"},
    "captions": {"text"},
}


def _root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "editing"
    if root.is_symlink():
        raise WorkspaceError("Direktori Editing tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi Editing tidak aman")
    return root.resolve(strict=True)


def _uuid(value: Any, field: str, *, generate: bool = False) -> str:
    if value is None and generate:
        return str(uuid.uuid4())
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value, re.I
    ):
        raise WorkspaceError(f"{field} tidak valid")
    return value.lower()


def _text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    value = value.strip()
    if required and not value:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(value) > limit or any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise WorkspaceError(f"{field} tidak valid atau terlalu panjang")
    return value


def _integer(value: Any, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise WorkspaceError(f"{field} harus berupa bilangan bulat {minimum}–{maximum}")
    return value


def _json_object(value: Any, field: str, limit: int = 32_000) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkspaceError(f"{field} harus berupa objek JSON")
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError(f"{field} harus berisi JSON yang valid") from exc
    if len(encoded.encode("utf-8")) > limit:
        raise WorkspaceError(f"{field} melebihi batas {limit} byte")
    return json.loads(encoded)


def _normalize_settings(value: Any) -> dict[str, Any]:
    if value is None:
        value = {}
    settings = _json_object(value, "Pengaturan edit", 12_000)
    allowed = {"width", "height", "frame_rate", "sample_rate", "channels", "aspect_ratio", "background"}
    if set(settings) - allowed:
        raise WorkspaceError("Pengaturan edit berisi field yang tidak dikenal")
    for key in ("width", "height"):
        if key in settings:
            settings[key] = _integer(settings[key], key, 1, 8192)
    if "frame_rate" in settings:
        rate = settings["frame_rate"]
        if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not 1 <= rate <= 240:
            raise WorkspaceError("frame_rate harus berada pada rentang 1–240")
        settings["frame_rate"] = float(rate)
    if "sample_rate" in settings:
        settings["sample_rate"] = _integer(settings["sample_rate"], "sample_rate", 8000, 192000)
    if "channels" in settings:
        settings["channels"] = _integer(settings["channels"], "channels", 1, 8)
    for key in ("aspect_ratio", "background"):
        if key in settings:
            settings[key] = _text(settings[key], key, 80)
    return settings


def _normalize_audio_properties(properties: dict[str, Any], duration_ms: int, clip_type: str) -> None:
    if not CLIP_AUDIO_PROPERTIES & set(properties):
        return
    if clip_type not in {"video", "audio"}:
        raise WorkspaceError("Properti audio hanya berlaku untuk clip video atau audio")
    if "gain_db" in properties:
        gain = properties["gain_db"]
        if isinstance(gain, bool) or not isinstance(gain, (int, float)):
            raise WorkspaceError("gain_db harus berupa angka")
        gain = float(gain)
        if gain != gain or not MIN_GAIN_DB <= gain <= MAX_GAIN_DB:
            raise WorkspaceError("gain_db harus di antara -60 dan 24 dB")
        properties["gain_db"] = gain
    for key in ("fade_in_ms", "fade_out_ms"):
        if key in properties:
            properties[key] = _integer(properties[key], key, 0, duration_ms)
    if properties.get("fade_in_ms", 0) + properties.get("fade_out_ms", 0) > duration_ms:
        raise WorkspaceError("Total fade melebihi durasi clip")


def _normalize_visual_properties(properties: dict[str, Any], clip_type: str) -> None:
    visual_keys = VISUAL_CLIP_PROPERTIES & set(properties)
    text_keys = TEXT_CLIP_PROPERTIES & set(properties)
    if clip_type == "audio":
        if visual_keys or text_keys:
            raise WorkspaceError("Properti visual atau teks hanya berlaku untuk clip visual atau teks")
        return
    if clip_type != "text" and text_keys:
        raise WorkspaceError("Properti teks hanya berlaku untuk clip teks")
    if clip_type == "text":
        if "scale" in properties:
            raise WorkspaceError("scale hanya berlaku untuk clip media visual")
        text = properties.get("text")
        if not isinstance(text, str):
            raise WorkspaceError("Clip teks wajib memiliki properti text")
        if not text.strip() or len(text) > MAX_TEXT_LENGTH:
            raise WorkspaceError("Properti text clip teks harus 1–500 karakter")
        if any(ord(c) < 32 and c not in "\n\t" for c in text) or any(c in "{}\\" for c in text):
            raise WorkspaceError("Properti text clip teks berisi karakter yang tidak didukung")
        if "font_size" in properties:
            properties["font_size"] = _integer(properties["font_size"], "font_size", 8, 300)
        for key in ("font_color", "box_color"):
            if key in properties:
                color = properties[key]
                if not isinstance(color, str) or not HEX_COLOR_PATTERN.match(color):
                    raise WorkspaceError(f"{key} harus berupa warna heksadesimal #RRGGBB")
        if "box" in properties and not isinstance(properties["box"], bool):
            raise WorkspaceError("box harus boolean")
        if "align" in properties and properties["align"] not in {"left", "center", "right"}:
            raise WorkspaceError("align harus left, center, atau right")
    for key in visual_keys:
        value = properties[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise WorkspaceError(f"{key} harus berupa angka")
        number = float(value)
        if number != number:
            raise WorkspaceError(f"{key} harus berupa angka")
        low, high = ((0.05, 1.0) if key == "scale" else (0.0, 1.0))
        if not low <= number <= high:
            raise WorkspaceError(f"{key} harus di antara {low:g} dan {high:g}")
        properties[key] = number


def _normalize_transition_value(value: Any, field: str, duration_ms: int) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise WorkspaceError(f"{field} harus berupa objek JSON")
    allowed = {"type", "duration_ms", "properties", "alignment"}
    if set(value) - allowed:
        raise WorkspaceError(f"{field} berisi field yang tidak dikenal")
    if "duration_ms" not in value:
        raise WorkspaceError(f"Durasi {field} wajib diisi")
    transition_type = _text(value.get("type", "fade"), f"Jenis {field}", 80, required=True)
    if transition_type not in TRANSITION_TYPES:
        raise WorkspaceError(f"Jenis transisi {transition_type} tidak didukung")
    transition_duration = _integer(value.get("duration_ms"), f"Durasi {field}", 1, duration_ms)
    alignment = value.get("alignment", "center")
    if not isinstance(alignment, str) or alignment not in {"center", "start", "end"}:
        raise WorkspaceError(f"alignment {field} harus center, start, atau end")
    props = value.get("properties", {})
    if props is None:
        props = {}
    props = _json_object(props, f"Properti {field}", 8_000)
    return {
        "type": transition_type, "duration_ms": transition_duration,
        "alignment": alignment, "properties": props,
    }


def _clamp_clip_fades(clip: dict[str, Any]) -> None:
    properties = clip.get("properties")
    if not isinstance(properties, dict):
        return
    duration = clip["duration_ms"]
    fade_in = min(int(properties.get("fade_in_ms", 0) or 0), duration)
    fade_out = min(int(properties.get("fade_out_ms", 0) or 0), duration)
    if fade_in + fade_out > duration:
        fade_out = duration - fade_in
    if "fade_in_ms" in properties:
        properties["fade_in_ms"] = fade_in
    if "fade_out_ms" in properties:
        properties["fade_out_ms"] = fade_out


def _normalize_tracks(workspace_id: str, project_id: str, value: Any) -> tuple[list[dict[str, Any]], int]:
    if not isinstance(value, list) or len(value) > MAX_TRACKS:
        raise WorkspaceError(f"Timeline harus memiliki maksimal {MAX_TRACKS} track")
    result: list[dict[str, Any]] = []
    track_ids: set[str] = set()
    clip_ids: set[str] = set()
    max_end = 0
    for track_index, raw_track in enumerate(value):
        if not isinstance(raw_track, dict) or set(raw_track) - {
            "id", "name", "track_type", "enabled", "muted", "locked", "order", "clips",
        }:
            raise WorkspaceError(f"Track ke-{track_index + 1} tidak valid")
        track_id = _uuid(raw_track.get("id"), "ID Track", generate=True)
        if track_id in track_ids:
            raise WorkspaceError("ID Track tidak boleh duplikat")
        track_ids.add(track_id)
        track_type = raw_track.get("track_type", "video")
        if not isinstance(track_type, str) or track_type not in TRACK_TYPES:
            raise WorkspaceError("Jenis track tidak didukung")
        enabled = raw_track.get("enabled", True)
        muted = raw_track.get("muted", False)
        locked = raw_track.get("locked", False)
        if any(not isinstance(flag, bool) for flag in (enabled, muted, locked)):
            raise WorkspaceError("enabled, muted, dan locked harus boolean")
        order = _integer(raw_track.get("order", track_index), "Urutan track", 0, MAX_TRACKS - 1)
        clips = raw_track.get("clips", [])
        if not isinstance(clips, list) or len(clips) > MAX_CLIPS_PER_TRACK:
            raise WorkspaceError(f"Track maksimal memiliki {MAX_CLIPS_PER_TRACK} clip")
        normalized_clips = []
        for clip_index, raw_clip in enumerate(clips):
            if not isinstance(raw_clip, dict) or set(raw_clip) - {
                "id", "clip_type", "asset_id", "title", "start_ms", "duration_ms",
                "source_in_ms", "source_out_ms", "properties", "keyframes",
                "transition_in", "transition_out", "notes",
            }:
                raise WorkspaceError(f"Clip {clip_index + 1} pada track {track_index + 1} tidak valid")
            clip_id = _uuid(raw_clip.get("id"), "ID Clip", generate=True)
            if clip_id in clip_ids:
                raise WorkspaceError("ID Clip tidak boleh duplikat")
            clip_ids.add(clip_id)
            clip_type = raw_clip.get("clip_type")
            if not isinstance(clip_type, str) or clip_type not in CLIP_TYPES:
                raise WorkspaceError("Jenis clip tidak didukung")
            if clip_type not in CLIP_COMPATIBILITY[track_type]:
                raise WorkspaceError(f"Clip {clip_type} tidak cocok dengan track {track_type}")
            asset_id = raw_clip.get("asset_id")
            if clip_type in {"video", "audio", "image"}:
                if asset_id is None:
                    raise WorkspaceError(f"Clip {clip_type} wajib terhubung ke Media Asset")
                asset = get_asset(workspace_id, project_id, _uuid(asset_id, "Asset ID"))
                expected = {"video": "video", "audio": "audio", "image": "image"}[clip_type]
                if asset.get("asset_type") != expected:
                    raise WorkspaceError(f"Asset Clip harus bertipe {expected}")
                asset_id = asset["id"]
            elif asset_id is not None:
                asset_id = _uuid(asset_id, "Asset ID")
                get_asset(workspace_id, project_id, asset_id)
            start = _integer(raw_clip.get("start_ms"), "start_ms", 0, MAX_TIMELINE_MS)
            duration = _integer(raw_clip.get("duration_ms"), "duration_ms", 1, MAX_TIMELINE_MS)
            end = start + duration
            if end > MAX_TIMELINE_MS:
                raise WorkspaceError("Clip melewati batas durasi timeline 24 jam")
            source_in = _integer(raw_clip.get("source_in_ms", 0), "source_in_ms", 0, MAX_TIMELINE_MS)
            source_out = raw_clip.get("source_out_ms")
            if source_out is not None:
                source_out = _integer(source_out, "source_out_ms", source_in + 1, MAX_TIMELINE_MS)
                if source_out - source_in < 1:
                    raise WorkspaceError("Rentang sumber clip tidak valid")
            properties = _json_object(raw_clip.get("properties", {}), "Properti Clip", 24_000)
            _normalize_audio_properties(properties, duration, clip_type)
            _normalize_visual_properties(properties, clip_type)
            keyframes = raw_clip.get("keyframes", [])
            if not isinstance(keyframes, list) or len(keyframes) > 200:
                raise WorkspaceError("Setiap Clip maksimal memiliki 200 keyframe")
            normalized_keyframes = []
            for frame in keyframes:
                if not isinstance(frame, dict) or set(frame) - {"property", "time_ms", "value", "interpolation"}:
                    raise WorkspaceError("Keyframe tidak valid")
                property_name = _text(frame.get("property"), "Properti Keyframe", 80, required=True)
                time_ms = _integer(frame.get("time_ms"), "Waktu Keyframe", 0, duration)
                interpolation = frame.get("interpolation", "linear")
                if not isinstance(interpolation, str) or interpolation not in {"hold", "linear", "ease_in", "ease_out", "ease_in_out"}:
                    raise WorkspaceError("Interpolasi Keyframe tidak didukung")
                try:
                    json.dumps(frame.get("value"), ensure_ascii=False, allow_nan=False)
                except (TypeError, ValueError, RecursionError) as exc:
                    raise WorkspaceError("Nilai Keyframe harus JSON valid") from exc
                normalized_keyframes.append({
                    "property": property_name, "time_ms": time_ms,
                    "value": frame.get("value"), "interpolation": interpolation,
                })
            transitions = {}
            for key in ("transition_in", "transition_out"):
                transition = raw_clip.get(key)
                if transition is not None:
                    if not isinstance(transition, dict) or set(transition) - {"type", "duration_ms", "properties", "alignment"}:
                        raise WorkspaceError(f"{key} tidak valid")
                    transition_type = _text(transition.get("type"), "Jenis transisi", 80, required=True)
                    if transition_type not in TRANSITION_TYPES:
                        raise WorkspaceError(f"Jenis transisi {transition_type} tidak didukung")
                    transition_duration = _integer(transition.get("duration_ms"), "Durasi transisi", 1, duration)
                    alignment = transition.get("alignment", "center")
                    if not isinstance(alignment, str) or alignment not in {"center", "start", "end"}:
                        raise WorkspaceError("alignment transisi harus center, start, atau end")
                    transitions[key] = {
                        "type": transition_type, "duration_ms": transition_duration,
                        "alignment": alignment,
                        "properties": _json_object(transition.get("properties", {}), "Properti transisi", 8_000),
                    }
                else:
                    transitions[key] = None
            normalized_clips.append({
                "id": clip_id, "clip_type": clip_type, "asset_id": asset_id,
                "title": _text(raw_clip.get("title", ""), "Judul Clip", 240),
                "start_ms": start, "duration_ms": duration,
                "source_in_ms": source_in, "source_out_ms": source_out,
                "properties": properties, "keyframes": normalized_keyframes,
                "transition_in": transitions["transition_in"],
                "transition_out": transitions["transition_out"],
                "notes": _text(raw_clip.get("notes", ""), "Catatan Clip", 2_000),
            })
            max_end = max(max_end, end)
        result.append({
            "id": track_id, "name": _text(raw_track.get("name", f"Track {track_index + 1}"), "Nama Track", 120, required=True),
            "track_type": track_type, "enabled": enabled, "muted": muted,
            "locked": locked, "order": order, "clips": normalized_clips,
        })
    if len({track["order"] for track in result}) != len(result):
        raise WorkspaceError("Urutan track tidak boleh duplikat")
    return sorted(result, key=lambda track: track["order"]), max_end


def _normalize_payload(workspace_id: str, project_id: str, value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) - {"deliverable_type", "settings", "tracks", "notes"}:
        raise WorkspaceError("Data Edit Project tidak valid")
    deliverable = value.get("deliverable_type", "video")
    if not isinstance(deliverable, str) or deliverable not in EDITABLE_DELIVERABLES:
        raise WorkspaceError("Jenis deliverable tidak didukung")
    tracks, duration = _normalize_tracks(workspace_id, project_id, value.get("tracks", []))
    normalized = {
        "deliverable_type": deliverable,
        "settings": _normalize_settings(value.get("settings", {})),
        "tracks": tracks,
        "duration_ms": duration,
        "notes": _text(value.get("notes", ""), "Catatan Edit Project", 8_000),
    }
    try:
        encoded = json.dumps(normalized, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Data Edit Project harus berupa JSON valid") from exc
    if len(encoded.encode("utf-8")) > 2_000_000:
        raise WorkspaceError("Data Edit Project maksimal 2 MB")
    return normalized


def _path(workspace_id: str, project_id: str, edit_id: Any) -> Path:
    normalized = _uuid(edit_id, "ID Edit Project")
    root = _root(workspace_id, project_id)
    path = root / f"{normalized}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != root:
        raise WorkspaceError("Edit Project tidak ditemukan atau tidak aman")
    return path


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            value = json.load(stream)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Edit Project rusak atau tidak dapat dibaca") from exc
    if not isinstance(value, dict) or value.get("schema_version") != 1 or value.get("kind") != "csnext_edit_project":
        raise WorkspaceError("Format Edit Project tidak didukung")
    return value


def _snapshot(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "revision": record["revision"], "saved_at": record["updated_at"],
        "title": record["title"], "data": record["data"],
    }


def _write(root: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".editing-", suffix=".tmp", dir=root)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except (OSError, TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Gagal menyimpan Edit Project") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def create_edit_project(
    workspace_id: str, project_id: str, title: str, data: Any, *, edit_id: str | None = None,
) -> dict[str, Any]:
    root = _root(workspace_id, project_id, create=True)
    record_id = _uuid(edit_id, "ID Edit Project") if edit_id is not None else str(uuid.uuid4())
    path = root / f"{record_id}.json"
    if path.exists() or path.is_symlink():
        raise WorkspaceError("ID Edit Project sudah digunakan")
    record = {
        "schema_version": 1, "kind": "csnext_edit_project", "id": record_id,
        "workspace_id": workspace_id, "project_id": project_id,
        "title": _text(title, "Judul Edit Project", 240, required=True),
        "status": "draft", "revision": 1, "history": [],
        "data": _normalize_payload(workspace_id, project_id, data),
        "created_at": _now(), "updated_at": _now(),
    }
    _write(root, path, record)
    return record


def get_edit_project(workspace_id: str, project_id: str, edit_id: Any) -> dict[str, Any]:
    record = _read(_path(workspace_id, project_id, edit_id))
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != str(edit_id).lower():
        raise WorkspaceError("Edit Project tidak cocok dengan Project")
    return record


def list_edit_projects(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    root = _root(workspace_id, project_id)
    if not root.exists():
        return []
    result = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            record = _read(path)
            if record.get("workspace_id") == workspace_id and record.get("project_id") == project_id and record.get("id") == path.stem:
                result.append(record)
        except (OSError, WorkspaceError):
            continue
    return sorted(result, key=lambda item: item.get("updated_at", ""), reverse=True)


def list_edit_revisions(workspace_id: str, project_id: str, edit_id: Any) -> list[dict[str, Any]]:
    record = get_edit_project(workspace_id, project_id, edit_id)
    return [_snapshot(record), *reversed(record.get("history", []))]


def get_edit_revision(workspace_id: str, project_id: str, edit_id: Any, revision: Any) -> dict[str, Any]:
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
        raise WorkspaceError("Nomor revisi Edit Project tidak valid")
    record = get_edit_project(workspace_id, project_id, edit_id)
    if record["revision"] == revision:
        return _snapshot(record)
    for item in record.get("history", []):
        if item.get("revision") == revision:
            return item
    raise WorkspaceError("Revisi Edit Project tidak ditemukan")


def _commit_revision(record: dict[str, Any], title: str, data: dict[str, Any]) -> None:
    history = list(record.get("history", []))
    history.append(_snapshot(record))
    record["history"] = history[-MAX_REVISIONS:]
    record["revision"] += 1
    record["title"] = title
    record["data"] = data
    record["updated_at"] = _now()


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def update_edit_project(
    workspace_id: str, project_id: str, edit_id: Any, *,
    title: str | None = None, data: Any = None,
) -> dict[str, Any]:
    if title is None and data is None:
        raise WorkspaceError("Tidak ada perubahan Edit Project yang diminta")
    path = _path(workspace_id, project_id, edit_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
        raise WorkspaceError("Edit Project tidak cocok dengan Project")
    if record.get("status") == "archived":
        raise WorkspaceError("Edit Project yang diarsipkan tidak dapat diubah")
    next_title = record["title"] if title is None else _text(title, "Judul Edit Project", 240, required=True)
    next_data = record["data"] if data is None else _normalize_payload(workspace_id, project_id, data)
    _commit_revision(record, next_title, next_data)
    _write(path.parent, path, record)
    return record


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def restore_edit_revision(workspace_id: str, project_id: str, edit_id: Any, revision: Any) -> dict[str, Any]:
    path = _path(workspace_id, project_id, edit_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
        raise WorkspaceError("Edit Project tidak cocok dengan Project")
    if record.get("status") == "archived":
        raise WorkspaceError("Edit Project yang diarsipkan tidak dapat dipulihkan")
    snapshot = get_edit_revision(workspace_id, project_id, edit_id, revision)
    _commit_revision(record, snapshot["title"], snapshot["data"])
    _write(path.parent, path, record)
    return record


def _load_for_edit(workspace_id: str, project_id: str, edit_id: Any) -> tuple[Path, dict[str, Any]]:
    path = _path(workspace_id, project_id, edit_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
        raise WorkspaceError("Edit Project tidak cocok dengan Project")
    if record.get("status") == "archived":
        raise WorkspaceError("Edit Project yang diarsipkan tidak dapat diubah")
    return path, record


def _find_track(data: dict[str, Any], track_id: str) -> dict[str, Any]:
    for track in data.get("tracks", []):
        if isinstance(track, dict) and track.get("id") == track_id:
            return track
    raise WorkspaceError("Track tidak ditemukan")


def _find_clip(track: dict[str, Any], clip_id: str) -> dict[str, Any]:
    for clip in track.get("clips", []):
        if isinstance(clip, dict) and clip.get("id") == clip_id:
            return clip
    raise WorkspaceError("Clip tidak ditemukan")


def _commit_data(
    path: Path, record: dict[str, Any], workspace_id: str, project_id: str, data: dict[str, Any],
) -> dict[str, Any]:
    payload = {key: value for key, value in data.items() if key != "duration_ms"}
    normalized = _normalize_payload(workspace_id, project_id, payload)
    _commit_revision(record, record["title"], normalized)
    _write(path.parent, path, record)
    return record


def _editable_track(workspace_id: str, project_id: str, edit_id: Any, track_id: Any, label: str = "ID Track") -> tuple[Path, dict[str, Any], dict[str, Any], dict[str, Any]]:
    path, record = _load_for_edit(workspace_id, project_id, edit_id)
    data = json.loads(json.dumps(record["data"]))
    track = _find_track(data, _uuid(track_id, label))
    return path, record, data, track


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def split_edit_clip(
    workspace_id: str, project_id: str, edit_id: Any, track_id: Any, clip_id: Any, at_ms: Any,
) -> dict[str, Any]:
    path, record, data, track = _editable_track(workspace_id, project_id, edit_id, track_id)
    if track.get("locked"):
        raise WorkspaceError("Track terkunci tidak dapat diubah")
    clip = _find_clip(track, _uuid(clip_id, "ID Clip"))
    at = _integer(at_ms, "Posisi split", 1, MAX_TIMELINE_MS)
    if at >= clip["duration_ms"]:
        raise WorkspaceError("Posisi split harus di dalam clip")
    second = json.loads(json.dumps(clip))
    second["id"] = str(uuid.uuid4())
    second["start_ms"] = clip["start_ms"] + at
    second["duration_ms"] = clip["duration_ms"] - at
    if clip["clip_type"] in {"video", "audio"}:
        second["source_in_ms"] = clip["source_in_ms"] + at
        if clip["source_out_ms"] is not None:
            clip["source_out_ms"] = clip["source_in_ms"] + at
    clip["keyframes"] = [frame for frame in clip["keyframes"] if frame["time_ms"] <= at]
    second["keyframes"] = [
        {**frame, "time_ms": frame["time_ms"] - at}
        for frame in second["keyframes"] if frame["time_ms"] > at
    ]
    clip["duration_ms"] = at
    clip["transition_out"] = None
    second["transition_in"] = None
    clip_properties = clip.get("properties") if isinstance(clip.get("properties"), dict) else {}
    second_properties = second.get("properties") if isinstance(second.get("properties"), dict) else {}
    if "fade_out_ms" in clip_properties:
        clip_properties["fade_out_ms"] = 0
    if "fade_in_ms" in second_properties:
        second_properties["fade_in_ms"] = 0
    for item in (clip, second):
        _clamp_clip_fades(item)
        transition = item.get("transition_in")
        if transition is not None and transition["duration_ms"] > item["duration_ms"]:
            transition["duration_ms"] = item["duration_ms"]
        transition = item.get("transition_out")
        if transition is not None and transition["duration_ms"] > item["duration_ms"]:
            transition["duration_ms"] = item["duration_ms"]
    clips = track["clips"]
    clips.insert(clips.index(clip) + 1, second)
    return _commit_data(path, record, workspace_id, project_id, data)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def trim_edit_clip(
    workspace_id: str, project_id: str, edit_id: Any, track_id: Any, clip_id: Any, *,
    duration_ms: Any = None, source_in_ms: Any = None, ripple: Any = False,
) -> dict[str, Any]:
    if duration_ms is None and source_in_ms is None:
        raise WorkspaceError("Tidak ada perubahan clip yang diminta")
    if not isinstance(ripple, bool):
        raise WorkspaceError("ripple harus boolean")
    path, record, data, track = _editable_track(workspace_id, project_id, edit_id, track_id)
    if track.get("locked"):
        raise WorkspaceError("Track terkunci tidak dapat diubah")
    clip = _find_clip(track, _uuid(clip_id, "ID Clip"))
    old_duration = clip["duration_ms"]
    if source_in_ms is not None:
        if clip["clip_type"] not in {"video", "audio"}:
            raise WorkspaceError("Hanya clip video atau audio yang memiliki rentang sumber")
        clip["source_in_ms"] = _integer(source_in_ms, "source_in_ms", 0, MAX_TIMELINE_MS)
    new_duration = old_duration if duration_ms is None else _integer(duration_ms, "duration_ms", 1, MAX_TIMELINE_MS)
    if clip["source_out_ms"] is not None and clip["source_in_ms"] + new_duration > clip["source_out_ms"]:
        raise WorkspaceError("Durasi clip melebihi rentang sumber clip")
    clip["duration_ms"] = new_duration
    clip["keyframes"] = [frame for frame in clip["keyframes"] if frame["time_ms"] <= new_duration]
    _clamp_clip_fades(clip)
    for key in ("transition_in", "transition_out"):
        transition = clip.get(key)
        if transition is not None and transition["duration_ms"] > new_duration:
            transition["duration_ms"] = new_duration
    delta = new_duration - old_duration
    if ripple and delta:
        later_start = clip["start_ms"] + old_duration
        for other in track["clips"]:
            if other is not clip and other["start_ms"] >= later_start:
                other["start_ms"] += delta
    return _commit_data(path, record, workspace_id, project_id, data)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def move_edit_clip(
    workspace_id: str, project_id: str, edit_id: Any, track_id: Any, clip_id: Any, *,
    target_track_id: Any = None, position: Any = None,
) -> dict[str, Any]:
    path, record, data, source_track = _editable_track(workspace_id, project_id, edit_id, track_id)
    if source_track.get("locked"):
        raise WorkspaceError("Track terkunci tidak dapat diubah")
    clip = _find_clip(source_track, _uuid(clip_id, "ID Clip"))
    if target_track_id is None:
        target_track = source_track
    else:
        target_track = _find_track(data, _uuid(target_track_id, "ID Track tujuan"))
    if target_track.get("locked"):
        raise WorkspaceError("Track terkunci tidak dapat diubah")
    if clip["clip_type"] not in CLIP_COMPATIBILITY[target_track["track_type"]]:
        raise WorkspaceError(f"Clip {clip['clip_type']} tidak cocok dengan track {target_track['track_type']}")
    remaining = [item for item in source_track["clips"] if item is not clip]
    target_existing = remaining if target_track is source_track else list(target_track["clips"])
    if position is None:
        index = len(target_existing)
    else:
        index = _integer(position, "Posisi clip", 0, len(target_existing))
    ordered = target_existing[:index] + [clip] + target_existing[index:]
    cursor = min((item["start_ms"] for item in target_existing), default=clip["start_ms"])
    for item in ordered:
        item["start_ms"] = cursor
        cursor += item["duration_ms"]
    if target_track is source_track:
        source_track["clips"] = ordered
    else:
        source_track["clips"] = remaining
        cursor = min((item["start_ms"] for item in remaining), default=0)
        for item in sorted(remaining, key=lambda item: item["start_ms"]):
            item["start_ms"] = cursor
            cursor += item["duration_ms"]
        target_track["clips"] = ordered
    return _commit_data(path, record, workspace_id, project_id, data)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def remove_edit_clip(
    workspace_id: str, project_id: str, edit_id: Any, track_id: Any, clip_id: Any, *, ripple: Any = True,
) -> dict[str, Any]:
    if not isinstance(ripple, bool):
        raise WorkspaceError("ripple harus boolean")
    path, record, data, track = _editable_track(workspace_id, project_id, edit_id, track_id)
    if track.get("locked"):
        raise WorkspaceError("Track terkunci tidak dapat diubah")
    clip = _find_clip(track, _uuid(clip_id, "ID Clip"))
    track["clips"] = [item for item in track["clips"] if item is not clip]
    if ripple:
        later_start = clip["start_ms"] + clip["duration_ms"]
        for other in track["clips"]:
            if other["start_ms"] >= later_start:
                other["start_ms"] -= clip["duration_ms"]
    return _commit_data(path, record, workspace_id, project_id, data)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def add_edit_track(
    workspace_id: str, project_id: str, edit_id: Any, *, name: Any = None,
    track_type: Any = "video", order: Any = None,
) -> dict[str, Any]:
    path, record = _load_for_edit(workspace_id, project_id, edit_id)
    data = json.loads(json.dumps(record["data"]))
    tracks = data.setdefault("tracks", [])
    if len(tracks) >= MAX_TRACKS:
        raise WorkspaceError(f"Timeline maksimal {MAX_TRACKS} track")
    if not isinstance(track_type, str) or track_type not in TRACK_TYPES:
        raise WorkspaceError("Jenis track tidak didukung")
    track_name = _text(
        name if name is not None else f"Track {len(tracks) + 1}", "Nama Track", 120, required=True,
    )
    if order is None:
        next_order = max((track["order"] for track in tracks), default=-1) + 1
    else:
        next_order = _integer(order, "Urutan track", 0, MAX_TRACKS - 1)
    if any(track["order"] == next_order for track in tracks):
        raise WorkspaceError("Urutan track sudah digunakan")
    tracks.append({
        "id": str(uuid.uuid4()), "name": track_name, "track_type": track_type,
        "enabled": True, "muted": False, "locked": False, "order": next_order, "clips": [],
    })
    return _commit_data(path, record, workspace_id, project_id, data)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def update_edit_track(
    workspace_id: str, project_id: str, edit_id: Any, track_id: Any, *,
    name: Any = None, enabled: Any = None, muted: Any = None, locked: Any = None,
) -> dict[str, Any]:
    if name is None and enabled is None and muted is None and locked is None:
        raise WorkspaceError("Tidak ada perubahan track yang diminta")
    path, record, data, track = _editable_track(workspace_id, project_id, edit_id, track_id)
    if name is not None:
        track["name"] = _text(name, "Nama Track", 120, required=True)
    for key, value in (("enabled", enabled), ("muted", muted), ("locked", locked)):
        if value is None:
            continue
        if not isinstance(value, bool):
            raise WorkspaceError(f"{key} harus boolean")
        track[key] = value
    return _commit_data(path, record, workspace_id, project_id, data)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def add_edit_clip(
    workspace_id: str, project_id: str, edit_id: Any, track_id: Any, *,
    clip_type: Any, asset_id: Any = None, title: Any = "", start_ms: Any = 0,
    duration_ms: Any, source_in_ms: Any = 0, source_out_ms: Any = None,
    properties: Any = None, notes: Any = "",
    transition_in: Any = None, transition_out: Any = None,
) -> dict[str, Any]:
    path, record, data, track = _editable_track(workspace_id, project_id, edit_id, track_id)
    if track.get("locked"):
        raise WorkspaceError("Track terkunci tidak dapat diubah")
    if not isinstance(clip_type, str) or clip_type not in CLIP_TYPES:
        raise WorkspaceError("Jenis clip tidak didukung")
    if clip_type not in CLIP_COMPATIBILITY[track["track_type"]]:
        raise WorkspaceError(f"Clip {clip_type} tidak cocok dengan track {track['track_type']}")
    start = _integer(start_ms, "start_ms", 0, MAX_TIMELINE_MS)
    duration = _integer(duration_ms, "duration_ms", 1, MAX_TIMELINE_MS)
    if start + duration > MAX_TIMELINE_MS:
        raise WorkspaceError("Clip melewati batas durasi timeline 24 jam")
    for other in track.get("clips", []):
        if start < other["start_ms"] + other["duration_ms"] and other["start_ms"] < start + duration:
            raise WorkspaceError("Clip bertabrakan dengan clip lain pada track yang sama")
    props = {} if properties is None else _json_object(properties, "Properti Clip", 24_000)
    _normalize_audio_properties(props, duration, clip_type)
    _normalize_visual_properties(props, clip_type)
    normalized_in = _normalize_transition_value(transition_in, "transition_in", duration)
    normalized_out = _normalize_transition_value(transition_out, "transition_out", duration)
    clip = {
        "id": str(uuid.uuid4()), "clip_type": clip_type, "asset_id": asset_id,
        "title": title, "start_ms": start, "duration_ms": duration,
        "source_in_ms": source_in_ms, "source_out_ms": source_out_ms,
        "properties": props, "keyframes": [], "transition_in": normalized_in,
        "transition_out": normalized_out, "notes": notes,
    }
    track.setdefault("clips", []).append(clip)
    return _commit_data(path, record, workspace_id, project_id, data)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def update_edit_clip(
    workspace_id: str, project_id: str, edit_id: Any, track_id: Any, clip_id: Any, *,
    title: Any = None, notes: Any = None, gain_db: Any = None,
    fade_in_ms: Any = None, fade_out_ms: Any = None, properties: Any = None,
    transition_in: Any = _UNSET, transition_out: Any = _UNSET,
) -> dict[str, Any]:
    if all(value is None for value in (title, notes, gain_db, fade_in_ms, fade_out_ms, properties)) and transition_in is _UNSET and transition_out is _UNSET:
        raise WorkspaceError("Tidak ada perubahan clip yang diminta")
    path, record, data, track = _editable_track(workspace_id, project_id, edit_id, track_id)
    if track.get("locked"):
        raise WorkspaceError("Track terkunci tidak dapat diubah")
    clip = _find_clip(track, _uuid(clip_id, "ID Clip"))
    if title is not None:
        clip["title"] = _text(title, "Judul Clip", 240)
    if notes is not None:
        clip["notes"] = _text(notes, "Catatan Clip", 2_000)
    merged = clip.setdefault("properties", {})
    if gain_db is not None:
        merged["gain_db"] = gain_db
    if fade_in_ms is not None:
        merged["fade_in_ms"] = fade_in_ms
    if fade_out_ms is not None:
        merged["fade_out_ms"] = fade_out_ms
    if properties is not None:
        patch = _json_object(properties, "Properti Clip", 24_000)
        for key, value in patch.items():
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = value
    if not merged:
        clip["properties"] = {}
    if transition_in is not _UNSET:
        clip["transition_in"] = _normalize_transition_value(transition_in, "transition_in", clip["duration_ms"])
    if transition_out is not _UNSET:
        clip["transition_out"] = _normalize_transition_value(transition_out, "transition_out", clip["duration_ms"])
    return _commit_data(path, record, workspace_id, project_id, data)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def archive_edit_project(workspace_id: str, project_id: str, edit_id: Any) -> dict[str, Any]:
    path = _path(workspace_id, project_id, edit_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
        raise WorkspaceError("Edit Project tidak cocok dengan Project")
    if record.get("status") != "draft":
        raise WorkspaceError("Hanya Edit Project draft yang dapat diarsipkan")
    record["status"] = "archived"
    record["updated_at"] = _now()
    _write(path.parent, path, record)
    return record
