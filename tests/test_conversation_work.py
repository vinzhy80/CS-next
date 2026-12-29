import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.conversations import create_conversation
from engine.conversation_work import (
    create_conversation_artifact, create_conversation_job,
    get_conversation_artifact, get_conversation_job,
    list_conversation_artifacts, list_conversation_jobs,
    transition_conversation_job, update_conversation_artifact,
)
from engine.workspaces import WorkspaceError


class ConversationWorkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "conversations"
        self.env = patch.dict(os.environ, {"CSNEXT_CONVERSATIONS_DIR": str(self.root)})
        self.env.start()
        self.thread = create_conversation("Agent work")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_job_lifecycle_and_conversation_isolation(self):
        job = create_conversation_job(self.thread["id"], "agent.respond", "Draft a script", input_data={"prompt": "hello"})
        self.assertEqual(job["status"], "queued")
        running = transition_conversation_job(self.thread["id"], job["id"], "running", checkpoint={"phase": "inference"})
        self.assertEqual(running["attempt"], 1)
        done = transition_conversation_job(self.thread["id"], job["id"], "succeeded", result={"answer": "ready"})
        self.assertEqual(done["result"]["answer"], "ready")
        self.assertEqual(get_conversation_job(self.thread["id"], job["id"])["status"], "succeeded")
        self.assertEqual(list_conversation_jobs(self.thread["id"]), [done])
        other = create_conversation("Other thread")
        with self.assertRaises(WorkspaceError):
            get_conversation_job(other["id"], job["id"])

    def test_invalid_job_transition_and_payload(self):
        job = create_conversation_job(self.thread["id"], "agent.respond", "Draft")
        with self.assertRaisesRegex(WorkspaceError, "Transisi Job"):
            transition_conversation_job(self.thread["id"], job["id"], "succeeded")
        with self.assertRaises(WorkspaceError):
            create_conversation_job(self.thread["id"], "agent.respond", "Bad", input_data={"bad": object()})

    def test_cancel_and_failed_job_are_terminal(self):
        job = create_conversation_job(self.thread["id"], "agent.respond", "Draft")
        cancelled = transition_conversation_job(self.thread["id"], job["id"], "cancelled")
        self.assertEqual(cancelled["status"], "cancelled")
        with self.assertRaises(WorkspaceError):
            transition_conversation_job(self.thread["id"], job["id"], "running")

    def test_artifact_versions_and_status(self):
        artifact = create_conversation_artifact(
            self.thread["id"], "script", "Launch script",
            {"sections": [{"name": "hook", "text": "First line"}]},
        )
        updated = update_conversation_artifact(
            self.thread["id"], artifact["id"],
            payload={"sections": [{"name": "hook", "text": "Revised line"}]},
            status="review",
        )
        self.assertEqual(updated["status"], "review")
        self.assertEqual(updated["versions"][0]["payload"]["sections"][0]["text"], "First line")
        self.assertEqual(get_conversation_artifact(self.thread["id"], artifact["id"])["payload"]["sections"][0]["text"], "Revised line")
        self.assertEqual(list_conversation_artifacts(self.thread["id"], artifact_type="script")[0]["id"], artifact["id"])

    def test_artifact_rejects_unknown_type_and_status(self):
        with self.assertRaises(WorkspaceError):
            create_conversation_artifact(self.thread["id"], "secret", "No", {})
        with self.assertRaises(WorkspaceError):
            create_conversation_artifact(self.thread["id"], "script", "No", {}, status="published")


if __name__ == "__main__":
    unittest.main()
