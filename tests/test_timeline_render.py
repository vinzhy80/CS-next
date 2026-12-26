import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.assets import get_asset, import_asset
from engine.bridge import CAPABILITIES, dispatch
from engine.editing import archive_edit_project, create_edit_project, update_edit_project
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


def output_probe(width=320, height=180, duration="7.0"):
    return {
        "streams": [{"codec_type": "video", "codec_name": "h264", "width": width, "height": height}],
        "format": {"format_name": "mov,mp4", "duration": duration},
    }


class TimelineRenderTests(unittest.TestCase):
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
            "printf '%s' \"${FAKE_RENDER_BYTES:-timeline-render-bytes}\" > \"$out\"\n"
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
        self.workspace = create_workspace("Timeline Lab")
        self.project = create_project(self.workspace["id"], "Timeline Project")
        self.ws = self.workspace["id"]
        self.pr = self.project["id"]
        self.video = self._asset("clip.mp4", b"source-video-bytes", "video")
        self.image = self._asset("still.png", b"source-image-bytes", "image")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def _asset(self, name: str, data: bytes, asset_type: str):
        source = self.base / name
        source.write_bytes(data)
        return import_asset(self.ws, self.pr, str(source), name, asset_type=asset_type)

    def _timeline(self):
        return {
            "deliverable_type": "video",
            "settings": {"width": 320, "height": 180, "frame_rate": 25},
            "tracks": [{
                "name": "Visual",
                "track_type": "video",
                "clips": [
                    {
                        "clip_type": "video", "asset_id": self.video["id"],
                        "start_ms": 0, "duration_ms": 5000,
                        "source_in_ms": 1000, "source_out_ms": 6000,
                    },
                    {
                        "clip_type": "image", "asset_id": self.image["id"],
                        "start_ms": 5000, "duration_ms": 2000,
                    },
                ],
            }],
        }

    def _probe_side_effect(self, *args, **kwargs):
        path = Path(args[0])
        if path.name.startswith("clip"):
            return json.loads(json.dumps(SOURCE_VIDEO_PROBE))
        if path.name.startswith("output"):
            return json.loads(json.dumps(output_probe()))
        return json.loads(json.dumps(SOURCE_IMAGE_PROBE))

    def test_timeline_sequence_renders_two_clips_and_verifies_revision(self):
        edit = create_edit_project(self.ws, self.pr, "Two clips", self._timeline())
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertEqual(record["kind"], "csnext_timeline_render")
        self.assertEqual(record["operation"], "timeline_sequence")
        self.assertEqual(record["edit_project_id"], edit["id"])
        self.assertEqual(record["rendered_revision"], 1)
        self.assertFalse(record["audio_included"])
        self.assertEqual([clip["clip_type"] for clip in record["clips"]], ["video", "image"])
        self.assertEqual(record["qc"]["clip_count"], 2)
        self.assertEqual(record["qc"]["width"], 320)
        self.assertEqual(record["qc"]["height"], 180)
        self.assertEqual(record["qc"]["duration_seconds"], 7.0)
        self.assertEqual(record["qc"]["expected_duration_seconds"], 7.0)
        self.assertEqual(record["output"]["asset_type"], "video")
        output = get_asset(self.ws, self.pr, record["output"]["asset_id"], verify_file=True)
        self.assertEqual(output["asset_type"], "video")

        verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertTrue(verification["verified"])
        self.assertEqual(verification["rendered_revision"], 1)
        self.assertEqual(verification["current_revision"], 1)
        self.assertFalse(verification["stale"])

        changed = self._timeline()
        changed["tracks"][0]["clips"].append({
            "clip_type": "image", "asset_id": self.image["id"],
            "start_ms": 7000, "duration_ms": 1000,
        })
        update_edit_project(self.ws, self.pr, edit["id"], data=changed)
        stale = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertTrue(stale["verified"])
        self.assertEqual(stale["rendered_revision"], 1)
        self.assertEqual(stale["current_revision"], 2)
        self.assertTrue(stale["stale"])

    def test_timeline_filter_graph_trims_scales_pads_and_concats(self):
        edit = create_edit_project(self.ws, self.pr, "Graph", self._timeline())
        commands = []

        class Result:
            returncode = 0

        def fake_run(command, *, timeout):
            commands.append(list(command))
            Path(command[-1]).write_bytes(b"graph-output")
            return Result()

        with patch("engine.render._run", side_effect=fake_run), \
                patch("engine.render._probe", side_effect=self._probe_side_effect):
            render_edit_project(self.ws, self.pr, edit["id"])
        ffmpeg = commands[0]
        graph = ffmpeg[ffmpeg.index("-filter_complex") + 1]
        self.assertIn("trim=start=1.000:duration=5.000,setpts=PTS-STARTPTS", graph)
        self.assertIn("scale=320:180:force_original_aspect_ratio=decrease", graph)
        self.assertIn("pad=320:180:(ow-iw)/2:(oh-ih)/2:color=black", graph)
        self.assertIn("fps=25,format=yuv420p,setsar=1", graph)
        self.assertIn("[v0][v1]concat=n=2:v=1:a=0[out]", graph)
        self.assertIn("-an", ffmpeg)
        self.assertIn("-loop", ffmpeg)
        self.assertEqual(ffmpeg[ffmpeg.index("-loop") + 1], "1")
        self.assertEqual(ffmpeg[ffmpeg.index("-loop") + 2], "-t")
        self.assertEqual(ffmpeg[ffmpeg.index("-loop") + 3], "2.000")
        self.assertEqual(ffmpeg[ffmpeg.index("-map") + 1], "[out]")

    def test_timeline_rejects_gaps_overlaps_and_out_of_range_sources(self):
        gap = self._timeline()
        gap["tracks"][0]["clips"][1]["start_ms"] = 5500
        edit = create_edit_project(self.ws, self.pr, "Gap", gap)
        with self.assertRaisesRegex(WorkspaceError, "kontigu"):
            render_edit_project(self.ws, self.pr, edit["id"])

        overlap = self._timeline()
        overlap["tracks"][0]["clips"][1]["start_ms"] = 4000
        edit = create_edit_project(self.ws, self.pr, "Overlap", overlap)
        with self.assertRaisesRegex(WorkspaceError, "kontigu"):
            render_edit_project(self.ws, self.pr, edit["id"])

        out_of_range = self._timeline()
        out_of_range["tracks"][0]["clips"][0]["source_in_ms"] = 9000
        out_of_range["tracks"][0]["clips"][0]["source_out_ms"] = None
        edit = create_edit_project(self.ws, self.pr, "Range", out_of_range)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            with self.assertRaisesRegex(WorkspaceError, "melebihi durasi Media Asset"):
                render_edit_project(self.ws, self.pr, edit["id"])

        narrow = self._timeline()
        narrow["tracks"][0]["clips"][0]["source_out_ms"] = 3000
        edit = create_edit_project(self.ws, self.pr, "Narrow", narrow)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            with self.assertRaisesRegex(WorkspaceError, "melebihi rentang sumber"):
                render_edit_project(self.ws, self.pr, edit["id"])

    def test_timeline_rejects_unsupported_scope_and_invalid_dimensions(self):
        edit = create_edit_project(self.ws, self.pr, "Scope", self._timeline())
        with self.assertRaisesRegex(WorkspaceError, "genap"):
            render_edit_project(self.ws, self.pr, edit["id"], width=321, height=180)

        second_track = self._timeline()
        second_track["tracks"].append({
            "name": "Visual 2", "track_type": "video", "order": 1,
            "clips": [{
                "clip_type": "image", "asset_id": self.image["id"],
                "start_ms": 0, "duration_ms": 1000,
            }],
        })
        edit = create_edit_project(self.ws, self.pr, "Two tracks", second_track)
        with self.assertRaisesRegex(WorkspaceError, "satu track visual"):
            render_edit_project(self.ws, self.pr, edit["id"])

        audio_only = {
            "deliverable_type": "audio",
            "tracks": [{
                "name": "Audio", "track_type": "audio",
                "clips": [{
                    "clip_type": "audio", "asset_id": self._asset("tone.wav", b"tone", "audio")["id"],
                    "start_ms": 0, "duration_ms": 1000,
                }],
            }],
        }
        edit = create_edit_project(self.ws, self.pr, "Audio", audio_only)
        with self.assertRaisesRegex(WorkspaceError, "hanya mendukung deliverable video"):
            render_edit_project(self.ws, self.pr, edit["id"])

        edit = create_edit_project(self.ws, self.pr, "Archived", self._timeline())
        archive_edit_project(self.ws, self.pr, edit["id"])
        with self.assertRaisesRegex(WorkspaceError, "diarsipkan"):
            render_edit_project(self.ws, self.pr, edit["id"])

    def test_bridge_exposes_timeline_render_actions(self):
        edit = create_edit_project(self.ws, self.pr, "Bridge", self._timeline())
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = dispatch("render.timeline", {
                "workspace_id": self.ws, "project_id": self.pr, "edit_project_id": edit["id"],
            })
            verified = dispatch("render.timeline.verify", {
                "workspace_id": self.ws, "project_id": self.pr, "id": record["id"],
            })
        self.assertEqual(record["kind"], "csnext_timeline_render")
        self.assertTrue(verified["verified"])
        self.assertIn("render.timeline", CAPABILITIES["domain_operations"])
        self.assertIn("render.timeline.verify", CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_sequence_video_render"])
        # Preview, audio, transitions, and multi-track compositing remain unimplemented.
        self.assertTrue(CAPABILITIES["not_implemented"]["integrated_timeline_preview_and_render"])

    def test_real_ffmpeg_renders_contiguous_sequence(self):
        # setUp points CSNEXT_* at fake binaries; the real test needs system FFmpeg.
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("FFmpeg/FFprobe not available")
        assets = []
        for name, color in (("red.mp4", "red"), ("blue.mp4", "blue")):
            target = self.base / name
            result = subprocess.run(
                [
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", f"color=c={color}:s=160x90:d=1:r=10", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", str(target),
                ],
                capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
            assets.append(import_asset(self.ws, self.pr, str(target), name, asset_type="video"))
        edit = create_edit_project(self.ws, self.pr, "Real sequence", {
            "deliverable_type": "video",
            "settings": {"width": 160, "height": 90, "frame_rate": 10},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [
                    {"clip_type": "video", "asset_id": assets[0]["id"], "start_ms": 0, "duration_ms": 1000},
                    {"clip_type": "video", "asset_id": assets[1]["id"], "start_ms": 1000, "duration_ms": 1000},
                ],
            }],
        })
        with patch.dict(os.environ, {"CSNEXT_FFMPEG": ffmpeg, "CSNEXT_FFPROBE": ffprobe}):
            record = render_edit_project(self.ws, self.pr, edit["id"])
            verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertTrue(record["qc"]["passed"])
        self.assertEqual(record["qc"]["width"], 160)
        self.assertEqual(record["qc"]["height"], 90)
        self.assertAlmostEqual(record["qc"]["duration_seconds"], 2.0, delta=0.35)
        self.assertFalse(record["qc"]["has_audio"])
        self.assertTrue(verification["verified"])
        self.assertFalse(verification["stale"])


if __name__ == "__main__":
    unittest.main()
