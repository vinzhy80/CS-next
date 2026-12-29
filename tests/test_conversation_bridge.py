import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.bridge import CAPABILITIES, dispatch


class ConversationBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "CSNEXT_CONVERSATIONS_DIR": str(Path(self.temp.name) / "conversations")
        })
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_conversation_actions_are_allowlisted_and_project_independent(self):
        actions = set(CAPABILITIES["domain_operations"])
        expected = {
            "conversation.list", "conversation.create", "conversation.get",
            "conversation.message.append", "conversation.update",
            "conversation.job.create", "conversation.job.list", "conversation.job.get", "conversation.job.transition",
            "conversation.artifact.create", "conversation.artifact.list", "conversation.artifact.get", "conversation.artifact.update",
        }
        self.assertTrue(expected.issubset(actions))

        created = dispatch("conversation.create", {"title": "Mulai ide"})
        self.assertEqual(created["title"], "Mulai ide")
        self.assertIsNone(created["workspace_id"])

        user_message = dispatch("conversation.message.append", {
            "conversation_id": created["id"],
            "message": {"role": "user", "content": "Bantu analisis referensi ini"},
        })
        assistant_message = dispatch("conversation.message.append", {
            "conversation_id": created["id"],
            "message": {"role": "assistant", "content": "Saya akan mulai dari referensi yang Anda lampirkan."},
        })
        self.assertEqual(user_message["role"], "user")
        self.assertEqual(assistant_message["role"], "assistant")

        fetched = dispatch("conversation.get", {"conversation_id": created["id"]})
        self.assertEqual(len(fetched["messages"]), 2)
        listed = dispatch("conversation.list", {})
        self.assertEqual(listed["conversations"][0]["id"], created["id"])

        updated = dispatch("conversation.update", {
            "conversation_id": created["id"], "title": "Analisis referensi",
        })
        self.assertEqual(updated["title"], "Analisis referensi")

    def test_job_and_artifact_operations_are_conversation_scoped(self):
        thread = dispatch("conversation.create", {"title": "Workspace-less"})
        job = dispatch("conversation.job.create", {
            "conversation_id": thread["id"], "type": "research", "title": "Riset sumber",
            "input": {"query": "climate adaptation"},
        })
        self.assertEqual(job["status"], "queued")
        running = dispatch("conversation.job.transition", {
            "conversation_id": thread["id"], "job_id": job["id"], "status": "running",
            "checkpoint": {"phase": "search"},
        })
        self.assertEqual(running["status"], "running")
        done = dispatch("conversation.job.transition", {
            "conversation_id": thread["id"], "job_id": job["id"], "status": "succeeded",
            "result": {"candidate_count": 3},
        })
        self.assertEqual(done["result"]["candidate_count"], 3)
        artifact = dispatch("conversation.artifact.create", {
            "conversation_id": thread["id"], "type": "concept", "title": "Concept A",
            "payload": {"hook": "A new angle"},
            "source_job_id": job["id"],
        })
        self.assertEqual(artifact["source_job_id"], job["id"])
        listed = dispatch("conversation.artifact.list", {"conversation_id": thread["id"]})
        self.assertEqual(listed["artifacts"][0]["id"], artifact["id"])

    def test_unknown_conversation_action_is_not_accepted_as_a_fallback(self):
        with self.assertRaises(Exception):
            dispatch("conversation.execute_shell", {})


if __name__ == "__main__":
    unittest.main()
