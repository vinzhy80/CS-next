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

from engine.assets import get_asset, list_assets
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
KEYFRAME_VALUE_RANGES = {
    "x": (0.0, 1.0), "y": (0.0, 1.0), "opacity": (0.0, 1.0),
    "scale": (0.05, 1.0), "gain_db": (MIN_GAIN_DB, MAX_GAIN_DB),
}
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
    allowed = {
        "width", "height", "frame_rate", "sample_rate", "channels", "aspect_ratio", "background",
        "loudness_target_lufs", "ducking",
    }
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
    if "loudness_target_lufs" in settings:
        target = settings["loudness_target_lufs"]
        if (
            isinstance(target, bool) or not isinstance(target, (int, float))
            or target != target or not -40.0 <= float(target) <= -5.0
        ):
            raise WorkspaceError("loudness_target_lufs harus berupa angka -40 sampai -5")
        settings["loudness_target_lufs"] = float(target)
    if "ducking" in settings:
        settings["ducking"] = _normalize_ducking(settings["ducking"])
    return settings


def _normalize_ducking(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkspaceError("ducking harus berupa objek JSON")
    allowed = {"enabled", "music_track_ids", "threshold", "ratio", "attack_ms", "release_ms", "makeup"}
    if set(value) - allowed:
        raise WorkspaceError("ducking berisi field yang tidak dikenal")
    enabled = value.get("enabled", False)
    if not isinstance(enabled, bool):
        raise WorkspaceError("ducking.enabled harus boolean")
    raw_ids = value.get("music_track_ids", [])
    if not isinstance(raw_ids, list) or len(raw_ids) > 32:
        raise WorkspaceError("ducking.music_track_ids harus berupa daftar maksimal 32 ID track")
    track_ids = [_uuid(item, "ID track ducking") for item in raw_ids]
    result: dict[str, Any] = {
        "enabled": enabled, "music_track_ids": track_ids,
        "threshold": 0.05, "ratio": 8.0, "attack_ms": 20.0, "release_ms": 300.0, "makeup": 1.0,
    }
    limits = {
        "threshold": (0.001, 1.0), "ratio": (1.0, 20.0), "attack_ms": (0.01, 2000.0),
        "release_ms": (0.01, 9000.0), "makeup": (1.0, 10.0),
    }
    for key, (low, high) in limits.items():
        if key in value:
            number = value[key]
            if isinstance(number, bool) or not isinstance(number, (int, float)):
                raise WorkspaceError(f"ducking.{key} harus berupa angka")
            number = float(number)
            if number != number or not low <= number <= high:
                raise WorkspaceError(f"ducking.{key} harus di antara {low:g} dan {high:g}")
            result[key] = number
    if enabled and not track_ids:
        raise WorkspaceError("ducking.enabled membutuhkan music_track_ids")
    return result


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


def _plan_scenes(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    """Read the current Scene Plan and validate its schema without side effects."""
    from engine.planning import get_plan

    plan = get_plan(workspace_id, project_id)
    scenes = plan.get("scenes", [])
    if not isinstance(scenes, list) or not scenes:
        raise WorkspaceError("Scene Plan belum ada atau tidak memiliki scene")
    try:
        from engine.planning import _scenes
        return _scenes(workspace_id, project_id, scenes)
    except WorkspaceError as exc:
        raise WorkspaceError(f"Scene Plan tidak valid: {exc}") from exc


def build_edit_project_from_plan(
    workspace_id: str,
    project_id: str,
    *,
    title: Any = None,
    settings: Any = None,
    scene_plan_revision: Any = None,
) -> dict[str, Any]:
    """Create a multi-clip Edit Project from the saved Scene Plan.

    Scene order and duration are taken from the plan. Visual clips use scene
    links when present and otherwise the most suitable media on the plan; each
    scene also gets an audio clip when an audio asset is selected. Source
    assets are never copied or rewritten: clips only reference their asset IDs.

    `scene_plan_revision` pins the Scene Plan revision that was read. A later
    Scene Plan change produces a new Edit Project revision on the next build.
    """
    clean_title = _text(title, "Judul Edit Project", 240, required=True)
    current_revision = _plan_revision(workspace_id, project_id)
    if scene_plan_revision is not None:
        if isinstance(scene_plan_revision, bool) or not isinstance(scene_plan_revision, int):
            raise WorkspaceError("scene_plan_revision harus bilangan bulat")
        if scene_plan_revision < 1:
            raise WorkspaceError("Nomor revisi Scene Plan tidak valid")
        if scene_plan_revision != current_revision:
            raise WorkspaceError(
                f"Scene Plan revisi {scene_plan_revision} bukan revisi terbaru "
                f"(revisi sekarang {current_revision})"
            )
    scenes = _plan_scenes(workspace_id, project_id)
    data, requests, evidence_rows = _build_edit_payload_from_scenes(
        workspace_id, project_id, scenes, settings,
    )
    created = create_edit_project(workspace_id, project_id, clean_title, data)
    manifest = _scene_manifest_from_plan(
        workspace_id, project_id, requests, evidence_rows,
    )
    created["scene_plan"] = manifest
    created["scene_plan_revision"] = current_revision
    _append_build_record(workspace_id, project_id, created, manifest, requests, evidence_rows)
    created["build"] = _build_summary(workspace_id, project_id, created["id"])
    return created


def _build_summary(workspace_id: str, project_id: str, edit_id: str) -> dict[str, Any]:
    """Return a compact view of the latest build record for the Edit Project."""
    records = list_scene_plan_builds(workspace_id, project_id, edit_id)
    if not records:
        return {"build_count": 0}
    latest = records[0]
    manifest = latest.get("manifest") if isinstance(latest.get("manifest"), dict) else {}
    totals = manifest.get("totals") if isinstance(manifest.get("totals"), dict) else {}
    scenes = manifest.get("scenes") if isinstance(manifest.get("scenes"), list) else []
    return {
        "build_count": len(records),
        "build_id": latest.get("build_id", ""),
        "created_at": latest.get("created_at", ""),
        "scene_plan_revision": latest.get("scene_plan_revision"),
        "totals": {
            "scenes": totals.get("scenes", len(scenes)),
            "accepted": totals.get("accepted", 0),
            "rejected": totals.get("rejected", 0),
        },
    }


def _plan_revision(workspace_id: str, project_id: str) -> int:
    from engine.planning import get_plan

    plan = get_plan(workspace_id, project_id)
    revision = plan.get("revision", 1)
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
        raise WorkspaceError("Nomor revisi Scene Plan tidak valid")
    return revision


def _append_build_record(
    workspace_id: str, project_id: str, edit: dict[str, Any], manifest: dict[str, Any],
    requests: list[dict[str, Any]], evidence_rows: list[dict[str, Any]],
) -> None:
    """Record the mapping from the Edit Project to its Scene Plan and media."""
    record_path = _root(workspace_id, project_id) / "builds.json"
    entry = {
        "id": f"build-{int(edit['revision']):03d}",
        "edit_project_id": edit["id"],
        "edit_revision": edit["revision"],
        "scene_plan_revision": edit.get("scene_plan_revision"),
        "created_at": edit.get("created_at"),
        "visual_clips": [
            {"clip_id": clip["id"], "asset_id": clip["asset_id"],
             "scene_index": index, "scene_title": request["scene_title"],
             "start_ms": clip["start_ms"], "duration_ms": clip["duration_ms"],
             "track_id": track["id"]}
            for index, request in enumerate(requests)
            for track in edit["data"]["tracks"]
            if track.get("track_type") == "video"
            for clip in [item for item in track.get("clips", [])
                         if item["asset_id"] == request["video_asset_id"]
                         and item["start_ms"] == request["start_ms"]]
        ],
        "audio_clips": [
            {"clip_id": clip["id"], "asset_id": clip["asset_id"],
             "scene_index": index, "scene_title": request["scene_title"],
             "start_ms": clip["start_ms"], "duration_ms": clip["duration_ms"],
             "track_id": track["id"]}
            for index, request in enumerate(requests)
            for track in edit["data"]["tracks"]
            if track.get("track_type") == "audio"
            for clip in [item for item in track.get("clips", [])
                         if item["asset_id"] == request["audio_asset_id"]
                         and item["start_ms"] == request["start_ms"]]
            if request.get("audio_asset_id")
        ],
        "media": evidence_rows,
        "manifest": manifest,
    }
    try:
        if record_path.is_symlink():
            raise WorkspaceError("Riwayat build tidak aman")
        if record_path.is_file():
            with open(record_path, "r", encoding="utf-8") as stream:
                existing = json.load(stream)
        else:
            existing = []
        if not isinstance(existing, list):
            existing = []
    except (OSError, UnicodeError, json.JSONDecodeError):
        existing = []
    existing.append(entry)
    _write_build_index(workspace_id, project_id, record_path, existing[-200:])


def _write_build_index(
    workspace_id: str, project_id: str, path: Path, records: list[dict[str, Any]],
) -> None:
    from engine.file_lock import serialized_update

    lock_path = _root(workspace_id, project_id) / ".build-update.lock"

    @serialized_update(lambda args, kwargs: lock_path)
    def write() -> None:
        root = _root(workspace_id, project_id)
        if path.parent != root:
            raise WorkspaceError("Lokasi riwayat build tidak aman")
        fd = None
        temporary = None
        try:
            path.parent.mkdir(mode=0o700, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix=".build-", suffix=".tmp", dir=path.parent)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                fd = None
                json.dump(records, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
            temporary = None
        except OSError as exc:
            raise WorkspaceError("Gagal menyimpan riwayat build") from exc
        finally:
            if fd is not None:
                os.close(fd)
            if temporary is not None:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass

    write()


def _build_record_path(workspace_id: str, project_id: str) -> Path:
    """Return the build index path for a project inside its editing root."""
    root = _root(workspace_id, project_id)
    path = root / "builds.json"
    if path.resolve(strict=False).parent != root:
        raise WorkspaceError("Lokasi riwayat build tidak aman")
    return path


def list_scene_plan_builds(
    workspace_id: str, project_id: str, edit_id: Any,
) -> list[dict[str, Any]]:
    """Return build records for one Edit Project, newest first."""
    try:
        path = _build_record_path(workspace_id, project_id)
        if path.is_symlink() or not path.is_file():
            return []
        with open(path, "r", encoding="utf-8") as stream:
            records = json.load(stream)
    except (OSError, UnicodeError, json.JSONDecodeError):
        return []
    if not isinstance(records, list):
        return []
    result = [
        record for record in records
        if isinstance(record, dict) and record.get("edit_project_id") == str(edit_id).lower()
    ]
    return list(reversed(result))


def _scene_time(value: Any, field: str) -> int:
    """Read a scene plan duration in seconds and return whole milliseconds."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WorkspaceError(f"{field} harus berupa angka detik")
    seconds = float(value)
    if seconds != seconds or seconds <= 0 or seconds > MAX_TIMELINE_MS / 1000:
        raise WorkspaceError(f"{field} harus lebih dari 0 dan maksimal 86400000 detik")
    if abs(seconds * 1000 - round(seconds * 1000)) > 0.001:
        raise WorkspaceError(f"{field} harus memiliki ketelitian 1 milidetik")
    return int(round(seconds * 1000))


def _media_evidence(workspace_id: str, project_id: str, asset_id: str) -> dict[str, Any]:
    """Return asset metadata plus approval/rights state, never modifying the asset."""
    asset = get_asset(workspace_id, project_id, asset_id)
    rights = asset.get("rights_state", "unknown")
    state = str(asset.get("state", ""))
    ready = (
        asset.get("asset_type") in {"video", "image", "audio"}
        and state in {"", "validated", "approved", "production_ready"}
        and rights in {"approved", "public_domain", "unknown"}
    )
    return {
        "asset_id": asset["id"],
        "title": asset.get("title", ""),
        "asset_type": asset.get("asset_type", ""),
        "mime_type": asset.get("mime_type", ""),
        "rights_state": rights,
        "state": state,
        "source_scope": asset.get("source_scope", "project"),
        "sha256": asset.get("sha256", ""),
        "size_bytes": asset.get("size_bytes", 0),
        "usable_for_edit": bool(ready),
        "blocking": [] if ready else [
            *([f"Jenis media {asset.get('asset_type', '')} tidak dapat dipakai"] if asset.get("asset_type") not in {"video", "image", "audio"} else []),
            *([f"Status media '{state or 'unknown'}' belum dapat dipakai"] if state and state not in {"validated", "approved", "production_ready"} else []),
            *([f"Lisensi/hak '{rights}' perlu tinjauan sebelum dipakai"] if rights not in {"approved", "public_domain", "unknown"} else []),
        ],
    }


def _normalize_scene_assignment(value: Any, media_type: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value, re.I,
    ):
        raise WorkspaceError("asset_assignment harus berupa ID Media Asset atau dihilangkan")
    return value.lower()


def _scene_clip_requests(
    workspace_id: str, project_id: str, scenes: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Turn Scene Plan scenes into ordered clip requests, using plan links first."""
    assets = list_assets(workspace_id, project_id)
    usable: dict[str, dict[str, Any]] = {}
    for asset in assets:
        record = _media_evidence(workspace_id, project_id, asset["id"])
        if record["usable_for_edit"]:
            usable[asset["id"]] = record
    accepted = 0
    rejected = 0
    requests: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    for scene_index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue
        duration = _scene_time(scene.get("duration_seconds"), "Durasi scene")
        by_type: dict[str, list[str]] = {}
        plan_ids: dict[str, str] = {}
        for asset_id in scene.get("asset_ids", []) if isinstance(scene.get("asset_ids"), list) else []:
            normalized = _uuid(asset_id, "Asset ID scene")
            asset = _media_evidence(workspace_id, project_id, normalized)
            plan_ids[normalized] = asset["asset_id"]
            evidence_rows.append({
                "scene_index": scene_index, "scene_title": scene.get("title", ""),
                "asset_id": asset["asset_id"], "asset_type": asset["asset_type"],
                "rights_state": asset["rights_state"], "state": asset["state"],
                "match_basis": "scene_plan_asset_id",
                "usable_for_edit": asset["usable_for_edit"], "blocking": asset["blocking"],
            })
            accepted += asset["usable_for_edit"]
            rejected += not asset["usable_for_edit"]
            by_type.setdefault(asset["asset_type"], []).append(asset["asset_id"])
        requirement_media = [item for item in scene.get("media_requirements", []) if isinstance(item, dict)]
        if not requirement_media:
            requirement_media = []
        for requirement in requirement_media:
            media_type = requirement.get("media_type", "other")
            if media_type not in {"video", "image", "audio"}:
                continue
            if media_type == "audio":
                # Audio is attached to the first scene that has one, and the
                # requirement is satisfied by that linked audio.
                pass
            assigned = _normalize_scene_assignment(requirement.get("asset_assignment"), media_type)
            if media_type == "audio" and assigned is not None:
                # The first audio asset is the Scene Plan's narration source;
                # a later scene reuses it unless it names a different one.
                previous_audio = by_type.get("audio", [])
                if not previous_audio:
                    by_type.setdefault("audio", []).append(assigned)
                elif assigned not in previous_audio:
                    by_type.setdefault("audio", []).append(assigned)
                continue
            asset_id: str | None = None
            basis = "requirement_asset_assignment"
            if assigned in usable:
                asset_id = assigned
            elif assigned is not None:
                evidence_rows.append({
                    "scene_index": scene_index, "scene_title": scene.get("title", ""),
                    "asset_id": assigned, "asset_type": "unknown", "rights_state": "unknown",
                    "state": "unknown", "match_basis": "requirement_asset_assignment",
                    "usable_for_edit": False, "blocking": ["Media Asset pada assignment tidak ditemukan atau tidak dapat dipakai"],
                })
                rejected += 1
                continue
            else:
                candidates = usable.get(media_type, [])
                if candidates:
                    asset_id = sorted(candidates, key=lambda item: (-len(item["title"]), item["asset_id"]))[0]["asset_id"]
                    basis = "requirement_metadata_suggestion"
                    accepted += 1
                else:
                    rejected += 1
                    evidence_rows.append({
                        "scene_index": scene_index, "scene_title": scene.get("title", ""),
                        "asset_id": "", "asset_type": media_type, "rights_state": "unknown",
                        "state": "unknown", "match_basis": "none",
                        "usable_for_edit": False,
                        "blocking": ["Tidak ada Media Asset tersedia untuk kebutuhan scene"],
                    })
                    continue
            record = usable[asset_id]
            evidence_rows.append({
                "scene_index": scene_index, "scene_title": scene.get("title", ""),
                "asset_id": asset_id, "asset_type": record["asset_type"],
                "rights_state": record["rights_state"], "state": record["state"],
                "match_basis": basis, "usable_for_edit": True, "blocking": [],
            })
            by_type.setdefault(media_type, []).append(asset_id)
        video_ids = by_type.get("video", [])
        image_ids = by_type.get("image", [])
        audio_ids = by_type.get("audio", [])
        if not audio_ids and any(
            item.get("media_type") == "audio" for item in requirement_media
        ):
            candidates = usable.get("audio", [])
            if candidates:
                audio_ids = [sorted(candidates, key=lambda item: (-len(item["title"]), item["asset_id"]))[0]["asset_id"]]
                by_type.setdefault("audio", []).extend(audio_ids)
        if not video_ids and not image_ids:
            rejected += 1
            evidence_rows.append({
                "scene_index": scene_index, "scene_title": scene.get("title", ""),
                "asset_id": "", "asset_type": "video", "rights_state": "unknown",
                "state": "unknown", "match_basis": "none", "usable_for_edit": False,
                "blocking": ["Scene tidak memiliki klip visual yang dapat dipakai"],
            })
            continue
        visual_ids = video_ids + image_ids
        if not video_ids:
            visual_ids = [image_ids[0]]
        requests.append({
            "scene_index": scene_index,
            "scene_title": scene.get("title", ""),
            "start_ms": 0,
            "duration_ms": duration,
            "source_in_ms": 0,
            "video_asset_id": visual_ids[0],
            "audio_asset_id": audio_ids[0] if audio_ids else None,
            "plan_media_ids": list(plan_ids.values()),
            "evidence": [row for row in evidence_rows if row["scene_index"] == scene_index],
        })
    if not requests:
        raise WorkspaceError("Scene Plan belum memiliki klip visual yang dapat dipakai")
    return requests, evidence_rows


def _build_edit_payload_from_scenes(
    workspace_id: str, project_id: str, scenes: list[dict[str, Any]],
    settings: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Build a normalized Edit Project payload with a contiguous visual sequence.

    Audio from the selected scene is placed on one audio track at the same time
    as its visual clip. Media assets are referenced, never copied.
    """
    requests, evidence_rows = _scene_clip_requests(workspace_id, project_id, scenes)
    tracks: list[dict[str, Any]] = []
    visual_track: dict[str, Any] = {
        "id": str(uuid.uuid4()), "name": "Track Visual", "track_type": "video",
        "enabled": True, "muted": False, "locked": False, "order": 0, "clips": [],
    }
    audio_track: dict[str, Any] | None = None
    cursor = 0
    for request in requests:
        visual_clip = {
            "id": str(uuid.uuid4()),
            "clip_type": "video" if request.get("video_asset_id") in _asset_ids(workspace_id, project_id, {"video"}) else "image",
            "asset_id": request["video_asset_id"],
            "title": f"{request['scene_title']} · visual",
            "start_ms": cursor,
            "duration_ms": request["duration_ms"],
            "source_in_ms": 0, "source_out_ms": None,
            "properties": {"x": 0.0, "y": 0.0, "scale": 1.0, "opacity": 1.0},
            "keyframes": [], "transition_in": None, "transition_out": None,
            "notes": "",
        }
        visual_track["clips"].append(visual_clip)
        audio_asset_id = request.get("audio_asset_id")
        if audio_asset_id:
            audio_track = audio_track or {
                "id": str(uuid.uuid4()), "name": "Track Audio", "track_type": "audio",
                "enabled": True, "muted": False, "locked": False, "order": 1, "clips": [],
            }
            audio_track["clips"].append({
                "id": str(uuid.uuid4()), "clip_type": "audio", "asset_id": audio_asset_id,
                "title": f"{request['scene_title']} · audio",
                "start_ms": cursor, "duration_ms": request["duration_ms"],
                "source_in_ms": 0, "source_out_ms": None,
                "properties": {"gain_db": 0.0, "fade_in_ms": 0, "fade_out_ms": 0},
                "keyframes": [], "transition_in": None, "transition_out": None,
                "notes": "",
            })
        cursor += request["duration_ms"]
    if audio_track is not None:
        tracks.extend([visual_track, audio_track])
    else:
        tracks.append(visual_track)
    data = {
        "deliverable_type": "video",
        "settings": settings or {"width": 1920, "height": 1080, "frame_rate": 30.0},
        "tracks": tracks,
        "notes": "",
    }
    return data, requests, evidence_rows


def _asset_ids(workspace_id: str, project_id: str, types: set[str]) -> set[str]:
    return {asset["id"] for asset in list_assets(workspace_id, project_id) if asset.get("asset_type") in types}


def _scene_manifest_from_plan(
    workspace_id: str, project_id: str,
    requests: list[dict[str, Any]], evidence_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    by_scene: dict[int, list[dict[str, Any]]] = {}
    for row in evidence_rows:
        by_scene.setdefault(int(row["scene_index"]), []).append(row)
    scene_rows = []
    for request in requests:
        rows = by_scene.get(request["scene_index"], [])
        missing = sum(1 for row in rows if not row["usable_for_edit"])
        pending = sum(1 for row in rows if row["usable_for_edit"] and row["rights_state"] == "unknown")
        scene_rows.append({
            "scene_index": request["scene_index"],
            "scene_title": request["scene_title"],
            "duration_ms": request["duration_ms"],
            "visual_asset_id": request["video_asset_id"],
            "audio_asset_id": request.get("audio_asset_id"),
            "usable_clips": 1,
            "media_rows": rows,
            "status": "ready" if missing == 0 and pending == 0 else ("rights_review" if pending and missing == 0 else "needs_review"),
        })
    return {
        "schema_version": 1,
        "kind": "csnext_scene_plan_to_edit_project",
        "project_id": project_id,
        "scene_count": len(scene_rows),
        "scenes": scene_rows,
        "totals": {
            "scenes": len(scene_rows),
            "media_rows": len(evidence_rows),
            "scenes_with_media": sum(
                1 for row in scene_rows if row["media_rows"]
            ),
            "accepted": sum(1 for row in evidence_rows if row["usable_for_edit"]),
            "rejected": sum(1 for row in evidence_rows if not row["usable_for_edit"]),
            "pending_rights": sum(1 for row in evidence_rows if row["usable_for_edit"] and row["rights_state"] == "unknown"),
        },
        "notice": "Klip diambil dari Scene Plan; Media Asset yang dipakai ada di Project atau Library Workspace. "
                  "Aset sumber tidak ditulis ulang dan hanya ditautkan.",
    }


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
                    encoded_value = json.dumps(frame.get("value"), ensure_ascii=False, allow_nan=False)
                except (TypeError, ValueError, RecursionError) as exc:
                    raise WorkspaceError("Nilai Keyframe harus JSON valid") from exc
                frame_value = json.loads(encoded_value)
                if property_name in KEYFRAME_VALUE_RANGES:
                    low, high = KEYFRAME_VALUE_RANGES[property_name]
                    if (
                        isinstance(frame_value, bool) or not isinstance(frame_value, (int, float))
                        or frame_value != frame_value or not low <= float(frame_value) <= high
                    ):
                        raise WorkspaceError(
                            f"Nilai Keyframe {property_name} harus berupa angka {low:g} sampai {high:g}"
                        )
                    frame_value = float(frame_value)
                normalized_keyframes.append({
                    "property": property_name, "time_ms": time_ms,
                    "value": frame_value, "interpolation": interpolation,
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
    properties: Any = None, notes: Any = "", keyframes: Any = None,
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
    if keyframes is not None and not isinstance(keyframes, list):
        raise WorkspaceError("keyframes harus berupa daftar")
    clip = {
        "id": str(uuid.uuid4()), "clip_type": clip_type, "asset_id": asset_id,
        "title": title, "start_ms": start, "duration_ms": duration,
        "source_in_ms": source_in_ms, "source_out_ms": source_out_ms,
        "properties": props, "keyframes": [] if keyframes is None else keyframes,
        "transition_in": normalized_in, "transition_out": normalized_out, "notes": notes,
    }
    track.setdefault("clips", []).append(clip)
    return _commit_data(path, record, workspace_id, project_id, data)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".editing-update.lock")
def update_edit_clip(
    workspace_id: str, project_id: str, edit_id: Any, track_id: Any, clip_id: Any, *,
    title: Any = None, notes: Any = None, gain_db: Any = None,
    fade_in_ms: Any = None, fade_out_ms: Any = None, properties: Any = None,
    keyframes: Any = None,
    transition_in: Any = _UNSET, transition_out: Any = _UNSET,
) -> dict[str, Any]:
    if all(value is None for value in (title, notes, gain_db, fade_in_ms, fade_out_ms, properties, keyframes)) and transition_in is _UNSET and transition_out is _UNSET:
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
    if keyframes is not None:
        if not isinstance(keyframes, list):
            raise WorkspaceError("keyframes harus berupa daftar")
        clip["keyframes"] = keyframes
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


CLIP_COMPARE_FIELDS = (
    "clip_type", "asset_id", "title", "start_ms", "duration_ms", "source_in_ms",
    "source_out_ms", "properties", "keyframes", "transition_in", "transition_out", "notes",
)
TRACK_COMPARE_FIELDS = ("name", "track_type", "enabled", "muted", "locked", "order")


def _clip_index(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for track in data.get("tracks", []):
        if not isinstance(track, dict):
            continue
        for clip in track.get("clips", []):
            if isinstance(clip, dict) and clip.get("id"):
                index[clip["id"]] = {"track_id": track.get("id", ""), "clip": clip}
    return index


def _track_index(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        track["id"]: track for track in data.get("tracks", [])
        if isinstance(track, dict) and track.get("id")
    }


def compare_edit_revisions(
    workspace_id: str, project_id: str, edit_id: Any, from_revision: Any, to_revision: Any,
) -> dict[str, Any]:
    """Describe what changed between two revisions of one Edit Project.

    Read-only: compares stored snapshots, reports added/removed/changed tracks,
    clips, and settings. It never changes the Edit Project.
    """
    before = get_edit_revision(workspace_id, project_id, edit_id, from_revision)
    after = get_edit_revision(workspace_id, project_id, edit_id, to_revision)
    before_data = before.get("data") if isinstance(before.get("data"), dict) else {}
    after_data = after.get("data") if isinstance(after.get("data"), dict) else {}
    before_tracks = _track_index(before_data)
    after_tracks = _track_index(after_data)
    tracks_added = [
        {"track_id": tid, "name": track.get("name", ""), "track_type": track.get("track_type", ""),
         "clip_count": len(track.get("clips", []))}
        for tid, track in after_tracks.items() if tid not in before_tracks
    ]
    tracks_removed = [
        {"track_id": tid, "name": track.get("name", ""), "track_type": track.get("track_type", ""),
         "clip_count": len(track.get("clips", []))}
        for tid, track in before_tracks.items() if tid not in after_tracks
    ]
    tracks_changed = []
    for tid, after_track in after_tracks.items():
        before_track = before_tracks.get(tid)
        if before_track is None:
            continue
        changes = [
            {"field": field, "from": before_track.get(field), "to": after_track.get(field)}
            for field in TRACK_COMPARE_FIELDS
            if before_track.get(field) != after_track.get(field)
        ]
        if changes:
            tracks_changed.append({
                "track_id": tid, "name": after_track.get("name", ""),
                "track_type": after_track.get("track_type", ""), "changes": changes,
            })
    before_clips = _clip_index(before_data)
    after_clips = _clip_index(after_data)
    clips_added = [
        {"clip_id": cid, "track_id": entry["track_id"], "title": entry["clip"].get("title", ""),
         "clip_type": entry["clip"].get("clip_type", "")}
        for cid, entry in after_clips.items() if cid not in before_clips
    ]
    clips_removed = [
        {"clip_id": cid, "track_id": entry["track_id"], "title": entry["clip"].get("title", ""),
         "clip_type": entry["clip"].get("clip_type", "")}
        for cid, entry in before_clips.items() if cid not in after_clips
    ]
    clips_changed = []
    for cid, after_entry in after_clips.items():
        before_entry = before_clips.get(cid)
        if before_entry is None:
            continue
        before_clip = before_entry["clip"]
        after_clip = after_entry["clip"]
        changes = [
            {"field": field, "from": before_clip.get(field), "to": after_clip.get(field)}
            for field in CLIP_COMPARE_FIELDS
            if before_clip.get(field) != after_clip.get(field)
        ]
        moved = before_entry["track_id"] != after_entry["track_id"]
        if moved:
            changes.insert(0, {
                "field": "track_id", "from": before_entry["track_id"], "to": after_entry["track_id"],
            })
        if changes:
            clips_changed.append({
                "clip_id": cid, "track_id": after_entry["track_id"],
                "title": after_clip.get("title", ""), "clip_type": after_clip.get("clip_type", ""),
                "changes": changes,
            })
    before_settings = before_data.get("settings") if isinstance(before_data.get("settings"), dict) else {}
    after_settings = after_data.get("settings") if isinstance(after_data.get("settings"), dict) else {}
    settings_changes = [
        {"key": key, "from": before_settings.get(key), "to": after_settings.get(key)}
        for key in sorted(set(before_settings) | set(after_settings))
        if before_settings.get(key) != after_settings.get(key)
    ]
    before_duration = before_data.get("duration_ms", 0) or 0
    after_duration = after_data.get("duration_ms", 0) or 0
    totals = {
        "tracks_added": len(tracks_added), "tracks_removed": len(tracks_removed),
        "tracks_changed": len(tracks_changed), "clips_added": len(clips_added),
        "clips_removed": len(clips_removed), "clips_changed": len(clips_changed),
        "settings_changed": len(settings_changes),
    }
    changed = bool(
        any(totals.values())
        or before.get("title") != after.get("title")
        or before_data.get("deliverable_type", "video") != after_data.get("deliverable_type", "video")
        or before_duration != after_duration
    )
    return {
        "kind": "csnext_edit_revision_comparison",
        "workspace_id": workspace_id,
        "project_id": project_id,
        "edit_project_id": _uuid(edit_id, "ID Edit Project"),
        "from_revision": before.get("revision"),
        "to_revision": after.get("revision"),
        "changed": changed,
        "title": {"from": before.get("title", ""), "to": after.get("title", ""),
                   "changed": before.get("title") != after.get("title")},
        "deliverable_type": {
            "from": before_data.get("deliverable_type", "video"),
            "to": after_data.get("deliverable_type", "video"),
            "changed": before_data.get("deliverable_type", "video") != after_data.get("deliverable_type", "video"),
        },
        "duration": {
            "from_ms": before_duration, "to_ms": after_duration,
            "delta_ms": after_duration - before_duration,
        },
        "settings_changes": settings_changes,
        "tracks": {"added": tracks_added, "removed": tracks_removed, "changed": tracks_changed},
        "clips": {"added": clips_added, "removed": clips_removed, "changed": clips_changed},
        "totals": totals,
        "notes": ["Perbandingan bersifat read-only; Edit Project tidak diubah."],
    }


ADAPTIVE_DELIVERABLES = frozenset({"video", "audio", "image", "carousel", "document"})
ASPECT_RATIO_DIMENSIONS = {
    "16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080),
    "4:5": (1080, 1350), "4:3": (1440, 1080), "3:4": (1080, 1440),
}
DEFAULT_LOUDNESS_TARGET_LUFS = -14.0
DELIVERABLE_KEYWORDS = (
    ("audio", ("audio", "podcast", "musik", "music", "lagu", "voice")),
    ("carousel", ("carousel", "karousel", "slide", "swipe")),
    ("document", ("document", "dokumen", "artikel", "article", "blog", "newsletter", "laporan", "report")),
    ("image", ("image", "gambar", "foto", "poster", "thumbnail", "still", "infografis")),
    ("video", ("video", "reel", "shorts", "film", "vlog")),
)


def _latest_content_type(workspace_id: str, project_id: str) -> str:
    from engine.artifacts import list_artifacts

    for artifact in list_artifacts(workspace_id, project_id, artifact_type="concept"):
        data = artifact.get("data") if isinstance(artifact.get("data"), dict) else {}
        custom = data.get("custom_fields") if isinstance(data.get("custom_fields"), dict) else {}
        treatment = custom.get("creative_treatment") if isinstance(custom.get("creative_treatment"), dict) else {}
        value = str(treatment.get("content_type") or "").strip()
        if not value:
            value = str(data.get("format") or "").strip()
        if value:
            return value
    return ""


def _deliverable_from_content_type(value: str) -> str | None:
    lowered = value.casefold()
    for deliverable, keywords in DELIVERABLE_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return deliverable
    return None


def plan_adaptive_edit(
    workspace_id: str,
    project_id: str,
    *,
    deliverable_type: Any = None,
    aspect_ratio: Any = None,
    platform: Any = None,
    target_duration_seconds: Any = None,
    title: Any = None,
    notes: Any = None,
) -> dict[str, Any]:
    """Propose an Edit Project payload adapted to the Project's content and brief.

    The plan is derived from the current Scene Plan (scene order, durations,
    linked or suggested Project media), the latest Concept/treatment content
    type, and optional format inputs. It is a proposal only: nothing is saved
    and no asset is changed. The user reviews it and saves it explicitly with
    editing.project.create.
    """
    from engine.planning import get_plan

    project = get_project(workspace_id, project_id)
    if platform is not None:
        platform = _text(platform, "Platform", 80)
    if aspect_ratio is not None:
        aspect_ratio = _text(aspect_ratio, "Rasio aspek", 12)
        if aspect_ratio not in ASPECT_RATIO_DIMENSIONS:
            raise WorkspaceError(
                "Rasio aspek harus salah satu dari: " + ", ".join(sorted(ASPECT_RATIO_DIMENSIONS))
            )
    content_type = _latest_content_type(workspace_id, project_id)
    rationale: list[str] = []
    if deliverable_type is not None:
        if not isinstance(deliverable_type, str) or deliverable_type not in ADAPTIVE_DELIVERABLES:
            raise WorkspaceError(
                "Deliverable rencana edit harus salah satu dari: "
                + ", ".join(sorted(ADAPTIVE_DELIVERABLES))
            )
        deliverable = deliverable_type
        rationale.append(f"Deliverable '{deliverable}' dipilih oleh pengguna.")
    else:
        derived = _deliverable_from_content_type(content_type)
        if derived is not None:
            deliverable = derived
            rationale.append(
                f"Deliverable '{deliverable}' diturunkan dari jenis konten Concept/treatment: '{content_type}'."
            )
        else:
            deliverable = "video"
            rationale.append(
                "Deliverable default 'video' karena jenis konten Concept/treatment belum ada atau tidak dikenali"
                + (f" ('{content_type}')" if content_type else "")
                + "."
            )
    if aspect_ratio is None:
        lowered_platform = (platform or "").casefold()
        if any(token in lowered_platform for token in ("tiktok", "reel", "short", "instagram", "story", "shorts")):
            aspect_ratio = "9:16"
            rationale.append("Rasio aspek default 9:16 dari platform " + platform + ".")
        else:
            aspect_ratio = "16:9"
            rationale.append("Rasio aspek default 16:9 dipilih karena rasio aspek tidak diberikan.")
    else:
        rationale.append(f"Rasio aspek {aspect_ratio} dipilih oleh pengguna.")
    width, height = ASPECT_RATIO_DIMENSIONS[aspect_ratio]
    settings: dict[str, Any] = {"width": width, "height": height}
    if deliverable != "image":
        settings["frame_rate"] = 30.0
    if deliverable in {"video", "audio"}:
        settings["loudness_target_lufs"] = DEFAULT_LOUDNESS_TARGET_LUFS
        rationale.append(
            f"Target loudness {DEFAULT_LOUDNESS_TARGET_LUFS:g} LUFS adalah nilai awal umum untuk streaming; "
            "bukan aturan resmi platform. Sesuaikan sebelum render final."
        )
    clean_notes = _text(notes, "Catatan rencana", 8_000) if notes is not None else ""
    current_revision = _plan_revision(workspace_id, project_id)
    scenes = _plan_scenes(workspace_id, project_id)
    data, requests, evidence_rows = _build_edit_payload_from_scenes(
        workspace_id, project_id, scenes, settings,
    )
    data["deliverable_type"] = deliverable
    if deliverable == "audio":
        audio_tracks = [track for track in data["tracks"] if track.get("track_type") == "audio"]
        if not audio_tracks:
            raise WorkspaceError(
                "Rencana audio tidak dapat dibuat: Scene Plan belum memiliki Media Asset audio yang dapat dipakai."
            )
        data["tracks"] = audio_tracks
    if clean_notes:
        data["notes"] = clean_notes
    normalized = _normalize_payload(workspace_id, project_id, data)
    planned_ms = normalized.get("duration_ms", 0) or 0
    # The proposal payload must be directly saveable by editing.project.create.
    payload = {key: value for key, value in normalized.items() if key != "duration_ms"}
    gaps: list[str] = []
    rejected_rows = [row for row in evidence_rows if not row.get("usable_for_edit")]
    for row in rejected_rows[:20]:
        blocking = "; ".join(str(item) for item in row.get("blocking", [])) or "media tidak dapat dipakai"
        gaps.append(f"Scene {int(row.get('scene_index', 0)) + 1} ({row.get('scene_title', '')}): {blocking}.")
    pending_rights = sum(
        1 for row in evidence_rows
        if row.get("usable_for_edit") and row.get("rights_state") == "unknown"
    )
    if pending_rights:
        gaps.append(
            f"{pending_rights} media dipakai dari metadata tanpa status hak yang jelas; tinjau hak sebelum publikasi."
        )
    has_audio_track = any(track.get("track_type") == "audio" for track in payload.get("tracks", []))
    if not has_audio_track and deliverable in {"video", "audio"}:
        gaps.append("Scene Plan tidak memiliki audio yang tertaut; rencana tidak memuat track audio.")
    duration_delta_ms = None
    if target_duration_seconds is not None:
        if isinstance(target_duration_seconds, bool) or not isinstance(target_duration_seconds, (int, float)):
            raise WorkspaceError("target_duration_seconds harus berupa angka")
        if target_duration_seconds != target_duration_seconds or not 1 <= float(target_duration_seconds) <= 86_400:
            raise WorkspaceError("target_duration_seconds harus di antara 1 dan 86400 detik")
        target_ms = int(round(float(target_duration_seconds) * 1000))
        duration_delta_ms = planned_ms - target_ms
        if abs(duration_delta_ms) > 1000:
            gaps.append(
                f"Durasi rencana {planned_ms} ms berbeda {abs(duration_delta_ms)} ms dari target {target_ms} ms; "
                "sesuaikan durasi clip atau Scene Plan secara manual."
            )
        else:
            rationale.append(f"Durasi rencana {planned_ms} ms sesuai target {target_ms} ms.")
    rationale.append(
        f"Urutan dan durasi klip mengikuti Scene Plan revisi {current_revision}: "
        f"{len(scenes)} scene, {len(requests)} klip visual dibangun; media hanya ditautkan."
    )
    clean_title = _text(title, "Judul Edit Project", 240) if title is not None else ""
    if not clean_title:
        base_title = str(project.get("title") or "").strip() or "Edit Project"
        clean_title = f"Rencana {deliverable} · {base_title}"[:240]
    return {
        "kind": "csnext_adaptive_edit_plan",
        "workspace_id": workspace_id,
        "project_id": project_id,
        "title": clean_title,
        "deliverable_type": deliverable,
        "aspect_ratio": aspect_ratio,
        "platform": platform or "",
        "settings": payload.get("settings", {}),
        "plan": payload,
        "source": {
            "scene_plan_revision": current_revision,
            "content_type": content_type,
            "scene_count": len(scenes),
            "visual_clip_count": len(requests),
            "planned_duration_ms": planned_ms,
            "accepted_media": sum(1 for row in evidence_rows if row.get("usable_for_edit")),
            "rejected_media": len(rejected_rows),
            "pending_rights_media": pending_rights,
            "target_duration_ms": (
                int(round(float(target_duration_seconds) * 1000))
                if target_duration_seconds is not None else None
            ),
            "duration_delta_ms": duration_delta_ms,
            "tracks": len(payload.get("tracks", [])),
        },
        "rationale": rationale,
        "gaps": gaps,
        "limitations": [
            "Rencana tidak disimpan otomatis; simpan sebagai Edit Project baru setelah ditinjau.",
            "Rencana tidak mengarang teks, transisi, atau keyframe yang tidak ada di Scene Plan.",
            "Status hak media dan perubahan Scene Plan setelah rencana dibuat tetap perlu ditinjau ulang.",
        ],
        "saved": False,
        "next": "Tinjau rencana lalu simpan lewat editing.project.create.",
    }
