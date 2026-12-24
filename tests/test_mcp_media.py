import io
import json
import unittest
from unittest.mock import patch

from engine.mcp_media import reference_media_content
from engine.workspaces import WorkspaceError


class McpMediaTests(unittest.TestCase):
    def test_returns_actual_image_and_audio_blocks_with_timestamp_manifest(self):
        reference = {
            "id": "reference-1",
            "source_url": "https://example.org/clip.mp4",
            "source_type": "video",
            "analysis": {
                "media_inspection": {
                    "state": "prepared_for_multimodal_agent",
                    "semantic_analysis_state": "not_started",
                    "coverage": {
                        "duration_seconds": 12.0,
                        "visual": {"frames": [
                            {"asset_id": "frame-1", "timestamp_seconds": 1.25, "sampling_method": "scene_change"},
                            {"asset_id": "frame-2", "timestamp_seconds": 8.5, "sampling_method": "fixed_coverage"},
                        ]},
                        "audio": {"state": "extracted", "asset_id": "audio-1", "coverage_seconds": 12.0},
                    },
                }
            },
        }
        payloads = {
            "frame-1": (b"jpeg-frame-1", {"mime_type": "image/jpeg"}),
            "frame-2": (b"jpeg-frame-2", {"mime_type": "image/jpeg"}),
            "audio-1": (b"mp3-audio", {"mime_type": "audio/mpeg"}),
        }

        def open_stream(workspace_id, project_id, asset_id):
            data, metadata = payloads[asset_id]
            return io.BytesIO(data), metadata

        with patch("engine.mcp_media.get_reference", return_value=reference), \
             patch("engine.mcp_media.open_asset_stream", side_effect=open_stream):
            blocks = reference_media_content("workspace", "project", "reference-1")

        images = [item for item in blocks if item.get("type") == "image"]
        audios = [item for item in blocks if item.get("type") == "audio"]
        self.assertEqual(len(images), 2)
        self.assertEqual(len(audios), 1)
        self.assertEqual(images[0]["mimeType"], "image/jpeg")
        self.assertEqual(audios[0]["mimeType"], "audio/mpeg")
        manifest = blocks[0]["text"]
        self.assertIn('"timestamp_seconds": 1.25', manifest)
        self.assertIn('"timestamp_seconds": 8.5', manifest)
        self.assertIn("not_started", manifest)
        self.assertIn("timeline_and_av_relationship", manifest)
        self.assertIn("transferable_techniques", manifest)
        self.assertIn("Compare audio and visual events only where their timestamps overlap", manifest)
        self.assertIn("Perform semantic inspection of every attached image/audio block now", manifest)
        delivery = json.loads(manifest)["payload_delivery"]
        self.assertEqual(delivery["overall_state"], "complete")
        self.assertEqual(delivery["visual"]["delivered_assets"], 2)
        self.assertEqual(delivery["audio"]["delivered_assets"], 1)


    def test_omitted_image_payload_is_explicitly_marked_partial(self):
        reference = {
            "id": "reference-2",
            "analysis": {
                "media_inspection": {
                    "state": "prepared_for_multimodal_agent",
                    "coverage": {
                        "visual": {"frames": [
                            {"asset_id": "unsupported-frame", "timestamp_seconds": 3.0},
                        ]},
                        "audio": {"state": "no_audio_stream"},
                    },
                }
            },
        }

        def open_stream(_workspace_id, _project_id, asset_id):
            return io.BytesIO(b"fixture"), {"mime_type": "application/octet-stream"}

        with patch("engine.mcp_media.get_reference", return_value=reference), \
             patch("engine.mcp_media.open_asset_stream", side_effect=open_stream):
            blocks = reference_media_content("workspace", "project", "reference-2")

        manifest = json.loads(blocks[0]["text"])
        self.assertEqual(manifest["payload_delivery"]["overall_state"], "partial")
        self.assertEqual(manifest["payload_delivery"]["visual"]["state"], "partial")
        self.assertEqual(manifest["payload_delivery"]["visual"]["delivered_assets"], 0)
        self.assertEqual(manifest["payload_delivery"]["audio"]["state"], "not_applicable")
        self.assertTrue(any("unsupported MIME" in item["reason"] for item in manifest["payload_delivery"]["visual"]["omitted"]))


    def test_omitted_audio_payload_is_explicitly_marked_partial(self):
        reference = {
            "id": "reference-3",
            "analysis": {
                "media_inspection": {
                    "state": "prepared_for_multimodal_agent",
                    "coverage": {
                        "visual": {"frames": []},
                        "audio": {"state": "extracted", "asset_id": "unsupported-audio", "coverage_seconds": 5},
                    },
                }
            },
        }

        def open_stream(_workspace_id, _project_id, _asset_id):
            return io.BytesIO(b"audio-fixture"), {"mime_type": "application/octet-stream"}

        with patch("engine.mcp_media.get_reference", return_value=reference), \
             patch("engine.mcp_media.open_asset_stream", side_effect=open_stream):
            blocks = reference_media_content("workspace", "project", "reference-3")

        manifest = json.loads(blocks[0]["text"])
        self.assertEqual(manifest["payload_delivery"]["overall_state"], "partial")
        self.assertEqual(manifest["payload_delivery"]["audio"]["state"], "partial")
        self.assertEqual(manifest["payload_delivery"]["audio"]["delivered_assets"], 0)
        self.assertTrue(any("unsupported MIME" in item["reason"] for item in manifest["payload_delivery"]["audio"]["omitted"]))


    def test_legacy_wav_mime_is_normalized_for_audio_payload(self):
        reference = {
            "id": "reference-4",
            "analysis": {
                "media_inspection": {
                    "state": "prepared_for_multimodal_agent",
                    "coverage": {
                        "visual": {"frames": []},
                        "audio": {"state": "extracted", "asset_id": "wav-asset", "coverage_seconds": 1},
                    },
                }
            },
        }
        with patch("engine.mcp_media.get_reference", return_value=reference), \
             patch("engine.mcp_media.open_asset_stream", return_value=(io.BytesIO(b"RIFF-valid-wav"), {"mime_type": "audio/x-wav"})):
            blocks = reference_media_content("workspace", "project", "reference-4")

        audio_blocks = [item for item in blocks if item.get("type") == "audio"]
        self.assertEqual(len(audio_blocks), 1)
        self.assertEqual(audio_blocks[0]["mimeType"], "audio/wav")
        self.assertEqual(json.loads(blocks[0]["text"])["payload_delivery"]["overall_state"], "complete")


    def test_missing_assets_are_reported_partial_without_aborting_other_payloads(self):
        reference = {
            "id": "reference-5",
            "analysis": {
                "media_inspection": {
                    "state": "prepared_for_multimodal_agent",
                    "coverage": {
                        "visual": {"frames": [
                            {"asset_id": "missing-frame", "timestamp_seconds": 1.0},
                            {"asset_id": "valid-frame", "timestamp_seconds": 2.0},
                        ]},
                        "audio": {"state": "extracted", "asset_id": "missing-audio", "coverage_seconds": 3},
                    },
                }
            },
        }

        def open_stream(_workspace_id, _project_id, asset_id):
            if asset_id.startswith("missing"):
                raise WorkspaceError("asset unavailable")
            return io.BytesIO(b"valid-image"), {"mime_type": "image/jpeg"}

        with patch("engine.mcp_media.get_reference", return_value=reference), \
             patch("engine.mcp_media.open_asset_stream", side_effect=open_stream):
            blocks = reference_media_content("workspace", "project", "reference-5")

        manifest = json.loads(blocks[0]["text"])
        self.assertEqual(len([item for item in blocks if item.get("type") == "image"]), 1)
        self.assertEqual(len([item for item in blocks if item.get("type") == "audio"]), 0)
        self.assertEqual(manifest["payload_delivery"]["overall_state"], "partial")
        self.assertEqual(manifest["payload_delivery"]["visual"]["delivered_assets"], 1)
        self.assertEqual(manifest["payload_delivery"]["visual"]["expected_assets"], 2)
        self.assertEqual(manifest["payload_delivery"]["audio"]["delivered_assets"], 0)
        self.assertEqual(manifest["payload_delivery"]["audio"]["state"], "partial")


    def test_video_with_no_frame_payload_is_marked_partial(self):
        reference = {
            "id": "reference-6", "source_type": "video",
            "analysis": {
                "media_inspection": {
                    "state": "prepared_for_multimodal_agent",
                    "coverage": {
                        "visual": {"state": "complete_scene_change_sampling", "frames": []},
                        "audio": {"state": "no_audio_stream"},
                    },
                }
            },
        }
        with patch("engine.mcp_media.get_reference", return_value=reference):
            blocks = reference_media_content("workspace", "project", "reference-6")
        delivery = json.loads(blocks[0]["text"])["payload_delivery"]
        self.assertEqual(delivery["overall_state"], "partial")
        self.assertEqual(delivery["visual"]["state"], "partial")
        self.assertEqual(delivery["visual"]["expected_assets"], 1)
        self.assertTrue(delivery["visual"]["omitted"])

    def test_video_with_missing_audio_coverage_state_is_marked_partial(self):
        reference = {
            "id": "reference-7", "source_type": "video",
            "analysis": {
                "media_inspection": {
                    "state": "prepared_for_multimodal_agent",
                    "coverage": {
                        "visual": {"state": "complete_scene_change_sampling", "frames": [
                            {"asset_id": "frame-7", "timestamp_seconds": 1.0},
                        ]},
                        "audio": {},
                    },
                }
            },
        }
        with patch("engine.mcp_media.get_reference", return_value=reference), \
             patch("engine.mcp_media.open_asset_stream", return_value=(io.BytesIO(b"frame"), {"mime_type": "image/jpeg"})):
            blocks = reference_media_content("workspace", "project", "reference-7")
        delivery = json.loads(blocks[0]["text"])["payload_delivery"]
        self.assertEqual(delivery["overall_state"], "partial")
        self.assertEqual(delivery["visual"]["state"], "delivered")
        self.assertEqual(delivery["audio"]["state"], "partial")

    def test_does_not_claim_analysis_when_only_prepared(self):
        reference = {
            "id": "reference-1", "analysis": {
                "media_inspection": {
                    "state": "prepared_for_multimodal_agent",
                    "semantic_analysis_state": "not_started",
                    "coverage": {"visual": {"frames": []}, "audio": {"state": "no_audio_stream"}},
                }
            },
        }
        with patch("engine.mcp_media.get_reference", return_value=reference):
            blocks = reference_media_content("workspace", "project", "reference-1")
        self.assertIn("Extraction does not mean semantic analysis", blocks[0]["text"])

    def test_rejects_reference_without_prepared_media(self):
        with patch("engine.mcp_media.get_reference", return_value={"id": "reference-1", "analysis": {}}):
            with self.assertRaisesRegex(ValueError, "belum memiliki media inspection"):
                reference_media_content("workspace", "project", "reference-1")


if __name__ == "__main__":
    unittest.main()
