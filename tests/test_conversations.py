import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.conversations import (
    append_message, create_conversation, get_conversation,
    list_conversations, update_conversation,
)
from engine.workspaces import WorkspaceError


class ConversationPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "private" / "conversations"
        self.env = patch.dict(os.environ, {"CSNEXT_CONVERSATIONS_DIR": str(self.root)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_create_conversation_without_workspace_or_project(self):
        created = create_conversation()
        self.assertEqual(created["title"], "Percakapan baru")
        self.assertIsNone(created["workspace_id"])
        self.assertIsNone(created["legacy_project_id"])
        self.assertEqual(created["messages"], [])
        self.assertEqual(get_conversation(created["id"])["id"], created["id"])

    def test_user_message_sets_initial_title_and_persists(self):
        thread = create_conversation()
        message = append_message(thread["id"], {"role": "user", "content": "Buat konsep kampanye"})
        reopened = get_conversation(thread["id"])
        self.assertEqual(reopened["title"], "Buat konsep kampanye")
        self.assertEqual(reopened["messages"][0]["id"], message["id"])
        self.assertEqual(reopened["messages"][0]["role"], "user")

    def test_messages_support_tool_events_and_bounded_attachment_metadata(self):
        thread = create_conversation("Riset")
        append_message(thread["id"], {
            "role": "user", "content": "Analisis referensi ini",
            "attachments": [{
                "name": "brief.pdf", "mime_type": "application/pdf",
                "size_bytes": 2048, "sha256": "a" * 64,
                "source_uri": "content://provider/document/1",
            }],
        })
        append_message(thread["id"], {
            "role": "tool", "content": "Sumber ditemukan",
            "metadata": {"tool_name": "research.search", "status": "completed"},
        })
        data = get_conversation(thread["id"])
        self.assertEqual(data["messages"][0]["attachments"][0]["name"], "brief.pdf")
        self.assertEqual(data["messages"][1]["metadata"]["status"], "completed")

    def test_list_returns_previews_without_full_message_metadata(self):
        thread = create_conversation()
        append_message(thread["id"], {"role": "user", "content": "Tolong riset topik ini"})
        rows = list_conversations()
        self.assertEqual(rows[0]["id"], thread["id"])
        self.assertEqual(rows[0]["message_count"], 1)
        self.assertEqual(rows[0]["last_message"]["content"], "Tolong riset topik ini")
        self.assertNotIn("messages", rows[0])

    def test_archive_prevents_new_messages(self):
        thread = create_conversation("Arsip")
        update_conversation(thread["id"], status="archived")
        with self.assertRaisesRegex(WorkspaceError, "diarsipkan"):
            append_message(thread["id"], {"role": "user", "content": "Lanjut"})

    def test_rejects_invalid_message_and_attachment(self):
        thread = create_conversation()
        invalid = [
            {"role": "developer", "content": "x"},
            {"role": ["user"], "content": "x"},
            {"role": "user", "content": ""},
            {"role": "user", "content": "x", "attachments": [{"name": "../escape"}]},
            {"role": "user", "content": "x", "attachments": [{"name": "folder/file.pdf"}]},
            {"role": "user", "content": "x", "attachments": [{"name": "folder\\file.pdf"}]},
            {"role": "user", "content": "x", "attachments": [{"name": "C:\\private\\file.pdf"}]},
            {"role": "user", "content": "x", "attachments": [{"name": ".."}]},
            {"role": "user", "content": "x", "attachments": [{"name": "image.png", "sha256": 123}]},
            {"role": "user", "content": "x", "metadata": ["not", "object"]},
        ]
        for message in invalid:
            with self.subTest(message=message):
                with self.assertRaises(WorkspaceError):
                    append_message(thread["id"], message)
        self.assertEqual(get_conversation(thread["id"])["messages"], [])

    def test_rejects_invalid_ids_and_symlink_directories(self):
        with self.assertRaises(WorkspaceError):
            get_conversation("../../outside")
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        self.root.mkdir(parents=True)
        link = self.root / "00000000-0000-0000-0000-000000000001"
        link.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(WorkspaceError):
            get_conversation(link.name)

    def test_update_title_and_limit_validation(self):
        thread = create_conversation()
        renamed = update_conversation(thread["id"], title="Ide video")
        self.assertEqual(renamed["title"], "Ide video")
        with self.assertRaises(WorkspaceError):
            list_conversations(limit=0)
        with self.assertRaises(WorkspaceError):
            update_conversation(thread["id"], status="deleted")


if __name__ == "__main__":
    unittest.main()
