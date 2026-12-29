import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from engine.assets import import_asset
from engine.bridge import CAPABILITIES, dispatch
from engine.content import create_content
from engine.export_package import (
    create_handoff_export,
    open_export_file,
    verify_handoff_export,
)
from engine.projects import create_project
from engine.planning import create_plan
from engine.references import create_reference
from engine.research import create_research_item
from engine.workspace_accounts import create_workspace_account, link_account_to_project
from engine.workspaces import WorkspaceError, create_workspace


class HandoffExportPackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces")})
        self.env.start()
        self.workspace = create_workspace("Handoff Studio")
        self.project = create_project(self.workspace["id"], "Handoff Project")
        self.account = create_workspace_account(
            self.workspace["id"], "Instagram", "Brand Main", handle="@brand",
            profile_url="https://instagram.com/brand",
        )
        link_account_to_project(self.workspace["id"], self.project["id"], self.account["id"])

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def _approved_content_with_media(self, body_bytes=b"cover-binary-for-handoff"):
        source = self.base / "cover.png"
        source.write_bytes(body_bytes)
        asset = import_asset(
            self.workspace["id"], self.project["id"], str(source),
            "Launch cover", asset_type="image",
        )
        content = create_content(
            self.workspace["id"], self.project["id"], "Launch announcement",
            content_type="social_post", body="Internal long-form content",
            status="approved", media_asset_ids=[asset["id"]],
            platform_variants=[{
                "platform": "Instagram", "format": "Feed",
                "title": "Launch", "caption": "A new chapter starts.",
                "hashtags": "#launch #brand", "call_to_action": "Learn more",
                "alt_text": "Brand launch artwork",
            }],
        )
        return asset, content

    def _export_dir(self, export_id):
        return (
            self.base / "workspaces" / self.workspace["id"] / "projects"
            / self.project["id"] / "exports" / export_id
        )

    def test_creates_verified_handoff_package_with_copy_media_and_checksums(self):
        asset, content = self._approved_content_with_media()
        manifest = dispatch("publication.export_handoff", {
            "workspace_id": self.workspace["id"],
            "project_id": self.project["id"],
            "id": content["id"],
            "platform": "instagram",
            "account_id": self.account["id"],
            "format": "feed",
        })
        self.assertEqual(manifest["kind"], "csnext_publication_handoff_export")
        self.assertEqual(manifest["platform"], "instagram")
        self.assertEqual(manifest["format"], "Feed")
        self.assertEqual(manifest["account"]["handle"], "@brand")
        self.assertEqual(manifest["copy"]["caption"], "A new chapter starts.")
        self.assertEqual(manifest["warnings"], ["media_rights_unresolved"])
        self.assertTrue(manifest["qc"]["content_approved"])
        self.assertTrue(manifest["delivery"]["media_files_included"])
        self.assertFalse(manifest["delivery"]["upload_performed"])
        self.assertFalse(manifest["delivery"]["schedule_created"])
        self.assertTrue(manifest["delivery"]["user_approval_required"])
        expected_path = f"media/{asset['id']}.png"
        self.assertEqual(manifest["media"][0]["archive_path"], expected_path)
        self.assertEqual(manifest["media"][0]["rights_state"], "unknown")
        self.assertIn("rights_review", manifest["media"][0])
        self.assertIn("rights_accepted", manifest["media"][0])
        self.assertIn("source_url", manifest["media"][0])
        self.assertIn("creator", manifest["media"][0])

        archive = self._export_dir(manifest["id"]) / "handoff.zip"
        self.assertTrue(archive.is_file())
        with zipfile.ZipFile(archive, "r") as zf:
            names = set(zf.namelist())
            self.assertEqual(names, {"handoff.md", "handoff.json", expected_path})
            self.assertEqual(zf.read(expected_path), b"cover-binary-for-handoff")
            markdown = zf.read("handoff.md").decode("utf-8")
            self.assertIn("A new chapter starts.", markdown)
            self.assertIn(expected_path, markdown)
            self.assertIn("No upload or schedule was performed.", markdown)
            embedded = json.loads(zf.read("handoff.json").decode("utf-8"))
            self.assertEqual(embedded["kind"], "manual_publication_handoff")
            self.assertEqual(embedded["content_id"], content["id"])

        verification = dispatch("export.verify_handoff", {
            "workspace_id": self.workspace["id"],
            "project_id": self.project["id"],
            "id": manifest["id"],
        })
        self.assertTrue(verification["verified"])
        self.assertEqual(verification["media_checksum_count"], 1)
        self.assertEqual(verification["content_id"], content["id"])
        self.assertEqual(verification["platform"], "instagram")
        self.assertTrue(verification["archive"]["verified"])
        self.assertEqual(
            {item["name"] for item in verification["files"]},
            {"handoff.md", "handoff.json", expected_path},
        )

        for file_name in ("handoff.zip", "handoff.md", "handoff.json"):
            self.assertTrue((self._export_dir(manifest["id"]) / file_name).is_file())
        stream, size = open_export_file(
            self.workspace["id"], self.project["id"], manifest["id"], "handoff.zip",
        )
        try:
            data = stream.read()
        finally:
            stream.close()
        self.assertEqual(len(data), size)
        self.assertEqual(data, archive.read_bytes())

    def test_handoff_includes_plan_linked_research_and_immutable_source_provenance(self):
        reference = create_reference(
            self.workspace["id"], self.project["id"], "Research source",
            source_url="https://example.org/research-source", source_type="article",
        )
        claim = create_research_item(
            self.workspace["id"], self.project["id"], "A plan-linked claim",
            reference_ids=[reference["id"]], verdict="supported",
        )
        create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "A sourced angle"},
            scenes=[{
                "title": "Evidence scene", "duration_seconds": 5,
                "reference_ids": [reference["id"]],
                "research_ids": [claim["id"]],
            }],
        )
        _, content = self._approved_content_with_media()
        manifest = create_handoff_export(
            self.workspace["id"], self.project["id"], content["id"],
            platform="Instagram", account_id=self.account["id"], format="Feed",
        )
        provenance = manifest["source_provenance"]
        self.assertTrue(provenance["available"])
        self.assertEqual(provenance["plan_revision"], 1)
        self.assertEqual(provenance["research_claims"][0]["claim"], "A plan-linked claim")
        self.assertEqual(provenance["research_claims"][0]["verification_state"], "assessment_only")
        snapshot = provenance["reference_snapshots"][0]
        self.assertEqual(snapshot["source"]["title"], "Research source")
        self.assertEqual(len(snapshot["content_sha256"]), 64)
        verification = verify_handoff_export(
            self.workspace["id"], self.project["id"], manifest["id"],
        )
        self.assertTrue(verification["verified"])

    def test_rejects_draft_content_and_platform_without_variant(self):
        draft = create_content(
            self.workspace["id"], self.project["id"], "Draft post",
            content_type="social_post", body="Draft copy", status="draft",
        )
        with self.assertRaisesRegex(WorkspaceError, "approved"):
            create_handoff_export(
                self.workspace["id"], self.project["id"], draft["id"], platform="Instagram",
            )
        _, approved = self._approved_content_with_media()
        with self.assertRaisesRegex(WorkspaceError, "belum memiliki variant"):
            create_handoff_export(
                self.workspace["id"], self.project["id"], approved["id"], platform="TikTok",
            )

    def test_verify_detects_tampered_archive_and_changed_media(self):
        _, content = self._approved_content_with_media()
        first = create_handoff_export(
            self.workspace["id"], self.project["id"], content["id"],
            platform="Instagram", account_id=self.account["id"], format="Feed",
        )
        archive = self._export_dir(first["id"]) / "handoff.zip"
        archive.write_bytes(archive.read_bytes() + b"tampered")
        with self.assertRaisesRegex(WorkspaceError, "Checksum paket handoff"):
            verify_handoff_export(self.workspace["id"], self.project["id"], first["id"])

        second = create_handoff_export(
            self.workspace["id"], self.project["id"], content["id"],
            platform="Instagram", account_id=self.account["id"], format="Feed",
        )
        media_file = next(
            (self.base / "workspaces" / self.workspace["id"] / "projects"
             / self.project["id"] / "media" / "files").glob("*.png")
        )
        original = media_file.read_bytes()
        media_file.write_bytes(b"x" * len(original))
        with self.assertRaisesRegex(WorkspaceError, "Media Asset"):
            verify_handoff_export(self.workspace["id"], self.project["id"], second["id"])

    def test_bridge_exposes_handoff_package_capability(self):
        self.assertIn("publication.export_handoff", CAPABILITIES["domain_operations"])
        self.assertIn("export.verify_handoff", CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["handoff_package_export"])


if __name__ == "__main__":
    unittest.main()
