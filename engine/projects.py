"""Workspace-scoped content project persistence for CS-next."""
from __future__ import annotations

import json
import os
import re
import stat
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.file_lock import serialized_update

from engine.workspaces import WorkspaceError, _read_record, _workspace_dir, _now

PROJECT_STATUSES = frozenset({"draft", "research", "concept", "production", "review", "ready", "archived"})


def _read_project_record(directory: Path) -> dict[str, Any]:
    path = directory / "project.json"
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Data Project tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Project rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data Project tidak didukung")
    return record


def _write_project_record(directory: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".project-", suffix=".tmp", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, directory / "project.json")
        temporary = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan data Project") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _validate_text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    cleaned = value.strip()
    if required and not cleaned:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(cleaned) > limit:
        raise WorkspaceError(f"{field} maksimal {limit} karakter")
    if any(ord(char) < 32 and char not in "\n\t" for char in cleaned):
        raise WorkspaceError(f"{field} mengandung karakter kontrol")
    return cleaned


def _validate_json_object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkspaceError(f"{field} harus berupa objek JSON")
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError(f"{field} harus berisi JSON yang valid") from exc
    if len(encoded.encode("utf-8")) > 32_000:
        raise WorkspaceError(f"{field} maksimal 32 KB")
    return value


def _project_root(workspace_id: str, *, create: bool = False) -> Path:
    workspace_dir = _workspace_dir(workspace_id)
    _read_record(workspace_dir)
    root = workspace_dir / "projects"
    if root.is_symlink():
        raise WorkspaceError("Direktori Projects tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir():
        raise WorkspaceError("Lokasi Projects bukan direktori")
    resolved = root.resolve(strict=True)
    if resolved.parent != workspace_dir:
        raise WorkspaceError("Direktori Projects berada di luar Workspace")
    return resolved


def _project_dir(workspace_id: str, project_id: str) -> Path:
    if not isinstance(project_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        project_id, re.IGNORECASE,
    ):
        raise WorkspaceError("ID Project tidak valid")
    root = _project_root(workspace_id)
    candidate = root / project_id.lower()
    try:
        mode = candidate.lstat().st_mode
    except FileNotFoundError as exc:
        raise WorkspaceError("Project tidak ditemukan") from exc
    if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
        raise WorkspaceError("Lokasi Project tidak aman")
    resolved = candidate.resolve(strict=True)
    if resolved.parent != root:
        raise WorkspaceError("Project berada di luar Workspace")
    return resolved


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / ".projects-create.lock")
def create_project(
    workspace_id: str, title: str, brief: str = "",
    creative_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a draft Project with optional, Project-scoped creative overrides."""
    clean_title = _validate_text(title, "Judul Project", 120, required=True)
    clean_brief = _validate_text(brief, "Brief Project", 8_000)
    clean_overrides = _validate_json_object(
        {} if creative_overrides is None else creative_overrides, "Creative overrides Project"
    )
    root = _project_root(workspace_id, create=True)
    for child in root.iterdir():
        if child.is_symlink() or not child.is_dir():
            continue
        try:
            existing = _read_project_record(child)
        except WorkspaceError:
            continue
        if existing.get("title", "").casefold() == clean_title.casefold():
            raise WorkspaceError("Judul Project sudah digunakan di Workspace ini")

    project_id = str(uuid.uuid4())
    directory = root / project_id
    directory.mkdir(mode=0o700)
    now = _now()
    record = {
        "schema_version": 1, "id": project_id, "workspace_id": workspace_id,
        "title": clean_title, "brief": clean_brief,
        "creative_overrides": clean_overrides, "status": "draft",
        "created_at": now, "updated_at": now,
    }
    try:
        _write_project_record(directory, record)
    except Exception:
        try:
            directory.rmdir()
        except OSError:
            pass
        raise
    return record


def get_project(workspace_id: str, project_id: str) -> dict[str, Any]:
    record = _read_project_record(_project_dir(workspace_id, project_id))
    if record.get("workspace_id") != workspace_id or record.get("id") != project_id.lower():
        raise WorkspaceError("Project tidak cocok dengan Workspace")
    return record


def list_projects(workspace_id: str) -> list[dict[str, Any]]:
    root = _project_root(workspace_id)
    if not root.exists():
        return []
    records: list[dict[str, Any]] = []
    for child in root.iterdir():
        if child.is_symlink() or not child.is_dir():
            continue
        try:
            resolved = child.resolve(strict=True)
            if resolved.parent != root:
                continue
            record = _read_project_record(resolved)
            if record.get("workspace_id") == workspace_id and record.get("id") == child.name:
                records.append(record)
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".project-update.lock")
def update_project(
    workspace_id: str, project_id: str, *, title: str | None = None,
    brief: str | None = None, status: str | None = None,
    creative_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Update supplied fields; creative overrides remain scoped to this Project."""
    if title is None and brief is None and status is None and creative_overrides is None:
        raise WorkspaceError("Tidak ada perubahan Project yang diminta")
    directory = _project_dir(workspace_id, project_id)
    record = _read_project_record(directory)
    if record.get("workspace_id") != workspace_id or record.get("id") != project_id.lower():
        raise WorkspaceError("Project tidak cocok dengan Workspace")
    if title is not None:
        clean_title = _validate_text(title, "Judul Project", 120, required=True)
        if any(
            item["id"] != project_id.lower() and item["title"].casefold() == clean_title.casefold()
            for item in list_projects(workspace_id)
        ):
            raise WorkspaceError("Judul Project sudah digunakan di Workspace ini")
        record["title"] = clean_title
    if brief is not None:
        record["brief"] = _validate_text(brief, "Brief Project", 8_000)
    if creative_overrides is not None:
        record["creative_overrides"] = _validate_json_object(
            creative_overrides, "Creative overrides Project"
        )
    else:
        record.setdefault("creative_overrides", {})
    if status is not None:
        if not isinstance(status, str) or status not in PROJECT_STATUSES:
            raise WorkspaceError(f"Status Project harus salah satu dari: {', '.join(sorted(PROJECT_STATUSES))}")
        record["status"] = status
    record["updated_at"] = _now()
    _write_project_record(directory, record)
    return record


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".project-update.lock")
def patch_project_creative_overrides(
    workspace_id: str, project_id: str, patch: dict[str, Any],
) -> dict[str, Any]:
    """Merge partial Project overrides; null values explicitly remove keys."""
    from engine.json_patch import merge_json_object

    directory = _project_dir(workspace_id, project_id)
    record = _read_project_record(directory)
    if record.get("workspace_id") != workspace_id or record.get("id") != project_id.lower():
        raise WorkspaceError("Project tidak cocok dengan Workspace")
    try:
        record["creative_overrides"] = merge_json_object(
            record.get("creative_overrides", {}), patch, "Creative overrides Project"
        )
    except ValueError as exc:
        raise WorkspaceError(str(exc)) from exc
    record["updated_at"] = _now()
    _write_project_record(directory, record)
    return record
