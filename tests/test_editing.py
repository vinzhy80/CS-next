import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.assets import import_asset
from engine.bridge import dispatch
from engine.planning import create_plan, get_plan, update_plan
from engine.assets import get_asset
from engine.editing import (
    build_edit_project_from_plan, list_scene_plan_builds, add_edit_clip, add_edit_track,
    _write, archive_edit_project, create_edit_project, get_edit_project,
    get_edit_revision, list_edit_projects, list_edit_revisions, move_edit_clip,
    remove_edit_clip, restore_edit_revision, split_edit_clip, trim_edit_clip,
    update_edit_clip, update_edit_project, update_edit_track,
)
from engine.projects import create_project
from engine.projects import _project_root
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

    def test_clip_audio_properties_validate_and_clamp_on_split_trim(self):
        ws, pr = self.workspace["id"], self.project["id"]
        record = create_edit_project(ws, pr, "Audio props", self.timeline())
        edit_id = record["id"]
        visual = record["data"]["tracks"][0]
        audio = record["data"]["tracks"][1]
        video_clip = visual["clips"][0]["id"]
        audio_clip = audio["clips"][0]["id"]

        updated = update_edit_clip(
            ws, pr, edit_id, visual["id"], video_clip,
            title="Opening", notes="catatan", gain_db=-6, fade_in_ms=1000, fade_out_ms=1500,
        )
        self.assertEqual(updated["revision"], 2)
        clip = updated["data"]["tracks"][0]["clips"][0]
        self.assertEqual(clip["title"], "Opening")
        self.assertEqual(clip["notes"], "catatan")
        self.assertEqual(clip["properties"]["gain_db"], -6.0)
        self.assertEqual(clip["properties"]["fade_in_ms"], 1000)
        self.assertEqual(clip["properties"]["fade_out_ms"], 1500)
        self.assertEqual(clip["properties"]["scale"], 1.0)

        with self.assertRaisesRegex(WorkspaceError, "gain_db"):
            update_edit_clip(ws, pr, edit_id, visual["id"], video_clip, gain_db=30)
        with self.assertRaisesRegex(WorkspaceError, "Total fade"):
            update_edit_clip(ws, pr, edit_id, visual["id"], video_clip, fade_in_ms=4000, fade_out_ms=2000)
        with self.assertRaisesRegex(WorkspaceError, "bilangan bulat"):
            update_edit_clip(ws, pr, edit_id, visual["id"], video_clip, fade_in_ms=-1)
        with self.assertRaisesRegex(WorkspaceError, "Tidak ada perubahan"):
            update_edit_clip(ws, pr, edit_id, visual["id"], video_clip)

        split = split_edit_clip(ws, pr, edit_id, visual["id"], video_clip, 2000)
        first, second = split["data"]["tracks"][0]["clips"]
        self.assertEqual(first["properties"]["fade_in_ms"], 1000)
        self.assertEqual(first["properties"]["fade_out_ms"], 0)
        self.assertEqual(second["properties"]["fade_in_ms"], 0)
        self.assertEqual(second["properties"]["fade_out_ms"], 1500)

        trimmed = trim_edit_clip(ws, pr, edit_id, visual["id"], first["id"], duration_ms=500)
        trimmed_first = trimmed["data"]["tracks"][0]["clips"][0]
        self.assertEqual(trimmed_first["properties"]["fade_in_ms"], 500)
        self.assertEqual(trimmed_first["properties"]["fade_out_ms"], 0)

        audio_updated = update_edit_clip(ws, pr, edit_id, audio["id"], audio_clip, gain_db=3, fade_out_ms=250)
        audio_props = audio_updated["data"]["tracks"][1]["clips"][0]["properties"]
        self.assertEqual(audio_props["gain_db"], 3.0)
        self.assertEqual(audio_props["fade_out_ms"], 250)

        image_path = self.base / "still.png"
        image_path.write_bytes(b"still-image")
        image = import_asset(ws, pr, str(image_path), "Still", asset_type="image")
        image_timeline = {
            "tracks": [{"name": "Visual", "track_type": "video", "clips": [
                {"clip_type": "image", "asset_id": image["id"], "start_ms": 0, "duration_ms": 1000,
                 "properties": {"gain_db": -3}},
            ]}],
        }
        with self.assertRaisesRegex(WorkspaceError, "Properti audio"):
            create_edit_project(ws, pr, "Bad props", image_timeline)

        update_edit_track(ws, pr, edit_id, visual["id"], locked=True)
        with self.assertRaisesRegex(WorkspaceError, "Track terkunci"):
            update_edit_clip(ws, pr, edit_id, visual["id"], video_clip, gain_db=0)
        archive_edit_project(ws, pr, edit_id)
        with self.assertRaisesRegex(WorkspaceError, "diarsipkan"):
            update_edit_clip(ws, pr, edit_id, audio["id"], audio_clip, gain_db=0)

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
        clip_updated = dispatch("editing.clip.update", {**base, "title": "Cut 1", "gain_db": -3,
                                                         "fade_in_ms": 500, "fade_out_ms": 250})
        props = clip_updated["data"]["tracks"][0]["clips"][0]["properties"]
        self.assertEqual(props["gain_db"], -3.0)
        self.assertEqual(props["fade_in_ms"], 500)
        self.assertEqual(props["fade_out_ms"], 250)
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
                       "editing.clip.update", "editing.track.add", "editing.track.update"):
            self.assertIn(action, CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_clip_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_track_management"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_audio_gain_fade_qc"])

    def test_add_clip_and_visual_text_properties_commit_revisions(self):
        ws, pr = self.workspace["id"], self.project["id"]
        record = create_edit_project(ws, pr, "Layers", self.timeline())
        edit_id = record["id"]
        visual = record["data"]["tracks"][0]
        added_track = add_edit_track(ws, pr, edit_id, name="Caption", track_type="text")
        text_track = next(track for track in added_track["data"]["tracks"] if track["name"] == "Caption")
        added = add_edit_clip(
            ws, pr, edit_id, text_track["id"], clip_type="text", title="Judul",
            start_ms=500, duration_ms=1500,
            properties={"text": "Halo dunia", "font_size": 32, "font_color": "#ffcc00",
                        "box": True, "box_color": "#000000", "align": "center", "x": 0.1, "y": 0.8, "opacity": 0.9},
        )
        self.assertEqual(added["revision"], 3)
        text_clip = next(track for track in added["data"]["tracks"] if track["id"] == text_track["id"])["clips"][0]
        self.assertEqual(text_clip["properties"]["text"], "Halo dunia")
        self.assertEqual(text_clip["properties"]["font_size"], 32)
        self.assertEqual(text_clip["properties"]["align"], "center")

        with self.assertRaisesRegex(WorkspaceError, "bertabrakan"):
            add_edit_clip(ws, pr, edit_id, text_track["id"], clip_type="text",
                          start_ms=1000, duration_ms=1000, properties={"text": "Bentrok"})
        with self.assertRaisesRegex(WorkspaceError, "tidak cocok"):
            add_edit_clip(ws, pr, edit_id, text_track["id"], clip_type="video",
                          asset_id=self.video["id"], start_ms=0, duration_ms=1000)
        with self.assertRaisesRegex(WorkspaceError, "wajib memiliki properti text"):
            add_edit_clip(ws, pr, edit_id, text_track["id"], clip_type="text",
                          start_ms=0, duration_ms=500, properties={})
        with self.assertRaisesRegex(WorkspaceError, "font_size"):
            add_edit_clip(ws, pr, edit_id, text_track["id"], clip_type="text",
                          start_ms=0, duration_ms=500, properties={"text": "X", "font_size": 4})
        with self.assertRaisesRegex(WorkspaceError, "#RRGGBB"):
            add_edit_clip(ws, pr, edit_id, text_track["id"], clip_type="text",
                          start_ms=0, duration_ms=500, properties={"text": "X", "font_color": "red"})
        with self.assertRaisesRegex(WorkspaceError, "karakter"):
            add_edit_clip(ws, pr, edit_id, text_track["id"], clip_type="text",
                          start_ms=0, duration_ms=500, properties={"text": "{\\b1}X"})

        updated = update_edit_clip(
            ws, pr, edit_id, text_track["id"], text_clip["id"],
            properties={"text": "Halo baru", "align": "right", "box": None},
        )
        changed = next(track for track in updated["data"]["tracks"] if track["id"] == text_track["id"])["clips"][0]
        self.assertEqual(changed["properties"]["text"], "Halo baru")
        self.assertEqual(changed["properties"]["align"], "right")
        self.assertNotIn("box", changed["properties"])

        overlay = update_edit_clip(
            ws, pr, edit_id, visual["id"], visual["clips"][0]["id"],
            properties={"scale": 0.4, "x": 0.55, "y": 0.1, "opacity": 0.8},
        )
        overlay_props = overlay["data"]["tracks"][0]["clips"][0]["properties"]
        self.assertEqual(overlay_props["scale"], 0.4)
        self.assertEqual(overlay_props["opacity"], 0.8)
        with self.assertRaisesRegex(WorkspaceError, "scale"):
            update_edit_clip(ws, pr, edit_id, visual["id"], visual["clips"][0]["id"], properties={"scale": 2})
        with self.assertRaisesRegex(WorkspaceError, "Properti teks"):
            update_edit_clip(ws, pr, edit_id, visual["id"], visual["clips"][0]["id"], properties={"text": "no"})
        with self.assertRaisesRegex(WorkspaceError, "Properti visual"):
            update_edit_clip(ws, pr, edit_id, record["data"]["tracks"][1]["id"],
                             record["data"]["tracks"][1]["clips"][0]["id"], properties={"opacity": 0.5})

        added_overlay = add_edit_clip(
            ws, pr, edit_id, visual["id"], clip_type="video", asset_id=self.video["id"],
            start_ms=5000, duration_ms=2000, source_in_ms=0,
            properties={"scale": 0.3, "x": 0.7, "y": 0.05, "opacity": 0.75},
        )
        visual_clips = added_overlay["data"]["tracks"][0]["clips"]
        self.assertEqual(len(visual_clips), 2)
        self.assertEqual(visual_clips[1]["properties"]["scale"], 0.3)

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
        clip_updated = dispatch("editing.clip.update", {**base, "title": "Cut 1", "gain_db": -3,
                                                         "fade_in_ms": 500, "fade_out_ms": 250,
                                                         "properties": {"scale": 0.5, "x": 0.2, "y": 0.3, "opacity": 0.9}})
        props = clip_updated["data"]["tracks"][0]["clips"][0]["properties"]
        self.assertEqual(props["gain_db"], -3.0)
        self.assertEqual(props["fade_in_ms"], 500)
        self.assertEqual(props["fade_out_ms"], 250)
        self.assertEqual(props["scale"], 0.5)
        added_text = dispatch("editing.track.add", {"workspace_id": ws, "project_id": pr, "id": edit_id,
                                                  "name": "Caption", "track_type": "captions"})
        captions = next(track for track in added_text["data"]["tracks"] if track["name"] == "Caption")
        with_clip = dispatch("editing.clip.add", {"workspace_id": ws, "project_id": pr, "id": edit_id,
                                                "track_id": captions["id"], "clip_type": "text",
                                                "start_ms": 0, "duration_ms": 2000,
                                                "properties": {"text": "Subtitle satu"}})
        caption_clip = next(track for track in with_clip["data"]["tracks"] if track["id"] == captions["id"])["clips"][0]
        self.assertEqual(caption_clip["properties"]["text"], "Subtitle satu")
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
                       "editing.clip.add", "editing.clip.update", "editing.track.add", "editing.track.update"):
            self.assertIn(action, CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_clip_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_track_management"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_audio_gain_fade_qc"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_visual_compositing"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_text_overlays"])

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

    def test_transition_type_validation_and_update(self):
        ws, pr = self.workspace["id"], self.project["id"]
        record = create_edit_project(ws, pr, "Transitions", self.timeline())
        edit_id = record["id"]
        track = record["data"]["tracks"][0]
        clip_id = track["clips"][0]["id"]
        with self.assertRaisesRegex(WorkspaceError, "tidak didukung"):
            update_edit_clip(ws, pr, edit_id, track["id"], clip_id,
                             transition_out={"type": "not-a-real-xfade", "duration_ms": 500})
        updated = update_edit_clip(ws, pr, edit_id, track["id"], clip_id,
                                   transition_out={"type": "wipeleft", "duration_ms": 700})
        clip = updated["data"]["tracks"][0]["clips"][0]
        self.assertEqual(clip["transition_out"]["type"], "wipeleft")
        self.assertEqual(clip["transition_out"]["duration_ms"], 700)
        cleared = update_edit_clip(ws, pr, edit_id, track["id"], clip_id, transition_out=None)
        self.assertIsNone(cleared["data"]["tracks"][0]["clips"][0]["transition_out"])


