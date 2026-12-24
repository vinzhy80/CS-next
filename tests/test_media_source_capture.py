import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.media_source_capture import (
    SourceCaptureError, _download_direct, _safe_duration, _sniff, capture_reference_media,
)
from engine.projects import create_project
from engine.references import create_reference, get_reference, update_reference
from engine.workspaces import create_workspace


PUBLIC_IP = "93.184.216.34"


def public_resolver(host, port, type=None):
    return [(None, None, None, None, (PUBLIC_IP, port))]


class FakeHeaders(dict):
    def get(self, name, default=None):
        return dict.get(self, name.lower(), default)


class FakeResponse:
    def __init__(self, body=b"", status=200, headers=None):
        self.status = status
        self.body = body
        self.headers = FakeHeaders({k.lower(): v for k, v in (headers or {}).items()})

    def read(self, limit):
        chunk, self.body = self.body[:limit], self.body[limit:]
        return chunk

    def close(self):
        pass


class FakeConnection:
    def __init__(self, response):
        self.response = response
        self.requests = []

    def request(self, method, target, headers=None):
        self.requests.append((method, target, headers))

    def getresponse(self):
        return self.response

    def close(self):
        pass


class MediaSourceCaptureTests(unittest.TestCase):
    def test_sniff_accepts_actual_supported_image_video_and_audio_signatures(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.bin"
            samples = [
                (b"\xff\xd8\xff" + b"x" * 20, "image/jpeg", "image/jpeg"),
                (b"\x89PNG\r\n\x1a\n" + b"x" * 20, "image/png", "image/png"),
                (b"RIFF" + b"\x00" * 4 + b"WEBP" + b"x" * 20, "image/webp", "image/webp"),
                (b"GIF89a" + b"x" * 20, "image/gif", "image/gif"),
                (b"\x00\x00\x00\x18ftypisom" + b"x" * 20, "video/mp4", "video/mp4"),
                (b"RIFF" + b"\x00" * 4 + b"WAVE" + b"x" * 20, "audio/wav", "audio/wav"),
                (b"ID3" + b"x" * 20, "audio/mpeg", "audio/mpeg"),
                (b"OggS" + b"x" * 20, "audio/ogg", "audio/ogg"),
            ]
            for payload, declared, expected in samples:
                with self.subTest(expected=expected):
                    path.write_bytes(payload)
                    actual, _suffix = _sniff(path, declared)
                    self.assertEqual(actual, expected)

    def test_duration_uses_stream_metadata_when_container_duration_is_missing(self):
        self.assertEqual(_safe_duration({
            "format": {}, "streams": [{"codec_type": "video", "duration": "12.5"}],
        }), 12.5)
        with self.assertRaisesRegex(ValueError, "maksimal"):
            _safe_duration({"format": {"duration": "601"}, "streams": []})

    def test_sniff_rejects_html_disguised_as_video(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.bin"
            path.write_bytes(b"<html><title>not a video</title></html>")
            with self.assertRaises(SourceCaptureError):
                _sniff(path, "video/mp4")

    def test_download_uses_pinned_public_connection_and_hashes_bytes(self):
        payload = b"\x00\x00\x00\x18ftypisom" + b"media-payload"
        response = FakeResponse(payload, headers={
            "Content-Type": "video/mp4",
            "Content-Length": str(len(payload)),
        })
        connection = FakeConnection(response)
        factory_calls = []

        def factory(scheme, host, port, *, timeout, pinned_addresses):
            factory_calls.append((scheme, host, port, pinned_addresses))
            return connection

        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "source.bin"
            result = _download_direct(
                "https://example.org/video.mp4", target,
                timeout=15.0, max_bytes=96 * 1024 * 1024,
                resolver=public_resolver, connection_factory=factory,
            )
            self.assertEqual(target.read_bytes(), payload)
            self.assertEqual(result["capture_state"], "captured")
            self.assertEqual(result["content_type"], "video/mp4")
            self.assertEqual(result["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(factory_calls, [("https", "example.org", 443, [PUBLIC_IP])])

    def test_download_rejects_redirect_to_loopback_before_second_connection(self):
        response = FakeResponse(b"", status=302, headers={
            "Location": "http://127.0.0.1/private.mp4",
        })
        connection = FakeConnection(response)
        calls = []
        def factory(*args, **kwargs):
            calls.append(args)
            return connection
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "source.bin"
            with self.assertRaises(SourceCaptureError):
                _download_direct(
                    "https://example.org/redirect", target, timeout=15.0,
                    max_bytes=96 * 1024 * 1024, resolver=public_resolver,
                    connection_factory=factory,
                )
        self.assertEqual(len(calls), 1)

    def test_download_rejects_declared_size_above_limit_before_streaming(self):
        payload = b"\x00\x00\x00\x18ftypisom" + b"x" * 40
        response = FakeResponse(payload, headers={
            "Content-Type": "video/mp4", "Content-Length": str(len(payload)),
        })
        connection = FakeConnection(response)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "source.bin"
            with self.assertRaisesRegex(SourceCaptureError, "melampaui batas"):
                _download_direct(
                    "https://example.org/video.mp4", target, timeout=15.0,
                    max_bytes=16, resolver=public_resolver,
                    connection_factory=lambda *a, **k: connection,
                )
            self.assertFalse(target.exists())

    def test_download_rejects_non_media_html_page(self):
        response = FakeResponse(b"<html>login page</html>", headers={"Content-Type": "text/html"})
        connection = FakeConnection(response)
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "source.bin"
            with self.assertRaisesRegex(SourceCaptureError, "file media langsung"):
                _download_direct(
                    "https://example.org/watch", target,
                    timeout=15.0, max_bytes=96 * 1024 * 1024,
                    resolver=public_resolver,
                    connection_factory=lambda *a, **k: connection,
                )
            self.assertFalse(target.exists())

    def test_failed_non_direct_url_attempt_is_persisted_without_claiming_analysis(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = os.environ.get("CSNEXT_WORKSPACES_DIR")
            os.environ["CSNEXT_WORKSPACES_DIR"] = directory
            try:
                workspace = create_workspace("Media failure test")
                project = create_project(workspace["id"], "Web page reference")
                reference = create_reference(
                    workspace["id"], project["id"], "Social page",
                    source_url="https://example.org/watch",
                )
                with patch("engine.media_source_capture._download_direct",
                           side_effect=SourceCaptureError("URL tidak mengirim file media langsung")):
                    with self.assertRaises(SourceCaptureError):
                        capture_reference_media(workspace["id"], project["id"], reference["id"])
                saved = get_reference(workspace["id"], project["id"], reference["id"])
                attempt = saved["analysis"]["media_capture_attempts"][-1]
                self.assertEqual(attempt["state"], "failed")
                self.assertEqual(attempt["failure_code"], "NOT_DIRECT_MEDIA_URL")
                self.assertNotIn("media_inspection", saved["analysis"])
            finally:
                if previous is None:
                    os.environ.pop("CSNEXT_WORKSPACES_DIR", None)
                else:
                    os.environ["CSNEXT_WORKSPACES_DIR"] = previous

    def test_failed_recapture_marks_previous_media_stale_when_reference_url_changed(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = os.environ.get("CSNEXT_WORKSPACES_DIR")
            os.environ["CSNEXT_WORKSPACES_DIR"] = directory
            try:
                workspace = create_workspace("Stale media test")
                project = create_project(workspace["id"], "Changed source URL")
                reference = create_reference(
                    workspace["id"], project["id"], "Updated video URL",
                    source_url="https://example.org/new-video.mp4",
                )
                update_reference(
                    workspace["id"], project["id"], reference["id"],
                    analysis={
                        "media_inspection": {
                            "state": "prepared_for_multimodal_agent",
                            "semantic_analysis_state": "not_started",
                            "source": {"requested_url": "https://example.org/old-video.mp4"},
                            "source_asset_id": "old-source-asset",
                        },
                    },
                )
                with patch(
                    "engine.media_source_capture._download_direct",
                    side_effect=SourceCaptureError("URL tidak mengirim file media langsung"),
                ):
                    with self.assertRaises(SourceCaptureError):
                        capture_reference_media(workspace["id"], project["id"], reference["id"])
                saved = get_reference(workspace["id"], project["id"], reference["id"])
                inspection = saved["analysis"]["media_inspection"]
                self.assertEqual(inspection["state"], "stale_source")
                self.assertEqual(inspection["source_asset_id"], "old-source-asset")
                self.assertEqual(
                    inspection["stale_reason"],
                    "The reference URL changed and the latest media capture failed.",
                )
                self.assertEqual(
                    saved["analysis"]["media_capture_attempts"][-1]["failure_code"],
                    "NOT_DIRECT_MEDIA_URL",
                )
            finally:
                if previous is None:
                    os.environ.pop("CSNEXT_WORKSPACES_DIR", None)
                else:
                    os.environ["CSNEXT_WORKSPACES_DIR"] = previous

    def test_failed_recapture_marks_legacy_inspection_stale_without_source_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = os.environ.get("CSNEXT_WORKSPACES_DIR")
            os.environ["CSNEXT_WORKSPACES_DIR"] = directory
            try:
                workspace = create_workspace("Legacy inspection test")
                project = create_project(workspace["id"], "Unverified old source")
                reference = create_reference(
                    workspace["id"], project["id"], "Current video URL",
                    source_url="https://example.org/current.mp4",
                )
                update_reference(
                    workspace["id"], project["id"], reference["id"],
                    analysis={
                        "media_inspection": {
                            "state": "prepared_for_multimodal_agent",
                            "semantic_analysis_state": "not_started",
                            "source_asset_id": "legacy-source-asset",
                        },
                    },
                )
                with patch(
                    "engine.media_source_capture._download_direct",
                    side_effect=SourceCaptureError("URL tidak mengirim file media langsung"),
                ):
                    with self.assertRaises(SourceCaptureError):
                        capture_reference_media(workspace["id"], project["id"], reference["id"])
                saved = get_reference(workspace["id"], project["id"], reference["id"])
                inspection = saved["analysis"]["media_inspection"]
                self.assertEqual(inspection["state"], "stale_source")
                self.assertEqual(inspection["source_asset_id"], "legacy-source-asset")
                self.assertIn("provenance", inspection["stale_reason"])
            finally:
                if previous is None:
                    os.environ.pop("CSNEXT_WORKSPACES_DIR", None)
                else:
                    os.environ["CSNEXT_WORKSPACES_DIR"] = previous

    def test_unsafe_host_failure_is_persisted_as_access_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = os.environ.get("CSNEXT_WORKSPACES_DIR")
            os.environ["CSNEXT_WORKSPACES_DIR"] = directory
            try:
                workspace = create_workspace("Unsafe media test")
                project = create_project(workspace["id"], "Unsafe URL")
                reference = create_reference(
                    workspace["id"], project["id"], "Private destination",
                    source_url="http://127.0.0.1/private.mp4",
                )
                with patch("engine.media_source_capture._download_direct",
                           side_effect=SourceCaptureError("URL sumber mengarah ke host/IP yang tidak diizinkan")):
                    with self.assertRaises(SourceCaptureError):
                        capture_reference_media(workspace["id"], project["id"], reference["id"])
                saved = get_reference(workspace["id"], project["id"], reference["id"])
                self.assertEqual(saved["analysis"]["media_capture_attempts"][-1]["failure_code"], "ACCESS_BLOCKED")
            finally:
                if previous is None:
                    os.environ.pop("CSNEXT_WORKSPACES_DIR", None)
                else:
                    os.environ["CSNEXT_WORKSPACES_DIR"] = previous

    def test_capture_persists_media_provenance_and_never_claims_ai_analysis(self):
        with tempfile.TemporaryDirectory() as directory:
            previous = os.environ.get("CSNEXT_WORKSPACES_DIR")
            os.environ["CSNEXT_WORKSPACES_DIR"] = directory
            try:
                workspace = create_workspace("Media capture test")
                project = create_project(workspace["id"], "Video reference")
                reference = create_reference(
                    workspace["id"], project["id"], "Direct video",
                    source_url="https://example.org/video.mp4",
                )
                def fake_download(url, target, **kwargs):
                    target.write_bytes(b"\x00\x00\x00\x18ftypisom" + b"video")
                    return {
                        "requested_url": url, "final_url": url, "http_status": 200,
                        "content_type": "video/mp4", "size_bytes": target.stat().st_size,
                        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                        "capture_state": "captured", "captured_at": "2026-12-24T00:00:00+00:00",
                    }
                fake_probe = {
                    "format": {"format_name": "mov,mp4,m4a", "duration": "12.0"},
                    "streams": [
                        {"codec_type": "video", "codec_name": "h264", "width": 1280, "height": 720, "r_frame_rate": "30/1"},
                        {"codec_type": "audio", "codec_name": "aac"},
                    ],
                }
                with patch("engine.media_source_capture._download_direct", side_effect=fake_download), \
                     patch("engine.media_source_capture._probe", return_value=fake_probe), \
                     patch("engine.media_source_capture._import", return_value={
                         "id": "asset-source", "sha256": "a" * 64,
                         "stored_path": "files/private-source.mp4",
                     }), \
                     patch("engine.media_source_capture._extract_video", return_value=(
                         [{"asset_id": "frame-1", "timestamp_seconds": 0.0, "sampling_method": "fixed_coverage"}],
                         {"id": "audio-1", "stored_path": "files/private-audio.mp3"},
                         {"duration_seconds": 12.0, "visual": {"state": "frames_extracted", "frames": [
                             {"asset_id": "frame-1", "timestamp_seconds": 0.0, "sampling_method": "fixed_coverage"}
                         ]}, "audio": {"state": "extracted", "asset_id": "audio-1", "coverage_seconds": 12.0}},
                     )):
                    result = capture_reference_media(workspace["id"], project["id"], reference["id"])
                inspection = result["inspection"]
                self.assertEqual(inspection["state"], "prepared_for_multimodal_agent")
                self.assertEqual(inspection["semantic_analysis_state"], "not_started")
                self.assertEqual(inspection["rights_state"], "unknown")
                self.assertEqual(inspection["source_reference_type"], "website")
                self.assertEqual(inspection["source_asset_type"], "video")
                self.assertEqual(result["semantic_analysis_state"], "not_started")
                self.assertNotIn("stored_path", result["source_asset"])
                self.assertNotIn("stored_path", result["audio_asset"])
                saved = get_reference(workspace["id"], project["id"], reference["id"])
                self.assertEqual(saved["analysis"]["media_inspection"]["source_asset_id"], "asset-source")
            finally:
                if previous is None:
                    os.environ.pop("CSNEXT_WORKSPACES_DIR", None)
                else:
                    os.environ["CSNEXT_WORKSPACES_DIR"] = previous


if __name__ == "__main__":
    unittest.main()
