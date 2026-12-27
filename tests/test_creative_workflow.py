import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.artifacts import create_artifact, transition_artifact
from engine.bridge import CAPABILITIES, dispatch
from engine.creative_intelligence import (
    build_creative_workflow_step_prompt, build_starter_workflow_prompt,
    get_creative_workflow, save_adaptive_treatment,
)
from engine.jobs import create_job
from engine.projects import create_project
from engine.references import create_reference
from engine.research import (
    add_claim_evidence, capture_research_source, create_research_item, review_research_evidence,
)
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

    def test_workflow_step_needs_user_for_dna_and_brief(self):
        step = build_creative_workflow_step_prompt(self.ws, self.pr)
        self.assertEqual(step["stage"], "workspace_dna")
        self.assertTrue(step["requires_user"])
        self.assertEqual(step["prompt"], "")
        self.assertEqual(step["expected"], "")
        self.assertIn("creative.workflow.prepare_step", CAPABILITIES["domain_operations"])
        via_bridge = dispatch("creative.workflow.prepare_step", {"workspace_id": self.ws, "project_id": self.pr})
        self.assertEqual(via_bridge["stage"], "workspace_dna")
        self.assertTrue(via_bridge["requires_user"])

    @patch("engine.source_capture.capture_source")
    def test_workflow_step_prompts_for_treatment_script_and_scene_plan(self, fetch):
        fetch.return_value = {
            "text": "Opening. Exact supporting sentence. Closing.",
            "text_sha256": hashlib.sha256(b"Opening. Exact supporting sentence. Closing.").hexdigest(),
            "capture_state": "captured",
        }
        workspace = create_workspace("DNA Lab", dna={"identity": "Edukasi kopi"})
        project = create_project(workspace["id"], "Workflow Project", brief="Panduan kopi tubruk")
        ws, pr = workspace["id"], project["id"]
        ref = create_reference(ws, pr, "Source", source_url="https://example.org/source")
        claim = create_research_item(
            ws, pr, "Kopi tubruk diseduh dengan air mendidih.", reference_ids=[ref["id"]],
        )
        capture_research_source(ws, pr, claim["id"], ref["id"])
        add_claim_evidence(ws, pr, claim["id"], ref["id"], "Exact supporting sentence.")
        review_research_evidence(ws, pr, claim["id"], reviewer="Owner", decision="accepted")

        treatment = {
            "title": "Treatment kopi", "creative_rationale": "Riset mendukung panduan singkat.",
            "content_type": "article", "format": "guide",
            "creative_approach": "Panduan langkah demi langkah",
            "media_axes": {
                "human_visibility": "no_humans", "delivery": "silence",
                "information_delivery": "on_screen_text", "audio_bed": "silence",
                "visual_language": "graphics",
            },
            "scenes": [{"title": "Persiapan", "purpose": "Menjelaskan alat dan bahan", "duration_seconds": 30}],
        }
        step = build_creative_workflow_step_prompt(ws, pr)
        self.assertEqual(step["stage"], "treatment")
        self.assertFalse(step["requires_user"])
        self.assertEqual(step["expected"], "treatment")
        self.assertIn("Panduan kopi tubruk", step["prompt"])
        self.assertIn("Exact supporting sentence.", step["prompt"])

        concept = save_adaptive_treatment(ws, pr, treatment)
        # A saved treatment draft is enough to chain into the Script stage.
        step = build_creative_workflow_step_prompt(ws, pr)
        self.assertEqual(step["stage"], "script")
        self.assertEqual(step["expected"], "script")
        self.assertEqual(step["concept_id"], concept["id"])
        self.assertIn("Treatment kopi", step["prompt"])

        script = create_artifact(ws, pr, "script", "Script kopi", [
            {"label": "Pembuka", "text": "Kopi tubruk diseduh dengan air mendidih.", "notes": ""},
        ], concept_id=concept["id"])
        # A saved Script draft is enough to chain into the Scene Plan stage.
        step = build_creative_workflow_step_prompt(ws, pr)
        self.assertEqual(step["stage"], "scene_plan")
        self.assertEqual(step["expected"], "scene_plan")
        latest_script = get_creative_workflow(ws, pr)["artifacts"]["script"]
        self.assertEqual(step["script_id"], script["id"])
        self.assertEqual(step["script_version"], latest_script["version"])
        self.assertIn("Kopi tubruk diseduh dengan air mendidih.", step["prompt"])

        scene = create_artifact(ws, pr, "scene_plan", "Scene kopi", [
            {"title": "Persiapan", "duration_seconds": 30},
        ], script_id=script["id"])
        # With every draft saved, the next step is the pending Concept review.
        step = build_creative_workflow_step_prompt(ws, pr)
        self.assertEqual(step["stage"], "concept")
        self.assertTrue(step["requires_user"])
        self.assertEqual(step["prompt"], "")
        self.assertEqual(step["action"], "Tinjau dan setujui Concept")

        transition_artifact(ws, pr, concept["id"], "selected")
        transition_artifact(ws, pr, script["id"], "approved")
        transition_artifact(ws, pr, scene["id"], "ready")
        step = build_creative_workflow_step_prompt(ws, pr)
        self.assertEqual(step["stage"], "production")
        self.assertTrue(step["requires_user"])
        self.assertEqual(step["prompt"], "")

    def test_starter_prompt_asks_only_for_missing_fields(self):
        self.assertIn("creative.workflow.prepare_starter", CAPABILITIES["domain_operations"])
        complete = build_starter_workflow_prompt(self.ws, self.pr, {
            "reference_title": "Sumber", "reference_url": "https://example.org/a",
            "claim": "Klaim", "angle": "Sudut", "script": "Naskah",
        })
        self.assertFalse(complete["requires_agent"])
        self.assertEqual(complete["missing_fields"], [])
        self.assertEqual(complete["prompt"], "")

        from engine.projects import update_project
        from engine.workspaces import update_workspace_dna
        update_project(self.ws, self.pr, brief="Panduan kopi tubruk untuk pemula")
        update_workspace_dna(self.ws, {"identity": "Studio kopi rumahan"})
        partial = dispatch("creative.workflow.prepare_starter", {
            "workspace_id": self.ws, "project_id": self.pr,
            "supplied": {"angle": "Edukasi santai"},
        })
        self.assertTrue(partial["requires_agent"])
        self.assertEqual(partial["missing_fields"], ["reference_title", "reference_url", "claim", "script"])
        self.assertIn("Panduan kopi tubruk untuk pemula", partial["prompt"])
        self.assertIn("Studio kopi rumahan", partial["prompt"])
        self.assertIn("Edukasi santai", partial["prompt"])
        self.assertIn("never invent a URL", partial["prompt"])

    def test_starter_fallback_fills_fields_from_brief_without_agent(self):
        self.assertIn("creative.workflow.starter_fallback", CAPABILITIES["domain_operations"])
        from engine.projects import update_project
        update_project(self.ws, self.pr, brief="Panduan kopi tubruk untuk pemula. Seduh dengan air mendidih.")
        fallback = dispatch("creative.workflow.starter_fallback", {
            "workspace_id": self.ws, "project_id": self.pr,
            "supplied": {"reference_title": "Judul dari pengguna", "angle": ""},
        })
        self.assertTrue(fallback["offline"])
        self.assertEqual(fallback["reference_title"], "Judul dari pengguna")
        self.assertEqual(fallback["reference_url"], "")
        self.assertEqual(fallback["claim"], "Panduan kopi tubruk untuk pemula.")
        self.assertEqual(fallback["angle"], "Panduan kopi tubruk untuk pemula.")
        self.assertEqual(fallback["script"], "Panduan kopi tubruk untuk pemula. Seduh dengan air mendidih.")
        self.assertIn("belum ada bukti eksternal", fallback["notice"])
        default_title = dispatch("creative.workflow.starter_fallback", {
            "workspace_id": self.ws, "project_id": self.pr,
        })
        self.assertEqual(default_title["reference_title"], "Workflow Project")


if __name__ == "__main__":
    unittest.main()
