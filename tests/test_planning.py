import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.projects import create_project
from engine.references import create_reference
from engine.workspace_library import create_workspace_reference, link_reference_to_project
from engine.research import create_research_item
from engine.planning import (
    _path, create_plan, get_plan, get_plan_revision, list_plan_revisions,
    restore_plan_revision, update_plan,
)
from engine.workspaces import WorkspaceError, create_workspace


class PlanningPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Planning Lab")
        self.project = create_project(self.workspace["id"], "Launch Video")
        self.reference = create_reference(self.workspace["id"], self.project["id"], "Source")
        self.research = create_research_item(
            self.workspace["id"], self.project["id"], "Verified claim",
            reference_ids=[self.reference["id"]], verdict="supported",
        )

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_create_and_read_full_plan(self):
        plan = create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "A surprising origin story", "hook": "It started as a failure", "duration_seconds": 45},
            script=[{"label": "Hook", "text": "It started as a failure."}],
            scenes=[{
                "title": "Opening", "narration": "It started as a failure.",
                "visual_direction": "Fast archival montage", "duration_seconds": 5,
                "reference_ids": [self.reference["id"]], "research_ids": [self.research["id"]],
            }],
        )
        loaded = get_plan(self.workspace["id"], self.project["id"])
        self.assertEqual(loaded["concept"]["angle"], "A surprising origin story")
        self.assertEqual(loaded["script"][0]["label"], "Hook")
        self.assertEqual(loaded["scenes"][0]["research_ids"], [self.research["id"]])
        self.assertEqual(plan["project_id"], self.project["id"])

    def test_validate_plan_reports_duration_missing_direction_and_unverified_claim(self):
        plan = create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "A clear angle", "duration_seconds": 20},
            script=[{"label": "Hook", "text": "A useful opening."}],
            scenes=[{"title": "Opening", "duration_seconds": 45, "research_ids": [self.research["id"]]}],
        )
        from engine.planning import validate_plan
        report = validate_plan(self.workspace["id"], self.project["id"])
        codes = {item["code"] for item in report["findings"]}
        self.assertEqual(report["plan_id"], plan["id"])
        self.assertEqual(report["scene_duration_seconds"], 45)
        self.assertEqual(report["status"], "needs_review")
        self.assertIn("duration.mismatch", codes)
        self.assertIn("scene.no_direction", codes)
        self.assertIn("research.not_verified", codes)

    def test_validate_plan_flags_exact_repeated_scene_beats(self):
        create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "A clear angle"},
            scenes=[
                {"title": "Opening", "duration_seconds": 5, "narration": "Same line", "visual_direction": "Same shot"},
                {"title": "Opening", "duration_seconds": 5, "narration": "Same line", "visual_direction": "Same shot"},
            ],
        )
        from engine.planning import validate_plan
        report = validate_plan(self.workspace["id"], self.project["id"])
        self.assertIn("scene.repeated_beat", {item["code"] for item in report["findings"]})

    def test_create_plan_only_once(self):
        create_plan(self.workspace["id"], self.project["id"], concept={"angle": "Angle"})
        with self.assertRaises(WorkspaceError):
            create_plan(self.workspace["id"], self.project["id"], concept={"angle": "Second angle"})

    def test_updates_preserve_revision_snapshots(self):
        create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "Original angle"},
            script=[{"label": "Hook", "text": "Original hook"}],
        )
        updated = update_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "Revised angle"},
        )
        self.assertEqual(updated["revision"], 2)
        self.assertEqual(get_plan_revision(self.workspace["id"], self.project["id"], 1)["concept"]["angle"], "Original angle")
        self.assertEqual(get_plan(self.workspace["id"], self.project["id"])["script"][0]["text"], "Original hook")
        self.assertEqual([item["revision"] for item in list_plan_revisions(self.workspace["id"], self.project["id"])], [2, 1])

    def test_restore_creates_new_revision_without_erasing_history(self):
        create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "First"},
        )
        update_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "Second"},
        )
        restored = restore_plan_revision(self.workspace["id"], self.project["id"], 1)
        self.assertEqual(restored["revision"], 3)
        self.assertEqual(restored["concept"]["angle"], "First")
        self.assertEqual(get_plan_revision(self.workspace["id"], self.project["id"], 2)["concept"]["angle"], "Second")

    def test_revision_history_is_bounded(self):
        create_plan(self.workspace["id"], self.project["id"], concept={"angle": "Version 1"})
        for number in range(2, 54):
            update_plan(self.workspace["id"], self.project["id"], concept={"angle": f"Version {number}"})
        revisions = list_plan_revisions(self.workspace["id"], self.project["id"])
        self.assertEqual(len(revisions), 51)
        with self.assertRaises(WorkspaceError):
            get_plan_revision(self.workspace["id"], self.project["id"], 1)

    def test_legacy_plan_is_migrated_on_read(self):
        create_plan(self.workspace["id"], self.project["id"], concept={"angle": "Legacy"})
        path = _path(self.workspace["id"], self.project["id"])
        record = json.loads(path.read_text(encoding="utf-8"))
        record.pop("id")
        record.pop("revision")
        record.pop("history")
        path.write_text(json.dumps(record), encoding="utf-8")
        migrated = get_plan(self.workspace["id"], self.project["id"])
        self.assertTrue(migrated["id"])
        self.assertEqual(migrated["revision"], 1)
        self.assertEqual(migrated["history"], [])
        self.assertEqual(get_plan_revision(self.workspace["id"], self.project["id"], 1)["concept"]["angle"], "Legacy")

    def test_update_only_supplied_sections(self):
        create_plan(self.workspace["id"], self.project["id"], concept={"angle": "First"})
        updated = update_plan(
            self.workspace["id"], self.project["id"],
            script=[{"text": "A complete line."}],
        )
        self.assertEqual(updated["concept"]["angle"], "First")
        self.assertEqual(updated["script"][0]["text"], "A complete line.")

    def test_scene_cannot_link_reference_from_another_project(self):
        other = create_project(self.workspace["id"], "Other video")
        foreign = create_reference(self.workspace["id"], other["id"], "Foreign source")
        with self.assertRaises(WorkspaceError):
            create_plan(
                self.workspace["id"], self.project["id"], concept={"angle": "Angle"},
                scenes=[{"title": "Scene", "reference_ids": [foreign["id"]]}],
            )

    def test_scene_cannot_link_research_from_another_project(self):
        other = create_project(self.workspace["id"], "Other video")
        foreign = create_research_item(self.workspace["id"], other["id"], "Other claim")
        with self.assertRaises(WorkspaceError):
            create_plan(
                self.workspace["id"], self.project["id"], concept={"angle": "Angle"},
                scenes=[{"title": "Scene", "research_ids": [foreign["id"]]}],
            )

    def test_accepts_custom_concept_fields(self):
        plan = create_plan(
            self.workspace["id"], self.project["id"],
            concept={
                "angle": "Angle",
                "niche": "Urban history",
                "visual_style": {"palette": "monochrome", "references": ["film noir"]},
                "story_flow": ["cold_open", "context", "reveal", "payoff"],
                "custom_fields": {"creator_rule": "Avoid generic hooks"},
            },
        )
        self.assertEqual(plan["concept"]["custom_fields"]["niche"], "Urban history")
        self.assertEqual(plan["concept"]["custom_fields"]["visual_style"]["palette"], "monochrome")
        self.assertEqual(plan["concept"]["custom_fields"]["story_flow"][-1], "payoff")
        self.assertEqual(plan["concept"]["custom_fields"]["creator_rule"], "Avoid generic hooks")

    def test_rejects_invalid_duration_and_empty_script(self):
        with self.assertRaises(WorkspaceError):
            create_plan(self.workspace["id"], self.project["id"], concept={"angle": "Angle", "duration_seconds": True})
        with self.assertRaises(WorkspaceError):
            create_plan(self.workspace["id"], self.project["id"], concept={"angle": "Angle"}, script=[{"text": " "}])

    def test_update_requires_a_change(self):
        create_plan(self.workspace["id"], self.project["id"], concept={"angle": "Angle"})
        with self.assertRaises(WorkspaceError):
            update_plan(self.workspace["id"], self.project["id"])

    def test_planning_is_project_scoped(self):
        create_plan(self.workspace["id"], self.project["id"], concept={"angle": "Angle"})
        other = create_project(self.workspace["id"], "Other")
        with self.assertRaises(WorkspaceError):
            get_plan(self.workspace["id"], other["id"])

    def test_scene_accepts_reference_from_linked_workspace_library(self):
        shared = create_workspace_reference(
            self.workspace["id"], "Shared visual reference",
            source_url="https://example.org/visual",
        )
        link_reference_to_project(self.workspace["id"], self.project["id"], shared["id"])
        plan = create_plan(
            self.workspace["id"], self.project["id"], concept={"angle": "Angle"},
            scenes=[{"title": "Visual scene", "reference_ids": [shared["id"]]}],
        )
        self.assertEqual(plan["scenes"][0]["reference_ids"], [shared["id"]])

if __name__ == "__main__":
    unittest.main()
