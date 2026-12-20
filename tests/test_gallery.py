import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.content import create_content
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


if __name__ == "__main__":
    unittest.main()
