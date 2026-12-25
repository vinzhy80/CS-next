import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.assets import import_asset
from engine.bridge import dispatch
from engine.editing import (
    archive_edit_project, create_edit_project, get_edit_project,
    get_edit_revision, list_edit_projects, list_edit_revisions,
    restore_edit_revision, update_edit_project,
)
from engine.projects import create_project
from engine.workspaces import WorkspaceError, create_workspace


class EditingProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces")})
        self.env.start()
        self.workspace = create_workspace("Editing Lab")
        self.project = create_project(self.workspace["id"], "Timeline Project")
        self.other_project = create_project(self.workspace["id"], "Other Project")
        self.video_path = self.base / "source.mp4"
        self.video_path.write_bytes(b"source-video-bytes")
        self.video = import_asset(
            self.workspace["id"], self.project["id"], str(self.video_path),
            "Source video", asset_type="video",
        )

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def timeline(self):
        return {
            "deliverable_type": "video",
            "settings": {"width": 1080, "height": 1920, "frame_rate": 30},
            "tracks": [{
                "name": "Video 1",
                "track_type": "video",
                "clips": [{
                    "clip_type": "video",
                    "asset_id": self.video["id"],
                    "start_ms": 0,
                    "duration_ms": 5000,
                    "source_in_ms": 0,
                    "source_out_ms": 5000,
                    "properties": {"scale": 1.0, "x": 0, "y": 0},
                    "keyframes": [{
                        "property": "opacity", "time_ms": 0,
                        "value": 1.0, "interpolation": "linear",
                    }],
                    "transition_in": {"type": "fade", "duration_ms": 500},
                }],
            }, {
                "name": "Music",
                "track_type": "audio",
                "muted": False,
                "clips": [{
                    "clip_type": "audio",
                    "asset_id": self._audio_asset()["id"],
                    "start_ms": 0,
                    "duration_ms": 5000,
                    "source_in_ms": 0,
                }],
            }],
        }

    def _audio_asset(self):
        if not hasattr(self, "_audio"):
            path = self.base / "music.wav"
            path.write_bytes(b"source-audio-bytes")
            self._audio = import_asset(
                self.workspace["id"], self.project["id"], str(path),
                "Music", asset_type="audio",
            )
        return self._audio

    def test_create_read_and_list_revisioned_multitrack_project(self):
        record = create_edit_project(
            self.workspace["id"], self.project["id"], "First cut", self.timeline(),
        )
        loaded = get_edit_project(self.workspace["id"], self.project["id"], record["id"])
        self.assertEqual(loaded["revision"], 1)
        self.assertEqual(loaded["data"]["duration_ms"], 5000)
        self.assertEqual([track["track_type"] for track in loaded["data"]["tracks"]], ["video", "audio"])
        self.assertEqual(loaded["data"]["tracks"][0]["clips"][0]["keyframes"][0]["property"], "opacity")
        self.assertEqual([item["id"] for item in list_edit_projects(self.workspace["id"], self.project["id"])], [record["id"]])

    def test_update_preserves_revision_and_restore_creates_new_revision(self):
        record = create_edit_project(
            self.workspace["id"], self.project["id"], "First cut", self.timeline(),
        )
        changed = self.timeline()
        changed["tracks"][0]["clips"][0]["start_ms"] = 1000
        updated = update_edit_project(
            self.workspace["id"], self.project["id"], record["id"], data=changed,
        )
        self.assertEqual(updated["revision"], 2)
        self.assertEqual(get_edit_revision(self.workspace["id"], self.project["id"], record["id"], 1)["data"]["tracks"][0]["clips"][0]["start_ms"], 0)
        restored = restore_edit_revision(
            self.workspace["id"], self.project["id"], record["id"], 1,
        )
        self.assertEqual(restored["revision"], 3)
        self.assertEqual(restored["data"]["tracks"][0]["clips"][0]["start_ms"], 0)
        self.assertEqual([item["revision"] for item in list_edit_revisions(self.workspace["id"], self.project["id"], record["id"])], [3, 2, 1])

    def test_rejects_asset_from_another_project(self):
        foreign_path = self.base / "foreign.mp4"
        foreign_path.write_bytes(b"foreign-video")
        foreign = import_asset(
            self.workspace["id"], self.other_project["id"], str(foreign_path),
            "Foreign video", asset_type="video",
        )
        data = {
            "deliverable_type": "video",
            "tracks": [{
                "name": "Video", "track_type": "video",
                "clips": [{
                    "clip_type": "video", "asset_id": foreign["id"],
                    "start_ms": 0, "duration_ms": 1000,
                }],
            }],
        }
        with self.assertRaises(WorkspaceError):
            create_edit_project(self.workspace["id"], self.project["id"], "Invalid", data)

    def test_rejects_incompatible_clip_type_and_invalid_timeline_values(self):
        incompatible = {
            "tracks": [{
                "name": "Audio", "track_type": "audio",
                "clips": [{
                    "clip_type": "video", "asset_id": self.video["id"],
                    "start_ms": 0, "duration_ms": 1000,
                }],
            }],
        }
        with self.assertRaisesRegex(WorkspaceError, "tidak cocok"):
            create_edit_project(self.workspace["id"], self.project["id"], "Invalid", incompatible)

        invalid_time = {
            "tracks": [{
                "name": "Video", "track_type": "video",
                "clips": [{
                    "clip_type": "video", "asset_id": self.video["id"],
                    "start_ms": True, "duration_ms": 1000,
                }],
            }],
        }
        with self.assertRaisesRegex(WorkspaceError, "bilangan bulat"):
            create_edit_project(self.workspace["id"], self.project["id"], "Invalid", invalid_time)

    def test_archive_is_terminal_for_edits(self):
        record = create_edit_project(
            self.workspace["id"], self.project["id"], "Archive me", self.timeline(),
        )
        archived = archive_edit_project(self.workspace["id"], self.project["id"], record["id"])
        self.assertEqual(archived["status"], "archived")
        with self.assertRaisesRegex(WorkspaceError, "diarsipkan"):
            update_edit_project(
                self.workspace["id"], self.project["id"], record["id"], title="Changed",
            )

    def test_bridge_exposes_edit_project_lifecycle(self):
        record = dispatch("editing.project.create", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "title": "Bridge edit", "data": self.timeline(),
        })
        fetched = dispatch("editing.project.get", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": record["id"],
        })
        self.assertEqual(fetched["id"], record["id"])
        updated = dispatch("editing.project.update", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": record["id"], "title": "Bridge edit v2",
        })
        self.assertEqual(updated["revision"], 2)
        revisions = dispatch("editing.revisions.list", {
            "workspace_id": self.workspace["id"], "project_id": self.project["id"],
            "id": record["id"],
        })
        self.assertEqual([item["revision"] for item in revisions["revisions"]], [2, 1])


if __name__ == "__main__":
    unittest.main()
