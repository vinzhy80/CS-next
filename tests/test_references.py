import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.projects import create_project
from engine.references import create_reference, get_reference, list_references, update_reference
from engine.research import create_research_item, get_research_item, update_research_item
from engine.workspace_library import link_reference_to_project, list_workspace_references, is_reference_linked, unlink_reference_from_project
from engine.workspaces import WorkspaceError, create_workspace




def _unlink_reference_process(workspace_id, project_id, reference_id, barrier, queue):
    try:
        barrier.wait(10)
        unlink_reference_from_project(workspace_id, project_id, reference_id)
        queue.put(("unlinked", ""))
    except Exception as exc:
        queue.put(("blocked", str(exc)))


def _remove_research_source_process(workspace_id, project_id, research_id, barrier, queue):
    try:
        barrier.wait(10)
        update_research_item(
            workspace_id, project_id, research_id,
            reference_ids=[], verdict="unverified",
        )
        queue.put(("updated", ""))
    except Exception as exc:
        queue.put(("error", str(exc)))

class ReferencePersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Reference Lab")
        self.project = create_project(self.workspace["id"], "Research Short")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_create_get_and_list_reference(self):
        item = create_reference(
            self.workspace["id"], self.project["id"], "Official source",
            source_url="https://example.org/report", source_type="article",
            creator="Research Institute", notes="Primary source",
            tags=["research", "official"],
        )
        loaded = get_reference(self.workspace["id"], self.project["id"], item["id"])
        self.assertEqual(loaded["title"], "Official source")
        self.assertEqual(loaded["source_type"], "article")
        self.assertEqual(loaded["tags"], ["research", "official"])
        self.assertEqual([row["id"] for row in list_references(self.workspace["id"], self.project["id"])], [item["id"]])

    def test_cannot_unlink_reference_used_by_research(self):
        item = create_reference(self.workspace["id"], self.project["id"], "Evidence source")
        research = create_research_item(
            self.workspace["id"], self.project["id"], "A claim",
            reference_ids=[item["id"]], verdict="supported",
        )
        from engine.workspace_library import unlink_reference_from_project
        with self.assertRaisesRegex(WorkspaceError, "masih digunakan oleh Research"):
            unlink_reference_from_project(self.workspace["id"], self.project["id"], item["id"])
        update_research_item(
            self.workspace["id"], self.project["id"], research["id"],
            reference_ids=[], verdict="unverified",
        )
        unlink_reference_from_project(self.workspace["id"], self.project["id"], item["id"])
        self.assertEqual(list_references(self.workspace["id"], self.project["id"]), [])

    def test_concurrent_research_source_removal_and_reference_unlink_are_serialized(self):
        item = create_reference(self.workspace["id"], self.project["id"], "Race source")
        research = create_research_item(
            self.workspace["id"], self.project["id"], "Claim",
            reference_ids=[item["id"]], verdict="supported",
        )
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        queue = context.Queue()
        processes = [
            context.Process(target=_unlink_reference_process, args=(
                self.workspace["id"], self.project["id"], item["id"], barrier, queue,
            )),
            context.Process(target=_remove_research_source_process, args=(
                self.workspace["id"], self.project["id"], research["id"], barrier, queue,
            )),
        ]
        for process in processes:
            process.start()
        for process in processes:
            process.join(20)
            self.assertEqual(process.exitcode, 0)
        results = [queue.get(timeout=3)[0] for _ in processes]
        self.assertIn("updated", results)
        self.assertEqual(results.count("blocked") + results.count("unlinked"), 1)
        self.assertEqual(
            is_reference_linked(self.workspace["id"], self.project["id"], item["id"]),
            "unlinked" not in results,
        )
        self.assertEqual(
            get_research_item(self.workspace["id"], self.project["id"], research["id"])["reference_ids"],
            [],
        )

    def test_reference_is_isolated_to_project(self):
        other_project = create_project(self.workspace["id"], "Another video")
        item = create_reference(self.workspace["id"], self.project["id"], "Private source")
        self.assertEqual(list_references(self.workspace["id"], other_project["id"]), [])
        with self.assertRaises(WorkspaceError):
            get_reference(self.workspace["id"], other_project["id"], item["id"])

    def test_workspace_reference_can_be_reused_by_another_project(self):
        other_project = create_project(self.workspace["id"], "Second project")
        item = create_reference(self.workspace["id"], self.project["id"], "Shared source")
        self.assertEqual(len(list_workspace_references(self.workspace["id"])), 1)
        self.assertEqual(list_references(self.workspace["id"], other_project["id"]), [])
        linked = link_reference_to_project(self.workspace["id"], other_project["id"], item["id"])
        self.assertEqual(linked["reference"]["id"], item["id"])
        self.assertEqual(
            [row["id"] for row in list_references(self.workspace["id"], other_project["id"])],
            [item["id"]],
        )
        self.assertEqual(
            get_reference(self.workspace["id"], other_project["id"], item["id"])["title"],
            "Shared source",
        )

    def test_reference_is_isolated_to_workspace(self):
        other_workspace = create_workspace("Other workspace")
        other_project = create_project(other_workspace["id"], "Other project")
        item = create_reference(self.workspace["id"], self.project["id"], "Private source")
        with self.assertRaises(WorkspaceError):
            get_reference(other_workspace["id"], other_project["id"], item["id"])

    def test_changing_reference_url_invalidates_prepared_media_immediately(self):
        item = create_reference(
            self.workspace["id"], self.project["id"], "Captured source",
            source_url="https://example.org/old.mp4", source_type="video",
        )
        update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            analysis={
                "media_inspection": {
                    "state": "prepared_for_multimodal_agent",
                    "semantic_analysis_state": "not_started",
                    "source": {"requested_url": "https://example.org/old.mp4"},
                    "source_asset_id": "old-video-asset",
                },
            },
        )
        updated = update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            source_url="https://example.org/new.mp4",
        )
        inspection = updated["analysis"]["media_inspection"]
        self.assertEqual(inspection["state"], "stale_source")
        self.assertEqual(inspection["source_asset_id"], "old-video-asset")
        self.assertIn("different source", inspection["stale_reason"])

    def test_changing_reference_url_invalidates_legacy_inspection_without_provenance(self):
        item = create_reference(
            self.workspace["id"], self.project["id"], "Legacy source",
            source_url="https://example.org/old.mp4", source_type="video",
        )
        update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            analysis={
                "media_inspection": {
                    "state": "prepared_for_multimodal_agent",
                    "semantic_analysis_state": "not_started",
                    "source_asset_id": "legacy-video-asset",
                },
            },
        )
        updated = update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            source_url="https://example.org/new.mp4",
        )
        inspection = updated["analysis"]["media_inspection"]
        self.assertEqual(inspection["state"], "stale_source")
        self.assertEqual(inspection["source_asset_id"], "legacy-video-asset")
        self.assertIn("provenance", inspection["stale_reason"])

    def test_analysis_save_compare_and_swap_rejects_changed_source_url(self):
        item = create_reference(
            self.workspace["id"], self.project["id"], "Concurrent source",
            source_url="https://example.org/old.mp4",
        )
        update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            source_url="https://example.org/new.mp4",
        )
        with self.assertRaisesRegex(WorkspaceError, "berubah setelah inspeksi"):
            update_reference(
                self.workspace["id"], self.project["id"], item["id"],
                analysis={"analysis_state": "completed_by_agent"},
                expected_source_url="https://example.org/old.mp4",
            )

    def test_analysis_save_compare_and_swap_rejects_changed_inspection(self):
        item = create_reference(
            self.workspace["id"], self.project["id"], "Changed inspection",
            source_url="https://example.org/current.mp4",
        )
        update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            analysis={"media_inspection": {"state": "prepared_for_multimodal_agent", "revision": 1}},
        )
        update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            analysis={"media_inspection": {"state": "prepared_for_multimodal_agent", "revision": 2}},
        )
        with self.assertRaisesRegex(WorkspaceError, "Inspeksi media berubah"):
            update_reference(
                self.workspace["id"], self.project["id"], item["id"],
                analysis={"analysis_state": "completed_by_agent"},
                expected_source_url="https://example.org/current.mp4",
                expected_media_fingerprint="stale-inspection-fingerprint",
            )

    def test_changing_reference_type_invalidates_prepared_media_immediately(self):
        item = create_reference(
            self.workspace["id"], self.project["id"], "Typed source",
            source_url="https://example.org/source", source_type="video",
        )
        update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            analysis={"media_inspection": {
                "state": "prepared_for_multimodal_agent",
                "source": {"requested_url": "https://example.org/source"},
                "source_reference_type": "video",
                "source_asset_id": "video-asset",
            }},
            status="analyzed",
        )
        updated = update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            source_type="article",
        )
        inspection = updated["analysis"]["media_inspection"]
        self.assertEqual(inspection["state"], "stale_source")
        self.assertEqual(inspection["semantic_analysis_state"], "stale")
        self.assertEqual(updated["analysis"]["analysis_state"], "stale_source")
        self.assertEqual(updated["status"], "inbox")
        self.assertEqual(inspection["source_asset_id"], "video-asset")
        self.assertIn("different modality", inspection["stale_reason"])

    def test_update_reference(self):
        item = create_reference(self.workspace["id"], self.project["id"], "Draft")
        updated = update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            title="Analyzed source", source_url="https://example.org",
            source_type="website", status="analyzed", tags=["verified"],
            analysis={"transferable_techniques": ["strong opening", "visual contrast"]},
        )
        self.assertEqual(updated["title"], "Analyzed source")
        self.assertEqual(updated["status"], "analyzed")
        self.assertEqual(get_reference(self.workspace["id"], self.project["id"], item["id"])["tags"], ["verified"])

    def test_analyzed_status_requires_saved_analysis(self):
        item = create_reference(self.workspace["id"], self.project["id"], "Unanalyzed")
        with self.assertRaisesRegex(WorkspaceError, "tanpa hasil analisis"):
            update_reference(self.workspace["id"], self.project["id"], item["id"], status="analyzed")
        updated = update_reference(
            self.workspace["id"], self.project["id"], item["id"],
            status="analyzed", analysis={"structure": ["hook", "turn", "payoff"]},
        )
        self.assertEqual(updated["status"], "analyzed")
        self.assertIn("structure", updated["analysis"])

    def test_rejects_invalid_urls(self):
        for url in ("javascript:alert(1)", "file:///etc/passwd", "https://user:pass@example.org"):
            with self.subTest(url=url):
                with self.assertRaises(WorkspaceError):
                    create_reference(self.workspace["id"], self.project["id"], "Bad URL", source_url=url)

    def test_rejects_invalid_type_and_status(self):
        with self.assertRaises(WorkspaceError):
            create_reference(self.workspace["id"], self.project["id"], "Bad type", source_type="video/unknown")
        item = create_reference(self.workspace["id"], self.project["id"], "Valid")
        with self.assertRaises(WorkspaceError):
            update_reference(self.workspace["id"], self.project["id"], item["id"], status="published")

    def test_rejects_invalid_title_and_tags(self):
        for title in ("", " " , "x" * 161):
            with self.subTest(title=title):
                with self.assertRaises(WorkspaceError):
                    create_reference(self.workspace["id"], self.project["id"], title)
        with self.assertRaises(WorkspaceError):
            create_reference(self.workspace["id"], self.project["id"], "Valid", tags=["x" * 41])

    def test_empty_project_reference_list(self):
        self.assertEqual(list_references(self.workspace["id"], self.project["id"]), [])

    def test_rejects_reference_file_symlink(self):
        item = create_reference(self.workspace["id"], self.project["id"], "Safe source")
        root = self.root / self.workspace["id"] / "reference_library"
        target = Path(self.temp.name) / "external.json"
        target.write_text('{"schema_version":1}', encoding="utf-8")
        path = root / f"{item['id']}.json"
        path.unlink()
        path.symlink_to(target)
        with self.assertRaises(WorkspaceError):
            get_reference(self.workspace["id"], self.project["id"], item["id"])


if __name__ == "__main__":
    unittest.main()
