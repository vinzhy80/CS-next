"""Workspace provider/model settings and Cybara loopback adapter tests."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from engine.bridge import CAPABILITIES, dispatch
from engine.cybara_adapter import CybaraClient, CybaraError, validate_loopback_base_url
from engine.projects import create_project
from engine.runtime_settings import (
    create_runtime_setting, delete_runtime_setting, get_runtime_setting,
    get_selected_runtime_setting, list_runtime_settings, select_runtime_setting,
    update_runtime_setting,
)
from engine.workspaces import WorkspaceError, create_workspace


class RuntimeSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Runtime settings")
        self.project = create_project(self.workspace["id"], "Production")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_free_openrouter_model_requires_free_suffix_and_confirmation(self):
        ws = self.workspace["id"]
        with self.assertRaisesRegex(WorkspaceError, ":free"):
            create_runtime_setting(
                ws, "openrouter", "meta-llama/llama-3.3-70b-instruct",
                free_tier_confirmed=True,
            )
        with self.assertRaisesRegex(WorkspaceError, "free_tier_confirmed"):
            create_runtime_setting(ws, "openrouter", "meta-llama/llama-3.3-70b-instruct:free")
        created = create_runtime_setting(
            ws, "openrouter", "meta-llama/llama-3.3-70b-instruct:free",
            free_tier_confirmed=True,
        )
        self.assertEqual(created["tier"], "free")
        self.assertTrue(created["free_tier_confirmed"])
        self.assertFalse(created["selected"])

    def test_groq_free_requires_explicit_confirmation(self):
        ws = self.workspace["id"]
        with self.assertRaisesRegex(WorkspaceError, "free_tier_confirmed"):
            create_runtime_setting(ws, "groq", "llama-3.3-70b-versatile")
        created = create_runtime_setting(
            ws, "groq", "llama-3.3-70b-versatile", free_tier_confirmed=True,
        )
        self.assertEqual(created["provider"], "groq")

    def test_google_free_requires_explicit_confirmation(self):
        ws = self.workspace["id"]
        with self.assertRaisesRegex(WorkspaceError, "free_tier_confirmed"):
            create_runtime_setting(ws, "google", "gemini-3.5-flash-lite")
        created = create_runtime_setting(
            ws, "google", "gemini-3.5-flash-lite", free_tier_confirmed=True,
        )
        self.assertEqual(created["provider"], "google")
        self.assertTrue(created["free_tier_confirmed"])

    def test_zai_free_requires_glm_flash_model_and_confirmation(self):
        ws = self.workspace["id"]
        with self.assertRaisesRegex(WorkspaceError, "free_tier_confirmed"):
            create_runtime_setting(ws, "z.ai", "glm-4.7-flash")
        with self.assertRaisesRegex(WorkspaceError, "GLM Flash"):
            create_runtime_setting(
                ws, "z.ai", "glm-4.7", free_tier_confirmed=True,
            )
        for model in ("glm-4.7-flash", "GLM-4.5-Flash", "glm-4.6v-flash"):
            created = create_runtime_setting(
                ws, "z.ai", model, free_tier_confirmed=True,
            )
            self.assertEqual(created["provider"], "z.ai")
            self.assertEqual(created["model"], model)

    def test_kilo_free_requires_free_model_and_confirmation(self):
        ws = self.workspace["id"]
        with self.assertRaisesRegex(WorkspaceError, "free_tier_confirmed"):
            create_runtime_setting(ws, "kilo", "kilo-auto/free")
        with self.assertRaisesRegex(WorkspaceError, ":free"):
            create_runtime_setting(
                ws, "kilo", "kilo-auto/efficient", free_tier_confirmed=True,
            )
        for model in ("kilo-auto/free", "scaledown/toolcall:free", "openrouter/free"):
            created = create_runtime_setting(
                ws, "kilo", model, free_tier_confirmed=True,
            )
            self.assertEqual(created["provider"], "kilo")
            self.assertEqual(created["model"], model)
            self.assertTrue(created["free_tier_confirmed"])

    def test_paid_model_requires_explicit_consent_and_is_never_silent(self):
        ws = self.workspace["id"]
        with self.assertRaisesRegex(WorkspaceError, "paid_use_approved"):
            create_runtime_setting(ws, "groq", "paid-model", tier="paid")
        with self.assertRaisesRegex(WorkspaceError, "paid_use_approved"):
            create_runtime_setting(
                ws, "groq", "paid-model", tier="free", free_tier_confirmed=True,
                paid_use_approved=True,
            )
        paid = create_runtime_setting(
            ws, "groq", "paid-model", tier="paid", paid_use_approved=True,
        )
        self.assertEqual(paid["tier"], "paid")
        self.assertTrue(paid["paid_use_approved"])

    def test_lowercase_openrouter_paid_requires_consent_and_free_model_cannot_become_paid_without_it(self):
        ws = self.workspace["id"]
        free = create_runtime_setting(
            ws, "openrouter", "model/name:free", free_tier_confirmed=True,
        )
        with self.assertRaisesRegex(WorkspaceError, "paid_use_approved"):
            update_runtime_setting(ws, free["id"], tier="paid")
        with self.assertRaisesRegex(WorkspaceError, ":free"):
            update_runtime_setting(ws, free["id"], model="model/name")

    def test_strict_boolean_and_field_validation(self):
        ws = self.workspace["id"]
        with self.assertRaisesRegex(WorkspaceError, "boolean"):
            create_runtime_setting(
                ws, "groq", "llama-3.3-70b-versatile", free_tier_confirmed="true",
            )
        with self.assertRaisesRegex(WorkspaceError, "Provider"):
            create_runtime_setting(ws, "other", "model", free_tier_confirmed=True)
        with self.assertRaisesRegex(WorkspaceError, "ID model"):
            create_runtime_setting(ws, "groq", "bad model\n", free_tier_confirmed=True)
        with self.assertRaises(TypeError):
            create_runtime_setting(ws, "groq", "model", block=None)

    def test_settings_never_store_api_keys(self):
        ws = self.workspace["id"]
        created = create_runtime_setting(ws, "groq", "llama-3.3-70b-versatile", free_tier_confirmed=True)
        raw = (self.root / ws / "runtime-settings.json").read_text(encoding="utf-8")
        self.assertNotIn("api_key", raw)
        self.assertEqual(
            set(created) - {"schema_version", "id", "workspace_id", "created_at", "updated_at"},
            {
                "provider", "model", "tier", "label", "notes",
                "free_tier_confirmed", "paid_use_approved", "selected",
            },
        )
        with self.assertRaises(TypeError):
            create_runtime_setting(
                ws, "groq", "llama-3.3-70b-versatile", free_tier_confirmed=True,
                api_key="secret",
            )

    def test_selection_is_exclusive_and_delete_clears_selection(self):
        ws = self.workspace["id"]
        first = create_runtime_setting(ws, "groq", "llama-3.3-70b-versatile", free_tier_confirmed=True)
        second = create_runtime_setting(
            ws, "openrouter", "model/name:free", free_tier_confirmed=True,
        )
        select_runtime_setting(ws, first["id"])
        self.assertEqual(get_selected_runtime_setting(ws)["id"], first["id"])
        select_runtime_setting(ws, second["id"])
        self.assertEqual(get_selected_runtime_setting(ws)["id"], second["id"])
        selected = [item for item in list_runtime_settings(ws) if item["selected"]]
        self.assertEqual(len(selected), 1)
        result = delete_runtime_setting(ws, second["id"])
        self.assertTrue(result["selection_cleared"])
        self.assertIsNone(get_selected_runtime_setting(ws))
        with self.assertRaises(WorkspaceError):
            get_runtime_setting(ws, second["id"])

    def test_updated_selected_setting_validates_merged_state(self):
        ws = self.workspace["id"]
        created = create_runtime_setting(ws, "groq", "llama-3.3-70b-versatile", free_tier_confirmed=True)
        select_runtime_setting(ws, created["id"])
        with self.assertRaisesRegex(WorkspaceError, "free_tier_confirmed"):
            update_runtime_setting(ws, created["id"], free_tier_confirmed=False)
        updated = update_runtime_setting(ws, created["id"], model="llama-3.1-8b-instant")
        self.assertEqual(updated["model"], "llama-3.1-8b-instant")
        self.assertTrue(updated["selected"])

    def test_bridge_exposes_runtime_settings_and_flags(self):
        ws = self.workspace["id"]
        self.assertIn("runtime_settings.create", CAPABILITIES["domain_operations"])
        self.assertTrue(CAPABILITIES["implemented"]["provider_model_settings"])
        self.assertTrue(CAPABILITIES["implemented"]["job_worker_scheduler"])
        self.assertNotIn("provider_model_settings", CAPABILITIES["not_implemented"])
        self.assertTrue(CAPABILITIES["implemented"]["cybara_agent_execution"])
        self.assertTrue(CAPABILITIES["implemented"]["android_product_agent_chat"])
        self.assertNotIn("cybara_agent_execution", CAPABILITIES["not_implemented"])
        created = dispatch("runtime_settings.create", {
            "workspace_id": ws, "provider": "openrouter",
            "model": "model/name:free", "free_tier_confirmed": True,
        })
        selected = dispatch("runtime_settings.select", {"workspace_id": ws, "id": created["id"]})
        self.assertTrue(selected["selected"])
        listed = dispatch("runtime_settings.list", {"workspace_id": ws})
        self.assertEqual(listed["selected"]["id"], created["id"])
        updated = dispatch("runtime_settings.update", {
            "workspace_id": ws, "id": created["id"], "label": "Gratis",
        })
        self.assertEqual(updated["label"], "Gratis")
        with self.assertRaises(WorkspaceError):
            dispatch("runtime_settings.create", {
                "workspace_id": ws, "provider": "groq", "model": "paid", "tier": "paid",
            })
        deleted = dispatch("runtime_settings.delete", {"workspace_id": ws, "id": created["id"]})
        self.assertTrue(deleted["deleted"])


class CybaraAdapterTests(unittest.TestCase):
    def test_loopback_base_url_validation(self):
        self.assertEqual(validate_loopback_base_url("http://127.0.0.1:4269"), "http://127.0.0.1:4269")
        self.assertEqual(validate_loopback_base_url("http://[::1]:4269/"), "http://[::1]:4269")
        self.assertEqual(validate_loopback_base_url("http://localhost:4269"), "http://localhost:4269")
        for bad in (
            "http://192.168.1.5:4269", "http://example.com:4269", "http://user:pass@127.0.0.1:4269",
            "ftp://127.0.0.1:4269", "http://127.0.0.1:4269/api", "http://127.0.0.1:4269?x=1",
            None, 123, "", "http://127.0.0.1:99999",
        ):
            with self.assertRaises(CybaraError, msg=str(bad)):
                validate_loopback_base_url(bad)

    def test_client_requires_api_key_and_valid_timeout(self):
        with self.assertRaises(CybaraError):
            CybaraClient("http://127.0.0.1:4269", "")
        with self.assertRaises(CybaraError):
            CybaraClient("http://127.0.0.1:4269", "key", timeout=0)
        with self.assertRaises(CybaraError):
            CybaraClient("http://127.0.0.1:4269", "key", timeout=True)

    def test_health_and_chat_requests_use_bearer_loopback(self):
        calls = []

        def transport(method, url, headers, body, timeout):
            calls.append((method, url, headers, body, timeout))
            if url.endswith("/api/health"):
                return 200, {}, b'{"ok":true}'
            return 200, {}, json.dumps({"sessionId": "sess-1", "response": "halo"}).encode()

        client = CybaraClient("http://127.0.0.1:4269", "gateway-key", timeout=5, transport=transport)
        self.assertEqual(client.health(), {"ok": True})
        reply = client.chat("agent-1", "Hi", session_id="sess-0")
        self.assertEqual(reply, {"session_id": "sess-1", "response": "halo", "truncated": False})
        method, url, headers, body, timeout = calls[1]
        self.assertEqual((method, url, timeout), ("POST", "http://127.0.0.1:4269/api/chat", 5))
        self.assertEqual(headers["Authorization"], "Bearer gateway-key")
        self.assertEqual(json.loads(body), {"agentId": "agent-1", "message": "Hi", "sessionId": "sess-0"})

    def test_http_errors_do_not_leak_key_and_classify_retry(self):
        def failing_status(code):
            def transport(method, url, headers, body, timeout):
                return code, {}, b'{"error":"nope"}'
            return transport

        client_400 = CybaraClient("http://127.0.0.1:4269", "secret-gateway-key", transport=failing_status(400))
        with self.assertRaises(CybaraError) as ctx:
            client_400.chat("agent-1", "Hi")
        self.assertNotIn("secret-gateway-key", str(ctx.exception))
        self.assertFalse(ctx.exception.retryable)
        self.assertIn("400", str(ctx.exception))

        client_503 = CybaraClient("http://127.0.0.1:4269", "secret-gateway-key", transport=failing_status(503))
        with self.assertRaises(CybaraError) as ctx:
            client_503.health()
        self.assertTrue(ctx.exception.retryable)

    def test_transport_failure_is_retryable_and_oversized_body_rejected(self):
        def broken(method, url, headers, body, timeout):
            raise OSError("connection refused")

        with self.assertRaises(CybaraError) as ctx:
            CybaraClient("http://127.0.0.1:4269", "key", transport=broken).health()
        self.assertTrue(ctx.exception.retryable)

        def huge(method, url, headers, body, timeout):
            return 200, {}, b"x" * (2 * 1024 * 1024 + 1)

        with self.assertRaisesRegex(CybaraError, "terlalu besar"):
            CybaraClient("http://127.0.0.1:4269", "key", transport=huge).health()

    def test_invalid_chat_inputs_are_rejected_before_transport(self):
        def transport(method, url, headers, body, timeout):
            raise AssertionError("transport must not be called")

        client = CybaraClient("http://127.0.0.1:4269", "key", transport=transport)
        with self.assertRaises(CybaraError):
            client.chat("", "Hi")
        with self.assertRaises(CybaraError):
            client.chat("agent-1", "   ")
        with self.assertRaises(CybaraError):
            client.chat("agent-1", "Hi", session_id=123)


class _GatewayHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _respond(self, status, payload, headers=None):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/health":
            self._respond(200, {"ok": True})
        elif self.path == "/api/redirect":
            self._respond(302, {}, {"Location": "http://example.com/steal"})
        else:
            self._respond(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        self._respond(200, {"sessionId": "sess-live", "response": payload.get("message", "")})


class CybaraLoopbackTransportTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _GatewayHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_real_transport_health_and_chat_against_loopback_server(self):
        client = CybaraClient(self.base, "test-gateway-key", timeout=3)
        self.assertEqual(client.health(), {"ok": True})
        reply = client.chat("agent-1", "Halo")
        self.assertEqual(reply, {"session_id": "sess-live", "response": "Halo", "truncated": False})

    def test_real_transport_refuses_redirects_without_leaking_key(self):
        client = CybaraClient(self.base, "test-gateway-key", timeout=3)
        with self.assertRaises(CybaraError) as ctx:
            client._request("GET", "/api/redirect")
        self.assertNotIn("test-gateway-key", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
