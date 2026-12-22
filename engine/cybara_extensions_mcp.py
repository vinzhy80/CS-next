"""MCP server that lets the agent inspect, search, and install Cybara extensions.

The server runs as a Cybara stdio MCP child. It talks only to the loopback
Cybara gateway using the gateway key read from a mode-600 file. The key is
never placed in arguments, logs, or tool results.

Install tools are exposed only when the process is started with
``--allow-install``. Every install attempt and result is appended to an audit
log before/after the gateway call. MCP installs always use the gateway's
registry install route with ``trustedAction=true`` and only accept a registry
server ID or package name.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine.cybara_adapter import (
    CybaraClient,
    CybaraError,
    MCP_REGISTRIES,
    SKILL_REGISTRIES,
    validate_loopback_base_url,
)

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "cs-next-extensions", "version": "0.1.0"}
MAX_MESSAGE_BYTES = 2 * 1024 * 1024


class MCPError(Exception):
    pass


class ExtensionContext:
    def __init__(self, client: CybaraClient, *, allow_install: bool, audit_log: Path) -> None:
        self.client = client
        self.allow_install = allow_install
        self.audit_log = audit_log


READ_TOOLS = [
    {
        "name": "extensions.list_installed",
        "description": "List installed Cybara MCP servers and skills with their status. Read-only. Use this before recommending an extension to see what is already available.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "extensions.search_skills",
        "description": "Search Cybara skill registries for reusable procedures. Read-only. Use when a content workflow needs a capability that is not installed. Prefer searching first, then installing a matching result with extensions.install_skill.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 200},
                "registry": {"type": "string", "enum": sorted(SKILL_REGISTRIES)},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "extensions.search_mcp",
        "description": "Search the Cybara MCP registry for external tools that add a missing content capability. Read-only. Prefer searching first, then installing a matching result with extensions.install_mcp.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 200},
                "registry": {"type": "string", "enum": sorted(MCP_REGISTRIES)},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
]

INSTALL_TOOLS = [
    {
        "name": "extensions.save_skill",
        "description": "Save a reusable local SKILL.md procedure learned from content work so future sessions can reuse it. Provide a short name, a one-line description, and the markdown procedure body. This server adds the YAML frontmatter required by Cybara's skills loader. The action is recorded in the extension audit log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "minLength": 1, "maxLength": 80},
                "description": {"type": "string", "minLength": 1, "maxLength": 500},
                "content": {"type": "string", "minLength": 1, "maxLength": 60000},
            },
            "required": ["name", "description", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "extensions.install_skill",
        "description": "Install one skill from a Cybara skill registry by its exact slug and registry returned by extensions.search_skills. The action is recorded in the extension audit log. Use only when the current content workflow needs the skill.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "minLength": 1, "maxLength": 80},
                "registry": {"type": "string", "enum": sorted(SKILL_REGISTRIES)},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
    },
    {
        "name": "extensions.install_mcp",
        "description": "Install one MCP server from the Cybara MCP registry. Provide either the exact registry server ID or package returned by extensions.search_mcp. This installs executable third-party server code and is recorded in the extension audit log. Use only when the current content workflow needs the capability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "minLength": 1, "maxLength": 200},
                "package": {"type": "string", "minLength": 1, "maxLength": 200},
            },
            "additionalProperties": False,
        },
    },
]


def tools_for(allow_install: bool) -> list[dict[str, Any]]:
    return READ_TOOLS + (INSTALL_TOOLS if allow_install else [])


def _audit(context: ExtensionContext, event: str, tool: str, args: dict[str, Any], outcome: str) -> None:
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "tool": tool,
        "args": args,
        "outcome": outcome,
    }
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(context.audit_log, flags, 0o600)
    except OSError as exc:
        raise MCPError("Extension audit log cannot be opened") from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise MCPError("Extension audit log must be a regular file")
        os.write(fd, line.encode("utf-8"))
        os.fsync(fd)
    except OSError as exc:
        raise MCPError("Extension audit log cannot be written") from exc
    finally:
        os.close(fd)


def _require_keys(args: Any, allowed: set[str], required: set[str]) -> dict[str, Any]:
    if not isinstance(args, dict):
        raise MCPError("Tool arguments must be an object")
    if set(args) - allowed:
        raise MCPError("Unexpected tool argument")
    missing = required - set(args)
    if missing:
        raise MCPError("Missing required tool argument: " + ", ".join(sorted(missing)))
    return args


def _bounded_error(body: dict[str, Any], fallback: str) -> str:
    error = body.get("error")
    if isinstance(error, str) and error.strip():
        return error.strip()[:300]
    message = body.get("message")
    if isinstance(message, str) and message.strip():
        return message.strip()[:300]
    return fallback


def _skill_slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    if not slug:
        raise MCPError("Skill name must contain letters or numbers")
    return slug[:60].rstrip("-")


def _skill_document(name: str, description: str, content: str) -> tuple[str, str]:
    display_name = " ".join(name.split())
    if not display_name or len(display_name) > 80:
        raise MCPError("Skill name must be 1 to 80 characters")
    slug = _skill_slugify(display_name)
    summary = " ".join(description.split())
    if not summary or len(summary) > 500 or any(ord(c) < 32 for c in summary):
        raise MCPError("Skill description must be one line of 1 to 500 characters")
    body = content.strip()
    if not body or len(body) > 60000:
        raise MCPError("Skill content must be 1 to 60000 characters")
    if body.startswith("---"):
        raise MCPError("Provide the procedure body only; the server adds YAML frontmatter")
    document = (
        "---\n"
        f"name: {slug}\n"
        f"description: {json.dumps(summary, ensure_ascii=False)}\n"
        "---\n\n"
        f"# {display_name}\n\n{body}\n"
    )
    return display_name, document


def call_tool(name: str, args: Any, context: ExtensionContext) -> dict[str, Any]:
    if name == "extensions.list_installed":
        _require_keys(args, set(), set())
        return {
            "mcp_servers": context.client.list_mcp_servers(),
            "skills": context.client.list_skills_status(),
            "install_enabled": context.allow_install,
        }
    if name == "extensions.search_skills":
        clean = _require_keys(args, {"query", "registry", "limit"}, {"query"})
        limit = clean.get("limit", 10)
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise MCPError("limit must be an integer between 1 and 20")
        return context.client.search_skill_registry(
            clean["query"], registry=clean.get("registry"), limit=limit,
        )
    if name == "extensions.search_mcp":
        clean = _require_keys(args, {"query", "registry"}, {"query"})
        results = context.client.search_mcp_registry(
            clean["query"], registry=clean.get("registry"),
        )
        return {"items": results, "returned": len(results)}
    if name in {"extensions.save_skill", "extensions.install_skill", "extensions.install_mcp"}:
        if not context.allow_install:
            raise MCPError("Extension install is disabled; operator approval is required")
        if name == "extensions.save_skill":
            clean = _require_keys(args, {"name", "description", "content"}, {"name", "description", "content"})
            for key in ("name", "description", "content"):
                if not isinstance(clean[key], str):
                    raise MCPError(f"{key} must be a string")
            display_name, document = _skill_document(clean["name"], clean["description"], clean["content"])
            audit_args = {"name": display_name}
            _audit(context, "save_attempt", name, audit_args, "started")
            try:
                body = context.client.save_local_skill(
                    display_name, description=" ".join(clean["description"].split()), content=document,
                )
            except (CybaraError, MCPError) as exc:
                _audit(context, "save_result", name, audit_args, f"error: {str(exc)[:200]}")
                raise
            _audit(context, "save_result", name, audit_args, "success")
            saved_name = body.get("name") if isinstance(body, dict) else None
            return {
                "success": True,
                "skill": saved_name if isinstance(saved_name, str) else _skill_slugify(display_name),
                "message": "Skill saved. It is now available to future sessions via skill_load.",
            }
        if name == "extensions.install_skill":
            clean = _require_keys(args, {"slug", "registry"}, {"slug"})
            audit_args = {"slug": clean["slug"], "registry": clean.get("registry")}
            _audit(context, "install_attempt", name, audit_args, "started")
            try:
                body = context.client.install_skill(clean["slug"], registry=clean.get("registry"))
                if body.get("success") is not True:
                    raise MCPError(_bounded_error(body, "Skill install failed"))
            except (CybaraError, MCPError) as exc:
                _audit(context, "install_result", name, audit_args, f"error: {str(exc)[:200]}")
                raise
            _audit(context, "install_result", name, audit_args, "success")
            return {
                "success": True,
                "slug": clean["slug"],
                "registry": clean.get("registry"),
                "message": "Skill installed. It is available to future sessions via skill_load.",
            }
        clean = _require_keys(args, {"id", "package"}, set())
        if ("id" in clean) == ("package" in clean):
            raise MCPError("Provide exactly one of id or package")
        audit_args = {"id": clean.get("id"), "package": clean.get("package")}
        _audit(context, "install_attempt", name, audit_args, "started")
        try:
            body = context.client.install_mcp_server(
                server_id=clean.get("id"), package=clean.get("package"),
            )
            succeeded = body.get("success") is True or (
                "success" not in body and bool(body.get("id"))
            )
            if not succeeded:
                raise MCPError(_bounded_error(body, "MCP server install failed"))
        except (CybaraError, MCPError) as exc:
            _audit(context, "install_result", name, audit_args, f"error: {str(exc)[:200]}")
            raise
        _audit(context, "install_result", name, audit_args, "success")
        server_id = body.get("id") or body.get("server_id") or ""
        return {
            "success": True,
            "server_id": server_id if isinstance(server_id, str) else "",
            "message": "MCP server installed. Run extensions.list_installed or tool_search to discover its tools.",
        }
    raise MCPError("Unknown tool")


def handle_message(message: dict[str, Any], context: ExtensionContext) -> dict[str, Any] | None:
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    method = message.get("method")
    request_id = message.get("id")
    if not isinstance(method, str):
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32600, "message": "Invalid Request"}}
    if "id" not in message:
        return None
    if request_id is None or isinstance(request_id, bool) or not isinstance(request_id, (str, int)):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        params = message.get("params")
        if not isinstance(params, dict) or not isinstance(params.get("protocolVersion"), str):
            return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": "initialize requires params.protocolVersion"}}
        return {
            "jsonrpc": "2.0", "id": request_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": tools_for(context.allow_install)}}
    if method == "tools/call":
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        name = params.get("name")
        args = params.get("arguments", {})
        if not isinstance(name, str) or not isinstance(args, dict):
            return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": "Invalid tool arguments"}}
        try:
            result = call_tool(name, args, context)
            encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
            return {"jsonrpc": "2.0", "id": request_id, "result": {"content": [{"type": "text", "text": encoded}], "isError": False}}
        except (MCPError, CybaraError) as exc:
            return {"jsonrpc": "2.0", "id": request_id, "result": {"content": [{"type": "text", "text": str(exc)}], "isError": True}}
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "Method not found"}}


def _read_api_key(path_value: str) -> tuple[str, Path]:
    candidate = Path(path_value)
    if not candidate.is_absolute():
        raise ValueError("--gateway-key-file must be an absolute path")
    try:
        if candidate.is_symlink() or not candidate.is_file():
            raise ValueError("--gateway-key-file must be an existing, non-symlink regular file")
        raw = candidate.read_bytes()
    except OSError as exc:
        raise ValueError("--gateway-key-file cannot be read") from exc
    if len(raw) > 4096:
        raise ValueError("--gateway-key-file is too large")
    try:
        key = raw.decode("utf-8").strip()
    except UnicodeError as exc:
        raise ValueError("--gateway-key-file must be UTF-8 text") from exc
    if not key or len(key) > 1024 or any(ord(c) < 32 for c in key):
        raise ValueError("--gateway-key-file contains an invalid key")
    return key, candidate.resolve(strict=True)


def _validate_audit_path(value: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        raise ValueError("--audit-log must be an absolute path")
    if candidate.is_symlink():
        raise ValueError("--audit-log must not be a symlink")
    parent = candidate.parent
    try:
        if parent.is_symlink() or not parent.is_dir():
            raise ValueError("--audit-log parent must be an existing, non-symlink directory")
    except OSError as exc:
        raise ValueError("--audit-log parent must be an existing, non-symlink directory") from exc
    return candidate


def build_context(argv: list[str] | None = None) -> ExtensionContext:
    parser = argparse.ArgumentParser(description="CS-next Cybara extension manager MCP server")
    parser.add_argument("--gateway-url", required=True, metavar="LOOPBACK_URL")
    parser.add_argument("--gateway-key-file", required=True, metavar="ABSOLUTE_FILE")
    parser.add_argument("--audit-log", default=None, metavar="ABSOLUTE_FILE")
    parser.add_argument("--allow-install", action="store_true")
    options = parser.parse_args(argv)
    try:
        base_url = validate_loopback_base_url(options.gateway_url)
        api_key, key_path = _read_api_key(options.gateway_key_file)
        audit_value = options.audit_log or str(key_path.parent / "extension-audit.jsonl")
        audit_log = _validate_audit_path(audit_value)
        client = CybaraClient(base_url, api_key)
    except (CybaraError, ValueError) as exc:
        parser.error(str(exc))
        raise AssertionError("unreachable")
    return ExtensionContext(client, allow_install=options.allow_install, audit_log=audit_log)


def main() -> None:
    context = build_context()
    while True:
        line = sys.stdin.buffer.readline(MAX_MESSAGE_BYTES + 1)
        if not line:
            break
        if len(line) > MAX_MESSAGE_BYTES:
            print("cs-next extensions MCP request rejected: message exceeds 2 MiB", file=sys.stderr, flush=True)
            while line and not line.endswith(b"\n"):
                line = sys.stdin.buffer.readline(MAX_MESSAGE_BYTES + 1)
            continue
        message: Any = None
        try:
            message = json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError):
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        try:
            response = handle_message(message, context)
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False, separators=(",", ":")) + "\n")
                sys.stdout.flush()
        except Exception as exc:
            print(f"cs-next extensions MCP request failed: {type(exc).__name__}", file=sys.stderr, flush=True)
            request_id = message.get("id") if isinstance(message, dict) else None
            if request_id is not None:
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": request_id, "error": {"code": -32603, "message": "Internal server error"}}) + "\n")
                sys.stdout.flush()


if __name__ == "__main__":
    main()
