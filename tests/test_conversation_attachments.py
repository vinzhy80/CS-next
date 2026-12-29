import hashlib
import os
import tempfile
import threading
import unittest
import json
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from pathlib import Path
from unittest.mock import patch

from engine.conversation_attachments import import_conversation_attachment, read_attachment_text
from engine.conversations import append_message, create_conversation, get_conversation
from engine.bridge import make_handler
from engine.workspaces import WorkspaceError


class ConversationAttachmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "conversations"
        self.env = patch.dict(os.environ, {"CSNEXT_CONVERSATIONS_DIR": str(self.root)})
        self.env.start()
        self.thread = create_conversation("Attachments")
        self.source = Path(self.temp.name) / "brief.txt"
        self.source.write_text("A factual claim needs traceable evidence.", encoding="utf-8")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_import_persists_file_hash_and_conversation_message_metadata(self):
        attachment = import_conversation_attachment(
            self.thread["id"], "brief.txt", "text/plain", str(self.source)
        )
        self.assertEqual(attachment["sha256"], hashlib.sha256(self.source.read_bytes()).hexdigest())
        self.assertEqual(read_attachment_text(self.thread["id"], attachment), "A factual claim needs traceable evidence.")
        append_message(self.thread["id"], {
            "role": "user", "content": "Analyze this brief", "attachments": [attachment],
        })
        saved = get_conversation(self.thread["id"])
        self.assertEqual(saved["messages"][0]["attachments"][0]["asset_id"], attachment["asset_id"])

    def test_rejects_unsupported_extension_and_empty_file(self):
        with self.assertRaisesRegex(WorkspaceError, "belum didukung"):
            import_conversation_attachment(self.thread["id"], "payload.exe", "application/octet-stream", str(self.source))
        empty = Path(self.temp.name) / "empty.txt"
        empty.write_bytes(b"")
        with self.assertRaisesRegex(WorkspaceError, "Ukuran Attachment"):
            import_conversation_attachment(self.thread["id"], "empty.txt", "text/plain", str(empty))

    def test_rejects_symlink_upload_source(self):
        link = Path(self.temp.name) / "link.txt"
        link.symlink_to(self.source)
        with self.assertRaisesRegex(WorkspaceError, "file reguler"):
            import_conversation_attachment(self.thread["id"], "link.txt", "text/plain", str(link))

    def test_authenticated_bridge_upload_stores_conversation_attachment(self):
        token = "test-bridge-token-that-is-long-enough"
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(token))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            query = urlencode({
                "conversation_id": self.thread["id"],
                "filename": "brief.txt",
                "mime_type": "text/plain",
            })
            request = Request(
                f"http://127.0.0.1:{server.server_port}/v1/conversations/attachments?{query}",
                data=self.source.read_bytes(),
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream"},
                method="PUT",
            )
            with urlopen(request, timeout=5) as response:
                payload = json.loads(response.read().decode("utf-8"))
            attachment = payload["data"]["attachment"]
            self.assertEqual(attachment["name"], "brief.txt")
            self.assertEqual(read_attachment_text(self.thread["id"], attachment), self.source.read_text())
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)

    def test_archived_conversation_rejects_attachment(self):
        from engine.conversations import update_conversation
        update_conversation(self.thread["id"], status="archived")
        with self.assertRaisesRegex(WorkspaceError, "diarsipkan"):
            import_conversation_attachment(self.thread["id"], "brief.txt", "text/plain", str(self.source))


if __name__ == "__main__":
    unittest.main()
