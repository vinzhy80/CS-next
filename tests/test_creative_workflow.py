import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.artifacts import create_artifact
from engine.bridge import CAPABILITIES, dispatch
from engine.creative_intelligence import get_creative_workflow
from engine.projects import create_project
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


if __name__ == "__main__":
    unittest.main()
