"""Tests for Cybara extension-management client methods and MCP server."""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from engine.cybara_adapter import CybaraClient, CybaraError
from engine.cybara_extensions_mcp import (
    ExtensionContext,
    build_context,
    handle_message,
    tools_for,
)


class _FakeClient:
    def __init__(self):
        self.calls = []
        self.mcp_servers = [{"id": "s1", "name": "cs-next-project-readonly", "status": "running", "toolCount": 5}]
        self.skills = [{"name": "web-research", "description": "Research", "source": "bundled", "eligible": True, "disabled": False}]
        self.install_skill_result = {"success": True, "name": "content-planner"}
        self.install_mcp_result = {"success": True, "id": "mcp-1"}
        self.saved_skill = None

    def list_mcp_servers(self):
        self.calls.append(("list_mcp_servers",))
        return self.mcp_servers

    def list_skills_status(self):
        self.calls.append(("list_skills_status",))
        return self.skills

    def search_skill_registry(self, query, *, registry=None, limit=10):
        self.calls.append(("search_skill_registry", query, registry, limit))
        return {"registries": ["clawhub"], "skills": [{"slug": "content-planner", "name": "Content Planner", "description": "Plan", "registry": "clawhub"}]}

    def search_mcp_registry(self, query, *, registry=None):
        self.calls.append(("search_mcp_registry", query, registry))
        return [{"id": "youtube-mcp", "name": "YouTube MCP", "package": "yt-mcp", "registry": "official"}]

    def save_local_skill(self, name, *, description, content):
        self.calls.append(("save_local_skill", name, description, content))
        self.saved_skill = {"name": "cs-content-brief-helper", "description": description, "location": "/tmp/skills/cs-content-brief-helper/SKILL.md"}
        return self.saved_skill

    def install_skill(self, slug, *, registry=None):
        self.calls.append(("install_skill", slug, registry))
        return self.install_skill_result

    def install_mcp_server(self, *, server_id=None, package=None):
        self.calls.append(("install_mcp_server", server_id, package))
        return self.install_mcp_result


