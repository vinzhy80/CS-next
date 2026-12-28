"""Bounded, SSRF-aware HTTP source capture for the Research Engine.

This adapter captures textual HTTP(S) sources only. It does not treat fetched
content as verified evidence; callers must attach reviewed excerpts to claims.

Transport hardening (validated-IP socket pinning):

- Each hostname is resolved exactly once per connection attempt through the
  injected resolver; every returned address must be a global unicast address.
  Hostnames whose DNS answers include loopback, private, link-local,
  multicast, reserved, unspecified, CGNAT or IPv4-mapped-unsafe addresses are
  rejected in full before any connection is attempted.
- The TCP socket connects only to one of the pre-validated addresses
  (validated-IP pinning). The transport never performs its own second name
  resolution, so DNS answers cannot change between validation and use
  (DNS rebinding / time-of-check-time-of-use mitigation).
- The HTTP Host header always carries the original hostname. For HTTPS, TLS
  SNI and certificate hostname verification use the original hostname against
  the pinned connection; certificate verification is never disabled.
- Redirect destinations are revalidated and pinned independently per hop,
  the redirect budget is enforced, and HTTPS-to-HTTP downgrades are rejected
  before the next connection is attempted.
- Environment-configured HTTP(S) proxies are ignored: this adapter always
  makes direct pinned connections through ``http.client``, so a proxy cannot
  bypass validation.

Residual risks: pinning prevents connections to unvalidated addresses, but it
does not authenticate remote content, protect against a compromised public
host, or defend against a malicious resolver that only returns attacker-
controlled public addresses.
"""
from __future__ import annotations

import hashlib
import http.client
import ipaddress
import re
import socket
import ssl
import time
import zlib
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit


MAX_SOURCE_BYTES = 1_000_000
DEFAULT_TIMEOUT = 8.0
MAX_REDIRECTS = 3
ALLOWED_CONTENT_TYPES = frozenset({
    "text/html", "application/xhtml+xml", "text/plain", "application/pdf",
})
MAX_PDF_PAGES = 200
MAX_PDF_TEXT_CHARACTERS = 500_000
_HTML_CONTENT_TYPES = frozenset({"text/html", "application/xhtml+xml"})
_UNSAFE_HOST_ERROR = "URL sumber mengarah ke host/IP yang tidak diizinkan"

_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


class SourceCaptureError(ValueError):
    """A source could not be captured safely or completely."""


def _parse_public_http_url(url: str) -> tuple[Any, str, int]:
    """Structurally validate a public HTTP(S) URL.

    Returns (parsed, normalized_host, port). Raises SourceCaptureError on
    structural problems: bad scheme, embedded credentials, disallowed or
    invalid port, IDN failure, loopback hostnames, over-long URLs. This
    helper never touches DNS.
    """
    if not isinstance(url, str) or len(url) > 2048:
        raise SourceCaptureError("URL sumber tidak valid")
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as exc:
        raise SourceCaptureError("URL sumber tidak valid") from exc
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise SourceCaptureError("URL sumber tidak valid")
    if parsed.username or parsed.password:
        raise SourceCaptureError("URL sumber tidak valid")
    if port not in (None, 80, 443):
        raise SourceCaptureError("URL sumber tidak valid")
    try:
        host = parsed.hostname.rstrip(".").encode("idna").decode("ascii")
    except (UnicodeError, ValueError, OSError) as exc:
        raise SourceCaptureError("URL sumber tidak valid") from exc
    if not host or host == "localhost" or host.endswith(".localhost"):
        raise SourceCaptureError("URL sumber tidak valid")
    return parsed, host, port or (443 if parsed.scheme == "https" else 80)


