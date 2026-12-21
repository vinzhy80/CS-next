"""Bounded Job worker and Cybara chat executor tests."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from engine.cybara_adapter import CybaraError
from engine.jobs import create_job, get_job
from engine.projects import create_project
from engine.runtime_settings import create_runtime_setting, select_runtime_setting
from engine.worker import (
    JobExecutionError, make_cybara_executor, recover_expired_jobs, run_loop,
    run_once,
)
from engine.workspaces import WorkspaceError, create_workspace


class _FakeClient:
    def __init__(self, reply=None, error=None):
        self.reply = reply or {"session_id": "sess-1", "response": "ok", "truncated": False}
        self.error = error
        self.calls = []

    def chat(self, agent_id, message, *, session_id=None):
        self.calls.append((agent_id, message, session_id))
        if self.error is not None:
            raise self.error
        return self.reply


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Worker tests")
        self.ws = self.workspace["id"]
        self.project = create_project(self.ws, "Production")
        self.p = self.project["id"]

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def create(self, *, job_type="cybara.chat", title="Chat", input_data=None):
        return create_job(
            self.ws, self.p, job_type, title=title,
            input_data={"message": "Halo"} if input_data is None else input_data,
        )

    def test_run_once_claims_executes_and_records_result(self):
        job = self.create()
        outcome = run_once(
            self.ws, self.p, executor=lambda item: {"answer": item["input"]["message"]},
            worker_id="worker-1", heartbeat_interval=60,
        )
        self.assertEqual(outcome["processed"]["status"], "succeeded")
        self.assertEqual(outcome["processed"]["result"], {"answer": "Halo"})
        self.assertIsNone(outcome["processed"]["worker_id"])
        stored = get_job(self.ws, self.p, job["id"])
        self.assertEqual(stored["status"], "succeeded")
        self.assertEqual(stored["attempt"], 1)
        self.assertNotIn("lease_token_sha256", stored)

    def test_no_queued_job_returns_none(self):
        outcome = run_once(self.ws, self.p, executor=lambda item: {})
        self.assertIsNone(outcome["processed"])

    def test_retryable_failure_requeues_until_attempt_limit(self):
        job = self.create()
        def failing(item):
            raise JobExecutionError("gateway down", retryable=True)

        first = run_once(self.ws, self.p, executor=failing, heartbeat_interval=60)["processed"]
        self.assertEqual(first["status"], "queued")
        self.assertEqual(first["attempt"], 1)
        self.assertEqual(first["error"], "gateway down")
        run_once(self.ws, self.p, executor=failing, heartbeat_interval=60)
        third = run_once(self.ws, self.p, executor=failing, heartbeat_interval=60)["processed"]
        self.assertEqual(third["status"], "failed")
        self.assertEqual(third["attempt"], 3)
        self.assertIsNone(run_once(self.ws, self.p, executor=failing, heartbeat_interval=60)["processed"])
        self.assertEqual(get_job(self.ws, self.p, job["id"])["status"], "failed")

    def test_non_retryable_and_unexpected_failure_mark_job_failed(self):
        first = self.create(title="Non retryable")
        def fatal(item):
            raise JobExecutionError("provider belum dipilih", retryable=False)
        done = run_once(self.ws, self.p, executor=fatal, heartbeat_interval=60)["processed"]
        self.assertEqual(done["status"], "failed")
        self.assertEqual(done["error"], "provider belum dipilih")

        second = self.create(title="Unexpected")
        def crash(item):
            raise RuntimeError("boom")
        done = run_once(self.ws, self.p, executor=crash, heartbeat_interval=60)["processed"]
        self.assertEqual(done["status"], "failed")
        self.assertIn("Executor gagal", done["error"])
        self.assertEqual(get_job(self.ws, self.p, first["id"])["status"], "failed")
        self.assertEqual(get_job(self.ws, self.p, second["id"])["status"], "failed")

    def test_non_dict_result_is_rejected(self):
        job = self.create()
        done = run_once(self.ws, self.p, executor=lambda item: ["not", "dict"], heartbeat_interval=60)["processed"]
        self.assertEqual(done["status"], "failed")
        self.assertEqual(get_job(self.ws, self.p, job["id"])["status"], "failed")

    def test_expired_lease_is_recovered_then_reclaimed(self):
        job = self.create()
        # Claim manually, then expire the lease.
        from engine.jobs import claim_job
        claim_job(self.ws, self.p, job["id"], "dead-worker", lease_seconds=30)
        path = self.root / self.ws / "projects" / self.p / "jobs" / f"{job['id']}.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["lease_expires_at"] = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat(timespec="seconds")
        path.write_text(json.dumps(record), encoding="utf-8")
        recovered = recover_expired_jobs(self.ws, self.p)
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["status"], "queued")
        self.assertEqual(recovered[0]["last_worker_id"], "dead-worker")
        outcome = run_once(self.ws, self.p, executor=lambda item: {"ok": True}, heartbeat_interval=60)
        self.assertEqual(outcome["processed"]["status"], "succeeded")
        self.assertEqual(outcome["processed"]["attempt"], 2)

    def test_live_lease_is_not_recovered(self):
        job = self.create()
        from engine.jobs import claim_job
        claim_job(self.ws, self.p, job["id"], "live-worker", lease_seconds=120)
        self.assertEqual(recover_expired_jobs(self.ws, self.p), [])
        outcome = run_once(self.ws, self.p, executor=lambda item: {})
        self.assertIsNone(outcome["processed"])

    def test_oldest_queued_job_and_job_type_filter(self):
        first = self.create(title="First")
        second = self.create(title="Second", job_type="other")
        outcome = run_once(self.ws, self.p, executor=lambda item: {}, job_type="other", heartbeat_interval=60)
        self.assertEqual(outcome["processed"]["id"], second["id"])
        outcome = run_once(self.ws, self.p, executor=lambda item: {}, heartbeat_interval=60)
        self.assertEqual(outcome["processed"]["id"], first["id"])
        self.assertEqual(get_job(self.ws, self.p, first["id"])["status"], "succeeded")

    def test_run_loop_stops_at_max_jobs(self):
        self.create(title="A")
        self.create(title="B")
        count = run_loop(
            self.ws, self.p, executor=lambda item: {}, max_jobs=2, poll_interval=0.1,
            heartbeat_interval=60,
        )
        self.assertEqual(count, 2)
        self.assertIsNone(run_once(self.ws, self.p, executor=lambda item: {})["processed"])

    def test_run_loop_stops_on_stop_event(self):
        stop = threading.Event()
        stop.set()
        count = run_loop(self.ws, self.p, executor=lambda item: {}, poll_interval=0.1, stop_event=stop)
        self.assertEqual(count, 0)

    def test_run_loop_rejects_invalid_options(self):
        with self.assertRaises(ValueError):
            run_loop(self.ws, self.p, executor=lambda item: {}, poll_interval=0)
        with self.assertRaises(ValueError):
            run_loop(self.ws, self.p, executor=lambda item: {}, max_jobs=0)

    def test_cybara_executor_requires_selected_provider_setting(self):
        job = self.create()
        client = _FakeClient()
        executor = make_cybara_executor(client, self.ws, default_agent_id="agent-1")
        done = run_once(self.ws, self.p, executor=executor, heartbeat_interval=60)["processed"]
        self.assertEqual(done["status"], "failed")
        self.assertIn("Provider/model belum dipilih", done["error"])
        self.assertEqual(client.calls, [])
        self.assertEqual(get_job(self.ws, self.p, job["id"])["status"], "failed")

    def test_cybara_executor_runs_chat_with_selected_setting(self):
        setting = create_runtime_setting(
            self.ws, "openrouter", "model/name:free", free_tier_confirmed=True,
        )
        select_runtime_setting(self.ws, setting["id"])
        self.create(input_data={"message": "Ringkas brief"})
        client = _FakeClient()
        executor = make_cybara_executor(client, self.ws, default_agent_id="agent-1")
        done = run_once(self.ws, self.p, executor=executor, heartbeat_interval=60)["processed"]
        self.assertEqual(done["status"], "succeeded")
        self.assertEqual(done["result"], {
            "engine": "cybara", "provider": "openrouter", "model": "model/name:free",
            "tier": "free", "session_id": "sess-1", "response": "ok", "truncated": False,
        })
        self.assertEqual(client.calls, [("agent-1", "Ringkas brief", None)])

    def test_cybara_executor_rejects_unsupported_job_type_and_missing_message(self):
        setting = create_runtime_setting(
            self.ws, "groq", "llama-3.3-70b-versatile", free_tier_confirmed=True,
        )
        select_runtime_setting(self.ws, setting["id"])
        client = _FakeClient()
        executor = make_cybara_executor(client, self.ws, default_agent_id="agent-1")
        self.create(job_type="research", title="Other")
        done = run_once(self.ws, self.p, executor=executor, heartbeat_interval=60)["processed"]
        self.assertEqual(done["status"], "failed")
        self.assertIn("tidak didukung", done["error"])
        self.create(input_data={"message": "  "}, title="Empty message")
        done = run_once(self.ws, self.p, executor=executor, heartbeat_interval=60)["processed"]
        self.assertEqual(done["status"], "failed")
        self.assertIn("message", done["error"])
        self.assertEqual(client.calls, [])

    def test_cybara_executor_maps_gateway_errors_to_retry_policy(self):
        setting = create_runtime_setting(
            self.ws, "groq", "llama-3.3-70b-versatile", free_tier_confirmed=True,
        )
        select_runtime_setting(self.ws, setting["id"])
        self.create(input_data={"message": "Halo", "agent_id": "agent-2", "session_id": "sess-0"})
        client = _FakeClient(error=CybaraError("gateway HTTP 503", retryable=True))
        executor = make_cybara_executor(client, self.ws)
        done = run_once(self.ws, self.p, executor=executor, heartbeat_interval=60)["processed"]
        self.assertEqual(done["status"], "queued")
        self.assertEqual(done["attempt"], 1)
        self.assertEqual(done["error"], "gateway HTTP 503")
        self.assertEqual(client.calls, [("agent-2", "Halo", "sess-0")])

        client = _FakeClient(error=CybaraError("gateway HTTP 400", retryable=False))
        executor = make_cybara_executor(client, self.ws)
        done = run_once(self.ws, self.p, executor=executor, heartbeat_interval=60)["processed"]
        self.assertEqual(done["status"], "failed")


if __name__ == "__main__":
    unittest.main()
