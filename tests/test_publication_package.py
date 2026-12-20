import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.assets import import_asset
from engine.content import create_content
from engine.projects import create_project
from engine.publication_package import prepare_manual_publication
from engine.workspace_accounts import create_workspace_account, link_account_to_project
from engine.workspace_assets import import_workspace_asset, link_asset_to_project
from engine.workspaces import WorkspaceError, create_workspace
from engine.bridge import dispatch


class ManualPublicationHandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces")})
        self.env.start()
        self.workspace = create_workspace("Publication Handoff")
        self.project = create_project(self.workspace["id"], "Launch Project")
        self.account = create_workspace_account(
            self.workspace["id"], "Instagram", "Brand Main", handle="@brand",
            profile_url="https://instagram.com/brand",
        )
        link_account_to_project(self.workspace["id"], self.project["id"], self.account["id"])

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_prepares_platform_variant_account_and_verified_project_media(self):
        source = self.base / "cover.png"
        source.write_bytes(b"image-binary-for-handoff")
        asset = import_asset(
            self.workspace["id"], self.project["id"], str(source),
            "Launch cover", asset_type="image",
        )
        content = create_content(
            self.workspace["id"], self.project["id"], "Launch announcement",
            content_type="social_post", body="Internal long-form content",
            media_asset_ids=[asset["id"]],
            platform_variants=[{
                "platform": "Instagram", "format": "Feed",
                "title": "Launch", "caption": "A new chapter starts.",
                "hashtags": "#launch #brand", "call_to_action": "Learn more",
                "alt_text": "Brand launch artwork",
            }],
        )
        package = prepare_manual_publication(
            self.workspace["id"], self.project["id"], content["id"],
            platform="instagram", account_id=self.account["id"], format="feed",
        )
        self.assertEqual(package["kind"], "manual_publication_handoff")
        self.assertEqual(package["account"]["handle"], "@brand")
        self.assertEqual(package["copy"]["caption"], "A new chapter starts.")
        self.assertEqual(package["media"][0]["id"], asset["id"])
        self.assertTrue(package["media"][0]["file_verified"])
        self.assertIn("/v1/media/download?", package["media"][0]["download_path"])
        self.assertNotIn("stored_path", package["media"][0])
        self.assertFalse(package["delivery"]["upload_performed"])
        self.assertTrue(package["delivery"]["user_approval_required"])

    def test_rejects_unlinked_or_wrong_platform_account(self):
        other = create_workspace_account(self.workspace["id"], "TikTok", "Other")
        content = create_content(
            self.workspace["id"], self.project["id"], "Post", content_type="social_post",
        )
        with self.assertRaises(WorkspaceError):
            prepare_manual_publication(
                self.workspace["id"], self.project["id"], content["id"],
                platform="Instagram", account_id=other["id"],
            )
        with self.assertRaises(WorkspaceError):
            prepare_manual_publication(
                self.workspace["id"], self.project["id"], content["id"],
                platform="TikTok", account_id=self.account["id"],
            )

    def test_requires_explicit_format_when_platform_has_multiple_variants(self):
        content = create_content(
            self.workspace["id"], self.project["id"], "Multi-format",
            content_type="social_post",
            platform_variants=[
                {"platform": "Instagram", "format": "Feed", "caption": "Feed copy"},
                {"platform": "Instagram", "format": "Story", "caption": "Story copy"},
            ],
        )
        with self.assertRaisesRegex(WorkspaceError, "format harus dipilih"):
            prepare_manual_publication(
                self.workspace["id"], self.project["id"], content["id"],
                platform="Instagram", account_id=self.account["id"],
            )

    def test_requires_matching_platform_variant_when_variants_exist(self):
        content = create_content(
            self.workspace["id"], self.project["id"], "TikTok only",
            content_type="social_post",
            platform_variants=[{"platform": "TikTok", "format": "Short", "caption": "TikTok copy"}],
        )
        with self.assertRaisesRegex(WorkspaceError, "belum memiliki variant"):
            prepare_manual_publication(
                self.workspace["id"], self.project["id"], content["id"],
                platform="Instagram", account_id=self.account["id"],
            )

    def test_workspace_media_provenance_is_preserved(self):
        source = self.base / "shared.png"
        source.write_bytes(b"shared-image-binary")
        asset = import_workspace_asset(
            self.workspace["id"], str(source), "Shared cover", asset_type="image",
        )
        link_asset_to_project(self.workspace["id"], self.project["id"], asset["id"])
        content = create_content(
            self.workspace["id"], self.project["id"], "Shared media post",
            content_type="social_post", media_asset_ids=[asset["id"]],
            platform_variants=[{"platform": "Instagram", "format": "Feed", "caption": "Shared copy"}],
        )
        package = prepare_manual_publication(
            self.workspace["id"], self.project["id"], content["id"],
            platform="Instagram", account_id=self.account["id"], format="Feed",
        )
        self.assertEqual(package["media"][0]["source_scope"], "workspace_library")
        self.assertTrue(package["media"][0]["file_verified"])

    def test_bridge_exposes_read_only_manual_prepare_action(self):
        content = create_content(
            self.workspace["id"], self.project["id"], "Bridge post",
            content_type="social_post",
            platform_variants=[{"platform": "Instagram", "format": "Feed", "caption": "Bridge copy"}],
        )
        result = dispatch("publication.prepare", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": content["id"], "platform": "Instagram",
            "account_id": self.account["id"], "format": "Feed",
        })
        self.assertEqual(result["copy"]["caption"], "Bridge copy")
        self.assertFalse(result["delivery"]["schedule_created"])
        self.assertEqual(content["publications"], [])

    def test_manual_handoff_warns_when_content_is_not_approved(self):
        item = create_content(
            self.workspace["id"], self.project["id"], "Draft content",
            content_type="social_post", body="Draft copy", status="draft",
        )
        handoff = prepare_manual_publication(
            self.workspace["id"], self.project["id"], item["id"], platform="Instagram",
        )
        self.assertIn("content_not_approved", handoff["warnings"])
        self.assertTrue(handoff["delivery"]["user_approval_required"])
        self.assertFalse(handoff["delivery"]["upload_performed"])

if __name__ == "__main__":
    unittest.main()
