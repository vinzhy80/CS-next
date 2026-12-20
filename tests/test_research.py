import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.projects import create_project
from engine.evidence import is_snapshot_valid
from engine.references import create_reference, update_reference
from engine.research import create_research_item, get_research_item, list_research_items, update_research_item
from engine.workspaces import WorkspaceError, create_workspace


def _research_update_process(workspace_id, project_id, research_id, field, value, result_queue):
    try:
        update_research_item(workspace_id, project_id, research_id, **{field: value})
        result_queue.put(("ok", field))
    except Exception as exc:
        result_queue.put(("error", str(exc)))


class ResearchPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Research Lab")
        self.project = create_project(self.workspace["id"], "Evidence Test")
        self.reference = create_reference(
            self.workspace["id"], self.project["id"], "Primary source",
            source_url="https://example.org/source", source_type="article",
        )

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_create_get_and_list_research(self):
        item = create_research_item(
            self.workspace["id"], self.project["id"], "The claim to verify",
            assessment="The source supports the claim.", reference_ids=[self.reference["id"]],
            verdict="supported", limitations="One source only",
        )
        loaded = get_research_item(self.workspace["id"], self.project["id"], item["id"])
        self.assertEqual(loaded["claim"], "The claim to verify")
        self.assertEqual(loaded["verdict"], "supported")
        self.assertEqual(loaded["verification_state"], "assessment_only")
        self.assertEqual(loaded["reference_ids"], [self.reference["id"]])
        self.assertEqual([row["id"] for row in list_research_items(self.workspace["id"], self.project["id"])], [item["id"]])

    def test_research_pins_reference_content_until_sources_are_explicitly_refreshed(self):
        item = create_research_item(
            self.workspace["id"], self.project["id"], "Pinned claim",
            reference_ids=[self.reference["id"]], verdict="supported",
        )
        original = item["reference_snapshots"][0]
        self.assertEqual(original["source"]["title"], "Primary source")
        self.assertEqual(len(original["content_sha256"]), 64)
        self.assertTrue(is_snapshot_valid(original))
        corrupted = {**original, "source": {**original["source"], "title": "tampered"}}
        self.assertFalse(is_snapshot_valid(corrupted))
        update_reference(
            self.workspace["id"], self.project["id"], self.reference["id"],
            title="Edited source title", notes="Changed after assessment",
        )
        unchanged = update_research_item(
            self.workspace["id"], self.project["id"], item["id"],
            assessment="Rechecked claim",
        )
        self.assertEqual(unchanged["reference_snapshots"][0]["content_sha256"], original["content_sha256"])
        self.assertEqual(unchanged["reference_snapshots"][0]["source"]["title"], "Primary source")
        refreshed = update_research_item(
            self.workspace["id"], self.project["id"], item["id"],
            reference_ids=[self.reference["id"]],
        )
        self.assertEqual(refreshed["reference_snapshots"][0]["source"]["title"], "Edited source title")
        self.assertNotEqual(refreshed["reference_snapshots"][0]["content_sha256"], original["content_sha256"])

    def test_verified_verdict_requires_reference(self):
        for verdict in ("supported", "contradicted", "mixed"):
            with self.subTest(verdict=verdict):
                with self.assertRaises(WorkspaceError):
                    create_research_item(self.workspace["id"], self.project["id"], "Claim", verdict=verdict)

    def test_rejects_reference_from_another_project(self):
        other_project = create_project(self.workspace["id"], "Different project")
        with self.assertRaises(WorkspaceError):
            create_research_item(
                self.workspace["id"], other_project["id"], "Claim",
                reference_ids=[self.reference["id"]],
            )

    def test_update_verdict_requires_sources(self):
        item = create_research_item(self.workspace["id"], self.project["id"], "Unverified claim")
        with self.assertRaises(WorkspaceError):
            update_research_item(self.workspace["id"], self.project["id"], item["id"], verdict="supported")

    def test_update_claim_and_verdict(self):
        item = create_research_item(self.workspace["id"], self.project["id"], "Old claim")
        updated = update_research_item(
            self.workspace["id"], self.project["id"], item["id"],
            claim="Revised claim", assessment="Reviewed", reference_ids=[self.reference["id"]],
            verdict="supported",
        )
        self.assertEqual(updated["claim"], "Revised claim")
        self.assertEqual(updated["verification_state"], "assessment_only")
        self.assertEqual(get_research_item(self.workspace["id"], self.project["id"], item["id"])["verdict"], "supported")

    def test_rejects_invalid_verdict(self):
        with self.assertRaises(WorkspaceError):
            create_research_item(self.workspace["id"], self.project["id"], "Claim", verdict="certain")

    def test_rejects_empty_claim_and_oversized_assessment(self):
        with self.assertRaises(WorkspaceError):
            create_research_item(self.workspace["id"], self.project["id"], " ")
        with self.assertRaises(WorkspaceError):
            create_research_item(self.workspace["id"], self.project["id"], "Claim", assessment="x" * 10001)

    def test_empty_research_list(self):
        other = create_project(self.workspace["id"], "Empty research")
        self.assertEqual(list_research_items(self.workspace["id"], other["id"]), [])

    def test_concurrent_partial_updates_do_not_lose_fields(self):
        item = create_research_item(self.workspace["id"], self.project["id"], "Claim")
        context = multiprocessing.get_context("spawn")
        queue = context.Queue()
        processes = [
            context.Process(target=_research_update_process, args=(
                self.workspace["id"], self.project["id"], item["id"],
                "assessment", "Evidence reviewed", queue,
            )),
            context.Process(target=_research_update_process, args=(
                self.workspace["id"], self.project["id"], item["id"],
                "limitations", "Only one source", queue,
            )),
        ]
        for process in processes:
            process.start()
        for process in processes:
            process.join(15)
            self.assertEqual(process.exitcode, 0)
        results = [queue.get(timeout=2) for _ in processes]
        self.assertTrue(all(result[0] == "ok" for result in results), results)
        saved = get_research_item(self.workspace["id"], self.project["id"], item["id"])
        self.assertEqual(saved["assessment"], "Evidence reviewed")
        self.assertEqual(saved["limitations"], "Only one source")

    def test_research_is_project_scoped(self):
        other = create_project(self.workspace["id"], "Other")
        item = create_research_item(self.workspace["id"], self.project["id"], "Claim")
        with self.assertRaises(WorkspaceError):
            get_research_item(self.workspace["id"], other["id"], item["id"])


if __name__ == "__main__":
    unittest.main()
