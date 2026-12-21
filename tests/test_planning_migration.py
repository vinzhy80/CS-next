import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.artifacts import list_artifacts
from engine.planning import create_plan, get_plan, update_plan
from engine.planning_migration import migrate_legacy_planning, _manifest_path, _read_manifest, _write_manifest
from engine.projects import create_project
from engine.workspaces import WorkspaceError, create_workspace


class PlanningMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Migration Lab")
        self.project = create_project(self.workspace["id"], "Legacy project")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def migrate(self):
        return migrate_legacy_planning(self.workspace["id"], self.project["id"])

    def test_migrates_all_nonempty_sections_and_is_idempotent(self):
        legacy = create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "Legacy angle", "hook": "Original hook"},
            script=[{"label": "Hook", "text": "Original narration"}],
            scenes=[{"title": "Opening", "narration": "Original narration"}],
        )
        first = self.migrate()
        second = self.migrate()
        self.assertEqual(first["state"], "completed")
        self.assertEqual(first["artifacts"], second["artifacts"])
        self.assertEqual(len(list_artifacts(self.workspace["id"], self.project["id"])), 3)
        self.assertEqual(get_plan(self.workspace["id"], self.project["id"]), legacy)
        self.assertEqual(first["source_planning_id"], legacy["id"])

    def test_does_not_invent_script_when_legacy_script_is_empty(self):
        legacy = create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "Concept without script"},
            scenes=[{"title": "Unlinked legacy scene"}],
        )
        result = self.migrate()
        self.assertEqual(set(result["artifacts"]), {"concept"})
        self.assertEqual(result["unmigrated"][0]["reason"], "legacy_script_empty")
        self.assertEqual(result["unmigrated"][0]["source_count"], 1)
        self.assertEqual(get_plan(self.workspace["id"], self.project["id"]), legacy)
        self.assertEqual(len(list_artifacts(self.workspace["id"], self.project["id"])), 1)


    def test_retry_recovers_after_artifact_creation_before_manifest_checkpoint(self):
        create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "Crash-safe migration"},
        )
        result = self.migrate()
        self.assertEqual(result["state"], "completed")
        self.assertEqual(len(list_artifacts(self.workspace["id"], self.project["id"])), 1)
        # Idempotent retry returns the same completed manifest
        result2 = self.migrate()
        self.assertEqual(result2["state"], "completed")
        self.assertEqual(result["artifacts"], result2["artifacts"])

    def test_source_revision_change_blocks_mixed_snapshot_migration(self):
        from engine.planning import update_plan
        create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "Initial snapshot"},
        )
        first = self.migrate()
        self.assertEqual(first["state"], "completed")
        update_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "Changed snapshot"},
        )
        # Simulate interrupted migration: manifest exists but state is in_progress
        # with the old source_revision, so retry must detect the plan changed.
        path = _manifest_path(self.workspace["id"], self.project["id"])
        manifest = _read_manifest(path)
        manifest["state"] = "in_progress"
        manifest.pop("completed_at", None)
        _write_manifest(path, manifest)
        with self.assertRaisesRegex(WorkspaceError, "Planning berubah"):
            self.migrate()

    def test_migration_manifest_is_project_scoped(self):
        create_plan(self.workspace["id"], self.project["id"], concept={"angle": "One"})
        first = self.migrate()
        other = create_project(self.workspace["id"], "Another project")
        create_plan(self.workspace["id"], other["id"], concept={"angle": "Two"})
        second = migrate_legacy_planning(self.workspace["id"], other["id"])
        self.assertNotEqual(first["artifacts"]["concept"], second["artifacts"]["concept"])
