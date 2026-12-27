import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from engine import render as render_module
from engine.artifacts import create_artifact, transition_artifact
from engine.assets import get_asset, import_asset, open_asset_stream
from engine.bridge import CAPABILITIES, dispatch
from engine.captions import export_edit_srt, generate_captions, list_edit_captions
from engine.cs_mcp_server import TOOLS, handle_message
from engine.editing import (
    create_edit_project, get_edit_project, list_edit_projects, update_edit_project,
)
from engine.projects import create_project
from engine.render import RenderCancelled, render_edit_project
from engine.render_queue import (
    _queue_dir, cancel_render_job, get_render_job, list_render_jobs,
    retry_render_job, submit_render_job, wait_for_render_job,
)
from engine.variants import (
    create_platform_variant, list_platform_presets, list_platform_variants,
    verify_platform_variant,
)
from engine.workspaces import WorkspaceError, create_workspace


SOURCE_IMAGE_PROBE = {
    "streams": [{"codec_type": "video", "codec_name": "png", "width": 640, "height": 360}],
    "format": {"format_name": "png_pipe", "duration": "0"},
}
SOURCE_VIDEO_PROBE = {
    "streams": [
        {"codec_type": "video", "codec_name": "h264", "width": 640, "height": 360},
        {"codec_type": "audio", "codec_name": "aac"},
    ],
    "format": {"format_name": "mov,mp4", "duration": "10.0"},
}


class ProductCompletionBase(unittest.TestCase):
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
            "printf '%s' '${FAKE_RENDER_BYTES:-render-bytes}' > \"$out\"\n"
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
        self.ws = create_workspace("Completion Lab")["id"]
        self.pr = create_project(self.ws, "Completion Project")["id"]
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

    def _visual_timeline(self, deliverable="video"):
        return {
            "deliverable_type": deliverable,
            "settings": {"width": 320, "height": 180, "frame_rate": 25},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [
                    {"clip_type": "video", "asset_id": self.video["id"], "start_ms": 0, "duration_ms": 5000},
                    {"clip_type": "image", "asset_id": self.image["id"], "start_ms": 5000, "duration_ms": 2000},
                ],
            }],
        }


