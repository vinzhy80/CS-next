import json
import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from engine.agent_runtime import respond_to_conversation
from engine.bridge import CAPABILITIES, dispatch
from engine.conversations import append_message, create_conversation, get_conversation
from engine.projects import create_project
from engine.workspaces import create_workspace
from engine.conversation_work import list_conversation_jobs
from engine.workspaces import WorkspaceError


class ProviderInferenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "CSNEXT_CONVERSATIONS_DIR": str(Path(self.temp.name) / "conversations"),
            "CSNEXT_WORKSPACES_DIR": str(Path(self.temp.name) / "workspaces"),
        })
        self.env.start()
        self.thread = create_conversation("Uji provider")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def response(self, payload):
        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, size=-1):
                raw = json.dumps(payload).encode("utf-8")
                return raw[:size]
        return FakeResponse()

    def test_provider_reply_is_real_response_and_secret_is_not_persisted(self):
        with patch("engine.agent_runtime.urlopen", return_value=self.response({
            "choices": [{"message": {"content": "Jawaban dari provider."}}]
        })) as request:
            result = dispatch("agent.respond", {
                "conversation_id": self.thread["id"],
                "message": "Buatkan konsep",
                "provider": "groq",
                "model": "llama-3.3-70b-versatile",
                "api_key": "secret-test-key",
            })
        self.assertEqual(result["assistant_message"]["content"], "Jawaban dari provider.")
        self.assertEqual(result["provider"], "groq")
        self.assertTrue(result["job_id"])
        jobs = list_conversation_jobs(self.thread["id"])
        self.assertEqual(jobs[0]["status"], "succeeded")
        self.assertEqual(jobs[0]["result"]["assistant_message_id"], result["assistant_message"]["id"])
        self.assertEqual(request.call_args.args[0].full_url, "https://api.groq.com/openai/v1/chat/completions")
        saved = get_conversation(self.thread["id"])
        self.assertEqual([m["role"] for m in saved["messages"]], ["user", "assistant"])
        self.assertNotIn("secret-test-key", json.dumps(saved))
        self.assertNotIn("secret-test-key", json.dumps(result))

    def test_provider_retries_rate_limit_once_then_returns_response(self):
        from urllib.error import HTTPError
        from email.message import Message
        from engine.agent_runtime import _request_completion

        headers = Message()
        headers["Retry-After"] = "0"
        limited = HTTPError("https://provider.invalid", 429, "rate limited", headers, BytesIO(b"{}"))
        success = self.response({"choices": [{"message": {"content": "Recovered."}}]})
        with patch("engine.agent_runtime.urlopen", side_effect=[limited, success]) as request, patch(
            "engine.agent_runtime.time.sleep"
        ) as sleep:
            result = _request_completion(
                "https://provider.invalid/chat/completions", "secret", "model",
                [{"role": "user", "content": "hello"}], allow_tools=False,
            )
        self.assertEqual(result["content"], "Recovered.")
        self.assertEqual(request.call_count, 2)
        sleep.assert_called_once_with(0.0)

    def test_provider_does_not_retry_non_transient_client_errors(self):
        from urllib.error import HTTPError
        from email.message import Message
        from engine.agent_runtime import _request_completion

        rejected = HTTPError("https://provider.invalid", 401, "unauthorized", Message(), BytesIO(b"{}"))
        with patch("engine.agent_runtime.urlopen", side_effect=rejected) as request, patch(
            "engine.agent_runtime.time.sleep"
        ) as sleep:
            with self.assertRaisesRegex(WorkspaceError, "HTTP 401"):
                _request_completion(
                    "https://provider.invalid/chat/completions", "secret", "model",
                    [{"role": "user", "content": "hello"}], allow_tools=False,
                )
        request.assert_called_once()
        sleep.assert_not_called()

    def test_failed_agent_job_can_retry_without_duplicating_user_turn(self):
        with patch("engine.agent_runtime.urlopen", side_effect=OSError("offline")):
            with self.assertRaises(WorkspaceError):
                dispatch("agent.respond", {
                    "conversation_id": self.thread["id"], "message": "Buat konsep",
                    "provider": "groq", "model": "model-name", "api_key": "secret",
                })
        failed = list_conversation_jobs(self.thread["id"])[0]
        response = self.response({"choices": [{"message": {"content": "Konsep berhasil."}}]})
        with patch("engine.agent_runtime.urlopen", return_value=response):
            result = dispatch("agent.retry", {
                "conversation_id": self.thread["id"], "job_id": failed["id"], "api_key": "secret",
            })
        saved = get_conversation(self.thread["id"])
        self.assertEqual([item["role"] for item in saved["messages"]], ["user", "assistant"])
        self.assertEqual(saved["messages"][0]["content"], "Buat konsep")
        self.assertEqual(result["assistant_message"]["content"], "Konsep berhasil.")
        self.assertEqual(len(list_conversation_jobs(self.thread["id"])), 2)

    def test_agent_retry_rejects_non_failed_jobs(self):
        job = dispatch("conversation.job.create", {
            "conversation_id": self.thread["id"], "type": "agent.respond",
            "title": "Still queued", "input": {"provider": "groq", "model": "model-name", "message": "Hello"},
        })
        with self.assertRaisesRegex(WorkspaceError, "gagal"):
            dispatch("agent.retry", {
                "conversation_id": self.thread["id"], "job_id": job["id"], "api_key": "secret",
            })

    def test_agent_media_discovery_tool_keeps_rights_unreviewed(self):
        from engine.agent_runtime import _execute_tool
        result = {
            "provider": "openverse", "results": [{
                "title": "Candidate", "license": "cc-by", "candidate_state": "unreviewed",
                "rights_notice": "Check source terms",
            }],
        }
        call = {
            "id": "call_media_1", "type": "function",
            "function": {"name": "research_search_media_candidates",
                         "arguments": json.dumps({"query": "ocean", "media_type": "image", "limit": 3})},
        }
        with patch("engine.research_discovery.search_media_sources", return_value=result) as search:
            output = _execute_tool(call, self.thread["id"])
        search.assert_called_once_with("ocean", media_type="image", limit=3)
        self.assertEqual(output["result"]["results"][0]["candidate_state"], "unreviewed")

    def test_agent_reference_analysis_tool_labels_lexical_cues_not_semantics(self):
        from engine.agent_runtime import _execute_tool
        call = {
            "id": "call_reference_1", "type": "function",
            "function": {"name": "reference_analyze_supplied_text",
                         "arguments": json.dumps({
                             "text": "POV: when the plan fails, haha. But the lesson is clear.",
                             "title": "Supplied transcript",
                         })},
        }
        output = _execute_tool(call, self.thread["id"])
        self.assertEqual(output["result"]["analysis_state"], "text_signals_only")
        self.assertTrue(any(item.startswith("visual composition") for item in output["result"]["unobserved_dimensions"]))
        self.assertEqual(output["result"]["text_basis"], "supplied_transcript")

    def test_model_can_call_allowlisted_research_tool_and_receive_real_result(self):
        tool_call = {
            "id": "call_research_1",
            "type": "function",
            "function": {
                "name": "research_search_public_sources",
                "arguments": json.dumps({"query": "renewable energy", "provider": "crossref", "limit": 2}),
            },
        }
        responses = [
            self.response({"choices": [{"message": {"content": None, "tool_calls": [tool_call]}}]}),
            self.response({"choices": [{"message": {"content": "Saya menemukan dua kandidat sumber."}}]}),
        ]
        search_result = {
            "provider": "crossref", "query": "renewable energy",
            "results": [{"title": "Research paper", "url": "https://doi.org/10.0000/example"}],
            "notice": "Kandidat indeks; bukan sumber terverifikasi.",
        }
        with patch("engine.agent_runtime.urlopen", side_effect=responses) as request, patch(
            "engine.agent_runtime.search_public_sources", return_value=search_result
        ) as search:
            result = respond_to_conversation(
                self.thread["id"], "Riset energi terbarukan",
                provider="groq", model="model-name", api_key="secret-test-key",
            )
        self.assertEqual(result["tool_count"], 1)
        self.assertEqual(result["assistant_message"]["content"], "Saya menemukan dua kandidat sumber.")
        search.assert_called_once_with("renewable energy", provider="crossref", limit=2)
        second_payload = json.loads(request.call_args_list[1].args[0].data.decode("utf-8"))
        self.assertEqual(second_payload["messages"][-1]["role"], "tool")
        saved = get_conversation(self.thread["id"])
        self.assertEqual([m["role"] for m in saved["messages"]], ["user", "assistant", "tool", "assistant"])
        self.assertEqual(saved["messages"][2]["metadata"]["status"], "completed")
        self.assertEqual(list_conversation_jobs(self.thread["id"])[0]["status"], "succeeded")

    def test_optional_workspace_dna_and_project_context_are_injected(self):
        workspace = create_workspace("Studio DNA", dna={"voice": "direct", "avoid": ["cliches"]})
        project = create_project(workspace["id"], "Launch Project", "Campaign brief")
        thread = create_conversation(
            "Contextual thread", workspace_id=workspace["id"], legacy_project_id=project["id"]
        )
        append_message(thread["id"], {"role": "user", "content": "Write a campaign script"})
        from engine.agent_runtime import _messages
        messages = _messages(get_conversation(thread["id"]))
        system = messages[0]["content"]
        self.assertIn("Studio DNA", system)
        self.assertIn("direct", system)
        self.assertIn("Launch Project", system)
        self.assertIn("Campaign brief", system)

    def test_text_attachment_is_extracted_into_provider_context(self):
        from engine.conversation_attachments import import_conversation_attachment
        source = Path(self.temp.name) / "brief.txt"
        source.write_text("Revenue grew 12 percent in the audited report.", encoding="utf-8")
        attachment = import_conversation_attachment(
            self.thread["id"], "brief.txt", "text/plain", str(source)
        )
        response = self.response({"choices": [{"message": {"content": "Saya akan meninjau brief."}}]})
        with patch("engine.agent_runtime.urlopen", return_value=response) as request:
            result = respond_to_conversation(
                self.thread["id"], "Ringkas lampiran ini",
                provider="groq", model="model-name", api_key="secret-test-key",
                attachments=[attachment],
            )
        sent = json.loads(request.call_args.args[0].data.decode("utf-8"))
        self.assertIn("Revenue grew 12 percent", sent["messages"][-1]["content"])
        self.assertIn("brief.txt", sent["messages"][-1]["content"])
        self.assertEqual(result["assistant_message"]["content"], "Saya akan meninjau brief.")

    def test_rejects_unallowlisted_tool_name(self):
        call = {
            "id": "call_bad",
            "type": "function",
            "function": {"name": "run_shell", "arguments": "{}"},
        }
        from engine.agent_runtime import _execute_tool
        with self.assertRaisesRegex(WorkspaceError, "tidak tersedia"):
            _execute_tool(call, self.thread["id"])

    def test_agent_can_save_a_structured_script_artifact(self):
        tool_call = {
            "id": "call_artifact_1",
            "type": "function",
            "function": {
                "name": "conversation_artifact_create",
                "arguments": json.dumps({
                    "artifact_type": "script",
                    "title": "Video explainer script",
                    "payload": {"sections": [{"name": "hook", "text": "Start with the problem."}]},
                }),
            },
        }
        responses = [
            self.response({"choices": [{"message": {"content": None, "tool_calls": [tool_call]}}]}),
            self.response({"choices": [{"message": {"content": "Naskah sudah disimpan sebagai artifact."}}]}),
        ]
        with patch("engine.agent_runtime.urlopen", side_effect=responses) as request:
            result = respond_to_conversation(
                self.thread["id"], "Buat naskah video explainer dan simpan",
                provider="groq", model="model-name", api_key="secret-test-key",
            )
        from engine.conversation_work import list_conversation_artifacts
        artifacts = list_conversation_artifacts(self.thread["id"], artifact_type="script")
        self.assertEqual(len(artifacts), 1)
        self.assertEqual(artifacts[0]["title"], "Video explainer script")
        self.assertEqual(artifacts[0]["payload"]["sections"][0]["text"], "Start with the problem.")
        self.assertEqual(result["tool_count"], 1)
        self.assertEqual(request.call_count, 2)

    def test_failed_tool_call_is_persisted_as_tool_error_for_future_turns(self):
        bad_call = {
            "id": "call_unknown",
            "type": "function",
            "function": {"name": "run_shell", "arguments": "{}"},
        }
        response = self.response({"choices": [{"message": {"content": None, "tool_calls": [bad_call]}}]})
        with patch("engine.agent_runtime.urlopen", return_value=response):
            with self.assertRaisesRegex(WorkspaceError, "tidak tersedia"):
                respond_to_conversation(
                    self.thread["id"], "Jalankan sesuatu",
                    provider="groq", model="model-name", api_key="secret-test-key",
                )
        saved = get_conversation(self.thread["id"])
        self.assertEqual([item["role"] for item in saved["messages"]], ["user", "assistant", "tool"])
        self.assertEqual(saved["messages"][-1]["metadata"]["status"], "failed")
        from engine.agent_runtime import _messages
        self.assertEqual(_messages(saved)[-1]["role"], "tool")

    def test_provider_failure_keeps_user_turn_without_fabricating_assistant(self):
        with patch("engine.agent_runtime.urlopen", side_effect=OSError("offline")):
            with self.assertRaisesRegex(WorkspaceError, "tidak dapat dijangkau"):
                respond_to_conversation(
                    self.thread["id"], "Coba riset",
                    provider="groq", model="model-name", api_key="secret-test-key",
                )
        saved = get_conversation(self.thread["id"])
        self.assertEqual([m["role"] for m in saved["messages"]], ["user"])
        self.assertNotIn("secret-test-key", json.dumps(saved))
        jobs = list_conversation_jobs(self.thread["id"])
        self.assertEqual(jobs[0]["status"], "failed")
        self.assertNotIn("secret-test-key", json.dumps(jobs))

    def test_rejects_unknown_provider_and_invalid_credentials_before_persisting(self):
        invalid = [
            {"provider": "unknown", "model": "model", "api_key": "secret"},
            {"provider": "groq", "model": "bad model", "api_key": "secret"},
            {"provider": "groq", "model": "model", "api_key": ""},
        ]
        for values in invalid:
            with self.subTest(values=values):
                with self.assertRaises(WorkspaceError):
                    respond_to_conversation(
                        self.thread["id"], "Pesan", **values
                    )
        self.assertEqual(get_conversation(self.thread["id"])["messages"], [])

    def test_response_payload_is_bounded_and_validated(self):
        with patch("engine.agent_runtime.urlopen", return_value=self.response({
            "choices": [{"message": {"content": ""}}]
        })):
            with self.assertRaisesRegex(WorkspaceError, "tidak mengembalikan"):
                respond_to_conversation(
                    self.thread["id"], "Pesan",
                    provider="groq", model="model", api_key="secret",
                )
        saved = get_conversation(self.thread["id"])
        self.assertEqual([m["role"] for m in saved["messages"]], ["user"])

    def test_bridge_advertises_provider_action_without_claiming_android_chat(self):
        self.assertIn("agent.respond", CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["android_product_agent_chat"])
        self.assertTrue(CAPABILITIES["implemented"]["conversation_provider_inference"])
        self.assertTrue(CAPABILITIES["implemented"]["conversation_research_tool_call"])
        self.assertTrue(CAPABILITIES["implemented"]["conversation_scoped_jobs"])
        self.assertTrue(CAPABILITIES["implemented"]["conversation_scoped_artifacts"])



    def test_agent_validation_tool_persists_qc_report(self):
        call = {
            "id": "call_validate_1",
            "type": "function",
            "function": {
                "name": "content_artifact_validate",
                "arguments": json.dumps({
                    "artifact_type": "scene_plan",
                    "payload": {"scenes": [{"visual": "Opening", "duration_seconds": 8}]},
                }),
            },
        }
        from engine.agent_runtime import _execute_tool
        result = _execute_tool(call, self.thread["id"])
        self.assertEqual(result["name"], "content_artifact_validate")
        self.assertEqual(result["result"]["validation"]["status"], "ready_for_review")
        self.assertEqual(result["result"]["qc_artifact"]["type"], "qc_report")


if __name__ == "__main__":
    unittest.main()
