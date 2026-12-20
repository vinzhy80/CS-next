import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.content import add_publication, create_content
from engine.jobs import create_job, transition_job, complete_job_with_outputs
from engine.assets import import_asset
from engine.bridge import dispatch
from engine.gallery import list_gallery_items
from engine.projects import create_project
from engine.workspace_assets import import_workspace_asset, link_asset_to_project
from engine.workspaces import WorkspaceError, create_workspace


class WorkspaceGalleryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces")})
        self.env.start()
        self.workspace = create_workspace("Gallery")
        self.project_a = create_project(self.workspace["id"], "Campaign Alpha")
        self.project_b = create_project(self.workspace["id"], "Campaign Beta")
        self.source = self.base / "cover.png"
        self.source.write_bytes(b"gallery-image")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_gallery_indexes_content_and_linked_media_without_copying(self):
        content = create_content(
            self.workspace["id"], self.project_a["id"], "Launch caption",
            content_type="social_post", body="Caption body",
        )
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Launch cover", asset_type="image"
        )
        link_asset_to_project(self.workspace["id"], self.project_a["id"], asset["id"])

        items = list_gallery_items(self.workspace["id"])
        self.assertEqual({item["resource_id"] for item in items}, {content["id"], asset["id"]})
        self.assertEqual({item["resource_type"] for item in items}, {"content", "media"})
        media = next(item for item in items if item["resource_type"] == "media")
        self.assertEqual(media["project_id"], self.project_a["id"])
        self.assertEqual(media["source_scope"], "workspace_library")
        self.assertNotIn("body", next(item for item in items if item["resource_type"] == "content"))

    def test_gallery_filters_by_project_type_and_search(self):
        create_content(
            self.workspace["id"], self.project_a["id"], "Alpha teaser",
            content_type="video",
        )
        create_content(
            self.workspace["id"], self.project_b["id"], "Beta article",
            content_type="article",
        )
        alpha = list_gallery_items(
            self.workspace["id"], project_id=self.project_a["id"],
            item_type="content", search="alpha",
        )
        self.assertEqual([item["title"] for item in alpha], ["Alpha teaser"])
        self.assertEqual(
            list_gallery_items(self.workspace["id"], item_type="media"), []
        )

    def test_gallery_rejects_unknown_project_and_invalid_type(self):
        with self.assertRaises(WorkspaceError):
            list_gallery_items(self.workspace["id"], project_id="missing")
        with self.assertRaises(WorkspaceError):
            list_gallery_items(self.workspace["id"], item_type="other")


    def test_gallery_exposes_publication_state_and_variant_completeness_without_content_body(self):
        content = create_content(
            self.workspace["id"], self.project_a["id"], "Launch reel",
            content_type="short_video", body="Private full narration body",
            platform_variants=[
                {"platform": "Instagram", "format": "Reel", "caption": "Approved caption", "hashtags": "#launch"}
            ],
        )
        publication = add_publication(
            self.workspace["id"], self.project_a["id"], content["id"],
            platform="Instagram", account_label="@brand", status="scheduled",
            scheduled_at="2026-12-21T10:00:00+07:00",
        )
        items = list_gallery_items(self.workspace["id"], item_type="content")
        card = next(item for item in items if item["resource_id"] == content["id"])
        self.assertEqual(card["publications"][0]["id"], publication["id"])
        self.assertEqual(card["publications"][0]["account_label"], "@brand")
        self.assertEqual(card["publications"][0]["status"], "scheduled")
        self.assertTrue(card["platform_variants"][0]["has_caption"])
        self.assertTrue(card["platform_variants"][0]["has_hashtags"])
        self.assertNotIn("body", card)
        self.assertNotIn("Approved caption", str(card))
        self.assertNotIn("Private full narration body", str(card))
        self.assertEqual(
            [item["resource_id"] for item in list_gallery_items(
                self.workspace["id"], publication_status="scheduled"
            )],
            [content["id"]],
        )
        self.assertEqual(
            list_gallery_items(self.workspace["id"], publication_status="published"),
            [],
        )
        self.assertEqual(
            list_gallery_items(self.workspace["id"], item_type="media", publication_status="scheduled"),
            [],
        )

    def test_gallery_search_can_find_platform_and_account(self):
        content = create_content(
            self.workspace["id"], self.project_a["id"], "Campaign output",
            content_type="social_post",
        )
        add_publication(
            self.workspace["id"], self.project_a["id"], content["id"],
            platform="TikTok", account_label="@creator",
        )
        found = list_gallery_items(self.workspace["id"], search="@creator")
        self.assertEqual([item["resource_id"] for item in found], [content["id"]])


    def test_bridge_gallery_defaults_to_workspace_scope_and_accepts_project_filter(self):
        alpha = create_content(
            self.workspace["id"], self.project_a["id"], "Alpha deliverable",
            content_type="video",
        )
        beta = create_content(
            self.workspace["id"], self.project_b["id"], "Beta deliverable",
            content_type="article",
        )
        workspace_result = dispatch("gallery.list", {
            "workspace_id": self.workspace["id"], "item_type": "content",
        })
        self.assertEqual(
            {item["resource_id"] for item in workspace_result["items"]},
            {alpha["id"], beta["id"]},
        )
        project_result = dispatch("gallery.list", {
            "workspace_id": self.workspace["id"], "project_id": self.project_a["id"],
            "item_type": "content",
        })
        self.assertEqual(
            [item["resource_id"] for item in project_result["items"]],
            [alpha["id"]],
        )

    def test_gallery_media_shows_verified_job_provenance(self):
        source = self.base / "produced.mp4"
        source.write_bytes(b"actual-produced-media")
        asset = import_asset(
            self.workspace["id"], self.project_a["id"], str(source),
            "Produced clip", asset_type="video",
        )
        job = create_job(
            self.workspace["id"], self.project_a["id"], "editing",
            title="Assemble final clip",
        )
        transition_job(self.workspace["id"], self.project_a["id"], job["id"], "running")
        complete_job_with_outputs(
            self.workspace["id"], self.project_a["id"], job["id"], [asset["id"]],
        )
        media = next(item for item in list_gallery_items(self.workspace["id"], item_type="media")
                     if item["resource_id"] == asset["id"])
        self.assertEqual(media["production_jobs"][0]["job_id"], job["id"])
        self.assertEqual(media["production_jobs"][0]["job_status"], "succeeded")
        self.assertEqual(media["production_jobs"][0]["job_title"], "Assemble final clip")

if __name__ == "__main__":
    unittest.main()
