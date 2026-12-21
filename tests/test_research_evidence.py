import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.agent_context import build_agent_context
from engine.projects import create_project
from engine.references import create_reference
from engine.research import (
    add_claim_evidence, assess_capture_quality, capture_research_source, create_research_item,
    get_research_item, get_research_review_state, review_research_evidence, assess_research_source, summarize_claim_corroboration,
)
from engine.workspaces import WorkspaceError, create_workspace


class ResearchEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(Path(self.temp.name) / "workspaces")
        })
        self.env.start()
        self.workspace = create_workspace("Evidence workspace")
        self.project = create_project(self.workspace["id"], "Evidence project")
        self.reference = create_reference(
            self.workspace["id"], self.project["id"], "Source",
            source_url="https://example.org/source",
        )
        self.item = create_research_item(
            self.workspace["id"], self.project["id"], "A testable claim",
            reference_ids=[self.reference["id"]],
        )

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_discovery_candidates_are_separate_from_captures(self):
        from engine.research import record_research_discovery
        wid, pid, rid = self.workspace["id"], self.project["id"], self.item["id"]
        result = record_research_discovery(wid, pid, rid, "test topic", "provider.demo", [{
            "url": "https://Example.org/story#section", "title": "A reported story",
            "snippet": "Search snippet only", "publisher": "Example Publisher",
            "provider_result_id": "r-1",
        }])
        self.assertEqual(result["accepted_count"], 1)
        loaded = get_research_item(wid, pid, rid)
        self.assertEqual(len(loaded["discovery_candidates"]), 1)
        self.assertEqual(loaded["discovery_candidates"][0]["canonical_url"], "https://example.org/story")
        self.assertEqual(loaded.get("captures", []), [])
        self.assertEqual(loaded.get("evidence", []), [])

    def test_discovery_deduplicates_url_and_preserves_provider_provenance(self):
        from engine.research import record_research_discovery
        wid, pid, rid = self.workspace["id"], self.project["id"], self.item["id"]
        first = record_research_discovery(wid, pid, rid, "query one", "provider.a", [{
            "url": "https://example.org/a", "title": "First title", "provider_result_id": "1"
        }])
        second = record_research_discovery(wid, pid, rid, "query two", "provider.b", [{
            "url": "https://example.org/a#fragment", "title": "Updated title", "provider_result_id": "2"
        }])
        loaded = get_research_item(wid, pid, rid)
        self.assertEqual(first["candidate_ids"][0], second["candidate_ids"][0])
        self.assertEqual(len(loaded["discovery_candidates"]), 1)
        self.assertEqual(len(loaded["discovery_candidates"][0]["discovery_sources"]), 2)
        self.assertEqual(loaded["discovery_candidates"][0]["title"], "Updated title")

    def test_discovery_candidate_promotes_to_linked_reference_without_capture(self):
        from engine.research import record_research_discovery, promote_research_discovery_candidate
        from engine.references import list_references
        wid, pid, rid = self.workspace["id"], self.project["id"], self.item["id"]
        found = record_research_discovery(wid, pid, rid, "topic", "provider.demo", [{
            "url": "https://example.org/discovered-story", "title": "Discovered story",
            "snippet": "Unverified search snippet", "publisher": "Example Publisher",
            "provider_result_id": "candidate-1",
        }])
        candidate_id = found["candidate_ids"][0]
        promoted = promote_research_discovery_candidate(wid, pid, rid, candidate_id)
        loaded = get_research_item(wid, pid, rid)
        self.assertEqual(promoted["candidate"]["candidate_state"], "promoted")
        self.assertEqual(promoted["candidate"]["reference_id"], promoted["reference"]["id"])
        self.assertIn(promoted["reference"]["id"], loaded["reference_ids"])
        self.assertEqual(promoted["reference"]["source_url"], "https://example.org/discovered-story")
        self.assertEqual(loaded.get("captures", []), [])
        self.assertEqual(loaded.get("evidence", []), [])
        self.assertEqual(len([item for item in list_references(wid, pid) if item["source_url"] == "https://example.org/discovered-story"]), 1)

    def test_discovery_candidate_promotion_is_idempotent_and_rejects_foreign_candidate(self):
        from engine.research import record_research_discovery, promote_research_discovery_candidate
        wid, pid, rid = self.workspace["id"], self.project["id"], self.item["id"]
        found = record_research_discovery(wid, pid, rid, "topic", "provider.demo", [{
            "url": "https://example.org/another-story", "title": "Another story",
        }])
        candidate_id = found["candidate_ids"][0]
        other = create_research_item(wid, pid, "Different claim")
        with self.assertRaises(WorkspaceError):
            promote_research_discovery_candidate(wid, pid, other["id"], candidate_id)
        first = promote_research_discovery_candidate(wid, pid, rid, candidate_id)
        second = promote_research_discovery_candidate(wid, pid, rid, candidate_id)
        self.assertEqual(first["reference"]["id"], second["reference"]["id"])
        self.assertEqual(len(get_research_item(wid, pid, rid)["reference_ids"]), 2)

    def test_discovery_rejects_non_http_and_private_ip_urls(self):
        from engine.research import record_research_discovery
        wid, pid, rid = self.workspace["id"], self.project["id"], self.item["id"]
        for url in ("file:///etc/passwd", "http://127.0.0.1/private", "https://user:pass@example.org/"):
            with self.subTest(url=url), self.assertRaises(WorkspaceError):
                record_research_discovery(wid, pid, rid, "query", "provider", [{"url": url, "title": "Unsafe"}])
    @patch("engine.source_capture.capture_source")
    def test_capture_persists_text_and_metadata(self, fetch):
        fetch.return_value = {
            "schema_version": 1, "requested_url": "https://example.org/source",
            "final_url": "https://example.org/source", "http_status": 200,
            "content_type": "text/html", "charset": "utf-8", "title": "Source",
            "text": "The captured source says exactly this.",
            "text_sha256": hashlib.sha256(b"The captured source says exactly this.").hexdigest(), "body_bytes": 40,
            "captured_at": "2026-12-20T00:00:00+00:00", "duration_ms": 1,
            "capture_state": "captured", "verification_state": "not_verified",
        }
        capture_research_source(
            self.workspace["id"], self.project["id"], self.item["id"],
            self.reference["id"],
        )
        loaded = get_research_item(
            self.workspace["id"], self.project["id"], self.item["id"]
        )
        self.assertEqual(loaded["captures"][0]["text"],
                         "The captured source says exactly this.")
        self.assertEqual(loaded["verification_state"], "assessment_only")
        quality = loaded["captures"][0]["quality_assessment"]
        self.assertEqual(quality["method"], "capture_metadata_heuristic_v1")
        self.assertIn("Tidak menilai reputasi penerbit", quality["limitations"][1])
        self.assertEqual({item["code"]: item["status"] for item in quality["signals"]}["https_transport"], "pass")

    @patch("engine.source_capture.capture_source")
    def test_failed_capture_attempt_is_persisted(self, fetch):
        fetch.side_effect = ValueError("Remote source timed out")
        wid, pid, rid, refid = (self.workspace["id"], self.project["id"],
                                self.item["id"], self.reference["id"])
        with self.assertRaisesRegex(WorkspaceError, "timed out"):
            capture_research_source(wid, pid, rid, refid)
        loaded = get_research_item(wid, pid, rid)
        self.assertEqual(loaded["capture_attempts"][-1]["reference_id"], refid)
        self.assertEqual(loaded["capture_attempts"][-1]["state"], "failed")
        self.assertIn("timed out", loaded["capture_attempts"][-1]["error"])
        self.assertEqual(loaded.get("captures", []), [])

    @patch("engine.source_capture.capture_source")
    def test_failed_recapture_preserves_previous_valid_capture(self, fetch):
        text = "Previously captured source text."
        fetch.side_effect = [{
            "text": text,
            "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "capture_state": "captured",
        }, ValueError("Temporary upstream failure")]
        wid, pid, rid, refid = (self.workspace["id"], self.project["id"],
                                self.item["id"], self.reference["id"])
        capture_research_source(wid, pid, rid, refid)
        with self.assertRaisesRegex(WorkspaceError, "upstream failure"):
            capture_research_source(wid, pid, rid, refid)
        loaded = get_research_item(wid, pid, rid)
        self.assertEqual(len(loaded["captures"]), 1)
        self.assertEqual(loaded["captures"][0]["text"], text)
        self.assertEqual([item["state"] for item in loaded["capture_attempts"]],
                         ["captured", "failed"])
    @patch("engine.source_capture.capture_source")
    def test_exact_excerpt_locator_and_human_review_revision(self, fetch):
        fetch.return_value = {
            "schema_version": 1, "requested_url": "https://example.org/source",
            "final_url": "https://example.org/source", "http_status": 200,
            "content_type": "text/plain", "charset": "utf-8", "title": "",
            "text": "Opening. Exact supporting sentence. Closing.",
            "text_sha256": hashlib.sha256(b"Opening. Exact supporting sentence. Closing.").hexdigest(), "body_bytes": 45,
            "captured_at": "2026-12-20T00:00:00+00:00", "duration_ms": 1,
            "capture_state": "captured", "verification_state": "not_verified",
        }
        wid, pid, rid, refid = (self.workspace["id"], self.project["id"],
                                self.item["id"], self.reference["id"])
        capture_research_source(wid, pid, rid, refid)
        evidence = add_claim_evidence(
            wid, pid, rid, refid, "Exact supporting sentence.",
            relation="supports",
        )
        self.assertEqual(evidence["locator"]["start"], 9)
        self.assertEqual(evidence["locator"]["end"], 35)
        review_research_evidence(
            wid, pid, rid, reviewer="Human reviewer", decision="accepted",
        )
        self.assertEqual(get_research_review_state(get_research_item(wid, pid, rid)),
                         "current")

    @patch("engine.source_capture.capture_source")
    def test_evidence_must_be_exact_source_excerpt(self, fetch):
        fetch.return_value = {
            "text": "Original sentence.", "text_sha256": hashlib.sha256(b"Original sentence.").hexdigest(),
            "capture_state": "captured",
        }
        wid, pid, rid, refid = (self.workspace["id"], self.project["id"],
                                self.item["id"], self.reference["id"])
        capture_research_source(wid, pid, rid, refid)
        with self.assertRaises(WorkspaceError):
            add_claim_evidence(wid, pid, rid, refid, "Paraphrased sentence")

    @patch("engine.source_capture.capture_source")
    def test_claim_edit_makes_existing_human_review_stale(self, fetch):
        from engine.research import update_research_item
        fetch.return_value = {
            "text": "A directly quoted sentence.", "text_sha256": hashlib.sha256(b"A directly quoted sentence.").hexdigest(),
            "capture_state": "captured",
        }
        wid, pid, rid, refid = (self.workspace["id"], self.project["id"],
                                self.item["id"], self.reference["id"])
        capture_research_source(wid, pid, rid, refid)
        add_claim_evidence(wid, pid, rid, refid, "A directly quoted sentence.")
        review_research_evidence(
            wid, pid, rid, reviewer="Reviewer", decision="accepted",
        )
        update_research_item(wid, pid, rid, claim="A materially changed claim")
        self.assertEqual(get_research_review_state(get_research_item(wid, pid, rid)),
                         "stale")


    @patch("engine.source_capture.capture_source")
    def test_capture_rejects_incorrect_text_digest(self, fetch):
        fetch.return_value = {
            "text": "Captured but digest is wrong.", "text_sha256": "0" * 64,
            "capture_state": "captured",
        }
        with self.assertRaises(WorkspaceError):
            capture_research_source(
                self.workspace["id"], self.project["id"], self.item["id"],
                self.reference["id"],
            )

    @patch("engine.source_capture.capture_source")
    def test_tampered_capture_makes_review_stale_and_blocks_new_evidence(self, fetch):
        text = "Original captured sentence."
        fetch.return_value = {
            "text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "capture_state": "captured",
        }
        wid, pid, rid, refid = (self.workspace["id"], self.project["id"],
                                self.item["id"], self.reference["id"])
        capture_research_source(wid, pid, rid, refid)
        add_claim_evidence(wid, pid, rid, refid, text)
        review_research_evidence(wid, pid, rid, reviewer="Reviewer", decision="accepted")
        record = get_research_item(wid, pid, rid)
        record["captures"][0]["text"] = "Tampered captured sentence."
        from engine.research import _write, _root, _path
        _write(_root(wid, pid), _path(wid, pid, rid), record)
        corrupted = get_research_item(wid, pid, rid)
        self.assertEqual(get_research_review_state(corrupted), "stale")
        with self.assertRaises(WorkspaceError):
            add_claim_evidence(wid, pid, rid, refid, "Tampered captured sentence.")

    @patch("engine.source_capture.capture_source")
    def test_non_string_evidence_enums_return_domain_errors(self, fetch):
        text = "Evidence sentence."
        fetch.return_value = {
            "text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "capture_state": "captured",
        }
        wid, pid, rid, refid = (self.workspace["id"], self.project["id"],
                                self.item["id"], self.reference["id"])
        capture_research_source(wid, pid, rid, refid)
        with self.assertRaises(WorkspaceError):
            add_claim_evidence(wid, pid, rid, refid, text, relation=[])
        add_claim_evidence(wid, pid, rid, refid, text)
        with self.assertRaises(WorkspaceError):
            review_research_evidence(
                wid, pid, rid, reviewer="Reviewer", decision=[],
            )

    @patch("engine.source_capture.capture_source")
    def test_agent_context_suppresses_tampered_research_evidence(self, fetch):
        text = "Evidence that should not reach the agent."
        fetch.return_value = {
            "text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "capture_state": "captured",
        }
        wid, pid, rid, refid = (self.workspace["id"], self.project["id"],
                                self.item["id"], self.reference["id"])
        capture_research_source(wid, pid, rid, refid)
        add_claim_evidence(wid, pid, rid, refid, text)
        review_research_evidence(
            wid, pid, rid, reviewer="Reviewer", decision="accepted",
        )
        record = get_research_item(wid, pid, rid)
        record["captures"][0]["text"] = "Altered text."
        from engine.research import _write, _root, _path
        _write(_root(wid, pid), _path(wid, pid, rid), record)

        context = build_agent_context(
            wid, pid, current_instruction="Use available research carefully",
        )
        research_context = next(
            item for item in context["context"]["research"] if item["id"] == rid
        )
        self.assertEqual(research_context["source_integrity_state"], "invalid")
        self.assertEqual(research_context["human_review_state"], "stale")
        self.assertEqual(research_context["source_captures"], [])
        self.assertEqual(research_context["claim_evidence"], [])

    @patch("engine.source_capture.capture_source")
    def test_agent_context_exposes_capture_quality_signals(self, fetch):
        text = "A captured source with enough detail."
        fetch.return_value = {
            "requested_url": "https://example.org/source",
            "final_url": "https://example.org/source",
            "http_status": 200, "title": "Source title",
            "text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "capture_state": "captured",
        }
        wid, pid, rid, refid = (self.workspace["id"], self.project["id"], self.item["id"], self.reference["id"])
        capture_research_source(wid, pid, rid, refid)
        context = build_agent_context(wid, pid, current_instruction="Assess source")
        item = next(value for value in context["context"]["research"] if value["id"] == rid)
        quality = item["source_captures"][0]["quality_assessment"]
        self.assertEqual(quality["method"], "capture_metadata_heuristic_v1")
        self.assertIn("https_transport", [signal["code"] for signal in quality["signals"]])
        self.assertTrue(quality["limitations"])

    def test_corroboration_counts_distinct_groups_and_flags_opposing_evidence(self):
        source_texts = {"a": "a", "b": "b", "c": "c"}
        digests = {
            key: hashlib.sha256(value.encode("utf-8")).hexdigest()
            for key, value in source_texts.items()
        }
        record = {"captures": [{"reference_id": key, "capture_state": "captured", "text_sha256": digests[key], "text": value} for key, value in source_texts.items()],
                  "source_assessments": [{"reference_id": "a", "capture_text_sha256": digests["a"], "relationship": "independent", "independence_group": "wire-1"},
                                         {"reference_id": "b", "capture_text_sha256": digests["b"], "relationship": "independent", "independence_group": "wire-1"},
                                         {"reference_id": "c", "capture_text_sha256": digests["c"], "relationship": "independent", "independence_group": "publisher-2"}],
                  "evidence": [{"reference_id": "a", "relation": "supports", "source_text_sha256": digests["a"]},
                               {"reference_id": "b", "relation": "supports", "source_text_sha256": digests["b"]},
                               {"reference_id": "c", "relation": "refutes", "source_text_sha256": digests["c"]}]}
        summary = summarize_claim_corroboration(record)
        self.assertEqual(summary["independent_support_group_count"], 1)
        self.assertEqual(summary["independent_refute_group_count"], 1)
        self.assertEqual(summary["independent_support_groups"], ["wire-1"])
        self.assertTrue(summary["conflict"])

    def test_corroboration_excludes_syndicated_and_stale_assessments(self):
        digest = "d" * 64
        record = {"captures": [{"reference_id": "ref", "capture_state": "captured", "text_sha256": digest, "text": "text"}],
                  "source_assessments": [{"reference_id": "ref", "capture_text_sha256": digest, "relationship": "syndicated", "independence_group": "wire"}],
                  "evidence": [{"reference_id": "ref", "relation": "supports", "source_text_sha256": digest}]}
        summary = summarize_claim_corroboration(record)
        self.assertEqual(summary["state"], "insufficient_independence_metadata")
        self.assertEqual(summary["unclassified_evidence_count"], 1)
        record["source_assessments"][0]["relationship"] = "independent"
        record["source_assessments"][0]["capture_text_sha256"] = "e" * 64
        self.assertEqual(summarize_claim_corroboration(record)["independent_support_group_count"], 0)

    @patch("engine.source_capture.capture_source")
    def test_agent_context_exposes_independent_corroboration_summary(self, fetch):
        text = "The report directly supports the research claim."
        fetch.return_value = {"text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest(), "capture_state": "captured"}
        wid, pid, rid, refid = self.workspace["id"], self.project["id"], self.item["id"], self.reference["id"]
        capture_research_source(wid, pid, rid, refid)
        add_claim_evidence(wid, pid, rid, refid, text, relation="supports")
        assess_research_source(wid, pid, rid, refid, reviewer="Editor", relationship="independent", independence_group="primary-report-1")
        context = build_agent_context(wid, pid, current_instruction="Assess corroboration")
        item = next(value for value in context["context"]["research"] if value["id"] == rid)
        summary = item["corroboration_summary"]
        self.assertEqual(summary["independent_support_group_count"], 1)
        self.assertEqual(summary["independent_support_groups"], ["primary-report-1"])
        self.assertFalse(summary["conflict"])
    @patch("engine.source_capture.capture_source")
    def test_source_assessment_is_explicit_and_bound_to_capture_revision(self, fetch):
        text = "Captured source text for editorial assessment."
        fetch.return_value = {"text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest(), "capture_state": "captured"}
        wid, pid, rid, refid = self.workspace["id"], self.project["id"], self.item["id"], self.reference["id"]
        capture_research_source(wid, pid, rid, refid)
        assessment = assess_research_source(wid, pid, rid, refid, reviewer="Editor",
            publisher_name="Example Publisher", source_role="secondary",
            independence_group="wire-report-2026-01", relationship="syndicated", methodology="partial")
        self.assertEqual(assessment["assessment_kind"], "human_editorial_observation")
        self.assertEqual(assessment["relationship"], "syndicated")
        loaded = get_research_item(wid, pid, rid)
        self.assertEqual(loaded["source_assessments"][0]["capture_text_sha256"], loaded["captures"][0]["text_sha256"])
        with self.assertRaises(WorkspaceError):
            assess_research_source(wid, pid, rid, refid, reviewer="Editor", relationship="maybe")

    @patch("engine.source_capture.capture_source")
    def test_source_assessment_requires_capture_and_recapture_invalidates_it(self, fetch):
        wid, pid, rid, refid = self.workspace["id"], self.project["id"], self.item["id"], self.reference["id"]
        with self.assertRaises(WorkspaceError):
            assess_research_source(wid, pid, rid, refid, reviewer="Editor")
        first, second = "First captured revision.", "Second captured revision."
        fetch.side_effect = [
            {"text": first, "text_sha256": hashlib.sha256(first.encode()).hexdigest(), "capture_state": "captured"},
            {"text": second, "text_sha256": hashlib.sha256(second.encode()).hexdigest(), "capture_state": "captured"},
        ]
        capture_research_source(wid, pid, rid, refid)
        assess_research_source(wid, pid, rid, refid, reviewer="Editor")
        capture_research_source(wid, pid, rid, refid)
        self.assertEqual(get_research_item(wid, pid, rid).get("source_assessments", []), [])

    def test_invalid_reference_id_inputs_raise_workspace_errors(self):
        with self.assertRaises(WorkspaceError):
            create_research_item(
                self.workspace["id"], self.project["id"], "Invalid sources",
                reference_ids="",
            )
        with self.assertRaises(WorkspaceError):
            add_claim_evidence(
                self.workspace["id"], self.project["id"], self.item["id"],
                123, "Any quote",
            )

    @patch("engine.source_capture.capture_source")
    def test_malformed_capture_record_does_not_crash_agent_context(self, fetch):
        text = "A valid source excerpt."
        fetch.return_value = {
            "text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "capture_state": "captured",
        }
        wid, pid, rid, refid = (self.workspace["id"], self.project["id"],
                                self.item["id"], self.reference["id"])
        capture_research_source(wid, pid, rid, refid)
        add_claim_evidence(wid, pid, rid, refid, text)
        review_research_evidence(
            wid, pid, rid, reviewer="Reviewer", decision="accepted",
        )
        record = get_research_item(wid, pid, rid)
        record["captures"][0] = "malformed-capture"
        from engine.research import _write, _root, _path
        _write(_root(wid, pid), _path(wid, pid, rid), record)
        corrupted = get_research_item(wid, pid, rid)
        self.assertEqual(get_research_review_state(corrupted), "stale")
        context = build_agent_context(
            wid, pid, current_instruction="Check the research record",
        )
        research_context = next(
            item for item in context["context"]["research"] if item["id"] == rid
        )
        self.assertEqual(research_context["source_integrity_state"], "invalid")
        self.assertEqual(research_context["claim_evidence"], [])

if __name__ == "__main__":
    unittest.main()