if __name__ == "__main__":
    unittest.main()


class ScenePlanBuildTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces")})
        self.env.start()
        self.workspace = create_workspace("Scene Plan Lab")
        self.project = create_project(self.workspace["id"], "Scene to Edit")
        self._write_video("shot-a.mp4", b"video-a-bytes")
        self._write_video("shot-b.mp4", b"video-b-bytes")
        self._write_audio("voice.mp3", b"audio-bytes")
        self.video_a = import_asset(self.workspace["id"], self.project["id"], str(self.base / "shot-a.mp4"), "Shot A", asset_type="video")
        self.video_b = import_asset(self.workspace["id"], self.project["id"], str(self.base / "shot-b.mp4"), "Shot B", asset_type="video")
        self.audio = import_asset(self.workspace["id"], self.project["id"], str(self.base / "voice.mp3"), "Voice", asset_type="audio")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def _write_video(self, name: str, payload: bytes) -> None:
        (self.base / name).write_bytes(payload)

    def _write_audio(self, name: str, payload: bytes) -> None:
        (self.base / name).write_bytes(payload)

    def _plan(self, scenes: list[dict] | None = None) -> dict:
        if not hasattr(self, "_planned"):
            self._planned = True
            return create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "Test angle", "duration_seconds": 20},
            scenes=scenes if scenes is not None else [
                {"title": "Opening", "duration_seconds": 4, "asset_ids": [self.video_a["id"]],
                 "media_requirements": [{"media_type": "video", "description": "Opening footage",
                                         "asset_assignment": self.video_a["id"],
                                         "intended_use": "B-roll opening",
                                         "rights_constraints": "approved"}]},
                {"title": "Middle", "duration_seconds": 6, "asset_ids": [self.video_b["id"]],
                 "media_requirements": [{"media_type": "video", "description": "Middle footage",
                                         "asset_assignment": self.video_b["id"],
                                         "intended_use": "B-roll middle",
                                         "rights_constraints": "approved"},
                                        {"media_type": "audio", "description": "Narration",
                                         "asset_assignment": self.audio["id"],
                                         "intended_use": "Voice over",
                                         "rights_constraints": "approved"}]},
                {"title": "Close", "duration_seconds": 3, "asset_ids": [self.video_b["id"]]},
            ],
        )
        return get_plan(self.workspace["id"], self.project["id"])

    def test_build_creates_multi_clip_edit_project_with_audio_and_manifest(self):
        plan = self._plan()
        edit = build_edit_project_from_plan(
            self.workspace["id"], self.project["id"], title="Scene cut v1",
        )
        self.assertEqual(edit["revision"], 1)
        self.assertEqual(edit["scene_plan"]["scene_count"], 3)
        self.assertEqual(edit["scene_plan_revision"], plan["revision"])
        tracks = {track["track_type"]: track for track in edit["data"]["tracks"]}
        visual = tracks["video"]["clips"]
        audio = tracks["audio"]["clips"]
        self.assertEqual(len(visual), 3)
        self.assertEqual([clip["asset_id"] for clip in visual],
                         [self.video_a["id"], self.video_b["id"], self.video_b["id"]])
        self.assertEqual([clip["duration_ms"] for clip in visual], [4000, 6000, 3000])
        self.assertEqual([clip["start_ms"] for clip in visual], [0, 4000, 10000])
        self.assertEqual(len(audio), 1)
        self.assertEqual(audio[0]["asset_id"], self.audio["id"])
        self.assertEqual(audio[0]["start_ms"], 4000)
        # Source assets are referenced, never duplicated or rewritten.
        self.assertEqual({clip["asset_id"] for clip in visual},
                         {self.video_a["id"], self.video_b["id"]})
        # One media row per plan link plus one resolved requirement per scene.
        self.assertEqual(edit["scene_plan"]["totals"]["accepted"], 5)
        self.assertEqual(edit["scene_plan"]["totals"]["rejected"], 0)
        rows = [row for scene in edit["scene_plan"]["scenes"] for row in scene["media_rows"]]
        self.assertEqual(len(rows), 5)
        self.assertTrue(edit["scene_plan"]["scenes"][0]["usable_clips"] == 1)

    def test_build_is_idempotent_but_records_two_build_entries(self):
        self._plan()
        first = build_edit_project_from_plan(self.workspace["id"], self.project["id"], title="Built")
        second = build_edit_project_from_plan(self.workspace["id"], self.project["id"], title="Built again")
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(first["revision"], 1)
        self.assertEqual(second["revision"], 1)
        builds = list_scene_plan_builds(self.workspace["id"], self.project["id"], first["id"])
        self.assertEqual(len(builds), 1)
        self.assertEqual(builds[0]["scene_plan_revision"], 1)
        self.assertEqual(len(builds[0]["manifest"]["scenes"]), 3)

    def test_build_pins_scene_plan_revision_and_rejects_stale_revision(self):
        self._plan()
        build_edit_project_from_plan(
            self.workspace["id"], self.project["id"], title="Pinned",
        )
        update_plan(
            self.workspace["id"], self.project["id"],
            scenes=[{"title": "Changed before the stale build", "duration_seconds": 4,
                     "asset_ids": [self.video_a["id"]]}],
        )
        with self.assertRaises(WorkspaceError):
            build_edit_project_from_plan(
                self.workspace["id"], self.project["id"], title="Stale",
                scene_plan_revision=1,
            )
        update_plan(self.workspace["id"], self.project["id"],
                    scenes=[{"title": "Revised", "duration_seconds": 5,
                             "asset_ids": [self.video_a["id"]]}])
        built = build_edit_project_from_plan(self.workspace["id"], self.project["id"], title="Fresh")
        self.assertEqual(built["scene_plan_revision"], 3)
        fresh_id = built["id"]
        builds_now = list_scene_plan_builds(self.workspace["id"], self.project["id"], fresh_id)
        self.assertEqual(len(builds_now), 1)
        self.assertEqual(len(built["data"]["tracks"][0]["clips"]), 1)
        self.assertEqual([c["duration_ms"] for c in built["data"]["tracks"][0]["clips"]], [5000])
        self.assertEqual(built["scene_plan"]["scenes"][0]["scene_title"], "Revised")

    def test_build_rejects_scene_without_usable_media(self):
        self._plan()
        blocked = import_asset(self.workspace["id"], self.project["id"], str(self.base / "voice.mp3"), "Voice", asset_type="audio")
        update_plan(
            self.workspace["id"], self.project["id"],
            scenes=[{"title": "Only graphic", "duration_seconds": 2}],
        )
        with self.assertRaises(WorkspaceError) as raised:
            build_edit_project_from_plan(self.workspace["id"], self.project["id"], title="Blocked")
        self.assertIn("belum memiliki klip visual", str(raised.exception))

    def test_build_reports_asset_that_is_linked_but_not_usable(self):
        asset = import_asset(self.workspace["id"], self.project["id"], str(self.base / "shot-a.mp4"), "Shot A", asset_type="video")
        self._plan([
            {"title": "Opening", "duration_seconds": 4, "asset_ids": [asset["id"]]},
            {"title": "Middle", "duration_seconds": 6, "asset_ids": [self.video_b["id"]]},
        ])
        record = get_asset(self.workspace["id"], self.project["id"], asset["id"])
        record["rights_state"] = "restricted"
        asset_dir = _project_root(self.workspace["id"]) / self.project["id"] / "media" / "assets"
        asset_dir.mkdir(parents=True, exist_ok=True)
        _write(asset_dir, asset_dir / f"{asset['id']}.json", record)
        edit = build_edit_project_from_plan(self.workspace["id"], self.project["id"], title="With rights")
        self.assertGreaterEqual(edit["scene_plan"]["totals"]["rejected"], 1)
        row = edit["scene_plan"]["scenes"][0]["media_rows"][0]
        self.assertEqual(row["match_basis"], "scene_plan_asset_id")
        self.assertEqual(row["rights_state"], "restricted")
        self.assertFalse(row["usable_for_edit"])
        self.assertTrue(row["blocking"])

    def test_build_rejects_invalid_scene_duration(self):
        self._plan([{"title": "Short", "duration_seconds": 1,
                     "asset_ids": [self.video_a["id"]]}])
        with self.assertRaises(WorkspaceError):
            update_plan(
                self.workspace["id"], self.project["id"],
                scenes=[{"title": "Short", "duration_seconds": 0,
                         "asset_ids": [self.video_a["id"]]}],
            )
        self.assertEqual(get_plan(self.workspace["id"], self.project["id"])["scenes"][0]["duration_seconds"], 1)
        build_edit_project_from_plan(
            self.workspace["id"], self.project["id"], title="Short one second",
        )
        self.assertTrue((self.base / "voice.mp3").exists())

    def test_build_exposes_compact_summary_and_build_list(self):
        plan = self._plan()
        edit = build_edit_project_from_plan(
            self.workspace["id"], self.project["id"], title="Summary build",
            scene_plan_revision=plan["revision"],
        )
        self.assertEqual(edit["build"]["build_count"], 1)
        self.assertEqual(edit["build"]["totals"]["scenes"], 3)
        self.assertEqual(edit["build"]["totals"]["accepted"], 5)
        self.assertEqual(edit["build"]["totals"]["rejected"], 0)
        records = list_scene_plan_builds(self.workspace["id"], self.project["id"], edit["id"])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["edit_project_id"], edit["id"])
        self.assertEqual(records[0]["scene_plan_revision"], plan["revision"])
        self.assertEqual(records[0]["manifest"]["totals"]["scenes"], 3)

    def test_build_is_project_scoped(self):
        self._plan()
        other = create_project(self.workspace["id"], "Other Scene Project")
        with self.assertRaises(WorkspaceError):
            build_edit_project_from_plan(self.workspace["id"], other["id"], title="Wrong")