class _AdapterTransportTests(unittest.TestCase):
    def test_extension_client_methods_use_expected_routes_and_bounded_outputs(self):
        calls = []

        def transport(method, url, headers, body, timeout):
            calls.append((method, url, headers, body))
            if url.endswith("/api/mcp/servers"):
                return 200, {}, json.dumps([
                    {"id": "s1", "name": "cs-next", "command": "python3", "args": "--secret-args", "status": "running", "toolCount": 5, "env": "KEY=x"},
                ]).encode()
            if url.endswith("/api/skills/status"):
                return 200, {}, json.dumps({
                    "summary": {"total": 1},
                    "skills": [{"name": "web-research", "description": "Research", "source": "bundled", "eligible": True, "disabled": False, "location": "/secret/path"}],
                }).encode()
            if "/api/skills/registry/search?" in url:
                return 200, {}, json.dumps({
                    "registries": ["clawhub"], "counts": {"clawhub": 1},
                    "skills": [{"slug": "content-planner", "name": "Content Planner", "description": "Plan content", "registry": "clawhub", "owner": "secret"}],
                }).encode()
            if "/api/mcp/registry/search?" in url:
                return 200, {}, json.dumps([
                    {"id": "youtube-mcp", "name": "YouTube MCP", "package": "yt-mcp", "registry": "official", "installType": "package", "description": "Video data", "env": "SECRET"},
                ]).encode()
            if url.endswith("/api/skills"):
                return 200, {}, b'{"name":"cs-content-brief","location":"/tmp/skills/cs-content-brief/SKILL.md","category":"installed","enabled":true}'
            if url.endswith("/api/skills/install"):
                return 200, {}, b'{"success":true,"name":"content-planner"}'
            if url.endswith("/api/mcp/registry/install"):
                return 200, {}, b'{"success":true,"id":"mcp-1"}'
            raise AssertionError(url)

        client = CybaraClient("http://127.0.0.1:4269", "gateway-key", transport=transport)
        servers = client.list_mcp_servers()
        self.assertEqual(servers, [{"id": "s1", "name": "cs-next", "status": "running", "toolCount": 5}])
        self.assertNotIn("--secret-args", json.dumps(servers))
        skills = client.list_skills_status()
        self.assertEqual(skills, [{"name": "web-research", "description": "Research", "source": "bundled", "eligible": True, "disabled": False}])
        search = client.search_skill_registry("content planner", registry="clawhub", limit=5)
        self.assertEqual(search["skills"][0]["slug"], "content-planner")
        self.assertNotIn("owner", search["skills"][0])
        mcp_results = client.search_mcp_registry("youtube", registry="official")
        self.assertEqual(mcp_results[0]["id"], "youtube-mcp")
        self.assertNotIn("env", mcp_results[0])
        saved = client.save_local_skill("CS Content Brief", description="Plan content", content="---\nname: cs-content-brief\ndescription: Plan content\n---\n# CS Content Brief")
        self.assertEqual(saved["name"], "cs-content-brief")
        self.assertEqual(client.install_skill("content-planner", registry="clawhub")["success"], True)
        installed = client.install_mcp_server(server_id="youtube-mcp")
        self.assertEqual(installed["id"], "mcp-1")
        installed_pkg = client.install_mcp_server(package="yt-mcp")
        self.assertEqual(installed_pkg["id"], "mcp-1")

        skill_search_url = [item[1] for item in calls if "/api/skills/registry/search?" in item[1]][0]
        self.assertIn("q=content+planner", skill_search_url)
        self.assertIn("limit=5", skill_search_url)
        self.assertIn("registry=clawhub", skill_search_url)
        skill_save_body = json.loads([item[3] for item in calls if item[1].endswith("/api/skills") and item[0] == "POST"][0])
        self.assertEqual(skill_save_body["name"], "CS Content Brief")
        self.assertTrue(skill_save_body["content"].startswith("---\n"))
        skill_install_body = json.loads([item[3] for item in calls if item[1].endswith("/api/skills/install")][0])
        self.assertEqual(skill_install_body, {"slug": "content-planner", "registry": "clawhub"})
        mcp_bodies = [json.loads(item[3]) for item in calls if item[1].endswith("/api/mcp/registry/install")]
        self.assertEqual(mcp_bodies[0], {"trustedAction": True, "id": "youtube-mcp"})
        self.assertEqual(mcp_bodies[1], {"trustedAction": True, "package": "yt-mcp"})

    def test_invalid_extension_inputs_are_rejected_before_transport(self):
        def transport(method, url, headers, body, timeout):
            raise AssertionError("transport must not be called")

        client = CybaraClient("http://127.0.0.1:4269", "key", transport=transport)
        with self.assertRaises(CybaraError):
            client.search_skill_registry("")
        with self.assertRaises(CybaraError):
            client.search_skill_registry("query", registry="unknown")
        with self.assertRaises(CybaraError):
            client.search_skill_registry("query", limit=0)
        with self.assertRaises(CybaraError):
            client.save_local_skill("", description="x", content="y")
        with self.assertRaises(CybaraError):
            client.install_skill("../escape")
        with self.assertRaises(CybaraError):
            client.install_mcp_server()
        with self.assertRaises(CybaraError):
            client.install_mcp_server(server_id="a", package="b")
        with self.assertRaises(CybaraError):
            client.install_mcp_server(server_id="bad id")
        with self.assertRaises(CybaraError):
            client.search_mcp_registry("query", registry="unknown")

    def test_adapters_reject_non_matching_response_types(self):
        client_list = CybaraClient(
            "http://127.0.0.1:4269", "key",
            transport=lambda *args: (200, {}, b'{"not":"a list"}'),
        )
        with self.assertRaises(CybaraError):
            client_list.list_mcp_servers()
        client_dict = CybaraClient(
            "http://127.0.0.1:4269", "key",
            transport=lambda *args: (200, {}, b'[]'),
        )
        with self.assertRaises(CybaraError):
            client_dict.health()


