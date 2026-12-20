import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.projects import create_project, get_project, list_projects, update_project, patch_project_creative_overrides
from engine.workspaces import WorkspaceError, create_workspace


class ProjectPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Studio Test")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_create_and_get_project(self):
        created = create_project(self.workspace["id"], "Video Pertama", "Cerita tentang sains")
        loaded = get_project(self.workspace["id"], created["id"])
        self.assertEqual(loaded["title"], "Video Pertama")
        self.assertEqual(loaded["brief"], "Cerita tentang sains")
        self.assertEqual(loaded["status"], "draft")
        self.assertEqual(loaded["workspace_id"], self.workspace["id"])

    def test_projects_are_isolated_by_workspace(self):
        other = create_workspace("Studio Lain")
        first = create_project(self.workspace["id"], "Project A")
        second = create_project(other["id"], "Project A")
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual([p["id"] for p in list_projects(self.workspace["id"])], [first["id"]])

    def test_list_empty_workspace(self):
        self.assertEqual(list_projects(self.workspace["id"]), [])

    def test_duplicate_titles_rejected_case_insensitively(self):
        create_project(self.workspace["id"], "Campaign Alpha")
        with self.assertRaisesRegex(WorkspaceError, "sudah digunakan"):
            create_project(self.workspace["id"], "campaign alpha")

    def test_update_fields_and_status(self):
        project = create_project(self.workspace["id"], "Draft")
        updated = update_project(
            self.workspace["id"], project["id"],
            title="Final Brief", brief="Target creator", status="research",
        )
        loaded = get_project(self.workspace["id"], project["id"])
        self.assertEqual(loaded["title"], "Final Brief")
        self.assertEqual(loaded["brief"], "Target creator")
        self.assertEqual(loaded["status"], "research")
        self.assertEqual(updated["id"], project["id"])

    def test_project_creative_overrides_are_scoped_and_persisted(self):
        project = create_project(
            self.workspace["id"], "Override",
            creative_overrides={"voice": "direct", "format": "vertical"},
        )
        other = create_project(self.workspace["id"], "No override")
        updated = update_project(
            self.workspace["id"], project["id"],
            creative_overrides={"voice": "calm", "custom_rule": ["a", "b"]},
        )
        self.assertEqual(updated["creative_overrides"]["voice"], "calm")
        self.assertEqual(get_project(self.workspace["id"], project["id"])["creative_overrides"]["custom_rule"], ["a", "b"])
        self.assertEqual(get_project(self.workspace["id"], other["id"]).get("creative_overrides", {}), {})

    def test_project_creative_overrides_must_be_json_object(self):
        with self.assertRaises(WorkspaceError):
            create_project(self.workspace["id"], "Invalid overrides", creative_overrides=["not", "object"])

    def test_invalid_status_rejected(self):
        project = create_project(self.workspace["id"], "Draft")
        with self.assertRaisesRegex(WorkspaceError, "Status Project"):
            update_project(self.workspace["id"], project["id"], status="published")

    def test_invalid_title_and_brief_rejected(self):
        for title in ("", "   ", "x" * 121):
            with self.subTest(title=title):
                with self.assertRaises(WorkspaceError):
                    create_project(self.workspace["id"], title)
        with self.assertRaises(WorkspaceError):
            create_project(self.workspace["id"], "Valid", "x" * 8001)

    def test_project_cannot_be_read_through_another_workspace(self):
        other = create_workspace("Other Workspace")
        project = create_project(self.workspace["id"], "Private Project")
        with self.assertRaises(WorkspaceError):
            get_project(other["id"], project["id"])

    def test_rejects_project_directory_symlink(self):
        project_root = self.root / self.workspace["id"] / "projects"
        project_root.mkdir()
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        link_id = "00000000-0000-0000-0000-000000000001"
        (project_root / link_id).symlink_to(outside, target_is_directory=True)
        with self.assertRaises(WorkspaceError):
            get_project(self.workspace["id"], link_id)


    def test_patch_overrides_preserves_unknown_and_nested_fields(self):
        project = create_project(self.workspace["id"], "Patch Overrides", creative_overrides={
            "voice": "direct", "format": "vertical",
            "rules": {"sources": True, "tone": "calm"},
            "custom_vendor_field": {"preserve": "yes"},
        })
        updated = patch_project_creative_overrides(
            self.workspace["id"], project["id"],
            {"rules": {"tone": "neutral"}, "new_field": 7},
        )
        self.assertEqual(updated["creative_overrides"], {
            "voice": "direct", "format": "vertical",
            "rules": {"sources": True, "tone": "neutral"},
            "custom_vendor_field": {"preserve": "yes"}, "new_field": 7,
        })
        removed = patch_project_creative_overrides(
            self.workspace["id"], project["id"], {"rules": {"sources": None}},
        )
        self.assertEqual(removed["creative_overrides"]["rules"], {"tone": "neutral"})

    def test_patch_overrides_rejects_non_object_and_preserves_data(self):
        project = create_project(self.workspace["id"], "Invalid Override Patch", creative_overrides={"keep": True})
        with self.assertRaises(WorkspaceError):
            patch_project_creative_overrides(self.workspace["id"], project["id"], "bad")
        with self.assertRaises(WorkspaceError):
            patch_project_creative_overrides(
                self.workspace["id"], project["id"], {"invalid_number": float("nan")}
            )
        self.assertEqual(
            get_project(self.workspace["id"], project["id"])["creative_overrides"],
            {"keep": True},
        )

    def test_create_rejects_non_finite_project_overrides(self):
        with self.assertRaises(WorkspaceError):
            create_project(self.workspace["id"], "NaN overrides", creative_overrides={"score": float("nan")})
        with self.assertRaises(WorkspaceError):
            create_project(self.workspace["id"], "Infinite overrides", creative_overrides={"score": float("inf")})

if __name__ == "__main__":
    unittest.main()
