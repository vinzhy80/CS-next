import unittest
from unittest.mock import patch

from engine.bridge import CAPABILITIES, dispatch
from engine.cs_mcp_server import handle_message, TOOLS
from engine.workspaces import WorkspaceError


class MultimodalBridgeTests(unittest.TestCase):
    def test_bridge_exposes_direct_media_capture_and_validates_limits(self):
        expected = {
            "inspection": {"state": "prepared_for_multimodal_agent"},
            "semantic_analysis_state": "not_started",
        }
        with patch("engine.bridge.capture_reference_media", return_value=expected) as capture:
            result = dispatch("reference.capture_media", {
                "workspace_id": "workspace-id",
                "project_id": "project-id",
                "id": "reference-id",
                "timeout": 12,
                "max_bytes": 1024,
            })
        self.assertEqual(result, expected)
        self.assertEqual(capture.call_args.args, ("workspace-id", "project-id", "reference-id"))
        self.assertEqual(capture.call_args.kwargs, {"timeout": 12, "max_bytes": 1024})

        with self.assertRaisesRegex(WorkspaceError, "timeout harus berupa angka"):
            dispatch("reference.capture_media", {
                "workspace_id": "w", "project_id": "p", "id": "r", "timeout": True,
            })
        with self.assertRaisesRegex(WorkspaceError, "max_bytes harus berupa bilangan bulat"):
            dispatch("reference.capture_media", {
                "workspace_id": "w", "project_id": "p", "id": "r", "max_bytes": True,
            })

    def test_capabilities_separate_preparation_from_semantic_ai_inspection(self):
        self.assertIn("reference.capture_media", CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["authorized_direct_media_acquisition"])
        self.assertTrue(CAPABILITIES["implemented"]["video_frame_and_audio_preparation"])
        self.assertTrue(CAPABILITIES["not_implemented"]["multimodal_semantic_ai_inspection"])
        self.assertTrue(CAPABILITIES["not_implemented"]["social_platform_protected_media_access"])

    def test_mcp_lists_read_only_multimodal_inspection_tool(self):
        self.assertTrue(any(item["name"] == "cs.inspect_reference_media" for item in TOOLS))

    def test_mcp_returns_image_and_audio_content_blocks_without_text_wrapping(self):
        blocks = [
            {"type": "text", "text": "timestamp manifest"},
            {"type": "image", "data": "aW1hZ2U=", "mimeType": "image/jpeg"},
            {"type": "audio", "data": "YXVkaW8=", "mimeType": "audio/mpeg"},
        ]
        message = {
            "jsonrpc": "2.0", "id": 9, "method": "tools/call",
            "params": {"name": "cs.inspect_reference_media", "arguments": {
                "workspace_id": "workspace", "project_id": "project", "reference_id": "reference",
            }},
        }
        with patch("engine.cs_mcp_server.call_tool", return_value={"__mcp_content__": blocks}):
            response = handle_message(message, {("workspace", "project")})
        self.assertEqual(response["result"]["content"], blocks)
        self.assertFalse(response["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
