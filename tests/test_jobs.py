"""Persistent workflow job lifecycle tests."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.jobs import create_job, get_job, list_jobs, transition_job
from engine.bridge import CAPABILITIES, dispatch
from engine.projects import create_project
from engine.workspaces import WorkspaceError, create_workspace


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


if __name__ == "__main__":
    unittest.main()
