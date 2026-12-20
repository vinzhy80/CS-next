"""Persistent, Project-scoped workflow jobs for CS-next.

Jobs track work; they do not execute agents or claim that a task has run.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
import hashlib
import secrets
import threading
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Any

from engine.projects import _project_dir, get_project
from engine.assets import get_asset
from engine.workspaces import WorkspaceError, _now
from engine.file_lock import serialized_update

STATUSES = frozenset({"queued", "running", "waiting_approval", "succeeded", "failed", "cancelled"})
TRANSITIONS = {
    "queued": {"running", "cancelled"},
    "running": {"waiting_approval", "succeeded", "failed", "cancelled"},
    "waiting_approval": {"queued", "cancelled"},
    "failed": {"queued", "cancelled"},
    "succeeded": set(),
    "cancelled": set(),
}
MAX_JSON_BYTES = 64_000
_JOB_LOCK = threading.RLock()


def _serialized(function):
    """Serialize Job mutations within the single Bridge process.

    This is deliberately not advertised as cross-process locking.
    """
    cross_process = serialized_update(
        lambda args, kwargs: _jobs_dir(args[0], args[1], create=True) / ".jobs-update.lock"
    )(function)

    @wraps(function)
    def wrapped(*args, **kwargs):
        with _JOB_LOCK:
            return cross_process(*args, **kwargs)
    return wrapped


def _lease_time(seconds: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat(timespec="seconds")


def _lease_is_live(record: dict[str, Any]) -> bool:
    value = record.get("lease_expires_at")
    if not isinstance(value, str):
        return False
    try:
        expires = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return expires > datetime.now(timezone.utc)
    except ValueError:
        return False



def _json_object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkspaceError(f"{field} harus berupa objek JSON")
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise WorkspaceError(f"{field} harus berisi JSON yang valid") from exc
    if len(encoded.encode("utf-8")) > MAX_JSON_BYTES:
        raise WorkspaceError(f"{field} maksimal 64 KB")
    return value


def _text(value: Any, field: str, limit: int, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    value = value.strip()
    if required and not value:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(value) > limit or any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise WorkspaceError(f"{field} tidak valid atau terlalu panjang")
    return value


def _jobs_dir(workspace_id: str, project_id: str, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "jobs"
    if root.is_symlink():
        raise WorkspaceError("Direktori Jobs tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi Jobs tidak aman")
    return root


def _job_path(workspace_id: str, project_id: str, job_id: str) -> Path:
    if not isinstance(job_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", job_id, re.I
    ):
        raise WorkspaceError("ID Job tidak valid")
    root = _jobs_dir(workspace_id, project_id)
    path = root / f"{job_id.lower()}.json"
    if path.is_symlink():
        raise WorkspaceError("File Job tidak aman")
    return path


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Job tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Job rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data Job tidak didukung")
    return record


def _write(path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".job-", suffix=".tmp", dir=path.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except (OSError, TypeError, ValueError) as exc:
        raise WorkspaceError("Gagal menyimpan Job") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


@_serialized
def create_job(
    workspace_id: str, project_id: str, job_type: str, *,
    title: str, input_data: dict[str, Any] | None = None,
    created_by: str = "user",
) -> dict[str, Any]:
    """Create a queued job. No worker is started by this operation."""
    clean_type = _text(job_type, "Jenis Job", 80, True)
    clean_title = _text(title, "Judul Job", 160, True)
    clean_creator = _text(created_by, "Pembuat Job", 80, True)
    payload = _json_object({} if input_data is None else input_data, "Input Job")
    root = _jobs_dir(workspace_id, project_id, create=True)
    now = _now()
    record = {
        "schema_version": 1, "id": str(uuid.uuid4()),
        "workspace_id": workspace_id, "project_id": project_id,
        "type": clean_type, "title": clean_title, "status": "queued",
        "input": payload, "checkpoint": {}, "result": None, "outputs": [], "error": None,
        "created_by": clean_creator, "attempt": 0, "max_attempts": 3,
        "created_at": now, "updated_at": now,
        "started_at": None, "finished_at": None,
    }
    _write(root / f"{record['id']}.json", record)
    return record


def _get_job_record(workspace_id: str, project_id: str, job_id: str) -> dict[str, Any]:
    record = _read(_job_path(workspace_id, project_id, job_id))
    if (record.get("workspace_id"), record.get("project_id"), record.get("id")) != (
        workspace_id, project_id, job_id.lower()
    ):
        raise WorkspaceError("Job tidak cocok dengan Project")
    return record


def _public_job(record: dict[str, Any]) -> dict[str, Any]:
    result = dict(record)
    result.pop("lease_token_sha256", None)
    return result


def get_job(workspace_id: str, project_id: str, job_id: str) -> dict[str, Any]:
    return _public_job(_get_job_record(workspace_id, project_id, job_id))


def list_jobs(
    workspace_id: str, project_id: str, *, status: str | None = None,
    job_type: str | None = None,
) -> list[dict[str, Any]]:
    root = _jobs_dir(workspace_id, project_id)
    if not root.exists():
        return []
    if status is not None and (not isinstance(status, str) or status not in STATUSES):
        raise WorkspaceError("Filter status Job tidak valid")
    records = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            item = _read(path)
        except WorkspaceError:
            continue
        if item.get("workspace_id") != workspace_id or item.get("project_id") != project_id:
            continue
        if status is not None and item.get("status") != status:
            continue
        if job_type is not None and item.get("type") != job_type:
            continue
        records.append(_public_job(item))
    return sorted(records, key=lambda item: item.get("created_at", ""), reverse=True)


@_serialized
def transition_job(
    workspace_id: str, project_id: str, job_id: str, status: str, *,
    checkpoint: dict[str, Any] | None = None,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """Apply an explicit lifecycle transition; callers own execution and recovery."""
    if not isinstance(status, str) or status not in STATUSES:
        raise WorkspaceError("Status Job tidak valid")
    path = _job_path(workspace_id, project_id, job_id)
    record = _get_job_record(workspace_id, project_id, job_id)
    if record.get("lease_token_sha256") or record.get("worker_id"):
        raise WorkspaceError("Job sedang dipegang worker; gunakan operasi worker dengan lease yang valid")
    current = record["status"]
    if status not in TRANSITIONS.get(current, set()):
        raise WorkspaceError(f"Transisi Job tidak diizinkan: {current} -> {status}")
    if checkpoint is not None:
        record["checkpoint"] = _json_object(checkpoint, "Checkpoint Job")
    if result is not None:
        record["result"] = _json_object(result, "Hasil Job")
    if error is not None:
        record["error"] = _text(error, "Error Job", 4_000)
    now = _now()
    record["status"] = status
    if status == "running":
        record["attempt"] += 1
        record["started_at"] = now
        record["finished_at"] = None
        record["error"] = None
    elif status == "queued":
        if record["attempt"] >= record["max_attempts"]:
            raise WorkspaceError("Batas percobaan Job telah tercapai")
        record["finished_at"] = None
        record["error"] = None
        record["result"] = None
    elif status in {"succeeded", "failed", "cancelled"}:
        record["finished_at"] = now
    record["updated_at"] = now
    _write(path, record)
    return _public_job(record)


@_serialized
def complete_job_with_outputs(
    workspace_id: str, project_id: str, job_id: str, output_asset_ids: list[str], *,
    result: dict[str, Any] | None = None,
    worker_id: str | None = None, lease_token: str | None = None,
) -> dict[str, Any]:
    """Complete a running job after every output is an imported, verified Project-visible asset.

    Claimed Jobs require the matching worker ID and live lease token. Unclaimed
    manually-running Jobs retain the legacy completion path. This records
    provenance; it does not render, transcode, or import files itself.
    """
    if not isinstance(output_asset_ids, list) or len(output_asset_ids) > 100:
        raise WorkspaceError("Output Job harus berupa daftar maksimal 100 Media Asset")
    if not output_asset_ids:
        raise WorkspaceError("Job produksi harus memiliki minimal satu Media Asset output")
    seen = set()
    outputs = []
    for asset_id in output_asset_ids:
        if not isinstance(asset_id, str):
            raise WorkspaceError("ID Media Asset output tidak valid")
        key = asset_id.lower()
        if key in seen:
            raise WorkspaceError("Media Asset output tidak boleh duplikat")
        seen.add(key)
        asset = get_asset(workspace_id, project_id, key, verify_file=True)
        outputs.append({
            "asset_id": key,
            "title": asset.get("title", ""),
            "asset_type": asset.get("asset_type", ""),
            "file_name": asset.get("file_name", ""),
            "mime_type": asset.get("mime_type", ""),
            "size_bytes": asset.get("size_bytes", 0),
            "sha256": asset.get("sha256", ""),
            "source_scope": asset.get("source_scope", "project"),
        })
    path = _job_path(workspace_id, project_id, job_id)
    record = _get_job_record(workspace_id, project_id, job_id)
    if record.get("status") != "running":
        raise WorkspaceError("Hanya Job berstatus running yang dapat diselesaikan dengan output")
    has_lease = bool(record.get("lease_token_sha256") or record.get("worker_id"))
    if has_lease:
        clean_worker = _text(worker_id, "Worker ID", 120, True)
        if not isinstance(lease_token, str) or not lease_token:
            raise WorkspaceError("Lease token tidak valid")
        digest = hashlib.sha256(lease_token.encode("utf-8")).hexdigest()
        if (record.get("worker_id") != clean_worker
                or not hmac_compare(record.get("lease_token_sha256", ""), digest)
                or not _lease_is_live(record)):
            raise WorkspaceError("Lease Job tidak valid atau sudah kedaluwarsa")
    elif worker_id is not None or lease_token is not None:
        raise WorkspaceError("Job ini tidak memiliki lease worker aktif")
    if record.get("outputs"):
        raise WorkspaceError("Output Job sudah pernah dicatat")
    if result is not None:
        record["result"] = _json_object(result, "Hasil Job")
    record["outputs"] = outputs
    now = _now()
    record["status"] = "succeeded"
    record["finished_at"] = now
    record["updated_at"] = now
    if has_lease:
        record["worker_id"] = None
        record["lease_token_sha256"] = None
        record["lease_expires_at"] = None
        record["lease_heartbeat_at"] = None
    _write(path, record)
    return _public_job(record)


@_serialized
def claim_job(
    workspace_id: str, project_id: str, job_id: str, worker_id: str, *, lease_seconds: int = 120,
) -> dict[str, Any]:
    """Claim one queued Job for a worker in this Bridge process.

    The bearer lease token is returned once; only its SHA-256 digest is persisted.
    """
    clean_worker = _text(worker_id, "Worker ID", 120, True)
    if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 30 <= lease_seconds <= 900:
        raise WorkspaceError("Lease harus antara 30 dan 900 detik")
    path = _job_path(workspace_id, project_id, job_id)
    record = _get_job_record(workspace_id, project_id, job_id)
    if record.get("status") != "queued":
        raise WorkspaceError("Hanya Job queued yang dapat di-claim")
    if record.get("attempt", 0) >= record.get("max_attempts", 3):
        raise WorkspaceError("Batas percobaan Job telah tercapai")
    token = secrets.token_urlsafe(32)
    now = _now()
    record.update({
        "status": "running", "attempt": record.get("attempt", 0) + 1,
        "worker_id": clean_worker, "lease_token_sha256": hashlib.sha256(token.encode("utf-8")).hexdigest(),
        "lease_expires_at": _lease_time(lease_seconds), "lease_heartbeat_at": now,
        "started_at": now, "finished_at": None, "updated_at": now, "error": None,
    })
    _write(path, record)
    response = dict(record)
    response.pop("lease_token_sha256", None)
    response["lease_token"] = token
    return response


@_serialized
def heartbeat_job(
    workspace_id: str, project_id: str, job_id: str, worker_id: str, lease_token: str, *, lease_seconds: int = 120,
) -> dict[str, Any]:
    clean_worker = _text(worker_id, "Worker ID", 120, True)
    if not isinstance(lease_token, str) or not lease_token:
        raise WorkspaceError("Lease token tidak valid")
    if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 30 <= lease_seconds <= 900:
        raise WorkspaceError("Lease harus antara 30 dan 900 detik")
    path = _job_path(workspace_id, project_id, job_id)
    record = _get_job_record(workspace_id, project_id, job_id)
    digest = hashlib.sha256(lease_token.encode("utf-8")).hexdigest()
    if (record.get("status") != "running" or record.get("worker_id") != clean_worker
            or not hmac_compare(record.get("lease_token_sha256", ""), digest)
            or not _lease_is_live(record)):
        raise WorkspaceError("Lease Job tidak valid atau sudah kedaluwarsa")
    now = _now()
    record["lease_expires_at"] = _lease_time(lease_seconds)
    record["lease_heartbeat_at"] = now
    record["updated_at"] = now
    _write(path, record)
    record.pop("lease_token_sha256", None)
    return record


@_serialized
def recover_expired_job(workspace_id: str, project_id: str, job_id: str) -> dict[str, Any]:
    """Explicitly recover a worker Job only after its persisted lease has expired.

    Recovery invalidates the old token. It requeues while attempts remain;
    otherwise it marks the Job failed. This is not an automatic scheduler.
    """
    path = _job_path(workspace_id, project_id, job_id)
    record = _get_job_record(workspace_id, project_id, job_id)
    if record.get("status") != "running" or not record.get("lease_token_sha256") or not record.get("worker_id"):
        raise WorkspaceError("Pemulihan hanya berlaku untuk Job running yang memiliki lease worker")
    if _lease_is_live(record):
        raise WorkspaceError("Lease worker masih aktif; Job belum dapat dipulihkan")
    now = _now()
    previous_worker = record.get("worker_id")
    record["recovery_count"] = int(record.get("recovery_count", 0)) + 1
    record["last_recovered_at"] = now
    record["last_worker_id"] = previous_worker
    record["worker_id"] = None
    record["lease_token_sha256"] = None
    record["lease_expires_at"] = None
    record["lease_heartbeat_at"] = None
    record["error"] = "Worker lease expired; Job recovered without confirmation of external side effects."
    if record.get("attempt", 0) < record.get("max_attempts", 3):
        record["status"] = "queued"
        record["finished_at"] = None
    else:
        record["status"] = "failed"
        record["finished_at"] = now
    record["updated_at"] = now
    _write(path, record)
    return _public_job(record)


def hmac_compare(left: str, right: str) -> bool:
    import hmac
    return isinstance(left, str) and hmac.compare_digest(left, right)


@_serialized
def finish_claimed_job(
    workspace_id: str, project_id: str, job_id: str, worker_id: str, lease_token: str, *,
    result: dict[str, Any] | None = None, error: str | None = None, retryable: bool = False,
    checkpoint: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Finish a worker claim; failure may be requeued within the attempt limit."""
    clean_worker = _text(worker_id, "Worker ID", 120, True)
    if not isinstance(lease_token, str) or not lease_token:
        raise WorkspaceError("Lease token tidak valid")
    path = _job_path(workspace_id, project_id, job_id)
    record = _get_job_record(workspace_id, project_id, job_id)
    digest = hashlib.sha256(lease_token.encode("utf-8")).hexdigest()
    if (record.get("status") != "running" or record.get("worker_id") != clean_worker
            or not hmac_compare(record.get("lease_token_sha256", ""), digest)
            or not _lease_is_live(record)):
        raise WorkspaceError("Lease Job tidak valid atau sudah kedaluwarsa")
    if checkpoint is not None:
        record["checkpoint"] = _json_object(checkpoint, "Checkpoint Job")
    if result is not None:
        record["result"] = _json_object(result, "Hasil Job")
    if error is not None:
        record["error"] = _text(error, "Error Job", 4_000)
    now = _now()
    if error is None:
        record["status"] = "succeeded"
        record["finished_at"] = now
    elif retryable and record.get("attempt", 0) < record.get("max_attempts", 3):
        record["status"] = "queued"
        record["finished_at"] = None
    else:
        record["status"] = "failed"
        record["finished_at"] = now
    record["worker_id"] = None
    record["lease_token_sha256"] = None
    record["lease_expires_at"] = None
    record["lease_heartbeat_at"] = None
    record["updated_at"] = now
    _write(path, record)
    return record