def _is_unsafe_address(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """True when an address must never be connected to."""
    if address.version == 6:
        mapped = address.ipv4_mapped
        if mapped is not None:
            # Validate the embedded IPv4 address of IPv4-mapped IPv6 answers.
            address = mapped
    return (
        address.is_loopback
        or address.is_private
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
        or not address.is_global
        or address in _CGNAT_NETWORK
    )


def _validated_pinned_addresses(host: str, port: int, resolver) -> list[str]:
    """Resolve host once; every DNS answer must be a safe global address.

    Returns the validated address strings in resolver order. Raises
    SourceCaptureError if resolution fails or any answer is unsafe. Callers
    must pin every connection attempt to these addresses only.
    """
    try:
        answers = resolver(host, port, type=socket.SOCK_STREAM)
    except (OSError, socket.gaierror, UnicodeError) as exc:
        raise SourceCaptureError(_UNSAFE_HOST_ERROR) from exc
    if not answers:
        raise SourceCaptureError(_UNSAFE_HOST_ERROR)
    pinned: list[str] = []
    for item in answers:
        try:
            raw = item[4][0].split("%", 1)[0]
            address = ipaddress.ip_address(raw)
        except (ValueError, IndexError, AttributeError, TypeError) as exc:
            raise SourceCaptureError(_UNSAFE_HOST_ERROR) from exc
        if _is_unsafe_address(address):
            raise SourceCaptureError(_UNSAFE_HOST_ERROR)
        pinned.append(raw)
    if not pinned:
        raise SourceCaptureError(_UNSAFE_HOST_ERROR)
    return pinned


def _validate_public_http_url(url: str, resolver=socket.getaddrinfo) -> str:
    """Validate structure and DNS answers of a public HTTP(S) URL."""
    parsed, host, port = _parse_public_http_url(url)
    _validated_pinned_addresses(host, port, resolver)
    return url


class _PinnedHTTPConnection(http.client.HTTPConnection):
    """HTTP connection whose socket is pinned to validated public IPs.

    ``host`` stays the original hostname so the Host header is preserved; the
    socket only ever connects to addresses returned by
    ``_validated_pinned_addresses``. The hostname is never resolved here.
    """

    def __init__(self, host: str, port: int, *, timeout: float,
                 pinned_addresses: list[str]):
        super().__init__(host, port, timeout=timeout)
        self._pinned_addresses = tuple(pinned_addresses)

    def connect(self) -> None:
        """Connect only to validated addresses; never re-resolve the hostname."""
        last_error: OSError | None = None
        for address in self._pinned_addresses:
            try:
                # type: ignore[attr-defined]
                self.sock = self._create_connection(
                    (address, self.port), self.timeout, self.source_address)
            except OSError as exc:
                last_error = exc
                continue
            try:
                self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            return
        raise SourceCaptureError(
        f"Gagal mengambil sumber: {last_error}") from last_error


class _PinnedHTTPSConnection(_PinnedHTTPConnection):
    """HTTPS connection pinned to validated IPs with SNI + certificate checks.

    The TLS layer uses the original hostname for SNI and certificate hostname
    verification; verification is never disabled.
    """

    def __init__(self, host: str, port: int, *, timeout: float,
                 pinned_addresses: list[str],
                 ssl_context: ssl.SSLContext | None = None):
        super().__init__(host, port, timeout=timeout,
                         pinned_addresses=pinned_addresses)
        self._ssl_context = ssl_context or ssl.create_default_context()

    def connect(self) -> None:
        super().connect()
        # server_hostname = original hostname -> TLS SNI and certificate
        # hostname verification against the pinned connection; never disabled.
        self.sock = self._ssl_context.wrap_socket(self.sock, server_hostname=self.host)


def _open_pinned_connection(scheme: str, host: str, port: int, *,
                            timeout: float, pinned_addresses: list[str]):
    """Build the pinned connection for one hop. Direct connection only."""
    if scheme == "https":
        return _PinnedHTTPSConnection(
            host, port, timeout=timeout, pinned_addresses=pinned_addresses)
    return _PinnedHTTPConnection(
        host, port, timeout=timeout, pinned_addresses=pinned_addresses)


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
        forbidden = {"script", "style", "noscript", "svg", "nav", "footer"}
        if tag in forbidden and self.hidden:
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


def _pdf_literal(raw: bytes) -> str:
    output = bytearray()
    index = 0
    while index < len(raw):
        byte = raw[index]
        if byte != 0x5C:  # backslash
            output.append(byte)
            index += 1
            continue
        index += 1
        if index >= len(raw):
            break
        escape = raw[index]
        mapping = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
        if escape in mapping:
            output.append(mapping[escape])
            index += 1
        elif 0x30 <= escape <= 0x37:
            digits = raw[index:index + 3]
            match = re.match(rb"[0-7]{1,3}", digits)
            output.append(int(match.group(0), 8) & 0xFF if match else escape)
            index += len(match.group(0)) if match else 1
        elif escape in (10, 13):
            index += 1
        else:
            output.append(escape)
            index += 1
    return output.decode("latin-1", errors="replace")


def _pdf_text_from_content(content: bytes) -> str:
    blocks: list[str] = []
    for block in re.findall(rb"BT(.*?)ET", content, re.S):
        parts: list[str] = []
        for token in re.finditer(rb"\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>", block):
            raw = token.group(0)
            if raw.startswith(b"("):
                text = _pdf_literal(raw[1:-1])
            else:
                hex_digits = re.sub(rb"\s", b"", raw[1:-1])
                if len(hex_digits) % 2:
                    hex_digits += b"0"
                try:
                    text = bytes.fromhex(hex_digits.decode("ascii")).decode("latin-1", errors="replace")
                except ValueError:
                    continue
            if text:
                parts.append(text)
        joined = " ".join(" ".join(parts).split())
        if joined:
            blocks.append(joined)
    return "\n".join(blocks)


def _pdf_objects(body: bytes) -> dict[int, bytes]:
    objects: dict[int, bytes] = {}
    for match in re.finditer(rb"(\d+)\s+\d+\s+obj\b(.*?)\bendobj", body, re.S):
        objects[int(match.group(1))] = match.group(2)
    return objects


def _pdf_stream(obj: bytes) -> bytes | None:
    match = re.search(rb"stream(?:\r\n|\n|\r)", obj)
    if not match:
        return None
    header = obj[:match.start()]
    data = obj[match.end():]
    length = re.search(rb"/Length\s+(\d+)\b", header)
    if length:
        size = int(length.group(1))
        if size < 0 or size > len(data):
            return None
        data = data[:size]
    else:
        end = data.find(b"endstream")
        if end < 0:
            return None
        data = data[:end].rstrip(b"\r\n")
    if b"/FlateDecode" in header:
        try:
            return zlib.decompress(data)
        except zlib.error:
            return None
    if b"/Filter" in header:
        return None
    return data


def _extract_pdf(body: bytes) -> tuple[str, str, list[dict[str, Any]]]:
    """Extract per-page text from a simple text-based PDF, preserving page numbers."""
    if not body.startswith(b"%PDF-"):
        raise SourceCaptureError("File bukan PDF yang valid")
    if re.search(rb"/Encrypt\s", body):
        raise SourceCaptureError("PDF terenkripsi tidak didukung")
    objects = _pdf_objects(body)
    page_objects = [
        (number, obj) for number, obj in sorted(objects.items())
        if re.search(rb"/Type\s*/Page(?!s)", obj)
    ]
    pages: list[dict[str, Any]] = []
    if page_objects:
        if len(page_objects) > MAX_PDF_PAGES:
            raise SourceCaptureError("Jumlah halaman PDF melampaui batas")
        for index, (_number, obj) in enumerate(page_objects):
            contents = re.search(rb"/Contents\s*(\[[^\]]*\]|\d+\s+\d+\s+R)", obj)
            chunks: list[str] = []
            if contents:
                for ref in re.findall(rb"(\d+)\s+\d+\s+R", contents.group(1)):
                    stream = _pdf_stream(objects.get(int(ref), b""))
                    if stream is not None:
                        chunks.append(_pdf_text_from_content(stream))
            text = "\n".join(chunk for chunk in chunks if chunk.strip()).strip()
            if text:
                pages.append({"page": index + 1, "text": text, "state": "text_extracted"})
            else:
                pages.append({
                    "page": index + 1, "text": "", "state": "image_only_or_no_text_extracted",
                    "limitation": "Visual/OCR page inspection is not available for this page",
                })
    else:
        chunks = []
        for _number, obj in sorted(objects.items()):
            stream = _pdf_stream(obj)
            if stream is not None:
                extracted = _pdf_text_from_content(stream)
                if extracted.strip():
                    chunks.append(extracted.strip())
        if not chunks:
            raise SourceCaptureError("Teks PDF tidak dapat diekstrak")
        pages.append({"page": 1, "text": "\n".join(chunks), "state": "text_extracted"})
    combined = "\n\n".join(page["text"] for page in pages if page["text"])
    if len(combined) > MAX_PDF_TEXT_CHARACTERS:
        raise SourceCaptureError("Teks PDF melampaui batas")
    return "", combined, pages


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
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type in _HTML_CONTENT_TYPES:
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
        raise SourceCaptureError(
            "Sumber berhasil diambil tetapi teks tidak dapat diekstrak")
    return title, normalized, charset


def capture_source(
    url: str, *, timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_SOURCE_BYTES, max_redirects: int = MAX_REDIRECTS,
    resolver=socket.getaddrinfo,
    connection_factory=_open_pinned_connection,
) -> dict[str, Any]:
    """Fetch and persistable-capture a public textual source with strict bounds.

    Transport guarantees for every hop (initial request and each redirect):

    - The hostname is resolved exactly once; every returned address must be
      a safe global address (``_validated_pinned_addresses``).
    - The TCP connection is pinned to one of those validated addresses; the
      transport never performs its own second name resolution.
    - For HTTPS, the original hostname is used for SNI and TLS certificate
      hostname verification; verification is never disabled.
    - The HTTP Host header retains the original hostname.
    - HTTPS-to-HTTP downgrade on a redirect is rejected before the next
      connection is attempted.
    - Direct pinned connections only; environment proxies are ignored.
    """
    if (not isinstance(max_bytes, int) or isinstance(max_bytes, bool)
            or not 1 <= max_bytes <= MAX_SOURCE_BYTES):
        raise SourceCaptureError("Batas ukuran sumber tidak valid")
    if (not isinstance(timeout, (int, float)) or isinstance(timeout, bool)
            or not 0 < timeout <= 30):
        raise SourceCaptureError("Timeout sumber tidak valid")
    if (not isinstance(max_redirects, int) or isinstance(max_redirects, bool)
            or not 0 <= max_redirects <= MAX_REDIRECTS):
        raise SourceCaptureError("Batas pengalihan sumber tidak valid")

    started = time.monotonic()
    current_url = url
    redirects_used = 0
    seen_https = False
    conn = None
    try:
        while True:
            parsed, host, port = _parse_public_http_url(current_url)
            if parsed.scheme == "https":
                seen_https = True
            elif seen_https:
                raise SourceCaptureError("Pengalihan HTTPS ke HTTP ditolak")
            # Resolve exactly once for this connection attempt and pin to the
            # validated answers; the transport never resolves again.
            pinned = _validated_pinned_addresses(host, port, resolver)
            conn = connection_factory(
                parsed.scheme, host, port,
                timeout=timeout, pinned_addresses=pinned)
            target = parsed.path or "/"
            if parsed.query:
                target += "?" + parsed.query
            headers = {
                "User-Agent": "CS-next-Research/1.0",
                "Accept": "text/html,application/xhtml+xml,text/plain",
            }
            conn.request("GET", target, headers=headers)
            response = conn.getresponse()
            location = response.headers.get("Location")
            if response.status in _REDIRECT_STATUSES and location:
                redirects_used += 1
                if redirects_used > max_redirects:
                    raise SourceCaptureError("Batas pengalihan sumber terlampaui")
                current_url = urljoin(current_url, location)
                response.close()
                conn.close()
                conn = None
                continue
            status = response.status
            if status < 200 or status >= 300:
                raise SourceCaptureError(f"HTTP sumber gagal: {status}")
            content_type = (response.headers.get("Content-Type") or "").lower()
            media_type = content_type.split(";", 1)[0].strip()
            if media_type not in ALLOWED_CONTENT_TYPES and media_type != "application/octet-stream":
                raise SourceCaptureError("Jenis konten sumber tidak didukung")
            declared = response.headers.get("Content-Length")
            if declared:
                try:
                    declared_bytes = int(declared)
                except ValueError:
                    raise SourceCaptureError("Content-Length sumber tidak valid")
                if declared_bytes > max_bytes:
                    raise SourceCaptureError("Ukuran sumber melampaui batas")
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise SourceCaptureError("Ukuran sumber melampaui batas")
            pages: list[dict[str, Any]] = []
            if media_type == "application/pdf" or (media_type == "application/octet-stream" and body.startswith(b"%PDF-")):
                title, text, pages = _extract_pdf(body)
                charset = "utf-8"
                media_type = "application/pdf"
            elif media_type == "application/octet-stream":
                raise SourceCaptureError("Jenis konten sumber tidak didukung")
            else:
                title, text, charset = _extract(body, content_type)
            captured_at = datetime.now(timezone.utc).isoformat()
            result = {
                "schema_version": 1,
                "requested_url": url,
                "final_url": current_url,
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
            if pages:
                result["pages"] = pages
                result["page_count"] = len(pages)
                result["unextracted_pages"] = [
                    page["page"] for page in pages if page.get("state") != "text_extracted"
                ]
                result["extraction_state"] = "text_pages_only_no_visual_ocr"
            return result
    except SourceCaptureError:
        raise
    except (http.client.HTTPException, TimeoutError, OSError) as exc:
        raise SourceCaptureError(f"Gagal mengambil sumber: {exc}") from exc
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass
