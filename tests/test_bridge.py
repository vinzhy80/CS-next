"""Integration tests for the authenticated local HTTP Bridge."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from engine.bridge import dispatch, make_handler


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.previous_data_dir = os.environ.get("CSNEXT_WORKSPACES_DIR")
        os.environ["CSNEXT_WORKSPACES_DIR"] = self.temp.name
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
        self.temp.cleanup()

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
            with urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_requires_bearer_token(self):
        status, payload = self.request({"action": "workspace.list", "input": {}})
        self.assertEqual(status, 401)
        self.assertFalse(payload["ok"])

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
        self.assertTrue(payload["ready"])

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


if __name__ == "__main__":
    unittest.main()
