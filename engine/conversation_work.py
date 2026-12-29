"""Conversation-scoped durable jobs and creative artifacts.

This store is independent of legacy Workspace/Project paths. It records lifecycle
and artifact provenance; it does not claim to execute media rendering itself.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.conversations import _conversation_dir
from engine.file_lock import serialized_update
from engine.workspaces import WorkspaceError, _now

_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_JOB_STATUSES = {"queued", "running", "waiting_approval", "succeeded", "failed", "cancelled"}
_JOB_TRANSITIONS = {
    "queued": {"running", "cancelled"},
    "running": {"running", "waiting_approval", "succeeded", "failed", "cancelled"},
    "waiting_approval": {"queued", "cancelled"},
    "failed": {"queued", "cancelled"},
    "succeeded": set(),
    "cancelled": set(),
}
_ARTIFACT_TYPES = {
    "brief", "reference_analysis", "research_synthesis", "concept", "script",
    "scene_plan", "media_plan", "edit_plan", "qc_report", "delivery_package", "other",
}
_ARTIFACT_STATUSES = {"draft", "review", "approved", "rejected", "archived"}
_MAX_RECORD_BYTES = 256_000


def _folder(conversation_id: str, kind: str, *, create: bool = False) -> Path:
    if kind not in {"jobs", "artifacts"}:
        raise WorkspaceError("Jenis data Conversation tidak valid")
    base = _conversation_dir(conversation_id)
    folder = base / kind
    if folder.is_symlink():
        raise WorkspaceError("Direktori data Conversation tidak aman")
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    if not folder.exists():
        return folder
    if not folder.is_dir() or folder.resolve(strict=True).parent != base:
        raise WorkspaceError("Direktori data Conversation tidak aman")
    return folder.resolve(strict=True)


def _record_path(conversation_id: str, kind: str, record_id: str) -> Path:
    if not isinstance(record_id, str) or not _ID.fullmatch(record_id):
        raise WorkspaceError("ID record Conversation tidak valid")
    folder = _folder(conversation_id, kind)
    path = folder / f"{record_id.lower()}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != folder:
        raise WorkspaceError("Record Conversation tidak ditemukan atau tidak aman")
    return path


def _json(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkspaceError(f"{field} harus berupa objek")
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        raise WorkspaceError(f"{field} harus berisi JSON valid") from None
    if len(encoded.encode("utf-8")) > _MAX_RECORD_BYTES:
        raise WorkspaceError(f"{field} melebihi batas 256 KB")
    return value


def _text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    clean = value.strip()
    if required and not clean:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(clean) > limit or any(ord(ch) < 32 and ch not in "\n\t\r" for ch in clean):
        raise WorkspaceError(f"{field} tidak valid atau terlalu panjang")
    return clean


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise WorkspaceError("Record Conversation rusak atau tidak dapat dibaca") from None
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi record Conversation tidak didukung")
    return record


def _write(folder: Path, record: dict[str, Any]) -> None:
    encoded = json.dumps(record, ensure_ascii=False, allow_nan=False, indent=2)
    if len(encoded.encode("utf-8")) > _MAX_RECORD_BYTES:
        raise WorkspaceError("Record Conversation melebihi batas 256 KB")
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".record-", suffix=".tmp", dir=folder)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, folder / f"{record['id']}.json")
        temporary = None
    except OSError:
        raise WorkspaceError("Gagal menyimpan record Conversation") from None
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def list_conversation_jobs(conversation_id: str, *, status: str | None = None) -> list[dict[str, Any]]:
    folder = _folder(conversation_id, "jobs")
    if not folder.exists():
        return []
    if status is not None and (not isinstance(status, str) or status not in _JOB_STATUSES):
        raise WorkspaceError("Filter status Job tidak valid")
    records = []
    for path in folder.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            item = _read(path)
        except WorkspaceError:
            continue
        if item.get("conversation_id") == conversation_id and (status is None or item.get("status") == status):
            records.append(item)
    return sorted(records, key=lambda item: item.get("created_at", ""), reverse=True)


def get_conversation_job(conversation_id: str, job_id: str) -> dict[str, Any]:
    record = _read(_record_path(conversation_id, "jobs", job_id))
    if record.get("conversation_id") != conversation_id or record.get("id") != job_id.lower():
        raise WorkspaceError("Job tidak cocok dengan Conversation")
    return record


def create_conversation_job(
    conversation_id: str, job_type: str, title: str, *, input_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    _conversation_dir(conversation_id)
    clean_type = _text(job_type, "Jenis Job", 80, required=True)
    clean_title = _text(title, "Judul Job", 160, required=True)
    payload = _json({} if input_data is None else input_data, "Input Job")
    folder = _folder(conversation_id, "jobs", create=True)
    now = _now()
    record = {
        "schema_version": 1, "id": str(uuid.uuid4()), "conversation_id": conversation_id,
        "type": clean_type, "title": clean_title, "status": "queued",
        "input": payload, "checkpoint": {}, "result": None, "error": None,
        "attempt": 0, "created_at": now, "updated_at": now,
        "started_at": None, "finished_at": None,
    }
    _write(folder, record)
    return record


@serialized_update(lambda args, kwargs: _folder(args[0], "jobs", create=True) / ".jobs-update.lock")
def transition_conversation_job(
    conversation_id: str, job_id: str, status: str, *,
    checkpoint: dict[str, Any] | None = None,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    if not isinstance(status, str) or status not in _JOB_STATUSES:
        raise WorkspaceError("Status Job tidak valid")
    path = _record_path(conversation_id, "jobs", job_id)
    record = get_conversation_job(conversation_id, job_id)
    if status not in _JOB_TRANSITIONS.get(record["status"], set()):
        raise WorkspaceError(f"Transisi Job tidak diizinkan: {record['status']} -> {status}")
    if checkpoint is not None:
        record["checkpoint"] = _json(checkpoint, "Checkpoint Job")
    if result is not None:
        record["result"] = _json(result, "Hasil Job")
    if error is not None:
        record["error"] = _text(error, "Error Job", 4_000)
    now = _now()
    record["status"] = status
    if status == "running":
        record["attempt"] += 1
        record["started_at"] = now
        record["finished_at"] = None
        record["error"] = None
    elif status in {"succeeded", "failed", "cancelled"}:
        record["finished_at"] = now
    record["updated_at"] = now
    folder = _folder(conversation_id, "jobs")
    _write(folder, record)
    return record


def list_conversation_artifacts(conversation_id: str, *, artifact_type: str | None = None) -> list[dict[str, Any]]:
    folder = _folder(conversation_id, "artifacts")
    if not folder.exists():
        return []
    records = []
    for path in folder.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            item = _read(path)
        except WorkspaceError:
            continue
        if item.get("conversation_id") == conversation_id and (artifact_type is None or item.get("type") == artifact_type):
            records.append(item)
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


def get_conversation_artifact(conversation_id: str, artifact_id: str) -> dict[str, Any]:
    record = _read(_record_path(conversation_id, "artifacts", artifact_id))
    if record.get("conversation_id") != conversation_id or record.get("id") != artifact_id.lower():
        raise WorkspaceError("Artifact tidak cocok dengan Conversation")
    return record


def create_conversation_artifact(
    conversation_id: str, artifact_type: str, title: str, payload: dict[str, Any], *,
    status: str = "draft", source_job_id: str | None = None,
) -> dict[str, Any]:
    _conversation_dir(conversation_id)
    if not isinstance(artifact_type, str) or artifact_type not in _ARTIFACT_TYPES:
        raise WorkspaceError("Jenis Artifact tidak didukung")
    if not isinstance(status, str) or status not in _ARTIFACT_STATUSES:
        raise WorkspaceError("Status Artifact tidak valid")
    clean_title = _text(title, "Judul Artifact", 160, required=True)
    clean_payload = _json(payload, "Payload Artifact")
    if source_job_id is not None:
        get_conversation_job(conversation_id, source_job_id)
    now = _now()
    record = {
        "schema_version": 1, "id": str(uuid.uuid4()), "conversation_id": conversation_id,
        "type": artifact_type, "title": clean_title, "status": status,
        "payload": clean_payload, "versions": [], "source_job_id": source_job_id,
        "created_at": now, "updated_at": now,
    }
    _write(_folder(conversation_id, "artifacts", create=True), record)
    return record


@serialized_update(lambda args, kwargs: _folder(args[0], "artifacts", create=True) / ".artifacts-update.lock")
def update_conversation_artifact(
    conversation_id: str, artifact_id: str, *, title: str | None = None,
    payload: dict[str, Any] | None = None, status: str | None = None,
) -> dict[str, Any]:
    record = get_conversation_artifact(conversation_id, artifact_id)
    if title is not None:
        record["title"] = _text(title, "Judul Artifact", 160, required=True)
    if status is not None:
        if not isinstance(status, str) or status not in _ARTIFACT_STATUSES:
            raise WorkspaceError("Status Artifact tidak valid")
        record["status"] = status
    if payload is not None:
        clean_payload = _json(payload, "Payload Artifact")
        versions = record.get("versions", [])
        if not isinstance(versions, list):
            versions = []
        versions.append({"version": len(versions) + 1, "payload": record.get("payload", {}), "created_at": _now()})
        record["versions"] = versions[-20:]
        record["payload"] = clean_payload
    record["updated_at"] = _now()
    _write(_folder(conversation_id, "artifacts"), record)
    return record
