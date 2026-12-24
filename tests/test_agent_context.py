"""Agent context tests: identity, scope, evidence, and user-instruction precedence."""
from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from engine.agent_context import _select, build_agent_context
from engine.workspaces import create_workspace
from engine.projects import create_project
from engine.references import create_reference, update_reference
from engine.research import create_research_item, update_research_item, record_research_discovery
from engine.workspace_knowledge import create_workspace_knowledge, link_knowledge_to_project
from engine.workspace_library import create_workspace_reference, link_reference_to_project
from engine.workspace_assets import import_workspace_asset, link_asset_to_project
from engine.planning import create_plan
from engine.assets import import_asset
from engine.jobs import create_job, transition_job, complete_job_with_outputs
from engine.artifacts import create_artifact, transition_artifact, update_artifact
from engine.workspaces import WorkspaceError
from engine.bridge import dispatch


class AgentContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.previous_data_dir = os.environ.get("CSNEXT_WORKSPACES_DIR")
        os.environ["CSNEXT_WORKSPACES_DIR"] = self.temp.name
        workspace = create_workspace(
            "Studio Konteks",
            "Workspace untuk uji konteks",
            {"voice": "tegas", "custom_rule": "DNA_MARKER_CONTEXT_42"},
        )
        self.workspace_id = workspace["id"]
        project = create_project(
            self.workspace_id, "Project Utama", "Brief khusus project",
            creative_overrides={"voice": "lebih santai", "format": "vertical"},
        )
        self.project_id = project["id"]
        self.reference = create_reference(
            self.workspace_id, self.project_id, "Sumber primer",
            source_url="https://example.org/report", source_type="article",
            notes="Evidence note marker",
        )
        self.workspace_reference = create_workspace_reference(
            self.workspace_id, "Sumber Workspace",
            source_url="https://example.org/workspace-report", source_type="article",
            notes="Canonical shared reference",
        )
        link_reference_to_project(self.workspace_id, self.project_id, self.workspace_reference["id"])
        self.research = create_research_item(
            self.workspace_id, self.project_id, "Klaim yang diuji",
            assessment="Penilaian berdasarkan sumber primer",
            reference_ids=[self.reference["id"], self.workspace_reference["id"]], verdict="supported",
        )
        knowledge_research = create_research_item(
            self.workspace_id, self.project_id, "Curated knowledge claim",
            assessment="Evidence is supported by the canonical Workspace reference",
            reference_ids=[self.workspace_reference["id"]], verdict="supported",
        )
        knowledge = create_workspace_knowledge(
            self.workspace_id, "Temuan terkurasi", "Fakta yang dapat digunakan ulang.",
            source_reference_ids=[self.workspace_reference["id"]], status="accepted",
            provenance={"project_id": self.project_id, "research_id": knowledge_research["id"]},
        )
        link_knowledge_to_project(self.workspace_id, self.project_id, knowledge["id"])
        create_plan(
            self.workspace_id, self.project_id,
            concept={"angle": "Sudut pandang project"},
            script=[{"label": "Hook", "text": "Pembuka"}],
            scenes=[],
        )
        self.concept = create_artifact(
            self.workspace_id, self.project_id, "concept", "Kandidat konsep",
            {"angle": "Sudut kreatif independen"},
        )
        self.script = create_artifact(
            self.workspace_id, self.project_id, "script", "Naskah kandidat",
            [{"label": "Hook", "text": "Kalimat pembuka independen"}],
            concept_id=self.concept["id"],
        )
        create_artifact(
            self.workspace_id, self.project_id, "scene_plan", "Rencana scene",
            [{"title": "Pembuka", "visual_direction": "Montase arsip"}],
            concept_id=self.concept["id"], script_id=self.script["id"],
        )

    def tearDown(self):
        if self.previous_data_dir is None:
            os.environ.pop("CSNEXT_WORKSPACES_DIR", None)
        else:
            os.environ["CSNEXT_WORKSPACES_DIR"] = self.previous_data_dir
        self.temp.cleanup()

    def test_context_contains_dna_brief_sources_and_separate_user_instruction(self):
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Buat konsep baru tanpa menyalin topik referensi.",
        )
        self.assertIn("DNA_MARKER_CONTEXT_42", result["system_prompt"])
        self.assertIn("cs.inspect_reference_media", result["system_prompt"])
        self.assertIn("extracted files alone are not analysis", result["system_prompt"])
        self.assertIn("Brief khusus project", result["system_prompt"])
        self.assertIn("Sumber primer", result["system_prompt"])
        self.assertIn("Klaim yang diuji", result["system_prompt"])
        self.assertEqual(
            result["context"]["workspace_knowledge"][0]["statement"],
            "Fakta yang dapat digunakan ulang.",
        )
        self.assertEqual(
            result["context"]["workspace_knowledge"][0]["source_reference_ids"],
            [self.workspace_reference["id"]],
        )
        context_reference_ids = {item["id"] for item in result["context"]["references"]}
        self.assertIn(self.reference["id"], context_reference_ids)
        self.assertIn(self.workspace_reference["id"], context_reference_ids)
        self.assertEqual(
            next(item for item in result["context"]["references"] if item["id"] == self.workspace_reference["id"])["source_scope"],
            "workspace_library",
        )
        research_context = next(item for item in result["context"]["research"] if item["id"] == self.research["id"])
        self.assertEqual(research_context["missing_reference_ids"], [])
        self.assertEqual(
            result["user_message"],
            "Buat konsep baru tanpa menyalin topik referensi.",
        )
        self.assertEqual(result["context"]["workspace"]["dna"]["custom_rule"], "DNA_MARKER_CONTEXT_42")
        self.assertEqual(result["context"]["project"]["creative_overrides"]["voice"], "lebih santai")
        self.assertEqual(
            result["context"]["creative_precedence"],
            [
                "safety_and_platform_constraints",
                "current_explicit_user_instruction",
                "project_brief_and_project_creative_overrides",
                "workspace_dna_defaults",
            ],
        )
        self.assertIn("never mutates Workspace DNA", result["context"]["dna_mutation_policy"])
        self.assertIsNone(result["context"]["planning"])
        self.assertEqual(result["context"]["legacy_planning_compatibility"]["canonical_source"], "creative_artifacts")
        self.assertTrue(result["context"]["legacy_planning_compatibility"]["available"])
        self.assertEqual(len(result["context"]["creative_artifacts"]), 3)
        script_context = next(item for item in result["context"]["creative_artifacts"] if item["artifact_type"] == "script")
        self.assertEqual(script_context["concept_id"], self.concept["id"])
        scene_context = next(item for item in result["context"]["creative_artifacts"] if item["artifact_type"] == "scene_plan")
        self.assertEqual(scene_context["script_id"], self.script["id"])
        self.assertEqual(scene_context["script_version"], 1)




    def test_agent_context_uses_pinned_evidence_after_live_reference_edit(self):
        original_title = "Sumber primer"
        update_reference(
            self.workspace_id, self.project_id, self.reference["id"],
            title="Sumber primer versi terbaru",
        )
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Periksa bukti yang mendasari klaim.",
        )
        research = next(
            item for item in result["context"]["research"] if item["id"] == self.research["id"]
        )
        pinned = next(
            item for item in research["reference_snapshots"]
            if item["reference_id"] == self.reference["id"]
        )
        self.assertEqual(pinned["source"]["title"], original_title)
        self.assertEqual(research["missing_reference_snapshot_ids"], [])
        self.assertEqual(research["invalid_reference_snapshot_ids"], [])
        knowledge = result["context"]["workspace_knowledge"][0]
        self.assertTrue(knowledge["provenance_snapshot_valid"])
        self.assertEqual(
            knowledge["source_snapshots"][0]["source"]["title"],
            "Sumber Workspace",
        )

    def test_scene_plan_context_uses_exact_pinned_script_version(self):
        update_artifact(
            self.workspace_id, self.project_id, self.script["id"],
            data=[{"label": "Hook", "text": "New current Script text"}],
        )
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Continue the existing scene plan.",
        )
        script = next(
            item for item in result["context"]["creative_artifacts"]
            if item["id"] == self.script["id"]
        )
        scene = next(
            item for item in result["context"]["creative_artifacts"]
            if item["artifact_type"] == "scene_plan"
        )
        self.assertEqual(script["version"], 2)
        self.assertEqual(script["data"][0]["text"], "New current Script text")
        self.assertEqual(scene["script_version"], 1)
        self.assertEqual(scene["pinned_script_snapshot"]["version"], 1)
        self.assertEqual(
            scene["pinned_script_snapshot"]["data"][0]["text"],
            "Kalimat pembuka independen",
        )

    def test_rejected_parent_removes_dependent_script_and_scene_from_agent_context(self):
        concept = create_artifact(
            self.workspace_id, self.project_id, "concept", "Parent concept",
            {"angle": "Rejected parent"},
        )
        script = create_artifact(
            self.workspace_id, self.project_id, "script", "Child script",
            [{"label": "Hook", "text": "Dependent script"}], concept_id=concept["id"],
        )
        scene = create_artifact(
            self.workspace_id, self.project_id, "scene_plan", "Child scene",
            [{"title": "Opening"}], concept_id=concept["id"], script_id=script["id"],
        )
        transition_artifact(self.workspace_id, self.project_id, concept["id"], "rejected")
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Develop an active creative direction.",
        )
        ids = {item["id"] for item in result["context"]["creative_artifacts"]}
        self.assertNotIn(concept["id"], ids)
        self.assertNotIn(script["id"], ids)
        self.assertNotIn(scene["id"], ids)

    def test_rejected_and_archived_artifacts_are_not_active_agent_context(self):
        rejected = create_artifact(
            self.workspace_id, self.project_id, "concept", "Rejected candidate",
            {"angle": "Do not use this"},
        )
        transition_artifact(self.workspace_id, self.project_id, rejected["id"], "rejected")
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Develop the selected direction.",
        )
        ids = {item["id"] for item in result["context"]["creative_artifacts"]}
        self.assertNotIn(rejected["id"], ids)
        self.assertEqual(result["context"]["legacy_planning_compatibility"]["canonical_source"], "creative_artifacts")

    def test_legacy_planning_remains_available_when_no_artifacts_exist(self):
        project = create_project(self.workspace_id, "Legacy only")
        create_plan(
            self.workspace_id, project["id"],
            concept={"angle": "Legacy concept"},
            script=[{"label": "Hook", "text": "Legacy script"}],
            scenes=[],
        )
        result = build_agent_context(
            self.workspace_id, project["id"],
            current_instruction="Continue the legacy project.",
        )
        self.assertEqual(result["context"]["planning"]["concept"]["angle"], "Legacy concept")
        self.assertEqual(
            result["context"]["legacy_planning_compatibility"]["canonical_source"],
            "legacy_planning",
        )
        self.assertFalse(result["context"]["legacy_planning_compatibility"]["available"])

    def test_context_excludes_deprecated_workspace_knowledge(self):
        knowledge = create_workspace_knowledge(
            self.workspace_id, "Deprecated finding", "This is no longer current.",
            source_reference_ids=[self.workspace_reference["id"]], status="deprecated",
        )
        link_knowledge_to_project(self.workspace_id, self.project_id, knowledge["id"])
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Review current facts.",
        )
        self.assertNotIn(
            knowledge["id"],
            [item["id"] for item in result["context"]["workspace_knowledge"]],
        )


    def test_agent_context_includes_workspace_sources_used_by_linked_knowledge(self):
        source = create_workspace_reference(
            self.workspace_id, "Knowledge-only source",
            source_url="https://example.org/knowledge-only",
        )
        knowledge = create_workspace_knowledge(
            self.workspace_id, "Shared candidate", "A candidate fact with a canonical source.",
            source_reference_ids=[source["id"]], status="candidate",
        )
        link_knowledge_to_project(self.workspace_id, self.project_id, knowledge["id"])
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Review shared knowledge provenance.",
        )
        reference = next(item for item in result["context"]["references"] if item["id"] == source["id"])
        self.assertEqual(reference["source_scope"], "workspace_knowledge_source")
        knowledge_context = next(item for item in result["context"]["workspace_knowledge"] if item["id"] == knowledge["id"])
        self.assertEqual(knowledge_context["missing_source_reference_ids"], [])

    def test_context_does_not_expose_private_media_filesystem_paths(self):
        source = Path(self.temp.name) / "private-footage.mp4"
        source.write_bytes(b"synthetic media bytes")
        import_asset(
            self.workspace_id, self.project_id, str(source), "Footage Privat",
            asset_type="video",
        )
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Buat ringkasan produksi.",
        )
        asset = result["context"]["media_assets"][0]
        self.assertEqual(asset["title"], "Footage Privat")
        self.assertNotIn("stored_path", asset)
        self.assertNotIn(str(source), result["system_prompt"])


    def test_agent_context_includes_linked_workspace_media(self):
        source = Path(self.temp.name) / "shared-footage.mp4"
        source.write_bytes(b"workspace media bytes")
        asset = import_workspace_asset(
            self.workspace_id, str(source), "Workspace Footage", asset_type="video",
        )
        link_asset_to_project(self.workspace_id, self.project_id, asset["id"])
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Plan a video using the linked footage.",
        )
        media = next(item for item in result["context"]["media_assets"] if item["id"] == asset["id"])
        self.assertEqual(media["title"], "Workspace Footage")
        self.assertEqual(media["source_scope"], "workspace_library")
        self.assertNotIn("stored_path", media)
        self.assertNotIn(str(source), result["system_prompt"])

    def test_context_selection_prioritizes_instruction_relevance_over_recency(self):
        records = [
            {"id": str(index), "title": f"Unrelated item {index}", "updated_at": f"2026-12-{index % 28 + 1:02d}"}
            for index in range(31)
        ]
        records.append({"id": "relevant", "title": "RareKeyword source", "updated_at": "2020-01-01"})
        selected = _select(records, ("id", "title", "updated_at"), {"rarekeyword"})
        self.assertEqual(len(selected), 30)
        self.assertIn("relevant", [item["id"] for item in selected])

    def test_context_rejects_cross_workspace_project_access(self):
        other = create_workspace("Workspace Lain")
        with self.assertRaises(WorkspaceError):
            build_agent_context(
                other["id"], self.project_id,
                current_instruction="Jangan bocorkan konteks.",
            )

    def test_context_requires_a_real_user_instruction(self):
        with self.assertRaises(WorkspaceError):
            build_agent_context(self.workspace_id, self.project_id, current_instruction="  ")

    def test_agent_context_includes_job_state_and_verified_output_provenance(self):
        source = Path(self.temp.name) / "agent-output.mp4"
        source.write_bytes(b"verified agent output")
        asset = import_asset(
            self.workspace_id, self.project_id, str(source), "Agent output", asset_type="video",
        )
        job = create_job(
            self.workspace_id, self.project_id, "editing",
            title="Prepare final cut", input_data={"target": "vertical short"},
        )
        transition_job(self.workspace_id, self.project_id, job["id"], "running",
                       checkpoint={"phase": "awaiting_media_import"})
        complete_job_with_outputs(
            self.workspace_id, self.project_id, job["id"], [asset["id"]],
            result={"handoff": "verified_asset"},
        )
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Review the existing production work before continuing.",
        )
        context_job = next(
            item for item in result["context"]["workflow_jobs"] if item["id"] == job["id"]
        )
        self.assertEqual(context_job["status"], "succeeded")
        self.assertEqual(context_job["input"]["target"], "vertical short")
        self.assertEqual(context_job["outputs"][0]["asset_id"], asset["id"])
        self.assertEqual(context_job["outputs"][0]["sha256"], asset["sha256"])
        self.assertIn("workflow_jobs", result["context"])

    def test_agent_context_includes_jobs_without_claiming_missing_media(self):
        job = create_job(
            self.workspace_id, self.project_id, "research",
            title="Check primary sources", input_data={"claim": "test claim"},
        )
        transition_job(self.workspace_id, self.project_id, job["id"], "running")
        transition_job(self.workspace_id, self.project_id, job["id"], "succeeded",
                       result={"sources_reviewed": 2})
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Continue research based on existing job history.",
        )
        context_job = next(
            item for item in result["context"]["workflow_jobs"] if item["id"] == job["id"]
        )
        self.assertEqual(context_job["status"], "succeeded")
        self.assertEqual(context_job["outputs"], [])
        self.assertIsNone(context_job["error"])

    def test_failed_research_capture_attempt_is_exposed_without_source_payload(self):
        with patch("engine.source_capture.capture_source", side_effect=ValueError("Source timed out")):
            with self.assertRaises(WorkspaceError):
                dispatch("research.capture_source", {
                    "workspace_id": self.workspace_id,
                    "project_id": self.project_id,
                    "id": self.research["id"],
                    "reference_id": self.reference["id"],
                })
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Review source capture status.",
        )
        research = next(
            item for item in result["context"]["research"]
            if item["id"] == self.research["id"]
        )
        self.assertEqual(research["capture_attempts"][-1]["state"], "failed")
        self.assertIn("timed out", research["capture_attempts"][-1]["error"])
        self.assertEqual(research["source_captures"], [])
        self.assertEqual(research["claim_evidence"], [])
    def test_research_capture_evidence_and_human_review_reach_agent_context_and_bridge(self):
        source_text = "Introductory text. The report confirms the stated result. Closing text."
        captured = {
            "schema_version": 1,
            "requested_url": "https://example.org/report",
            "final_url": "https://example.org/report",
            "http_status": 200,
            "content_type": "text/html",
            "charset": "utf-8",
            "title": "Primary report",
            "text": source_text,
            "text_sha256": hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            "body_bytes": len(source_text),
            "captured_at": "2026-12-20T00:00:00+00:00",
            "duration_ms": 12,
            "capture_state": "captured",
            "verification_state": "not_verified",
        }
        with patch("engine.source_capture.capture_source", return_value=captured):
            result = dispatch("research.capture_source", {
                "workspace_id": self.workspace_id,
                "project_id": self.project_id,
                "id": self.research["id"],
                "reference_id": self.reference["id"],
            })
        self.assertEqual(result["capture_state"], "captured")
        quote = "The report confirms the stated result."
        evidence = dispatch("research.evidence.add", {
            "workspace_id": self.workspace_id,
            "project_id": self.project_id,
            "id": self.research["id"],
            "reference_id": self.reference["id"],
            "quote": quote,
            "relation": "supports",
        })
        self.assertEqual(evidence["quote"], quote)
        review = dispatch("research.evidence.review", {
            "workspace_id": self.workspace_id,
            "project_id": self.project_id,
            "id": self.research["id"],
            "reviewer": "Human reviewer",
            "decision": "accepted",
            "notes": "Excerpt matches the captured source.",
        })
        self.assertEqual(review["decision"], "accepted")

        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Use the reviewed research evidence.",
        )
        research = next(
            item for item in result["context"]["research"]
            if item["id"] == self.research["id"]
        )
        self.assertEqual(research["verification_state"], "assessment_only")
        self.assertEqual(research["human_review_state"], "current")
        self.assertEqual(research["human_review"]["decision"], "accepted")
        self.assertEqual(research["source_captures"][0]["text_sha256"], hashlib.sha256(source_text.encode("utf-8")).hexdigest())
        self.assertEqual(research["claim_evidence"][0]["quote"], quote)
        self.assertEqual(research["claim_evidence"][0]["locator"]["start"], source_text.index(quote))
        self.assertNotIn("text", research["source_captures"][0])
        self.assertNotIn(source_text, result["system_prompt"])
        semantics = result["context"]["research_semantics"]
        self.assertTrue(semantics["source_fetch_and_extraction"])
        self.assertTrue(semantics["claim_to_quote_evidence_mapping"])
        self.assertTrue(semantics["independent_fact_verification"])
        self.assertEqual(semantics["independent_fact_verification_limits"], "cross_source_corroboration_only_not_truth_establishment")
        self.assertEqual(semantics["source_quality_assessment"], "metadata_heuristics_and_human_editorial_observations")
        self.assertEqual(semantics["source_independence_assessment"], "origin_publisher_and_reviewer_assigned_groups")
        self.assertIn("discover candidate sources from limited public indexes", result["system_prompt"])
        self.assertNotIn("These capabilities still do not include source discovery", result["system_prompt"])
        self.assertIn("do not establish publisher reputation, authority, bias, or factual truth", result["system_prompt"])

        update_research_item(
            self.workspace_id, self.project_id, self.research["id"],
            claim="A changed claim invalidates the review.",
        )
        stale = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Check whether the old review is still current.",
        )
        stale_research = next(
            item for item in stale["context"]["research"]
            if item["id"] == self.research["id"]
        )
        self.assertEqual(stale_research["human_review_state"], "stale")
        self.assertIsNone(stale_research["human_review"])
        self.assertEqual(stale_research["verification_state"], "assessment_only")
    def test_discovery_candidates_reach_agent_context_as_unverified_candidates(self):
        recorded = record_research_discovery(
            self.workspace_id, self.project_id, self.research["id"],
            "test query", "wikipedia", [{
                "url": "https://en.wikipedia.org/wiki/Test_topic",
                "title": "Test topic", "snippet": "Candidate summary",
                "publisher": "Wikipedia", "provider_result_id": "42",
            }],
        )
        result = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Evaluate discovered research candidates.",
        )
        research = next(
            item for item in result["context"]["research"]
            if item["id"] == self.research["id"]
        )
        candidate = research["discovery_candidates"][0]
        self.assertEqual(candidate["id"], recorded["candidate_ids"][0])
        self.assertEqual(candidate["trust_state"], "unverified_candidate")
        self.assertEqual(candidate["canonical_url"], "https://en.wikipedia.org/wiki/Test_topic")
        self.assertEqual(research["source_captures"], [])
        self.assertTrue(result["context"]["research_semantics"]["source_discovery"]["available"])


    def test_discovery_promotion_capture_evidence_review_reach_agent_context(self):
        source_text = "Opening. The primary report records the verified observation. Closing."
        found = dispatch("research.discovery.record", {
            "workspace_id": self.workspace_id,
            "project_id": self.project_id,
            "id": self.research["id"],
            "query": "primary report observation",
            "provider": "test.provider",
            "results": [{
                "url": "https://example.org/discovered-primary-report",
                "title": "Discovered primary report",
                "snippet": "Search snippet is not evidence.",
                "publisher": "Example Publisher",
                "provider_result_id": "result-1",
            }],
        })
        candidate_id = found["candidate_ids"][0]
        promoted = dispatch("research.discovery.promote", {
            "workspace_id": self.workspace_id,
            "project_id": self.project_id,
            "id": self.research["id"],
            "candidate_id": candidate_id,
        })
        reference_id = promoted["reference"]["id"]
        self.assertEqual(promoted["candidate"]["candidate_state"], "promoted")
        self.assertEqual(promoted["reference"]["source_url"], "https://example.org/discovered-primary-report")

        captured = {
            "schema_version": 1,
            "requested_url": "https://example.org/discovered-primary-report",
            "final_url": "https://example.org/discovered-primary-report",
            "http_status": 200,
            "content_type": "text/html",
            "charset": "utf-8",
            "title": "Discovered primary report",
            "text": source_text,
            "text_sha256": hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            "body_bytes": len(source_text.encode("utf-8")),
            "captured_at": "2026-12-21T00:00:00+00:00",
            "duration_ms": 10,
            "capture_state": "captured",
            "verification_state": "not_verified",
        }
        with patch("engine.source_capture.capture_source", return_value=captured):
            capture = dispatch("research.capture_source", {
                "workspace_id": self.workspace_id,
                "project_id": self.project_id,
                "id": self.research["id"],
                "reference_id": reference_id,
            })
        self.assertEqual(capture["capture_state"], "captured")

        quote = "The primary report records the verified observation."
        evidence = dispatch("research.evidence.add", {
            "workspace_id": self.workspace_id,
            "project_id": self.project_id,
            "id": self.research["id"],
            "reference_id": reference_id,
            "quote": quote,
            "relation": "supports",
        })
        self.assertEqual(evidence["quote"], quote)
        review = dispatch("research.evidence.review", {
            "workspace_id": self.workspace_id,
            "project_id": self.project_id,
            "id": self.research["id"],
            "reviewer": "Human reviewer",
            "decision": "accepted",
            "notes": "The excerpt and locator were checked.",
        })
        self.assertEqual(review["decision"], "accepted")

        context = build_agent_context(
            self.workspace_id, self.project_id,
            current_instruction="Use the promoted and reviewed source evidence.",
        )
        research = next(
            item for item in context["context"]["research"]
            if item["id"] == self.research["id"]
        )
        candidate = next(
            item for item in research["discovery_candidates"]
            if item["id"] == candidate_id
        )
        self.assertEqual(candidate["candidate_state"], "promoted")
        self.assertEqual(candidate["reference_id"], reference_id)
        self.assertEqual(candidate["trust_state"], "unverified_candidate")
        self.assertIn(reference_id, research["reference_ids"])
        self.assertEqual(research["source_captures"][0]["reference_id"], reference_id)
        self.assertEqual(research["claim_evidence"][0]["quote"], quote)
        self.assertEqual(research["human_review_state"], "current")
        self.assertEqual(research["human_review"]["decision"], "accepted")
        self.assertEqual(research["verification_state"], "assessment_only")
        self.assertNotIn(source_text, context["system_prompt"])


if __name__ == "__main__":
    unittest.main()
