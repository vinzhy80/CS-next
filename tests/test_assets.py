import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.assets import get_asset, import_asset, list_assets
from engine.projects import create_project
from engine.workspaces import WorkspaceError, create_workspace


class MediaAssetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.root = self.base / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Media Lab")
        self.project = create_project(self.workspace["id"], "Video Project")
        self.source = self.base / "source.mp4"
        self.source.write_bytes(b"fake-video-content")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_import_copies_file_and_records_checksum(self):
        asset = import_asset(
            self.workspace["id"], self.project["id"], str(self.source),
            "Main footage", asset_type="video",
        )
        verified = get_asset(self.workspace["id"], self.project["id"], asset["id"], verify_file=True)
        stored = self.root / self.workspace["id"] / "projects" / self.project["id"] / "media" / verified["stored_path"]
        self.assertTrue(stored.is_file())
        self.assertEqual(verified["size_bytes"], len(b"fake-video-content"))
        self.assertEqual(len(verified["sha256"]), 64)

    def test_list_assets_can_filter_by_type(self):
        import_asset(self.workspace["id"], self.project["id"], str(self.source), "Footage", asset_type="video")
        self.assertEqual(len(list_assets(self.workspace["id"], self.project["id"], asset_type="video")), 1)
        self.assertEqual(list_assets(self.workspace["id"], self.project["id"], asset_type="image"), [])

    def test_reject_symlink_source(self):
        link = self.base / "linked.mp4"
        link.symlink_to(self.source)
        with self.assertRaises(WorkspaceError):
            import_asset(self.workspace["id"], self.project["id"], str(link), "Linked", asset_type="video")

    def test_reject_missing_source(self):
        with self.assertRaises(WorkspaceError):
            import_asset(self.workspace["id"], self.project["id"], str(self.base / "missing"), "Missing", asset_type="video")

    def test_reject_empty_file(self):
        empty = self.base / "empty.png"
        empty.write_bytes(b"")
        with self.assertRaises(WorkspaceError):
            import_asset(self.workspace["id"], self.project["id"], str(empty), "Empty", asset_type="image")

    def test_reject_invalid_asset_type(self):
        with self.assertRaises(WorkspaceError):
            import_asset(self.workspace["id"], self.project["id"], str(self.source), "Unknown", asset_type="teleport")


    def test_detect_checksum_mismatch(self):
        asset = import_asset(self.workspace["id"], self.project["id"], str(self.source), "Footage", asset_type="video")
        stored = self.root / self.workspace["id"] / "projects" / self.project["id"] / "media" / asset["stored_path"]
        stored.write_bytes(b"tampered-content")
        with self.assertRaises(WorkspaceError):
            get_asset(self.workspace["id"], self.project["id"], asset["id"], verify_file=True)

    def test_invalid_metadata_does_not_import_file(self):
        with self.assertRaises(WorkspaceError):
            import_asset(self.workspace["id"], self.project["id"], str(self.source), " ", asset_type="video")
        media = self.root / self.workspace["id"] / "projects" / self.project["id"] / "media"
        self.assertFalse((media / "files").exists())

    def test_verify_rejects_metadata_path_for_another_asset(self):
        asset = import_asset(self.workspace["id"], self.project["id"], str(self.source), "Footage", asset_type="video")
        metadata = self.root / self.workspace["id"] / "projects" / self.project["id"] / "media" / "assets" / f'{asset["id"]}.json'
        record = json.loads(metadata.read_text(encoding="utf-8"))
        record["stored_path"] = "files/00000000-0000-0000-0000-000000000000.mp4"
        metadata.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaises(WorkspaceError):
            get_asset(self.workspace["id"], self.project["id"], asset["id"], verify_file=True)

    def test_verify_rejects_boolean_metadata_size(self):
        asset = import_asset(self.workspace["id"], self.project["id"], str(self.source), "Footage", asset_type="video")
        metadata = self.root / self.workspace["id"] / "projects" / self.project["id"] / "media" / "assets" / f'{asset["id"]}.json'
        record = json.loads(metadata.read_text(encoding="utf-8"))
        record["size_bytes"] = True
        metadata.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaises(WorkspaceError):
            get_asset(self.workspace["id"], self.project["id"], asset["id"], verify_file=True)

    def test_asset_is_project_scoped(self):
        asset = import_asset(self.workspace["id"], self.project["id"], str(self.source), "Footage", asset_type="video")
        other = create_project(self.workspace["id"], "Other")
        with self.assertRaises(WorkspaceError):
            get_asset(self.workspace["id"], other["id"], asset["id"])

    def test_detect_missing_stored_file(self):
        asset = import_asset(self.workspace["id"], self.project["id"], str(self.source), "Footage", asset_type="video")
        stored = self.root / self.workspace["id"] / "projects" / self.project["id"] / "media" / asset["stored_path"]
        stored.unlink()
        with self.assertRaises(WorkspaceError):
            get_asset(self.workspace["id"], self.project["id"], asset["id"], verify_file=True)


    def test_reject_symlink_stored_file(self):
        asset = import_asset(
            self.workspace["id"], self.project["id"], str(self.source),
            "Footage", asset_type="video",
        )
        stored = self.root / self.workspace["id"] / "projects" / self.project["id"] / "media" / asset["stored_path"]
        stored.unlink()
        stored.symlink_to(self.source)
        with self.assertRaises(WorkspaceError):
            get_asset(self.workspace["id"], self.project["id"], asset["id"], verify_file=True)



if __name__ == "__main__":
    unittest.main()
