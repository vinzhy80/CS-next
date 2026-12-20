"""Local Workspace persistence for CS-next.

This module is deliberately stdlib-only so the same domain logic can run in
the embedded ARM64 Python runtime without a database service.
"""
from __future__ import annotations

import json
import os
import re
import stat
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine.file_lock import serialized_update


class WorkspaceError(ValueError):
    """A workspace operation could not be completed safely."""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _workspace_root() -> Path:
    configured = os.environ.get("CSNEXT_WORKSPACES_DIR", "").strip()
    if configured:
        root = Path(configured).expanduser()
    else:
        data_root = os.environ.get("CSNEXT_DATA_DIR", "").strip()
        root = Path(data_root).expanduser() / "workspaces" if data_root else Path.home() / ".cs-next" / "workspaces"
    root = Path(os.path.abspath(os.path.normpath(str(root))))
    parent = root.parent
    if parent.exists() and parent.is_symlink():
        raise WorkspaceError("Direktori induk Workspace tidak boleh berupa symlink")
    if root.exists() and root.is_symlink():
        raise WorkspaceError("Direktori Workspace tidak boleh berupa symlink")
    root.mkdir(parents=True, exist_ok=True)
    if not root.is_dir():
        raise WorkspaceError("Lokasi Workspace bukan direktori")
    return root.resolve()


def _validate_name(value: Any) -> str:
    if not isinstance(value, str):
        raise WorkspaceError("Nama Workspace harus berupa teks")
    name = value.strip()
    if len(name) < 2 or len(name) > 80:
        raise WorkspaceError("Nama Workspace harus terdiri dari 2–80 karakter")
    if "/" in name or "\\" in name or name in {".", ".."}:
        raise WorkspaceError("Nama Workspace tidak boleh berisi pemisah direktori")
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        raise WorkspaceError("Nama Workspace mengandung karakter kontrol")
    return name


def _validate_description(value: Any) -> str:
    if not isinstance(value, str):
        raise WorkspaceError("Deskripsi Workspace harus berupa teks")
    description = value.strip()
    if len(description) > 500:
        raise WorkspaceError("Deskripsi Workspace maksimal 500 karakter")
    return description


def _workspace_dir(workspace_id: Any) -> Path:
    if not isinstance(workspace_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        workspace_id,
        re.IGNORECASE,
    ):
        raise WorkspaceError("ID Workspace tidak valid")
    root = _workspace_root()
    candidate = root / workspace_id.lower()
    try:
        metadata = candidate.lstat()
    except FileNotFoundError as exc:
        raise WorkspaceError("Workspace tidak ditemukan") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise WorkspaceError("Lokasi Workspace tidak aman")
    resolved = candidate.resolve(strict=True)
    if resolved.parent != root:
        raise WorkspaceError("Workspace berada di luar direktori data")
    return resolved


def _read_record(directory: Path) -> dict[str, Any]:
    record_path = directory / "workspace.json"
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(record_path, flags)
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Data Workspace tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Workspace rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data Workspace tidak didukung")
    return record


def _write_record(directory: Path, record: dict[str, Any]) -> None:
    fd = None
    temp_path = None
    try:
        fd, temp_path = tempfile.mkstemp(prefix=".workspace-", suffix=".tmp", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_path, directory / "workspace.json")
        temp_path = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan data Workspace") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temp_path is not None:
            try:
                os.unlink(temp_path)
            except OSError:
                pass


@serialized_update(lambda args, kwargs: _workspace_root() / ".workspace-create.lock")
def create_workspace(name: str, description: str = "", dna: dict[str, Any] | None = None) -> dict[str, Any]:
    """Create a Workspace with isolated local metadata and an independent DNA object."""
    clean_name = _validate_name(name)
    clean_description = _validate_description(description)
    if dna is None:
        dna = {}
    if not isinstance(dna, dict):
        raise WorkspaceError("DNA Workspace harus berupa objek")
    try:
        encoded_dna = json.dumps(dna, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("DNA Workspace harus berisi data JSON yang valid") from exc
    if len(encoded_dna.encode("utf-8")) > 32_000:
        raise WorkspaceError("DNA Workspace maksimal 32 KB")

    root = _workspace_root()
    for existing in root.iterdir():
        if existing.is_symlink() or not existing.is_dir():
            continue
        try:
            record = _read_record(existing)
        except WorkspaceError:
            continue
        if str(record.get("name", "")).casefold() == clean_name.casefold():
            raise WorkspaceError("Nama Workspace sudah digunakan")

    workspace_id = str(uuid.uuid4())
    directory = root / workspace_id
    directory.mkdir(mode=0o700)
    now = _now()
    record = {
        "schema_version": 1,
        "id": workspace_id,
        "name": clean_name,
        "description": clean_description,
        "dna": dna,
        "created_at": now,
        "updated_at": now,
    }
    try:
        _write_record(directory, record)
    except Exception:
        try:
            directory.rmdir()
        except OSError:
            pass
        raise
    return record


def get_workspace(workspace_id: str) -> dict[str, Any]:
    """Return one Workspace record by its opaque UUID."""
    return _read_record(_workspace_dir(workspace_id))


def list_workspaces() -> list[dict[str, Any]]:
    """List valid Workspace records without following directory symlinks."""
    root = _workspace_root()
    records: list[dict[str, Any]] = []
    for child in root.iterdir():
        if child.is_symlink() or not child.is_dir():
            continue
        try:
            resolved = child.resolve(strict=True)
            if resolved.parent != root:
                continue
            record = _read_record(resolved)
            if record.get("id") != child.name:
                continue
            records.append(record)
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / ".workspace-update.lock")
def update_workspace_dna(workspace_id: str, dna: dict[str, Any]) -> dict[str, Any]:
    """Replace the DNA object for one Workspace; other Workspace records are untouched."""
    if not isinstance(dna, dict):
        raise WorkspaceError("DNA Workspace harus berupa objek")
    try:
        encoded_dna = json.dumps(dna, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("DNA Workspace harus berisi data JSON yang valid") from exc
    if len(encoded_dna.encode("utf-8")) > 32_000:
        raise WorkspaceError("DNA Workspace maksimal 32 KB")
    directory = _workspace_dir(workspace_id)
    record = _read_record(directory)
    record["dna"] = dna
    record["updated_at"] = _now()
    _write_record(directory, record)
    return record


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / ".workspace-update.lock")
def patch_workspace_dna(workspace_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    """Merge a partial DNA update; null values explicitly remove keys."""
    from engine.json_patch import merge_json_object

    directory = _workspace_dir(workspace_id)
    record = _read_record(directory)
    try:
        record["dna"] = merge_json_object(record.get("dna", {}), patch, "DNA Workspace")
    except ValueError as exc:
        raise WorkspaceError(str(exc)) from exc
    record["updated_at"] = _now()
    _write_record(directory, record)
    return record
