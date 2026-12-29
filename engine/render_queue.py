"""Durable, single-worker render queue with safe cancellation and retry.

Render jobs keep their own state separate from the existing synchronous render
records. A cancelled job never imports a partially rendered asset, and retry
starts again from the stored request. Completed outputs are verified before the
job is marked completed.
"""
from __future__ import annotations

import json
import os
import queue
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from engine.editing import get_edit_project
from engine.render import (
    RENDER_OPERATIONS, RenderCancelled, _render_root, render_cancel_scope,
    render_edit_project, render_media, verify_render, verify_timeline_render,
)
from engine.workspaces import WorkspaceError, _now

JOB_KIND = "csnext_render_job"
ACTIVE_STATUSES = frozenset({"queued", "running", "cancelling"})
RETRYABLE_STATUSES = frozenset({"failed", "cancelled", "interrupted"})
TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled", "interrupted"})

_QUEUE_LOCK = threading.RLock()
_WORKER_LOCK = threading.Lock()
_WORKER_THREAD: threading.Thread | None = None
_PENDING: "queue.Queue[tuple[str, str, str]]" = queue.Queue()
_ACTIVE: dict[str, dict[str, Any]] = {}
_SCHEDULED: set[str] = set()


def _queue_dir(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    root = _render_root(workspace_id, project_id, create=create)
    directory = root / "queue"
    if directory.is_symlink():
        raise WorkspaceError("Direktori antrean render tidak aman")
    if create:
        directory.mkdir(mode=0o700, exist_ok=True)
    if not directory.exists():
        return directory
    if not directory.is_dir() or directory.resolve(strict=True).parent != root:
        raise WorkspaceError("Lokasi antrean render tidak aman")
    return directory.resolve(strict=True)


def _job_id(value: Any) -> str:
    if not isinstance(value, str) or len(value) != 36:
        raise WorkspaceError("ID render job tidak valid")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise WorkspaceError("ID render job tidak valid") from exc
    if str(parsed) != value.lower():
        raise WorkspaceError("ID render job tidak valid")
    return value.lower()


def _job_path(workspace_id: str, project_id: str, job_id: str) -> Path:
    directory = _queue_dir(workspace_id, project_id)
    path = directory / f"{job_id}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != directory:
        raise WorkspaceError("Render job tidak ditemukan atau tidak aman")
    return path


def _read_job(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Render job tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data render job rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data render job tidak didukung")
    return record


def _write_job(directory: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".render-job-", suffix=".tmp", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except (OSError, TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Gagal menyimpan render job") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _summary(record: dict[str, Any]) -> dict[str, Any]:
    """Return the public job record without internal bookkeeping fields."""
    public = {key: value for key, value in record.items() if not key.startswith("_")}
    public["active"] = record.get("status") in ACTIVE_STATUSES
    public["retryable"] = record.get("status") in RETRYABLE_STATUSES
    public["cancellable"] = record.get("status") in ACTIVE_STATUSES
    return public


def _request_from_data(workspace_id: str, project_id: str, data: dict[str, Any], kind: str) -> dict[str, Any]:
    if kind == "timeline":
        edit_id = data.get("edit_project_id")
        edit = get_edit_project(workspace_id, project_id, edit_id)
        if edit.get("status") == "archived":
            raise WorkspaceError("Edit Project yang diarsipkan tidak dapat dirender")
        preview = data.get("preview", False)
        if not isinstance(preview, bool):
            raise WorkspaceError("preview harus berupa boolean")
        request: dict[str, Any] = {"edit_project_id": edit["id"], "preview": preview}
        for key in ("width", "height", "preview_duration_ms", "still_time_ms"):
            if data.get(key) is not None:
                request[key] = data[key]
        request["deliverable_type"] = str((edit.get("data") or {}).get("deliverable_type", "video"))
        return request
    if kind == "media":
        operation = data.get("operation")
        if operation not in RENDER_OPERATIONS:
            raise WorkspaceError(f"Operasi render harus salah satu dari: {', '.join(RENDER_OPERATIONS)}")
        options = data.get("options")
        if options is None:
            options = {}
        if not isinstance(options, dict):
            raise WorkspaceError("Opsi render harus berupa objek JSON")
        asset_id = data.get("asset_id")
        if not isinstance(asset_id, str) or not asset_id.strip():
            raise WorkspaceError("asset_id wajib diisi")
        return {"asset_id": asset_id.strip().lower(), "operation": operation, "options": dict(options)}
    raise WorkspaceError("Jenis render job harus timeline atau media")


def _ensure_worker() -> None:
    global _WORKER_THREAD
    with _WORKER_LOCK:
        if _WORKER_THREAD is not None and _WORKER_THREAD.is_alive():
            return
        thread = threading.Thread(target=_worker_loop, name="csnext-render-queue", daemon=True)
        thread.start()
        _WORKER_THREAD = thread


def _enqueue_job(workspace_id: str, project_id: str, job_id: str) -> None:
    """Queue a persisted job once per process; safe to call during reconciliation."""
    with _QUEUE_LOCK:
        if job_id in _SCHEDULED or job_id in _ACTIVE:
            return
        _SCHEDULED.add(job_id)
        _PENDING.put((workspace_id, project_id, job_id))
    _ensure_worker()


def _worker_loop() -> None:
    while True:
        workspace_id, project_id, job_id = _PENDING.get()
        try:
            _run_job(workspace_id, project_id, job_id)
        except Exception:
            # _run_job persists its own failure state. Never let the worker die.
            pass
        finally:
            with _QUEUE_LOCK:
                _SCHEDULED.discard(job_id)
            _PENDING.task_done()


def _execute_request(workspace_id: str, project_id: str, request: dict[str, Any]) -> dict[str, Any]:
    kind = request.get("kind")
    if kind == "timeline":
        return render_edit_project(
            workspace_id, project_id, request.get("edit_project_id"),
            width=request.get("width"), height=request.get("height"),
            preview=bool(request.get("preview", False)),
            preview_duration_ms=request.get("preview_duration_ms"),
            still_time_ms=request.get("still_time_ms"),
        )
    if kind == "media":
        return render_media(
            workspace_id, project_id, request.get("asset_id"),
            operation=request.get("operation"), options=request.get("options"),
        )
    raise WorkspaceError("Jenis render job harus timeline atau media")


def _run_job(workspace_id: str, project_id: str, job_id: str) -> None:
    event = threading.Event()
    started_at = _now()
    with _QUEUE_LOCK:
        directory = _queue_dir(workspace_id, project_id)
        path = directory / f"{job_id}.json"
        try:
            record = _read_job(path)
        except WorkspaceError:
            return
        if record.get("status") != "queued":
            return
        request = record.get("request") if isinstance(record.get("request"), dict) else {}
        attempt = int(record.get("attempt", 0) or 0) + 1
        record["status"] = "running"
        record["attempt"] = attempt
        record["started_at"] = started_at
        record["finished_at"] = None
        record["error"] = ""
        record["updated_at"] = started_at
        record["cancel_requested"] = False
        _ACTIVE[job_id] = {"cancel": event, "workspace_id": workspace_id, "project_id": project_id}
        _write_job(directory, path, record)
    outcome: dict[str, Any] = {}
    error = ""
    cancelled = False
    render_kind = ""
    try:
        with render_cancel_scope(event):
            result = _execute_request(
                workspace_id, project_id, {**request, "kind": record.get("job_kind")},
            )
        output = result.get("output") if isinstance(result, dict) else None
        render_id = str(result.get("id", "")) if isinstance(result, dict) else ""
        if not render_id:
            raise WorkspaceError("Render tidak mengembalikan ID hasil")
        render_kind = str(result.get("kind", ""))
        if record.get("job_kind") == "timeline":
            verification = verify_timeline_render(workspace_id, project_id, render_id)
        else:
            verification = verify_render(workspace_id, project_id, render_id)
        if not verification.get("verified"):
            raise WorkspaceError("Verifikasi hasil render gagal")
        outcome = {
            "render_id": render_id,
            "render_kind": render_kind,
            "output": output if isinstance(output, dict) else {},
            "qc": result.get("qc") if isinstance(result.get("qc"), dict) else {},
            "verification": {
                "verified": True,
                "stale": bool(verification.get("stale", False)),
            },
        }
    except RenderCancelled as exc:
        cancelled = True
        error = str(exc) or "Render dibatalkan"
    except WorkspaceError as exc:
        error = str(exc) or "Render gagal"
    except Exception as exc:  # Defensive: keep the queue alive and truthful.
        error = f"{exc.__class__.__name__}: {exc}"
    finished_at = _now()
    with _QUEUE_LOCK:
        try:
            directory = _queue_dir(workspace_id, project_id)
            path = directory / f"{job_id}.json"
            record = _read_job(path)
        except WorkspaceError:
            _ACTIVE.pop(job_id, None)
            return
        attempts = list(record.get("attempts", []))
        if cancelled or record.get("cancel_requested"):
            status = "cancelled"
            error = error or "Render dibatalkan"
        elif error:
            status = "failed"
        else:
            status = "completed"
        record["status"] = status
        record["error"] = error
        record["finished_at"] = finished_at
        record["updated_at"] = finished_at
        record.update(outcome if status == "completed" else {})
        if status != "completed":
            record.pop("output", None)
            record.pop("qc", None)
            record.pop("render_id", None)
        attempts.append({
            "attempt": record.get("attempt", 0), "status": status,
            "started_at": started_at, "finished_at": finished_at, "error": error,
        })
        record["attempts"] = attempts[-20:]
        _write_job(directory, path, record)
        _ACTIVE.pop(job_id, None)


def _reconcile(workspace_id: str, project_id: str) -> None:
    """Recover abandoned work and requeue persisted jobs after process restart."""
    directory = _queue_dir(workspace_id, project_id)
    if not directory.exists():
        return
    queued: list[str] = []
    with _QUEUE_LOCK:
        for path in directory.glob("*.json"):
            if path.is_symlink() or not path.is_file():
                continue
            try:
                record = _read_job(path)
            except WorkspaceError:
                continue
            if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
                continue
            job_id = path.stem
            if record.get("status") in {"running", "cancelling"} and job_id not in _ACTIVE:
                now = _now()
                record["status"] = "interrupted"
                record["error"] = "Proses render terhenti sebelum selesai; aman untuk dicoba lagi."
                record["finished_at"] = now
                record["updated_at"] = now
                record["cancel_requested"] = False
                attempts = list(record.get("attempts", []))
                attempts.append({
                    "attempt": record.get("attempt", 0), "status": "interrupted",
                    "started_at": record.get("started_at"), "finished_at": now,
                    "error": record["error"],
                })
                record["attempts"] = attempts[-20:]
                _write_job(directory, path, record)
            elif record.get("status") == "queued":
                queued.append(job_id)
    # A process restart clears the in-memory queue. Rebuild it from durable records.
    for job_id in queued:
        _enqueue_job(workspace_id, project_id, job_id)


def submit_render_job(workspace_id: str, project_id: str, kind: Any, data: dict[str, Any]) -> dict[str, Any]:
    if kind not in {"timeline", "media"}:
        raise WorkspaceError("Jenis render job harus timeline atau media")
    if not isinstance(data, dict):
        raise WorkspaceError("Data render job harus berupa objek")
    request = _request_from_data(workspace_id, project_id, data, kind)
    title = data.get("title")
    if title is not None and (not isinstance(title, str) or len(title.strip()) > 240):
        raise WorkspaceError("Judul render job maksimal 240 karakter")
    clean_title = title.strip() if isinstance(title, str) and title.strip() else (
        "Render timeline" if kind == "timeline" else f"Render {request['operation']}"
    )
    directory = _queue_dir(workspace_id, project_id, create=True)
    job_id = str(uuid.uuid4())
    now = _now()
    record = {
        "schema_version": 1, "kind": JOB_KIND, "id": job_id,
        "workspace_id": workspace_id, "project_id": project_id,
        "job_kind": kind, "title": clean_title,
        "request": request, "status": "queued",
        "attempt": 0, "attempts": [], "error": "",
        "cancel_requested": False, "render_id": "", "render_kind": "",
        "output": None, "qc": None, "verification": None,
        "created_at": now, "updated_at": now, "started_at": None, "finished_at": None,
    }
    with _QUEUE_LOCK:
        _write_job(directory, directory / f"{job_id}.json", record)
    _enqueue_job(workspace_id, project_id, job_id)
    return _summary(record)


def get_render_job(workspace_id: str, project_id: str, job_id: Any) -> dict[str, Any]:
    normalized = _job_id(job_id)
    _reconcile(workspace_id, project_id)
    with _QUEUE_LOCK:
        record = _read_job(_job_path(workspace_id, project_id, normalized))
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
        raise WorkspaceError("Render job tidak cocok dengan Project")
    return _summary(record)


def list_render_jobs(
    workspace_id: str, project_id: str, *, edit_project_id: str | None = None, limit: Any = 20,
) -> list[dict[str, Any]]:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise WorkspaceError("limit harus bilangan bulat 1 sampai 100")
    _reconcile(workspace_id, project_id)
    directory = _queue_dir(workspace_id, project_id)
    if not directory.exists():
        return []
    rows: list[dict[str, Any]] = []
    with _QUEUE_LOCK:
        for path in directory.glob("*.json"):
            if path.is_symlink() or not path.is_file():
                continue
            try:
                record = _read_job(path)
            except WorkspaceError:
                continue
            if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
                continue
            if edit_project_id is not None:
                request = record.get("request") if isinstance(record.get("request"), dict) else {}
                if request.get("edit_project_id") != edit_project_id:
                    continue
            rows.append(_summary(record))
    rows.sort(key=lambda item: (item.get("created_at", ""), item.get("id", "")), reverse=True)
    return rows[:limit]


def cancel_render_job(workspace_id: str, project_id: str, job_id: Any) -> dict[str, Any]:
    normalized = _job_id(job_id)
    _reconcile(workspace_id, project_id)
    event = None
    with _QUEUE_LOCK:
        directory = _queue_dir(workspace_id, project_id)
        path = directory / f"{normalized}.json"
        record = _read_job(path)
        if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
            raise WorkspaceError("Render job tidak cocok dengan Project")
        status = record.get("status")
        if status == "queued":
            now = _now()
            record["status"] = "cancelled"
            record["cancel_requested"] = True
            record["error"] = "Dibatalkan sebelum mulai"
            record["finished_at"] = now
            record["updated_at"] = now
            attempts = list(record.get("attempts", []))
            attempts.append({
                "attempt": record.get("attempt", 0), "status": "cancelled",
                "started_at": None, "finished_at": now, "error": record["error"],
            })
            record["attempts"] = attempts[-20:]
            _write_job(directory, path, record)
        elif status in {"running", "cancelling"}:
            active = _ACTIVE.get(normalized)
            if active is None:
                raise WorkspaceError("Render job sedang berjalan di proses lain")
            event = active["cancel"]
            record["status"] = "cancelling"
            record["cancel_requested"] = True
            record["updated_at"] = _now()
            _write_job(directory, path, record)
        else:
            raise WorkspaceError("Render job sudah selesai dan tidak dapat dibatalkan")
    if event is not None:
        event.set()
    return get_render_job(workspace_id, project_id, normalized)


def retry_render_job(workspace_id: str, project_id: str, job_id: Any) -> dict[str, Any]:
    normalized = _job_id(job_id)
    _reconcile(workspace_id, project_id)
    with _QUEUE_LOCK:
        directory = _queue_dir(workspace_id, project_id)
        path = directory / f"{normalized}.json"
        record = _read_job(path)
        if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
            raise WorkspaceError("Render job tidak cocok dengan Project")
        if record.get("status") not in RETRYABLE_STATUSES:
            raise WorkspaceError("Hanya render job gagal, dibatalkan, atau terputus yang dapat dicoba lagi")
        record["status"] = "queued"
        record["cancel_requested"] = False
        record["error"] = ""
        record["finished_at"] = None
        record["updated_at"] = _now()
        _write_job(directory, path, record)
        summary = _summary(record)
    _enqueue_job(workspace_id, project_id, normalized)
    return summary


def wait_for_render_job(
    workspace_id: str, project_id: str, job_id: Any, *, timeout: float = 30.0,
) -> dict[str, Any]:
    """Wait until a job reaches a terminal state (used by tests and callers)."""
    import time

    deadline = time.monotonic() + max(0.1, float(timeout))
    record = get_render_job(workspace_id, project_id, job_id)
    while record.get("status") not in TERMINAL_STATUSES and time.monotonic() < deadline:
        time.sleep(0.02)
        record = get_render_job(workspace_id, project_id, job_id)
    return record