class RenderQueueTests(ProductCompletionBase):
    def _probe_side_effect(self, *args, **kwargs):
        path = Path(args[0])
        if path.name.startswith("output"):
            return json.loads(json.dumps({
                "streams": [{"codec_type": "video", "codec_name": "h264", "width": 320, "height": 180}],
                "format": {"format_name": "mov,mp4", "duration": "1.0"},
            }))
        if path.name.startswith("audio"):
            return json.loads(json.dumps({
                "streams": [{"codec_type": "audio", "codec_name": "pcm_s16le"}],
                "format": {"format_name": "wav", "duration": "8.0"},
            }))
        return json.loads(json.dumps(SOURCE_IMAGE_PROBE))

    def _image_timeline(self):
        return {
            "deliverable_type": "video",
            "settings": {"width": 320, "height": 180, "frame_rate": 25},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [{
                    "clip_type": "image", "asset_id": self.image["id"],
                    "start_ms": 0, "duration_ms": 1000,
                }],
            }],
        }

    def test_queue_completes_verifies_and_rejects_retry_of_completed_job(self):
        edit = create_edit_project(self.ws, self.pr, "Queue cut", self._image_timeline())
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            job = submit_render_job(
                self.ws, self.pr, "timeline",
                {"edit_project_id": edit["id"], "title": "Antrean 1"},
            )
            self.assertEqual(job["status"], "queued")
            finished = wait_for_render_job(self.ws, self.pr, job["id"], timeout=20)
        self.assertEqual(finished["status"], "completed", finished)
        self.assertEqual(finished["attempt"], 1)
        self.assertTrue(finished["output"]["asset_id"])
        self.assertEqual(finished["qc"]["passed"], True)
        self.assertTrue(finished["verification"]["verified"])
        asset = get_asset(self.ws, self.pr, finished["output"]["asset_id"], verify_file=True)
        self.assertEqual(asset["asset_type"], "video")
        verification = dispatch("render.timeline.verify", {
            "workspace_id": self.ws, "project_id": self.pr, "id": finished["render_id"],
        })
        self.assertTrue(verification["verified"])
        listed = list_render_jobs(self.ws, self.pr, edit_project_id=edit["id"])
        self.assertEqual([item["id"] for item in listed], [job["id"]])
        self.assertFalse(finished["retryable"])
        with self.assertRaises(WorkspaceError):
            retry_render_job(self.ws, self.pr, job["id"])
        with self.assertRaises(WorkspaceError):
            cancel_render_job(self.ws, self.pr, job["id"])

    def test_queue_cancels_running_job_then_retries_to_completion(self):
        edit = create_edit_project(self.ws, self.pr, "Cancel cut", self._image_timeline())
        import threading

        def slow_run(command, *, timeout):
            cancel = render_module._RENDER_CANCEL.get()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if cancel is not None and cancel.is_set():
                    raise RenderCancelled("Render dibatalkan")
                time.sleep(0.02)
            raise AssertionError("cancel event was not delivered")

        with patch.object(render_module, "_run", side_effect=slow_run), \
                patch("engine.render._probe", side_effect=self._probe_side_effect):
            job = submit_render_job(self.ws, self.pr, "timeline", {"edit_project_id": edit["id"]})
            deadline = time.monotonic() + 10
            current = get_render_job(self.ws, self.pr, job["id"])
            while current["status"] != "running" and time.monotonic() < deadline:
                time.sleep(0.02)
                current = get_render_job(self.ws, self.pr, job["id"])
            self.assertEqual(current["status"], "running")
            cancelling = cancel_render_job(self.ws, self.pr, job["id"])
            self.assertIn(cancelling["status"], {"cancelling", "cancelled"})
            stopped = wait_for_render_job(self.ws, self.pr, job["id"], timeout=10)
        self.assertEqual(stopped["status"], "cancelled", stopped)
        self.assertTrue(stopped["error"])
        self.assertEqual(stopped["attempt"], 1)
        self.assertTrue(stopped["retryable"])
        self.assertFalse(stopped.get("output"))
        retried = retry_render_job(self.ws, self.pr, job["id"])
        self.assertEqual(retried["status"], "queued")
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            finished = wait_for_render_job(self.ws, self.pr, job["id"], timeout=20)
        self.assertEqual(finished["status"], "completed", finished)
        self.assertEqual(finished["attempt"], 2)
        self.assertEqual([item["status"] for item in finished["attempts"]], ["cancelled", "completed"])

    def test_queue_persists_failure_and_cancelled_queued_job(self):
        edit = create_edit_project(self.ws, self.pr, "Fail cut", self._image_timeline())
        with patch("engine.render_queue._execute_request", side_effect=WorkspaceError("FFmpeg gagal merender timeline")):
            job = submit_render_job(self.ws, self.pr, "timeline", {"edit_project_id": edit["id"]})
            failed = wait_for_render_job(self.ws, self.pr, job["id"], timeout=10)
        self.assertEqual(failed["status"], "failed")
        self.assertIn("FFmpeg gagal", failed["error"])
        self.assertTrue(failed["retryable"])
        self.assertFalse(failed.get("output"))
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            retried = retry_render_job(self.ws, self.pr, job["id"])
            self.assertEqual(retried["status"], "queued")
            finished = wait_for_render_job(self.ws, self.pr, job["id"], timeout=20)
        self.assertEqual(finished["status"], "completed", finished)
        self.assertEqual(finished["attempt"], 2)

    def test_interrupted_job_is_reconciled_and_retryable(self):
        edit = create_edit_project(self.ws, self.pr, "Interrupted cut", self._image_timeline())
        directory = _queue_dir(self.ws, self.pr, create=True)
        job_id = "33333333-3333-4333-8333-333333333333"
        record = {
            "schema_version": 1, "kind": "csnext_render_job", "id": job_id,
            "workspace_id": self.ws, "project_id": self.pr, "job_kind": "timeline",
            "title": "Terputus", "request": {"edit_project_id": edit["id"], "preview": False},
            "status": "running", "attempt": 1, "attempts": [], "error": "",
            "cancel_requested": False, "render_id": "", "render_kind": "",
            "output": None, "qc": None, "verification": None,
            "created_at": "2026-12-27T00:00:00Z", "updated_at": "2026-12-27T00:00:00Z",
            "started_at": "2026-12-27T00:00:00Z", "finished_at": None,
        }
        (directory / f"{job_id}.json").write_text(json.dumps(record), encoding="utf-8")
        reconciled = get_render_job(self.ws, self.pr, job_id)
        self.assertEqual(reconciled["status"], "interrupted")
        self.assertIn("aman untuk dicoba lagi", reconciled["error"])
        self.assertTrue(reconciled["retryable"])
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            retry_render_job(self.ws, self.pr, job_id)
            finished = wait_for_render_job(self.ws, self.pr, job_id, timeout=20)
        self.assertEqual(finished["status"], "completed", finished)

    def test_queue_bridge_actions_and_validation(self):
        self.assertIn("render.queue.submit", CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["render_queue_cancel_retry"])
        edit = create_edit_project(self.ws, self.pr, "Bridge queue", self._image_timeline())
        with patch("engine.render._probe", side_effect=self._probe_side_effect):
            submitted = dispatch("render.queue.submit", {
                "workspace_id": self.ws, "project_id": self.pr,
                "job_kind": "timeline", "edit_project_id": edit["id"],
            })
            self.assertEqual(submitted["job_kind"], "timeline")
            finished = wait_for_render_job(self.ws, self.pr, submitted["id"], timeout=20)
            fetched = dispatch("render.queue.get", {
                "workspace_id": self.ws, "project_id": self.pr, "id": submitted["id"],
            })
            listed = dispatch("render.queue.list", {
                "workspace_id": self.ws, "project_id": self.pr,
                "edit_project_id": edit["id"], "limit": 5,
            })
        self.assertEqual(fetched["status"], "completed")
        self.assertEqual(len(listed["jobs"]), 1)
        with self.assertRaises(WorkspaceError):
            dispatch("render.queue.submit", {
                "workspace_id": self.ws, "project_id": self.pr,
                "job_kind": "media", "asset_id": self.image["id"], "operation": "unknown",
            })
        with self.assertRaises(WorkspaceError):
            dispatch("render.queue.submit", {
                "workspace_id": self.ws, "project_id": self.pr, "job_kind": "other",
            })


