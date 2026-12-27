import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from engine.artifacts import create_artifact
from engine.assets import get_asset, import_asset, open_asset_stream
from engine.bridge import dispatch
from engine.cs_mcp_server import TOOLS, handle_message
from engine.editing import (
    compare_edit_revisions, create_edit_project, list_edit_projects, plan_adaptive_edit,
    update_edit_project,
)
from engine.planning import create_plan
from engine.projects import create_project
from engine.render import render_edit_project, verify_timeline_render
from engine.workspaces import WorkspaceError, create_workspace


SOURCE_VIDEO_PROBE = {
    "streams": [
        {"codec_type": "video", "codec_name": "h264", "width": 640, "height": 360},
        {"codec_type": "audio", "codec_name": "aac"},
    ],
    "format": {"format_name": "mov,mp4", "duration": "10.0"},
}
SOURCE_IMAGE_PROBE = {
    "streams": [{"codec_type": "video", "codec_name": "png", "width": 640, "height": 360}],
    "format": {"format_name": "png_pipe", "duration": "0"},
}


class EditDeliveryPlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.bin_dir = self.base / "bin"
        self.bin_dir.mkdir()
        self.ffmpeg = self.bin_dir / "fake-ffmpeg"
        self.ffmpeg.write_text(
            "#!/bin/sh\n"
            "out=\"\"\n"
            "for a in \"$@\"; do out=\"$a\"; done\n"
            "printf '%s' '${FAKE_STILL_BYTES:-fake-png-bytes}' > \"$out\"\n"
            "exit 0\n",
            encoding="utf-8",
        )
        self.ffmpeg.chmod(0o755)
        self.ffprobe = self.bin_dir / "fake-ffprobe"
        self.ffprobe.write_text("#!/bin/sh\nprintf '%s' '{}'\nexit 0\n", encoding="utf-8")
        self.ffprobe.chmod(0o755)
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces"),
            "CSNEXT_FFMPEG": str(self.ffmpeg),
            "CSNEXT_FFPROBE": str(self.ffprobe),
        })
        self.env.start()
        self.ws = create_workspace("Delivery Lab")["id"]
        self.pr = create_project(self.ws, "Delivery Project")["id"]
        self.video = self._asset("clip.mp4", b"source-video-bytes", "video")
        self.image = self._asset("still.png", b"source-image-bytes", "image")
        self.audio = self._asset("voice.wav", b"source-audio-bytes", "audio")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def _asset(self, name: str, data: bytes, asset_type: str) -> dict:
        source = self.base / name
        source.write_bytes(data)
        return import_asset(self.ws, self.pr, str(source), name, asset_type=asset_type)

    def _probe_side_effect(self, *args, **kwargs):
        path = Path(args[0])
        if path.suffix == ".png":
            return json.loads(json.dumps({
                "streams": [{"codec_type": "video", "codec_name": "png", "width": 320, "height": 180}],
                "format": {"format_name": "png_pipe", "duration": "0"},
            }))
        return json.loads(json.dumps(SOURCE_VIDEO_PROBE))

    def _visual_timeline(self, deliverable="image", tracks=None):
        return {
            "deliverable_type": deliverable,
            "settings": {"width": 320, "height": 180},
            "tracks": tracks if tracks is not None else [{
                "name": "Visual", "track_type": "video",
                "clips": [
                    {"clip_type": "video", "asset_id": self.video["id"], "start_ms": 0, "duration_ms": 5000},
                    {"clip_type": "image", "asset_id": self.image["id"], "start_ms": 5000, "duration_ms": 2000,
                     "notes": "Penutup"},
                ],
            }],
        }

    def _plan(self):
        return create_plan(
            self.ws, self.pr,
            concept={"angle": "Test angle", "duration_seconds": 9},
            scenes=[
                {"title": "Opening", "duration_seconds": 4, "asset_ids": [self.video["id"]],
                 "media_requirements": [
                     {"media_type": "video", "description": "Opening footage",
                      "asset_assignment": self.video["id"], "intended_use": "B-roll",
                      "rights_constraints": "approved"},
                     {"media_type": "audio", "description": "Narration",
                      "asset_assignment": self.audio["id"], "intended_use": "Voice over",
                      "rights_constraints": "approved"},
                 ]},
                {"title": "Close", "duration_seconds": 5, "asset_ids": [self.image["id"]]},
            ],
        )

    # --- revision comparison ---

    def test_compare_edit_revisions_reports_changes_and_is_read_only(self):
        timeline = self._visual_timeline("video")
        edit = create_edit_project(self.ws, self.pr, "Two clips", timeline)
        data = timeline
        data["tracks"][0]["id"] = edit["data"]["tracks"][0]["id"]
        data["tracks"][0]["clips"][1]["id"] = edit["data"]["tracks"][0]["clips"][1]["id"]
        visual = data["tracks"][0]
        second_clip_id = visual["clips"][1]["id"]
        visual["clips"][1]["title"] = "Penutup baru"
        visual["clips"][1]["notes"] = "Diubah"
        visual["clips"].pop(0)
        visual["clips"][0]["start_ms"] = 0
        data["settings"]["width"] = 640
        data["tracks"].append({
            "name": "Teks", "track_type": "text", "order": 1,
            "clips": [{"clip_type": "text", "start_ms": 0, "duration_ms": 1000,
                       "properties": {"text": "Halo"}}],
        })
        updated = update_edit_project(self.ws, self.pr, edit["id"], data=data)
        before = get_asset(self.ws, self.pr, self.image["id"])
        diff = compare_edit_revisions(self.ws, self.pr, edit["id"], 1, updated["revision"])
        self.assertEqual(diff["kind"], "csnext_edit_revision_comparison")
        self.assertTrue(diff["changed"])
        self.assertEqual(diff["from_revision"], 1)
        self.assertEqual(diff["to_revision"], 2)
        self.assertEqual(diff["totals"]["clips_added"], 1)
        self.assertEqual(diff["totals"]["clips_removed"], 1)
        self.assertEqual(diff["totals"]["clips_changed"], 1)
        self.assertEqual(diff["totals"]["tracks_added"], 1)
        self.assertEqual(diff["totals"]["settings_changed"], 1)
        changed_clip = diff["clips"]["changed"][0]
        self.assertEqual(changed_clip["clip_id"], second_clip_id)
        fields = {item["field"] for item in changed_clip["changes"]}
        self.assertEqual(fields, {"start_ms", "title", "notes"})
        self.assertEqual(diff["duration"]["to_ms"], 2000)
        self.assertEqual(diff["duration"]["delta_ms"], -5000)
        unchanged = compare_edit_revisions(self.ws, self.pr, edit["id"], 2, updated["revision"])
        self.assertFalse(unchanged["changed"])
        # Read-only: the Edit Project and source asset did not change.
        stored = list_edit_projects(self.ws, self.pr)[0]
        self.assertEqual(stored["revision"], updated["revision"])
        self.assertEqual(get_asset(self.ws, self.pr, self.image["id"])["sha256"], before["sha256"])
        bridged = dispatch("editing.revisions.compare", {
            "workspace_id": self.ws, "project_id": self.pr, "id": edit["id"],
            "from_revision": 1, "to_revision": 2,
        })
        self.assertEqual(bridged["totals"]["clips_changed"], 1)
        with self.assertRaises(WorkspaceError):
            compare_edit_revisions(self.ws, self.pr, edit["id"], 1, 99)

    # --- adaptive edit plan ---

    def test_plan_adaptive_edit_derives_from_content_type_and_never_saves(self):
        self._plan()
        create_artifact(self.ws, self.pr, "concept", "Carousel concept", {"angle": "Test", "format": "carousel"})
        plan = plan_adaptive_edit(self.ws, self.pr, title="Rencana carousel")
        self.assertEqual(plan["kind"], "csnext_adaptive_edit_plan")
        self.assertEqual(plan["deliverable_type"], "carousel")
        self.assertFalse(plan["saved"])
        self.assertTrue(any("carousel" in line for line in plan["rationale"]))
        self.assertEqual(plan["plan"]["deliverable_type"], "carousel")
        self.assertEqual(plan["plan"]["settings"]["width"], 1920)
        self.assertEqual(plan["plan"]["settings"]["height"], 1080)
        self.assertEqual(len(plan["plan"]["tracks"][0]["clips"]), 2)
        self.assertEqual(plan["source"]["accepted_media"], 3)
        self.assertEqual(plan["source"]["scene_count"], 2)
        # Nothing was saved automatically.
        self.assertEqual(list_edit_projects(self.ws, self.pr), [])

    def test_plan_adaptive_edit_respects_user_inputs_and_reports_gaps(self):
        self._plan()
        plan = plan_adaptive_edit(
            self.ws, self.pr, deliverable_type="video", aspect_ratio="9:16",
            platform="TikTok", target_duration_seconds=30, title="Rencana video TikTok",
            notes="Catatan rencana",
        )
        self.assertEqual(plan["deliverable_type"], "video")
        self.assertEqual(plan["aspect_ratio"], "9:16")
        self.assertEqual(plan["settings"]["width"], 1080)
        self.assertEqual(plan["settings"]["height"], 1920)
        self.assertEqual(plan["settings"]["frame_rate"], 30.0)
        self.assertEqual(plan["settings"]["loudness_target_lufs"], -14.0)
        self.assertEqual(plan["plan"]["notes"], "Catatan rencana")
        self.assertEqual(plan["source"]["duration_delta_ms"], -21000)
        self.assertTrue(any("target" in gap for gap in plan["gaps"]))
        self.assertTrue(any("loudness" in line for line in plan["rationale"]))
        # Saving is an explicit separate step.
        created = dispatch("editing.project.create", {
            "workspace_id": self.ws, "project_id": self.pr,
            "title": plan["title"], "data": plan["plan"],
        })
        self.assertEqual(created["data"]["deliverable_type"], "video")
        self.assertEqual(len(created["data"]["tracks"][0]["clips"]), 2)
        bridged = dispatch("editing.project.plan_adaptive", {
            "workspace_id": self.ws, "project_id": self.pr,
            "deliverable_type": "video", "aspect_ratio": "1:1",
        })
        self.assertEqual(bridged["settings"]["width"], 1080)
        self.assertEqual(bridged["settings"]["height"], 1080)
        with self.assertRaises(WorkspaceError):
            plan_adaptive_edit(self.ws, self.pr, aspect_ratio="7:3")
        with self.assertRaises(WorkspaceError):
            plan_adaptive_edit(self.ws, self.pr, deliverable_type="animation")

    def test_plan_adaptive_edit_audio_requires_audio_source(self):
        self._plan()
        plan = plan_adaptive_edit(self.ws, self.pr, deliverable_type="audio")
        self.assertEqual(plan["deliverable_type"], "audio")
        self.assertEqual([track["track_type"] for track in plan["plan"]["tracks"]], ["audio"])
        self.assertEqual(len(plan["plan"]["tracks"][0]["clips"]), 1)

    def test_plan_adaptive_edit_requires_scene_plan(self):
        with self.assertRaises(WorkspaceError):
            plan_adaptive_edit(self.ws, self.pr)

    # --- non-video deliverable render ---

    def test_still_render_imports_png_and_verifies(self):
        edit = create_edit_project(self.ws, self.pr, "Still cut", self._visual_timeline("image"))
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"], still_time_ms=5500)
            verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertEqual(record["kind"], "csnext_timeline_render")
        self.assertEqual(record["operation"], "timeline_still")
        self.assertEqual(record["deliverable_type"], "image")
        self.assertEqual(record["still_time_ms"], 5500)
        self.assertEqual(record["output"]["asset_type"], "image")
        self.assertEqual(record["clips"][0]["asset_id"], self.image["id"])
        self.assertEqual(record["clips"][0]["frame_time_ms"], 500)
        self.assertEqual(record["qc"]["width"], 320)
        self.assertEqual(record["qc"]["height"], 180)
        self.assertTrue(record["qc"]["passed"])
        asset = get_asset(self.ws, self.pr, record["output"]["asset_id"], verify_file=True)
        self.assertEqual(asset["asset_type"], "image")
        self.assertTrue(verification["verified"])
        self.assertFalse(verification["stale"])
        self.assertEqual(verification["deliverable_type"], "image")
        self.assertEqual(verification["qc"]["width"], 320)
        with self.assertRaises(WorkspaceError):
            render_edit_project(self.ws, self.pr, edit["id"], still_time_ms=999999)

    def test_still_render_composites_active_overlay_and_text_layers(self):
        timeline = self._visual_timeline("image")
        timeline["tracks"].append({
            "name": "Logo", "track_type": "graphics", "order": 1,
            "clips": [{"clip_type": "image", "asset_id": self.image["id"], "start_ms": 0, "duration_ms": 5000,
                       "properties": {"scale": 0.3, "x": 0.1, "y": 0.1, "opacity": 0.8}}],
        })
        timeline["tracks"].append({
            "name": "Teks", "track_type": "text", "order": 2,
            "clips": [{"clip_type": "text", "start_ms": 4000, "duration_ms": 3000,
                       "properties": {"text": "Halo layar", "align": "center"}}],
        })
        edit = create_edit_project(self.ws, self.pr, "Still overlay", timeline)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"], still_time_ms=4500)
        self.assertEqual(record["qc"]["overlay_count"], 1)
        self.assertEqual(record["qc"]["text_count"], 1)
        self.assertEqual(record["qc"]["visual_track_count"], 3)
        self.assertEqual(record["overlay_count"], 1)
        self.assertEqual(record["text_count"], 1)
        self.assertEqual(len(record["overlays"]), 2)
        kinds = {item["kind"] for item in record["overlays"]}
        self.assertEqual(kinds, {"media", "text"})
        text_overlay = next(item for item in record["overlays"] if item["kind"] == "text")
        self.assertEqual(text_overlay["text"], "Halo layar")
        media_overlay = next(item for item in record["overlays"] if item["kind"] == "media")
        self.assertEqual(media_overlay["asset_id"], self.image["id"])
        self.assertEqual(media_overlay["frame_time_ms"], 4500)
        self.assertIn("Overlay media dan lapisan teks", record["limitations"][1])

    def test_carousel_render_includes_layers_active_in_each_slide(self):
        timeline = self._visual_timeline("carousel")
        timeline["tracks"].append({
            "name": "Logo", "track_type": "graphics", "order": 1,
            "clips": [{"clip_type": "image", "asset_id": self.image["id"], "start_ms": 0, "duration_ms": 5000}],
        })
        timeline["tracks"].append({
            "name": "Teks", "track_type": "text", "order": 2,
            "clips": [{"clip_type": "text", "start_ms": 5000, "duration_ms": 2000,
                       "properties": {"text": "Slide kedua", "align": "center"}}],
        })
        edit = create_edit_project(self.ws, self.pr, "Carousel overlay", timeline)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertEqual(record["overlay_count"], 1)
        self.assertEqual(record["text_count"], 1)
        self.assertEqual(record["qc"]["overlay_count"], 1)
        self.assertEqual(record["qc"]["text_count"], 1)
        self.assertEqual(record["qc"]["visual_track_count"], 3)
        self.assertEqual({item["slide_index"] for item in record["overlays"]}, {1, 2})

    def test_carousel_render_writes_slides_and_zip(self):
        edit = create_edit_project(self.ws, self.pr, "Carousel cut", self._visual_timeline("carousel"))
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"])
            verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertEqual(record["operation"], "timeline_carousel")
        self.assertEqual(record["deliverable_type"], "carousel")
        self.assertEqual(record["slide_count"], 2)
        self.assertEqual(len(record["slides"]), 2)
        self.assertEqual([slide["frame_time_ms"] for slide in record["slides"]], [2500, 6000])
        for slide in record["slides"]:
            slide_asset = get_asset(self.ws, self.pr, slide["slide_asset_id"], verify_file=True)
            self.assertEqual(slide_asset["asset_type"], "image")
        output = get_asset(self.ws, self.pr, record["output"]["asset_id"], verify_file=True)
        self.assertEqual(output["asset_type"], "project_file")
        stream, _stored = open_asset_stream(self.ws, self.pr, output["id"])
        with stream:
            archive_bytes = stream.read()
        archive_path = self.base / "carousel-out.zip"
        archive_path.write_bytes(archive_bytes)
        with zipfile.ZipFile(archive_path) as archive:
            self.assertEqual(
                sorted(archive.namelist()),
                ["manifest.json", "slides/slide-01.png", "slides/slide-02.png"],
            )
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        self.assertEqual(manifest["kind"], "csnext_carousel")
        self.assertEqual(manifest["slide_count"], 2)
        self.assertTrue(verification["verified"])
        self.assertEqual(verification["slide_count"], 2)
        self.assertEqual(verification["qc"]["slide_count"], 2)

    def test_document_render_builds_markdown_from_timeline_notes_and_text(self):
        timeline = self._visual_timeline("document")
        timeline["notes"] = "Catatan utama dokumen"
        timeline["tracks"].append({
            "name": "Teks", "track_type": "text", "order": 1,
            "clips": [{"clip_type": "text", "start_ms": 0, "duration_ms": 2000,
                       "properties": {"text": "Judul di layar"}}],
        })
        edit = create_edit_project(self.ws, self.pr, "Artikel cut", timeline)
        record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertEqual(record["operation"], "timeline_document")
        self.assertEqual(record["deliverable_type"], "document")
        self.assertEqual(record["output"]["asset_type"], "document")
        self.assertEqual(record["qc"]["clip_count"], 2)
        self.assertEqual(record["qc"]["text_count"], 1)
        self.assertEqual(record["text_layers"][0]["text"], "Judul di layar")
        self.assertTrue(record["qc"]["passed"])
        stream, _stored = open_asset_stream(self.ws, self.pr, record["output"]["asset_id"])
        with stream:
            body = stream.read().decode("utf-8")
        self.assertTrue(body.startswith("# Artikel cut"))
        self.assertIn("Catatan utama dokumen", body)
        self.assertIn("### 2. still.png", body)
        self.assertIn("Penutup", body)
        self.assertIn("Judul di layar", body)
        self.assertIn(self.video["id"], body)
        verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertTrue(verification["verified"])
        self.assertEqual(verification["deliverable_type"], "document")

    def test_unknown_deliverable_is_rejected(self):
        edit = create_edit_project(self.ws, self.pr, "Custom", self._visual_timeline("custom"))
        with self.assertRaises(WorkspaceError):
            render_edit_project(self.ws, self.pr, edit["id"])

    def test_real_ffmpeg_renders_still_and_carousel(self):
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("FFmpeg/FFprobe not available")
        real_assets = []
        for name, color in (("red.mp4", "red"), ("blue.mp4", "blue")):
            target = self.base / name
            result = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                 "-i", f"color=c={color}:s=160x90:d=1:r=10", "-c:v", "libx264",
                 "-pix_fmt", "yuv420p", str(target)],
                capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
            real_assets.append(import_asset(self.ws, self.pr, str(target), name, asset_type="video"))
        timeline = {
            "deliverable_type": "image",
            "settings": {"width": 160, "height": 90},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [
                    {"clip_type": "video", "asset_id": real_assets[0]["id"], "start_ms": 0, "duration_ms": 1000},
                    {"clip_type": "video", "asset_id": real_assets[1]["id"], "start_ms": 1000, "duration_ms": 1000},
                ],
            }],
        }
        still_edit = create_edit_project(self.ws, self.pr, "Real still", timeline)
        carousel_timeline = json.loads(json.dumps(timeline))
        carousel_timeline["deliverable_type"] = "carousel"
        carousel_edit = create_edit_project(self.ws, self.pr, "Real carousel", carousel_timeline)
        with patch.dict(os.environ, {"CSNEXT_FFMPEG": ffmpeg, "CSNEXT_FFPROBE": ffprobe}):
            still = render_edit_project(self.ws, self.pr, still_edit["id"], still_time_ms=1500)
            carousel = render_edit_project(self.ws, self.pr, carousel_edit["id"])
        self.assertTrue(still["qc"]["passed"])
        self.assertEqual(still["qc"]["width"], 160)
        self.assertEqual(still["qc"]["height"], 90)
        self.assertEqual(still["clips"][0]["asset_id"], real_assets[1]["id"])
        stream, _stored = open_asset_stream(self.ws, self.pr, still["output"]["asset_id"])
        with stream:
            png_bytes = stream.read()
        self.assertTrue(png_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertTrue(carousel["qc"]["passed"])
        self.assertEqual(carousel["slide_count"], 2)
        stream, _stored = open_asset_stream(self.ws, self.pr, carousel["output"]["asset_id"])
        with stream:
            archive_bytes = stream.read()
        archive_path = self.base / "real-carousel.zip"
        archive_path.write_bytes(archive_bytes)
        with zipfile.ZipFile(archive_path) as archive:
            names = archive.namelist()
        self.assertEqual(names, ["slides/slide-01.png", "slides/slide-02.png", "manifest.json"])

    # --- MCP surface ---

    def test_mcp_catalog_and_dispatch_expose_delivery_tools(self):
        names = {tool["name"] for tool in TOOLS}
        self.assertIn("cs.compare_edit_revisions", names)
        self.assertIn("cs.plan_adaptive_edit", names)
        scopes = {(self.ws, self.pr)}
        edit = create_edit_project(self.ws, self.pr, "MCP cut", self._visual_timeline("video"))
        updated = update_edit_project(self.ws, self.pr, edit["id"], title="MCP cut v2")
        response = handle_message({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "cs.compare_edit_revisions", "arguments": {
                "workspace_id": self.ws, "project_id": self.pr, "edit_id": edit["id"],
                "from_revision": 1, "to_revision": updated["revision"],
            }},
        }, scopes)
        self.assertFalse(response["result"]["isError"], response)
        diff = json.loads(response["result"]["content"][0]["text"])
        self.assertTrue(diff["changed"])
        self.assertTrue(diff["title"]["changed"])
        self._plan()
        response = handle_message({
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "cs.plan_adaptive_edit", "arguments": {
                "workspace_id": self.ws, "project_id": self.pr,
                "deliverable_type": "image", "aspect_ratio": "1:1",
            }},
        }, scopes)
        self.assertFalse(response["result"]["isError"], response)
        plan = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(plan["deliverable_type"], "image")
        self.assertEqual(plan["settings"]["width"], 1080)
        self.assertFalse(plan["saved"])
        invalid = handle_message({
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "cs.compare_edit_revisions", "arguments": {
                "workspace_id": self.ws, "project_id": self.pr, "edit_id": edit["id"],
                "from_revision": 0, "to_revision": 1,
            }},
        }, scopes)
        self.assertTrue(invalid["result"]["isError"])
        self.assertIn("from_revision must be a positive integer", invalid["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
