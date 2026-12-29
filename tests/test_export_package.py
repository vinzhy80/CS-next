import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.assets import import_asset
from engine.bridge import dispatch
from engine.content import create_content
from engine.export_package import create_text_export, list_exports, open_export_file, verify_text_export
from engine.projects import create_project
from engine.workspaces import WorkspaceError, create_workspace


class TextExportPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces")})
        self.env.start()
        self.workspace = create_workspace("Export Studio")
        self.project = create_project(self.workspace["id"], "Export Project")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_creates_openable_markdown_and_checksum_manifest(self):
        source = self.base / "source.txt"
        source.write_text("verified source media", encoding="utf-8")
        asset = import_asset(
            self.workspace["id"],
            self.project["id"],
            str(source),
            "Source document",
            asset_type="document",
        )
        content = create_content(
            self.workspace["id"],
            self.project["id"],
            "Approved launch",
            content_type="article",
            body="This is the approved copy.",
            status="approved",
            media_asset_ids=[asset["id"]],
        )

        export = create_text_export(
            self.workspace["id"],
            self.project["id"],
            content["id"],
        )

        export_dir = (
            self.base
            / "workspaces"
            / self.workspace["id"]
            / "projects"
            / self.project["id"]
            / "exports"
            / export["id"]
        )
        content_file = export_dir / "content.md"
        manifest_file = export_dir / "manifest.json"
        self.assertTrue(content_file.is_file())
        self.assertTrue(manifest_file.is_file())
        content_bytes = content_file.read_bytes()
        self.assertEqual(hashlib.sha256(content_bytes).hexdigest(), export["files"][0]["sha256"])
        self.assertIn(b"This is the approved copy.", content_bytes)
        self.assertIn(b"Source document", content_bytes)
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        self.assertEqual(manifest["kind"], "csnext_text_export")
        self.assertTrue(manifest["qc"]["content_approved"])
        self.assertTrue(manifest["qc"]["copy_present"])
        self.assertTrue(manifest["qc"]["media_checksums_verified"])
        self.assertFalse(manifest["delivery"]["remote_publish_performed"])

    def test_verifies_export_content_and_media_checksums(self):
        source = self.base / "qc.txt"
        source.write_text("qc media", encoding="utf-8")
        asset = import_asset(
            self.workspace["id"],
            self.project["id"],
            str(source),
            "QC source",
            asset_type="document",
        )
        content = create_content(
            self.workspace["id"],
            self.project["id"],
            "QC export",
            content_type="article",
            body="QC copy",
            status="approved",
            media_asset_ids=[asset["id"]],
        )
        export = create_text_export(
            self.workspace["id"],
            self.project["id"],
            content["id"],
        )
        verification = verify_text_export(
            self.workspace["id"],
            self.project["id"],
            export["id"],
        )
        self.assertTrue(verification["verified"])
        self.assertTrue(verification["content"]["verified"])
        self.assertEqual(verification["media_checksum_count"], 1)
        self.assertTrue(verification["media"][0]["verified"])

    def test_rejects_draft_content(self):
        content = create_content(
            self.workspace["id"],
            self.project["id"],
            "Draft article",
            content_type="article",
            body="Not approved.",
            status="draft",
        )
        with self.assertRaisesRegex(WorkspaceError, "approved"):
            create_text_export(
                self.workspace["id"],
                self.project["id"],
                content["id"],
            )

    def test_export_files_can_be_opened_for_authenticated_download(self):
        content = create_content(
            self.workspace["id"],
            self.project["id"],
            "Downloadable export",
            content_type="article",
            body="Readable export.",
            status="approved",
        )
        export = create_text_export(
            self.workspace["id"],
            self.project["id"],
            content["id"],
        )
        stream, size = open_export_file(
            self.workspace["id"],
            self.project["id"],
            export["id"],
            "content.md",
        )
        try:
            data = stream.read()
        finally:
            stream.close()
        self.assertGreater(size, 0)
        self.assertEqual(len(data), size)
        self.assertIn(b"Readable export.", data)

        with self.assertRaisesRegex(WorkspaceError, "tidak valid"):
            open_export_file(
                self.workspace["id"],
                self.project["id"],
                export["id"],
                "../manifest.json",
            )

    def test_bridge_exposes_text_export_action(self):
        content = create_content(
            self.workspace["id"],
            self.project["id"],
            "Bridge export",
            content_type="article",
            body="Bridge export copy.",
            status="approved",
        )
        result = dispatch("export.create", {
            "workspace_id": self.workspace["id"],
            "project_id": self.project["id"],
            "id": content["id"],
        })
        self.assertEqual(result["kind"], "csnext_text_export")
        self.assertTrue(result["delivery"]["user_approval_required"])


    def test_export_history_lists_persisted_manifest_and_checksum(self):
        content = create_content(
            self.workspace["id"], self.project["id"], "History item",
            content_type="article", body="Persisted output.", status="approved",
        )
        export = create_text_export(self.workspace["id"], self.project["id"], content["id"])
        history = list_exports(self.workspace["id"], self.project["id"])
        self.assertEqual(history["count"], 1)
        self.assertEqual(history["exports"][0]["id"], export["id"])
        self.assertEqual(history["exports"][0]["kind"], "csnext_text_export")
        self.assertEqual(history["exports"][0]["files"][0]["sha256"], export["files"][0]["sha256"])
        self.assertTrue(history["exports"][0]["verification_required"])

    def test_export_history_is_scoped_to_project_and_manifest_identity(self):
        other = create_project(self.workspace["id"], "Other export project")
        self.assertEqual(list_exports(self.workspace["id"], other["id"])["exports"], [])


if __name__ == "__main__":
    unittest.main()
