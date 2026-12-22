"""Narrow HTTP adapter for a loopback Cybara gateway.

This client only performs authenticated requests against a loopback gateway
that is already running in the app-private runtime. It never performs model
inference itself, never follows redirects, ignores environment proxies, and
never logs or returns the bearer key or provider credentials.
"""
from __future__ import annotations

import ipaddress
import json
import re
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_TEXT_CHARS = 16_000
SKILL_REGISTRIES = frozenset({"clawhub", "skills.sh", "github"})
MCP_REGISTRIES = frozenset({"official", "smithery", "mcp.so", "npm"})
_SKILL_SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
_EXTENSION_ID = re.compile(r"^[A-Za-z0-9@][A-Za-z0-9._/@:+-]{0,199}$")


class CybaraError(Exception):
    """A Cybara gateway request failed. Messages never contain credentials."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


def validate_loopback_base_url(value: Any) -> str:
    if not isinstance(value, str):
        raise CybaraError("URL gateway Cybara harus berupa teks")
    raw = value.strip()
    if not raw or len(raw) > 2048:
        raise CybaraError("URL gateway Cybara tidak valid")
    parsed = urlsplit(raw)
    if parsed.scheme not in {"http", "https"}:
        raise CybaraError("URL gateway Cybara harus HTTP(S)")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise CybaraError("URL gateway Cybara tidak boleh berisi kredensial atau query")
    if parsed.path not in {"", "/"}:
        raise CybaraError("URL gateway Cybara tidak boleh berisi path")
    hostname = parsed.hostname
    if not hostname:
        raise CybaraError("URL gateway Cybara tidak memiliki host")
    if hostname.lower() != "localhost":
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError as exc:
            raise CybaraError("Gateway Cybara hanya boleh diakses lewat loopback") from exc
        if not address.is_loopback:
            raise CybaraError("Gateway Cybara hanya boleh diakses lewat loopback")
    try:
        port = parsed.port
    except ValueError as exc:
        raise CybaraError("Port gateway Cybara tidak valid") from exc
    if port is None:
        port = 443 if parsed.scheme == "https" else 80
    if not 1 <= port <= 65535:
        raise CybaraError("Port gateway Cybara tidak valid")
    host = f"[{hostname}]" if ":" in hostname else hostname
    return f"{parsed.scheme}://{host}:{port}"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        raise CybaraError("Gateway Cybara tidak boleh mengalihkan permintaan")


def _urllib_transport(
    method: str, url: str, headers: dict[str, str], body: bytes | None, timeout: float,
) -> tuple[int, dict[str, str], bytes]:
    opener = build_opener(ProxyHandler({}), _NoRedirect)
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with opener.open(request, timeout=timeout) as response:
            data = response.read(MAX_RESPONSE_BYTES + 1)
            return response.status, dict(response.headers.items()), data
    except HTTPError as exc:
        try:
            data = exc.read(MAX_RESPONSE_BYTES + 1)
        except OSError:
            data = b""
        return exc.code, dict(exc.headers.items()) if exc.headers else {}, data
    except (URLError, OSError) as exc:
        raise CybaraError("Gateway Cybara tidak dapat dihubungi", retryable=True) from exc


Transport = Callable[[str, str, dict[str, str], bytes | None, float], tuple[int, dict[str, str], bytes]]


def _identifier(value: Any, field: str, limit: int = 200, required: bool = True) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise CybaraError(f"{field} harus berupa teks")
    clean = value.strip()
    if required and not clean:
        raise CybaraError(f"{field} wajib diisi")
    if len(clean) > limit or any(ord(c) < 32 for c in clean):
        raise CybaraError(f"{field} tidak valid atau terlalu panjang")
    return clean or None


def _query_text(value: Any, field: str = "query", limit: int = 200) -> str:
    if not isinstance(value, str):
        raise CybaraError(f"{field} harus berupa teks")
    clean = value.strip()
    if not clean or len(clean) > limit or any(ord(c) < 32 for c in clean):
        raise CybaraError(f"{field} tidak valid atau terlalu panjang")
    return clean


def _optional_registry(value: Any, allowed: frozenset[str], field: str = "registry") -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or value.strip() not in allowed:
        raise CybaraError(f"{field} harus salah satu dari: {', '.join(sorted(allowed))}")
    return value.strip()


def _extension_token(value: Any, field: str, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value.strip()):
        raise CybaraError(f"{field} tidak valid")
    return value.strip()


def _bounded_text(value: Any, limit: int = 500) -> str:
    if not isinstance(value, str):
        return ""
    clean = value.strip()
    return clean[:limit]


def _extract_text(body: Any, limit: int = MAX_TEXT_CHARS) -> tuple[str, bool]:
    for key in ("response", "reply", "content", "message", "text"):
        value = body.get(key) if isinstance(body, dict) else None
        if isinstance(value, str):
            return value[:limit], len(value) > limit
    encoded = json.dumps(body, ensure_ascii=False)
    return encoded[:limit], len(encoded) > limit


class CybaraClient:
    def __init__(
        self, base_url: str, api_key: str, *,
        timeout: float = 30.0, transport: Transport | None = None,
    ) -> None:
        self.base_url = validate_loopback_base_url(base_url)
        if not isinstance(api_key, str) or not api_key.strip() or len(api_key) > 1024:
            raise CybaraError("API key gateway Cybara tidak valid")
        if any(ord(c) < 32 for c in api_key):
            raise CybaraError("API key gateway Cybara tidak valid")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 300:
            raise CybaraError("Timeout gateway Cybara harus antara 0 dan 300 detik")
        self._api_key = api_key
        self.timeout = float(timeout)
        self._transport: Transport = transport or _urllib_transport

    def _request_json(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Accept": "application/json",
        }
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        try:
            status, _response_headers, raw = self._transport(
                method, self.base_url + path, headers, body, self.timeout,
            )
        except CybaraError:
            raise
        except Exception as exc:
            raise CybaraError("Gateway Cybara tidak dapat dihubungi", retryable=True) from exc
        if not isinstance(raw, (bytes, bytearray)):
            raise CybaraError("Respons gateway Cybara tidak valid")
        if len(raw) > MAX_RESPONSE_BYTES:
            raise CybaraError("Respons gateway Cybara terlalu besar")
        retryable = isinstance(status, int) and 500 <= status <= 599
        if not isinstance(status, int) or not 200 <= status <= 299:
            code = status if isinstance(status, int) else 0
            raise CybaraError(f"Gateway Cybara mengembalikan HTTP {code}", retryable=retryable)
        try:
            decoded = json.loads(raw.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise CybaraError("Respons gateway Cybara bukan JSON yang valid") from exc
        if not isinstance(decoded, (dict, list)):
            raise CybaraError("Respons gateway Cybara tidak valid")
        return decoded

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        decoded = self._request_json(method, path, payload)
        if not isinstance(decoded, dict):
            raise CybaraError("Respons gateway Cybara tidak valid")
        return decoded

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/api/health")

    def chat(self, agent_id: str, message: str, *, session_id: str | None = None) -> dict[str, Any]:
        clean_agent = _identifier(agent_id, "agent_id")
        clean_message = _identifier(message, "message", limit=16_000)
        clean_session = _identifier(session_id, "session_id", required=False)
        payload: dict[str, Any] = {"agentId": clean_agent, "message": clean_message}
        if clean_session is not None:
            payload["sessionId"] = clean_session
        body = self._request("POST", "/api/chat", payload)
        raw_session = body.get("sessionId", body.get("session_id"))
        clean_returned_session = raw_session if isinstance(raw_session, str) and len(raw_session) <= 200 else None
        text, truncated = _extract_text(body)
        return {"session_id": clean_returned_session, "response": text, "truncated": truncated}

    def list_mcp_servers(self) -> list[dict[str, Any]]:
        body = self._request_json("GET", "/api/mcp/servers")
        if not isinstance(body, list):
            raise CybaraError("Daftar MCP server Cybara tidak valid")
        servers = []
        for item in body[:200]:
            if not isinstance(item, dict):
                continue
            servers.append({
                key: item[key] for key in ("id", "name", "status", "toolCount", "transport", "enabled")
                if key in item
            })
        return servers

    def list_skills_status(self) -> list[dict[str, Any]]:
        body = self._request("GET", "/api/skills/status")
        items = body.get("skills")
        if not isinstance(items, list):
            raise CybaraError("Status skill Cybara tidak valid")
        skills = []
        for item in items[:200]:
            if not isinstance(item, dict):
                continue
            skills.append({
                "name": _bounded_text(item.get("name"), 120),
                "description": _bounded_text(item.get("description"), 300),
                "source": _bounded_text(item.get("source"), 40),
                "eligible": item.get("eligible") is True,
                "disabled": item.get("disabled") is True,
            })
        return skills

    def search_skill_registry(
        self, query: str, *, registry: str | None = None, limit: int = 10,
    ) -> dict[str, Any]:
        clean_query = _query_text(query)
        clean_registry = _optional_registry(registry, SKILL_REGISTRIES)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20:
            raise CybaraError("limit harus 1–20")
        params = {"q": clean_query, "limit": str(limit)}
        if clean_registry is not None:
            params["registry"] = clean_registry
        body = self._request_json("GET", "/api/skills/registry/search?" + urlencode(params))
        if not isinstance(body, dict) or not isinstance(body.get("skills"), list):
            raise CybaraError("Hasil pencarian skill Cybara tidak valid")
        skills = []
        for item in body["skills"][:40]:
            if not isinstance(item, dict):
                continue
            skills.append({
                "slug": _bounded_text(item.get("slug"), 120),
                "name": _bounded_text(item.get("name"), 120),
                "description": _bounded_text(item.get("description"), 500),
                "registry": _bounded_text(item.get("registry"), 40),
            })
        registries = [_bounded_text(value, 40) for value in body.get("registries", [])[:20] if isinstance(value, str)]
        return {"registries": registries, "skills": skills[:20]}

    def install_skill(self, slug: str, *, registry: str | None = None) -> dict[str, Any]:
        clean_slug = _extension_token(slug, "slug", _SKILL_SLUG)
        clean_registry = _optional_registry(registry, SKILL_REGISTRIES)
        payload: dict[str, Any] = {"slug": clean_slug}
        if clean_registry is not None:
            payload["registry"] = clean_registry
        return self._request("POST", "/api/skills/install", payload)

    def search_mcp_registry(self, query: str, *, registry: str | None = None) -> list[dict[str, Any]]:
        clean_query = _query_text(query)
        clean_registry = _optional_registry(registry, MCP_REGISTRIES)
        params = {"q": clean_query}
        if clean_registry is not None:
            params["registry"] = clean_registry
        body = self._request_json("GET", "/api/mcp/registry/search?" + urlencode(params))
        if not isinstance(body, list):
            raise CybaraError("Hasil pencarian MCP Cybara tidak valid")
        results = []
        for item in body[:200]:
            if not isinstance(item, dict):
                continue
            results.append({
                "id": _bounded_text(item.get("id"), 200),
                "name": _bounded_text(item.get("name"), 160),
                "description": _bounded_text(item.get("description"), 500),
                "registry": _bounded_text(item.get("registry"), 40),
                "package": _bounded_text(item.get("package"), 200),
                "installType": _bounded_text(item.get("installType"), 20),
            })
        return results[:20]

    def save_local_skill(
        self,
        name: str,
        *,
        description: str,
        content: str,
    ) -> dict[str, Any]:
        """Save a local Cybara skill through POST /api/skills.

        Callers should provide SKILL.md content that starts with YAML
        frontmatter (name/description) so Cybara's skills loader accepts it.
        """
        name_text = _query_text(name, "Nama skill", 80)
        description_text = _query_text(description, "Deskripsi skill", 500)
        if not isinstance(content, str):
            raise CybaraError("Konten skill harus berupa teks")
        content_text = content.strip()
        if not content_text or len(content_text) > 60000:
            raise CybaraError("Konten skill tidak valid atau terlalu panjang")
        body = self._request_json(
            "POST", "/api/skills",
            {"name": name_text, "description": description_text, "content": content_text},
        )
        if not isinstance(body, dict):
            raise CybaraError("Cybara responded with an invalid skill payload")
        error = body.get("error")
        if isinstance(error, str) and error.strip():
            raise CybaraError(f"Cybara skill save failed: {error.strip()[:300]}")
        if body.get("success") is False or not (body.get("name") or body.get("location")):
            raise CybaraError("Cybara skill save failed")
        return body

    def install_mcp_server(
        self,
        *,
        server_id: str | None = None,
        package: str | None = None,
    ) -> dict[str, Any]:
        if (server_id is None) == (package is None):
            raise CybaraError("Sebutkan tepat satu dari server_id atau package")
        payload: dict[str, Any] = {"trustedAction": True}
        if server_id is not None:
            payload["id"] = _extension_token(server_id, "id", _EXTENSION_ID)
        else:
            payload["package"] = _extension_token(package, "package", _EXTENSION_ID)
        return self._request("POST", "/api/mcp/registry/install", payload)
