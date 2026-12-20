import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.projects import create_project
from engine.references import create_reference
from engine.research import (
    add_claim_evidence, capture_research_source, create_research_item,
    get_research_item, get_research_review_state, review_research_evidence,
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

    @patch("engine.source_capture.capture_source")
    def test_capture_persists_text_and_metadata(self, fetch):
        fetch.return_value = {
            "schema_version": 1, "requested_url": "https://example.org/source",
            "final_url": "https://example.org/source", "http_status": 200,
            "content_type": "text/html", "charset": "utf-8", "title": "Source",
            "text": "The captured source says exactly this.",
            "text_sha256": "a" * 64, "body_bytes": 40,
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

    @patch("engine.source_capture.capture_source")
    def test_exact_excerpt_locator_and_human_review_revision(self, fetch):
        fetch.return_value = {
            "schema_version": 1, "requested_url": "https://example.org/source",
            "final_url": "https://example.org/source", "http_status": 200,
            "content_type": "text/plain", "charset": "utf-8", "title": "",
            "text": "Opening. Exact supporting sentence. Closing.",
            "text_sha256": "b" * 64, "body_bytes": 45,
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
        self.assertEqual(evidence["locator"]["end"], 36)
        review_research_evidence(
            wid, pid, rid, reviewer="Human reviewer", decision="accepted",
        )
        self.assertEqual(get_research_review_state(get_research_item(wid, pid, rid)),
                         "current")

    @patch("engine.source_capture.capture_source")
    def test_evidence_must_be_exact_source_excerpt(self, fetch):
        fetch.return_value = {
            "text": "Original sentence.", "text_sha256": "c" * 64,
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
            "text": "A directly quoted sentence.", "text_sha256": "d" * 64,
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


if __name__ == "__main__":
    unittest.main()
