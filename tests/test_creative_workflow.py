import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.artifacts import create_artifact, transition_artifact
from engine.bridge import CAPABILITIES, dispatch
from engine.creative_intelligence import get_creative_workflow
from engine.jobs import create_job
from engine.projects import create_project
from engine.research import create_research_item
from engine.workspace_library import create_workspace_reference, link_reference_to_project
from engine.workspaces import WorkspaceError, create_workspace


class CreativeWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Workflow Lab")
        self.project = create_project(self.workspace["id"], "Workflow Project")
        self.ws = self.workspace["id"]
        self.pr = self.project["id"]

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_empty_workflow_stage_summary(self):
        wf = get_creative_workflow(self.ws, self.pr)
        self.assertEqual(wf["stage_summary"], {
            "has_concept": False,
            "has_treatment": False,
            "has_script": False,
            "has_scene_plan": False,
        })
        self.assertEqual(wf["references"], [])
        self.assertEqual(wf["artifacts"]["all"], [])

    def test_linked_references_are_included(self):
        ref = create_workspace_reference(self.ws, "Linked ref")
        link_reference_to_project(self.ws, self.pr, ref["id"])
        wf = get_creative_workflow(self.ws, self.pr)
        self.assertEqual([r["id"] for r in wf["references"]], [ref["id"]])

    def test_latest_artifact_per_type(self):
        c1 = create_artifact(self.ws, self.pr, "concept", "Concept 1", {"angle": "a"})
        c2 = create_artifact(self.ws, self.pr, "concept", "Concept 2", {"angle": "b"})
        script = create_artifact(self.ws, self.pr, "script", "Script 1", [{"label": "Seg", "text": "hello"}])
        scene = create_artifact(self.ws, self.pr, "scene_plan", "Scene 1", [{"title": "Scene 1"}], script_id=script["id"])
        wf = get_creative_workflow(self.ws, self.pr)
        self.assertEqual(wf["artifacts"]["concept"]["id"], c2["id"])
        self.assertEqual(wf["artifacts"]["script"]["id"], script["id"])
        self.assertEqual(wf["artifacts"]["scene_plan"]["id"], scene["id"])
        self.assertTrue(wf["stage_summary"]["has_concept"])
        self.assertTrue(wf["stage_summary"]["has_script"])
        self.assertTrue(wf["stage_summary"]["has_scene_plan"])

    def test_bridge_dispatch(self):
        result = dispatch("creative.workflow.get", {"workspace_id": self.ws, "project_id": self.pr})
        self.assertIn("stage_summary", result)

    def test_bridge_capability_listed(self):
        self.assertIn("creative.workflow.get", CAPABILITIES["domain_operations"])

    def test_workflow_reports_stages_next_step_and_blockers(self):
        wf = get_creative_workflow(self.ws, self.pr)
        stages = {stage["key"]: stage for stage in wf["workflow"]["stages"]}
        self.assertEqual(set(stages), {
            "workspace_dna", "project_brief", "research", "treatment",
            "concept", "script", "scene_plan",
        })
        self.assertEqual(stages["workspace_dna"]["status"], "missing")
        self.assertEqual(stages["project_brief"]["status"], "missing")
        self.assertEqual(stages["research"]["status"], "missing")
        self.assertEqual(wf["workflow"]["next_step"]["stage"], "workspace_dna")
        self.assertIn("DNA Workspace belum diisi.", wf["workflow"]["blockers"])
        self.assertIn("Brief Project belum diisi.", wf["workflow"]["blockers"])
        self.assertEqual(wf["research"]["totals"], {
            "items": 0, "with_evidence": 0, "reviewed": 0, "stale": 0, "pending_review": 0,
        })
        self.assertEqual(wf["research"]["items"], [])
        self.assertEqual(wf["jobs"], {"total": 0, "recent": []})
        self.assertEqual(wf["content"]["content_type"], "")

    def test_workflow_connects_research_jobs_and_content(self):
        workspace = create_workspace("DNA Lab", dna={"identity": "Edukasi kopi"})
        project = create_project(workspace["id"], "Workflow Project", brief="Panduan kopi tubruk")
        ws, pr = workspace["id"], project["id"]
        claim = create_research_item(ws, pr, "Kopi tubruk diseduh dengan air mendidih.")
        create_job(ws, pr, "creative", title="Susun treatment")
        concept = create_artifact(ws, pr, "concept", "Concept 1", {
            "angle": "a", "format": "article",
            "custom_fields": {"creative_treatment": {"content_type": "article"}},
        })
        script = create_artifact(ws, pr, "script", "Script 1", [{"label": "Seg", "text": "hello"}])
        scene = create_artifact(ws, pr, "scene_plan", "Scene 1", [{"title": "Scene 1"}], script_id=script["id"])
        transition_artifact(ws, pr, concept["id"], "selected")
        transition_artifact(ws, pr, script["id"], "approved")
        transition_artifact(ws, pr, scene["id"], "ready")

        wf = get_creative_workflow(ws, pr)
        stages = {stage["key"]: stage for stage in wf["workflow"]["stages"]}
        self.assertEqual(stages["workspace_dna"]["status"], "complete")
        self.assertEqual(stages["project_brief"]["status"], "complete")
        self.assertEqual(stages["concept"]["status"], "complete")
        self.assertEqual(stages["script"]["status"], "complete")
        self.assertEqual(stages["scene_plan"]["status"], "complete")
        self.assertEqual(stages["treatment"]["status"], "complete")
        self.assertEqual(stages["research"]["status"], "in_review")
        self.assertEqual(wf["workflow"]["next_step"]["stage"], "research")
        self.assertIn("Belum ada bukti riset yang tertaut ke klaim.", wf["workflow"]["blockers"])

        self.assertEqual(wf["research"]["totals"]["items"], 1)
        self.assertEqual(wf["research"]["totals"]["with_evidence"], 0)
        self.assertEqual(wf["research"]["totals"]["pending_review"], 1)
        item = wf["research"]["items"][0]
        self.assertEqual(item["id"], claim["id"])
        self.assertEqual(item["review_state"], "not_reviewed")
        self.assertEqual(item["evidence_count"], 0)
        self.assertEqual(wf["content"]["content_type"], "article")
        self.assertEqual(wf["content"]["format"], "article")
        self.assertEqual(wf["jobs"]["total"], 1)
        self.assertEqual(wf["jobs"]["recent"][0]["type"], "creative")
        self.assertEqual(wf["jobs"]["recent"][0]["status"], "queued")

    def test_bridge_returns_extended_workflow(self):
        result = dispatch("creative.workflow.get", {"workspace_id": self.ws, "project_id": self.pr})
        self.assertIn("research", result)
        self.assertIn("workflow", result)
        self.assertIn("next_step", result["workflow"])
        self.assertIn("jobs", result)
        self.assertIn("content", result)


if __name__ == "__main__":
    unittest.main()