class PlatformVariantTests(ProductCompletionBase):
    def _master(self):
        timeline = self._visual_timeline("video")
        timeline["tracks"].append({
            "name": "Audio", "track_type": "audio",
            "clips": [{"clip_type": "audio", "asset_id": self.audio["id"], "start_ms": 0, "duration_ms": 7000}],
        })
        timeline["tracks"].append({
            "name": "Teks", "track_type": "text",
            "clips": [{"clip_type": "text", "start_ms": 0, "duration_ms": 2000,
                       "properties": {"text": "Judul"}}],
        })
        return create_edit_project(self.ws, self.pr, "Master", timeline)

    def test_presets_are_listed_with_default_duration_note(self):
        presets = {item["destination"]: item for item in list_platform_presets()}
        self.assertIn("youtube_shorts", presets)
        self.assertEqual(presets["youtube_shorts"]["width"], 1080)
        self.assertEqual(presets["youtube_shorts"]["height"], 1920)
        self.assertTrue(presets["youtube_shorts"]["duration_limit_is_default"])
        self.assertFalse(presets["youtube_long"]["duration_limit_is_default"])
        self.assertEqual(presets["article_document"]["deliverable_type"], "document")

    def test_create_variant_trims_adapts_and_tracks_master_staleness(self):
        master = self._master()
        variant = create_platform_variant(
            self.ws, self.pr, master["id"], "youtube_shorts",
            max_duration_seconds=6,
            metadata={"title": "Judul pendek", "hashtags": ["shorts", "#video"], "cta": "Ikuti"},
        )
        self.assertEqual(variant["captured_master_revision"], 1)
        self.assertEqual(variant["current_master_revision"], 1)
        self.assertFalse(variant["stale"])
        self.assertTrue(variant["variant_reachable"])
        adaptation = variant["adaptation"]
        self.assertTrue(adaptation["trimmed"])
        self.assertEqual(adaptation["max_duration_ms"], 6000)
        self.assertEqual(adaptation["adapted_duration_ms"], 6000)
        self.assertEqual(adaptation["source_duration_ms"], 7000)
        self.assertEqual(adaptation["dropped_clips"], 0)
        self.assertEqual(adaptation["edited_clips"], 2)
        self.assertEqual(adaptation["width"], 1080)
        self.assertEqual(adaptation["height"], 1920)
        self.assertTrue(any("default" in warning for warning in variant["warnings"]))
        self.assertEqual(variant["metadata"]["hashtags"], ["#shorts", "#video"])
        variant_edit = get_edit_project(self.ws, self.pr, variant["variant_edit_id"])
        self.assertEqual(variant_edit["data"]["deliverable_type"], "video")
        self.assertEqual(variant_edit["data"]["settings"]["width"], 1080)
        self.assertEqual(variant_edit["data"]["settings"]["height"], 1920)
        self.assertEqual(variant_edit["data"]["settings"]["aspect_ratio"], "9:16")
        self.assertEqual(variant_edit["data"]["settings"]["frame_rate"], 25.0)
        self.assertEqual(variant_edit["data"]["duration_ms"], 6000)
        base_clips = [c for t in variant_edit["data"]["tracks"] if t["track_type"] == "video" for c in t["clips"]]
        self.assertEqual([clip["duration_ms"] for clip in base_clips], [5000, 1000])
        master_after = get_edit_project(self.ws, self.pr, master["id"])
        self.assertEqual(master_after["revision"], 1)
        self.assertEqual(master_after["data"], master["data"])
        listed = list_platform_variants(self.ws, self.pr, master_edit_id=master["id"])
        self.assertEqual(len(listed), 1)
        self.assertFalse(listed[0]["stale"])
        updated_master = update_edit_project(self.ws, self.pr, master["id"], title="Master v2")
        verified = verify_platform_variant(self.ws, self.pr, variant["id"])
        self.assertTrue(verified["stale"])
        self.assertEqual(verified["current_master_revision"], updated_master["revision"])
        self.assertIn("Master berubah", verified["stale_reason"])
        # A variant already created stays independent after the master changes.
        variant_after = get_edit_project(self.ws, self.pr, variant["variant_edit_id"])
        self.assertEqual(variant_after["data"], variant_edit["data"])

    def test_variant_document_and_validation_errors(self):
        master = self._master()
        doc_variant = create_platform_variant(self.ws, self.pr, master["id"], "article_document")
        self.assertEqual(doc_variant["adaptation"]["deliverable_type"], "document")
        doc_edit = get_edit_project(self.ws, self.pr, doc_variant["variant_edit_id"])
        self.assertEqual(doc_edit["data"]["deliverable_type"], "document")
        self.assertEqual(doc_edit["data"]["settings"], {})
        with self.assertRaises(WorkspaceError):
            create_platform_variant(self.ws, self.pr, master["id"], "unknown_destination")
        with self.assertRaises(WorkspaceError):
            create_platform_variant(
                self.ws, self.pr, master["id"], "youtube_shorts", metadata={"title": "x", "bad": "field"},
            )
        with self.assertRaises(WorkspaceError):
            create_platform_variant(
                self.ws, self.pr, master["id"], "youtube_shorts", max_duration_seconds=0,
            )
        audio_only = create_edit_project(self.ws, self.pr, "Audio master", {
            "deliverable_type": "audio",
            "settings": {},
            "tracks": [{
                "name": "Audio", "track_type": "audio",
                "clips": [{"clip_type": "audio", "asset_id": self.audio["id"], "start_ms": 0, "duration_ms": 2000}],
            }],
        })
        with self.assertRaises(WorkspaceError) as context:
            create_platform_variant(self.ws, self.pr, audio_only["id"], "youtube_shorts")
        self.assertIn("track visual", str(context.exception))

    def test_variant_bridge_actions_and_capabilities(self):
        master = self._master()
        self.assertTrue(CAPABILITIES["implemented"]["platform_variants_from_master"])
        self.assertIn("variant.create", CAPABILITIES["domain_operations"])
        presets = dispatch("platform.presets.list", {})
        self.assertTrue(any(item["destination"] == "tiktok" for item in presets["presets"]))
        created = dispatch("variant.create", {
            "workspace_id": self.ws, "project_id": self.pr,
            "master_edit_id": master["id"], "destination": "instagram_reels",
        })
        self.assertEqual(created["destination"], "instagram_reels")
        listed = dispatch("variant.list", {
            "workspace_id": self.ws, "project_id": self.pr, "master_edit_id": master["id"],
        })
        self.assertEqual(len(listed["variants"]), 1)
        fetched = dispatch("variant.get", {
            "workspace_id": self.ws, "project_id": self.pr, "id": created["id"],
        })
        self.assertFalse(fetched["stale"])
        verified = dispatch("variant.verify", {
            "workspace_id": self.ws, "project_id": self.pr, "id": created["id"],
        })
        self.assertEqual(verified["variant_edit_id"], created["variant_edit_id"])
        edit_ids = {item["id"] for item in list_edit_projects(self.ws, self.pr)}
        self.assertIn(created["variant_edit_id"], edit_ids)


