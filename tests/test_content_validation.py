import unittest

from engine.content_validation import validate_content_payload
from engine.workspaces import WorkspaceError


class ContentValidationTests(unittest.TestCase):
    def test_brief_reports_missing_core_context(self):
        result = validate_content_payload("brief", {"objective": "Explain a topic"})
        self.assertEqual(result["status"], "needs_review")
        check = next(item for item in result["checks"] if item["id"] == "brief.required_context")
        self.assertIn("audience", check["detail"])

    def test_complete_brief_is_ready_for_review_not_approved(self):
        result = validate_content_payload("brief", {
            "objective": "Explain a topic", "audience": "Beginners",
            "format": "short video", "channel": "YouTube",
        })
        self.assertEqual(result["status"], "ready_for_review")
        self.assertTrue(any("bukan persetujuan final" in item for item in result["limitations"]))

    def test_scene_plan_requires_scene_objects_and_checks_timing(self):
        invalid = validate_content_payload("scene_plan", {"scenes": ["not an object"]})
        self.assertEqual(invalid["status"], "invalid")
        valid = validate_content_payload("scene_plan", {
            "target_duration_seconds": 30,
            "scenes": [
                {"visual": "Opening", "duration_seconds": 10},
                {"visual": "Middle", "duration_seconds": 10},
                {"visual": "Ending", "duration_seconds": 10},
            ],
        })
        self.assertEqual(valid["status"], "ready_for_review")

    def test_research_claims_without_evidence_are_flagged(self):
        result = validate_content_payload("research_synthesis", {
            "claims": [{"text": "A claim"}, {"text": "Another claim", "evidence_ids": ["ev-1"]}]
        })
        self.assertEqual(result["summary"]["warnings"], 1)

    def test_media_rights_are_never_assumed_cleared(self):
        result = validate_content_payload("media_plan", {
            "assets": [{"name": "clip.mp4"}, {"name": "photo.jpg", "rights_status": "cleared"}]
        })
        check = next(item for item in result["checks"] if item["id"] == "media.rights_review")
        self.assertEqual(check["status"], "warning")
        self.assertIn("bukan clearance hukum", check["detail"])
        with_evidence = validate_content_payload("media_plan", {
            "assets": [{"name": "licensed.jpg", "rights_status": "licensed", "license_url": "https://example.org/license"}]
        })
        evidenced = next(item for item in with_evidence["checks"] if item["id"] == "media.rights_review")
        self.assertEqual(evidenced["status"], "pass")

    def test_rejects_invalid_and_oversized_payloads(self):
        with self.assertRaises(WorkspaceError):
            validate_content_payload("unknown", {})
        with self.assertRaises(WorkspaceError):
            validate_content_payload("brief", {"text": "x" * 300_000})


if __name__ == "__main__":
    unittest.main()
