"""Workspace-owned reusable reference library with explicit Project links.

Legacy Project-local references remain readable during migration. New library
records have one canonical Workspace owner; Project links are lightweight
references and never copy the source record.
"""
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
from engine.workspaces import WorkspaceError, _workspace_dir, get_workspace, _now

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
    value = _text(value, "URL Referensi", 2048)
    if not value:
        return ""
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError
        parsed.port
    except ValueError as exc:
        raise WorkspaceError("URL Referensi harus berupa URL HTTP(S) valid tanpa kredensial") from exc
    return value


def _tags(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 20:
        raise WorkspaceError("Tag harus berupa daftar maksimal 20 item")
    result: list[str] = []
    for item in value:
        tag = _text(item, "Tag", 40, required=True)
        if tag.casefold() not in {entry.casefold() for entry in result}:
            result.append(tag)
    return result


def _analysis(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or not value:
        raise WorkspaceError("Hasil analisis harus berupa objek JSON yang tidak kosong")
    try:
        encoded = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise WorkspaceError("Hasil analisis harus berupa JSON valid") from exc
    if len(encoded.encode("utf-8")) > 24000:
        raise WorkspaceError("Hasil analisis maksimal 24 KB")
    return value


def _library_root(workspace_id: str, *, create: bool = False) -> Path:
    get_workspace(workspace_id)
    workspace = _workspace_dir(workspace_id)
    root = workspace / "reference_library"
    if root.is_symlink():
        raise WorkspaceError("Direktori Reference Library tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != workspace:
        raise WorkspaceError("Lokasi Reference Library tidak aman")
    return root.resolve(strict=True)


def _project_links_root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "reference_links"
    if root.is_symlink():
        raise WorkspaceError("Direktori Reference Links tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi Reference Links tidak aman")
    return root.resolve(strict=True)


def _normalize_reference_id(reference_id: str) -> str:
    if not isinstance(reference_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", reference_id, re.I
    ):
        raise WorkspaceError("ID Referensi tidak valid")
    return reference_id.lower()


def _reference_path(workspace_id: str, reference_id: str) -> Path:
    reference_id = _normalize_reference_id(reference_id)
    root = _library_root(workspace_id)
    path = root / f"{reference_id.lower()}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != root:
        raise WorkspaceError("Referensi Workspace tidak ditemukan atau tidak aman")
    return path


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Referensi Workspace tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Referensi Workspace rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data Referensi Workspace tidak didukung")
    return record


def _write(root: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".library-reference-", suffix=".tmp", dir=root)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan Referensi Workspace") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def create_workspace_reference(
    workspace_id: str, title: str, *, source_url: str = "", source_type: str = "website",
    creator: str = "", notes: str = "", tags: list[str] | None = None,
    analysis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(source_type, str) or source_type not in REFERENCE_TYPES:
        raise WorkspaceError(f"Jenis Referensi harus salah satu dari: {', '.join(sorted(REFERENCE_TYPES))}")
    root = _library_root(workspace_id, create=True)
    now = _now()
    record = {
        "schema_version": 1, "id": str(uuid.uuid4()), "workspace_id": workspace_id,
        "title": _text(title, "Judul Referensi", 160, required=True),
        "source_url": _url(source_url), "source_type": source_type,
        "creator": _text(creator, "Kreator/Sumber", 160),
        "notes": _text(notes, "Catatan Referensi", 12000),
        "tags": _tags([] if tags is None else tags),
        "status": "analyzed" if analysis else "inbox",
        "analysis": _analysis(analysis),
        "created_at": now, "updated_at": now,
    }
    _write(root, root / f"{record['id']}.json", record)
    return record


def get_workspace_reference(workspace_id: str, reference_id: str) -> dict[str, Any]:
    record = _read(_reference_path(workspace_id, reference_id))
    if record.get("workspace_id") != workspace_id or record.get("id") != reference_id.lower():
        raise WorkspaceError("Referensi tidak cocok dengan Workspace")
    return record


def list_workspace_references(workspace_id: str) -> list[dict[str, Any]]:
    root = _library_root(workspace_id)
    if not root.exists():
        return []
    records = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            record = _read(path)
            if record.get("workspace_id") == workspace_id and record.get("id") == path.stem:
                records.append(record)
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


def _media_inspection_fingerprint(analysis: Any) -> str:
    inspection = analysis.get("media_inspection") if isinstance(analysis, dict) else None
    if not isinstance(inspection, dict):
        return ""
    return hashlib.sha256(
        json.dumps(inspection, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.reference-knowledge-update.lock')
def update_workspace_reference(
    workspace_id: str, reference_id: str, *, title: str | None = None,
    source_url: str | None = None, source_type: str | None = None,
    creator: str | None = None, notes: str | None = None,
    tags: list[str] | None = None, status: str | None = None,
    analysis: dict[str, Any] | None = None,
    expected_source_url: str | None = None,
    expected_media_fingerprint: str | None = None,
) -> dict[str, Any]:
    changes = (title, source_url, source_type, creator, notes, tags, status, analysis)
    if all(value is None for value in changes):
        raise WorkspaceError("Tidak ada perubahan Referensi Workspace yang diminta")
    path = _reference_path(workspace_id, reference_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("id") != reference_id.lower():
        raise WorkspaceError("Referensi tidak cocok dengan Workspace")
    if expected_source_url is not None and record.get("source_url", "") != expected_source_url:
        raise WorkspaceError("Referensi berubah setelah inspeksi media; ulangi inspeksi sebelum menyimpan analisis")
    if expected_media_fingerprint is not None and _media_inspection_fingerprint(record.get("analysis")) != expected_media_fingerprint:
        raise WorkspaceError("Inspeksi media berubah sebelum analisis disimpan; ulangi inspeksi media")
    if title is not None:
        record["title"] = _text(title, "Judul Referensi", 160, required=True)
    normalized_url = _url(source_url) if source_url is not None else record.get("source_url", "")
    if source_url is not None or source_type is not None:
        new_type = source_type if source_type is not None else record.get("source_type", "")
        url_changed = normalized_url != record.get("source_url", "")
        type_changed = new_type != record.get("source_type", "")
        if url_changed or type_changed:
            candidate_analysis = analysis if analysis is not None else record.get("analysis")
            if isinstance(candidate_analysis, dict):
                prior_inspection = candidate_analysis.get("media_inspection")
                if isinstance(prior_inspection, dict):
                    prior_source = prior_inspection.get("source")
                    prior_url = prior_source.get("requested_url") if isinstance(prior_source, dict) else None
                    prior_type = prior_inspection.get("source_reference_type")
                    url_mismatch = prior_url != normalized_url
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
                        if status is None and record.get("status") == "analyzed":
                            status = "inbox"
    if source_url is not None:
        record["source_url"] = normalized_url
    if source_type is not None:
        if not isinstance(source_type, str) or source_type not in REFERENCE_TYPES:
            raise WorkspaceError(f"Jenis Referensi harus salah satu dari: {', '.join(sorted(REFERENCE_TYPES))}")
        record["source_type"] = source_type
    if creator is not None:
        record["creator"] = _text(creator, "Kreator/Sumber", 160)
    if notes is not None:
        record["notes"] = _text(notes, "Catatan Referensi", 12000)
    if tags is not None:
        record["tags"] = _tags(tags)
    if analysis is not None:
        record["analysis"] = _analysis(analysis)
    if status is not None:
        if not isinstance(status, str) or status not in REFERENCE_STATUSES:
            raise WorkspaceError(f"Status Referensi harus salah satu dari: {', '.join(sorted(REFERENCE_STATUSES))}")
        if status == "analyzed" and not record.get("analysis"):
            raise WorkspaceError("Referensi tidak dapat berstatus analyzed tanpa hasil analisis tersimpan")
        record["status"] = status
    record["updated_at"] = _now()
    _write(path.parent, path, record)
    return record


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.reference-knowledge-update.lock')
@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def link_reference_to_project(workspace_id: str, project_id: str, reference_id: str) -> dict[str, Any]:
    reference = get_workspace_reference(workspace_id, reference_id)
    root = _project_links_root(workspace_id, project_id, create=True)
    link_path = root / f"{reference_id.lower()}.json"
    if link_path.is_symlink():
        raise WorkspaceError("Project reference link tidak aman")
    if link_path.exists():
        existing = _read(link_path)
        if existing.get("workspace_id") == workspace_id and existing.get("project_id") == project_id and existing.get("reference_id") == reference_id.lower():
            return {"workspace_id": workspace_id, "project_id": project_id, "reference": reference, "linked_at": existing.get("linked_at", "")}
        raise WorkspaceError("Project reference link sudah ada dengan data yang tidak cocok")
    link = {
        "schema_version": 1, "workspace_id": workspace_id, "project_id": project_id,
        "reference_id": reference_id.lower(), "linked_at": _now(),
    }
    _write(root, link_path, link)
    return {"workspace_id": workspace_id, "project_id": project_id, "reference": reference, "linked_at": link["linked_at"]}


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.reference-knowledge-update.lock')
@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.research-update.lock')
def unlink_reference_from_project(workspace_id: str, project_id: str, reference_id: str) -> None:
    reference_id = _normalize_reference_id(reference_id)
    root = _project_links_root(workspace_id, project_id)
    path = root / f"{reference_id}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != root:
        raise WorkspaceError("Referensi tidak tertaut ke Project ini")
    from engine.research import list_research_items
    if any(reference_id in item.get("reference_ids", []) for item in list_research_items(workspace_id, project_id)):
        raise WorkspaceError("Referensi masih digunakan oleh Research Project; lepaskan sumber dari Research sebelum unlink")
    path.unlink()


def is_reference_linked(workspace_id: str, project_id: str, reference_id: str) -> bool:
    reference_id = _normalize_reference_id(reference_id)
    root = _project_links_root(workspace_id, project_id)
    if not root.exists():
        return False
    path = root / f"{reference_id}.json"
    if path.is_symlink() or not path.is_file():
        return False
    try:
        link = _read(path)
    except WorkspaceError:
        return False
    return (
        link.get("workspace_id") == workspace_id
        and link.get("project_id") == project_id
        and link.get("reference_id") == str(reference_id).lower()
    )


def list_project_reference_links(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    root = _project_links_root(workspace_id, project_id)
    if not root.exists():
        return []
    records = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            link = _read(path)
            if (
                link.get("workspace_id") != workspace_id
                or link.get("project_id") != project_id
                or link.get("reference_id") != path.stem
            ):
                continue
            reference = get_workspace_reference(workspace_id, link.get("reference_id", ""))
            records.append({"workspace_id": workspace_id, "project_id": project_id, "reference": reference, "linked_at": link.get("linked_at", "")})
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("linked_at", ""), reverse=True)
