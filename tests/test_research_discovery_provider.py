import unittest
from unittest.mock import patch

from engine.research_discovery import search_public_sources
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
    def test_unknown_provider_and_invalid_limits_are_rejected(self):
        with self.assertRaises(WorkspaceError):
            search_public_sources("topic", provider="unknown")
        with self.assertRaises(WorkspaceError):
            search_public_sources("topic", limit=21)


if __name__ == "__main__":
    unittest.main()
