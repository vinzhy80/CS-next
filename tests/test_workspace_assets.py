import json
import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess

from engine.assets import get_asset, list_assets
from engine.content import create_content, get_content, update_content
from engine.projects import create_project
from engine.workspace_assets import (
    get_workspace_asset, import_workspace_asset, link_asset_to_project,
    list_workspace_assets, unlink_asset_from_project, update_workspace_asset_tags,
    open_workspace_asset_stream,
)
from engine.workspaces import WorkspaceError, create_workspace


def _link_asset_process(workspace_id, project_id, asset_id, barrier, queue):
    try:
        barrier.wait(10)
        link_asset_to_project(workspace_id, project_id, asset_id)
        queue.put(("ok", "link"))
    except Exception as exc:
        queue.put(("error", str(exc)))


def _unlink_asset_process(workspace_id, project_id, asset_id, barrier, queue):
    try:
        barrier.wait(10)
        unlink_asset_from_project(workspace_id, project_id, asset_id)
        queue.put(("ok", "unlink"))
    except Exception as exc:
        queue.put(("error", str(exc)))


def _create_content_reference_process(workspace_id, project_id, asset_id, barrier, queue):
    try:
        barrier.wait(10)
        content = create_content(
            workspace_id, project_id, "Racing draft",
            content_type="video", media_asset_ids=[asset_id],
        )
        queue.put(("ok", content["id"]))
    except Exception as exc:
        queue.put(("error", str(exc)))


class WorkspaceMediaLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.root = self.base / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Shared Media")
        self.project_a = create_project(self.workspace["id"], "Project A")
        self.project_b = create_project(self.workspace["id"], "Project B")
        self.source = self.base / "shared.mp4"
        self.source.write_bytes(b"shared-media-content")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_import_rejects_symlink_source(self):
        link = self.base / "linked-shared.mp4"
        link.symlink_to(self.source)
        with self.assertRaises(WorkspaceError):
            import_workspace_asset(
                self.workspace["id"], str(link), "Linked footage", asset_type="video"
            )

    def test_detect_workspace_stored_file_checksum_mismatch(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Shared footage", asset_type="video"
        )
        stored = (
            self.root / self.workspace["id"] / "media_library" / asset["stored_path"]
        )
        stored.write_bytes(b"tampered-workspace-media")
        with self.assertRaises(WorkspaceError):
            get_workspace_asset(self.workspace["id"], asset["id"], verify_file=True)

    def test_reject_workspace_stored_file_symlink(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Shared footage", asset_type="video"
        )
        stored = (
            self.root / self.workspace["id"] / "media_library" / asset["stored_path"]
        )
        stored.unlink()
        stored.symlink_to(self.source)
        with self.assertRaises(WorkspaceError):
            get_workspace_asset(self.workspace["id"], asset["id"], verify_file=True)

    def test_verify_rejects_metadata_path_for_another_asset(self):
        asset = import_workspace_asset(self.workspace["id"], str(self.source), "Shared footage", asset_type="video")
        metadata = self.root / self.workspace["id"] / "media_library" / "assets" / f'{asset["id"]}.json'
        record = json.loads(metadata.read_text(encoding="utf-8"))
        record["stored_path"] = "files/00000000-0000-0000-0000-000000000000.mp4"
        metadata.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaises(WorkspaceError):
            get_workspace_asset(self.workspace["id"], asset["id"], verify_file=True)

    def test_verify_rejects_boolean_metadata_size(self):
        asset = import_workspace_asset(self.workspace["id"], str(self.source), "Shared footage", asset_type="video")
        metadata = self.root / self.workspace["id"] / "media_library" / "assets" / f'{asset["id"]}.json'
        record = json.loads(metadata.read_text(encoding="utf-8"))
        record["size_bytes"] = True
        metadata.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaises(WorkspaceError):
            get_workspace_asset(self.workspace["id"], asset["id"], verify_file=True)

    def test_import_generates_verified_thumbnail_and_streams_preview(self):
        def fake_ffmpeg(command, **kwargs):
            Path(command[-1]).write_bytes(b"generated-thumbnail-jpeg")
            return CompletedProcess(command, 0)
        with patch("engine.workspace_assets.subprocess.run", side_effect=fake_ffmpeg):
            asset = import_workspace_asset(
                self.workspace["id"], str(self.source), "Preview footage",
                asset_type="image",
            )
        self.assertEqual(asset["thumbnail_state"], "available")
        self.assertEqual(asset["thumbnail_size_bytes"], len(b"generated-thumbnail-jpeg"))
        checked = get_workspace_asset(self.workspace["id"], asset["id"], verify_file=True)
        self.assertEqual(checked["thumbnail_sha256"], asset["thumbnail_sha256"])
        stream, metadata = open_workspace_asset_stream(
            self.workspace["id"], asset["id"], variant="thumbnail",
        )
        try:
            self.assertEqual(stream.read(), b"generated-thumbnail-jpeg")
        finally:
            stream.close()
        self.assertEqual(metadata["download_mime_type"], "image/jpeg")

    def test_thumbnail_stream_rejects_unknown_or_missing_variant(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Audio no preview",
            asset_type="document",
        )
        with self.assertRaises(WorkspaceError):
            open_workspace_asset_stream(self.workspace["id"], asset["id"], variant="thumbnail")
        with self.assertRaises(WorkspaceError):
            open_workspace_asset_stream(self.workspace["id"], asset["id"], variant="invalid")

    def test_workspace_asset_collection_tags_can_be_updated_and_cleared(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Tagged footage",
            asset_type="video", tags=["campaign-a"],
        )
        updated = update_workspace_asset_tags(
            self.workspace["id"], asset["id"], ["campaign-b", "behind the scenes", "CAMPAIGN-B"],
        )
        self.assertEqual(updated["tags"], ["campaign-b", "behind the scenes"])
        self.assertEqual(get_workspace_asset(self.workspace["id"], asset["id"])["tags"], updated["tags"])
        cleared = update_workspace_asset_tags(self.workspace["id"], asset["id"], [])
        self.assertEqual(cleared["tags"], [])

    def test_workspace_asset_collection_tags_reject_invalid_values(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Tagged footage", asset_type="video",
        )
        with self.assertRaises(WorkspaceError):
            update_workspace_asset_tags(self.workspace["id"], asset["id"], [" "])

    def test_workspace_asset_can_be_linked_to_multiple_projects(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Shared footage", asset_type="video"
        )
        self.assertEqual(len(list_workspace_assets(self.workspace["id"])), 1)
        link_asset_to_project(self.workspace["id"], self.project_a["id"], asset["id"])
        link_asset_to_project(self.workspace["id"], self.project_b["id"], asset["id"])

        for project in (self.project_a, self.project_b):
            listed = list_assets(self.workspace["id"], project["id"], asset_type="video")
            self.assertEqual([item["id"] for item in listed], [asset["id"]])
            resolved = get_asset(self.workspace["id"], project["id"], asset["id"], verify_file=True)
            self.assertEqual(resolved["project_id"], project["id"])
            self.assertEqual(resolved["sha256"], asset["sha256"])

    def test_content_can_reference_only_a_linked_workspace_asset(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Shared footage", asset_type="video"
        )
        with self.assertRaises(WorkspaceError):
            create_content(
                self.workspace["id"], self.project_a["id"], "Video draft",
                content_type="video", media_asset_ids=[asset["id"]],
            )
        link_asset_to_project(self.workspace["id"], self.project_a["id"], asset["id"])
        content = create_content(
            self.workspace["id"], self.project_a["id"], "Video draft",
            content_type="video", media_asset_ids=[asset["id"]],
        )
        self.assertEqual(content["media_asset_ids"], [asset["id"]])

    def test_unlink_does_not_delete_workspace_asset(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Shared footage", asset_type="video"
        )
        link_asset_to_project(self.workspace["id"], self.project_a["id"], asset["id"])
        unlink_asset_from_project(self.workspace["id"], self.project_a["id"], asset["id"])
        self.assertEqual(list_assets(self.workspace["id"], self.project_a["id"]), [])
        self.assertEqual(get_workspace_asset(self.workspace["id"], asset["id"])["id"], asset["id"])

    def test_linked_workspace_asset_cannot_be_unlinked_while_content_references_it(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Shared footage", asset_type="video"
        )
        link_asset_to_project(self.workspace["id"], self.project_a["id"], asset["id"])
        content = create_content(
            self.workspace["id"], self.project_a["id"], "Video draft",
            content_type="video", media_asset_ids=[asset["id"]],
        )
        with self.assertRaisesRegex(WorkspaceError, "masih dipakai Content"):
            unlink_asset_from_project(self.workspace["id"], self.project_a["id"], asset["id"])
        update_content(
            self.workspace["id"], self.project_a["id"], content["id"], media_asset_ids=[]
        )
        unlink_asset_from_project(self.workspace["id"], self.project_a["id"], asset["id"])
        self.assertEqual(list_assets(self.workspace["id"], self.project_a["id"]), [])
        self.assertEqual(get_workspace_asset(self.workspace["id"], asset["id"])["id"], asset["id"])

    def test_concurrent_asset_link_and_content_reference_are_serialized(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Shared footage", asset_type="video"
        )
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        queue = context.Queue()
        processes = [
            context.Process(target=_link_asset_process, args=(
                self.workspace["id"], self.project_a["id"], asset["id"], barrier, queue,
            )),
            context.Process(target=_create_content_reference_process, args=(
                self.workspace["id"], self.project_a["id"], asset["id"], barrier, queue,
            )),
        ]
        for process in processes:
            process.start()
        for process in processes:
            process.join(20)
            self.assertEqual(process.exitcode, 0)
        outcomes = [queue.get(timeout=3) for _ in processes]
        self.assertTrue(any(outcome == ("ok", "link") for outcome in outcomes), outcomes)
        linked_ids = [item["id"] for item in list_assets(self.workspace["id"], self.project_a["id"])]
        self.assertEqual(linked_ids, [asset["id"]])
        contents = [
            outcome[1] for outcome in outcomes
            if outcome[0] == "ok" and outcome[1] != "link"
        ]
        if contents:
            loaded = get_content(self.workspace["id"], self.project_a["id"], contents[0])
            self.assertEqual(loaded["media_asset_ids"], [asset["id"]])
        else:
            self.assertTrue(any(outcome[0] == "error" for outcome in outcomes), outcomes)

    def test_concurrent_asset_unlink_and_content_reference_are_serialized(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Shared footage", asset_type="video"
        )
        link_asset_to_project(self.workspace["id"], self.project_a["id"], asset["id"])
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        queue = context.Queue()
        processes = [
            context.Process(target=_unlink_asset_process, args=(
                self.workspace["id"], self.project_a["id"], asset["id"], barrier, queue,
            )),
            context.Process(target=_create_content_reference_process, args=(
                self.workspace["id"], self.project_a["id"], asset["id"], barrier, queue,
            )),
        ]
        for process in processes:
            process.start()
        for process in processes:
            process.join(20)
            self.assertEqual(process.exitcode, 0)
        outcomes = [queue.get(timeout=3) for _ in processes]
        self.assertEqual(sum(outcome[0] == "ok" for outcome in outcomes), 1, outcomes)
        linked_ids = [item["id"] for item in list_assets(self.workspace["id"], self.project_a["id"])]
        if any(outcome[0] == "ok" and outcome[1] == "unlink" for outcome in outcomes):
            self.assertEqual(linked_ids, [])
        else:
            self.assertEqual(linked_ids, [asset["id"]])

    def test_unlink_is_idempotently_rejected_when_link_missing(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Shared footage", asset_type="video"
        )
        with self.assertRaises(WorkspaceError):
            unlink_asset_from_project(self.workspace["id"], self.project_a["id"], asset["id"])

    def test_workspace_asset_is_not_visible_to_unlinked_project(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Shared footage", asset_type="video"
        )
        self.assertEqual(list_assets(self.workspace["id"], self.project_a["id"]), [])
        with self.assertRaises(WorkspaceError):
            get_asset(self.workspace["id"], self.project_a["id"], asset["id"])


if __name__ == "__main__":
    unittest.main()
