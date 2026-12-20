import unittest
from unittest.mock import patch

from engine.source_capture import (
    SourceCaptureError, _extract, _validate_public_http_url, capture_source,
)


def public_resolver(host, port, type=None):
    return [(None, None, None, None, ("93.184.216.34", port))]


class FakeHeaders(dict):
    pass


class FakeResponse:
    status = 200

    def __init__(self, body, content_type="text/html; charset=utf-8",
                 final_url="https://example.org/article", headers=None):
        self.body = body
        self.headers = FakeHeaders({"Content-Type": content_type,
                                    "Content-Length": str(len(body)),
                                    **(headers or {})})
        self.final_url = final_url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def geturl(self):
        return self.final_url

    def read(self, limit):
        return self.body[:limit]


class FakeOpener:
    def __init__(self, response):
        self.response = response

    def open(self, request, timeout):
        return self.response


class SourceCaptureTests(unittest.TestCase):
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

    def test_extracts_readable_html_and_ignores_script_and_navigation(self):
        title, text, charset = _extract(
            b"<html><title>Example</title><nav>Menu</nav><main><p>Claim text</p>"
            b"<script>secret()</script></main></html>", "text/html; charset=utf-8")
        self.assertEqual(title, "Example")
        self.assertIn("Claim text", text)
        self.assertNotIn("Menu", text)
        self.assertNotIn("secret", text)
        self.assertEqual(charset, "utf-8")

    def test_capture_returns_digest_and_unverified_state(self):
        response = FakeResponse(b"<title>Story</title><p>Exact source text.</p>")
        with patch("engine.source_capture.build_opener",
                   return_value=FakeOpener(response)):
            result = capture_source("https://example.org/article",
                                    resolver=public_resolver)
        self.assertEqual(result["title"], "Story")
        self.assertEqual(result["capture_state"], "captured")
        self.assertEqual(result["verification_state"], "not_verified")
        self.assertEqual(len(result["text_sha256"]), 64)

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
        body = b"x" * 20
        response = FakeResponse(body)
        with patch("engine.source_capture.build_opener",
                   return_value=FakeOpener(response)):
            with self.assertRaises(SourceCaptureError):
                capture_source("https://example.org/article", max_bytes=10,
                               resolver=public_resolver)

    def test_rejects_non_text_content(self):
        response = FakeResponse(b"%PDF", content_type="application/pdf")
        with patch("engine.source_capture.build_opener",
                   return_value=FakeOpener(response)):
            with self.assertRaises(SourceCaptureError):
                capture_source("https://example.org/file.pdf",
                               resolver=public_resolver)

    def test_reports_empty_extraction_as_failure(self):
        with self.assertRaises(SourceCaptureError):
            _extract(b"<html><script>only code</script></html>", "text/html")


if __name__ == "__main__":
    unittest.main()
