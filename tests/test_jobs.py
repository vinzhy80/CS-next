"""Persistent workflow job lifecycle tests."""
import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.jobs import (create_job, get_job, list_jobs, transition_job, complete_job_with_outputs, claim_job, heartbeat_job, finish_claimed_job, recover_expired_job)
from engine.assets import import_asset
from engine.bridge import CAPABILITIES, dispatch
from engine.projects import create_project
from engine.workspaces import WorkspaceError, create_workspace




def _claim_job_process(workspace_id, project_id, job_id, worker_id, result_queue):
    try:
        claim = claim_job(workspace_id, project_id, job_id, worker_id)
        result_queue.put(("claimed", claim["worker_id"]))
    except WorkspaceError:
        result_queue.put(("rejected", worker_id))

class WorkflowJobTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Job tests")
        self.project = create_project(self.workspace["id"], "Production")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def create(self, *, title="Verify source claims", job_type="research", **kwargs):
        return create_job(
            self.workspace["id"], self.project["id"], job_type,
            title=title, **kwargs,
        )

    def test_lifecycle_persists_checkpoint_result_and_attempt(self):
        job = self.create(input_data={"query": "primary source"})
        running = transition_job(self.workspace["id"], self.project["id"], job["id"], "running",
                                 checkpoint={"phase": "search", "cursor": 2})
        self.assertEqual(running["attempt"], 1)
        waiting = transition_job(self.workspace["id"], self.project["id"], job["id"], "waiting_approval")
        self.assertEqual(waiting["checkpoint"]["phase"], "search")
        queued = transition_job(self.workspace["id"], self.project["id"], job["id"], "queued")
        running = transition_job(self.workspace["id"], self.project["id"], job["id"], "running")
        done = transition_job(self.workspace["id"], self.project["id"], job["id"], "succeeded",
                              result={"verified_claims": 3})
        reopened = get_job(self.workspace["id"], self.project["id"], job["id"])
        self.assertEqual(reopened["status"], "succeeded")
        self.assertEqual(reopened["attempt"], 2)
        self.assertEqual(reopened["result"]["verified_claims"], 3)
        self.assertIsNotNone(reopened["finished_at"])

    def test_failed_job_can_be_retried_until_attempt_limit(self):
        job = self.create()
        for attempt in range(3):
            transition_job(self.workspace["id"], self.project["id"], job["id"], "running")
            transition_job(self.workspace["id"], self.project["id"], job["id"], "failed",
                           error="temporary provider failure")
            if attempt < 2:
                transition_job(self.workspace["id"], self.project["id"], job["id"], "queued")
        with self.assertRaises(WorkspaceError):
            transition_job(self.workspace["id"], self.project["id"], job["id"], "queued")

    def test_terminal_and_invalid_transitions_are_rejected(self):
        job = self.create()
        with self.assertRaises(WorkspaceError):
            transition_job(self.workspace["id"], self.project["id"], job["id"], "succeeded")
        transition_job(self.workspace["id"], self.project["id"], job["id"], "cancelled")
        with self.assertRaises(WorkspaceError):
            transition_job(self.workspace["id"], self.project["id"], job["id"], "queued")

    def test_list_filters_are_project_scoped(self):
        first = self.create()
        second = self.create(title="Second job", job_type="editing")
        self.assertEqual(len(list_jobs(self.workspace["id"], self.project["id"])), 2)
        self.assertEqual(list_jobs(self.workspace["id"], self.project["id"], job_type="editing")[0]["id"],
                         second["id"])
        self.assertEqual(list_jobs(self.workspace["id"], self.project["id"], status="queued")[0]["id"],
                         second["id"])

    def test_invalid_payload_and_status_are_rejected(self):
        with self.assertRaises(WorkspaceError):
            self.create(input_data={"not_json": object()})
        job = self.create()
        with self.assertRaises(WorkspaceError):
            transition_job(self.workspace["id"], self.project["id"], job["id"], "unknown")
        with self.assertRaises(WorkspaceError):
            transition_job(self.workspace["id"], self.project["id"], job["id"], [])
        with self.assertRaises(WorkspaceError):
            list_jobs(self.workspace["id"], self.project["id"], status=[])

    def test_bridge_exposes_persistent_job_operations(self):
        self.assertIn("job.create", CAPABILITIES["domain_operations"])
        created = dispatch("job.create", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "type": "concept", "title": "Develop creative angles",
            "input": {"brief": "Avoid clichés"},
        })
        listed = dispatch("job.list", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
        })
        fetched = dispatch("job.get", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": created["id"],
        })
        self.assertEqual(len(listed["jobs"]), 1)
        self.assertEqual(fetched["input"]["brief"], "Avoid clichés")
        transitioned = dispatch("job.transition", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": created["id"], "status": "cancelled",
        })
        self.assertEqual(transitioned["status"], "cancelled")

    def test_other_project_cannot_read_job(self):
        job = self.create()
        other = create_project(self.workspace["id"], "Other")
        with self.assertRaises(WorkspaceError):
            get_job(self.workspace["id"], other["id"], job["id"])

    def test_job_completion_requires_verified_project_asset_and_records_provenance(self):
        job = self.create(job_type="editing")
        transition_job(self.workspace["id"], self.project["id"], job["id"], "running")
        with self.assertRaises(WorkspaceError):
            complete_job_with_outputs(self.workspace["id"], self.project["id"], job["id"], ["missing"])
        source = Path(self.temp.name) / "render.mp4"
        source.write_bytes(b"rendered-output-bytes")
        asset = import_asset(
            self.workspace["id"], self.project["id"], str(source), "Final render", asset_type="video"
        )
        done = complete_job_with_outputs(
            self.workspace["id"], self.project["id"], job["id"], [asset["id"]],
            result={"stage": "imported_and_verified"},
        )
        self.assertEqual(done["status"], "succeeded")
        self.assertEqual(done["outputs"][0]["asset_id"], asset["id"])
        self.assertEqual(done["outputs"][0]["sha256"], asset["sha256"])
        self.assertEqual(get_job(self.workspace["id"], self.project["id"], job["id"])["outputs"], done["outputs"])
        with self.assertRaises(WorkspaceError):
            complete_job_with_outputs(self.workspace["id"], self.project["id"], job["id"], [asset["id"]])

    def test_bridge_exposes_verified_job_output_completion(self):
        job = self.create(job_type="editing")
        dispatch("job.transition", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": job["id"], "status": "running",
        })
        source = Path(self.temp.name) / "bridge-render.mp4"
        source.write_bytes(b"bridge-render")
        asset = import_asset(
            self.workspace["id"], self.project["id"], str(source), "Bridge render", asset_type="video"
        )
        done = dispatch("job.complete_with_outputs", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": job["id"], "output_asset_ids": [asset["id"]],
        })
        self.assertEqual(done["outputs"][0]["asset_id"], asset["id"])

        claimed_job = self.create(job_type="editing")
        claim = dispatch("job.claim", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": claimed_job["id"], "worker_id": "bridge-output-worker",
        })
        claimed_source = Path(self.temp.name) / "bridge-claimed-render.mp4"
        claimed_source.write_bytes(b"bridge-claimed-render")
        claimed_asset = import_asset(
            self.workspace["id"], self.project["id"], str(claimed_source),
            "Bridge claimed render", asset_type="video",
        )
        claimed_done = dispatch("job.complete_with_outputs", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": claimed_job["id"], "output_asset_ids": [claimed_asset["id"]],
            "worker_id": "bridge-output-worker", "lease_token": claim["lease_token"],
        })
        self.assertEqual(claimed_done["status"], "succeeded")
        self.assertEqual(claimed_done["outputs"][0]["asset_id"], claimed_asset["id"])


    def test_two_processes_cannot_claim_the_same_job(self):
        job = self.create(title="Concurrent claim")
        context = multiprocessing.get_context("spawn")
        results = context.Queue()
        workers = [
            context.Process(
                target=_claim_job_process,
                args=(
                    self.workspace["id"], self.project["id"], job["id"],
                    f"worker-{index}", results,
                ),
            )
            for index in range(2)
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(15)
        outcomes = [results.get(timeout=2) for _ in range(2)]
        self.assertTrue(all(worker.exitcode == 0 for worker in workers))
        self.assertEqual(sum(result[0] == "claimed" for result in outcomes), 1)
        self.assertEqual(get_job(self.workspace["id"], self.project["id"], job["id"])["status"], "running")

    def test_worker_claim_heartbeat_and_finish_requires_valid_lease(self):
        job = self.create()
        claim = claim_job(self.workspace["id"], self.project["id"], job["id"], "worker-a", lease_seconds=60)
        self.assertEqual(claim["status"], "running")
        self.assertEqual(claim["attempt"], 1)
        self.assertNotIn("lease_token_sha256", claim)
        self.assertNotIn("lease_token_sha256", get_job(self.workspace["id"], self.project["id"], job["id"]))
        renewed = heartbeat_job(
            self.workspace["id"], self.project["id"], job["id"], "worker-a", claim["lease_token"],
            lease_seconds=90,
        )
        self.assertEqual(renewed["worker_id"], "worker-a")
        with self.assertRaises(WorkspaceError):
            heartbeat_job(self.workspace["id"], self.project["id"], job["id"], "worker-b", claim["lease_token"])
        done = finish_claimed_job(
            self.workspace["id"], self.project["id"], job["id"], "worker-a", claim["lease_token"],
            result={"summary": "research complete"}, checkpoint={"phase": "done"},
        )
        self.assertEqual(done["status"], "succeeded")
        self.assertIsNone(done["lease_expires_at"])
        with self.assertRaises(WorkspaceError):
            finish_claimed_job(
                self.workspace["id"], self.project["id"], job["id"], "worker-a", claim["lease_token"],
            )

    def test_legacy_transitions_cannot_bypass_active_worker_lease(self):
        job = self.create()
        claim = claim_job(self.workspace["id"], self.project["id"], job["id"], "worker-a")
        with self.assertRaises(WorkspaceError):
            transition_job(
                self.workspace["id"], self.project["id"], job["id"], "succeeded",
                result={"forged": True},
            )
    def test_claimed_job_output_completion_requires_valid_lease(self):
        job = self.create(job_type="editing")
        claim = claim_job(self.workspace["id"], self.project["id"], job["id"], "worker-a")
        source = Path(self.temp.name) / "claimed-render.mp4"
        source.write_bytes(b"claimed-worker-render")
        asset = import_asset(
            self.workspace["id"], self.project["id"], str(source), "Claimed render", asset_type="video"
        )
        with self.assertRaises(WorkspaceError):
            complete_job_with_outputs(
                self.workspace["id"], self.project["id"], job["id"], [asset["id"]],
            )
        with self.assertRaises(WorkspaceError):
            complete_job_with_outputs(
                self.workspace["id"], self.project["id"], job["id"], [asset["id"]],
                worker_id="worker-a", lease_token="wrong-token",
            )
        done = complete_job_with_outputs(
            self.workspace["id"], self.project["id"], job["id"], [asset["id"]],
            worker_id="worker-a", lease_token=claim["lease_token"],
            result={"stage": "worker_output_verified"},
        )
        self.assertEqual(done["status"], "succeeded")
        self.assertEqual(done["outputs"][0]["asset_id"], asset["id"])
        self.assertIsNone(done.get("lease_expires_at"))
        self.assertIsNone(done.get("worker_id"))

    def test_worker_retry_requeues_with_attempt_count_preserved(self):
        job = self.create()
        claim = claim_job(self.workspace["id"], self.project["id"], job["id"], "worker-a")
        queued = finish_claimed_job(
            self.workspace["id"], self.project["id"], job["id"], "worker-a", claim["lease_token"],
            error="temporary failure", retryable=True,
        )
        self.assertEqual(queued["status"], "queued")
        next_claim = claim_job(self.workspace["id"], self.project["id"], job["id"], "worker-b")
        self.assertEqual(next_claim["attempt"], 2)

    def test_bridge_exposes_worker_lease_operations(self):
        job = self.create()
        base = {"workspace_id": self.workspace["id"], "project_id": self.project["id"], "id": job["id"]}
        claim = dispatch("job.claim", {**base, "worker_id": "bridge-worker"})
        renewed = dispatch("job.heartbeat", {
            **base, "worker_id": "bridge-worker", "lease_token": claim["lease_token"],
        })
        done = dispatch("job.worker_finish", {
            **base, "worker_id": "bridge-worker", "lease_token": claim["lease_token"],
            "result": {"ok": True},
        })
        self.assertIsNotNone(renewed["lease_expires_at"])
        self.assertEqual(done["status"], "succeeded")
        self.assertIn("job.claim", CAPABILITIES["domain_operations"])


    def test_expired_worker_lease_can_be_explicitly_recovered(self):
        job = self.create()
        claim = claim_job(self.workspace["id"], self.project["id"], job["id"], "worker-stalled")
        with patch("engine.jobs._lease_is_live", return_value=False):
            recovered = recover_expired_job(self.workspace["id"], self.project["id"], job["id"])
        self.assertEqual(recovered["status"], "queued")
        self.assertEqual(recovered["attempt"], 1)
        self.assertEqual(recovered["last_worker_id"], "worker-stalled")
        self.assertEqual(recovered["recovery_count"], 1)
        self.assertIsNone(recovered["worker_id"])
        self.assertIsNone(recovered["lease_expires_at"])
        with self.assertRaises(WorkspaceError):
            heartbeat_job(self.workspace["id"], self.project["id"], job["id"], "worker-stalled", claim["lease_token"])
        next_claim = claim_job(self.workspace["id"], self.project["id"], job["id"], "worker-next")
        self.assertEqual(next_claim["attempt"], 2)

    def test_live_lease_and_unclaimed_running_job_cannot_be_recovered(self):
        job = self.create()
        claim_job(self.workspace["id"], self.project["id"], job["id"], "worker-live")
        with patch("engine.jobs._lease_is_live", return_value=True):
            with self.assertRaises(WorkspaceError):
                recover_expired_job(self.workspace["id"], self.project["id"], job["id"])
        manual = self.create(title="Manual running")
        transition_job(self.workspace["id"], self.project["id"], manual["id"], "running")
        with self.assertRaises(WorkspaceError):
            recover_expired_job(self.workspace["id"], self.project["id"], manual["id"])

    def test_expired_lease_at_attempt_limit_becomes_failed(self):
        job = self.create()
        for index in range(3):
            claim = claim_job(self.workspace["id"], self.project["id"], job["id"], f"worker-{index}")
            if index < 2:
                finish_claimed_job(
                    self.workspace["id"], self.project["id"], job["id"], f"worker-{index}",
                    claim["lease_token"], error="retry", retryable=True,
                )
        with patch("engine.jobs._lease_is_live", return_value=False):
            recovered = recover_expired_job(self.workspace["id"], self.project["id"], job["id"])
        self.assertEqual(recovered["status"], "failed")
        self.assertIsNotNone(recovered["finished_at"])

    def test_bridge_exposes_expired_lease_recovery(self):
        job = self.create()
        dispatch("job.claim", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": job["id"], "worker_id": "bridge-stalled",
        })
        with patch("engine.jobs._lease_is_live", return_value=False):
            recovered = dispatch("job.recover_expired", {
                "workspace_id": self.workspace["id"], "project_id": self.project["id"],
                "id": job["id"],
            })
        self.assertEqual(recovered["status"], "queued")
        self.assertIn("job.recover_expired", CAPABILITIES["domain_operations"])

if __name__ == "__main__":
    unittest.main()
