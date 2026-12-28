"""Integration tests for the authenticated local HTTP Bridge."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlencode

from engine.assets import import_asset
from engine.content import create_content
from engine.projects import create_project
from engine.workspaces import create_workspace

from engine.bridge import dispatch, make_handler


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.previous_data_dir = os.environ.get("CSNEXT_WORKSPACES_DIR")
        self.previous_import_dir = os.environ.get("CSNEXT_IMPORT_DIR")
        os.environ["CSNEXT_WORKSPACES_DIR"] = self.temp.name
        self.import_dir = Path(self.temp.name) / "import-staging"
        self.import_dir.mkdir()
        os.environ["CSNEXT_IMPORT_DIR"] = str(self.import_dir)
        self.token = "test-token-that-is-long-enough-for-bridge"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.token))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        if self.previous_data_dir is None:
            os.environ.pop("CSNEXT_WORKSPACES_DIR", None)
        else:
            os.environ["CSNEXT_WORKSPACES_DIR"] = self.previous_data_dir
        if self.previous_import_dir is None:
            os.environ.pop("CSNEXT_IMPORT_DIR", None)
        else:
            os.environ["CSNEXT_IMPORT_DIR"] = self.previous_import_dir
        self.temp.cleanup()

    def _ffmpeg(self, *args):
        import shutil
        import subprocess
        binary = os.environ.get("CSNEXT_FFMPEG") or shutil.which("ffmpeg")
        if not binary or not os.path.isfile(binary):
            self.skipTest("FFmpeg nyata tidak tersedia di lingkungan ini")
        if not os.environ.get("CSNEXT_FFPROBE") and not shutil.which("ffprobe"):
            self.skipTest("FFprobe nyata tidak tersedia di lingkungan ini")
        subprocess.run([binary, "-hide_banner", "-loglevel", "error", "-y", *args], check=True)

    def test_bridge_builds_edit_project_from_scene_plan_and_lists_builds(self):
        from engine.planning import create_plan
        workspace = create_workspace("Bridge Build Workspace")
        project = create_project(workspace["id"], "Bridge Build Project")
        video_source = Path(self.temp.name) / "v.mp4"
        self._ffmpeg("-f", "lavfi", "-i", "color=c=red:s=160x90:d=2:r=10",
                     "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video_source))
        video = import_asset(workspace["id"], project["id"], str(video_source),
                            "v.mp4", asset_type="video")
        plan = create_plan(
            workspace["id"], project["id"],
            concept={"angle": "Bridge test", "duration_seconds": 10},
            scenes=[
                {"title": "One", "duration_seconds": 2, "asset_ids": [video["id"]],
                 "media_requirements": [{"media_type": "video", "description": "One",
                                         "asset_assignment": video["id"],
                                         "rights_constraints": "approved"}]},
                {"title": "Two", "duration_seconds": 3, "asset_ids": [video["id"]],
                 "media_requirements": [{"media_type": "video", "description": "Two",
                                         "asset_assignment": video["id"],
                                         "rights_constraints": "approved"}]},
            ],
        )
        built = dispatch("editing.project.from_scene_plan", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "data": {"edit_title": "Bridge scene cut", "scene_plan_revision": plan["revision"]},
        })
        self.assertEqual(built["scene_plan"]["scene_count"], 2)
        self.assertEqual(len(built["data"]["tracks"]), 1)
        tracks = built["data"]["tracks"]
        self.assertEqual(tracks[0]["track_type"], "video")
        self.assertEqual(len(tracks[0]["clips"]), 2)
        self.assertEqual(built["build"]["build_count"], 1)
        self.assertEqual(built["build"]["totals"]["accepted"], 4)

        audio_source = Path(self.temp.name) / "tone.mp3"
        self._ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                     "-c:a", "libmp3lame", str(audio_source))
        audio_asset = import_asset(
            workspace["id"], project["id"], str(audio_source), "tone.mp3", asset_type="audio",
        )
        edited = dispatch("editing.project.update", {
            "workspace_id": workspace["id"], "project_id": project["id"], "id": built["id"],
            "data": {"deliverable_type": "video", "tracks": [
                {"name": "Visual", "track_type": "video", "muted": False,
                 "locked": False, "order": 0,
                 "clips": [{"clip_type": "video", "asset_id": video["id"],
                            "start_ms": 0, "duration_ms": 1000, "source_in_ms": 0,
                            "source_out_ms": 1000}]},
                {"name": "Audio", "track_type": "audio", "muted": False,
                 "locked": False, "order": 1,
                 "clips": [{"clip_type": "audio", "asset_id": audio_asset["id"],
                            "start_ms": 0, "duration_ms": 1000, "source_in_ms": 0,
                            "source_out_ms": 1000}]},
            ]},
        })
        self.assertEqual(edited["revision"], 2)

        rendered = dispatch("render.timeline", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "edit_project_id": edited["id"],
        })
        self.assertTrue(rendered["qc"]["passed"])
        self.assertTrue(rendered["audio_included"])
        verified = dispatch("render.timeline.verify", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "id": rendered["id"],
        })
        self.assertTrue(verified["verified"])
        self.assertFalse(verified["stale"])
        self.assertTrue(verified["audio_included"])

        listed = dispatch("editing.project.builds.list", {
            "workspace_id": workspace["id"], "project_id": project["id"], "id": built["id"],
        })
        self.assertEqual(len(listed["builds"]), 1)
        self.assertEqual(listed["builds"][0]["manifest"]["totals"]["scenes"], 2)

        # A stale plan revision is rejected by the build action.
        with self.assertRaises(Exception) as raised:
            dispatch("editing.project.from_scene_plan", {
                "workspace_id": workspace["id"], "project_id": project["id"],
                "data": {"edit_title": "Stale", "scene_plan_revision": plan["revision"] - 1},
            })
        self.assertIn("revisi", str(raised.exception).lower())

    def test_bridge_renders_audio_only_deliverable(self):
        workspace = create_workspace("Bridge Audio Workspace")
        project = create_project(workspace["id"], "Bridge Audio Project")
        audio_source = Path(self.temp.name) / "voice.mp3"
        self._ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                     "-c:a", "libmp3lame", str(audio_source))
        audio = import_asset(workspace["id"], project["id"], str(audio_source),
                            "voice.mp3", asset_type="audio")
        created = dispatch("editing.project.create", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "title": "Audio cut",
            "data": {"deliverable_type": "audio", "tracks": [
                {"name": "Audio", "track_type": "audio", "order": 0,
                 "clips": [{"clip_type": "audio", "asset_id": audio["id"],
                            "start_ms": 0, "duration_ms": 2000}]},
            ]},
        })
        rendered = dispatch("render.timeline", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "edit_project_id": created["id"], "output_kind": "audio",
        })
        self.assertTrue(rendered["qc"]["passed"])
        self.assertEqual(rendered["deliverable_type"], "audio")
        self.assertEqual(rendered["output"]["asset_type"], "audio")

    def request(self, payload, *, token=None):
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        request = Request(
            self.base + "/v1/execute",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=30) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_media_verify_file_option_requires_a_json_boolean(self):
        from unittest.mock import patch
        from engine.workspaces import WorkspaceError

        with patch("engine.bridge.get_asset", return_value={"id": "asset"}) as get_asset:
            result = dispatch("media.get", {
                "workspace_id": "workspace", "project_id": "project",
                "id": "asset", "verify_file": True,
            })
        self.assertEqual(result["id"], "asset")
        self.assertTrue(get_asset.call_args.kwargs["verify_file"])

        with patch("engine.bridge.get_asset") as get_asset:
            with self.assertRaisesRegex(WorkspaceError, "verify_file.*boolean"):
                dispatch("media.get", {
                    "workspace_id": "workspace", "project_id": "project",
                    "id": "asset", "verify_file": "false",
                })
            get_asset.assert_not_called()

        with patch("engine.bridge.get_workspace_asset", return_value={"id": "asset"}) as get_asset:
            result = dispatch("workspace_media.get", {
                "workspace_id": "workspace", "id": "asset", "verify_file": False,
            })
        self.assertEqual(result["id"], "asset")
        self.assertFalse(get_asset.call_args.kwargs["verify_file"])

        with patch("engine.bridge.get_workspace_asset") as get_asset:
            with self.assertRaisesRegex(WorkspaceError, "verify_file.*boolean"):
                dispatch("workspace_media.get", {
                    "workspace_id": "workspace", "id": "asset", "verify_file": 1,
                })
            get_asset.assert_not_called()

    def test_reference_analyze_text_persists_signals_and_returns_agent_prompt(self):
        workspace = create_workspace("Reference Analysis")
        project = create_project(workspace["id"], "Comedy Reference")
        reference = dispatch("reference.create", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "title": "Comedy clip", "source_url": "https://example.org/clip",
            "source_type": "video",
        })
        result = dispatch("reference.analyze_text", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "id": reference["id"],
            "text": "POV: when everything goes wrong. Yeah right, wkwk, meme.",
            "transcript_supplied": True,
        })
        profile = result["reference"]["analysis"]["text_profile"]
        self.assertIn("humor", profile["lexical_signals"])
        self.assertIn("sarcasm_irony", profile["lexical_signals"])
        self.assertIn("meme_culture", profile["lexical_signals"])
        self.assertEqual(result["reference"]["analysis"]["semantic_analysis"]["state"], "awaiting_agent")
        self.assertIn("REFERENCE MATERIAL JSON", result["analysis_prompt"])
        self.assertIn("sarkasme", result["analysis_prompt"])

    def test_reference_analyze_text_rejects_non_boolean_transcript_flag(self):
        workspace = create_workspace("Reference Analysis Validation")
        project = create_project(workspace["id"], "Validation")
        reference = dispatch("reference.create", {
            "workspace_id": workspace["id"], "project_id": project["id"], "title": "Source",
        })
        from engine.workspaces import WorkspaceError
        with self.assertRaisesRegex(WorkspaceError, "boolean"):
            dispatch("reference.analyze_text", {
                "workspace_id": workspace["id"], "project_id": project["id"],
                "id": reference["id"], "text": "Some text", "transcript_supplied": "true",
            })

    def test_authenticated_workspace_media_upload_streams_file_into_library(self):
        from engine.workspace_assets import get_workspace_asset

        workspace = create_workspace("Media Upload HTTP")
        payload = b"CS-next streamed media upload"
        query = urlencode({
            "workspace_id": workspace["id"],
            "title": "Source notes",
            "asset_type": "document",
            "filename": "source-notes.txt",
        })
        request = Request(
            self.base + "/v1/media/upload?" + query,
            data=payload,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/octet-stream",
            },
            method="PUT",
        )
        with urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            result = json.loads(response.read().decode("utf-8"))
        asset = result["data"]
        self.assertEqual(asset["title"], "Source notes")
        self.assertEqual(asset["rights_state"], "unknown")
        self.assertEqual(asset["size_bytes"], len(payload))
        verified = get_workspace_asset(workspace["id"], asset["id"], verify_file=True)
        self.assertEqual(verified["sha256"], hashlib.sha256(payload).hexdigest())

    def test_requires_bearer_token(self):
        status, payload = self.request({"action": "workspace.list", "input": {}})
        self.assertEqual(status, 401)
        self.assertFalse(payload["ok"])

    def test_authenticated_export_download_returns_markdown_and_manifest(self):
        workspace = create_workspace("Export HTTP")
        project = create_project(workspace["id"], "Export HTTP Project")
        content = create_content(
            workspace["id"],
            project["id"],
            "HTTP export",
            content_type="article",
            body="Authenticated export body.",
            status="approved",
        )
        status, payload = self.request({
            "action": "export.create",
            "input": {
                "workspace_id": workspace["id"],
                "project_id": project["id"],
                "id": content["id"],
            },
        }, token=self.token)
        self.assertEqual(status, 200)
        export_id = payload["data"]["id"]
        query = urlencode({
            "workspace_id": workspace["id"],
            "project_id": project["id"],
            "export_id": export_id,
            "file": "content.md",
        })
        request = Request(
            self.base + "/v1/export/download?" + query,
            headers={"Authorization": f"Bearer {self.token}"},
            method="GET",
        )
        with urlopen(request, timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "text/markdown")
            data = response.read()
        self.assertIn(b"Authenticated export body.", data)

    def test_authenticated_handoff_archive_download_returns_zip(self):
        workspace = create_workspace("Handoff HTTP")
        project = create_project(workspace["id"], "Handoff HTTP Project")
        content = create_content(
            workspace["id"], project["id"], "Approved handoff",
            content_type="social_post", body="Ready for manual upload.",
            status="approved",
        )
        account = dispatch("workspace_account.create", {
            "workspace_id": workspace["id"], "platform": "YouTube",
            "display_name": "Handoff Channel", "handle": "@handoff",
        })
        dispatch("project.account.link", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "id": account["id"],
        })
        status, payload = self.request({
            "action": "publication.export_handoff",
            "input": {
                "workspace_id": workspace["id"], "project_id": project["id"],
                "id": content["id"], "platform": "YouTube",
                "account_id": account["id"],
            },
        }, token=self.token)
        self.assertEqual(status, 200)
        export_id = payload["data"]["id"]
        query = urlencode({
            "workspace_id": workspace["id"], "project_id": project["id"],
            "export_id": export_id, "file": "handoff.zip",
        })
        request = Request(
            self.base + "/v1/export/download?" + query,
            headers={"Authorization": f"Bearer {self.token}"},
            method="GET",
        )
        with urlopen(request, timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "application/zip")
            archive = response.read()
        self.assertTrue(archive.startswith(b"PK"))

    def test_health_endpoint_requires_authentication(self):
        request = Request(self.base + "/v1/health", method="GET")
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=3)
        self.assertEqual(raised.exception.code, 401)

        request = Request(
            self.base + "/v1/health",
            headers={"Authorization": f"Bearer {self.token}"},
            method="GET",
        )
        with urlopen(request, timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
        self.assertTrue(payload["bridge_ready"])
        self.assertFalse(payload["product_ready"])

    def test_capabilities_endpoint_distinguishes_bridge_from_product_readiness(self):
        request = Request(
            self.base + "/v1/capabilities",
            headers={"Authorization": f"Bearer {self.token}"},
            method="GET",
        )
        with urlopen(request, timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
        self.assertIn("workspace.create", payload["data"]["domain_operations"])
        self.assertTrue(payload["data"]["implemented"]["local_persistence"])
        self.assertTrue(payload["data"]["implemented"]["workspace_reference_library"])
        self.assertTrue(payload["data"]["implemented"]["project_reference_linking"])
        self.assertTrue(payload["data"]["implemented"]["workspace_media_library"])
        self.assertTrue(payload["data"]["implemented"]["project_media_linking"])
        self.assertTrue(payload["data"]["implemented"]["workspace_gallery_index"])
        self.assertTrue(payload["data"]["implemented"]["workspace_knowledge_library"])
        self.assertTrue(payload["data"]["implemented"]["project_knowledge_linking"])
        self.assertTrue(payload["data"]["implemented"]["planning_revision_history"])
        self.assertTrue(payload["data"]["implemented"]["independent_creative_artifacts"])
        self.assertTrue(payload["data"]["implemented"]["legacy_planning_migration"])
        self.assertIn("workspace_knowledge.create", payload["data"]["domain_operations"])
        self.assertIn("gallery.list", payload["data"]["domain_operations"])
        self.assertIn("media.download", payload["data"]["domain_operations"])
        self.assertTrue(payload["data"]["implemented"]["authenticated_media_download"])
        self.assertTrue(payload["data"]["implemented"]["authenticated_export_download"])
        self.assertIn("publication.prepare", payload["data"]["domain_operations"])
        self.assertTrue(payload["data"]["implemented"]["manual_publication_handoff"])
        self.assertIn("planning.revisions.list", payload["data"]["domain_operations"])
        self.assertIn("planning.revision.restore", payload["data"]["domain_operations"])
        self.assertIn("artifact.create", payload["data"]["domain_operations"])
        self.assertIn("artifact.versions.list", payload["data"]["domain_operations"])
        self.assertIn("artifact.version.restore", payload["data"]["domain_operations"])
        self.assertIn("planning.migrate_legacy", payload["data"]["domain_operations"])
        self.assertTrue(payload["data"]["implemented"]["research_source_quality_assessment"])
        self.assertTrue(payload["data"]["implemented"]["research_source_independence_assessment"])
        self.assertTrue(payload["data"]["implemented"]["research_independent_fact_verification"])
        self.assertNotIn("research_source_quality_assessment", payload["data"]["not_implemented"])
        self.assertNotIn("research_independent_fact_verification", payload["data"]["not_implemented"])
        self.assertTrue(payload["data"]["not_implemented"]["research_publisher_reputation_assessment"])
        self.assertTrue(payload["data"]["implemented"]["cybara_agent_execution"])
        self.assertNotIn("cybara_agent_execution", payload["data"]["not_implemented"])
        self.assertTrue(payload["data"]["implemented"]["media_rendering_and_editing"])
        self.assertTrue(payload["data"]["implemented"]["binary_media_export"])
        self.assertTrue(payload["data"]["implemented"]["text_export_generation"])
        self.assertTrue(payload["data"]["implemented"]["text_export_verification"])
        self.assertIn("export.create", payload["data"]["domain_operations"])
        self.assertIn("export.verify", payload["data"]["domain_operations"])
        self.assertNotIn("export_generation", payload["data"]["not_implemented"])


    def test_legacy_planning_migration_is_available_through_http(self):
        def post(action, payload):
            status, response = self.request({"action": action, "input": payload}, token=self.token)
            self.assertEqual(status, 200, response)
            self.assertTrue(response["ok"], response)
            return response["data"]

        workspace = post("workspace.create", {"name": "Migration Bridge"})
        project = post("project.create", {"workspace_id": workspace["id"], "title": "Legacy"})
        post("planning.create", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "concept": {"angle": "Migrated through Bridge"},
            "script": [{"label": "Hook", "text": "A real opening."}],
            "scenes": [{"title": "Opening", "narration": "A real opening."}],
        })
        first = post("planning.migrate_legacy", {
            "workspace_id": workspace["id"], "project_id": project["id"],
        })
        second = post("planning.migrate_legacy", {
            "workspace_id": workspace["id"], "project_id": project["id"],
        })
        self.assertEqual(first["artifacts"], second["artifacts"])
        self.assertEqual(first["state"], "completed")
        self.assertEqual(len(post("artifact.list", {
            "workspace_id": workspace["id"], "project_id": project["id"],
        })["artifacts"]), 3)

    def test_workspace_and_project_flow_through_http(self):
        status, created = self.request({
            "action": "workspace.create",
            "input": {"name": "Studio Uji", "dna": {"tone": "jelas"}},
        }, token=self.token)
        self.assertEqual(status, 200)
        self.assertTrue(created["ok"])
        workspace_id = created["data"]["id"]

        status, project = self.request({
            "action": "project.create",
            "input": {"workspace_id": workspace_id, "title": "Video Uji", "brief": "Uji alur lokal"},
        }, token=self.token)
        self.assertEqual(status, 200)
        project_id = project["data"]["id"]

        status, listing = self.request({
            "action": "project.list",
            "input": {"workspace_id": workspace_id},
        }, token=self.token)
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in listing["data"]["projects"]], [project_id])

    @patch("engine.source_capture.capture_source")
    def test_source_evidence_and_saved_script_flow_through_http(self, capture_source):
        source_text = "The captured source contains this exact passage."
        capture_source.return_value = {
            "text": source_text,
            "text_sha256": hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            "capture_state": "captured",
        }

        def post(action, payload):
            status, response = self.request(
                {"action": action, "input": payload}, token=self.token,
            )
            self.assertEqual(status, 200, response)
            self.assertTrue(response["ok"], response)
            return response["data"]

        workspace = post("workspace.create", {"name": "Studio Uji"})
        project = post("project.create", {
            "workspace_id": workspace["id"],
            "title": "Naskah Uji",
            "brief": "Buat draf dari sumber publik.",
        })
        reference = post("reference.create", {
            "workspace_id": workspace["id"],
            "project_id": project["id"],
            "title": "Sumber utama",
            "source_url": "https://example.org/source",
        })
        research = post("research.create", {
            "workspace_id": workspace["id"],
            "project_id": project["id"],
            "claim": "Klaim yang perlu diperiksa.",
            "reference_ids": [reference["id"]],
            "verdict": "unverified",
        })
        capture = post("research.capture_source", {
            "workspace_id": workspace["id"],
            "project_id": project["id"],
            "id": research["id"],
            "reference_id": reference["id"],
        })
        evidence = post("research.evidence.add", {
            "workspace_id": workspace["id"],
            "project_id": project["id"],
            "id": research["id"],
            "reference_id": reference["id"],
            "quote": "exact passage",
            "relation": "context",
        })
        plan_input = {
            "workspace_id": workspace["id"],
            "project_id": project["id"],
            "concept": {"angle": "Jelaskan konteks klaim"},
            "script": [{"label": "Draf", "text": "Naskah yang ditulis pengguna."}],
        }
        post("planning.save", plan_input)
        plan_input["script"] = [{"label": "Draf", "text": "Naskah yang diperbarui."}]
        post("planning.save", plan_input)

        saved_research = post("research.get", {
            "workspace_id": workspace["id"],
            "project_id": project["id"],
            "id": research["id"],
        })
        saved_plan = post("planning.get", {
            "workspace_id": workspace["id"],
            "project_id": project["id"],
        })
        self.assertEqual(capture["capture_state"], "captured")
        self.assertEqual(evidence["relation"], "context")
        self.assertEqual(evidence["locator"]["start"], source_text.index("exact passage"))
        self.assertEqual(saved_research["verification_state"], "assessment_only")
        self.assertEqual(saved_research["evidence"][0]["quote"], "exact passage")
        self.assertEqual(saved_plan["script"][0]["text"], "Naskah yang diperbarui.")
        self.assertEqual(saved_plan["revision"], 2)

    def test_partial_metadata_patch_operations_through_http(self):
        status, created = self.request({
            "action": "workspace.create",
            "input": {"name": "Patch HTTP", "dna": {
                "voice": "direct", "audience": {"region": "ID", "age": "adult"},
                "custom": {"retain": True},
            }},
        }, token=self.token)
        self.assertEqual(status, 200)
        workspace_id = created["data"]["id"]

        status, patched = self.request({
            "action": "workspace.patch_dna",
            "input": {"workspace_id": workspace_id, "patch": {
                "audience": {"region": "SEA"}, "new_rule": "cite sources",
            }},
        }, token=self.token)
        self.assertEqual(status, 200)
        self.assertEqual(patched["data"]["dna"], {
            "voice": "direct", "audience": {"region": "SEA", "age": "adult"},
            "custom": {"retain": True}, "new_rule": "cite sources",
        })

        status, project = self.request({
            "action": "project.create",
            "input": {"workspace_id": workspace_id, "title": "Patch Project",
                "creative_overrides": {"format": "vertical", "rules": {"captions": True, "tone": "calm"}}},
        }, token=self.token)
        self.assertEqual(status, 200)
        project_id = project["data"]["id"]

        status, patched_project = self.request({
            "action": "project.patch_overrides",
            "input": {"workspace_id": workspace_id, "project_id": project_id,
                "patch": {"rules": {"tone": "neutral"}, "new_flag": True}},
        }, token=self.token)
        self.assertEqual(status, 200)
        self.assertEqual(patched_project["data"]["creative_overrides"], {
            "format": "vertical", "rules": {"captions": True, "tone": "neutral"},
            "new_flag": True,
        })

        status, removed = self.request({
            "action": "project.patch_overrides",
            "input": {"workspace_id": workspace_id, "project_id": project_id,
                "patch": {"rules": {"captions": None}}},
        }, token=self.token)
        self.assertEqual(status, 200)
        self.assertEqual(removed["data"]["creative_overrides"]["rules"], {"tone": "neutral"})

    def test_workspace_media_library_and_project_links_through_http(self):
        def post(action, payload):
            status, response = self.request(
                {"action": action, "input": payload}, token=self.token
            )
            self.assertEqual(status, 200, response)
            self.assertTrue(response["ok"], response)
            return response["data"]

        source = self.import_dir / "shared.mp4"
        source.write_bytes(b"bridge-shared-media")
        outside = Path(self.temp.name) / "outside.mp4"
        outside.write_bytes(b"must-not-be-imported")
        workspace = post("workspace.create", {"name": "Media Workspace"})
        wid = workspace["id"]
        status, rejected_import = self.request({
            "action": "workspace_media.import",
            "input": {
                "workspace_id": wid, "source_path": str(outside),
                "title": "Outside", "asset_type": "video",
            },
        }, token=self.token)
        self.assertEqual(status, 400)
        self.assertIn("di luar direktori staging", rejected_import["error"])
        project_a = post("project.create", {"workspace_id": wid, "title": "Project A"})
        project_b = post("project.create", {"workspace_id": wid, "title": "Project B"})
        asset = post("workspace_media.import", {
            "workspace_id": wid, "source_path": str(source),
            "title": "Shared footage", "asset_type": "video",
        })
        self.assertEqual(post("workspace_media.list", {"workspace_id": wid})["assets"][0]["id"], asset["id"])

        for project in (project_a, project_b):
            linked = post("project.media.link", {
                "workspace_id": wid, "project_id": project["id"], "id": asset["id"],
            })
            self.assertEqual(linked["asset"]["id"], asset["id"])
            listed = post("media.list", {
                "workspace_id": wid, "project_id": project["id"], "asset_type": "video",
            })
            self.assertEqual(listed["assets"][0]["id"], asset["id"])
            fetched = post("media.get", {
                "workspace_id": wid, "project_id": project["id"],
                "id": asset["id"], "verify_file": True,
            })
            self.assertEqual(fetched["sha256"], asset["sha256"])

        content = post("content.create", {
            "workspace_id": wid, "project_id": project_a["id"],
            "title": "Draft video", "content_type": "video",
            "media_asset_ids": [asset["id"]],
        })
        gallery = post("gallery.list", {"workspace_id": wid})
        self.assertEqual(
            {item["resource_id"] for item in gallery["items"]},
            {asset["id"], content["id"]},
        )
        status, blocked = self.request({
            "action": "project.media.unlink",
            "input": {"workspace_id": wid, "project_id": project_a["id"], "id": asset["id"]},
        }, token=self.token)
        self.assertEqual(status, 400)
        self.assertIn("masih dipakai Content", blocked["error"])

        self.assertTrue(post("project.media.unlink", {
            "workspace_id": wid, "project_id": project_b["id"], "id": asset["id"],
        })["unlinked"])
        self.assertEqual(post("workspace_media.get", {
            "workspace_id": wid, "id": asset["id"], "verify_file": True,
        })["sha256"], asset["sha256"])

    def test_independent_creative_artifacts_through_http(self):
        def post(action, payload):
            status, response = self.request({"action": action, "input": payload}, token=self.token)
            self.assertEqual(status, 200, response)
            self.assertTrue(response["ok"], response)
            return response["data"]

        workspace = post("workspace.create", {"name": "Artifact API"})
        wid = workspace["id"]
        project = post("project.create", {"workspace_id": wid, "title": "Campaign"})
        pid = project["id"]
        concept = post("artifact.create", {
            "workspace_id": wid, "project_id": pid, "artifact_type": "concept",
            "title": "Candidate A", "data": {"angle": "Evidence-led story"},
        })
        script = post("artifact.create", {
            "workspace_id": wid, "project_id": pid, "artifact_type": "script",
            "title": "Script A", "concept_id": concept["id"],
            "data": [{"label": "Hook", "text": "A factual opening line."}],
        })
        scenes = post("artifact.create", {
            "workspace_id": wid, "project_id": pid, "artifact_type": "scene_plan",
            "title": "Scene plan A", "concept_id": concept["id"], "script_id": script["id"],
            "data": [{"title": "Opening", "visual_direction": "Archival montage"}],
        })
        self.assertEqual(scenes["script_id"], script["id"])
        self.assertEqual(scenes["script_version"], 1)
        self.assertEqual(
            len(post("artifact.list", {"workspace_id": wid, "project_id": pid})["artifacts"]),
            3,
        )
        updated = post("artifact.update", {
            "workspace_id": wid, "project_id": pid, "id": script["id"],
            "data": [{"label": "Hook", "text": "A revised factual opening."}],
        })
        self.assertEqual(updated["version"], 2)
        old_version = post("artifact.version.get", {
            "workspace_id": wid, "project_id": pid, "id": script["id"], "version": 1,
        })
        self.assertEqual(old_version["data"][0]["text"], "A factual opening line.")
        restored_script = post("artifact.version.restore", {
            "workspace_id": wid, "project_id": pid, "id": script["id"], "version": 1,
        })
        self.assertEqual(restored_script["version"], 3)
        self.assertEqual(restored_script["data"][0]["text"], "A factual opening line.")
        script_deliverable = post("content.create", {
            "workspace_id": wid, "project_id": pid, "title": "Canonical script",
            "content_type": "script", "source_artifact_id": script["id"],
        })
        self.assertEqual(script_deliverable["body"], "")
        self.assertEqual(script_deliverable["source_artifact_id"], script["id"])
        self.assertEqual(script_deliverable["source_artifact_version"], 3)
        post("artifact.transition", {
            "workspace_id": wid, "project_id": pid, "id": concept["id"], "status": "selected",
        })
        self.assertEqual(
            post("artifact.get", {"workspace_id": wid, "project_id": pid, "id": concept["id"]})["status"],
            "selected",
        )


    def test_workspace_reference_can_flow_into_project_research_through_bridge(self):
        def post(action, payload):
            status, response = self.request({"action": action, "input": payload}, token=self.token)
            self.assertEqual(status, 200, response)
            self.assertTrue(response["ok"], response)
            return response["data"]

        workspace = post("workspace.create", {"name": "Shared evidence"})
        project = post("project.create", {"workspace_id": workspace["id"], "title": "Research"})
        reference = post("workspace_reference.create", {
            "workspace_id": workspace["id"], "title": "Shared source",
            "source_url": "https://example.org/source", "source_type": "article",
        })
        post("project.reference.link", {
            "workspace_id": workspace["id"], "project_id": project["id"], "id": reference["id"],
        })
        project_references = post("reference.list", {
            "workspace_id": workspace["id"], "project_id": project["id"],
        })["references"]
        self.assertIn(reference["id"], [item["id"] for item in project_references])
        self.assertEqual(
            next(item for item in project_references if item["id"] == reference["id"])["source_scope"],
            "workspace_library",
        )
        research = post("research.create", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "claim": "A claim backed by shared evidence",
            "reference_ids": [reference["id"]], "verdict": "supported",
        })
        self.assertEqual(research["reference_ids"], [reference["id"]])

    def test_unknown_action_is_not_executable(self):
        status, payload = self.request({"action": "filesystem.delete", "input": {}}, token=self.token)
        self.assertEqual(status, 404)
        self.assertFalse(payload["ok"])

    def test_dispatch_rejects_unknown_action(self):
        with self.assertRaises(LookupError):
            dispatch("shell.execute", {})

    def test_token_must_be_long_enough(self):
        with self.assertRaises(ValueError):
            make_handler("short")


    def test_complete_content_workflow_through_http_and_persistence(self):
        def post(action, payload):
            status, response = self.request(
                {"action": action, "input": payload}, token=self.token
            )
            self.assertEqual(status, 200, response)
            self.assertTrue(response["ok"], response)
            return response["data"]

        workspace = post("workspace.create", {
            "name": "Studio E2E", "dna": {"voice": "jelas", "audience": "umum"}
        })
        wid = workspace["id"]
        project = post("project.create", {
            "workspace_id": wid, "title": "Video E2E", "brief": "Buat video berbasis bukti"
        })
        pid = project["id"]

        reference = post("workspace_reference.create", {
            "workspace_id": wid, "title": "Laporan sumber",
            "source_url": "https://example.org/report", "source_type": "article",
            "notes": "Sumber untuk klaim utama",
        })
        post("project.reference.link", {
            "workspace_id": wid, "project_id": pid, "id": reference["id"],
        })
        workspace_references = post("workspace_reference.list", {"workspace_id": wid})
        self.assertEqual([item["id"] for item in workspace_references["references"]], [reference["id"]])

        second_project = post("project.create", {
            "workspace_id": wid, "title": "Project Kedua", "brief": "Gunakan sumber Workspace yang sama"
        })
        linked = post("project.reference.link", {
            "workspace_id": wid, "project_id": second_project["id"], "id": reference["id"],
        })
        self.assertEqual(linked["reference"]["id"], reference["id"])
        self.assertEqual(
            post("reference.list", {"workspace_id": wid, "project_id": second_project["id"]})["references"][0]["id"],
            reference["id"],
        )
        self.assertTrue(post("project.reference.unlink", {
            "workspace_id": wid, "project_id": second_project["id"], "id": reference["id"],
        })["unlinked"])
        self.assertEqual(
            post("reference.list", {"workspace_id": wid, "project_id": second_project["id"]})["references"],
            [],
        )

        research = post("research.create", {
            "workspace_id": wid, "project_id": pid,
            "claim": "Klaim yang diverifikasi",
            "assessment": "Didukung oleh laporan sumber",
            "reference_ids": [reference["id"]], "verdict": "supported",
        })
        status, blocked_unlink = self.request({
            "action": "project.reference.unlink",
            "input": {"workspace_id": wid, "project_id": pid, "id": reference["id"]},
        }, token=self.token)
        self.assertEqual(status, 400)
        self.assertIn("masih dipakai Research", blocked_unlink["error"])

        knowledge = post("workspace_knowledge.create", {
            "workspace_id": wid, "title": "Temuan terverifikasi",
            "statement": "Kesimpulan yang didukung sumber.",
            "source_reference_ids": [reference["id"]], "status": "accepted",
            "provenance": {"project_id": pid, "research_id": research["id"]},
        })
        self.assertEqual(
            post("workspace_knowledge.list", {"workspace_id": wid, "status": "accepted"})["knowledge"][0]["id"],
            knowledge["id"],
        )
        post("project.knowledge.link", {
            "workspace_id": wid, "project_id": pid, "id": knowledge["id"],
        })

        plan = post("planning.create", {
            "workspace_id": wid, "project_id": pid,
            "concept": {"angle": "Penjelasan berbasis bukti"},
            "script": [{"label": "Hook", "text": "Pertanyaan pembuka"}],
            "scenes": [{"title": "Pembuka", "visual_direction": "Tampilkan konteks"}],
        })
        self.assertEqual(plan["revision"], 1)
        revised_plan = post("planning.update", {
            "workspace_id": wid, "project_id": pid,
            "concept": {"angle": "Sudut revisi berbasis bukti"},
        })
        self.assertEqual(revised_plan["revision"], 2)
        self.assertEqual(
            post("planning.revision.get", {
                "workspace_id": wid, "project_id": pid, "revision": 1,
            })["concept"]["angle"],
            "Penjelasan berbasis bukti",
        )
        self.assertEqual(
            [item["revision"] for item in post("planning.revisions.list", {
                "workspace_id": wid, "project_id": pid,
            })["revisions"]],
            [2, 1],
        )
        restored_plan = post("planning.revision.restore", {
            "workspace_id": wid, "project_id": pid, "revision": 1,
        })
        self.assertEqual(restored_plan["revision"], 3)
        self.assertEqual(restored_plan["concept"]["angle"], "Penjelasan berbasis bukti")
        content = post("content.create", {
            "workspace_id": wid, "project_id": pid,
            "title": "Naskah video E2E", "content_type": "video",
            "body": "Naskah yang dapat ditinjau pengguna",
            "status": "draft",
            "platform_variants": [{"platform": "YouTube", "format": "16:9"}],
        })
        publication = post("publication.add", {
            "workspace_id": wid, "project_id": pid, "id": content["id"],
            "platform": "YouTube", "account_label": "Akun utama", "status": "draft",
        })

        context = post("agent.context", {
            "workspace_id": wid, "project_id": pid,
            "current_instruction": "Tinjau naskah berdasarkan sumber dan DNA.",
        })
        self.assertEqual(context["context"]["workspace"]["dna"]["voice"], "jelas")
        self.assertEqual(context["context"]["research"][0]["id"], research["id"])
        self.assertEqual(context["context"]["workspace_knowledge"][0]["id"], knowledge["id"])
        self.assertEqual(context["context"]["planning"]["id"], plan["id"])
        self.assertEqual(context["context"]["content_deliverables"][0]["id"], content["id"])

        # Re-read through the public Bridge API to verify persisted records.
        self.assertEqual(post("reference.list", {"workspace_id": wid, "project_id": pid})["references"][0]["id"], reference["id"])
        self.assertEqual(post("research.list", {"workspace_id": wid, "project_id": pid})["research"][0]["id"], research["id"])
        self.assertEqual(post("content.get", {"workspace_id": wid, "project_id": pid, "id": content["id"]})["id"], content["id"])
        self.assertEqual(post("content.get", {"workspace_id": wid, "project_id": pid, "id": content["id"]})["publications"][0]["id"], publication["id"])


    def test_media_download_requires_auth_and_streams_verified_bytes(self):
        workspace = dispatch("workspace.create", {"name": "Download Test"})
        project = dispatch("project.create", {
            "workspace_id": workspace["id"], "title": "Download Project",
        })
        source = self.import_dir / "download.bin"
        source.write_bytes(b"verified-media-payload")
        asset = import_asset(
            workspace["id"], project["id"], str(source),
            "Download Asset", asset_type="document",
        )
        query = urlencode({
            "workspace_id": workspace["id"],
            "project_id": project["id"],
            "asset_id": asset["id"],
        })
        url = self.base + "/v1/media/download?" + query
        with self.assertRaises(HTTPError) as raised:
            urlopen(Request(url, method="GET"), timeout=3)
        self.assertEqual(raised.exception.code, 401)

        request = Request(
            url, headers={"Authorization": f"Bearer {self.token}"}, method="GET",
        )
        with urlopen(request, timeout=3) as response:
            payload = response.read()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("Content-Disposition"), 'attachment; filename="download.bin"')
            self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertEqual(payload, b"verified-media-payload")

    def test_media_download_rejects_tampered_asset(self):
        workspace = dispatch("workspace.create", {"name": "Tamper Test"})
        project = dispatch("project.create", {
            "workspace_id": workspace["id"], "title": "Tamper Project",
        })
        source = self.import_dir / "tamper.bin"
        source.write_bytes(b"original-payload")
        asset = import_asset(
            workspace["id"], project["id"], str(source),
            "Tamper Asset", asset_type="document",
        )
        stored = Path(os.environ["CSNEXT_WORKSPACES_DIR"]) / workspace["id"] / "projects" / project["id"] / "media" / asset["stored_path"]
        stored.write_bytes(b"modified-payload")
        query = urlencode({
            "workspace_id": workspace["id"],
            "project_id": project["id"],
            "asset_id": asset["id"],
        })
        request = Request(
            self.base + "/v1/media/download?" + query,
            headers={"Authorization": f"Bearer {self.token}"}, method="GET",
        )
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=3)
        self.assertEqual(raised.exception.code, 404)


    def test_media_download_streams_linked_workspace_library_asset(self):
        workspace = dispatch("workspace.create", {"name": "Shared Download"})
        project = dispatch("project.create", {
            "workspace_id": workspace["id"], "title": "Shared Download Project",
        })
        source = self.import_dir / "shared-download.bin"
        source.write_bytes(b"workspace-shared-payload")
        asset = dispatch("workspace_media.import", {
            "workspace_id": workspace["id"], "source_path": str(source),
            "title": "Shared download", "asset_type": "document",
        })
        dispatch("project.media.link", {
            "workspace_id": workspace["id"], "project_id": project["id"],
            "id": asset["id"],
        })
        query = urlencode({
            "workspace_id": workspace["id"], "project_id": project["id"],
            "asset_id": asset["id"],
        })
        request = Request(
            self.base + "/v1/media/download?" + query,
            headers={"Authorization": f"Bearer {self.token}"}, method="GET",
        )
        with urlopen(request, timeout=3) as response:
            self.assertEqual(response.read(), b"workspace-shared-payload")


if __name__ == "__main__":
    unittest.main()
