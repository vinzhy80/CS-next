"""Workspace-owned reusable knowledge derived from sourced research.

Research remains a Project-scoped working claim ledger. Knowledge is a
curated, reusable finding with explicit source provenance and Project links.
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

from engine.projects import _project_dir, get_project
from engine.file_lock import serialized_update
from engine.evidence import capture_knowledge_snapshots, is_provenance_snapshot_valid
from engine.research import get_research_item
from engine.workspace_library import _tags, _text, get_workspace_reference
from engine.workspaces import WorkspaceError, _workspace_dir, get_workspace, _now

KNOWLEDGE_STATUSES = frozenset({"candidate", "accepted", "deprecated"})


def _id(value: str, label: str = "ID Knowledge") -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value, re.I
    ):
        raise WorkspaceError(f"{label} tidak valid")
    return value.lower()


def _root(workspace_id: str, *, create: bool = False) -> Path:
    get_workspace(workspace_id)
    workspace = _workspace_dir(workspace_id)
    root = workspace / "knowledge_library"
    if root.is_symlink():
        raise WorkspaceError("Direktori Knowledge Library tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != workspace:
        raise WorkspaceError("Lokasi Knowledge Library tidak aman")
    return root.resolve(strict=True)


def _links_root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "knowledge_links"
    if root.is_symlink():
        raise WorkspaceError("Direktori tautan Knowledge tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi tautan Knowledge tidak aman")
    return root.resolve(strict=True)


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Knowledge tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Knowledge rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data Knowledge tidak didukung")
    return record


def _write(root: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".knowledge-", suffix=".tmp", dir=root)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan Knowledge") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _source_ids(workspace_id: str, value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 50:
        raise WorkspaceError("Sumber Knowledge harus berupa daftar maksimal 50 Referensi")
    result: list[str] = []
    for raw in value:
        reference_id = _id(raw, "ID Referensi")
        get_workspace_reference(workspace_id, reference_id)
        if reference_id not in result:
            result.append(reference_id)
    return result


def _provenance(workspace_id: str, value: Any, source_ids: list[str]) -> dict[str, str] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"project_id", "research_id"}:
        raise WorkspaceError("Provenance harus berisi project_id dan research_id")
    project_id = value.get("project_id")
    if not isinstance(project_id, str) or not project_id.strip():
        raise WorkspaceError("Project provenance wajib memiliki ID Project")
    research_id = _id(value.get("research_id"), "ID Research")
    research = get_research_item(workspace_id, project_id, research_id)
    if not set(research.get("reference_ids", [])).issubset(set(source_ids)):
        raise WorkspaceError("Semua Referensi Research asal harus dicantumkan sebagai sumber Knowledge")
    return {"project_id": project_id, "research_id": research_id}


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.reference-knowledge-update.lock')
def create_workspace_knowledge(
    workspace_id: str, title: str, statement: str, *,
    source_reference_ids: list[str], category: str = "general",
    status: str = "candidate", notes: str = "", tags: list[str] | None = None,
    provenance: dict[str, str] | None = None,
) -> dict[str, Any]:
    if not isinstance(status, str) or status not in KNOWLEDGE_STATUSES:
        raise WorkspaceError("Status Knowledge tidak dikenal")
    sources = _source_ids(workspace_id, source_reference_ids)
    if status == "accepted" and not sources:
        raise WorkspaceError("Knowledge accepted wajib memiliki sumber Referensi")
    clean_tags = _tags([] if tags is None else tags)
    clean_provenance = _provenance(workspace_id, provenance, sources)
    provenance_snapshot = None
    if clean_provenance is not None:
        research_record = get_research_item(
            workspace_id, clean_provenance["project_id"], clean_provenance["research_id"]
        )
        pinned_research = {
            key: research_record[key]
            for key in (
                "id", "project_id", "claim", "assessment", "reference_ids",
                "reference_snapshots", "verdict", "limitations", "created_at", "updated_at",
            )
            if key in research_record
        }
        canonical_research = json.dumps(
            pinned_research, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        )
        provenance_snapshot = {
            "captured_at": _now(),
            "content_sha256": hashlib.sha256(canonical_research.encode("utf-8")).hexdigest(),
            "research": pinned_research,
        }
    if status == "accepted" and clean_provenance is not None:
        originating_research = get_research_item(
            workspace_id, clean_provenance["project_id"], clean_provenance["research_id"]
        )
        if originating_research.get("verdict") not in {"supported", "mixed"}:
            raise WorkspaceError(
                "Knowledge accepted harus berasal dari Research dengan verdict supported atau mixed"
            )
    record = {
        "schema_version": 1, "id": str(uuid.uuid4()), "workspace_id": workspace_id,
        "title": _text(title, "Judul Knowledge", 160, required=True),
        "statement": _text(statement, "Pernyataan Knowledge", 10000, required=True),
        "category": _text(category, "Kategori Knowledge", 80, required=True),
        "status": status, "source_reference_ids": sources,
        "source_snapshots": capture_knowledge_snapshots(workspace_id, sources),
        "notes": _text(notes, "Catatan Knowledge", 5000), "tags": clean_tags,
        "provenance": clean_provenance, "provenance_snapshot": provenance_snapshot,
        "created_at": _now(), "updated_at": _now(),
    }
    root = _root(workspace_id, create=True)
    _write(root, root / f"{record['id']}.json", record)
    return record


def get_workspace_knowledge(workspace_id: str, knowledge_id: str) -> dict[str, Any]:
    knowledge_id = _id(knowledge_id)
    root = _root(workspace_id)
    path = root / f"{knowledge_id}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != root:
        raise WorkspaceError("Knowledge tidak ditemukan atau tidak aman")
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("id") != knowledge_id:
        raise WorkspaceError("Knowledge tidak cocok dengan Workspace")
    return record


def list_workspace_knowledge(
    workspace_id: str, *, status: str | None = None, category: str | None = None,
) -> list[dict[str, Any]]:
    root = _root(workspace_id)
    if status is not None and (
        not isinstance(status, str) or status not in KNOWLEDGE_STATUSES
    ):
        raise WorkspaceError("Status Knowledge tidak dikenal")
    if category is not None:
        category = _text(category, "Kategori Knowledge", 80, required=True)
    if not root.exists():
        return []
    records = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            item = _read(path)
            if item.get("workspace_id") == workspace_id and item.get("id") == path.stem:
                if status is None or item.get("status") == status:
                    if category is None or item.get("category") == category:
                        records.append(item)
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.reference-knowledge-update.lock')
def update_workspace_knowledge(
    workspace_id: str, knowledge_id: str, *, title: str | None = None,
    statement: str | None = None, category: str | None = None,
    status: str | None = None, source_reference_ids: list[str] | None = None,
    notes: str | None = None, tags: list[str] | None = None,
) -> dict[str, Any]:
    if all(value is None for value in (
        title, statement, category, status, source_reference_ids, notes, tags
    )):
        raise WorkspaceError("Tidak ada perubahan Knowledge yang diminta")
    record = get_workspace_knowledge(workspace_id, knowledge_id)
    if title is not None:
        record["title"] = _text(title, "Judul Knowledge", 160, required=True)
    if statement is not None:
        record["statement"] = _text(statement, "Pernyataan Knowledge", 10000, required=True)
    if category is not None:
        record["category"] = _text(category, "Kategori Knowledge", 80, required=True)
    if source_reference_ids is not None:
        record["source_reference_ids"] = _source_ids(workspace_id, source_reference_ids)
        record["source_snapshots"] = capture_knowledge_snapshots(workspace_id, record["source_reference_ids"])
    if status is not None:
        if not isinstance(status, str) or status not in KNOWLEDGE_STATUSES:
            raise WorkspaceError("Status Knowledge tidak dikenal")
        record["status"] = status
    if record["status"] == "accepted" and not record.get("source_reference_ids"):
        raise WorkspaceError("Knowledge accepted wajib memiliki sumber Referensi")
    provenance = record.get("provenance")
    if provenance:
        provenance_snapshot = record.get("provenance_snapshot")
        if provenance_snapshot is not None:
            if not is_provenance_snapshot_valid(provenance_snapshot):
                raise WorkspaceError("Snapshot provenance Research rusak; Knowledge tidak dapat divalidasi dengan aman")
            originating_research = provenance_snapshot["research"]
            if (
                originating_research.get("id") != provenance["research_id"]
                or originating_research.get("project_id") != provenance["project_id"]
            ):
                raise WorkspaceError("Snapshot provenance tidak cocok dengan Research asal")
        else:
            # Legacy Knowledge records have no pinned Research snapshot.
            originating_research = get_research_item(
                workspace_id, provenance["project_id"], provenance["research_id"]
            )
        if not set(originating_research.get("reference_ids", [])).issubset(
            set(record.get("source_reference_ids", []))
        ):
            raise WorkspaceError("Semua Referensi Research asal harus dicantumkan sebagai sumber Knowledge")
        if record["status"] == "accepted" and originating_research.get("verdict") not in {"supported", "mixed"}:
            raise WorkspaceError(
                "Knowledge accepted harus berasal dari Research dengan verdict supported atau mixed"
            )
    if notes is not None:
        record["notes"] = _text(notes, "Catatan Knowledge", 5000)
    if tags is not None:
        record["tags"] = _tags(tags)
    record["updated_at"] = _now()
    root = _root(workspace_id)
    _write(root, root / f"{record['id']}.json", record)
    return record


def link_knowledge_to_project(workspace_id: str, project_id: str, knowledge_id: str) -> dict[str, Any]:
    knowledge_id = _id(knowledge_id)
    get_project(workspace_id, project_id)
    knowledge = get_workspace_knowledge(workspace_id, knowledge_id)
    root = _links_root(workspace_id, project_id, create=True)
    path = root / f"{knowledge_id}.json"
    if path.is_symlink():
        raise WorkspaceError("Tautan Knowledge tidak aman")
    link = {
        "schema_version": 1, "workspace_id": workspace_id,
        "project_id": project_id, "knowledge_id": knowledge_id, "linked_at": _now(),
    }
    _write(root, path, link)
    return {"link": link, "knowledge": knowledge}


def unlink_knowledge_from_project(workspace_id: str, project_id: str, knowledge_id: str) -> None:
    knowledge_id = _id(knowledge_id)
    root = _links_root(workspace_id, project_id)
    path = root / f"{knowledge_id}.json"
    if path.is_symlink() or not path.is_file():
        raise WorkspaceError("Tautan Knowledge tidak ditemukan atau tidak aman")
    path.unlink()


def list_project_knowledge(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    root = _links_root(workspace_id, project_id)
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
                or link.get("knowledge_id") != path.stem
            ):
                continue
            records.append({
                "link": link,
                "knowledge": get_workspace_knowledge(workspace_id, path.stem),
            })
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item["link"].get("linked_at", ""), reverse=True)
