"""Focused tests for the Pass 1 gap closures.

Covers asset rights review, video footage candidate search, PDF per-page text
extraction, Android question-choice controls, and logo resources.
"""
from __future__ import annotations

import json
import os
import stat
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from engine.bridge import CAPABILITIES, dispatch
from engine.creative_intelligence import build_scene_media_manifest
from engine.projects import create_project
from engine.research_discovery import search_media_sources
from engine.source_capture import (
    SourceCaptureError, _extract_pdf, capture_source,
)
from engine.workspaces import WorkspaceError, create_workspace
from engine.workspace_assets import (
    import_workspace_asset, review_workspace_asset_rights,
)

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_IP = "93.184.216.34"
STUDIO = ROOT / "android/app/src/main/java/app/csnext/diagnostic/StudioActivity.kt"
RES = ROOT / "android/app/src/main/res"


def _pdf_bytes(body: bytes) -> bytes:
    return b"%PDF-1.4\n" + body + b"\n%%EOF\n"


def _make_pdf(compressed: bool = False) -> bytes:
    pages = {
        3: b"<</Type/Page/Parent 2 0 R/Contents 4 0 R>>",
        5: b"<</Type/Page/Parent 2 0 R/Contents 6 0 R>>",
        7: b"<</Type/Page/Parent 2 0 R/Contents 8 0 R>>",
    }
    page_tree = b"<</Type/Pages/Count 3/Kids[3 0 R 5 0 R 7 0 R]>>"
    streams = {
        4: b"BT /F1 12 Tf (First page alpha) Tj ET",
        6: b"BT (Beta \\(escaped\\)) Tj [(Gamma) -20 (joined)] TJ ET",
        8: b"BT <48656C6C6F> Tj ET",
    }
    out = bytearray(b"%PDF-1.4\n")
    out += b"1 0 obj\n<< /Catalog /Pages 2 0 R >>\nendobj\n"
    out += b"2 0 obj\n" + page_tree + b"\nendobj\n"
    for number, dictionary in pages.items():
        out += f"{number} 0 obj\n".encode() + dictionary + b"\nendobj\n"
    for number, content in streams.items():
        data = zlib.compress(content) if compressed else content
        filter_part = b"/Filter /FlateDecode " if compressed else b""
        out += f"{number} 0 obj\n<< {filter_part.decode()}/Length {len(data)} >>\nstream\n".encode()
        out += data + b"\nendstream\nendobj\n"
    out += b"%%EOF\n"
    return bytes(out)


class _FakeHeaders(dict):
    def get(self, name, default=None):
        return dict.get(self, str(name).lower(), default)


class _FakeResponse:
    def __init__(self, body: bytes, headers: dict[str, str]):
        self.status = 200
        self.body = body
        self.headers = _FakeHeaders({k.lower(): v for k, v in headers.items()})

    def read(self, limit: int) -> bytes:
        return self.body[:limit]

    def close(self):
        pass


class _FakeConnection:
    def __init__(self, body: bytes, headers: dict[str, str]):
        self.body = body
        self.headers = headers
        self.requests = []

    def request(self, method, target, headers=None):
        self.requests.append((method, target, headers))

    def getresponse(self):
        return _FakeResponse(self.body, self.headers)

    def close(self):
        pass


def _resolver(host, port, type=None):
    return [(None, None, None, None, (PUBLIC_IP, port))]


class RightsReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.previous = os.environ.get("CSNEXT_WORKSPACES_DIR")
        os.environ["CSNEXT_WORKSPACES_DIR"] = self.temp.name
        self.workspace = create_workspace("Rights WS")
        self.project = create_project(self.workspace["id"], "Rights Project")
        self.source = Path(self.temp.name) / "clip.mp4"
        self.source.write_bytes(b"fake-media-bytes")

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("CSNEXT_WORKSPACES_DIR", None)
        else:
            os.environ["CSNEXT_WORKSPACES_DIR"] = self.previous
        self.temp.cleanup()

    def test_import_starts_unknown_and_review_requires_evidence_for_verified(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Clip", asset_type="video",
        )
        self.assertEqual(asset["rights_state"], "unknown")
        self.assertIsNone(asset["rights_review"])
        with self.assertRaises(WorkspaceError):
            review_workspace_asset_rights(
                self.workspace["id"], asset["id"], "verified",
                reviewer="Owner", license="CC BY 4.0", evidence="",
            )
        with self.assertRaises(WorkspaceError):
            review_workspace_asset_rights(
                self.workspace["id"], asset["id"], "cleared", reviewer="Owner",
            )
        reviewed = review_workspace_asset_rights(
            self.workspace["id"], asset["id"], "verified", reviewer="Owner",
            license="CC BY 4.0", license_url="https://creativecommons.org/licenses/by/4.0/",
            attribution="Artist / CC BY 4.0", source_url="https://example.org/clip",
            commercial_use=True, modification_allowed=True, territory="global",
            evidence="Source page licence and attribution checked",
            notes="Approved for this Project",
        )
        self.assertEqual(reviewed["rights_state"], "verified")
        self.assertEqual(reviewed["rights_review"]["reviewer"], "Owner")
        self.assertTrue(reviewed["rights_review"]["commercial_use"])
        # The media file is not modified by a rights review.
        self.assertEqual(self.source.read_bytes(), b"fake-media-bytes")

    def test_bridge_reviews_rights_and_manifest_sees_verified_state(self):
        asset = import_workspace_asset(
            self.workspace["id"], str(self.source), "Clip", asset_type="video",
        )
        with self.assertRaises(Exception):
            dispatch("workspace_media.rights.review", {
                "workspace_id": self.workspace["id"], "id": asset["id"],
                "decision": "verified", "reviewer": "Owner", "license": "CC BY 4.0",
            })
        reviewed = dispatch("workspace_media.rights.review", {
            "workspace_id": self.workspace["id"], "id": asset["id"],
            "decision": "partially_verified", "reviewer": "Owner",
            "license": "CC BY 4.0", "evidence": "Licence page inspected",
        })
        self.assertEqual(reviewed["rights_state"], "partially_verified")
        self.assertTrue(CAPABILITIES["implemented"]["workspace_asset_rights_review"])

        # Link asset and build a Concept with a matching requirement.
        dispatch("project.media.link", {
            "workspace_id": self.workspace["id"],
            "project_id": self.project["id"], "id": asset["id"],
        })
        concept = dispatch("artifact.create", {
            "workspace_id": self.workspace["id"],
            "project_id": self.project["id"],
            "artifact_type": "concept", "title": "Concept",
            "data": {
                "angle": "Test angle",
                "custom_fields": {"creative_treatment": {
                    "scenes": [{"title": "Satu", "duration_seconds": 3,
                                "media_requirements": [{"media_type": "video", "description": "Clip"}]}],
                }},
            },
        })
        manifest = build_scene_media_manifest(
            self.workspace["id"], self.project["id"], concept["id"],
        )
        candidates = manifest["scenes"][0]["requirements"][0]["candidates"]
        self.assertEqual(candidates[0]["rights_state"], "partially_verified")
        self.assertIsNotNone(candidates[0]["rights_review"])


class VideoSearchTests(unittest.TestCase):
    @patch("engine.research_discovery._get_json")
    def test_wikimedia_commons_video_candidates_keep_license_and_unreviewed_state(self, get_json):
        get_json.return_value = {"query": {"pages": {
            "10": {"title": "File:City night.mp4", "imageinfo": [{
                "mime": "video/mp4", "url": "https://upload.wikimedia.org/city.mp4",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:City_night.mp4",
                "thumburl": "https://upload.wikimedia.org/thumb.jpg",
                "extmetadata": {
                    "LicenseShortName": {"value": "CC BY-SA 4.0"},
                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0/"},
                    "Artist": {"value": "<span>Street Filmer</span>"},
                    "Credit": {"value": "Street Filmer"},
                },
            }]},
            "11": {"title": "File:Not a video.jpg", "imageinfo": [{"mime": "image/jpeg", "url": "https://upload.wikimedia.org/x.jpg"}]},
        }}}
        result = search_media_sources("city night", media_type="video", limit=5)
        self.assertEqual(result["provider"], "wikimedia_commons")
        self.assertEqual(result["media_type"], "video")
        self.assertEqual(len(result["results"]), 1)
        row = result["results"][0]
        self.assertEqual(row["title"], "City night.mp4")
        self.assertEqual(row["license"], "CC BY-SA 4.0")
        self.assertEqual(row["creator"], "Street Filmer")
        self.assertEqual(row["candidate_state"], "unreviewed")
        requested_url = get_json.call_args.args[0]
        self.assertIn("gsrsearch=filetype%3Avideo", requested_url)
        self.assertIn("commons.wikimedia.org", requested_url)
        self.assertTrue(CAPABILITIES["implemented"]["video_footage_candidate_discovery"])

    def test_invalid_media_type_still_rejected(self):
        with self.assertRaises(WorkspaceError):
            search_media_sources("x", media_type="document")


