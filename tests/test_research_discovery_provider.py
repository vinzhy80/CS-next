import unittest
from unittest.mock import patch

from engine.research_discovery import search_public_sources, search_media_sources
from engine.workspaces import WorkspaceError


class ResearchDiscoveryProviderTests(unittest.TestCase):
    @patch("engine.research_discovery._get_json")
    def test_wikipedia_results_are_normalized_candidates(self, get_json):
        get_json.return_value = {"query": {"search": [{"pageid": 42, "title": "Test topic",
            "snippet": "A short <b>snippet</b>."}]}}
        result = search_public_sources("test topic")
        self.assertEqual(result["provider"], "wikipedia")
        self.assertEqual(result["results"][0]["url"], "https://en.wikipedia.org/wiki/Test_topic")
        self.assertEqual(result["results"][0]["provider_result_id"], "42")
        self.assertIn("bukan sumber terverifikasi", result["notice"])

    @patch("engine.research_discovery._get_json")
    def test_crossref_results_preserve_doi_and_metadata(self, get_json):
        get_json.return_value = {"message": {"items": [{"DOI": "10.1234/example",
            "title": ["A paper"], "publisher": "Example Press",
            "author": [{"given": "Ada", "family": "Lovelace"}],
            "published-print": {"date-parts": [[2024, 3]]}}]}}
        result = search_public_sources("A paper", provider="crossref")
        row = result["results"][0]
        self.assertEqual(row["url"], "https://doi.org/10.1234/example")
        self.assertEqual(row["author"], "Ada Lovelace")
        self.assertEqual(row["published_at"], "2024-3")

    @patch("engine.research_discovery._get_json")
    def test_provider_html_is_reduced_to_inert_plain_text(self, get_json):
        get_json.return_value = {"query": {"search": [{"pageid": 7, "title": "Safe",
            "snippet": "A <b>useful</b> result<script>alert(1)</script><style>.x{}</style>."}]}}
        result = search_public_sources("safe")
        self.assertEqual(result["results"][0]["snippet"], "A useful result.")

        get_json.return_value = {"message": {"items": [{"DOI": "10.1234/safe",
            "title": ["Safe paper"], "abstract": "<jats:p>Evidence <i>summary</i>.</jats:p><script>bad()</script>"}]}}
        crossref = search_public_sources("safe", provider="crossref")
        self.assertEqual(crossref["results"][0]["snippet"], "Evidence summary.")
    @patch("engine.research_discovery._get_json")
    def test_openverse_image_and_audio_candidates_preserve_license_and_attribution(self, get_json):
        get_json.return_value = {"results": [{
            "title": "A public image", "creator": "Creator",
            "url": "https://cdn.example.org/image.jpg",
            "foreign_landing_url": "https://openverse.org/image/123",
            "thumbnail": "https://cdn.example.org/thumb.jpg",
            "license": "by-sa", "license_version": "4.0",
            "attribution": "Creator / CC BY-SA",
        }]}
        image = search_media_sources("sports crowd", media_type="image")
        self.assertEqual(image["provider"], "openverse")
        self.assertEqual(image["results"][0]["license"], "by-sa")
        self.assertEqual(image["results"][0]["attribution"], "Creator / CC BY-SA")
        self.assertEqual(image["results"][0]["candidate_state"], "unreviewed")
        self.assertIn("belum diunduh", image["notice"])
        audio = search_media_sources("ambient", media_type="audio")
        self.assertEqual(audio["results"][0]["media_type"], "audio")
        self.assertIn("/audio/", get_json.call_args.args[0])

    def test_media_discovery_rejects_unknown_types_and_invalid_queries(self):
        with self.assertRaises(WorkspaceError):
            search_media_sources("music", media_type="document")
        with self.assertRaises(WorkspaceError):
            search_media_sources(" ")

    @patch("engine.research_discovery._get_json")
    def test_openalex_results_restore_abstract_and_keep_source_metadata(self, get_json):
        get_json.return_value = {"results": [{
            "id": "https://openalex.org/W123",
            "doi": "https://doi.org/10.1234/openalex",
            "title": "A structured study",
            "publication_year": 2025,
            "authorships": [
                {"author": {"display_name": "Ada Lovelace"}},
                {"author": {"display_name": "Grace Hopper"}},
            ],
            "primary_location": {
                "landing_page_url": "https://publisher.example/study",
                "source": {"display_name": "Example Journal"},
            },
            "abstract_inverted_index": {"Evidence": [0], "matters.": [2], "Strong": [1]},
        }]}
        result = search_public_sources("structured study", provider="openalex")
        row = result["results"][0]
        self.assertEqual(row["url"], "https://doi.org/10.1234/openalex")
        self.assertEqual(row["author"], "Ada Lovelace, Grace Hopper")
        self.assertEqual(row["publisher"], "Example Journal")
        self.assertEqual(row["published_at"], "2025")
        self.assertEqual(row["snippet"], "Evidence Strong matters.")
        self.assertEqual(row["provider_result_id"], "W123")
        self.assertIn("api.openalex.org/works?", get_json.call_args.args[0])

    @patch("engine.research_discovery._get_json")
    def test_public_discovery_paginates_with_provider_native_offsets(self, get_json):
        get_json.return_value = {"query": {"search": [
            {"pageid": 10, "title": "First"}, {"pageid": 11, "title": "Second"},
        ]}}
        wiki = search_public_sources("topic", limit=2, offset=4)
        self.assertEqual(wiki["next_offset"], 6)
        self.assertTrue(wiki["has_more"])
        self.assertIn("sroffset=4", get_json.call_args.args[0])

        get_json.return_value = {"message": {"items": [
            {"DOI": "10.1/a", "title": ["A"]},
        ]}}
        crossref = search_public_sources("topic", provider="crossref", limit=2, offset=6)
        self.assertIsNone(crossref["next_offset"])
        self.assertFalse(crossref["has_more"])
        self.assertIn("offset=6", get_json.call_args.args[0])

    def test_openalex_offset_must_align_to_page_size(self):
        with self.assertRaises(WorkspaceError):
            search_public_sources("topic", provider="openalex", limit=10, offset=5)

    def test_public_discovery_rejects_invalid_offset(self):
        with self.assertRaises(WorkspaceError):
            search_public_sources("topic", offset=-1)
        with self.assertRaises(WorkspaceError):
            search_public_sources("topic", offset=True)

    def test_unknown_provider_and_invalid_limits_are_rejected(self):
        with self.assertRaises(WorkspaceError):
            search_public_sources("topic", provider="unknown")
        with self.assertRaises(WorkspaceError):
            search_public_sources("topic", limit=21)


if __name__ == "__main__":
    unittest.main()
