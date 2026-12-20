import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.artifacts import (
    create_artifact, get_artifact, get_artifact_version, list_artifact_versions,
    list_artifacts, restore_artifact_version, transition_artifact, update_artifact,
)
from engine.projects import create_project
from engine.workspaces import WorkspaceError, create_workspace


def _artifact_update_process(workspace_id, project_id, artifact_id, field, value, result_queue):
    try:
        update_artifact(workspace_id, project_id, artifact_id, **{field: value})
        result_queue.put(("ok", field))
    except Exception as exc:
        result_queue.put(("error", str(exc)))


def _select_concept_process(workspace_id, project_id, artifact_id, result_queue):
    try:
        transition_artifact(workspace_id, project_id, artifact_id, "selected")
        result_queue.put(("selected", artifact_id))
    except WorkspaceError as exc:
        result_queue.put(("rejected", str(exc)))


class CreativeArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Artifact Lab")
        self.project = create_project(self.workspace["id"], "Launch Film")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def create_concept(self, angle):
        return create_artifact(
            self.workspace["id"], self.project["id"], "concept", angle,
            {"angle": angle, "hook": "Unexpected opening"},
        )

    def create_script(self, concept):
        return create_artifact(
            self.workspace["id"], self.project["id"], "script", "Narration v1",
            [{"label": "Hook", "text": "A complete opening line."}],
            concept_id=concept["id"],
        )

    def test_concepts_are_independent_candidates_and_only_one_can_be_selected(self):
        first = self.create_concept("First angle")
        second = self.create_concept("Second angle")
        transition_artifact(self.workspace["id"], self.project["id"], first["id"], "selected")
        with self.assertRaises(WorkspaceError):
            transition_artifact(self.workspace["id"], self.project["id"], second["id"], "selected")
        transition_artifact(self.workspace["id"], self.project["id"], first["id"], "archived")
        selected = transition_artifact(self.workspace["id"], self.project["id"], second["id"], "selected")
        self.assertEqual(selected["status"], "selected")
        self.assertEqual(len(list_artifacts(self.workspace["id"], self.project["id"], artifact_type="concept")), 2)

    def test_concurrent_partial_updates_preserve_both_revisions(self):
        concept = self.create_concept("Concurrent concept")
        context = multiprocessing.get_context("spawn")
        queue = context.Queue()
        processes = [
            context.Process(target=_artifact_update_process, args=(
                self.workspace["id"], self.project["id"], concept["id"],
                "title", "Updated title", queue,
            )),
            context.Process(target=_artifact_update_process, args=(
                self.workspace["id"], self.project["id"], concept["id"],
                "data", {"angle": "Updated angle", "hook": "Updated hook"}, queue,
            )),
        ]
        for process in processes:
            process.start()
        for process in processes:
            process.join(15)
            self.assertEqual(process.exitcode, 0)
        results = [queue.get(timeout=2) for _ in processes]
        self.assertTrue(all(result[0] == "ok" for result in results), results)
        saved = get_artifact(self.workspace["id"], self.project["id"], concept["id"])
        self.assertEqual(saved["title"], "Updated title")
        self.assertEqual(saved["data"]["angle"], "Updated angle")
        self.assertEqual(saved["version"], 3)
        self.assertEqual(len(saved["history"]), 2)

    def test_concurrent_concept_selection_keeps_single_selected_invariant(self):
        first = self.create_concept("Candidate one")
        second = self.create_concept("Candidate two")
        context = multiprocessing.get_context("spawn")
        queue = context.Queue()
        processes = [
            context.Process(target=_select_concept_process, args=(
                self.workspace["id"], self.project["id"], first["id"], queue,
            )),
            context.Process(target=_select_concept_process, args=(
                self.workspace["id"], self.project["id"], second["id"], queue,
            )),
        ]
        for process in processes:
            process.start()
        for process in processes:
            process.join(15)
            self.assertEqual(process.exitcode, 0)
        results = [queue.get(timeout=2) for _ in processes]
        self.assertEqual(sum(result[0] == "selected" for result in results), 1, results)
        selected = list_artifacts(
            self.workspace["id"], self.project["id"],
            artifact_type="concept", status="selected",
        )
        self.assertEqual(len(selected), 1)

    def test_script_and_scene_plan_have_explicit_lineage(self):
        concept = self.create_concept("Evidence-led angle")
        script = self.create_script(concept)
        scenes = create_artifact(
            self.workspace["id"], self.project["id"], "scene_plan", "Scene plan",
            [{"title": "Opening", "narration": "A complete opening line.", "visual_direction": "Archival montage"}],
            concept_id=concept["id"], script_id=script["id"],
        )
        self.assertEqual(scenes["script_id"], script["id"])
        self.assertEqual(scenes["concept_id"], concept["id"])
        self.assertEqual(scenes["script_version"], 1)
        revised_script = update_artifact(
            self.workspace["id"], self.project["id"], script["id"],
            data=[{"label": "Hook", "text": "A later revision."}],
        )
        self.assertEqual(revised_script["version"], 2)
        self.assertEqual(get_artifact(
            self.workspace["id"], self.project["id"], scenes["id"]
        )["script_version"], 1)
        self.assertEqual(
            list_artifacts(self.workspace["id"], self.project["id"], artifact_type="scene_plan", script_id=script["id"])[0]["id"],
            scenes["id"],
        )

    def test_scene_plan_requires_a_script_from_same_project(self):
        other = create_project(self.workspace["id"], "Other Film")
        foreign_script = create_artifact(
            self.workspace["id"], other["id"], "script", "Foreign script",
            [{"label": "Hook", "text": "Foreign text"}],
        )
        with self.assertRaises(WorkspaceError):
            create_artifact(
                self.workspace["id"], self.project["id"], "scene_plan", "Invalid scene plan",
                [{"title": "Opening"}], script_id=foreign_script["id"],
            )

    def test_updates_preserve_immutable_versions(self):
        concept = self.create_concept("Initial angle")
        updated = update_artifact(
            self.workspace["id"], self.project["id"], concept["id"],
            data={"angle": "Improved angle", "hook": "Sharper hook"},
        )
        self.assertEqual(updated["version"], 2)
        self.assertEqual(get_artifact_version(self.workspace["id"], self.project["id"], concept["id"], 1)["data"]["angle"], "Initial angle")
        self.assertEqual(get_artifact(self.workspace["id"], self.project["id"], concept["id"])["data"]["angle"], "Improved angle")
        self.assertEqual([item["version"] for item in list_artifact_versions(self.workspace["id"], self.project["id"], concept["id"])], [2, 1])

    def test_restore_old_version_creates_a_new_version(self):
        concept = self.create_concept("First angle")
        update_artifact(
            self.workspace["id"], self.project["id"], concept["id"],
            data={"angle": "Second angle"},
        )
        restored = restore_artifact_version(
            self.workspace["id"], self.project["id"], concept["id"], 1,
        )
        self.assertEqual(restored["version"], 3)
        self.assertEqual(restored["data"]["angle"], "First angle")
        self.assertEqual(get_artifact_version(
            self.workspace["id"], self.project["id"], concept["id"], 2,
        )["data"]["angle"], "Second angle")

    def test_scene_plan_pinned_script_version_survives_history_pruning(self):
        concept = self.create_concept("Pinned concept")
        script = self.create_script(concept)
        scene = create_artifact(
            self.workspace["id"], self.project["id"], "scene_plan", "Pinned scene",
            [{"title": "Opening"}], script_id=script["id"],
        )
        for number in range(2, 54):
            update_artifact(
                self.workspace["id"], self.project["id"], script["id"],
                data=[{"label": "Hook", "text": f"Version {number}"}],
            )
        pinned = get_artifact_version(
            self.workspace["id"], self.project["id"], script["id"], scene["script_version"],
        )
        self.assertEqual(pinned["data"][0]["text"], "A complete opening line.")

    def test_archived_artifact_is_readable_but_not_editable(self):
        concept = self.create_concept("Archived angle")
        transition_artifact(self.workspace["id"], self.project["id"], concept["id"], "archived")
        with self.assertRaises(WorkspaceError):
            update_artifact(self.workspace["id"], self.project["id"], concept["id"], title="Changed")

    def test_rejected_or_archived_artifact_cannot_be_restored(self):
        concept = create_artifact(
            self.workspace["id"], self.project["id"], "concept", "Restore Guard",
            {"hook": "A", "angle": "B"},
        )
        archived = transition_artifact(
            self.workspace["id"], self.project["id"], concept["id"], "archived",
        )
        with self.assertRaises(WorkspaceError):
            restore_artifact_version(
                self.workspace["id"], self.project["id"], archived["id"], 1,
            )
        self.assertEqual(
            get_artifact(self.workspace["id"], self.project["id"], concept["id"])["status"],
            "archived",
        )

    def test_invalid_type_and_status_are_rejected(self):
        with self.assertRaises(WorkspaceError):
            create_artifact(self.workspace["id"], self.project["id"], "publication", "Wrong", {})
        concept = self.create_concept("Angle")
        with self.assertRaises(WorkspaceError):
            transition_artifact(self.workspace["id"], self.project["id"], concept["id"], "approved")

    def test_concept_custom_fields_reject_non_finite_json_values(self):
        with self.assertRaises(WorkspaceError):
            create_artifact(
                self.workspace["id"], self.project["id"], "concept", "NaN concept",
                {"angle": "A clear angle", "custom_fields": {"score": float("nan")}},
            )
        concept = self.create_concept("Finite concept")
        with self.assertRaises(WorkspaceError):
            update_artifact(
                self.workspace["id"], self.project["id"], concept["id"],
                data={"angle": "A revised angle", "custom_fields": {"score": float("inf")}},
            )
        saved = get_artifact(self.workspace["id"], self.project["id"], concept["id"])
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["data"]["angle"], "Finite concept")

if __name__ == "__main__":
    unittest.main()
