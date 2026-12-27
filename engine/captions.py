"""Editable timeline captions and SRT export.

Captions are built from the saved Script or Scene Plan text, not from speech
recognition. Timing is estimated from reading speed and marked as needing
review. SRT export reads the actual text/caption layers in the Edit Project.
"""
from __future__ import annotations

import copy
import hashlib
import re
import uuid
from typing import Any

from engine.artifacts import list_artifacts
from engine.editing import get_edit_project, update_edit_project
from engine.workspaces import WorkspaceError

AUTO_CAPTION_TRACK_NAME = "Caption otomatis"
AUTO_CAPTION_TITLE_PREFIX = "Caption draf"
MAX_CAPTION_CHUNKS = 80
MIN_CAPTION_MS = 200
DEFAULT_CHARS_PER_SECOND = 14.0
DEFAULT_MIN_DURATION_MS = 1200


def _editable(workspace_id: str, project_id: str, edit_id: Any) -> dict[str, Any]:
    edit = get_edit_project(workspace_id, project_id, edit_id)
    if edit.get("status") == "archived":
        raise WorkspaceError("Edit Project yang diarsipkan tidak dapat diubah caption-nya")
    return edit


def _sanitize_caption_text(value: Any, limit: int = 500) -> str:
    if not isinstance(value, str):
        return ""
    text = value.replace("{", "(").replace("}", ")").replace("\\", "/")
    text = "".join(char for char in text if ord(char) >= 32 or char in "\n\t")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:limit].strip()


def _timeline_duration_ms(data: dict[str, Any]) -> int:
    end_ms = 0
    for track in data.get("tracks", []) if isinstance(data.get("tracks"), list) else []:
        if not isinstance(track, dict):
            continue
        for clip in track.get("clips", []) if isinstance(track.get("clips"), list) else []:
            if not isinstance(clip, dict):
                continue
            start = clip.get("start_ms", 0)
            duration = clip.get("duration_ms", 0)
            if isinstance(start, int) and not isinstance(start, bool) and isinstance(duration, int) and not isinstance(duration, bool):
                end_ms = max(end_ms, start + duration)
    return end_ms


def _caption_entries(workspace_id: str, project_id: str, edit: dict[str, Any]) -> list[dict[str, Any]]:
    data = edit.get("data") if isinstance(edit.get("data"), dict) else {}
    entries: list[dict[str, Any]] = []
    tracks = data.get("tracks") if isinstance(data.get("tracks"), list) else []
    for track in sorted(
        [item for item in tracks if isinstance(item, dict)], key=lambda item: item.get("order", 0)
    ):
        if not track.get("enabled", True) or track.get("track_type") not in {"text", "captions", "graphics"}:
            continue
        for clip in sorted(
            [item for item in track.get("clips", []) if isinstance(item, dict)],
            key=lambda item: item.get("start_ms", 0),
        ):
            if clip.get("clip_type") != "text":
                continue
            properties = clip.get("properties") if isinstance(clip.get("properties"), dict) else {}
            text = _sanitize_caption_text(properties.get("text", ""))
            if not text:
                continue
            start_ms = clip.get("start_ms")
            duration_ms = clip.get("duration_ms")
            if (
                isinstance(start_ms, bool) or not isinstance(start_ms, int) or start_ms < 0
                or isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 1
            ):
                raise WorkspaceError("Waktu clip caption tidak valid")
            entries.append({
                "track_id": track.get("id", ""), "track_name": track.get("name", ""),
                "clip_id": clip.get("id", ""), "title": clip.get("title", ""),
                "start_ms": start_ms, "end_ms": start_ms + duration_ms, "duration_ms": duration_ms,
                "text": text,
            })
    entries.sort(key=lambda item: (item["start_ms"], item["end_ms"], item["clip_id"]))
    return entries


def list_edit_captions(workspace_id: str, project_id: str, edit_id: Any) -> dict[str, Any]:
    edit = get_edit_project(workspace_id, project_id, edit_id)
    entries = _caption_entries(workspace_id, project_id, edit)
    return {
        "kind": "csnext_timeline_captions",
        "edit_project_id": edit["id"],
        "revision": edit.get("revision"),
        "caption_count": len(entries),
        "captions": entries,
        "review_required": True,
        "notice": "Caption berasal dari lapisan teks timeline; periksa teks dan waktunya sebelum publikasi.",
    }


