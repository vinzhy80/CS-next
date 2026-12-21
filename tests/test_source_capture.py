import ssl
import unittest
from unittest.mock import patch

from engine.source_capture import (
    SourceCaptureError,
    _extract,
    _PinnedHTTPConnection,
    _PinnedHTTPSConnection,
    _validate_public_http_url,
    capture_source,
)

PUBLIC_IP = "93.184.216.34"
SECOND_PUBLIC_IP = "93.184.185.32"


def public_resolver(host, port, type=None):
    return [(None, None, None, None, (PUBLIC_IP, port))]


class CountingResolver:
    """Returns a fixed answer; records how many lookups were performed."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = 0

    def __call__(self, host, port, type=None):
        self.calls += 1
        return self.answer


class DictResolver:
    """Mapping of hostname -> list of answers; records lookups."""

    def __init__(self, mapping):
        self.mapping = mapping
        self.calls = []

    def __call__(self, host, port, type=None):
        self.calls.append(host)
        return self.mapping[host]


class FakeHeaders(dict):
    def get(self, name, default=None):
        key = str(name).lower()
        return dict.__getitem__(self, key) if key in self else default


class FakeResponse:
    def __init__(self, body=b"", status=200, headers=None):
        self.status = status
        self.body = body
        self.headers = FakeHeaders(
            {k.lower(): v for k, v in (headers or {}).items()})

    def read(self, limit):
        return self.body[:limit]

    def close(self):
        pass


class FakeConnection:
    def __init__(self, scheme, host, port, timeout, pinned_addresses, responses):
        self.scheme = scheme
        self.host = host
        self.port = port
        self.timeout = timeout
        self.pinned_addresses = list(pinned_addresses)
        self.responses = list(responses)
        self.requests = []

    def request(self, method, target, headers=None):
        self.requests.append((method, target, headers))

    def getresponse(self):
        if not self.responses:
            raise AssertionError("unexpected extra connection request")
        return self.responses.pop(0)

    def close(self):
        pass


class FakeConnectionFactory:
    """Test seam replacing _open_pinned_connection.

    Each call returns a FakeConnection consuming the next canned response.
    """

    def __init__(self, responses):
        self.responses = list(responses)
        self.connections = []

    def __call__(self, scheme, host, port, *, timeout, pinned_addresses):
        response = self.responses.pop(0)
        conn = FakeConnection(scheme, host, port, timeout, pinned_addresses,
                              [response])
        self.connections.append(conn)
        return conn


class StubSocket:
    def sendall(self, data):
        pass

    def setsockopt(self, *args, **kwargs):
        pass

    def makefile(self, *args, **kwargs):
        raise AssertionError("makefile should not be used in this test")


class TestSourceCaptureValidation(unittest.TestCase):
    def test_rejects_loopback_and_private_addresses(self):
        def private_resolver(host, port, type=None):
            return [(None, None, None, None, ("127.0.0.1", port))]
        with self.assertRaises(SourceCaptureError):
            _validate_public_http_url("http://example.org/", private_resolver)

    def test_rejects_non_http_and_embedded_credentials(self):
        with self.assertRaises(SourceCaptureError):
            _validate_public_http_url("file:///etc/passwd", public_resolver)
        with self.assertRaises(SourceCaptureError):
            _validate_public_http_url("https://user:pass@example.org/", public_resolver)

    def test_rejects_mixed_public_and_unsafe_dns_answers(self):
        def mixed_resolver(host, port, type=None):
            return [
                (None, None, None, None, (PUBLIC_IP, port)),
                (None, None, None, None, ("10.0.0.8", port)),
            ]
        with self.assertRaises(SourceCaptureError):
            _validate_public_http_url("https://example.org/", mixed_resolver)

    def test_rejects_ipv4_mapped_unsafe_address(self):
        def mapped_resolver(host, port, type=None):
            return [(None, None, None, None, ("::ffff:10.0.0.1", port))]
        with self.assertRaises(SourceCaptureError):
            _validate_public_http_url("https://example.org/", mapped_resolver)

    def test_rejects_unsafe_address_classes(self):
        unsafe = [
            "127.0.0.1", "10.0.0.1", "192.168.0.1", "169.254.0.1",
            "0.0.0.0", "224.0.0.1", "240.0.0.1", "100.64.0.1",
            "::1", "fe80::1", "ff02::1", "::", "::ffff:10.0.0.1",
        ]
        for address in unsafe:
            with self.subTest(address=address):
                def resolver(host, port, type=None, _address=address):
                    return [(None, None, None, None, (_address, port))]
                with self.assertRaises(SourceCaptureError):
                    _validate_public_http_url("https://example.org/", resolver)

    def test_allows_public_dns_answers(self):
        def good_resolver(host, port, type=None):
            return [
                (None, None, None, None, (PUBLIC_IP, port)),
                (None, None, None, None, ("93.184.185.32", port)),
            ]
        self.assertEqual(
            _validate_public_http_url("https://example.org/", good_resolver),
            "https://example.org/")

    def test_rejects_resolver_failure(self):
        def failing_resolver(host, port, type=None):
            raise OSError("dns failure")
        with self.assertRaises(SourceCaptureError):
            _validate_public_http_url("https://example.org/", failing_resolver)

    def test_extracts_readable_html_and_ignores_script_and_navigation(self):
        title, text, charset = _extract(
            b"<html><title>Example</title><nav>Menu</nav><main><p>Claim text</p>"
            b"<script>secret()</script></main></html>", "text/html; charset=utf-8")
        self.assertEqual(title, "Example")
        self.assertIn("Claim text", text)
        self.assertNotIn("Menu", text)
        self.assertNotIn("secret", text)
        self.assertEqual(charset, "utf-8")

    def test_reports_empty_extraction_as_failure(self):
        with self.assertRaises(SourceCaptureError):
            _extract(b"<html><script>only code</script></html>", "text/html")


class TestCaptureSourceBounds(unittest.TestCase):
    def test_rejects_boolean_or_out_of_range_capture_limits(self):
        for kwargs in (
            {"max_bytes": True},
            {"max_bytes": 0},
            {"max_bytes": 1_000_001},
            {"timeout": True},
            {"timeout": 0},
            {"timeout": 31},
            {"max_redirects": True},
            {"max_redirects": -1},
            {"max_redirects": 4},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(SourceCaptureError):
                    capture_source(
                        "https://example.org/article",
                        resolver=public_resolver, **kwargs,
                    )

    def test_rejects_oversized_response(self):
        response = FakeResponse(b"x" * 20)
        factory = FakeConnectionFactory([response])
        with self.assertRaises(SourceCaptureError):
            capture_source("https://example.org/article", max_bytes=10,
                           resolver=public_resolver, connection_factory=factory)

    def test_rejects_invalid_declared_content_length(self):
        response = FakeResponse(
            b"hello", status=200,
            headers={"Content-Type": "text/plain", "Content-Length": "abc"})
        factory = FakeConnectionFactory([response])
        with self.assertRaises(SourceCaptureError):
            capture_source(
                "https://example.org/a",
                resolver=public_resolver, connection_factory=factory)

    def test_rejects_declared_content_length_over_max_bytes(self):
        response = FakeResponse(
            b"hello", status=200,
            headers={"Content-Type": "text/plain", "Content-Length": "999"})
        factory = FakeConnectionFactory([response])
        with self.assertRaises(SourceCaptureError):
            capture_source(
                "https://example.org/a", max_bytes=10,
                resolver=public_resolver, connection_factory=factory)

    def test_rejects_non_text_content(self):
        response = FakeResponse(
            b"%PDF", headers={"Content-Type": "application/pdf"})
        factory = FakeConnectionFactory([response])
        with self.assertRaises(SourceCaptureError):
            capture_source(
                "https://example.org/file.pdf",
                resolver=public_resolver, connection_factory=factory)

    def test_rejects_http_error_status(self):
        response = FakeResponse(
            b"missing", status=404, headers={"Content-Type": "text/plain"})
        factory = FakeConnectionFactory([response])
        with self.assertRaises(SourceCaptureError):
            capture_source(
                "https://example.org/a",
                resolver=public_resolver, connection_factory=factory)

    def test_timeout_is_forwarded_to_pinned_connection(self):
        response = FakeResponse(
            b"ok", status=200, headers={"Content-Type": "text/plain"})
        factory = FakeConnectionFactory([response])
        capture_source("https://example.org/a", timeout=2.5,
                       resolver=public_resolver, connection_factory=factory)
        self.assertEqual(len(factory.connections), 1)
        self.assertEqual(factory.connections[0].timeout, 2.5)


class TestCaptureSourceSuccess(unittest.TestCase):
    def test_capture_returns_digest_and_unverified_state(self):
        response = FakeResponse(
            b"<title>Story</title><p>Exact source text.</p>",
            headers={"Content-Type": "text/html; charset=utf-8"})
        factory = FakeConnectionFactory([response])
        result = capture_source("https://example.org/article",
                                resolver=public_resolver,
                                connection_factory=factory)
        self.assertEqual(result["title"], "Story")
        self.assertEqual(result["capture_state"], "captured")
        self.assertEqual(result["verification_state"], "not_verified")
        self.assertEqual(len(result["text_sha256"]), 64)
        self.assertEqual(result["http_status"], 200)
        self.assertEqual(result["requested_url"], "https://example.org/article")
        self.assertEqual(result["final_url"], "https://example.org/article")
        self.assertIn("Exact source text.", result["text"])
        self.assertEqual(result["body_bytes"], 45)

    def test_only_one_dns_lookup_occurs_for_single_hop(self):
        resolver = CountingResolver([(None, None, None, None, (PUBLIC_IP, 443))])
        response = FakeResponse(
            b"<p>ok</p>", status=200,
            headers={"Content-Type": "text/plain"})
        factory = FakeConnectionFactory([response])
        capture_source("https://example.org/a",
                       resolver=resolver, connection_factory=factory)
        self.assertEqual(resolver.calls, 1)
        self.assertEqual(factory.connections[0].pinned_addresses, [PUBLIC_IP])

    def test_environment_proxy_settings_are_ignored(self):
        response = FakeResponse(
            b"<p>ok</p>", status=200, headers={"Content-Type": "text/plain"})
        factory = FakeConnectionFactory([response])
        env = {"http_proxy": "http://127.0.0.1:9",
               "https_proxy": "http://127.0.0.1:9"}
        with patch.dict("os.environ", env):
            result = capture_source("https://example.org/a",
                                    resolver=public_resolver,
                                    connection_factory=factory)
        self.assertEqual(result["capture_state"], "captured")


class TestRedirects(unittest.TestCase):
    def _resolver(self):
        def dict_resolver(host, port, type=None):
            if host == "example.org":
                return [(None, None, None, None, (PUBLIC_IP, 443))]
            if host == "other.example.org":
                return [(None, None, None, None, (SECOND_PUBLIC_IP, 443))]
            return [(None, None, None, None, ("10.0.0.1", port))]
        return dict_resolver

    def test_redirect_to_public_host_is_validated_and_pinned_independently(self):
        responses = [
            FakeResponse(
                headers={"Location": "https://other.example.org/path"},
                status=302),
            FakeResponse(b"<p>Final</p>", status=200,
                         headers={"Content-Type": "text/html"}),
        ]
        factory = FakeConnectionFactory(responses)
        result = capture_source(
            "https://example.org/article",
            resolver=self._resolver(), connection_factory=factory)
        self.assertEqual(len(factory.connections), 2)
        self.assertEqual(factory.connections[0].host, "example.org")
        self.assertEqual(factory.connections[0].pinned_addresses, [PUBLIC_IP])
        self.assertEqual(factory.connections[1].host, "other.example.org")
        self.assertEqual(factory.connections[1].pinned_addresses, [SECOND_PUBLIC_IP])
        self.assertEqual(result["final_url"], "https://other.example.org/path")

    def test_redirect_to_private_address_rejected_before_second_connection(self):
        responses = [
            FakeResponse(
                headers={"Location": "https://internal.example.org/x"},
                status=302),
        ]
        factory = FakeConnectionFactory(responses)
        with self.assertRaises(SourceCaptureError):
            capture_source(
                "https://example.org/article",
                resolver=self._resolver(), connection_factory=factory)
        self.assertEqual(len(factory.connections), 1)

    def test_https_to_http_downgrade_rejected(self):
        responses = [
            FakeResponse(302, headers={"Location": "http://example.org/insecure"}),
        ]
        factory = FakeConnectionFactory(responses)
        with self.assertRaises(SourceCaptureError):
            capture_source(
                "https://example.org/article",
                resolver=self._resolver(), connection_factory=factory)
        self.assertEqual(len(factory.connections), 1)

    def test_redirect_limit_enforced(self):
        def resolver(host, port, type=None):
            return [(None, None, None, None, (PUBLIC_IP, 443))]
        responses = [
            FakeResponse(b"", status=302,
                         headers={"Location": "https://example.org/next"}),
            FakeResponse(b"", status=302,
                         headers={"Location": "https://example.org/next"}),
            FakeResponse(b"", status=302,
                         headers={"Location": "https://example.org/next"}),
        ]
        factory = FakeConnectionFactory(responses)
        with self.assertRaises(SourceCaptureError):
            capture_source(
                "https://example.org/a", max_redirects=2,
                resolver=resolver, connection_factory=factory)
        self.assertEqual(len(factory.connections), 3)


class TestPinnedConnections(unittest.TestCase):
    def test_https_pinned_connection_preserves_sni_and_verification(self):
        conn = _PinnedHTTPSConnection(
            "example.org", 443, timeout=5.0, pinned_addresses=[PUBLIC_IP])
        self.assertEqual(conn.host, "example.org")
        self.assertTrue(conn._ssl_context.check_hostname)
        self.assertEqual(conn._ssl_context.verify_mode, ssl.CERT_REQUIRED)

    def test_https_connect_pins_ip_and_sets_sni_to_original_hostname(self):
        wrapped = []

        class FakeSSLContext:
            def wrap_socket(self, sock, server_hostname=None):
                wrapped.append((sock, server_hostname))
                return StubSocket()

        stub = StubSocket()
        created = []

        def fake_create(address, timeout, source_address=None):
            created.append((address, timeout))
            return stub

        conn = _PinnedHTTPSConnection(
            "example.org", 443, timeout=5.0,
            pinned_addresses=[PUBLIC_IP, SECOND_PUBLIC_IP],
            ssl_context=FakeSSLContext())
        conn._create_connection = fake_create
        conn.connect()
        self.assertEqual(created, [((PUBLIC_IP, 443), 5.0)])
        self.assertEqual(wrapped, [(stub, "example.org")])

    def test_pinned_http_connection_uses_original_host_for_host_header(self):
        class RecordingSocket:
            def __init__(self):
                self.sent = b""

            def sendall(self, data):
                self.sent += data

            def setsockopt(self, *args, **kwargs):
                pass

        stub = RecordingSocket()
        created = []

        def fake_create(address, timeout, source_address=None):
            created.append((address, timeout))
            return stub

        conn = _PinnedHTTPConnection(
            "example.org", 80, timeout=5.0, pinned_addresses=[PUBLIC_IP])
        conn._create_connection = fake_create
        conn.request("GET", "/path", headers={"User-Agent": "CS-next-Research/1.0"})
        self.assertIn(b"Host: example.org", stub.sent)
        self.assertIn(b"GET /path", stub.sent)
        self.assertEqual(created, [((PUBLIC_IP, 80), 5.0)])

    def test_pinned_connection_falls_back_to_next_validated_address(self):
        attempts = []

        def fake_create(address, timeout, source_address=None):
            attempts.append((address, timeout))
            if address[0] == PUBLIC_IP:
                raise OSError("unreachable")
            return StubSocket()

        conn = _PinnedHTTPConnection(
            "example.org", 80, timeout=5.0,
            pinned_addresses=[PUBLIC_IP, SECOND_PUBLIC_IP])
        conn._create_connection = fake_create
        conn.connect()
        self.assertEqual(attempts[0][0][0], PUBLIC_IP)
        self.assertEqual(attempts[1][0][0], SECOND_PUBLIC_IP)

    def test_pinned_connection_fails_when_no_validated_address_connects(self):
        def fake_create(address, timeout, source_address=None):
            raise OSError("unreachable")

        conn = _PinnedHTTPConnection(
            "example.org", 80, timeout=5.0, pinned_addresses=[PUBLIC_IP])
        conn._create_connection = fake_create
        with self.assertRaises(SourceCaptureError):
            conn.connect()


if __name__ == "__main__":
    unittest.main()
