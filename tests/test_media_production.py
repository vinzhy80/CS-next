import hashlib
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from engine.assets import get_asset, import_asset
from engine.bridge import CAPABILITIES, dispatch
from engine.content import create_content
from engine.export_package import (
    create_archive_export, open_export_file, verify_archive_export,
)
from engine.projects import create_project
from engine.render import render_media, verify_render
from engine.workspaces import WorkspaceError, create_workspace


IMAGE_PROBE = json.dumps({
    "streams": [{"codec_type": "video", "codec_name": "png", "width": 640, "height": 360}],
    "format": {"format_name": "png_pipe", "duration": "0"},
})
VIDEO_PROBE = json.dumps({
    "streams": [
        {"codec_type": "video", "codec_name": "h264", "width": 640, "height": 360},
        {"codec_type": "audio", "codec_name": "aac"},
    ],
    "format": {"format_name": "mov,mp4", "duration": "5.0"},
})


class MediaProductionTests(unittest.TestCase):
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
            "printf '%s' \"${FAKE_RENDER_BYTES:-rendered-media-bytes}\" > \"$out\"\n"
            "exit 0\n",
            encoding="utf-8",
        )
        self.ffmpeg.chmod(0o755)
        self.ffprobe = self.bin_dir / "fake-ffprobe"
        self.ffprobe.write_text(
            "#!/bin/sh\nprintf '%s' \"$FAKE_PROBE_JSON\"\nexit 0\n", encoding="utf-8"
        )
        self.ffprobe.chmod(0o755)
        self.env = patch.dict(os.environ, {
            "CSNEXT_WORKSPACES_DIR": str(self.base / "workspaces"),
            "CSNEXT_FFMPEG": str(self.ffmpeg),
            "CSNEXT_FFPROBE": str(self.ffprobe),
            "FAKE_PROBE_JSON": IMAGE_PROBE,
        })
        self.env.start()
        self.workspace = create_workspace("Media Studio")
        self.project = create_project(self.workspace["id"], "Media Project")
        self.ws = self.workspace["id"]
        self.pr = self.project["id"]

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def _asset(self, name: str, data: bytes, asset_type: str):
        source = self.base / name
        source.write_bytes(data)
        return import_asset(self.ws, self.pr, str(source), name, asset_type=asset_type)

    def test_image_scale_renders_imports_and_qc_passes(self):
        asset = self._asset("photo.png", b"fake-image-bytes", "image")
        record = render_media(
            self.ws, self.pr, asset["id"], operation="image_scale", options={"width": 800, "height": 800},
        )
        self.assertEqual(record["kind"], "csnext_media_render")
        self.assertTrue(record["qc"]["passed"])
        self.assertEqual(record["qc"]["width"], 640)
        self.assertEqual(record["output"]["asset_type"], "image")
        output = get_asset(self.ws, self.pr, record["output"]["asset_id"], verify_file=True)
        self.assertEqual(output["sha256"], hashlib.sha256(b"rendered-media-bytes").hexdigest())
        verification = verify_render(self.ws, self.pr, record["id"])
        self.assertTrue(verification["verified"])
        self.assertEqual(verification["output_asset_id"], record["output"]["asset_id"])

    def test_bridge_exposes_render_actions_and_capabilities(self):
        asset = self._asset("bridge.png", b"fake-image-bytes", "image")
        result = dispatch("render.create", {
            "workspace_id": self.ws, "project_id": self.pr,
            "asset_id": asset["id"], "operation": "image_scale", "options": {"width": 800},
        })
        self.assertEqual(result["operation"], "image_scale")
        verified = dispatch("render.verify", {
            "workspace_id": self.ws, "project_id": self.pr, "id": result["id"],
        })
        self.assertTrue(verified["verified"])
        self.assertIn("render.create", CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["media_rendering_and_editing"])
        self.assertTrue(CAPABILITIES["implemented"]["media_render_qc"])

    def test_render_qc_rejects_oversized_output(self):
        asset = self._asset("big.png", b"fake-image-bytes", "image")
        with patch.dict(os.environ, {"FAKE_PROBE_JSON": IMAGE_PROBE}):
            oversized = json.dumps({
                "streams": [{"codec_type": "video", "codec_name": "png", "width": 1200, "height": 300}],
                "format": {"format_name": "png_pipe"},
            })
            with patch.dict(os.environ, {"FAKE_PROBE_JSON": oversized}):
                with self.assertRaisesRegex(WorkspaceError, "QC media gagal"):
                    render_media(
                        self.ws, self.pr, asset["id"], operation="image_scale",
                        options={"width": 800, "height": 800},
                    )
        assets = dispatch("media.list", {"workspace_id": self.ws, "project_id": self.pr})["assets"]
        self.assertEqual(len(assets), 1)

    def test_missing_ffmpeg_binary_is_reported(self):
        asset = self._asset("missing.png", b"fake-image-bytes", "image")
        with patch.dict(os.environ, {"CSNEXT_FFMPEG": str(self.base / "no-ffmpeg")}):
            with self.assertRaisesRegex(WorkspaceError, "FFmpeg/FFprobe tidak tersedia"):
                render_media(
                    self.ws, self.pr, asset["id"], operation="image_scale", options={"width": 400},
                )

    def test_video_trim_checks_duration_and_type(self):
        video = self._asset("clip.mp4", b"fake-video-bytes", "video")
        with patch.dict(os.environ, {"FAKE_PROBE_JSON": VIDEO_PROBE}):
            record = render_media(
                self.ws, self.pr, video["id"], operation="video_trim",
                options={"start_seconds": 1.0, "duration_seconds": 5.0, "width": 640},
            )
            self.assertEqual(record["output"]["asset_type"], "video")
            self.assertEqual(record["qc"]["duration_seconds"], 5.0)
            self.assertEqual(record["qc"]["video_codec"], "h264")
        wrong_duration = json.dumps({
            "streams": [{"codec_type": "video", "codec_name": "h264", "width": 640, "height": 360}],
            "format": {"format_name": "mov,mp4", "duration": "20.0"},
        })
        with patch.dict(os.environ, {"FAKE_PROBE_JSON": wrong_duration}):
            with self.assertRaisesRegex(WorkspaceError, "durasi hasil render"):
                render_media(
                    self.ws, self.pr, video["id"], operation="video_trim",
                    options={"duration_seconds": 5.0},
                )
        image = self._asset("not-video.png", b"fake-image-bytes", "image")
        with self.assertRaisesRegex(WorkspaceError, "bertipe video"):
            render_media(self.ws, self.pr, image["id"], operation="video_trim", options={"duration_seconds": 2})

    def test_image_crop_uses_requested_frame_and_checks_exact_dimensions(self):
        import subprocess
        image = self._asset("crop.png", b"fake-image-bytes", "image")
        output_probe = json.dumps({
            "streams": [{"codec_type": "video", "codec_name": "png", "width": 320, "height": 180}],
            "format": {"format_name": "png_pipe", "duration": "0"},
        })
        commands = []
        def fake_run(command, *, timeout):
            commands.append(command)
            if command[0] == os.environ["CSNEXT_FFPROBE"]:
                payload = IMAGE_PROBE if Path(command[-1]).name == "input.png" else output_probe
                return subprocess.CompletedProcess(command, 0, stdout=payload.encode(), stderr=b"")
            Path(command[-1]).write_bytes(b"cropped-image")
            return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")
        with patch("engine.render._run", side_effect=fake_run):
            record = render_media(
                self.ws, self.pr, image["id"], operation="image_crop",
                options={"x": 20, "y": 10, "width": 320, "height": 180},
            )
        self.assertTrue(record["qc"]["passed"])
        self.assertEqual(record["output"]["asset_type"], "image")
        ffmpeg = next(command for command in commands if command[0] == os.environ["CSNEXT_FFMPEG"])
        self.assertIn("crop=320:180:20:10", ffmpeg)
        self.assertTrue(verify_render(self.ws, self.pr, record["id"])["verified"])
        with self.assertRaisesRegex(WorkspaceError, "Area crop berada"):
            render_media(
                self.ws, self.pr, image["id"], operation="image_crop",
                options={"x": 400, "y": 200, "width": 320, "height": 180},
            )

    def test_video_crop_preserves_duration_and_rejects_invalid_options(self):
        import subprocess
        video = self._asset("crop.mp4", b"fake-video-bytes", "video")
        output_probe = json.dumps({
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 320, "height": 180},
                {"codec_type": "audio", "codec_name": "aac"},
            ],
            "format": {"format_name": "mov,mp4", "duration": "5.0"},
        })
        commands = []
        def fake_run(command, *, timeout):
            commands.append(command)
            if command[0] == os.environ["CSNEXT_FFPROBE"]:
                payload = VIDEO_PROBE if Path(command[-1]).name == "input.mp4" else output_probe
                return subprocess.CompletedProcess(command, 0, stdout=payload.encode(), stderr=b"")
            Path(command[-1]).write_bytes(b"cropped-video")
            return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")
        with patch("engine.render._run", side_effect=fake_run):
            record = render_media(
                self.ws, self.pr, video["id"], operation="video_crop",
                options={"x": 16, "y": 8, "width": 320, "height": 180},
            )
        self.assertEqual(record["qc"]["duration_seconds"], 5.0)
        self.assertEqual(record["options"]["source_duration_seconds"], 5.0)
        ffmpeg = next(command for command in commands if command[0] == os.environ["CSNEXT_FFMPEG"])
        self.assertIn("crop=320:180:16:8", ffmpeg)
        self.assertTrue(verify_render(self.ws, self.pr, record["id"])["verified"])
        with self.assertRaisesRegex(WorkspaceError, "wajib berisi"):
            render_media(self.ws, self.pr, video["id"], operation="video_crop", options={"width": 320})
        with self.assertRaisesRegex(WorkspaceError, "koordinat bulat"):
            render_media(self.ws, self.pr, video["id"], operation="video_crop", options={"x": -1, "y": 0, "width": 320, "height": 180})
        with patch("engine.render._run", side_effect=fake_run):
            with self.assertRaisesRegex(WorkspaceError, "Area crop berada"):
                render_media(
                    self.ws, self.pr, video["id"], operation="video_crop",
                    options={"x": 400, "y": 200, "width": 320, "height": 180},
                )

    def test_video_speed_changes_video_and_audio_timing_and_verifies_duration(self):
        import subprocess
        video = self._asset("speed.mp4", b"fake-video-bytes", "video")
        output_probe = json.dumps({
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 640, "height": 360},
                {"codec_type": "audio", "codec_name": "aac"},
            ],
            "format": {"format_name": "mov,mp4", "duration": "2.5"},
        })
        commands = []

        def fake_run(command, *, timeout):
            commands.append(command)
            if command[0] == os.environ["CSNEXT_FFPROBE"]:
                payload = VIDEO_PROBE if Path(command[-1]).name == "input.mp4" else output_probe
                return subprocess.CompletedProcess(command, 0, stdout=payload.encode(), stderr=b"")
            Path(command[-1]).write_bytes(b"speed-rendered-video")
            return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

        with patch("engine.render._run", side_effect=fake_run):
            record = render_media(
                self.ws, self.pr, video["id"], operation="video_speed",
                options={"speed_factor": 2.0, "width": 640},
            )
        self.assertTrue(record["qc"]["passed"])
        self.assertEqual(record["qc"]["duration_seconds"], 2.5)
        self.assertEqual(record["options"]["source_duration_seconds"], 5.0)
        ffmpeg_command = next(command for command in commands if command[0] == os.environ["CSNEXT_FFMPEG"])
        self.assertIn("-filter_complex", ffmpeg_command)
        graph = ffmpeg_command[ffmpeg_command.index("-filter_complex") + 1]
        self.assertIn("setpts=PTS/2.0", graph)
        self.assertIn("atempo=2", graph)
        self.assertIn("-map", ffmpeg_command)
        self.assertTrue(verify_render(self.ws, self.pr, record["id"])["verified"])

    def test_video_speed_rejects_invalid_factor_and_non_video_assets(self):
        video = self._asset("speed-invalid.mp4", b"fake-video-bytes", "video")
        image = self._asset("speed-image.png", b"fake-image-bytes", "image")
        with self.assertRaisesRegex(WorkspaceError, "speed_factor harus di antara"):
            render_media(self.ws, self.pr, video["id"], operation="video_speed", options={"speed_factor": 4})
        with self.assertRaisesRegex(WorkspaceError, "bertipe video"):
            render_media(self.ws, self.pr, image["id"], operation="video_speed", options={"speed_factor": 1.5})

    def test_invalid_render_options_are_rejected(self):
        asset = self._asset("opts.png", b"fake-image-bytes", "image")
        with self.assertRaisesRegex(WorkspaceError, "width atau height"):
            render_media(self.ws, self.pr, asset["id"], operation="image_scale", options={})
        with self.assertRaisesRegex(WorkspaceError, "Operasi render"):
            render_media(self.ws, self.pr, asset["id"], operation="delete_everything", options={})
        with self.assertRaisesRegex(WorkspaceError, "wajib berisi"):
            render_media(self.ws, self.pr, asset["id"], operation="image_crop", options={"x": 2, "y": 2})
        with self.assertRaisesRegex(WorkspaceError, "width dan height"):
            render_media(self.ws, self.pr, asset["id"], operation="image_scale", options={"width": 400, "scale": 2})
        with self.assertRaisesRegex(WorkspaceError, "bilangan bulat"):
            render_media(self.ws, self.pr, asset["id"], operation="image_scale", options={"width": True})

    def test_archive_export_contains_text_and_media_and_verifies(self):
        media = self._asset("photo.png", b"archive-media-bytes", "image")
        content = create_content(
            self.ws, self.pr, "Archive launch", content_type="article",
            body="Archive copy.", status="approved", media_asset_ids=[media["id"]],
        )
        manifest = dispatch("export.create_archive", {
            "workspace_id": self.ws, "project_id": self.pr, "id": content["id"],
        })
        self.assertEqual(manifest["kind"], "csnext_archive_export")
        self.assertEqual(manifest["qc"]["media_file_count"], 1)
        expected_media = hashlib.sha256(b"archive-media-bytes").hexdigest()
        names = {item["name"] for item in manifest["files"]}
        self.assertEqual(names, {"content.md", f"media/{media['id']}.png"})
        verification = dispatch("export.verify_archive", {
            "workspace_id": self.ws, "project_id": self.pr, "id": manifest["id"],
        })
        self.assertTrue(verification["verified"])
        self.assertEqual(verification["media_checksum_count"], 1)
        self.assertEqual(verification["archive"]["sha256"], manifest["archive"]["sha256"])
        stream, size = open_export_file(self.ws, self.pr, manifest["id"], "archive.zip")
        try:
            archive_bytes = stream.read()
        finally:
            stream.close()
        self.assertEqual(len(archive_bytes), size)
        export_dir = (
            self.base / "workspaces" / self.ws / "projects" / self.pr / "exports" / manifest["id"]
        )
        with zipfile.ZipFile(export_dir / "archive.zip") as zf:
            self.assertIn("content.md", zf.namelist())
            self.assertEqual(hashlib.sha256(zf.read(f"media/{media['id']}.png")).hexdigest(), expected_media)
            self.assertIn(b"Archive copy.", zf.read("content.md"))
        self.assertIn("export.create_archive", CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["binary_media_export"])

    def test_archive_export_rejects_draft_and_detects_tampering(self):
        content = create_content(
            self.ws, self.pr, "Draft archive", content_type="article", body="Draft.", status="draft",
        )
        with self.assertRaisesRegex(WorkspaceError, "approved"):
            create_archive_export(self.ws, self.pr, content["id"])
        approved = create_content(
            self.ws, self.pr, "Approved archive", content_type="article", body="Approved.", status="approved",
        )
        manifest = create_archive_export(self.ws, self.pr, approved["id"])
        archive_path = (
            self.base / "workspaces" / self.ws / "projects" / self.pr / "exports"
            / manifest["id"] / "archive.zip"
        )
        archive_path.write_bytes(b"tampered-archive")
        with self.assertRaisesRegex(WorkspaceError, "Checksum arsip export tidak cocok"):
            verify_archive_export(self.ws, self.pr, manifest["id"])


if __name__ == "__main__":
    unittest.main()