class CaptionTests(ProductCompletionBase):
    def _timeline(self, deliverable="video", duration_ms=8000):
        return {
            "deliverable_type": deliverable,
            "settings": {"width": 320, "height": 180, "frame_rate": 25},
            "tracks": [{
                "name": "Visual", "track_type": "video",
                "clips": [{
                    "clip_type": "image", "asset_id": self.image["id"],
                    "start_ms": 0, "duration_ms": duration_ms,
                }],
            }],
        }

    def test_generate_from_script_replaces_auto_captions_and_exports_srt(self):
        script = create_artifact(self.ws, self.pr, "script", "Script utama", [
            {"label": "Pembuka", "text": "Ini kalimat pembuka yang cukup panjang untuk beberapa caption."},
            {"label": "Penutup", "text": "Kalimat penutup singkat untuk video ini."},
        ])
        edit = create_edit_project(self.ws, self.pr, "Caption cut", self._timeline())
        generated = generate_captions(self.ws, self.pr, edit["id"], max_chars=24)
        self.assertTrue(generated["estimated_timing"])
        self.assertFalse(generated["speech_recognition_used"])
        self.assertTrue(generated["review_required"])
        self.assertEqual(generated["source_type"], "script")
        self.assertEqual(generated["source_title"], "Script utama")
        self.assertEqual(generated["track_name"], "Caption otomatis")
        self.assertGreaterEqual(generated["caption_count"], 3)
        self.assertLessEqual(generated["captions"][-1]["end_ms"], 8000)
        self.assertTrue(all(item["duration_ms"] >= 200 for item in generated["captions"]))
        refreshed = get_edit_project(self.ws, self.pr, edit["id"])
        self.assertEqual(refreshed["revision"], 2)
        track = next(t for t in refreshed["data"]["tracks"] if t["id"] == generated["track_id"])
        self.assertEqual(track["track_type"], "captions")
        self.assertEqual(len(track["clips"]), generated["caption_count"])
        self.assertEqual(track["clips"][0]["properties"]["box"], True)
        listed = list_edit_captions(self.ws, self.pr, edit["id"])
        self.assertEqual(listed["caption_count"], generated["caption_count"])
        srt = export_edit_srt(self.ws, self.pr, edit["id"])
        self.assertEqual(srt["cue_count"], generated["caption_count"])
        self.assertIn("00:00:00,000 --> ", srt["srt"])
        self.assertIn("Kalimat penutup", srt["srt"].replace("\n", " "))
        self.assertEqual(len(srt["sha256"]), 64)
        self.assertTrue(srt["review_required"])
        second = generate_captions(self.ws, self.pr, edit["id"], max_chars=32)
        refreshed_again = get_edit_project(self.ws, self.pr, edit["id"])
        self.assertEqual(refreshed_again["revision"], 3)
        caption_tracks = [
            t for t in refreshed_again["data"]["tracks"]
            if t.get("track_type") == "captions" and t.get("name") == "Caption otomatis"
        ]
        self.assertEqual(len(caption_tracks), 1)
        self.assertEqual(len(caption_tracks[0]["clips"]), second["caption_count"])
        self.assertLessEqual(second["caption_count"], generated["caption_count"])

    def test_generate_from_scene_plan_preserves_manual_text_track(self):
        script = create_artifact(self.ws, self.pr, "script", "Script plan", [
            {"label": "A", "text": "Narasi pertama"},
        ])
        create_artifact(self.ws, self.pr, "scene_plan", "Plan", [
            {"title": "Satu", "narration": "Narasi pertama", "duration_seconds": 2},
            {"title": "Dua", "on_screen_text": "Teks layar kedua", "duration_seconds": 2},
        ], script_id=script["id"], script_version=1)
        transition_artifact(self.ws, self.pr, script["id"], "archived")
        timeline = self._timeline()
        timeline["tracks"].append({
            "name": "Teks manual", "track_type": "text",
            "clips": [{"clip_type": "text", "start_ms": 0, "duration_ms": 1000,
                       "properties": {"text": "Manual"}}],
        })
        edit = create_edit_project(self.ws, self.pr, "Plan captions", timeline)
        generated = generate_captions(self.ws, self.pr, edit["id"])
        self.assertEqual(generated["source_type"], "scene_plan")
        self.assertEqual(generated["caption_count"], 2)
        updated = get_edit_project(self.ws, self.pr, edit["id"])
        manual = next(t for t in updated["data"]["tracks"] if t["name"] == "Teks manual")
        self.assertEqual(len(manual["clips"]), 1)
        srt = export_edit_srt(self.ws, self.pr, edit["id"])
        self.assertEqual(srt["cue_count"], 3)
        self.assertTrue(any("0" <= block[0] <= "9" for block in srt["srt"].split("\n\n")))

    def test_caption_errors_and_srt_without_text(self):
        edit = create_edit_project(self.ws, self.pr, "No captions", self._timeline())
        with self.assertRaises(WorkspaceError) as no_source:
            generate_captions(self.ws, self.pr, edit["id"])
        self.assertIn("Script atau Scene Plan", str(no_source.exception))
        with self.assertRaises(WorkspaceError) as no_text:
            export_edit_srt(self.ws, self.pr, edit["id"])
        self.assertIn("lapisan teks", str(no_text.exception))
        create_artifact(self.ws, self.pr, "script", "S", [{"label": "A", "text": "Teks " * 30}])
        short = create_edit_project(self.ws, self.pr, "Short", self._timeline(duration_ms=500))
        with self.assertRaises(WorkspaceError):
            generate_captions(self.ws, self.pr, short["id"], max_chars=16)
        with self.assertRaises(WorkspaceError):
            generate_captions(self.ws, self.pr, edit["id"], chars_per_second=2)
        with self.assertRaises(WorkspaceError):
            generate_captions(self.ws, self.pr, edit["id"], start_ms=True)

    def test_caption_bridge_actions_and_mcp_tools(self):
        create_artifact(self.ws, self.pr, "script", "Script", [{"label": "A", "text": "Halo dunia dari Script"}])
        edit = create_edit_project(self.ws, self.pr, "Bridge captions", self._timeline())
        self.assertIn("editing.captions.generate", CAPABILITIES["domain_operations"])
        generated = dispatch("editing.captions.generate", {
            "workspace_id": self.ws, "project_id": self.pr, "id": edit["id"], "max_chars": 30,
        })
        self.assertEqual(generated["caption_count"], 1)
        listed = dispatch("editing.captions.list", {
            "workspace_id": self.ws, "project_id": self.pr, "id": edit["id"],
        })
        self.assertEqual(listed["caption_count"], 1)
        srt = dispatch("editing.captions.export_srt", {
            "workspace_id": self.ws, "project_id": self.pr, "id": edit["id"],
        })
        self.assertEqual(srt["cue_count"], 1)
        names = {tool["name"] for tool in TOOLS}
        self.assertTrue({
            "cs.create_platform_variant", "cs.list_platform_variants", "cs.verify_platform_variant",
            "cs.generate_captions", "cs.list_edit_captions", "cs.export_captions_srt",
        }.issubset(names))
        scopes = {(self.ws, self.pr)}

        def mcp(name, extra, request_id):
            return handle_message({
                "jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                "params": {"name": name, "arguments": {
                    "workspace_id": self.ws, "project_id": self.pr, **extra,
                }},
            }, scopes)

        response = mcp("cs.list_edit_captions", {"edit_id": edit["id"]}, 1)
        self.assertFalse(response["result"]["isError"], response)
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(payload["caption_count"], 1)
        response = mcp("cs.export_captions_srt", {"edit_id": edit["id"]}, 2)
        self.assertFalse(response["result"]["isError"], response)
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(payload["cue_count"], 1)
        response = mcp("cs.generate_captions", {"edit_id": edit["id"], "max_chars": 30}, 3)
        self.assertFalse(response["result"]["isError"], response)
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(payload["caption_count"], 1)
        response = mcp("cs.generate_captions", {"edit_id": edit["id"], "max_chars": 5}, 4)
        self.assertTrue(response["result"]["isError"])


class RealStillOverlayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.ffmpeg_bin = os.environ.get("CSNEXT_FFMPEG") or shutil.which("ffmpeg")
        self.ffprobe_bin = os.environ.get("CSNEXT_FFPROBE") or shutil.which("ffprobe")
        if not self.ffmpeg_bin or not os.path.isfile(self.ffmpeg_bin) or not self.ffprobe_bin:
            self.temp.cleanup()
            self.skipTest("FFmpeg nyata tidak tersedia di lingkungan ini")
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces"),
            "CSNEXT_FFMPEG": self.ffmpeg_bin,
            "CSNEXT_FFPROBE": self.ffprobe_bin,
        })
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def _run(self, *args):
        return subprocess.run(
            [self.ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y", *args],
            capture_output=True, check=False, timeout=60,
        )

    def test_real_still_composites_image_overlay_pixels(self):
        ws = create_workspace("Real Completion")["id"]
        pr = create_project(ws, "Real Overlay")["id"]
        red = self.base / "red.mp4"
        blue = self.base / "blue.png"
        self.assertEqual(self._run(
            "-f", "lavfi", "-i", "color=c=red:s=320x180:d=1:r=10",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(red),
        ).returncode, 0)
        self.assertEqual(self._run(
            "-f", "lavfi", "-i", "color=c=blue:s=320x180", "-frames:v", "1", str(blue),
        ).returncode, 0)
        red_asset = import_asset(ws, pr, str(red), "red.mp4", asset_type="video")
        blue_asset = import_asset(ws, pr, str(blue), "blue.png", asset_type="image")
        edit = create_edit_project(ws, pr, "Real still overlay", {
            "deliverable_type": "image",
            "settings": {"width": 320, "height": 180},
            "tracks": [
                {"name": "Base", "track_type": "video", "clips": [{
                    "clip_type": "video", "asset_id": red_asset["id"],
                    "start_ms": 0, "duration_ms": 1000,
                }]},
                {"name": "Overlay", "track_type": "graphics", "order": 1, "clips": [{
                    "clip_type": "image", "asset_id": blue_asset["id"],
                    "start_ms": 0, "duration_ms": 1000,
                    "properties": {"scale": 1.0, "x": 0.0, "y": 0.0, "opacity": 1.0},
                }]},
            ],
        })
        record = render_edit_project(ws, pr, edit["id"], still_time_ms=500)
        self.assertEqual(record["overlay_count"], 1)
        self.assertEqual(record["qc"]["overlay_count"], 1)
        self.assertTrue(record["qc"]["passed"])
        stream, _stored = open_asset_stream(ws, pr, record["output"]["asset_id"])
        with stream:
            png_bytes = stream.read()
        out_png = self.base / "still.png"
        out_png.write_bytes(png_bytes)
        pixel = subprocess.run(
            [self.ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-i", str(out_png),
             "-vf", "crop=1:1:160:90,format=rgb24", "-f", "rawvideo", "-"],
            capture_output=True, check=False, timeout=30,
        )
        self.assertEqual(pixel.returncode, 0)
        self.assertGreaterEqual(len(pixel.stdout), 3)
        red_value, green_value, blue_value = pixel.stdout[0], pixel.stdout[1], pixel.stdout[2]
        self.assertGreater(blue_value, red_value + 40, (red_value, green_value, blue_value))
        self.assertGreater(blue_value, green_value + 40, (red_value, green_value, blue_value))


if __name__ == "__main__":
    unittest.main()