def _srt_time(ms: int) -> str:
    total = max(0, int(ms))
    hours, rest = divmod(total, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    seconds, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def export_edit_srt(workspace_id: str, project_id: str, edit_id: Any) -> dict[str, Any]:
    edit = get_edit_project(workspace_id, project_id, edit_id)
    entries = _caption_entries(workspace_id, project_id, edit)
    if not entries:
        raise WorkspaceError(
            "Timeline belum memiliki lapisan teks/caption. Buat caption dari Script atau tambahkan clip teks dulu."
        )
    overlapping = False
    for index in range(1, len(entries)):
        if entries[index]["start_ms"] < entries[index - 1]["end_ms"]:
            overlapping = True
            break
    blocks: list[str] = []
    for index, entry in enumerate(entries, start=1):
        text = entry["text"].replace("-->", "→").replace("\r\n", "\n").replace("\r", "\n")
        blocks.append(
            f"{index}\n{_srt_time(entry['start_ms'])} --> {_srt_time(entry['end_ms'])}\n{text}\n"
        )
    srt = "\n".join(blocks)
    warnings: list[str] = [
        "SRT dihasilkan dari lapisan teks/caption timeline, bukan dari pengenalan ucapan otomatis.",
        "Periksa ejaan, jeda, dan kesesuaian dengan audio sebelum publikasi.",
    ]
    if overlapping:
        warnings.append("Ada cue caption yang tumpang tindih; sebagian pemutar dapat menampilkannya bersamaan.")
    return {
        "kind": "csnext_caption_srt_export",
        "edit_project_id": edit["id"],
        "rendered_revision": edit.get("revision"),
        "cue_count": len(entries),
        "srt": srt,
        "sha256": hashlib.sha256(srt.encode("utf-8")).hexdigest(),
        "size_bytes": len(srt.encode("utf-8")),
        "overlapping": overlapping,
        "warnings": warnings,
        "review_required": True,
        "source": "timeline_text_layers",
        "captions": entries,
    }


def _split_caption_chunks(text: str, max_chars: int) -> list[str]:
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []
    chunks: list[str] = []
    current = ""
    for raw_word in normalized.split(" "):
        word = raw_word
        if not word:
            continue
        candidate = word if not current else f"{current} {word}"
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        while len(word) > max_chars:
            chunks.append(word[:max_chars])
            word = word[max_chars:]
        current = word
    if current:
        chunks.append(current)
    return [chunk for chunk in chunks if chunk.strip()]


def _caption_source(workspace_id: str, project_id: str) -> tuple[str, str, list[tuple[str, str]]]:
    scripts = [
        item for item in list_artifacts(workspace_id, project_id, artifact_type="script")
        if item.get("status") != "archived"
    ]
    if scripts:
        script = scripts[0]
        data = script.get("data") if isinstance(script.get("data"), list) else []
        segments: list[tuple[str, str]] = []
        for part in data:
            if not isinstance(part, dict):
                continue
            text = _sanitize_caption_text(part.get("text", ""), 8000)
            if text:
                segments.append((str(part.get("label", "") or "Script"), text))
        if segments:
            return "script", str(script.get("title", "Script")), segments
    plans = [
        item for item in list_artifacts(workspace_id, project_id, artifact_type="scene_plan")
        if item.get("status") != "archived"
    ]
    if plans:
        plan = plans[0]
        data = plan.get("data") if isinstance(plan.get("data"), list) else []
        segments = []
        for index, scene in enumerate(data):
            if not isinstance(scene, dict):
                continue
            text = _sanitize_caption_text(
                scene.get("narration") or scene.get("on_screen_text") or "", 4000
            )
            if text:
                segments.append((str(scene.get("title") or f"Scene {index + 1}"), text))
        if segments:
            return "scene_plan", str(plan.get("title", "Scene Plan")), segments
    raise WorkspaceError(
        "Belum ada Script atau Scene Plan berisi teks untuk dijadikan caption. Simpan Script dulu atau tambahkan clip teks."
    )


def generate_captions(
    workspace_id: str, project_id: str, edit_id: Any, *,
    chars_per_second: Any = DEFAULT_CHARS_PER_SECOND,
    min_duration_ms: Any = DEFAULT_MIN_DURATION_MS,
    max_chars: Any = 42,
    start_ms: Any = 0,
    replace_existing: Any = True,
) -> dict[str, Any]:
    """Create editable caption clips from the saved Script/Scene Plan text.

    This is text-derived, not speech recognition. The result is marked as
    estimated and must be reviewed. Existing clips on the automatic caption
    track are replaced when replace_existing is true; other tracks stay intact.
    """
    edit = _editable(workspace_id, project_id, edit_id)
    if isinstance(chars_per_second, bool) or not isinstance(chars_per_second, (int, float)) or not 6 <= float(chars_per_second) <= 30:
        raise WorkspaceError("chars_per_second harus di antara 6 dan 30")
    if isinstance(min_duration_ms, bool) or not isinstance(min_duration_ms, int) or not 500 <= min_duration_ms <= 6000:
        raise WorkspaceError("min_duration_ms harus bilangan bulat 500 sampai 6000")
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 16 <= max_chars <= 120:
        raise WorkspaceError("max_chars harus bilangan bulat 16 sampai 120")
    if isinstance(start_ms, bool) or not isinstance(start_ms, int) or start_ms < 0:
        raise WorkspaceError("start_ms harus bilangan bulat tidak negatif")
    if not isinstance(replace_existing, bool):
        raise WorkspaceError("replace_existing harus boolean")
    source_type, source_title, segments = _caption_source(workspace_id, project_id)
    chunks: list[str] = []
    for _label, text in segments:
        for chunk in _split_caption_chunks(text, max_chars):
            clean = _sanitize_caption_text(chunk, 500)
            if clean:
                chunks.append(clean)
            if len(chunks) > MAX_CAPTION_CHUNKS:
                raise WorkspaceError(f"Script menghasilkan lebih dari {MAX_CAPTION_CHUNKS} caption; pecah Script atau naikkan max_chars")
    if not chunks:
        raise WorkspaceError("Teks Script/Scene Plan tidak menghasilkan caption yang valid")
    data = copy.deepcopy(edit.get("data") if isinstance(edit.get("data"), dict) else {})
    data.pop("duration_ms", None)
    tracks = data.get("tracks") if isinstance(data.get("tracks"), list) else []
    timeline_ms = _timeline_duration_ms(data)
    warnings = [
        "Caption dibuat dari teks Script/Scene Plan, bukan pengenalan ucapan; waktu tiap caption adalah perkiraan kecepatan baca.",
        "Tinjau teks dan waktu caption terhadap audio sebelum publikasi.",
    ]
    raw_durations = [
        max(int(min_duration_ms), int(round(len(chunk) / float(chars_per_second) * 1000 / 50.0) * 50))
        for chunk in chunks
    ]
    available_ms = None
    if timeline_ms > 0:
        available_ms = timeline_ms - start_ms
        if available_ms < len(chunks) * MIN_CAPTION_MS:
            raise WorkspaceError(
                "Sisa durasi timeline tidak cukup untuk caption pada start_ms ini; kurangi start_ms atau perkecil teks."
            )
    total_ms = sum(raw_durations)
    if available_ms is not None and total_ms > available_ms:
        ratio = available_ms / float(total_ms)
        raw_durations = [max(MIN_CAPTION_MS, int(round(duration * ratio / 50.0) * 50)) for duration in raw_durations]
        overflow = sum(raw_durations) - available_ms
        while overflow > 0 and raw_durations:
            index = max(range(len(raw_durations)), key=lambda i: raw_durations[i])
            if raw_durations[index] <= MIN_CAPTION_MS:
                break
            reduce_by = min(50, raw_durations[index] - MIN_CAPTION_MS, overflow)
            raw_durations[index] -= reduce_by
            overflow -= reduce_by
        if sum(raw_durations) > available_ms:
            raise WorkspaceError("Durasi caption tidak dapat disesuaikan dengan durasi timeline.")
        warnings.append(
            f"Total perkiraan durasi caption dipercepat agar muat dalam {available_ms} ms sisa timeline; periksa waktu caption."
        )
    existing_track = next(
        (
            track for track in tracks
            if isinstance(track, dict) and track.get("track_type") == "captions"
            and track.get("name") == AUTO_CAPTION_TRACK_NAME
        ),
        None,
    )
    if existing_track is not None:
        if existing_track.get("locked", False):
            raise WorkspaceError("Track caption otomatis terkunci; buka kunci dulu.")
        if not replace_existing and existing_track.get("clips"):
            raise WorkspaceError(
                "Track caption otomatis sudah berisi caption. Aktifkan replace_existing atau hapus dulu caption lama."
            )
        existing_track["clips"] = []
        caption_track = existing_track
    else:
        order = 0
        for track in tracks:
            if isinstance(track, dict) and isinstance(track.get("order"), int):
                order = max(order, track["order"] + 1)
        caption_track = {
            "id": str(uuid.uuid4()), "name": AUTO_CAPTION_TRACK_NAME,
            "track_type": "captions", "enabled": True, "muted": False, "locked": False,
            "order": order, "clips": [],
        }
        tracks.append(caption_track)
    data["tracks"] = tracks
    cursor = start_ms
    generated: list[dict[str, Any]] = []
    for index, (chunk, duration) in enumerate(zip(chunks, raw_durations), start=1):
        clip = {
            "id": str(uuid.uuid4()), "clip_type": "text", "asset_id": None,
            "title": f"{AUTO_CAPTION_TITLE_PREFIX} {index}"[:240],
            "start_ms": cursor, "duration_ms": duration,
            "source_in_ms": 0, "source_out_ms": None,
            "properties": {
                "text": chunk, "font_size": 44, "font_color": "#ffffff",
                "box": True, "box_color": "#000000", "align": "center",
                "x": 0.5, "y": 0.86, "opacity": 1.0,
            },
            "keyframes": [], "transition_in": None, "transition_out": None,
            "notes": "Caption draf dari teks; waktu diperkirakan dan perlu ditinjau.",
        }
        caption_track["clips"].append(clip)
        generated.append({
            "clip_id": clip["id"], "index": index, "start_ms": cursor,
            "end_ms": cursor + duration, "duration_ms": duration, "text": chunk,
        })
        cursor += duration
    updated = update_edit_project(workspace_id, project_id, edit["id"], data=data)
    return {
        "kind": "csnext_caption_generation",
        "edit_project_id": updated["id"],
        "revision": updated.get("revision"),
        "caption_count": len(generated),
        "track_id": caption_track["id"],
        "track_name": caption_track["name"],
        "source_type": source_type,
        "source_title": source_title,
        "source_segments": len(segments),
        "estimated_timing": True,
        "speech_recognition_used": False,
        "review_required": True,
        "warnings": warnings,
        "captions": generated,
        "duration_ms": cursor - start_ms,
    }
