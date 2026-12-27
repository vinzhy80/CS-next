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
SOURCE_AUDIO_PROBE = {
    "streams": [{"codec_type": "audio", "codec_name": "pcm_s16le"}],
    "format": {"format_name": "wav", "duration": "8.0"},
}


def output_probe(width=320, height=180, duration="7.0", audio=True):
    streams = [{"codec_type": "video", "codec_name": "h264", "width": width, "height": height}]
    if audio:
        streams.append({"codec_type": "audio", "codec_name": "aac"})
    return {
        "streams": streams,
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
            "case \"$*\" in\n"
            "  *print_format=json*)\n"
            "    printf '{\"input_i\" : \"%s\"}%s' \"${FAKE_LOUDNESS_I:--15.5}\" '\n' >&2\n"
            "    exit 0 ;;\n"
            "  *volumedetect*)\n"
            "    printf 'mean_volume: -18.0 dB\\nmax_volume: %s dB\\n' \"${FAKE_AUDIO_PEAK:--1.5}\" >&2\n"
            "    exit 0 ;;\n"
            "esac\n"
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
        self.audio = self._asset("voice.wav", b"source-audio-bytes", "audio")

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
        if path.name.startswith("clip") or path.name.startswith("overlay"):
            if path.suffix == ".png":
                return json.loads(json.dumps(SOURCE_IMAGE_PROBE))
            return json.loads(json.dumps(SOURCE_VIDEO_PROBE))
        if path.name.startswith("audio"):
            return json.loads(json.dumps(SOURCE_AUDIO_PROBE))
        if path.name.startswith("output"):
            return json.loads(json.dumps(output_probe(
                width=getattr(self, "output_width", 320),
                height=getattr(self, "output_height", 180),
                duration=getattr(self, "output_duration", "7.0"),
                audio=getattr(self, "output_has_audio", True),
            )))
        return json.loads(json.dumps(SOURCE_IMAGE_PROBE))

    def test_timeline_sequence_renders_two_clips_and_verifies_revision(self):
        edit = create_edit_project(self.ws, self.pr, "Two clips", self._timeline())
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertEqual(record["kind"], "csnext_timeline_render")
        self.assertEqual(record["operation"], "timeline_sequence")
        self.assertEqual(record["edit_project_id"], edit["id"])
        self.assertEqual(record["rendered_revision"], 1)
        self.assertTrue(record["audio_included"])
        self.assertEqual([source["kind"] for source in record["audio_sources"]], ["video_clip"])
        self.assertEqual([clip["clip_type"] for clip in record["clips"]], ["video", "image"])
        self.assertEqual(record["qc"]["clip_count"], 2)
        self.assertEqual(record["qc"]["width"], 320)
        self.assertEqual(record["qc"]["height"], 180)
        self.assertEqual(record["qc"]["duration_seconds"], 7.0)
        self.assertEqual(record["qc"]["expected_duration_seconds"], 7.0)
        self.assertTrue(record["qc"]["has_audio"])
        self.assertTrue(record["qc"]["audio_expected"])
        self.assertEqual(record["qc"]["audio_source_count"], 1)
        self.assertEqual(record["qc"]["audio_codec"], "aac")
        self.assertEqual(record["qc"]["audio_peak_dbfs"], -1.5)
        self.assertEqual(record["qc"]["audio_mean_dbfs"], -18.0)
        self.assertFalse(record["qc"]["audio_clipping"])
        self.assertEqual(record["output"]["asset_type"], "video")
        output = get_asset(self.ws, self.pr, record["output"]["asset_id"], verify_file=True)
        self.assertEqual(output["asset_type"], "video")

        verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertTrue(verification["verified"])
        self.assertEqual(verification["rendered_revision"], 1)
        self.assertEqual(verification["current_revision"], 1)
        self.assertFalse(verification["stale"])
        self.assertTrue(verification["audio_included"])
        self.assertTrue(verification["qc"]["has_audio"])
        self.assertEqual(verification["qc"]["audio_codec"], "aac")
        self.assertEqual(verification["qc"]["audio_source_count"], 1)
        self.assertEqual(verification["qc"]["audio_peak_dbfs"], -1.5)
        self.assertFalse(verification["qc"]["audio_clipping"])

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
            stderr = b"mean_volume: -18.0 dB\nmax_volume: -1.5 dB\n"

        def fake_run(command, *, timeout):
            commands.append(list(command))
            if command[-1] != "-":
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
        self.assertIn("[v0][v1]concat=n=2:v=1:a=0[basev]", graph)
        self.assertIn("[basev]null[out]", graph)
        self.assertIn("[0:a]atrim=start=1.000:duration=5.000,asetpts=PTS-STARTPTS", graph)
        self.assertIn("adelay=0|0[a0]", graph)
        self.assertIn("[a0]apad,atrim=duration=7.000,asetpts=PTS-STARTPTS[aout]", graph)
        self.assertNotIn("-an", ffmpeg)
        self.assertEqual(ffmpeg[ffmpeg.index("-map") + 1], "[out]")
        self.assertEqual(ffmpeg[ffmpeg.index("-map", ffmpeg.index("-map") + 1) + 1], "[aout]")
        self.assertIn("aac", ffmpeg)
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

        no_base = self._timeline()
        no_base["tracks"] = [{
            "name": "Teks", "track_type": "text", "order": 0,
            "clips": [{
                "clip_type": "text", "start_ms": 0, "duration_ms": 1000,
                "properties": {"text": "Halo"},
            }],
        }]
        edit = create_edit_project(self.ws, self.pr, "Text only", no_base)
        with self.assertRaisesRegex(WorkspaceError, "clip visual"):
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
        visual_only = {
            "deliverable_type": "audio",
            "tracks": [
                {"name": "Visual", "track_type": "video", "order": 0,
                 "clips": [{"clip_type": "video", "asset_id": self.video["id"],
                            "start_ms": 0, "duration_ms": 1000}]},
                {"name": "Audio", "track_type": "audio", "order": 1,
                 "clips": [{"clip_type": "audio", "asset_id": self._asset("tone2.wav", b"tone2", "audio")["id"],
                            "start_ms": 0, "duration_ms": 1000}]},
            ],
        }
        edit = create_edit_project(self.ws, self.pr, "Audio deliverable 2", visual_only)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            with self.assertRaisesRegex(
                WorkspaceError, "tidak boleh memuat track visual aktif",
            ):
                render_edit_project(self.ws, self.pr, edit["id"])

    def test_audio_track_is_mixed_with_video_clip_audio(self):
        audio_asset = self._asset("music.wav", b"music-bytes", "audio")
        data = self._timeline()
        data["tracks"].append({
            "name": "Music", "track_type": "audio", "order": 1,
            "clips": [{
                "clip_type": "audio", "asset_id": audio_asset["id"],
                "start_ms": 1000, "duration_ms": 3000, "source_in_ms": 500,
            }],
        })
        muted_asset = self._asset("muted.wav", b"muted-bytes", "audio")
        data["tracks"].append({
            "name": "Muted VO", "track_type": "audio", "order": 2, "muted": True,
            "clips": [{
                "clip_type": "audio", "asset_id": muted_asset["id"],
                "start_ms": 0, "duration_ms": 1000,
            }],
        })
        edit = create_edit_project(self.ws, self.pr, "With audio", data)
        commands = []

        class Result:
            returncode = 0
            stderr = b"mean_volume: -18.0 dB\nmax_volume: -1.5 dB\n"

        def fake_run(command, *, timeout):
            commands.append(list(command))
            if command[-1] != "-":
                Path(command[-1]).write_bytes(b"audio-mix-output")
            return Result()

        with patch("engine.render._run", side_effect=fake_run), \
                patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertTrue(record["audio_included"])
        self.assertEqual(
            [source["kind"] for source in record["audio_sources"]], ["video_clip", "audio_clip"]
        )
        self.assertEqual(record["audio_sources"][1]["start_ms"], 1000)
        self.assertEqual(record["audio_sources"][1]["source_in_ms"], 500)
        self.assertTrue(record["qc"]["has_audio"])
        self.assertTrue(record["qc"]["audio_expected"])
        self.assertEqual(record["qc"]["audio_source_count"], 2)

        ffmpeg = commands[0]
        graph = ffmpeg[ffmpeg.index("-filter_complex") + 1]
        # Visual clips occupy input 0 and 1; the audio clip is input 2.
        self.assertIn("[2:a]atrim=start=0.500:duration=3.000", graph)
        self.assertIn("adelay=1000|1000[a2]", graph)
        self.assertIn(
            "[a0][a2]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0,"
            "apad,atrim=duration=7.000,asetpts=PTS-STARTPTS[aout]", graph,
        )
        self.assertEqual(ffmpeg[ffmpeg.index("-map", ffmpeg.index("-map") + 1) + 1], "[aout]")
        self.assertIn("aac", ffmpeg)
        # Only the video clip and one unmuted audio clip are inputs; the muted track is skipped.
        self.assertEqual(ffmpeg.count("-i"), 3)

    def test_clip_audio_gain_and_fades_apply_to_filter_graph(self):
        audio_asset = self._asset("music.wav", b"music-bytes", "audio")
        data = self._timeline()
        data["tracks"][0]["clips"][0]["properties"] = {"gain_db": 3}
        data["tracks"].append({
            "name": "Music", "track_type": "audio", "order": 1,
            "clips": [{
                "clip_type": "audio", "asset_id": audio_asset["id"],
                "start_ms": 1000, "duration_ms": 3000, "source_in_ms": 500,
                "properties": {"gain_db": -6, "fade_in_ms": 500, "fade_out_ms": 1000},
            }],
        })
        edit = create_edit_project(self.ws, self.pr, "Gain fade", data)
        commands = []

        class Result:
            returncode = 0
            stderr = b"mean_volume: -20.0 dB\nmax_volume: -3.0 dB\n"

        def fake_run(command, *, timeout):
            commands.append(list(command))
            if command[-1] != "-":
                Path(command[-1]).write_bytes(b"gain-fade-output")
            return Result()

        with patch("engine.render._run", side_effect=fake_run), \
                patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"])
        graph = commands[0][commands[0].index("-filter_complex") + 1]
        self.assertIn("channel_layouts=stereo,volume=3dB,adelay=0|0[a0]", graph)
        self.assertIn(
            "channel_layouts=stereo,volume=-6dB,afade=t=in:st=0:d=0.500,"
            "afade=t=out:st=2.000:d=1.000,adelay=1000|1000[a2]", graph,
        )
        sources = record["audio_sources"]
        self.assertEqual(sources[0]["gain_db"], 3.0)
        self.assertEqual(sources[1]["gain_db"], -6.0)
        self.assertEqual(sources[1]["fade_in_ms"], 500)
        self.assertEqual(sources[1]["fade_out_ms"], 1000)
        self.assertEqual(record["qc"]["audio_peak_dbfs"], -3.0)
        self.assertFalse(record["qc"]["audio_clipping"])

    def test_timeline_qc_fails_when_audio_clips(self):
        with patch.dict(os.environ, {"FAKE_AUDIO_PEAK": "0.2"}):
            edit = create_edit_project(self.ws, self.pr, "Clipping", self._timeline())
            with patch("engine.render._probe", side_effect=self._probe_side_effect):
                with self.assertRaisesRegex(WorkspaceError, "clipping"):
                    render_edit_project(self.ws, self.pr, edit["id"])

    def test_timeline_qc_fails_when_audio_level_cannot_be_measured(self):
        edit = create_edit_project(self.ws, self.pr, "No levels", self._timeline())
        with patch("engine.render._measure_audio_levels",
                   side_effect=WorkspaceError("QC timeline gagal: level audio hasil render tidak dapat diukur")):
            with patch("engine.render._probe", side_effect=self._probe_side_effect):
                with self.assertRaisesRegex(WorkspaceError, "level audio"):
                    render_edit_project(self.ws, self.pr, edit["id"])

    def test_audio_is_absent_for_image_only_or_muted_sources(self):
        self.output_has_audio = False
        self.output_duration = "2.0"
        audio_asset = self._asset("silent.wav", b"silent-bytes", "audio")
        data = {
            "deliverable_type": "video",
            "settings": {"width": 320, "height": 180, "frame_rate": 25},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [{
                    "clip_type": "image", "asset_id": self.image["id"],
                    "start_ms": 0, "duration_ms": 2000,
                }],
            }, {
                "name": "Muted", "track_type": "audio", "order": 1, "muted": True,
                "clips": [{
                    "clip_type": "audio", "asset_id": audio_asset["id"],
                    "start_ms": 0, "duration_ms": 2000,
                }],
            }],
        }
        edit = create_edit_project(self.ws, self.pr, "No audio", data)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertFalse(record["audio_included"])
        self.assertEqual(record["audio_sources"], [])
        self.assertFalse(record["qc"]["has_audio"])
        self.assertFalse(record["qc"]["audio_expected"])
        self.assertEqual(record["qc"]["audio_source_count"], 0)
        verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertFalse(verification["audio_included"])
        self.assertFalse(verification["qc"]["has_audio"])

    def test_timeline_qc_fails_when_audio_is_expected_but_missing(self):
        self.output_has_audio = False
        edit = create_edit_project(self.ws, self.pr, "Missing audio", self._timeline())
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            with self.assertRaisesRegex(WorkspaceError, "audio hasil render tidak ditemukan"):
                render_edit_project(self.ws, self.pr, edit["id"])

    def test_audio_clip_validation_rejects_out_of_range_and_outside_timeline(self):
        audio_asset = self._asset("range.wav", b"range-bytes", "audio")
        out_of_range = self._timeline()
        out_of_range["tracks"].append({
            "name": "Music", "track_type": "audio",
            "clips": [{
                "clip_type": "audio", "asset_id": audio_asset["id"],
                "start_ms": 0, "duration_ms": 2000, "source_in_ms": 7000,
            }],
        })
        edit = create_edit_project(self.ws, self.pr, "Audio range", out_of_range)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            with self.assertRaisesRegex(WorkspaceError, "Rentang sumber clip audio melebihi durasi Media Asset"):
                render_edit_project(self.ws, self.pr, edit["id"])

        outside = self._timeline()
        outside["tracks"].append({
            "name": "Music", "track_type": "audio",
            "clips": [{
                "clip_type": "audio", "asset_id": audio_asset["id"],
                "start_ms": 6000, "duration_ms": 2000,
            }],
        })
        edit = create_edit_project(self.ws, self.pr, "Audio late", outside)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            with self.assertRaisesRegex(WorkspaceError, "Clip audio berada di luar durasi timeline"):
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
        self.assertTrue(CAPABILITIES["implemented"]["timeline_audio_mix"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_visual_compositing"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_text_overlays"])
        # Preview is implemented now; keyframes remain unimplemented.
        self.assertTrue(CAPABILITIES["implemented"]["integrated_timeline_preview_and_render"])
        self.assertNotIn("integrated_timeline_preview_and_render", CAPABILITIES["not_implemented"])
        self.assertTrue(CAPABILITIES["implemented"]["still_carousel_overlay_compositing"])
        self.assertTrue(CAPABILITIES["implemented"]["caption_generation_from_script"])
        self.assertTrue(CAPABILITIES["implemented"]["srt_caption_export"])

    def test_preview_render_truncates_duration_caps_resolution_and_flags_record(self):
        data = self._timeline()
        data["settings"] = {"width": 1280, "height": 720, "frame_rate": 25}
        data["tracks"][0]["clips"][0]["properties"] = {"fade_in_ms": 1000, "fade_out_ms": 1000}
        data["tracks"][0]["clips"][0]["transition_out"] = {"type": "fade", "duration_ms": 1000}
        edit = create_edit_project(self.ws, self.pr, "Preview", data)
        self.output_duration = "3.0"
        self.output_width = 640
        self.output_height = 360
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = dispatch("render.timeline", {
                "workspace_id": self.ws, "project_id": self.pr, "edit_project_id": edit["id"],
                "preview": True, "preview_duration_ms": 3000,
            })
        self.assertTrue(record["preview"])
        self.assertEqual(record["preview_duration_ms"], 3000)
        self.assertEqual(record["settings"]["width"], 640)
        self.assertEqual(record["settings"]["height"], 360)
        self.assertEqual(len(record["clips"]), 1)
        self.assertEqual(record["clips"][0]["duration_ms"], 3000)
        self.assertEqual(record["clips"][0]["source_out_ms"], 4000)
        self.assertEqual(record["qc"]["expected_duration_seconds"], 3.0)
        self.assertEqual(record["qc"]["width"], 640)
        self.assertEqual(record["qc"]["height"], 360)
        self.assertIn("Preview dibatasi durasi dan kualitas draf; bukan hasil final.", record["limitations"])
        self.assertTrue(record["output"]["title"].startswith("Preview "))
        verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertTrue(verification["verified"])
        self.assertFalse(verification["stale"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_preview_render"])
        with self.assertRaises(WorkspaceError):
            render_edit_project(self.ws, self.pr, edit["id"], preview=True, preview_duration_ms=100)

    def test_overlay_media_and_text_layers_are_composited(self):
        from engine.render import _build_ass_document

        data = self._timeline()
        data["tracks"].append({
            "name": "Logo", "track_type": "graphics", "order": 1,
            "clips": [{
                "clip_type": "image", "asset_id": self.image["id"],
                "start_ms": 1000, "duration_ms": 2000,
                "properties": {"scale": 0.5, "x": 0.25, "y": 0.1, "opacity": 0.8},
            }],
        })
        data["tracks"].append({
            "name": "Caption", "track_type": "captions", "order": 2,
            "clips": [{
                "clip_type": "text", "title": "Caption 1",
                "start_ms": 500, "duration_ms": 3000,
                "properties": {"text": "Halo\nDunia", "font_size": 24, "font_color": "#ff0000",
                               "box": True, "box_color": "#0000ff", "align": "center",
                               "x": 0.5, "y": 0.9, "opacity": 1.0},
            }],
        })
        edit = create_edit_project(self.ws, self.pr, "Layers", data)
        commands = []

        class Result:
            returncode = 0
            stderr = b"mean_volume: -18.0 dB\nmax_volume: -1.5 dB\n"

        def fake_run(command, *, timeout):
            commands.append(list(command))
            if command[-1] != "-":
                Path(command[-1]).write_bytes(b"overlay-output")
            return Result()

        with patch("engine.render._run", side_effect=fake_run), \
                patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertEqual([item["kind"] for item in record["overlays"]], ["media", "text"])
        self.assertEqual(record["overlay_count"], 1)
        self.assertEqual(record["text_count"], 1)
        self.assertEqual(record["visual_track_count"], 3)
        self.assertEqual(record["qc"]["overlay_count"], 1)
        self.assertEqual(record["qc"]["text_count"], 1)
        media_overlay = record["overlays"][0]
        self.assertEqual((media_overlay["width"], media_overlay["height"]), (160, 90))
        self.assertEqual((media_overlay["pixel_x"], media_overlay["pixel_y"]), (80, 18))
        self.assertEqual(media_overlay["opacity"], 0.8)
        ffmpeg = commands[0]
        graph = ffmpeg[ffmpeg.index("-filter_complex") + 1]
        self.assertIn("[v0][v1]concat=n=2:v=1:a=0[basev]", graph)
        # Inputs: two base clips, then the overlay image, then the audio track input.
        self.assertEqual(ffmpeg.count("-loop"), 2)
        self.assertIn(
            "[2:v]setpts=PTS-STARTPTS,scale=160:90,format=rgba,colorchannelmixer=aa=0.800,"
            "setpts=PTS-STARTPTS+1.000/TB[ov0]", graph,
        )
        self.assertIn(
            "[basev][ov0]overlay=x=80:y=18:eof_action=pass:shortest=0:"
            "enable='between(t,1.000,3.000)'[mix0]", graph,
        )
        self.assertIn("[mix0]ass=filename=", graph)
        self.assertRegex(graph, r"\[out\](;|$)")
        self.assertEqual(ffmpeg[ffmpeg.index("-map") + 1], "[out]")
        verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertEqual(verification["overlay_count"], 1)
        self.assertEqual(verification["text_count"], 1)
        self.assertEqual(verification["visual_track_count"], 3)
        self.assertEqual(verification["qc"]["overlay_count"], 1)

        document = _build_ass_document(320, 180, [{
            "text": "Halo\nDunia", "font_size": 24, "font_color": "#ff0000", "box": True,
            "box_color": "#0000ff", "align": "center", "x": 0.5, "y": 0.9, "opacity": 1.0,
            "start_ms": 500, "duration_ms": 3000, "pixel_x": 160, "pixel_y": 162,
        }])
        self.assertIn("PlayResX: 320", document)
        self.assertIn("PlayResY: 180", document)
        self.assertIn("Style: T0,DejaVu Sans,24,&H000000FF,&H000000FF,&H40FF0000,&HFF000000,0,0,0,0,100,100,0,0,3,6,0,7,0,0,0,1", document)
        self.assertIn("Dialogue: 0,0:00:00.50,0:00:03.50,T0,,0,0,0,,{\\an8\\pos(160,162)}Halo\\NDunia", document)

    def test_overlay_validation_rejects_outside_timeline_and_missing_assets(self):
        late = self._timeline()
        late["tracks"].append({
            "name": "Logo", "track_type": "graphics", "order": 1,
            "clips": [{
                "clip_type": "image", "asset_id": self.image["id"],
                "start_ms": 6000, "duration_ms": 2000,
            }],
        })
        edit = create_edit_project(self.ws, self.pr, "Late overlay", late)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            with self.assertRaisesRegex(WorkspaceError, "di luar durasi timeline"):
                render_edit_project(self.ws, self.pr, edit["id"])

        wrong_asset = self._timeline()
        wrong_asset["tracks"].append({
            "name": "Logo", "track_type": "image", "order": 1,
            "clips": [{
                "clip_type": "image", "asset_id": self.video["id"],
                "start_ms": 0, "duration_ms": 1000,
            }],
        })
        with self.assertRaisesRegex(WorkspaceError, "harus bertipe image"):
            create_edit_project(self.ws, self.pr, "Wrong overlay asset", wrong_asset)

        text_only = self._timeline()
        text_only["tracks"].append({
            "name": "Text", "track_type": "text", "order": 1,
            "clips": [{"clip_type": "text", "start_ms": 0, "duration_ms": 1000, "properties": {}}],
        })
        with self.assertRaisesRegex(WorkspaceError, "wajib memiliki properti text"):
            create_edit_project(self.ws, self.pr, "Missing text", text_only)

    def test_real_ffmpeg_composites_image_overlay(self):
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("FFmpeg/FFprobe not available")
        base_video = self.base / "red.mp4"
        overlay_image = self.base / "blue.png"
        for command in (
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
             "-i", "color=c=red:s=160x90:d=1:r=10", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(base_video)],
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
             "-i", "color=c=blue:s=80x40:d=0.1", "-frames:v", "1", str(overlay_image)],
        ):
            result = subprocess.run(command, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        video = import_asset(self.ws, self.pr, str(base_video), "red.mp4", asset_type="video")
        image = import_asset(self.ws, self.pr, str(overlay_image), "blue.png", asset_type="image")
        edit = create_edit_project(self.ws, self.pr, "Real overlay", {
            "deliverable_type": "video",
            "settings": {"width": 160, "height": 90, "frame_rate": 10},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [{"clip_type": "video", "asset_id": video["id"], "start_ms": 0, "duration_ms": 1000}],
            }, {
                "name": "Logo", "track_type": "graphics", "order": 1,
                "clips": [{
                    "clip_type": "image", "asset_id": image["id"],
                    "start_ms": 200, "duration_ms": 600,
                    "properties": {"scale": 0.5, "x": 0.5, "y": 0.5, "opacity": 1.0},
                }],
            }],
        })
        from engine.assets import open_asset_stream

        with patch.dict(os.environ, {"CSNEXT_FFMPEG": ffmpeg, "CSNEXT_FFPROBE": ffprobe}):
            record = render_edit_project(self.ws, self.pr, edit["id"])
            output = get_asset(self.ws, self.pr, record["output"]["asset_id"], verify_file=True)
            rendered_copy = self.base / "rendered-overlay.mp4"
            stream, _record = open_asset_stream(self.ws, self.pr, output["id"])
            try:
                rendered_copy.write_bytes(stream.read())
            finally:
                stream.close()
            frame = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", "0.5", "-i",
                 str(rendered_copy), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                capture_output=True, check=False,
            )
        self.assertTrue(record["qc"]["passed"])
        self.assertEqual(record["qc"]["overlay_count"], 1)
        self.assertAlmostEqual(record["qc"]["duration_seconds"], 1.0, delta=0.35)
        self.assertEqual(record["overlays"][0]["pixel_x"], 80)
        self.assertEqual(record["overlays"][0]["pixel_y"], 45)
        # The composited frame must contain blue overlay pixels and red base pixels.
        blue_pixels = red_pixels = 0
        data = frame.stdout
        for offset in range(0, len(data) - 2, 3):
            red, green, blue = data[offset], data[offset + 1], data[offset + 2]
            if blue > 180 and red < 80:
                blue_pixels += 1
            elif red > 180 and blue < 80:
                red_pixels += 1
        self.assertGreater(blue_pixels, 1000)
        self.assertGreater(red_pixels, 1000)

    def test_real_ffmpeg_renders_text_overlay_when_fonts_are_available(self):
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("FFmpeg/FFprobe not available")
        base_video = self.base / "caption-base.mp4"
        result = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
             "-i", "color=c=navy:s=160x90:d=1:r=10", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(base_video)],
            capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        video = import_asset(self.ws, self.pr, str(base_video), "navy.mp4", asset_type="video")
        edit = create_edit_project(self.ws, self.pr, "Real text", {
            "deliverable_type": "video",
            "settings": {"width": 160, "height": 90, "frame_rate": 10},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [{"clip_type": "video", "asset_id": video["id"], "start_ms": 0, "duration_ms": 1000}],
            }, {
                "name": "Caption", "track_type": "captions", "order": 1,
                "clips": [{
                    "clip_type": "text", "start_ms": 0, "duration_ms": 1000,
                    "properties": {"text": "HALO", "font_size": 32, "font_color": "#ffffff",
                                   "box": True, "box_color": "#000000", "x": 0.1, "y": 0.3},
                }],
            }],
        })
        with patch.dict(os.environ, {"CSNEXT_FFMPEG": ffmpeg, "CSNEXT_FFPROBE": ffprobe}):
            record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertTrue(record["qc"]["passed"])
        self.assertEqual(record["text_count"], 1)
        self.assertEqual(record["overlays"][0]["kind"], "text")
        self.assertAlmostEqual(record["qc"]["duration_seconds"], 1.0, delta=0.35)

    def test_real_ffmpeg_renders_contiguous_sequence_with_audio_mix(self):
        # setUp points CSNEXT_* at fake binaries; the real test needs system FFmpeg.
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("FFmpeg/FFprobe not available")
        assets = []
        for name, color, with_audio in (("red.mp4", "red", True), ("blue.mp4", "blue", False)):
            target = self.base / name
            command = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                "-i", f"color=c={color}:s=160x90:d=1:r=10",
            ]
            if with_audio:
                command.extend([
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
                    "-c:a", "aac", "-shortest",
                ])
            command.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", str(target)])
            result = subprocess.run(command, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
            assets.append(import_asset(self.ws, self.pr, str(target), name, asset_type="video"))
        music_path = self.base / "music.wav"
        result = subprocess.run(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                "-i", "sine=frequency=220:sample_rate=48000:duration=2",
                "-c:a", "pcm_s16le", str(music_path),
            ],
            capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        music = import_asset(self.ws, self.pr, str(music_path), "music.wav", asset_type="audio")
        edit = create_edit_project(self.ws, self.pr, "Real sequence", {
            "deliverable_type": "video",
            "settings": {"width": 160, "height": 90, "frame_rate": 10},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [
                    {"clip_type": "video", "asset_id": assets[0]["id"], "start_ms": 0, "duration_ms": 1000},
                    {"clip_type": "video", "asset_id": assets[1]["id"], "start_ms": 1000, "duration_ms": 1000},
                ],
            }, {
                "name": "Music", "track_type": "audio", "order": 1,
                "clips": [{
                    "clip_type": "audio", "asset_id": music["id"],
                    "start_ms": 500, "duration_ms": 1500, "source_in_ms": 0,
                }],
            }],
        })
        with patch.dict(os.environ, {"CSNEXT_FFMPEG": ffmpeg, "CSNEXT_FFPROBE": ffprobe}):
            record = render_edit_project(self.ws, self.pr, edit["id"])
            verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertTrue(record["qc"]["passed"])
        self.assertEqual(record["qc"]["width"], 160)
        self.assertEqual(record["qc"]["height"], 90)
        self.assertAlmostEqual(record["qc"]["duration_seconds"], 2.0, delta=0.35)
        self.assertTrue(record["qc"]["has_audio"])
        self.assertTrue(record["qc"]["audio_expected"])
        self.assertEqual(record["qc"]["audio_codec"], "aac")
        self.assertEqual(record["qc"]["audio_source_count"], 2)
        self.assertTrue(record["audio_included"])
        self.assertEqual(
            [source["kind"] for source in record["audio_sources"]], ["video_clip", "audio_clip"]
        )
        self.assertTrue(verification["verified"])
        self.assertFalse(verification["stale"])
        self.assertTrue(verification["audio_included"])
        self.assertTrue(verification["qc"]["has_audio"])
        self.assertEqual(verification["qc"]["audio_codec"], "aac")

    def test_overlay_keyframes_render_motion_and_opacity_expressions(self):
        data = self._timeline()
        data["tracks"].append({
            "name": "Logo", "track_type": "graphics", "order": 1,
            "clips": [{
                "clip_type": "image", "asset_id": self.image["id"],
                "start_ms": 500, "duration_ms": 2000,
                "properties": {"scale": 0.5, "x": 0.1, "y": 0.1, "opacity": 1.0},
                "keyframes": [
                    {"property": "x", "time_ms": 0, "value": 0.0, "interpolation": "linear"},
                    {"property": "x", "time_ms": 2000, "value": 0.6, "interpolation": "linear"},
                    {"property": "opacity", "time_ms": 0, "value": 0.2, "interpolation": "ease_in"},
                    {"property": "opacity", "time_ms": 1000, "value": 1.0, "interpolation": "hold"},
                    {"property": "opacity", "time_ms": 2000, "value": 0.5, "interpolation": "linear"},
                ],
            }],
        })
        edit = create_edit_project(self.ws, self.pr, "Keyframed overlay", data)
        commands: list[list[str]] = []

        def fake_run(command, *, timeout):
            commands.append(list(command))
            if command[-1] != "-":
                Path(command[-1]).write_bytes(b"graph-output")
            return type("Result", (), {
                "returncode": 0, "stderr": b"mean_volume: -18.0 dB\nmax_volume: -1.5 dB\n",
            })()

        with patch("engine.render._run", side_effect=fake_run), \
                patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"])
        ffmpeg = commands[0]
        graph = ffmpeg[ffmpeg.index("-filter_complex") + 1]
        self.assertIn("overlay=x='max(0,min(320-160,", graph)
        self.assertIn("if(lt(t,2.5000)", graph)
        self.assertIn("geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*(", graph)
        self.assertIn("pow(clip((T-0.0000)/1.0000,0,1),2)", graph)
        self.assertTrue(record["qc"]["passed"])
        overlay = record["overlays"][0]
        self.assertEqual(overlay["keyframed_properties"], ["opacity", "x"])
        self.assertEqual(overlay["keyframe_count"], 5)
        self.assertEqual(record["limitations"][3], "Keyframe dijalankan untuk x, y, dan opacity overlay media serta gain_db clip audio/video; keyframe scale dan teks belum dijalankan.")

    def test_overlay_keyframes_reject_unsupported_properties(self):
        data = self._timeline()
        data["tracks"].append({
            "name": "Logo", "track_type": "graphics", "order": 1,
            "clips": [{
                "clip_type": "image", "asset_id": self.image["id"],
                "start_ms": 0, "duration_ms": 1000,
                "properties": {"scale": 0.5},
                "keyframes": [{"property": "scale", "time_ms": 0, "value": 0.5}],
            }],
        })
        edit = create_edit_project(self.ws, self.pr, "Scale keyframe", data)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            with self.assertRaisesRegex(WorkspaceError, "Keyframe properti scale belum didukung"):
                render_edit_project(self.ws, self.pr, edit["id"])
        text_data = self._timeline()
        text_data["tracks"].append({
            "name": "Caption", "track_type": "captions", "order": 1,
            "clips": [{
                "clip_type": "text", "start_ms": 0, "duration_ms": 1000,
                "properties": {"text": "HALO"},
                "keyframes": [{"property": "x", "time_ms": 0, "value": 0.1}],
            }],
        })
        text_edit = create_edit_project(self.ws, self.pr, "Text keyframe", text_data)
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            with self.assertRaisesRegex(WorkspaceError, "Keyframe properti x belum didukung untuk clip text"):
                render_edit_project(self.ws, self.pr, text_edit["id"])

    def test_audio_gain_keyframe_ducking_and_loudness_target(self):
        music_track = "11111111-1111-1111-1111-111111111111"
        data = self._timeline()
        data["settings"].update({
            "loudness_target_lufs": -16,
            "ducking": {"enabled": True, "music_track_ids": [music_track]},
        })
        data["tracks"].append({
            "id": music_track, "name": "Music", "track_type": "audio", "order": 1,
            "clips": [{
                "clip_type": "audio", "asset_id": self.audio["id"],
                "start_ms": 0, "duration_ms": 5000,
                "properties": {"gain_db": 0.0},
                "keyframes": [
                    {"property": "gain_db", "time_ms": 0, "value": 0.0, "interpolation": "linear"},
                    {"property": "gain_db", "time_ms": 4000, "value": -12.0, "interpolation": "linear"},
                ],
            }],
        })
        edit = create_edit_project(self.ws, self.pr, "Ducking mix", data)
        commands: list[list[str]] = []

        def fake_run(command, *, timeout):
            commands.append(list(command))
            joined = " ".join(command)
            if "print_format=json" in joined:
                stderr = b'{"input_i" : "-15.5"}'
            else:
                stderr = b"mean_volume: -18.0 dB\nmax_volume: -1.5 dB\n"
                if command[-1] != "-":
                    Path(command[-1]).write_bytes(b"graph-output")
            return type("Result", (), {"returncode": 0, "stderr": stderr})()

        with patch("engine.render._run", side_effect=fake_run), \
                patch("engine.render._probe", side_effect=self._probe_side_effect):
            record = render_edit_project(self.ws, self.pr, edit["id"])
        ffmpeg = commands[0]
        graph = ffmpeg[ffmpeg.index("-filter_complex") + 1]
        self.assertIn("volume=volume='pow(10,(", graph)
        self.assertIn(":eval=frame", graph)
        self.assertIn("asplit=2[duck_key][duck_mix]", graph)
        self.assertIn("sidechaincompress=threshold=0.05:ratio=8:attack=20:release=300:makeup=1", graph)
        self.assertIn("loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000", graph)
        self.assertTrue(record["audio_mix"]["ducking"]["applied"])
        self.assertEqual(record["audio_mix"]["ducking"]["music_track_ids"], [music_track])
        self.assertEqual(record["audio_mix"]["loudness_target_lufs"], -16.0)
        self.assertEqual(record["qc"]["audio_integrated_lufs"], -15.5)
        self.assertEqual(record["qc"]["audio_loudness_target_lufs"], -16.0)
        self.assertTrue(record["qc"]["passed"])

    def test_loudness_outside_tolerance_fails_qc(self):
        data = self._timeline()
        data["settings"]["loudness_target_lufs"] = -16
        edit = create_edit_project(self.ws, self.pr, "Loudness fail", data)
        with patch("engine.render._probe", side_effect=self._probe_side_effect), \
                patch.dict(os.environ, {"FAKE_LOUDNESS_I": "-5.0"}):
            with self.assertRaisesRegex(WorkspaceError, "loudness -5.0 LUFS di luar target -16 LUFS"):
                render_edit_project(self.ws, self.pr, edit["id"])

    def test_bridge_update_clip_persists_keyframes(self):
        edit = create_edit_project(self.ws, self.pr, "Bridge keyframes", self._timeline())
        track_id = edit["data"]["tracks"][0]["id"]
        clip_id = edit["data"]["tracks"][0]["clips"][0]["id"]
        updated = dispatch("editing.clip.update", {
            "workspace_id": self.ws, "project_id": self.pr, "id": edit["id"],
            "track_id": track_id, "clip_id": clip_id,
            "keyframes": [{"property": "gain_db", "time_ms": 0, "value": 0.0,
                           "interpolation": "ease_out"}],
        })
        self.assertEqual(updated["revision"], 2)
        self.assertEqual(updated["data"]["tracks"][0]["clips"][0]["keyframes"][0]["interpolation"], "ease_out")
        cleared = dispatch("editing.clip.update", {
            "workspace_id": self.ws, "project_id": self.pr, "id": edit["id"],
            "track_id": track_id, "clip_id": clip_id, "keyframes": [],
        })
        self.assertEqual(cleared["data"]["tracks"][0]["clips"][0]["keyframes"], [])
        with self.assertRaisesRegex(WorkspaceError, "Nilai Keyframe opacity harus berupa angka"):
            dispatch("editing.clip.update", {
                "workspace_id": self.ws, "project_id": self.pr, "id": edit["id"],
                "track_id": track_id, "clip_id": clip_id,
                "keyframes": [{"property": "opacity", "time_ms": 0, "value": 2.0}],
            })
        self.assertTrue(CAPABILITIES["implemented"]["timeline_keyframes"])
        self.assertTrue(CAPABILITIES["implemented"]["timeline_audio_ducking_loudness"])

    def test_real_ffmpeg_renders_keyframed_overlay_motion(self):
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("FFmpeg/FFprobe not available")
        base_video = self.base / "red-kf.mp4"
        overlay_image = self.base / "blue-kf.png"
        for command in (
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
             "-i", "color=c=red:s=160x90:d=1:r=10", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(base_video)],
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
             "-i", "color=c=blue:s=80x40:d=0.1", "-frames:v", "1", str(overlay_image)],
        ):
            result = subprocess.run(command, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        video = import_asset(self.ws, self.pr, str(base_video), "red-kf.mp4", asset_type="video")
        image = import_asset(self.ws, self.pr, str(overlay_image), "blue-kf.png", asset_type="image")
        edit = create_edit_project(self.ws, self.pr, "Real keyframes", {
            "deliverable_type": "video",
            "settings": {"width": 160, "height": 90, "frame_rate": 10},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [{"clip_type": "video", "asset_id": video["id"], "start_ms": 0, "duration_ms": 1000}],
            }, {
                "name": "Logo", "track_type": "graphics", "order": 1,
                "clips": [{
                    "clip_type": "image", "asset_id": image["id"],
                    "start_ms": 0, "duration_ms": 1000,
                    "properties": {"scale": 0.5, "x": 0.0, "y": 0.2, "opacity": 0.2},
                    "keyframes": [
                        {"property": "x", "time_ms": 0, "value": 0.0, "interpolation": "linear"},
                        {"property": "x", "time_ms": 1000, "value": 0.6, "interpolation": "linear"},
                        {"property": "opacity", "time_ms": 0, "value": 0.0, "interpolation": "linear"},
                        {"property": "opacity", "time_ms": 1000, "value": 1.0, "interpolation": "linear"},
                    ],
                }],
            }],
        })
        from engine.assets import open_asset_stream

        def blue_count(seconds: float) -> int:
            frame = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{seconds}", "-i",
                 str(rendered_copy), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                capture_output=True, check=False,
            )
            data = frame.stdout
            return sum(1 for offset in range(0, len(data) - 2, 3)
                       if data[offset + 2] > 60 and data[offset + 2] > data[offset] + 20)

        with patch.dict(os.environ, {"CSNEXT_FFMPEG": ffmpeg, "CSNEXT_FFPROBE": ffprobe}):
            record = render_edit_project(self.ws, self.pr, edit["id"])
            output = get_asset(self.ws, self.pr, record["output"]["asset_id"], verify_file=True)
            rendered_copy = self.base / "rendered-keyframes.mp4"
            stream, _record = open_asset_stream(self.ws, self.pr, output["id"])
            try:
                rendered_copy.write_bytes(stream.read())
            finally:
                stream.close()
            early_blue = blue_count(0.1)
            late_blue = blue_count(0.8)
        self.assertTrue(record["qc"]["passed"])
        self.assertEqual(record["overlays"][0]["keyframed_properties"], ["opacity", "x"])
        self.assertGreater(late_blue, 1000)
        self.assertGreater(late_blue, early_blue)

    def test_real_ffmpeg_renders_transition_with_duration_accounting(self):
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("FFmpeg/FFprobe not available")
        assets = []
        for name, color in (("red.mp4", "red"), ("blue.mp4", "blue")):
            target = self.base / name
            command = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                "-i", f"color=c={color}:s=160x90:d=1:r=10",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(target),
            ]
            result = subprocess.run(command, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
            assets.append(import_asset(self.ws, self.pr, str(target), name, asset_type="video"))
        edit = create_edit_project(self.ws, self.pr, "Real transition", {
            "deliverable_type": "video",
            "settings": {"width": 160, "height": 90, "frame_rate": 10},
            "tracks": [{"name": "Visual", "track_type": "video", "clips": [
                {"clip_type": "video", "asset_id": assets[0]["id"], "start_ms": 0,
                 "duration_ms": 1000, "transition_out": {"type": "fade", "duration_ms": 300}},
                {"clip_type": "video", "asset_id": assets[1]["id"], "start_ms": 1000,
                 "duration_ms": 1000},
            ]}],
        })
        with patch.dict(os.environ, {"CSNEXT_FFMPEG": ffmpeg, "CSNEXT_FFPROBE": ffprobe}):
            record = render_edit_project(self.ws, self.pr, edit["id"])
            verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertTrue(record["qc"]["passed"])
        self.assertEqual(record["qc"]["transition_count"], 1)
        self.assertAlmostEqual(record["qc"]["duration_seconds"], 1.7, delta=0.35)
        self.assertTrue(verification["verified"])


if __name__ == "__main__":
    unittest.main()


class AudioOnlyTimelineRenderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        source_ffmpeg = Path("/opt/freebuff/ffmpeg/bin/ffmpeg")
        source_ffprobe = Path("/opt/freebuff/ffmpeg/bin/ffprobe")
        if not source_ffmpeg.is_file() or not source_ffprobe.is_file():
            self.skipTest("Real ffmpeg/ffprobe tidak tersedia di lingkungan ini")
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces"),
            "CSNEXT_FFMPEG": str(source_ffmpeg),
            "CSNEXT_FFPROBE": str(source_ffprobe),
        })
        self.env.start()
        self.workspace = create_workspace("Audio Render Lab")
        self.project = create_project(self.workspace["id"], "Audio Render Project")
        self.ws = self.workspace["id"]
        self.pr = self.project["id"]

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def _video_asset(self) -> dict:
        source = self.base / "visual.mp4"
        result = subprocess.run(
            ["/opt/freebuff/ffmpeg/bin/ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "testsrc=duration=1:size=64x64:rate=25",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return import_asset(self.ws, self.pr, str(source), "visual.mp4", asset_type="video")

    def _tone(self, name: str, duration: float, frequency: int) -> dict:
        source = self.base / name
        result = subprocess.run(
            ["/opt/freebuff/ffmpeg/bin/ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", f"sine=frequency={frequency}:duration={duration}",
             "-c:a", "pcm_s16le", str(source)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return import_asset(self.ws, self.pr, str(source), name, asset_type="audio")

    def _timeline(self, clips, deliverable="audio"):
        return {
            "deliverable_type": deliverable,
            "settings": {},
            "tracks": [{
                "name": "Audio",
                "track_type": "audio",
                "clips": [
                    {"clip_type": "audio", "asset_id": item["id"],
                     "title": item.get("title", "Clip"), "start_ms": item["start_ms"],
                     "duration_ms": item["duration_ms"], "source_in_ms": 0,
                     "properties": {"gain_db": item.get("gain_db", 0.0),
                                    "fade_in_ms": item.get("fade_in_ms", 0),
                                    "fade_out_ms": item.get("fade_out_ms", 0)}}
                    for item in clips
                ],
            }],
        }

    def test_audio_only_render_produces_audio_asset_without_video(self):
        first = self._tone("tone-a.wav", 2.0, 440)
        second = self._tone("tone-b.wav", 1.0, 880)
        edit = create_edit_project(
            self.ws, self.pr, "Audio cut",
            self._timeline([
                {"id": first["id"], "start_ms": 0, "duration_ms": 2000},
                {"id": second["id"], "start_ms": 2000, "duration_ms": 1000,
                 "gain_db": -6.0, "fade_out_ms": 250},
            ]),
        )
        self.assertAlmostEqual(
            sum(clip["duration_ms"] for track in edit["data"]["tracks"] for clip in track["clips"]) / 1000.0,
            3.0,
        )
        record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertEqual(record["deliverable_type"], "audio")
        self.assertEqual(record["operation"], "timeline_audio")
        self.assertEqual(record["qc"]["has_audio"], True)
        self.assertEqual(record["qc"]["video_codec"], "")
        self.assertEqual(record["qc"]["stream_count"], 1)
        self.assertTrue(record["output"]["asset_id"])
        self.assertEqual(record["rendered_revision"], edit["revision"])
        verification = verify_timeline_render(self.ws, self.pr, record["id"])
        self.assertTrue(verification["verified"])
        self.assertFalse(verification["stale"])
        self.assertTrue(verification["audio_included"])
        self.assertAlmostEqual(verification["qc"]["duration_seconds"], 3.0, delta=0.2)
        self.assertEqual(verification["qc"]["video_codec"], "")

    def test_audio_only_render_rejects_visual_tracks(self):
        first = self._tone("tone-c.wav", 1.0, 220)
        visual = self._video_asset()
        timeline = {
            "deliverable_type": "video",
            "settings": {"width": 320, "height": 180, "frame_rate": 25},
            "tracks": [
                {"name": "Visual", "track_type": "video", "muted": False,
                 "locked": False, "order": 0,
                 "clips": [{"clip_type": "video", "asset_id": visual["id"],
                            "start_ms": 0, "duration_ms": 1000}]},
                {"name": "Audio", "track_type": "audio", "muted": False,
                 "locked": False, "order": 1,
                 "clips": [{"clip_type": "audio", "asset_id": first["id"],
                            "start_ms": 0, "duration_ms": 1000}]},
            ],
            "deliverable_type": "audio",
        }
        edit = create_edit_project(self.ws, self.pr, "Mismatched deliverable", timeline)
        with self.assertRaisesRegex(WorkspaceError, "Timeline audio tidak boleh memuat track visual"):
            render_edit_project(self.ws, self.pr, edit["id"])

    def test_audio_only_render_rejects_gaps(self):
        first = self._tone("tone-d.wav", 1.0, 330)
        second = self._tone("tone-e.wav", 1.0, 440)
        timeline = self._timeline([
            {"id": first["id"], "start_ms": 0, "duration_ms": 1000},
            {"id": second["id"], "start_ms": 1500, "duration_ms": 1000},
        ])
        edit = create_edit_project(self.ws, self.pr, "Audio gap", timeline)
        with self.assertRaises(WorkspaceError) as raised:
            render_edit_project(self.ws, self.pr, edit["id"])
        self.assertIn("kontigu", str(raised.exception))

    def test_audio_only_render_ducking_loudness_target_and_gain_keyframes(self):
        talk = self._tone("talk.wav", 2.0, 440)
        music = self._tone("music.wav", 2.0, 220)
        music_track = "22222222-2222-2222-2222-222222222222"
        edit = create_edit_project(self.ws, self.pr, "Duck and loudness", {
            "deliverable_type": "audio",
            "settings": {
                "loudness_target_lufs": -16,
                "ducking": {"enabled": True, "music_track_ids": [music_track]},
            },
            "tracks": [
                {"name": "Voice", "track_type": "audio", "order": 0, "clips": [
                    {"clip_type": "audio", "asset_id": talk["id"],
                     "start_ms": 0, "duration_ms": 2000},
                ]},
                {"id": music_track, "name": "Music", "track_type": "audio", "order": 1,
                 "clips": [
                     {"clip_type": "audio", "asset_id": music["id"],
                      "start_ms": 0, "duration_ms": 2000,
                      "keyframes": [
                          {"property": "gain_db", "time_ms": 0, "value": 0.0},
                          {"property": "gain_db", "time_ms": 2000, "value": -6.0},
                      ]},
                 ]},
            ],
        })
        record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertTrue(record["qc"]["passed"])
        self.assertTrue(record["audio_mix"]["ducking"]["applied"])
        self.assertEqual(record["audio_mix"]["loudness_target_lufs"], -16.0)
        self.assertIsNotNone(record["qc"]["audio_integrated_lufs"])
        self.assertLess(abs(record["qc"]["audio_integrated_lufs"] + 16.0), 3.0)

    def test_audio_only_render_accepts_gain_and_fade(self):
        first = self._tone("tone-f.wav", 2.0, 440)
        edit = create_edit_project(
            self.ws, self.pr, "Audio gain fade",
            self._timeline([{"id": first["id"], "start_ms": 0,
                            "duration_ms": 2000, "gain_db": -12.0,
                            "fade_in_ms": 100, "fade_out_ms": 400}]),
        )
        record = render_edit_project(self.ws, self.pr, edit["id"])
        self.assertTrue(record["qc"]["passed"])
        self.assertEqual(record["qc"]["clip_count"], 1)
        self.assertAlmostEqual(record["qc"]["duration_seconds"], 2.0, delta=0.2)


if __name__ == "__main__":
    unittest.main()
