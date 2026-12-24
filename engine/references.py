"""Project-scoped reference library for CS-next."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from engine.projects import _project_dir, get_project
from engine.file_lock import serialized_update
from engine.workspace_library import (
    create_workspace_reference, get_workspace_reference, is_reference_linked,
    link_reference_to_project, list_project_reference_links, update_workspace_reference,
)
from engine.workspaces import WorkspaceError, _now, _workspace_dir

REFERENCE_TYPES = frozenset({"website", "article", "video", "image", "audio", "document", "social_post", "other"})
REFERENCE_STATUSES = frozenset({"inbox", "analyzed", "archived"})


def _text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    value = value.strip()
    if required and not value:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(value) > limit:
        raise WorkspaceError(f"{field} maksimal {limit} karakter")
    if any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise WorkspaceError(f"{field} mengandung karakter kontrol")
    return value


def _url(value: Any) -> str:
    value = _text(value, "URL Referensi", 2_048)
    if not value:
        return ""
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError
        if parsed.username or parsed.password:
            raise ValueError
        parsed.port
    except ValueError as exc:
        raise WorkspaceError("URL Referensi harus berupa URL HTTP(S) yang valid tanpa kredensial") from exc
    return value


def _tags(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 20:
        raise WorkspaceError("Tag harus berupa daftar maksimal 20 item")
    result = []
    for tag in value:
        cleaned = _text(tag, "Tag", 40, required=True)
        if cleaned.casefold() not in {item.casefold() for item in result}:
            result.append(cleaned)
    return result




def _analysis(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or not value:
        raise WorkspaceError("Hasil analisis Referensi harus berupa objek JSON yang tidak kosong")
    try:
        encoded = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise WorkspaceError("Hasil analisis Referensi harus berupa JSON yang valid") from exc
    if len(encoded.encode("utf-8")) > 24_000:
        raise WorkspaceError("Hasil analisis Referensi maksimal 24 KB")
    return value



def _media_inspection_fingerprint(analysis: Any) -> str:
    inspection = analysis.get("media_inspection") if isinstance(analysis, dict) else None
    if not isinstance(inspection, dict):
        return ""
    return hashlib.sha256(
        json.dumps(inspection, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "references"
    if root.is_symlink():
        raise WorkspaceError("Direktori References tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir():
        raise WorkspaceError("Lokasi References bukan direktori")
    resolved = root.resolve(strict=True)
    if resolved.parent != project:
        raise WorkspaceError("Direktori References berada di luar Project")
    return resolved


def _path(workspace_id: str, project_id: str, reference_id: str) -> Path:
    if not isinstance(reference_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        reference_id, re.IGNORECASE,
    ):
        raise WorkspaceError("ID Referensi tidak valid")
    root = _root(workspace_id, project_id)
    candidate = root / f"{reference_id.lower()}.json"
    try:
        if not candidate.is_file() or candidate.is_symlink():
            raise WorkspaceError("Referensi tidak ditemukan atau tidak aman")
    except OSError as exc:
        raise WorkspaceError("Referensi tidak dapat diakses") from exc
    if candidate.resolve(strict=True).parent != root:
        raise WorkspaceError("Referensi berada di luar Project")
    return candidate


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Referensi tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Referensi rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data Referensi tidak didukung")
    return record


def _write(root: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temp_path = None
    try:
        fd, temp_path = tempfile.mkstemp(prefix=".reference-", suffix=".tmp", dir=root)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
        temp_path = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan Referensi") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temp_path is not None:
            try:
                os.unlink(temp_path)
            except OSError:
                pass


def create_reference(
    workspace_id: str, project_id: str, title: str, *,
    source_url: str = "", source_type: str = "website",
    creator: str = "", notes: str = "", tags: list[str] | None = None,
) -> dict[str, Any]:
    get_project(workspace_id, project_id)
    record = create_workspace_reference(
        workspace_id, title, source_url=source_url, source_type=source_type,
        creator=creator, notes=notes, tags=tags, analysis=None,
    )
    try:
        link_reference_to_project(workspace_id, project_id, record["id"])
    except Exception:
        # Keep the canonical Workspace record; a failed link is visible and can be retried.
        raise
    return {**record, "project_id": project_id}


def get_reference(workspace_id: str, project_id: str, reference_id: str) -> dict[str, Any]:
    try:
        record = _read(_path(workspace_id, project_id, reference_id))
        if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != reference_id.lower():
            raise WorkspaceError("Referensi tidak cocok dengan Project")
        return record
    except WorkspaceError as legacy_error:
        if not is_reference_linked(workspace_id, project_id, reference_id):
            raise legacy_error
        record = get_workspace_reference(workspace_id, reference_id)
        return {**record, "project_id": project_id}


def list_references(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    root = _root(workspace_id, project_id)
    records = []
    if root.exists():
        for path in root.glob("*.json"):
            if path.is_symlink() or not path.is_file():
                continue
            try:
                record = _read(path)
                if record.get("workspace_id") == workspace_id and record.get("project_id") == project_id and record.get("id") == path.stem:
                    records.append(record)
            except (OSError, WorkspaceError):
                continue
    known = {item.get("id") for item in records}
    for link in list_project_reference_links(workspace_id, project_id):
        shared = link["reference"]
        if shared.get("id") not in known:
            records.append({**shared, "project_id": project_id})
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


def update_reference(
    workspace_id: str, project_id: str, reference_id: str, *,
    title: str | None = None, source_url: str | None = None,
    source_type: str | None = None, creator: str | None = None,
    notes: str | None = None, tags: list[str] | None = None,
    status: str | None = None, analysis: dict[str, Any] | None = None,
    expected_source_url: str | None = None,
    expected_media_fingerprint: str | None = None,
) -> dict[str, Any]:
    if all(value is None for value in (title, source_url, source_type, creator, notes, tags, status, analysis)):
        raise WorkspaceError("Tidak ada perubahan Referensi yang diminta")
    if source_url is not None:
        source_url = _url(source_url)
    if source_url is not None or source_type is not None:
        current = get_reference(workspace_id, project_id, reference_id)
        new_url = source_url if source_url is not None else current.get("source_url", "")
        new_type = source_type if source_type is not None else current.get("source_type", "")
        url_changed = new_url != current.get("source_url", "")
        type_changed = new_type != current.get("source_type", "")
        if url_changed or type_changed:
            candidate_analysis = analysis if analysis is not None else current.get("analysis")
            if isinstance(candidate_analysis, dict):
                prior_inspection = candidate_analysis.get("media_inspection")
                if isinstance(prior_inspection, dict):
                    prior_source = prior_inspection.get("source")
                    prior_url = prior_source.get("requested_url") if isinstance(prior_source, dict) else None
                    prior_type = prior_inspection.get("source_reference_type")
                    url_mismatch = prior_url != new_url
                    type_mismatch = type_changed and prior_type != new_type
                    if url_mismatch or type_mismatch:
                        if url_mismatch:
                            stale_reason = (
                                "The reference URL changed; this inspection belongs to a different source."
                                if prior_url else
                                "The previous inspection has no source URL provenance; its match to the updated URL cannot be verified."
                            )
                        else:
                            stale_reason = (
                                "The reference source type changed; this inspection was prepared for a different modality."
                                if prior_type else
                                "The previous inspection has no source-type provenance; its modality cannot be verified."
                            )
                        candidate_analysis = {
                            **candidate_analysis,
                            "analysis_state": "stale_source",
                            "media_inspection": {
                                **prior_inspection,
                                "state": "stale_source",
                                "semantic_analysis_state": "stale",
                                "stale_reason": stale_reason,
                                "stale_at": _now(),
                            },
                        }
                        analysis = candidate_analysis
                        if status == "analyzed":
                            raise WorkspaceError("Referensi dengan sumber berubah harus diperiksa ulang sebelum berstatus analyzed")
                        if status is None and current.get("status") == "analyzed":
                            status = "inbox"
    try:
        path = _path(workspace_id, project_id, reference_id)
    except WorkspaceError as legacy_error:
        if not is_reference_linked(workspace_id, project_id, reference_id):
            raise legacy_error
        return {
            **update_workspace_reference(
                workspace_id, reference_id, title=title, source_url=source_url,
                source_type=source_type, creator=creator, notes=notes, tags=tags,
                status=status, analysis=analysis,
                expected_source_url=expected_source_url,
                expected_media_fingerprint=expected_media_fingerprint,
            ),
            "project_id": project_id,
        }
    return _update_legacy_reference(
        workspace_id, project_id, reference_id,
        title=title, source_url=source_url, source_type=source_type,
        creator=creator, notes=notes, tags=tags, status=status, analysis=analysis,
        expected_source_url=expected_source_url,
        expected_media_fingerprint=expected_media_fingerprint,
    )


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.reference-knowledge-update.lock')
@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def _update_legacy_reference(
    workspace_id: str, project_id: str, reference_id: str, *,
    title: str | None = None, source_url: str | None = None,
    source_type: str | None = None, creator: str | None = None,
    notes: str | None = None, tags: list[str] | None = None,
    status: str | None = None, analysis: dict[str, Any] | None = None,
    expected_source_url: str | None = None,
    expected_media_fingerprint: str | None = None,
) -> dict[str, Any]:
    path = _path(workspace_id, project_id, reference_id)
    record = _read(path)
    if expected_source_url is not None and record.get("source_url", "") != expected_source_url:
        raise WorkspaceError("Referensi berubah setelah inspeksi media; ulangi inspeksi sebelum menyimpan analisis")
    if expected_media_fingerprint is not None and _media_inspection_fingerprint(record.get("analysis")) != expected_media_fingerprint:
        raise WorkspaceError("Inspeksi media berubah sebelum analisis disimpan; ulangi inspeksi media")
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != reference_id.lower():
        raise WorkspaceError("Referensi tidak cocok dengan Project")
    if title is not None:
        record["title"] = _text(title, "Judul Referensi", 160, required=True)
    if source_url is not None:
        record["source_url"] = _url(source_url)
    if source_type is not None:
        if not isinstance(source_type, str) or source_type not in REFERENCE_TYPES:
            raise WorkspaceError(f"Jenis Referensi harus salah satu dari: {', '.join(sorted(REFERENCE_TYPES))}")
        record["source_type"] = source_type
    if creator is not None:
        record["creator"] = _text(creator, "Kreator/Sumber", 160)
    if notes is not None:
        record["notes"] = _text(notes, "Catatan Referensi", 12_000)
    if tags is not None:
        record["tags"] = _tags(tags)
    if analysis is not None:
        record["analysis"] = _analysis(analysis)
    if status is not None:
        if not isinstance(status, str) or status not in REFERENCE_STATUSES:
            raise WorkspaceError(f"Status Referensi harus salah satu dari: {', '.join(sorted(REFERENCE_STATUSES))}")
        if status == "analyzed" and not record.get("analysis"):
            raise WorkspaceError("Referensi tidak dapat berstatus analyzed tanpa hasil analisis yang tersimpan")
        record["status"] = status
    elif record.get("status") == "analyzed" and analysis is not None and not record.get("analysis"):
        raise WorkspaceError("Referensi analyzed harus memiliki hasil analisis")
    record["updated_at"] = _now()
    _write(path.parent, path, record)
    return record
