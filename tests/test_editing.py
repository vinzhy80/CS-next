import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.assets import import_asset
from engine.bridge import dispatch
from engine.editing import (
    add_edit_track, archive_edit_project, create_edit_project, get_edit_project,
    get_edit_revision, list_edit_projects, list_edit_revisions, move_edit_clip,
    remove_edit_clip, restore_edit_revision, split_edit_clip, trim_edit_clip,
    update_edit_project, update_edit_track,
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

    def _video_asset(self, name: str, data: bytes):
        path = self.base / name
        path.write_bytes(data)
        return import_asset(
            self.workspace["id"], self.project["id"], str(path), name, asset_type="video",
        )

    def test_split_trim_and_remove_clips_close_gaps(self):
        ws, pr = self.workspace["id"], self.project["id"]
        record = create_edit_project(ws, pr, "Ops", self.timeline())
        edit_id = record["id"]
        track_id = record["data"]["tracks"][0]["id"]
        clip_id = record["data"]["tracks"][0]["clips"][0]["id"]

        split = split_edit_clip(ws, pr, edit_id, track_id, clip_id, 2000)
        self.assertEqual(split["revision"], 2)
        clips = split["data"]["tracks"][0]["clips"]
        self.assertEqual(len(clips), 2)
        self.assertEqual(clips[0]["start_ms"], 0)
        self.assertEqual(clips[0]["duration_ms"], 2000)
        self.assertEqual(clips[0]["source_out_ms"], 2000)
        self.assertEqual(clips[1]["start_ms"], 2000)
        self.assertEqual(clips[1]["duration_ms"], 3000)
        self.assertEqual(clips[1]["source_in_ms"], 2000)
        self.assertEqual(clips[1]["source_out_ms"], 5000)
        self.assertIsNone(clips[1]["transition_in"])
        self.assertEqual(clips[1]["keyframes"], [])
        with self.assertRaisesRegex(WorkspaceError, "di dalam clip"):
            split_edit_clip(ws, pr, edit_id, track_id, clips[0]["id"], 2000)

        trimmed = trim_edit_clip(ws, pr, edit_id, track_id, clips[0]["id"], duration_ms=1000, ripple=True)
        clips = trimmed["data"]["tracks"][0]["clips"]
        self.assertEqual(clips[0]["duration_ms"], 1000)
        self.assertEqual(clips[1]["start_ms"], 1000)
        self.assertEqual(clips[1]["source_in_ms"], 2000)
        self.assertEqual(clips[0]["start_ms"] + clips[0]["duration_ms"] + clips[1]["duration_ms"], 4000)
        self.assertEqual(trimmed["data"]["duration_ms"], 5000)
        with self.assertRaisesRegex(WorkspaceError, "rentang sumber clip"):
            trim_edit_clip(ws, pr, edit_id, track_id, clips[0]["id"], source_in_ms=4000)

        removed = remove_edit_clip(ws, pr, edit_id, track_id, clips[0]["id"])
        clips = removed["data"]["tracks"][0]["clips"]
        self.assertEqual(len(clips), 1)
        self.assertEqual(clips[0]["start_ms"], 0)
        self.assertEqual(clips[0]["source_in_ms"], 2000)
        self.assertEqual(clips[0]["duration_ms"], 3000)

    def test_move_clip_reorders_and_moves_between_tracks(self):
        ws, pr = self.workspace["id"], self.project["id"]
        second = self._video_asset("second.mp4", b"second-video")
        image_path = self.base / "still.png"
        image_path.write_bytes(b"still-image")
        image = import_asset(ws, pr, str(image_path), "Still", asset_type="image")
        data = {
            "deliverable_type": "video",
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [
                    {"clip_type": "video", "asset_id": self.video["id"], "start_ms": 0, "duration_ms": 1000},
                    {"clip_type": "video", "asset_id": second["id"], "start_ms": 1000, "duration_ms": 2000},
                ],
            }, {
                "name": "Overlay", "track_type": "image", "order": 1,
                "clips": [{"clip_type": "image", "asset_id": image["id"], "start_ms": 0, "duration_ms": 500}],
            }],
        }
        record = create_edit_project(ws, pr, "Move", data)
        edit_id = record["id"]
        visual = record["data"]["tracks"][0]
        overlay = record["data"]["tracks"][1]
        first_id, second_id = [clip["id"] for clip in visual["clips"]]

        reordered = move_edit_clip(ws, pr, edit_id, visual["id"], second_id, position=0)
        clips = reordered["data"]["tracks"][0]["clips"]
        self.assertEqual([clip["id"] for clip in clips], [second_id, first_id])
        self.assertEqual([clip["start_ms"] for clip in clips], [0, 2000])
        with self.assertRaisesRegex(WorkspaceError, "tidak cocok"):
            move_edit_clip(ws, pr, edit_id, visual["id"], first_id, target_track_id=overlay["id"])

        added = add_edit_track(ws, pr, edit_id, name="Visual 2", track_type="video")
        visual_two = next(track for track in added["data"]["tracks"] if track["name"] == "Visual 2")
        self.assertEqual(visual_two["clips"], [])
        moved = move_edit_clip(ws, pr, edit_id, visual["id"], first_id, target_track_id=visual_two["id"])
        visual_clips = moved["data"]["tracks"][0]["clips"]
        self.assertEqual([clip["id"] for clip in visual_clips], [second_id])
        self.assertEqual(visual_clips[0]["start_ms"], 0)
        target_clips = next(track for track in moved["data"]["tracks"] if track["id"] == visual_two["id"])["clips"]
        self.assertEqual([clip["id"] for clip in target_clips], [first_id])
        self.assertEqual(target_clips[0]["start_ms"], 2000)

    def test_track_flags_empty_track_and_locked_track(self):
        ws, pr = self.workspace["id"], self.project["id"]
        record = create_edit_project(ws, pr, "Tracks", self.timeline())
        edit_id = record["id"]
        visual = record["data"]["tracks"][0]
        clip_id = visual["clips"][0]["id"]

        added = add_edit_track(ws, pr, edit_id, name="Overlay", track_type="graphics")
        overlay = next(track for track in added["data"]["tracks"] if track["name"] == "Overlay")
        self.assertEqual(overlay["track_type"], "graphics")
        self.assertEqual(overlay["clips"], [])
        self.assertEqual(overlay["order"], 2)
        with self.assertRaisesRegex(WorkspaceError, "Urutan track sudah digunakan"):
            add_edit_track(ws, pr, edit_id, name="Dup", track_type="video", order=0)
        with self.assertRaisesRegex(WorkspaceError, "Jenis track"):
            add_edit_track(ws, pr, edit_id, name="Bad", track_type="unknown")

        updated = update_edit_track(ws, pr, edit_id, visual["id"], muted=True, locked=True, name="Visual utama")
        visual = updated["data"]["tracks"][0]
        self.assertTrue(visual["muted"])
        self.assertTrue(visual["locked"])
        self.assertEqual(visual["name"], "Visual utama")
        with self.assertRaisesRegex(WorkspaceError, "Track terkunci"):
            remove_edit_clip(ws, pr, edit_id, visual["id"], clip_id)
        with self.assertRaisesRegex(WorkspaceError, "Track terkunci"):
            split_edit_clip(ws, pr, edit_id, visual["id"], clip_id, 1000)
        with self.assertRaisesRegex(WorkspaceError, "boolean"):
            update_edit_track(ws, pr, edit_id, visual["id"], enabled="yes")

        archive_edit_project(ws, pr, edit_id)
        with self.assertRaisesRegex(WorkspaceError, "diarsipkan"):
            update_edit_track(ws, pr, edit_id, visual["id"], muted=False)

    def test_bridge_exposes_clip_and_track_operations(self):
        from engine.bridge import CAPABILITIES
        ws, pr = self.workspace["id"], self.project["id"]
        record = create_edit_project(ws, pr, "Bridge ops", self.timeline())
        edit_id = record["id"]
        track_id = record["data"]["tracks"][0]["id"]
        clip_id = record["data"]["tracks"][0]["clips"][0]["id"]
        base = {"workspace_id": ws, "project_id": pr, "id": edit_id, "track_id": track_id, "clip_id": clip_id}
        split = dispatch("editing.clip.split", {**base, "at_ms": 3000})
        self.assertEqual(len(split["data"]["tracks"][0]["clips"]), 2)
        trimmed = dispatch("editing.clip.trim", {**base, "duration_ms": 1500})
        self.assertEqual(trimmed["data"]["tracks"][0]["clips"][0]["duration_ms"], 1500)
        moved = dispatch("editing.clip.move", {**base, "position": 1})
        self.assertEqual(moved["data"]["tracks"][0]["clips"][1]["id"], clip_id)
        removed = dispatch("editing.clip.remove", base)
        self.assertEqual(len(removed["data"]["tracks"][0]["clips"]), 1)
        added = dispatch("editing.track.add", {"workspace_id": ws, "project_id": pr, "id": edit_id,
                                              "name": "VO", "track_type": "audio"})
        voice = next(track for track in added["data"]["tracks"] if track["name"] == "VO")
        updated = dispatch("editing.track.update", {"workspace_id": ws, "project_id": pr, "id": edit_id,
                                                     "track_id": voice["id"], "muted": True})
        self.assertTrue(next(track for track in updated["data"]["tracks"] if track["id"] == voice["id"])["muted"])
        for action in ("editing.clip.split", "editing.clip.trim", "editing.clip.move", "editing.clip.remove",
                       "editing.track.add", "editing.track.update"):
            self.assertIn(action, CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_clip_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_track_management"])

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
