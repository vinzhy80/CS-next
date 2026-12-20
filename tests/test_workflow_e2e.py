"""Cross-module end-to-end persistence test for the current CS domain engine.

This exercises the implemented local data path only. It does not claim Android,
Cybara, AI generation, media rendering, or social publishing integration.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.assets import get_asset, import_asset
from engine.content import add_publication, get_content
from engine.planning import create_plan, get_plan
from engine.projects import create_project, get_project, update_project
from engine.references import create_reference, get_reference
from engine.research import create_research_item, get_research_item
from engine.workspaces import create_workspace, get_workspace


class ContentWorkflowEndToEndTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.root = self.base / "persistent-data" / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_workspace_to_research_plan_media_content_and_publication_record(self):
        workspace = create_workspace(
            "End-to-End Studio",
            "General-purpose creator workspace",
            {"voice": "clear", "audience": "independent creators", "custom_rule": {"keep": True}},
        )
        project = create_project(workspace["id"], "Launch Story", "Create a fact-grounded launch story.")
        update_project(workspace["id"], project["id"], status="research")

        reference = create_reference(
            workspace["id"], project["id"], "Primary source",
            source_url="https://example.org/primary-source",
            source_type="article", creator="Example Institute",
            notes="Source captured for this project.",
        )
        research = create_research_item(
            workspace["id"], project["id"], "The central claim is supported by the source.",
            assessment="The source explicitly documents the claim.",
            reference_ids=[reference["id"]], verdict="supported",
            limitations="Only one primary source has been captured.",
        )
        plan = create_plan(
            workspace["id"], project["id"],
            concept={
                "angle": "Explain the overlooked mechanism",
                "hook": "A counter-intuitive opening",
                "duration_seconds": 45,
                "custom_story_device": "reveal_then_explain",
            },
            script=[{"label": "Hook", "text": "The result looked impossible."}],
            scenes=[{
                "title": "Opening",
                "narration": "The result looked impossible.",
                "visual_direction": "Show the documented result, then reveal its context.",
                "duration_seconds": 5,
                "reference_ids": [reference["id"]],
                "research_ids": [research["id"]],
            }],
        )

        source_media = self.base / "source-footage.mp4"
        source_media.write_bytes(b"CS-next-e2e-media-fixture")
        asset = import_asset(
            workspace["id"], project["id"], str(source_media),
            "Opening footage", asset_type="video",
        )
        content = __import__("engine.content", fromlist=["create_content"]).create_content(
            workspace["id"], project["id"], "Launch Story Cut",
            content_type="short_video",
            body="Approved narration and production notes.",
            media_asset_ids=[asset["id"]],
            platform_variants=[{
                "platform": "YouTube Shorts",
                "format": "9:16",
                "title": "Launch Story",
                "body": "A source-grounded short story.",
            }],
        )
        publication = add_publication(
            workspace["id"], project["id"], content["id"],
            platform="YouTube", account_label="Main channel",
            status="published", published_at="2026-12-20T12:00:00+07:00",
            post_url="https://www.youtube.com/watch?v=example",
        )

        # Re-read all records to prove the workflow survives a fresh API call
        # against the same on-disk data root.
        reopened_workspace = get_workspace(workspace["id"])
        reopened_project = get_project(workspace["id"], project["id"])
        reopened_reference = get_reference(workspace["id"], project["id"], reference["id"])
        reopened_research = get_research_item(workspace["id"], project["id"], research["id"])
        reopened_plan = get_plan(workspace["id"], project["id"])
        reopened_asset = get_asset(workspace["id"], project["id"], asset["id"], verify_file=True)
        reopened_content = get_content(workspace["id"], project["id"], content["id"])

        self.assertEqual(reopened_workspace["dna"]["custom_rule"], {"keep": True})
        self.assertEqual(reopened_project["status"], "research")
        self.assertEqual(reopened_reference["id"], reference["id"])
        self.assertEqual(reopened_research["reference_ids"], [reference["id"]])
        self.assertEqual(reopened_plan["concept"]["custom_fields"]["custom_story_device"], "reveal_then_explain")
        self.assertEqual(reopened_plan["scenes"][0]["research_ids"], [research["id"]])
        self.assertEqual(reopened_asset["sha256"], asset["sha256"])
        self.assertEqual(reopened_content["media_asset_ids"], [asset["id"]])
        self.assertEqual(reopened_content["publications"][0]["id"], publication["id"])
        self.assertEqual(reopened_content["publications"][0]["status"], "published")


if __name__ == "__main__":
    unittest.main()
