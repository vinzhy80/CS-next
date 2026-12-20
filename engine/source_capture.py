"""Bounded, SSRF-aware HTTP source capture for the Research Engine.

This adapter captures textual HTTP(S) sources only. It does not treat fetched
content as verified evidence; callers must attach reviewed excerpts to claims.
"""
from __future__ import annotations

import hashlib
import ipaddress
import socket
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


MAX_SOURCE_BYTES = 1_000_000
DEFAULT_TIMEOUT = 8.0
MAX_REDIRECTS = 3
ALLOWED_CONTENT_TYPES = frozenset({
    "text/html", "application/xhtml+xml", "text/plain",
})


class SourceCaptureError(ValueError):
    """A source could not be captured safely or completely."""


def _validate_public_http_url(url: str, resolver=socket.getaddrinfo) -> str:
    if not isinstance(url, str) or len(url) > 2048:
        raise SourceCaptureError("URL sumber tidak valid")
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError
        if parsed.username or parsed.password:
            raise ValueError
        if parsed.port not in (None, 80, 443):
            raise ValueError
        host = parsed.hostname.rstrip(".").encode("idna").decode("ascii")
        if not host or host == "localhost" or host.endswith(".localhost"):
            raise ValueError
        addresses = resolver(host, parsed.port or (443 if parsed.scheme == "https" else 80),
                             type=socket.SOCK_STREAM)
        if not addresses:
            raise ValueError
        for item in addresses:
            address = ipaddress.ip_address(item[4][0].split("%", 1)[0])
            if not address.is_global:
                raise ValueError
        return url
    except (ValueError, UnicodeError, OSError, socket.gaierror) as exc:
        raise SourceCaptureError("URL sumber mengarah ke host/IP yang tidak diizinkan") from exc


class _SafeRedirectHandler(HTTPRedirectHandler):
    def __init__(self, resolver, max_redirects: int):
        super().__init__()
        self.resolver = resolver
        self.max_redirects = max_redirects
        self.redirect_count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.redirect_count += 1
        if self.redirect_count > self.max_redirects:
            raise SourceCaptureError("Batas pengalihan sumber terlampaui")
        target = urljoin(req.full_url, newurl)
        _validate_public_http_url(target, self.resolver)
        return super().redirect_request(req, fp, code, msg, headers, target)


class _TextExtractor(HTMLParser):
    BLOCKS = frozenset({"p", "div", "section", "article", "h1", "h2", "h3",
                        "h4", "li", "blockquote", "br", "tr"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0
        self.title_parts: list[str] = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg", "nav", "footer"}:
            self.hidden += 1
        if tag == "title":
            self.in_title = True
        if not self.hidden and tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg", "nav", "footer"} and self.hidden:
            self.hidden -= 1
        if tag == "title":
            self.in_title = False
        if not self.hidden and tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)
        if not self.hidden:
            self.parts.append(data)


def _extract(body: bytes, content_type: str) -> tuple[str, str, str]:
    charset = "utf-8"
    for part in content_type.split(";")[1:]:
        key, _, value = part.strip().partition("=")
        if key.lower() == "charset" and value.strip():
            charset = value.strip().strip('"').strip("'")
    try:
        decoded = body.decode(charset, errors="replace")
    except LookupError:
        decoded = body.decode("utf-8", errors="replace")
    if content_type.split(";", 1)[0].strip().lower() in {"text/html", "application/xhtml+xml"}:
        parser = _TextExtractor()
        try:
            parser.feed(decoded)
            parser.close()
        except Exception as exc:
            raise SourceCaptureError("Ekstraksi HTML gagal") from exc
        text = "".join(parser.parts)
        title = " ".join(" ".join(parser.title_parts).split())[:300]
    else:
        text, title = decoded, ""
    normalized = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not normalized:
        raise SourceCaptureError("Sumber berhasil diambil tetapi teks tidak dapat diekstrak")
    return title, normalized, charset


def capture_source(
    url: str, *, timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_SOURCE_BYTES, max_redirects: int = MAX_REDIRECTS,
    resolver=socket.getaddrinfo,
) -> dict[str, Any]:
    """Fetch and persistable-capture a public textual source with strict bounds."""
    if (not isinstance(max_bytes, int) or isinstance(max_bytes, bool)
            or not 1 <= max_bytes <= MAX_SOURCE_BYTES):
        raise SourceCaptureError("Batas ukuran sumber tidak valid")
    if (not isinstance(timeout, (int, float)) or isinstance(timeout, bool)
            or not 0 < timeout <= 30):
        raise SourceCaptureError("Timeout sumber tidak valid")
    if (not isinstance(max_redirects, int) or isinstance(max_redirects, bool)
            or not 0 <= max_redirects <= MAX_REDIRECTS):
        raise SourceCaptureError("Batas pengalihan sumber tidak valid")
    _validate_public_http_url(url, resolver)
    handler = _SafeRedirectHandler(resolver, max_redirects)
    opener = build_opener(handler)
    request = Request(url, headers={"User-Agent": "CS-next-Research/1.0",
                                    "Accept": "text/html,application/xhtml+xml,text/plain"})
    started = time.monotonic()
    try:
        with opener.open(request, timeout=timeout) as response:
            final_url = response.geturl()
            _validate_public_http_url(final_url, resolver)
            status = getattr(response, "status", 200)
            if status < 200 or status >= 300:
                raise SourceCaptureError(f"HTTP sumber gagal: {status}")
            content_type = response.headers.get("Content-Type", "").lower()
            media_type = content_type.split(";", 1)[0].strip()
            if media_type not in ALLOWED_CONTENT_TYPES:
                raise SourceCaptureError("Jenis konten sumber tidak didukung")
            declared = response.headers.get("Content-Length")
            if declared:
                try:
                    if int(declared) > max_bytes:
                        raise SourceCaptureError("Ukuran sumber melampaui batas")
                except ValueError:
                    raise SourceCaptureError("Content-Length sumber tidak valid")
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise SourceCaptureError("Ukuran sumber melampaui batas")
            title, text, charset = _extract(body, content_type)
            captured_at = datetime.now(timezone.utc).isoformat()
            return {
                "schema_version": 1,
                "requested_url": url,
                "final_url": final_url,
                "http_status": status,
                "content_type": media_type,
                "charset": charset,
                "title": title,
                "text": text,
                "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "body_bytes": len(body),
                "captured_at": captured_at,
                "duration_ms": round((time.monotonic() - started) * 1000),
                "capture_state": "captured",
                "verification_state": "not_verified",
            }
    except SourceCaptureError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise SourceCaptureError(f"Gagal mengambil sumber: {exc}") from exc
