"""Platform variants derived from one master Edit Project.

Each variant is a separate Edit Project adapted to a destination preset. The
master is never modified. The variant keeps the master revision it came from
so later master edits can be reported as stale without silently changing it.

Platform duration limits below are conservative defaults, not a guarantee of
current platform rules. Users must check the destination's latest rules and
review the adapted cut before publishing.
"""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.editing import create_edit_project, get_edit_project
from engine.projects import _project_dir, get_project
from engine.workspaces import WorkspaceError, _now

PLATFORM_PRESETS: dict[str, dict[str, Any]] = {
    "youtube_shorts": {
        "destination": "youtube_shorts", "label": "YouTube Shorts",
        "deliverable_type": "video", "width": 1080, "height": 1920,
        "aspect_ratio": "9:16", "max_duration_seconds": 60,
    },
    "instagram_reels": {
        "destination": "instagram_reels", "label": "Instagram Reels",
        "deliverable_type": "video", "width": 1080, "height": 1920,
        "aspect_ratio": "9:16", "max_duration_seconds": 90,
    },
    "tiktok": {
        "destination": "tiktok", "label": "TikTok",
        "deliverable_type": "video", "width": 1080, "height": 1920,
        "aspect_ratio": "9:16", "max_duration_seconds": 180,
    },
    "youtube_long": {
        "destination": "youtube_long", "label": "YouTube",
        "deliverable_type": "video", "width": 1920, "height": 1080,
        "aspect_ratio": "16:9", "max_duration_seconds": None,
    },
    "instagram_feed": {
        "destination": "instagram_feed", "label": "Instagram Feed 4:5",
        "deliverable_type": "video", "width": 1080, "height": 1350,
        "aspect_ratio": "4:5", "max_duration_seconds": None,
    },
    "instagram_carousel": {
        "destination": "instagram_carousel", "label": "Instagram Carousel",
        "deliverable_type": "carousel", "width": 1080, "height": 1350,
        "aspect_ratio": "4:5", "max_duration_seconds": None,
    },
    "article_document": {
        "destination": "article_document", "label": "Artikel / Dokumen",
        "deliverable_type": "document", "width": 0, "height": 0,
        "aspect_ratio": "", "max_duration_seconds": None,
    },
}
VARIANT_KIND = "csnext_platform_variant"
MAX_METADATA_TEXT = {"title": 240, "description": 4000, "cta": 300}
MAX_HASHTAGS = 30
MASTER_SETTING_KEYS = ("frame_rate", "background", "sample_rate", "channels", "loudness_target_lufs", "ducking")


def list_platform_presets() -> list[dict[str, Any]]:
    return [
        {
            **copy.deepcopy(preset),
            "duration_limit_is_default": preset["max_duration_seconds"] is not None,
        }
        for preset in PLATFORM_PRESETS.values()
    ]


def _variants_root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "variants"
    if root.is_symlink():
        raise WorkspaceError("Direktori varian platform tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi varian platform tidak aman")
    return root.resolve(strict=True)


def _variant_id(value: Any) -> str:
    if not isinstance(value, str):
        raise WorkspaceError("ID varian platform tidak valid")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise WorkspaceError("ID varian platform tidak valid") from exc
    if str(parsed) != value.lower():
        raise WorkspaceError("ID varian platform tidak valid")
    return value.lower()


def _variant_path(workspace_id: str, project_id: str, variant_id: str) -> Path:
    root = _variants_root(workspace_id, project_id)
    path = root / f"{variant_id}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != root:
        raise WorkspaceError("Varian platform tidak ditemukan atau tidak aman")
    return path