class PdfExtractionTests(unittest.TestCase):
    def test_extracts_per_page_text_with_page_locators(self):
        title, text, pages = _extract_pdf(_make_pdf())
        self.assertEqual(title, "")
        self.assertEqual([page["page"] for page in pages], [1, 2, 3])
        self.assertIn("First page alpha", pages[0]["text"])
        self.assertIn("Beta (escaped)", pages[1]["text"])
        self.assertIn("Gamma", pages[1]["text"])
        self.assertIn("Hello", pages[2]["text"])
        self.assertIn("First page alpha", text)

    def test_extracts_flate_compressed_page_text(self):
        _title, _text, pages = _extract_pdf(_make_pdf(compressed=True))
        self.assertEqual(len(pages), 3)
        self.assertIn("joined", pages[1]["text"])

    def test_rejects_encrypted_and_non_pdf(self):
        with self.assertRaises(SourceCaptureError):
            _extract_pdf(b"%PDF-1.4\n/Encrypt 9 0 R\n%%EOF")
        with self.assertRaises(SourceCaptureError):
            _extract_pdf(b"not a pdf")

    def test_image_only_page_is_reported_as_unextracted_limitation(self):
        pdf = _make_pdf().replace(
            b"BT <48656C6C6F> Tj ET", b"/Im1 Do",
        )
        _title, text, pages = _extract_pdf(pdf)
        self.assertEqual(len(pages), 3)
        self.assertEqual(pages[2]["state"], "image_only_or_no_text_extracted")
        self.assertEqual(pages[2]["text"], "")
        self.assertNotIn("Hello", text)

    def test_capture_reports_unextracted_page_numbers(self):
        pdf = _make_pdf().replace(b"BT <48656C6C6F> Tj ET", b"/Im1 Do")
        connection = _FakeConnection(pdf, {"Content-Type": "application/pdf"})
        factory = lambda *args, **kwargs: connection
        result = capture_source("https://example.org/report.pdf",
                                resolver=_resolver, connection_factory=factory)
        self.assertEqual(result["page_count"], 3)
        self.assertEqual(result["unextracted_pages"], [3])
        self.assertEqual(result["pages"][2]["state"], "image_only_or_no_text_extracted")

    def test_capture_source_returns_pages_for_pdf_content_type(self):
        pdf = _make_pdf()
        connection = _FakeConnection(pdf, {"Content-Type": "application/pdf"})
        factory = lambda *args, **kwargs: connection
        result = capture_source("https://example.org/report.pdf",
                                resolver=_resolver, connection_factory=factory)
        self.assertEqual(result["content_type"], "application/pdf")
        self.assertEqual(result["page_count"], 3)
        self.assertEqual(result["pages"][1]["page"], 2)
        self.assertEqual(result["extraction_state"], "text_pages_only_no_visual_ocr")
        self.assertTrue(CAPABILITIES["implemented"]["pdf_page_text_extraction"])


class AndroidGapTests(unittest.TestCase):
    def test_studio_has_three_question_choice_actions(self):
        source = STUDIO.read_text(encoding="utf-8")
        for label in (
            "AI tentukan sendiri",
            "Saya ingin memberikan arahan sendiri",
            "Lewati pertanyaan",
            "updateQuestionChoices",
            "answerAgentQuestion",
        ):
            self.assertIn(label, source)

    def test_library_has_workspace_asset_rights_review_controls(self):
        source = (ROOT / "android/app/src/main/java/app/csnext/diagnostic/LibraryActivity.kt").read_text(encoding="utf-8")
        for token in (
            "Tinjau hak",
            "Simpan review hak",
            "workspace_media.rights.review",
            "rights_review_open_",
            "rights_decision_$value",
            "Status verified membutuhkan lisensi dan bukti",
        ):
            self.assertIn(token, source)

    def test_logo_resources_are_original_abstract_and_manifest_references_icon(self):
        manifest = (ROOT / "android/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn('android:icon="@mipmap/ic_launcher"', manifest)
        adaptive = (RES / "mipmap-anydpi-v26/ic_launcher.xml").read_text(encoding="utf-8")
        self.assertIn("adaptive-icon", adaptive)
        self.assertIn("ic_csnext_logo_monochrome", adaptive)
        for vector_name in ("ic_csnext_logo.xml", "ic_csnext_logo_monochrome.xml"):
            vector = (RES / "drawable" / vector_name).read_text(encoding="utf-8")
            self.assertIn("<vector", vector)
            self.assertIn("pathData", vector)
            self.assertNotIn("<text", vector)
            self.assertNotIn("CS-next", vector)
        for relative, expected in (
            ("mipmap-mdpi/ic_launcher.png", 48),
            ("drawable-mdpi/ic_csnext_logo_24.png", 24),
        ):
            data = (RES / relative).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            width, height = struct.unpack(">II", data[16:24])
            self.assertEqual((width, height), (expected, expected))


if __name__ == "__main__":
    unittest.main()