class _ExtensionsMCPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.key_file = self.root / "gateway_key"
        self.key_file.write_text("gateway-secret-key\n", encoding="utf-8")
        os.chmod(self.key_file, 0o600)
        self.audit_file = self.root / "extension-audit.jsonl"

    def tearDown(self):
        self.temp.cleanup()

    def context(self, allow_install=False, client=None):
        client = client or _FakeClient()
        return ExtensionContext(client, allow_install=allow_install, audit_log=self.audit_file), client

    def call(self, context, name, args, request_id=1):
        return handle_message({
            "jsonrpc": "2.0", "id": request_id, "method": "tools/call",
            "params": {"name": name, "arguments": args},
        }, context)

    def payload(self, response):
        return json.loads(response["result"]["content"][0]["text"])

    def test_tool_catalog_depends_on_operator_install_flag(self):
        self.assertEqual(len(tools_for(False)), 3)
        self.assertEqual(len(tools_for(True)), 6)
        read_only = {tool["name"] for tool in tools_for(False)}
        self.assertEqual(read_only, {
            "extensions.list_installed", "extensions.search_skills", "extensions.search_mcp",
        })
        with_install = {tool["name"] for tool in tools_for(True)}
        self.assertIn("extensions.save_skill", with_install)
        self.assertIn("extensions.install_skill", with_install)
        self.assertIn("extensions.install_mcp", with_install)

    def test_initialize_and_tool_listing(self):
        context, _ = self.context(allow_install=True)
        initialized = handle_message({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05"},
        }, context)
        self.assertEqual(initialized["result"]["serverInfo"]["name"], "cs-next-extensions")
        listed = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, context)
        names = {tool["name"] for tool in listed["result"]["tools"]}
        self.assertEqual(names, {tool["name"] for tool in tools_for(True)})

    def test_read_tools_return_installed_and_search_results(self):
        context, client = self.context()
        listed = self.payload(self.call(context, "extensions.list_installed", {}))
        self.assertEqual(listed["mcp_servers"][0]["name"], "cs-next-project-readonly")
        self.assertEqual(listed["skills"][0]["name"], "web-research")
        self.assertFalse(listed["install_enabled"])
        search_skills = self.payload(self.call(context, "extensions.search_skills", {"query": "content", "limit": 3}))
        self.assertEqual(search_skills["skills"][0]["slug"], "content-planner")
        search_mcp = self.payload(self.call(context, "extensions.search_mcp", {"query": "youtube"}))
        self.assertEqual(search_mcp["items"][0]["id"], "youtube-mcp")
        self.assertEqual(client.calls, [
            ("list_mcp_servers",), ("list_skills_status",),
            ("search_skill_registry", "content", None, 3),
            ("search_mcp_registry", "youtube", None),
        ])

    def test_install_tools_are_disabled_without_operator_flag(self):
        context, client = self.context(allow_install=False)
        for tool, args in (
            ("extensions.save_skill", {"name": "Content Brief Helper", "description": "Plan", "content": "# Steps"}),
            ("extensions.install_skill", {"slug": "content-planner"}),
            ("extensions.install_mcp", {"id": "youtube-mcp"}),
        ):
            response = self.call(context, tool, args)
            self.assertTrue(response["result"]["isError"])
            self.assertIn("disabled", response["result"]["content"][0]["text"])
        self.assertEqual(client.calls, [])
        self.assertFalse(self.audit_file.exists())

    def test_install_tools_execute_and_write_audit_log(self):
        context, client = self.context(allow_install=True)
        saved = self.payload(self.call(context, "extensions.save_skill", {
            "name": "CS Content Brief Helper",
            "description": "Plan and draft content briefs",
            "content": "# Steps\n1. Read the brief.",
        }))
        self.assertTrue(saved["success"])
        self.assertEqual(saved["skill"], "cs-content-brief-helper")
        skill = self.payload(self.call(context, "extensions.install_skill", {"slug": "content-planner", "registry": "clawhub"}))
        self.assertTrue(skill["success"])
        mcp = self.payload(self.call(context, "extensions.install_mcp", {"id": "youtube-mcp"}))
        self.assertTrue(mcp["success"])
        self.assertEqual(mcp["server_id"], "mcp-1")
        self.assertEqual(
            stat.S_IMODE(self.audit_file.stat().st_mode) & 0o777,
            0o600,
        )
        records = [json.loads(line) for line in self.audit_file.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(item["event"], item["tool"], item["outcome"]) for item in records], [
            ("save_attempt", "extensions.save_skill", "started"),
            ("save_result", "extensions.save_skill", "success"),
            ("install_attempt", "extensions.install_skill", "started"),
            ("install_result", "extensions.install_skill", "success"),
            ("install_attempt", "extensions.install_mcp", "started"),
            ("install_result", "extensions.install_mcp", "success"),
        ])
        save_call = client.calls[0]
        self.assertEqual(save_call[0], "save_local_skill")
        self.assertIn("name: cs-content-brief-helper", save_call[3])
        self.assertTrue(save_call[3].startswith("---\n"))
        self.assertEqual(client.calls[1:], [
            ("install_skill", "content-planner", "clawhub"),
            ("install_mcp_server", "youtube-mcp", None),
        ])
        self.assertNotIn("gateway-secret-key", self.audit_file.read_text(encoding="utf-8"))

    def test_failed_install_is_audited_and_reported(self):
        context, client = self.context(allow_install=True)
        client.install_skill_result = {"success": False, "error": "Failed to download skill"}
        response = self.call(context, "extensions.install_skill", {"slug": "missing-skill"})
        self.assertTrue(response["result"]["isError"])
        self.assertIn("Failed to download skill", response["result"]["content"][0]["text"])
        records = [json.loads(line) for line in self.audit_file.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(records[-1]["event"], "install_result")
        self.assertIn("error:", records[-1]["outcome"])

    def test_install_mcp_requires_exactly_one_identifier(self):
        context, client = self.context(allow_install=True)
        for args in ({}, {"id": "x", "package": "y"}):
            response = self.call(context, "extensions.install_mcp", args)
            self.assertTrue(response["result"]["isError"])
        # No audit records for requests rejected before the gateway call.
        self.assertFalse(self.audit_file.exists())
        self.assertEqual(client.calls, [])

    def test_argument_validation_rejects_unknown_or_malformed_arguments(self):
        context, _ = self.context()
        extra = self.call(context, "extensions.list_installed", {"extra": True})
        self.assertTrue(extra["result"]["isError"])
        self.assertIn("Unexpected tool argument", extra["result"]["content"][0]["text"])
        missing = self.call(context, "extensions.search_skills", {})
        self.assertTrue(missing["result"]["isError"])
        bad_limit = self.call(context, "extensions.search_skills", {"query": "content", "limit": True})
        self.assertTrue(bad_limit["result"]["isError"])
        response = self.call(context, "extensions.list_installed", [])
        self.assertEqual(response["error"]["code"], -32602)

    def test_key_file_must_be_absolute_regular_non_symlink(self):
        with self.assertRaises(SystemExit):
            build_context(["--gateway-url", "http://127.0.0.1:4269", "--gateway-key-file", "relative-key"])
        symlink = self.root / "key-link"
        symlink.symlink_to(self.key_file)
        with self.assertRaises(SystemExit):
            build_context(["--gateway-url", "http://127.0.0.1:4269", "--gateway-key-file", str(symlink)])
        with self.assertRaises(SystemExit):
            build_context(["--gateway-url", "http://127.0.0.1:4269", "--gateway-key-file", str(self.root / "missing")])
        with self.assertRaises(SystemExit):
            build_context(["--gateway-url", "http://192.168.1.2:4269", "--gateway-key-file", str(self.key_file)])
        context = build_context([
            "--gateway-url", "http://127.0.0.1:4269",
            "--gateway-key-file", str(self.key_file),
            "--allow-install",
        ])
        self.assertTrue(context.allow_install)
        self.assertEqual(context.audit_log, self.root / "extension-audit.jsonl")

    def test_stdio_subprocess_lists_tools_without_leaking_key(self):
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ]
        payload = "\n".join(json.dumps(item) for item in requests) + "\n"
        completed = subprocess.run(
            [
                sys.executable, "-m", "engine.cybara_extensions_mcp",
                "--gateway-url", "http://127.0.0.1:4269",
                "--gateway-key-file", str(self.key_file),
                "--allow-install",
            ],
            input=payload, text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertNotIn("gateway-secret-key", completed.stdout)
        self.assertNotIn("gateway-secret-key", completed.stderr)
        responses = [json.loads(line) for line in completed.stdout.splitlines() if line.strip()]
        self.assertEqual([item["id"] for item in responses], [1, 2])
        names = {tool["name"] for tool in responses[1]["result"]["tools"]}
        self.assertEqual(names, {tool["name"] for tool in tools_for(True)})


if __name__ == "__main__":
    unittest.main()