def _read_variant(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Varian platform tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data varian platform rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data varian platform tidak didukung")
    return record


def _write_variant(root: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".variant-", suffix=".tmp", dir=root)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except (OSError, TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Gagal menyimpan varian platform") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _clean_text(value: Any, field: str, limit: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    clean = value.strip()
    if len(clean) > limit:
        raise WorkspaceError(f"{field} maksimal {limit} karakter")
    if any(ord(char) < 32 and char not in "\n\t" for char in clean):
        raise WorkspaceError(f"{field} mengandung karakter kontrol")
    return clean


def _normalize_metadata(value: Any, default_title: str) -> dict[str, Any]:
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise WorkspaceError("metadata varian harus berupa objek JSON")
    allowed = {"title", "description", "hashtags", "cta"}
    if set(value) - allowed:
        raise WorkspaceError("metadata varian berisi field yang tidak dikenal")
    title = _clean_text(value.get("title"), "Judul metadata", MAX_METADATA_TEXT["title"]) or default_title[:MAX_METADATA_TEXT["title"]]
    description = _clean_text(value.get("description"), "Deskripsi metadata", MAX_METADATA_TEXT["description"])
    cta = _clean_text(value.get("cta"), "CTA metadata", MAX_METADATA_TEXT["cta"])
    raw_tags = value.get("hashtags", [])
    if isinstance(raw_tags, str):
        raw_tags = [item.strip() for item in re.split(r"[\s,]+", raw_tags) if item.strip()]
    if not isinstance(raw_tags, list) or len(raw_tags) > MAX_HASHTAGS:
        raise WorkspaceError(f"hashtags harus berupa daftar maksimal {MAX_HASHTAGS} item")
    hashtags: list[str] = []
    for item in raw_tags:
        tag = _clean_text(item, "Hashtag", 60)
        if not tag:
            continue
        tag = tag if tag.startswith("#") else f"#{tag}"
        if not re.fullmatch(r"#[A-Za-z0-9_]{1,59}", tag):
            raise WorkspaceError("Hashtag hanya boleh berisi huruf, angka, dan garis bawah")
        if tag not in hashtags:
            hashtags.append(tag)
    return {"title": title, "description": description, "hashtags": hashtags, "cta": cta}


def _preview_duration(value: Any, default: int | None) -> int | None:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WorkspaceError("max_duration_seconds harus berupa angka")
    number = float(value)
    if number != number or not 1 <= number <= 3600:
        raise WorkspaceError("max_duration_seconds harus di antara 1 dan 3600 detik")
    return int(round(number * 1000))


def _has_visual_base(tracks: list[dict[str, Any]]) -> bool:
    return any(
        isinstance(track, dict) and track.get("track_type") in {"video", "image"}
        and track.get("enabled", True) and not track.get("muted", False)
        and isinstance(track.get("clips"), list) and track["clips"]
        for track in tracks
    )


def _trim_clip(clip: dict[str, Any], new_duration: int) -> dict[str, Any]:
    trimmed = copy.deepcopy(clip)
    trimmed["duration_ms"] = new_duration
    properties = trimmed.get("properties")
    if isinstance(properties, dict):
        fade_in = int(properties.get("fade_in_ms", 0) or 0)
        fade_out = int(properties.get("fade_out_ms", 0) or 0)
        fade_in = min(fade_in, new_duration)
        fade_out = min(fade_out, new_duration)
        if fade_in + fade_out > new_duration:
            fade_out = new_duration - fade_in
        if "fade_in_ms" in properties:
            properties["fade_in_ms"] = fade_in
        if "fade_out_ms" in properties:
            properties["fade_out_ms"] = fade_out
    keyframes = trimmed.get("keyframes")
    if isinstance(keyframes, list):
        kept_frames = []
        for frame in keyframes:
            if not isinstance(frame, dict):
                kept_frames.append(frame)
                continue
            time_ms = frame.get("time_ms")
            if isinstance(time_ms, int) and not isinstance(time_ms, bool) and time_ms > new_duration:
                continue
            kept_frames.append(frame)
        trimmed["keyframes"] = kept_frames
    for key in ("transition_in", "transition_out"):
        transition = trimmed.get(key)
        if isinstance(transition, dict):
            duration = transition.get("duration_ms")
            if isinstance(duration, int) and duration > new_duration:
                trimmed[key] = None
    return trimmed


def _adapt_tracks(tracks: list[Any], limit_ms: int | None) -> tuple[list[dict[str, Any]], int, int, int]:
    """Trim tracks to a duration limit and return tracks plus clip counts."""
    result: list[dict[str, Any]] = []
    dropped_clips = 0
    kept_clips = 0
    edited_clips = 0
    for raw_track in tracks:
        if not isinstance(raw_track, dict):
            continue
        track = copy.deepcopy(raw_track)
        clips = track.get("clips") if isinstance(track.get("clips"), list) else []
        kept: list[dict[str, Any]] = []
        for clip in clips:
            if not isinstance(clip, dict):
                continue
            start_ms = clip.get("start_ms", 0)
            duration_ms = clip.get("duration_ms", 0)
            if not isinstance(start_ms, int) or isinstance(start_ms, bool) or start_ms < 0:
                raise WorkspaceError("Posisi awal clip master tidak valid")
            if not isinstance(duration_ms, int) or isinstance(duration_ms, bool) or duration_ms < 1:
                raise WorkspaceError("Durasi clip master tidak valid")
            if limit_ms is not None and start_ms >= limit_ms:
                dropped_clips += 1
                continue
            if limit_ms is not None and start_ms + duration_ms > limit_ms:
                kept.append(_trim_clip(clip, limit_ms - start_ms))
                edited_clips += 1
            else:
                kept.append(copy.deepcopy(clip))
            kept_clips += 1
        track["clips"] = kept
        result.append(track)
    return result, kept_clips, dropped_clips, edited_clips


def _adapt_data(
    workspace_id: str, project_id: str, master: dict[str, Any], preset: dict[str, Any],
    *, max_duration_ms: int | None, width: int | None, height: int | None,
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    master_data = copy.deepcopy(master.get("data") if isinstance(master.get("data"), dict) else {})
    source_deliverable = str(master_data.get("deliverable_type", "video"))
    target_deliverable = str(preset["deliverable_type"])
    source_tracks = master_data.get("tracks") if isinstance(master_data.get("tracks"), list) else []
    source_duration_ms = 0
    for track in source_tracks:
        if not isinstance(track, dict):
            continue
        for clip in track.get("clips", []):
            if isinstance(clip, dict):
                start = clip.get("start_ms", 0)
                duration = clip.get("duration_ms", 0)
                if isinstance(start, int) and isinstance(duration, int):
                    source_duration_ms = max(source_duration_ms, start + duration)
    warnings: list[str] = []
    rules: list[str] = []
    target_width = width if width is not None else int(preset["width"])
    target_height = height if height is not None else int(preset["height"])
    if target_deliverable in {"video", "carousel"} and not _has_visual_base(source_tracks):
        raise WorkspaceError(
            "Master tidak memiliki track visual video/gambar aktif; varian video atau carousel tidak dapat dibuat."
        )
    if target_deliverable == "document":
        tracks, kept, dropped, edited = _adapt_tracks(source_tracks, None)
        settings: dict[str, Any] = {}
        rules.append("Deliverable menjadi dokumen Markdown; urutan timeline, catatan, dan lapisan teks dipertahankan.")
        if dropped or edited:
            raise WorkspaceError("Adaptasi dokumen tidak boleh memotong clip")
    else:
        limit_ms = max_duration_ms
        if limit_ms is not None and limit_ms < 1:
            raise WorkspaceError("Batas durasi varian tidak valid")
        tracks, kept, dropped, edited = _adapt_tracks(source_tracks, limit_ms)
        master_settings = master_data.get("settings") if isinstance(master_data.get("settings"), dict) else {}
        settings = {
            key: copy.deepcopy(value) for key, value in master_settings.items()
            if key in MASTER_SETTING_KEYS
        }
        settings["width"] = target_width
        settings["height"] = target_height
        if preset.get("aspect_ratio"):
            settings["aspect_ratio"] = preset["aspect_ratio"]
        if target_deliverable == "video" and "frame_rate" not in settings:
            settings["frame_rate"] = 30.0
        rules.append(
            f"Kanvas diatur ke {target_width}×{target_height} ({preset.get('aspect_ratio') or 'bebas'}); "
            "media sumber diskalakan dan diberi padding oleh renderer."
        )
        if limit_ms is not None:
            if edited or dropped:
                warnings.append(
                    f"Timeline dipotong dari {source_duration_ms} ms menjadi maksimal {limit_ms} ms mengikuti batas durasi default tujuan; "
                    "periksa ulang pembuka, pesan inti, dan penutup."
                )
                rules.append(f"Durasi dibatasi {limit_ms} ms; {edited} clip dipendekkan dan {dropped} clip setelah batas dibuang.")
            else:
                rules.append(f"Durasi master {source_duration_ms} ms sudah di bawah batas default {limit_ms} ms.")
            warnings.append(
                "Batas durasi platform adalah default yang dapat berubah; periksa aturan platform terbaru sebelum publikasi."
            )
        if source_deliverable != target_deliverable:
            warnings.append(
                f"Deliverable berubah dari {source_deliverable} menjadi {target_deliverable}; "
                "tinjau ulang urutan slide/teks untuk format tujuan."
            )
            rules.append(f"Deliverable diadaptasi dari {source_deliverable} ke {target_deliverable}.")
    adapted_duration_ms = 0
    for track in tracks:
        for clip in track.get("clips", []):
            if isinstance(clip, dict):
                adapted_duration_ms = max(
                    adapted_duration_ms,
                    int(clip.get("start_ms", 0)) + int(clip.get("duration_ms", 0)),
                )
    data = {
        "deliverable_type": target_deliverable,
        "settings": settings,
        "tracks": tracks,
        "notes": str(master_data.get("notes", "") or ""),
    }
    adaptation = {
        "source_deliverable_type": source_deliverable,
        "deliverable_type": target_deliverable,
        "source_duration_ms": source_duration_ms,
        "adapted_duration_ms": adapted_duration_ms,
        "width": target_width,
        "height": target_height,
        "aspect_ratio": str(preset.get("aspect_ratio") or ""),
        "max_duration_ms": max_duration_ms if target_deliverable != "document" else None,
        "trimmed": bool(adapted_duration_ms < source_duration_ms),
        "kept_clips": kept,
        "dropped_clips": dropped,
        "edited_clips": edited,
        "rules": rules,
    }
    return data, adaptation, warnings


def _verify_record(workspace_id: str, project_id: str, record: dict[str, Any]) -> dict[str, Any]:
    captured = record.get("master_revision")
    current_revision = None
    master_title = record.get("master_title", "")
    master_archived = False
    master_error = ""
    try:
        master = get_edit_project(workspace_id, project_id, record.get("master_edit_id"))
        current_revision = master.get("revision")
        master_title = master.get("title", master_title)
        master_archived = master.get("status") == "archived"
    except WorkspaceError as exc:
        master_error = str(exc)
    stale = False
    stale_reason = ""
    if master_error:
        stale = True
        stale_reason = "Master Edit Project tidak ditemukan atau tidak dapat dibaca."
    elif current_revision != captured:
        stale = True
        stale_reason = (
            f"Master berubah dari revisi {captured} ke revisi {current_revision}; "
            "tinjau ulang varian dan buat varian baru bila perlu."
        )
    variant_reachable = True
    variant_revision = None
    try:
        variant_edit = get_edit_project(workspace_id, project_id, record.get("variant_edit_id"))
        variant_revision = variant_edit.get("revision")
    except WorkspaceError:
        variant_reachable = False
    return {
        "kind": "csnext_platform_variant_verification",
        "id": record.get("id"),
        "workspace_id": workspace_id,
        "project_id": project_id,
        "destination": record.get("destination"),
        "destination_label": record.get("destination_label"),
        "master_edit_id": record.get("master_edit_id"),
        "master_title": master_title,
        "master_archived": master_archived,
        "captured_master_revision": captured,
        "current_master_revision": current_revision,
        "stale": stale,
        "stale_reason": stale_reason,
        "variant_edit_id": record.get("variant_edit_id"),
        "variant_reachable": variant_reachable,
        "variant_revision": variant_revision,
        "metadata": record.get("metadata", {}),
        "adaptation": record.get("adaptation", {}),
        "warnings": record.get("warnings", []),
        "created_at": record.get("created_at"),
    }


def create_platform_variant(
    workspace_id: str, project_id: str, master_edit_id: Any, destination: Any, *,
    title: Any = None, metadata: Any = None, max_duration_seconds: Any = None,
    width: Any = None, height: Any = None,
) -> dict[str, Any]:
    if destination not in PLATFORM_PRESETS:
        raise WorkspaceError(
            "Tujuan varian harus salah satu dari: " + ", ".join(sorted(PLATFORM_PRESETS))
        )
    preset = PLATFORM_PRESETS[destination]
    master = get_edit_project(workspace_id, project_id, master_edit_id)
    if master.get("status") == "archived":
        raise WorkspaceError("Master Edit Project yang diarsipkan tidak dapat dijadikan sumber varian")
    clean_title = _clean_text(title, "Judul Edit Project", 240)
    target_width = width
    target_height = height
    if target_width is not None:
        if isinstance(target_width, bool) or not isinstance(target_width, int) or not 16 <= target_width <= 4096 or target_width % 2:
            raise WorkspaceError("width harus bilangan bulat genap 16 sampai 4096")
    if target_height is not None:
        if isinstance(target_height, bool) or not isinstance(target_height, int) or not 16 <= target_height <= 4096 or target_height % 2:
            raise WorkspaceError("height harus bilangan bulat genap 16 sampai 4096")
    if preset["deliverable_type"] == "document" and (target_width is not None or target_height is not None):
        raise WorkspaceError("Varian dokumen tidak memakai width/height")
    duration_limit = _preview_duration(
        max_duration_seconds,
        int(preset["max_duration_seconds"] * 1000) if preset["max_duration_seconds"] is not None else None,
    )
    normalized_metadata = _normalize_metadata(metadata, str(master.get("title") or "Edit Project"))
    data, adaptation, warnings = _adapt_data(
        workspace_id, project_id, master, preset,
        max_duration_ms=duration_limit, width=target_width, height=target_height,
    )
    edit_title = clean_title or f"{master.get('title', 'Edit Project')} · {preset['label']}"[:240]
    variant_edit = create_edit_project(workspace_id, project_id, edit_title, data)
    root = _variants_root(workspace_id, project_id, create=True)
    variant_id = str(uuid.uuid4())
    now = _now()
    record = {
        "schema_version": 1, "kind": VARIANT_KIND, "id": variant_id,
        "workspace_id": workspace_id, "project_id": project_id,
        "destination": destination, "destination_label": preset["label"],
        "master_edit_id": master["id"], "master_title": master.get("title", ""),
        "master_revision": master.get("revision"),
        "variant_edit_id": variant_edit["id"], "variant_title": variant_edit.get("title", ""),
        "metadata": normalized_metadata, "adaptation": adaptation, "warnings": warnings,
        "created_at": now, "updated_at": now,
    }
    _write_variant(root, root / f"{variant_id}.json", record)
    result = _verify_record(workspace_id, project_id, record)
    result["variant_edit"] = {
        "id": variant_edit["id"], "title": variant_edit.get("title", ""),
        "revision": variant_edit.get("revision"),
    }
    return result


def get_platform_variant(workspace_id: str, project_id: str, variant_id: Any) -> dict[str, Any]:
    normalized = _variant_id(variant_id)
    record = _read_variant(_variant_path(workspace_id, project_id, normalized))
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
        raise WorkspaceError("Varian platform tidak cocok dengan Project")
    return _verify_record(workspace_id, project_id, record)


def list_platform_variants(
    workspace_id: str, project_id: str, *, master_edit_id: str | None = None,
) -> list[dict[str, Any]]:
    root = _variants_root(workspace_id, project_id)
    if not root.exists():
        return []
    rows: list[dict[str, Any]] = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            record = _read_variant(path)
        except WorkspaceError:
            continue
        if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
            continue
        if master_edit_id is not None and record.get("master_edit_id") != master_edit_id:
            continue
        rows.append(_verify_record(workspace_id, project_id, record))
    rows.sort(key=lambda item: (item.get("created_at") or "", item.get("id") or ""), reverse=True)
    return rows


def verify_platform_variant(workspace_id: str, project_id: str, variant_id: Any) -> dict[str, Any]:
    return get_platform_variant(workspace_id, project_id, variant_id)
