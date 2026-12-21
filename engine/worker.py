"""Bounded single-Job worker for CS-next.

The worker claims one queued Job at a time through the existing lease
mechanism, keeps that lease alive with heartbeats, runs an injected executor,
and records the outcome. It does not render media, infer models itself, or
switch to a paid provider/model. Run as a supervisor child process:

  python3 -m engine.worker --workspace-id UUID --project-id UUID --once
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from typing import Any, Callable

from engine.cybara_adapter import CybaraClient, CybaraError
from engine.jobs import (
    _lease_is_live, claim_job, finish_claimed_job, heartbeat_job, list_jobs,
    recover_expired_job,
)
from engine.runtime_settings import get_selected_runtime_setting
from engine.workspaces import WorkspaceError


class JobExecutionError(Exception):
    """An executor failed with an explicit retry policy."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


Executor = Callable[[dict[str, Any]], dict[str, Any] | None]


def _safe_error(exc: BaseException) -> str:
    text = str(exc).strip() or type(exc).__name__
    return text[:1000]


def recover_expired_jobs(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    """Recover expired worker leases in this Project; live leases are untouched."""
    recovered: list[dict[str, Any]] = []
    for job in list_jobs(workspace_id, project_id, status="running"):
        if not job.get("worker_id") or not job.get("lease_expires_at"):
            continue
        if _lease_is_live(job):
            continue
        try:
            recovered.append(recover_expired_job(workspace_id, project_id, job["id"]))
        except WorkspaceError:
            # Another worker may have recovered or finished it concurrently.
            continue
    return recovered


def _oldest_queued(workspace_id: str, project_id: str, job_type: str | None) -> dict[str, Any] | None:
    queued = list_jobs(workspace_id, project_id, status="queued", job_type=job_type)
    if not queued:
        return None
    return sorted(queued, key=lambda item: (item.get("created_at", ""), item.get("id", "")))[0]


def run_claimed_job(
    workspace_id: str, project_id: str, job: dict[str, Any], *,
    executor: Executor, worker_id: str, lease_seconds: int = 120,
    heartbeat_interval: float | None = None,
) -> dict[str, Any]:
    """Claim, execute, and finish one queued Job."""
    claim = claim_job(workspace_id, project_id, job["id"], worker_id, lease_seconds=lease_seconds)
    lease_token = claim.pop("lease_token")
    public_job = dict(claim)
    interval = heartbeat_interval if heartbeat_interval is not None else max(5.0, min(lease_seconds / 3.0, 60.0))
    stop = threading.Event()

    def keep_lease_alive() -> None:
        while not stop.wait(interval):
            try:
                heartbeat_job(
                    workspace_id, project_id, public_job["id"], worker_id, lease_token,
                    lease_seconds=lease_seconds,
                )
            except WorkspaceError:
                return

    heartbeat_thread = threading.Thread(target=keep_lease_alive, daemon=True)
    heartbeat_thread.start()
    try:
        try:
            result = executor(public_job)
        except JobExecutionError as exc:
            return finish_claimed_job(
                workspace_id, project_id, public_job["id"], worker_id, lease_token,
                error=_safe_error(exc), retryable=exc.retryable,
            )
        except Exception as exc:
            return finish_claimed_job(
                workspace_id, project_id, public_job["id"], worker_id, lease_token,
                error=f"Executor gagal: {_safe_error(exc)}", retryable=False,
            )
        if result is not None and not isinstance(result, dict):
            return finish_claimed_job(
                workspace_id, project_id, public_job["id"], worker_id, lease_token,
                error="Executor harus mengembalikan objek JSON atau None", retryable=False,
            )
        return finish_claimed_job(
            workspace_id, project_id, public_job["id"], worker_id, lease_token,
            result=result, error=None,
        )
    finally:
        stop.set()
        heartbeat_thread.join(timeout=1.0)


def run_once(
    workspace_id: str, project_id: str, *,
    executor: Executor, worker_id: str = "csnext-worker",
    lease_seconds: int = 120, job_type: str | None = None,
    heartbeat_interval: float | None = None,
) -> dict[str, Any]:
    """Recover expired leases, then process at most one queued Job."""
    recovered = recover_expired_jobs(workspace_id, project_id)
    job = _oldest_queued(workspace_id, project_id, job_type)
    if job is None:
        return {"processed": None, "recovered": recovered}
    processed = run_claimed_job(
        workspace_id, project_id, job, executor=executor, worker_id=worker_id,
        lease_seconds=lease_seconds, heartbeat_interval=heartbeat_interval,
    )
    return {"processed": processed, "recovered": recovered}


def run_loop(
    workspace_id: str, project_id: str, *,
    executor: Executor, worker_id: str = "csnext-worker",
    lease_seconds: int = 120, job_type: str | None = None,
    poll_interval: float = 2.0, max_jobs: int | None = None,
    stop_event: threading.Event | None = None,
    heartbeat_interval: float | None = None,
) -> int:
    """Process queued Jobs one at a time until stopped. Returns processed count."""
    if isinstance(poll_interval, bool) or not isinstance(poll_interval, (int, float)) or not 0.1 <= poll_interval <= 300:
        raise ValueError("poll_interval harus antara 0.1 dan 300 detik")
    if max_jobs is not None and (isinstance(max_jobs, bool) or not isinstance(max_jobs, int) or max_jobs < 1):
        raise ValueError("max_jobs harus bilangan bulat positif")
    processed_count = 0
    while True:
        if stop_event is not None and stop_event.is_set():
            return processed_count
        outcome = run_once(
            workspace_id, project_id, executor=executor, worker_id=worker_id,
            lease_seconds=lease_seconds, job_type=job_type,
            heartbeat_interval=heartbeat_interval,
        )
        if outcome["processed"] is not None:
            processed_count += 1
            if max_jobs is not None and processed_count >= max_jobs:
                return processed_count
            continue
        if stop_event is not None:
            if stop_event.wait(poll_interval):
                return processed_count
        else:
            time.sleep(poll_interval)


def make_cybara_executor(
    client: CybaraClient, workspace_id: str, *, default_agent_id: str | None = None,
) -> Executor:
    """Build an executor that runs ``cybara.chat`` Jobs against the gateway.

    The Job only runs when the user has selected a provider/model setting for
    the Workspace, and the gateway error is reported without any paid fallback.
    """
    def execute(job: dict[str, Any]) -> dict[str, Any]:
        if job.get("type") != "cybara.chat":
            raise JobExecutionError(
                f"Jenis Job tidak didukung worker Cybara: {job.get('type')}", retryable=False,
            )
        setting = get_selected_runtime_setting(workspace_id)
        if setting is None:
            raise JobExecutionError(
                "Provider/model belum dipilih; konfigurasikan pengaturan runtime lebih dulu",
                retryable=False,
            )
        payload = job.get("input") if isinstance(job.get("input"), dict) else {}
        message = payload.get("message")
        if not isinstance(message, str) or not message.strip():
            raise JobExecutionError("Input Job cybara.chat memerlukan message", retryable=False)
        agent_id = payload.get("agent_id", default_agent_id)
        session_id = payload.get("session_id")
        try:
            reply = client.chat(agent_id, message, session_id=session_id)
        except CybaraError as exc:
            raise JobExecutionError(_safe_error(exc), retryable=exc.retryable) from exc
        return {
            "engine": "cybara",
            "provider": setting.get("provider"),
            "model": setting.get("model"),
            "tier": setting.get("tier"),
            "session_id": reply.get("session_id"),
            "response": reply.get("response", ""),
            "truncated": bool(reply.get("truncated", False)),
        }

    return execute


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CS-next bounded Job worker for Cybara chat Jobs")
    parser.add_argument("--workspace-id", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--worker-id", default="csnext-worker")
    parser.add_argument("--lease-seconds", type=int, default=120)
    parser.add_argument("--poll-interval", type=float, default=2.0)
    parser.add_argument("--job-type", default="cybara.chat")
    parser.add_argument("--once", action="store_true")
    options = parser.parse_args(argv)

    base_url = os.environ.get("CSNEXT_CYBARA_URL", "http://127.0.0.1:4269")
    api_key = os.environ.get("CSNEXT_CYBARA_API_KEY", "")
    agent_id = os.environ.get("CSNEXT_CYBARA_AGENT_ID", "") or None
    if not api_key:
        print("CSNEXT_CYBARA_API_KEY wajib diisi; worker tidak dijalankan", file=sys.stderr)
        return 2
    try:
        client = CybaraClient(base_url, api_key)
        executor = make_cybara_executor(client, options.workspace_id, default_agent_id=agent_id)
        if options.once:
            outcome = run_once(
                options.workspace_id, options.project_id, executor=executor,
                worker_id=options.worker_id, lease_seconds=options.lease_seconds,
                job_type=options.job_type,
            )
            print(json.dumps(outcome, ensure_ascii=False))
            return 0
        run_loop(
            options.workspace_id, options.project_id, executor=executor,
            worker_id=options.worker_id, lease_seconds=options.lease_seconds,
            job_type=options.job_type, poll_interval=options.poll_interval,
        )
        return 0
    except (CybaraError, ValueError, WorkspaceError) as exc:
        print(f"Worker gagal: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
