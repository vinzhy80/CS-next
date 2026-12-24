import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.projects import create_project
from engine.evidence import is_snapshot_valid, is_provenance_snapshot_valid
from engine.workspace_library import create_workspace_reference, link_reference_to_project, update_workspace_reference
from engine.research import create_research_item, update_research_item
from engine.workspace_knowledge import (
    create_workspace_knowledge, get_workspace_knowledge,
    link_knowledge_to_project, list_project_knowledge,
    list_workspace_knowledge, unlink_knowledge_from_project,
    update_workspace_knowledge,
)
from engine.workspaces import WorkspaceError, create_workspace


class WorkspaceKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(Path(self.temp.name) / "workspaces")})
        self.env.start()
        self.workspace = create_workspace("Knowledge Lab")
        self.project = create_project(self.workspace["id"], "Research Project")
        self.other_project = create_project(self.workspace["id"], "Second Project")
        self.reference = create_workspace_reference(
            self.workspace["id"], "Primary source", source_url="https://example.org/source",
        )
        link_reference_to_project(self.workspace["id"], self.project["id"], self.reference["id"])
        self.research = create_research_item(
            self.workspace["id"], self.project["id"], "A sourced claim",
            assessment="Evidence supports the claim",
            reference_ids=[self.reference["id"]], verdict="supported",
        )

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_knowledge_is_curated_and_reusable_across_projects(self):
        knowledge = create_workspace_knowledge(
            self.workspace["id"], "Verified finding", "The sourced finding.",
            source_reference_ids=[self.reference["id"]], status="accepted",
            provenance={"project_id": self.project["id"], "research_id": self.research["id"]},
            tags=["verified"],
        )
        linked = link_knowledge_to_project(
            self.workspace["id"], self.other_project["id"], knowledge["id"]
        )
        self.assertEqual(linked["knowledge"]["id"], knowledge["id"])
        self.assertEqual(
            list_project_knowledge(self.workspace["id"], self.other_project["id"])[0]["knowledge"]["statement"],
            "The sourced finding.",
        )
        self.assertEqual(get_workspace_knowledge(self.workspace["id"], knowledge["id"])["status"], "accepted")
        self.assertEqual(len(list_workspace_knowledge(self.workspace["id"], status="accepted")), 1)

    def test_direct_workspace_reference_url_update_invalidates_media_inspection(self):
        update_workspace_reference(
            self.workspace["id"], self.reference["id"],
            analysis={"media_inspection": {
                "state": "prepared_for_multimodal_agent",
                "semantic_analysis_state": "not_started",
                "source": {"requested_url": "https://example.org/source"},
                "source_asset_id": "workspace-old-media",
            }},
        )
        updated = update_workspace_reference(
            self.workspace["id"], self.reference["id"],
            source_url="https://example.org/changed-source",
        )
        inspection = updated["analysis"]["media_inspection"]
        self.assertEqual(inspection["state"], "stale_source")
        self.assertEqual(inspection["source_asset_id"], "workspace-old-media")
        self.assertIn("different source", inspection["stale_reason"])

    def test_workspace_analysis_save_compare_and_swap_rejects_changed_source_url(self):
        update_workspace_reference(
            self.workspace["id"], self.reference["id"],
            source_url="https://example.org/changed",
        )
        with self.assertRaisesRegex(WorkspaceError, "berubah setelah inspeksi"):
            update_workspace_reference(
                self.workspace["id"], self.reference["id"],
                analysis={"analysis_state": "completed_by_agent"},
                expected_source_url="https://example.org/source",
            )

    def test_workspace_analysis_save_compare_and_swap_rejects_changed_inspection(self):
        update_workspace_reference(
            self.workspace["id"], self.reference["id"],
            analysis={"media_inspection": {"state": "prepared_for_multimodal_agent", "revision": 1}},
        )
        update_workspace_reference(
            self.workspace["id"], self.reference["id"],
            analysis={"media_inspection": {"state": "prepared_for_multimodal_agent", "revision": 2}},
        )
        with self.assertRaisesRegex(WorkspaceError, "Inspeksi media berubah"):
            update_workspace_reference(
                self.workspace["id"], self.reference["id"],
                analysis={"analysis_state": "completed_by_agent"},
                expected_source_url="https://example.org/source",
                expected_media_fingerprint="stale-inspection-fingerprint",
            )

    def test_direct_workspace_reference_type_update_invalidates_media_inspection(self):
        update_workspace_reference(
            self.workspace["id"], self.reference["id"],
            analysis={"media_inspection": {
                "state": "prepared_for_multimodal_agent",
                "source": {"requested_url": "https://example.org/source"},
                "source_reference_type": "website",
                "source_asset_id": "web-asset",
            }},
            status="analyzed",
        )
        updated = update_workspace_reference(
            self.workspace["id"], self.reference["id"],
            source_type="video",
        )
        inspection = updated["analysis"]["media_inspection"]
        self.assertEqual(inspection["state"], "stale_source")
        self.assertEqual(inspection["semantic_analysis_state"], "stale")
        self.assertEqual(updated["analysis"]["analysis_state"], "stale_source")
        self.assertEqual(updated["status"], "inbox")
        self.assertEqual(inspection["source_asset_id"], "web-asset")
        self.assertIn("different modality", inspection["stale_reason"])

    def test_knowledge_pins_reference_content_after_source_edit(self):
        knowledge = create_workspace_knowledge(
            self.workspace["id"], "Pinned finding", "A reusable sourced finding.",
            source_reference_ids=[self.reference["id"]], status="accepted",
            provenance={"project_id": self.project["id"], "research_id": self.research["id"]},
        )
        original = knowledge["source_snapshots"][0]
        pinned_research = knowledge["provenance_snapshot"]
        self.assertTrue(is_provenance_snapshot_valid(pinned_research))
        self.assertEqual(original["source"]["title"], "Primary source")
        self.assertTrue(is_snapshot_valid(original))
        corrupted = {**original, "source": {**original["source"], "title": "tampered"}}
        self.assertFalse(is_snapshot_valid(corrupted))
        from engine.workspace_library import update_workspace_reference
        update_workspace_reference(
            self.workspace["id"], self.reference["id"],
            title="Edited source title", notes="Changed later",
        )
        update_research_item(
            self.workspace["id"], self.project["id"], self.research["id"],
            assessment="Research revised after Knowledge curation", verdict="contradicted",
        )
        still_pinned = get_workspace_knowledge(self.workspace["id"], knowledge["id"])
        self.assertEqual(still_pinned["provenance_snapshot"]["content_sha256"], pinned_research["content_sha256"])
        self.assertEqual(still_pinned["provenance_snapshot"]["research"]["assessment"], "Evidence supports the claim")
        metadata_edit = update_workspace_knowledge(
            self.workspace["id"], knowledge["id"], title="Still accepted from pinned evidence",
        )
        self.assertEqual(metadata_edit["status"], "accepted")
        self.assertEqual(still_pinned["source_snapshots"][0]["source"]["title"], "Primary source")
        self.assertEqual(still_pinned["source_snapshots"][0]["content_sha256"], original["content_sha256"])
        refreshed = update_workspace_knowledge(
            self.workspace["id"], knowledge["id"],
            source_reference_ids=[self.reference["id"]],
        )
        self.assertEqual(refreshed["source_snapshots"][0]["source"]["title"], "Edited source title")
        self.assertNotEqual(refreshed["source_snapshots"][0]["content_sha256"], original["content_sha256"])

    def test_accepted_knowledge_requires_workspace_reference_sources(self):
        with self.assertRaisesRegex(WorkspaceError, "wajib memiliki sumber"):
            create_workspace_knowledge(
                self.workspace["id"], "Unsupported", "No sources",
                source_reference_ids=[], status="accepted",
            )

    def test_research_provenance_requires_all_research_sources(self):
        with self.assertRaisesRegex(WorkspaceError, "Semua Referensi Research"):
            create_workspace_knowledge(
                self.workspace["id"], "Incomplete provenance", "Finding",
                source_reference_ids=[],
                provenance={"project_id": self.project["id"], "research_id": self.research["id"]},
            )

    def test_knowledge_update_preserves_source_requirements(self):
        knowledge = create_workspace_knowledge(
            self.workspace["id"], "Candidate", "Finding",
            source_reference_ids=[self.reference["id"]],
        )
        updated = update_workspace_knowledge(
            self.workspace["id"], knowledge["id"], status="accepted", title="Accepted finding"
        )
        self.assertEqual(updated["status"], "accepted")
        self.assertEqual(updated["title"], "Accepted finding")
        with self.assertRaises(WorkspaceError):
            update_workspace_knowledge(
                self.workspace["id"], knowledge["id"], source_reference_ids=[]
            )

    def test_contradicted_research_cannot_be_promoted_to_accepted_knowledge(self):
        contradicted = create_research_item(
            self.workspace["id"], self.project["id"], "A contradicted claim",
            assessment="The source contradicts this claim",
            reference_ids=[self.reference["id"]], verdict="contradicted",
        )
        candidate = create_workspace_knowledge(
            self.workspace["id"], "Candidate", "Claim under review",
            source_reference_ids=[self.reference["id"]],
            provenance={"project_id": self.project["id"], "research_id": contradicted["id"]},
        )
        with self.assertRaisesRegex(WorkspaceError, "supported atau mixed"):
            update_workspace_knowledge(
                self.workspace["id"], candidate["id"], status="accepted"
            )

    def test_unlink_removes_only_project_link(self):
        knowledge = create_workspace_knowledge(
            self.workspace["id"], "Reusable", "Finding",
            source_reference_ids=[self.reference["id"]],
        )
        link_knowledge_to_project(self.workspace["id"], self.other_project["id"], knowledge["id"])
        unlink_knowledge_from_project(self.workspace["id"], self.other_project["id"], knowledge["id"])
        self.assertEqual(list_project_knowledge(self.workspace["id"], self.other_project["id"]), [])
        self.assertEqual(get_workspace_knowledge(self.workspace["id"], knowledge["id"])["id"], knowledge["id"])


if __name__ == "__main__":
    unittest.main()
