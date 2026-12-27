"""Tests for the scoped, read-only CS MCP server."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from engine.cs_mcp_server import TOOLS, _coverage_state_is_incomplete, handle_message, parse_args
from engine.projects import create_project
from engine.references import create_reference, get_reference, update_reference
from engine.workspaces import create_workspace

def _inspection_fingerprint(workspace_id, project_id, reference_id):
    record = get_reference(workspace_id, project_id, reference_id)
    inspection = record["analysis"]["media_inspection"]
    return hashlib.sha256(
        json.dumps(inspection, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


class CSMCPServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.previous = os.environ.get("CSNEXT_WORKSPACES_DIR")
        os.environ["CSNEXT_WORKSPACES_DIR"] = self.temp.name
        workspace = create_workspace("MCP Test", "Scoped MCP tests", {"voice": "precise"})
        self.workspace_id = workspace["id"]
        project = create_project(self.workspace_id, "Project Test", "Test brief")
        self.project_id = project["id"]
        self.scopes = {(self.workspace_id, self.project_id)}

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("CSNEXT_WORKSPACES_DIR", None)
        else:
            os.environ["CSNEXT_WORKSPACES_DIR"] = self.previous
        self.temp.cleanup()

    def test_explicit_workspace_root_is_applied_to_child_environment(self):
        parsed = parse_args(["--allow-scope", f"{self.workspace_id}:{self.project_id}", "--workspaces-dir", self.temp.name])
        self.assertEqual(parsed, self.scopes)
        self.assertEqual(os.environ.get('CSNEXT_WORKSPACES_DIR'), os.path.realpath(self.temp.name))

    def test_explicit_workspace_root_rejects_relative_or_missing_paths(self):
        with self.assertRaises(SystemExit):
            parse_args(["--allow-scope", f"{self.workspace_id}:{self.project_id}", "--workspaces-dir", "relative/data"])
        with self.assertRaises(SystemExit):
            parse_args(["--allow-scope", f"{self.workspace_id}:{self.project_id}", "--workspaces-dir", os.path.join(self.temp.name, "missing")])
    def test_initialize_and_tool_catalog(self):
        initialized = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}}, self.scopes)
        self.assertEqual(initialized["result"]["serverInfo"]["name"], "cs-next-scoped")
        listed = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, self.scopes)
        self.assertEqual({item["name"] for item in listed["result"]["tools"]}, {item["name"] for item in TOOLS})


    def test_scoped_editing_tools_create_update_list_and_restore_revisions(self):
        def call(name, arguments, request_id):
            return handle_message({
                "jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                "params": {"name": name, "arguments": {
                    "workspace_id": self.workspace_id,
                    "project_id": self.project_id,
                    **arguments,
                }},
            }, self.scopes)

        created = call("cs.create_edit_project", {
            "title": "Agent cut", "data": {"deliverable_type": "custom", "tracks": []},
        }, 80)
        self.assertFalse(created["result"]["isError"])
        record = json.loads(created["result"]["content"][0]["text"])
        edit_id = record["id"]
        self.assertEqual(record["revision"], 1)

        listed = call("cs.list_edit_projects", {}, 81)
        self.assertFalse(listed["result"]["isError"])
        listing = json.loads(listed["result"]["content"][0]["text"])
        self.assertEqual([item["id"] for item in listing["items"]], [edit_id])

        updated = call("cs.update_edit_project", {
            "edit_id": edit_id, "title": "Agent cut revised",
        }, 82)
        self.assertFalse(updated["result"]["isError"])
        self.assertEqual(json.loads(updated["result"]["content"][0]["text"])["revision"], 2)

        revisions = call("cs.list_edit_revisions", {"edit_id": edit_id}, 83)
        self.assertFalse(revisions["result"]["isError"])
        history = json.loads(revisions["result"]["content"][0]["text"])
        self.assertEqual([item["revision"] for item in history["items"]], [2, 1])

        restored = call("cs.restore_edit_revision", {
            "edit_id": edit_id, "revision": 1,
        }, 84)
        self.assertFalse(restored["result"]["isError"])
        restored_record = json.loads(restored["result"]["content"][0]["text"])
        self.assertEqual(restored_record["revision"], 3)
        self.assertEqual(restored_record["title"], "Agent cut")

        fetched = call("cs.get_edit_project", {"edit_id": edit_id}, 85)
        self.assertFalse(fetched["result"]["isError"])
        self.assertEqual(json.loads(fetched["result"]["content"][0]["text"])["revision"], 3)


    def test_scoped_timeline_clip_and_track_tools_are_exposed_and_dispatched(self):
        from unittest.mock import patch
        from engine import cs_mcp_server as server

        edit_id = "edit-1"
        track_id = "track-1"
        clip_id = "clip-1"

        def call(name, extra, request_id):
            args = {"workspace_id": self.workspace_id, "project_id": self.project_id, **extra}
            return handle_message({
                "jsonrpc": "2.0", "id": request_id, "method": "tools/call",
                "params": {"name": name, "arguments": args},
            }, self.scopes)

        operations = [
            ("cs.split_edit_clip", {"edit_id": edit_id, "track_id": track_id, "clip_id": clip_id, "at_ms": 500}, "split_edit_clip"),
            ("cs.trim_edit_clip", {"edit_id": edit_id, "track_id": track_id, "clip_id": clip_id, "duration_ms": 900, "ripple": True}, "trim_edit_clip"),
            ("cs.move_edit_clip", {"edit_id": edit_id, "track_id": track_id, "clip_id": clip_id, "position": 0}, "move_edit_clip"),
            ("cs.remove_edit_clip", {"edit_id": edit_id, "track_id": track_id, "clip_id": clip_id, "ripple": False}, "remove_edit_clip"),
            ("cs.add_edit_track", {"edit_id": edit_id, "name": "Music", "track_type": "audio"}, "add_edit_track"),
            ("cs.update_edit_track", {"edit_id": edit_id, "track_id": track_id, "muted": True}, "update_edit_track"),
            ("cs.update_edit_clip", {"edit_id": edit_id, "track_id": track_id, "clip_id": clip_id, "gain_db": -3, "fade_in_ms": 100}, "update_edit_clip"),
            ("cs.add_edit_clip", {"edit_id": edit_id, "track_id": track_id, "clip_type": "text", "duration_ms": 1000, "properties": {"text": "Halo"}}, "add_edit_clip"),
            ("cs.render_edit_timeline", {"edit_id": edit_id}, "render_edit_project"),
            ("cs.verify_edit_timeline_render", {"render_id": "render-1"}, "verify_timeline_render"),
        ]
        names = {tool["name"] for tool in TOOLS}
        self.assertTrue({item[0] for item in operations}.issubset(names))
        for index, (tool_name, extra, function_name) in enumerate(operations, start=90):
            with patch.object(server, function_name, return_value={"called": function_name}) as operation:
                response = call(tool_name, extra, index)
                self.assertFalse(response["result"]["isError"], response)
                self.assertEqual(json.loads(response["result"]["content"][0]["text"]), {"called": function_name})
                operation.assert_called_once()

    def test_timeline_mcp_tools_reject_invalid_arguments(self):
        response = handle_message({
            "jsonrpc": "2.0", "id": 98, "method": "tools/call",
            "params": {"name": "cs.split_edit_clip", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "edit_id": "edit-1", "track_id": "track-1", "clip_id": "clip-1", "at_ms": True,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("at_ms must be a positive integer", response["result"]["content"][0]["text"])
        response = handle_message({
            "jsonrpc": "2.0", "id": 99, "method": "tools/call",
            "params": {"name": "cs.update_edit_clip", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "edit_id": "edit-1", "track_id": "track-1", "clip_id": "clip-1", "gain_db": 30,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("gain_db must be between -60 and 24", response["result"]["content"][0]["text"])
        response = handle_message({
            "jsonrpc": "2.0", "id": 100, "method": "tools/call",
            "params": {"name": "cs.add_edit_clip", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "edit_id": "edit-1", "track_id": "track-1", "clip_type": "video", "duration_ms": 1000,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("asset_id is required", response["result"]["content"][0]["text"])
        response = handle_message({
            "jsonrpc": "2.0", "id": 101, "method": "tools/call",
            "params": {"name": "cs.render_edit_timeline", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "edit_id": "edit-1", "width": 10,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("width must be an integer from 16 to 4096", response["result"]["content"][0]["text"])

    def test_editing_tools_reject_unapproved_project_scope(self):
        response = handle_message({
            "jsonrpc": "2.0", "id": 86, "method": "tools/call",
            "params": {"name": "cs.list_edit_projects", "arguments": {
                "workspace_id": self.workspace_id,
                "project_id": "00000000-0000-4000-8000-000000000000",
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("outside this MCP server allowlist", response["result"]["content"][0]["text"])

    def test_notifications_never_receive_responses(self):
        response = handle_message({
            "jsonrpc": "2.0", "method": "notifications/initialized",
        }, self.scopes)
        self.assertIsNone(response)

    def test_invalid_request_ids_are_rejected(self):
        response = handle_message({
            "jsonrpc": "2.0", "id": None, "method": "ping",
        }, self.scopes)
        self.assertEqual(response["error"]["code"], -32600)

    def test_initialize_requires_protocol_version(self):
        response = handle_message({
            "jsonrpc": "2.0", "id": 8, "method": "initialize", "params": {},
        }, self.scopes)
        self.assertEqual(response["error"]["code"], -32602)

    def test_scope_allowlist_blocks_other_projects(self):
        response = handle_message({
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "cs.list_research", "arguments": {"workspace_id": self.workspace_id, "project_id": "00000000-0000-4000-8000-000000000000"}},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("outside this MCP server allowlist", response["result"]["content"][0]["text"])

    def test_reference_analysis_tool_returns_grounded_prompt_for_scoped_reference(self):
        reference = create_reference(
            self.workspace_id, self.project_id, "Comedy clip",
            source_url="https://example.org/clip", source_type="video",
        )
        response = handle_message({
            "jsonrpc": "2.0", "id": 44, "method": "tools/call",
            "params": {"name": "cs.analyze_reference_text", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"],
                "text": "POV: when the plan fails. Yeah right, wkwk, meme template.",
                "transcript_supplied": True,
            }},
        }, self.scopes)
        self.assertFalse(response["result"]["isError"])
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertIn("humor", payload["text_profile"]["lexical_signals"])
        self.assertIn("sarcasm_irony", payload["text_profile"]["lexical_signals"])
        self.assertIn("meme_culture", payload["text_profile"]["lexical_signals"])
        self.assertIn("sarkasme", payload["analysis_prompt"])

    def test_context_tool_returns_only_allowed_project_context(self):
        response = handle_message({
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "cs.get_context", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "current_instruction": "Inspect the active project context",
            }},
        }, self.scopes)
        self.assertFalse(response["result"]["isError"])
        payload = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(payload["context"]["workspace"]["id"], self.workspace_id)
        self.assertEqual(payload["context"]["project"]["id"], self.project_id)

    def test_tool_arguments_are_strictly_validated(self):
        extra = handle_message({
            "jsonrpc": "2.0", "id": 5, "method": "tools/call",
            "params": {"name": "cs.list_research", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id, "unexpected": True,
            }},
        }, self.scopes)
        self.assertTrue(extra["result"]["isError"])
        self.assertIn("Unexpected tool argument", extra["result"]["content"][0]["text"])
        oversized = handle_message({
            "jsonrpc": "2.0", "id": 6, "method": "tools/call",
            "params": {"name": "cs.list_research", "arguments": {
                "workspace_id": self.workspace_id, "project_id": "x" * 129,
            }},
        }, self.scopes)
        self.assertTrue(oversized["result"]["isError"])
        self.assertIn("at most 128 characters", oversized["result"]["content"][0]["text"])

    def test_filter_types_are_rejected_before_domain_reads(self):
        response = handle_message({
            "jsonrpc": "2.0", "id": 8, "method": "tools/call",
            "params": {"name": "cs.list_artifacts", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id, "artifact_type": [],
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("Unsupported artifact_type", response["result"]["content"][0]["text"])
    def test_unknown_tool_returns_json_rpc_method_error(self):
        response = handle_message({"jsonrpc": "2.0", "id": 7, "method": "tools/unknown"}, self.scopes)
        self.assertEqual(response["error"]["code"], -32601)
    def test_stdio_subprocess_initializes_lists_tools_and_reads_context(self):
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "stdio-test", "version": "1"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "cs.get_context", "arguments": {"workspace_id": self.workspace_id, "project_id": self.project_id, "current_instruction": "Verify the child process data root"}}},
        ]
        payload = "\n".join(json.dumps(item) for item in requests) + "\n"
        completed = subprocess.run(
            [sys.executable, "-m", "engine.cs_mcp_server", "--workspaces-dir", self.temp.name, "--allow-scope", f"{self.workspace_id}:{self.project_id}"],
            input=payload, text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        responses = [json.loads(line) for line in completed.stdout.splitlines() if line.strip()]
        self.assertEqual([item.get('id') for item in responses], [1, 2, 3])
        self.assertEqual(responses[0]['result']['serverInfo']['name'], 'cs-next-scoped')
        tool_names = {item['name'] for item in responses[1]['result']['tools']}
        self.assertEqual(tool_names, {item['name'] for item in TOOLS})
        context = json.loads(responses[2]['result']['content'][0]['text'])
        self.assertEqual(context["context"]["workspace"]["id"], self.workspace_id)
        self.assertEqual(context["context"]["project"]["id"], self.project_id)
    def test_server_exposes_only_scoped_domain_writes_and_no_shell_or_filesystem_tools(self):
        names = {item["name"] for item in TOOLS}
        self.assertTrue(names)
        self.assertTrue(all(name.startswith("cs.") for name in names))
        self.assertFalse(any(token in name for name in names for token in ("shell", "filesystem", "read_file", "write_file", "delete_file")))
        self.assertTrue({
            "cs.create_edit_project", "cs.update_edit_project", "cs.restore_edit_revision",
            "cs.create_research_claim", "cs.save_creative_treatment",
        }.issubset(names))

    def test_multimodal_analysis_can_be_saved_only_with_complete_sections(self):
        reference = create_reference(
            self.workspace_id, self.project_id, "Multimodal clip",
            source_url="https://example.org/clip", source_type="video",
        )
        update_reference(
            self.workspace_id, self.project_id, reference["id"],
            analysis={"media_inspection": {
                "state": "prepared_for_multimodal_agent",
                "coverage": {"visual": {"frames": []}, "audio": {"state": "no_audio_stream"}},
            }},
        )
        with patch("engine.cs_mcp_server.reference_media_content", return_value=[
            {"type": "text", "text": json.dumps({
                "reference_id": reference["id"],
                "source_url": reference.get("source_url", ""),
                "inspection_fingerprint": _inspection_fingerprint(self.workspace_id, self.project_id, reference["id"]),
                "payload_delivery": {
                    "overall_state": "complete",
                    "visual": {"state": "delivered", "expected_assets": 1, "delivered_assets": 1, "omitted": []},
                    "audio": {"state": "not_applicable", "expected_assets": 0, "delivered_assets": 0, "omitted": []},
                },
            })},
            {"type": "image", "data": "aW1hZ2U=", "mimeType": "image/png"},
        ]):
            inspected = handle_message({
                "jsonrpc": "2.0", "id": 44, "method": "tools/call",
                "params": {"name": "cs.inspect_reference_media", "arguments": {
                    "workspace_id": self.workspace_id, "project_id": self.project_id,
                    "reference_id": reference["id"],
                }},
            }, self.scopes)
        self.assertFalse(inspected["result"]["isError"])
        token_line = next(
            item["text"] for item in inspected["result"]["content"]
            if item.get("type") == "text" and item.get("text", "").startswith("inspection_token: ")
        )
        inspection_token = token_line.split(": ", 1)[1]
        sections = {
            "coverage_and_limitations": {"visual_seconds": 12, "audio_seconds": 12},
            "visual_observations": [{"timestamp_seconds": 1.0, "label": "observation", "detail": "A person enters frame."}],
            "audio_observations": [{"timestamp_seconds": 1.2, "label": "observation", "detail": "A short spoken phrase is audible."}],
            "timeline_and_av_relationship": [{"timestamp_seconds": 1.2, "detail": "Speech overlaps the visible action."}],
            "editing_and_pacing": {"cuts": [], "pacing": "steady"},
            "story_structure_and_delivery": {"stages": ["setup", "reveal"]},
            "interpretations_with_evidence": [{"interpretation": "The entrance functions as a reveal.", "evidence": [1.0]}],
            "unknowns_and_confidence": {"unknowns": [], "confidence": "medium", "reason": "Representative frames only."},
            "transferable_techniques": [{"technique": "Delay the reveal until the subject enters."}],
        }
        non_ascii_token = handle_message({
            "jsonrpc": "2.0", "id": 49, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "token-ñ", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(non_ascii_token["result"]["isError"])
        self.assertIn("inspection_token is required", non_ascii_token["result"]["content"][0]["text"])
        invalid_token = handle_message({
            "jsonrpc": "2.0", "id": 45, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "wrong-token", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(invalid_token["result"]["isError"])
        self.assertIn("Inspect this exact reference", invalid_token["result"]["content"][0]["text"])
        response = handle_message({
            "jsonrpc": "2.0", "id": 47, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": inspection_token, "analysis": sections,
            }},
        }, self.scopes)
        self.assertFalse(response["result"]["isError"], response["result"])
        saved = json.loads(response["result"]["content"][0]["text"])
        self.assertTrue(saved["saved"])
        self.assertEqual(saved["status"], "analyzed")
        self.assertEqual(saved["analysis_state"], "completed_by_agent")
        persisted = get_reference(self.workspace_id, self.project_id, reference["id"])
        self.assertEqual(persisted["analysis"]["media_inspection"]["state"], "prepared_for_multimodal_agent")
        self.assertEqual(persisted["analysis"]["media_inspection"]["semantic_analysis_state"], "completed")
        self.assertEqual(persisted["analysis"]["sections"]["visual_observations"], sections["visual_observations"])
        replay = handle_message({
            "jsonrpc": "2.0", "id": 48, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": inspection_token, "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(replay["result"]["isError"])
        self.assertIn("Inspect this exact reference", replay["result"]["content"][0]["text"])

    def test_multimodal_save_rejects_token_after_reference_url_changes(self):
        reference = create_reference(
            self.workspace_id, self.project_id, "Changed after inspect",
            source_url="https://example.org/old.mp4", source_type="video",
        )
        update_reference(
            self.workspace_id, self.project_id, reference["id"],
            analysis={"media_inspection": {
                "state": "prepared_for_multimodal_agent",
                "semantic_analysis_state": "not_started",
                "source": {"requested_url": "https://example.org/old.mp4"},
                "coverage": {"visual": {"frames": []}, "audio": {"state": "no_audio_stream"}},
            }},
        )
        with patch("engine.cs_mcp_server.reference_media_content", return_value=[
            {"type": "text", "text": json.dumps({
                "reference_id": reference["id"],
                "source_url": reference.get("source_url", ""),
                "inspection_fingerprint": _inspection_fingerprint(self.workspace_id, self.project_id, reference["id"]),
                "payload_delivery": {"overall_state": "complete"},
            })},
            {"type": "image", "data": "aW1hZ2U=", "mimeType": "image/png"},
        ]):
            inspected = handle_message({
                "jsonrpc": "2.0", "id": 441, "method": "tools/call",
                "params": {"name": "cs.inspect_reference_media", "arguments": {
                    "workspace_id": self.workspace_id, "project_id": self.project_id,
                    "reference_id": reference["id"],
                }},
            }, self.scopes)
        token_line = next(
            item["text"] for item in inspected["result"]["content"]
            if item.get("type") == "text" and item.get("text", "").startswith("inspection_token: ")
        )
        token = token_line.split(": ", 1)[1]
        update_reference(
            self.workspace_id, self.project_id, reference["id"],
            source_url="https://example.org/new.mp4",
        )
        sections = {
            "coverage_and_limitations": {"visual": "inspected"},
            "visual_observations": [{"frame": 1, "observation": "A subject is visible."}],
            "audio_observations": {"availability": "no audio stream"},
            "timeline_and_av_relationship": {"unknown": "No audio timeline."},
            "editing_and_pacing": {"observation": "Limited sample."},
            "story_structure_and_delivery": {"unknown": "Insufficient evidence."},
            "interpretations_with_evidence": {"unknown": "No supported inference."},
            "unknowns_and_confidence": {"unknowns": ["Source changed after inspection."]},
            "transferable_techniques": {"unknown": "Insufficient evidence."},
        }
        response = handle_message({
            "jsonrpc": "2.0", "id": 442, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": token, "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("changed after inspection", response["result"]["content"][0]["text"])
        persisted = get_reference(self.workspace_id, self.project_id, reference["id"])
        self.assertEqual(persisted["analysis"]["media_inspection"]["state"], "stale_source")
        self.assertNotIn("sections", persisted["analysis"])

    def test_multimodal_save_rejects_changed_inspection_with_same_url(self):
        reference = create_reference(
            self.workspace_id, self.project_id, "Mutated inspection",
            source_url="https://example.org/same.mp4", source_type="video",
        )
        original = {
            "state": "prepared_for_multimodal_agent",
            "semantic_analysis_state": "not_started",
            "source": {"requested_url": "https://example.org/same.mp4"},
            "source_asset_id": "original-asset",
            "coverage": {"visual": {"frames": []}, "audio": {"state": "no_audio_stream"}},
        }
        update_reference(
            self.workspace_id, self.project_id, reference["id"],
            analysis={"media_inspection": original},
        )
        with patch("engine.cs_mcp_server.reference_media_content", return_value=[
            {"type": "text", "text": json.dumps({
                "reference_id": reference["id"],
                "source_url": reference["source_url"],
                "inspection_fingerprint": _inspection_fingerprint(
                    self.workspace_id, self.project_id, reference["id"]
                ),
                "payload_delivery": {"overall_state": "complete"},
            })},
            {"type": "image", "data": "aW1hZ2U=", "mimeType": "image/png"},
        ]):
            inspected = handle_message({
                "jsonrpc": "2.0", "id": 443, "method": "tools/call",
                "params": {"name": "cs.inspect_reference_media", "arguments": {
                    "workspace_id": self.workspace_id, "project_id": self.project_id,
                    "reference_id": reference["id"],
                }},
            }, self.scopes)
        token_line = next(
            item["text"] for item in inspected["result"]["content"]
            if item.get("type") == "text" and item.get("text", "").startswith("inspection_token: ")
        )
        token = token_line.split(": ", 1)[1]
        changed = {
            **original,
            "source_asset_id": "replacement-asset",
        }
        update_reference(
            self.workspace_id, self.project_id, reference["id"],
            analysis={"media_inspection": changed},
        )
        sections = {
            "coverage_and_limitations": {"visual": "inspected"},
            "visual_observations": [{"frame": 1, "observation": "A subject is visible."}],
            "audio_observations": {"availability": "no audio stream"},
            "timeline_and_av_relationship": {"unknown": "No audio timeline."},
            "editing_and_pacing": {"observation": "Limited sample."},
            "story_structure_and_delivery": {"unknown": "Insufficient evidence."},
            "interpretations_with_evidence": {"unknown": "No supported inference."},
            "unknowns_and_confidence": {"unknowns": ["Inspection changed."]},
            "transferable_techniques": {"unknown": "Insufficient evidence."},
        }
        response = handle_message({
            "jsonrpc": "2.0", "id": 444, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": token, "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("media inspection changed", response["result"]["content"][0]["text"])
        persisted = get_reference(self.workspace_id, self.project_id, reference["id"])
        self.assertNotIn("sections", persisted["analysis"])

    def test_multimodal_analysis_save_rejects_empty_required_sections(self):
        reference = create_reference(self.workspace_id, self.project_id, "Empty analysis", source_type="video")
        required = {
            "coverage_and_limitations": {"visual": "available"},
            "visual_observations": [],
            "audio_observations": {"availability": "unavailable", "reason": "No audio stream."},
            "timeline_and_av_relationship": {"reason": "No overlapping audio/video events."},
            "editing_and_pacing": {"reason": "Insufficient visual coverage."},
            "story_structure_and_delivery": {"reason": "Insufficient visual coverage."},
            "interpretations_with_evidence": {"reason": "No supported interpretation."},
            "unknowns_and_confidence": {"unknowns": ["Visual coverage is limited."]},
            "transferable_techniques": {"reason": "Insufficient evidence."},
        }
        response = handle_message({
            "jsonrpc": "2.0", "id": 50, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": required,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("required analysis sections cannot be empty: visual_observations", response["result"]["content"][0]["text"])

    def test_multimodal_analysis_save_rejects_missing_contract_sections(self):
        reference = create_reference(self.workspace_id, self.project_id, "Incomplete clip", source_type="video")
        response = handle_message({
            "jsonrpc": "2.0", "id": 46, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": {"visual_observations": []},
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("analysis missing required sections", response["result"]["content"][0]["text"])

    def test_partial_visual_coverage_persists_analysis_as_partial(self):
        reference = create_reference(
            self.workspace_id, self.project_id, "Partially sampled clip",
            source_url="https://example.org/partial-clip", source_type="video",
        )
        update_reference(
            self.workspace_id, self.project_id, reference["id"],
            analysis={"media_inspection": {
                "state": "prepared_for_multimodal_agent",
                "coverage": {
                    "visual": {"state": "partial_scene_change_sampling", "frames": []},
                    "audio": {"state": "extracted", "coverage_seconds": 12},
                },
            }},
        )
        inspected = handle_message({
            "jsonrpc": "2.0", "id": 60, "method": "tools/call",
            "params": {"name": "cs.inspect_reference_media", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"],
            }},
        }, self.scopes)
        token_line = next(
            item["text"] for item in inspected["result"]["content"]
            if item.get("type") == "text" and item.get("text", "").startswith("inspection_token: ")
        )
        sections = {
            "coverage_and_limitations": {"visual": "partial", "inspected_ranges": ["0-12s"]},
            "visual_observations": [{"frame": 1, "observation": "A person enters."}],
            "audio_observations": {"availability": "extracted"},
            "timeline_and_av_relationship": {"reason": "Partial coverage limits synchronization."},
            "editing_and_pacing": {"reason": "Partial visual coverage."},
            "story_structure_and_delivery": {"stages": ["setup"]},
            "interpretations_with_evidence": {"reason": "Insufficient complete coverage."},
            "unknowns_and_confidence": {"unknowns": ["Unseen scene changes remain unknown."]},
            "transferable_techniques": {"reason": "No complete technique inferred."},
        }
        response = handle_message({
            "jsonrpc": "2.0", "id": 61, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"],
                "inspection_token": token_line.split(": ", 1)[1],
                "analysis": sections,
            }},
        }, self.scopes)
        self.assertFalse(response["result"]["isError"], response["result"])
        saved = json.loads(response["result"]["content"][0]["text"])
        self.assertEqual(saved["analysis_state"], "partial_by_agent")
        self.assertEqual(saved["semantic_analysis_state"], "partial")
        persisted = get_reference(self.workspace_id, self.project_id, reference["id"])
        self.assertEqual(persisted["analysis"]["analysis_state"], "partial_by_agent")
        self.assertEqual(persisted["analysis"]["media_inspection"]["semantic_analysis_state"], "partial")


    def test_payload_delivery_omission_persists_analysis_as_partial(self):
        reference = create_reference(
            self.workspace_id, self.project_id, "Payload omission clip",
            source_url="https://example.org/payload-omission", source_type="video",
        )
        update_reference(
            self.workspace_id, self.project_id, reference["id"],
            analysis={"media_inspection": {
                "state": "prepared_for_multimodal_agent",
                "coverage": {
                    "visual": {"state": "complete", "frames": [{"asset_id": "frame-omitted"}]},
                    "audio": {"state": "no_audio_stream"},
                },
            }},
        )
        manifest = {
            "reference_id": reference["id"],
            "source_url": reference.get("source_url", ""),
            "inspection_fingerprint": _inspection_fingerprint(self.workspace_id, self.project_id, reference["id"]),
            "payload_delivery": {
                "overall_state": "partial",
                "visual": {
                    "state": "partial", "expected_assets": 1, "delivered_assets": 0,
                    "omitted": [{"asset_id": "frame-omitted", "reason": "unsupported MIME application/octet-stream"}],
                },
                "audio": {"state": "not_applicable", "expected_assets": 0, "delivered_assets": 0, "omitted": []},
            },
        }
        with patch("engine.cs_mcp_server.reference_media_content", return_value=[
            {"type": "text", "text": json.dumps(manifest)},
        ]):
            inspected = handle_message({
                "jsonrpc": "2.0", "id": 62, "method": "tools/call",
                "params": {"name": "cs.inspect_reference_media", "arguments": {
                    "workspace_id": self.workspace_id, "project_id": self.project_id,
                    "reference_id": reference["id"],
                }},
            }, self.scopes)

        token_line = next(
            item["text"] for item in inspected["result"]["content"]
            if item.get("type") == "text" and item.get("text", "").startswith("inspection_token: ")
        )
        sections = {
            "coverage_and_limitations": {"visual": "partial; one frame omitted due unsupported MIME"},
            "visual_observations": {"availability": "unavailable", "reason": "No image payload reached the model."},
            "audio_observations": {"availability": "no_audio_stream"},
            "timeline_and_av_relationship": {"reason": "Visual evidence was not delivered."},
            "editing_and_pacing": {"reason": "Insufficient delivered visual evidence."},
            "story_structure_and_delivery": {"reason": "Insufficient delivered visual evidence."},
            "interpretations_with_evidence": {"reason": "No visual interpretation is supportable."},
            "unknowns_and_confidence": {"unknowns": ["The omitted frame cannot be inspected."], "confidence": "low"},
            "transferable_techniques": {"reason": "No technique inferred from unavailable evidence."},
        }
        saved_response = handle_message({
            "jsonrpc": "2.0", "id": 63, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"],
                "inspection_token": token_line.split(": ", 1)[1],
                "analysis": sections,
            }},
        }, self.scopes)
        self.assertFalse(saved_response["result"]["isError"], saved_response["result"])
        saved = json.loads(saved_response["result"]["content"][0]["text"])
        self.assertEqual(saved["analysis_state"], "partial_by_agent")
        self.assertEqual(saved["semantic_analysis_state"], "partial")
        self.assertEqual(saved["payload_delivery_state"], "partial")
        persisted = get_reference(self.workspace_id, self.project_id, reference["id"])
        self.assertEqual(persisted["analysis"]["media_inspection"]["payload_delivery"]["overall_state"], "partial")

    def test_multimodal_analysis_rejects_observations_without_original_media_locators(self):
        reference = create_reference(
            self.workspace_id, self.project_id, "Unlocated observations",
            source_url="https://example.org/clip.mp4", source_type="video",
        )
        sections = {
            "coverage_and_limitations": {"visual": "complete", "audio": "complete"},
            "visual_observations": [{"label": "observation", "detail": "A person enters the room."}],
            "audio_observations": [{"label": "observation", "detail": "A spoken phrase is audible."}],
            "timeline_and_av_relationship": [{"timestamp_seconds": 1.2, "detail": "Speech overlaps the action."}],
            "editing_and_pacing": {"pacing": "steady"},
            "story_structure_and_delivery": {"stages": ["setup", "reveal"]},
            "interpretations_with_evidence": [{"interpretation": "The entrance is a reveal.", "evidence": ["frame-1"]}],
            "unknowns_and_confidence": {"unknowns": [], "confidence": "medium"},
            "transferable_techniques": [{"technique": "Delay the reveal."}],
        }
        response = handle_message({
            "jsonrpc": "2.0", "id": 70, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("visual_observations[0]", response["result"]["content"][0]["text"])
        self.assertIn("original timestamp/time-range or frame/image locator", response["result"]["content"][0]["text"])

        sections["visual_observations"][0]["frame"] = "frame-1"
        response = handle_message({
            "jsonrpc": "2.0", "id": 71, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("audio_observations[0]", response["result"]["content"][0]["text"])

        sections["audio_observations"][0]["timestamp_seconds"] = 10 ** 400
        response = handle_message({
            "jsonrpc": "2.0", "id": 76, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("audio_observations[0]", response["result"]["content"][0]["text"])

        sections["audio_observations"][0]["timestamp_seconds"] = 601
        response = handle_message({
            "jsonrpc": "2.0", "id": 77, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("audio_observations[0]", response["result"]["content"][0]["text"])

        sections["audio_observations"][0]["timestamp_seconds"] = 2.4
        response = handle_message({
            "jsonrpc": "2.0", "id": 72, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("Inspect this exact reference", response["result"]["content"][0]["text"])

        sections["audio_observations"][0]["timestamp_seconds"] = "2.4 seconds"
        response = handle_message({
            "jsonrpc": "2.0", "id": 74, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("audio_observations[0]", response["result"]["content"][0]["text"])

        sections["audio_observations"][0]["timestamp_seconds"] = -1
        response = handle_message({
            "jsonrpc": "2.0", "id": 75, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("audio_observations[0]", response["result"]["content"][0]["text"])

        sections["audio_observations"][0]["timestamp_seconds"] = 2.4
        sections["interpretations_with_evidence"][0]["evidence"] = []
        response = handle_message({
            "jsonrpc": "2.0", "id": 72, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("interpretations_with_evidence[0]", response["result"]["content"][0]["text"])

        sections["interpretations_with_evidence"][0]["evidence"] = ["frame-1"]
        response = handle_message({
            "jsonrpc": "2.0", "id": 73, "method": "tools/call",
            "params": {"name": "cs.save_reference_media_analysis", "arguments": {
                "workspace_id": self.workspace_id, "project_id": self.project_id,
                "reference_id": reference["id"], "inspection_token": "unused", "analysis": sections,
            }},
        }, self.scopes)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("Inspect this exact reference", response["result"]["content"][0]["text"])

    def test_multimodal_tool_descriptions_require_evidence_provenance(self):
        descriptions = {tool["name"]: tool["description"] for tool in TOOLS}
        inspect = descriptions["cs.inspect_reference_media"]
        save = descriptions["cs.save_reference_media_analysis"]
        for phrase in (
            "actual returned image/audio payloads",
            "timestamp or time-range locators",
            "modality/evidence",
            "partially inspected",
            "never invent",
        ):
            self.assertIn(phrase, inspect)
        for phrase in (
            "timestamp/time-range locators",
            "modality/evidence",
            "absent/unavailable",
            "fabricating content",
        ):
            self.assertIn(phrase, save)

if __name__ == "__main__":
    unittest.main()