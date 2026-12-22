import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.assets import import_asset
from engine.workspace_assets import import_workspace_asset, link_asset_to_project
from engine.artifacts import create_artifact, update_artifact
from engine.content import (
    add_publication, create_content, get_content, list_contents,
    update_content, update_publication,
)
from engine.projects import create_project
from engine.workspaces import WorkspaceError, create_workspace



def _update_content_process(workspace_id, project_id, content_id, title, barrier, queue):
    try:
        barrier.wait(10)
        update_content(workspace_id, project_id, content_id, title=title)
        queue.put(("ok", "content"))
    except Exception as exc:
        queue.put(("error", str(exc)))


def _update_publication_process(workspace_id, project_id, content_id, publication_id, notes, barrier, queue):
    try:
        barrier.wait(10)
        update_publication(
            workspace_id, project_id, content_id, publication_id, notes=notes,
        )
        queue.put(("ok", "publication"))
    except Exception as exc:
        queue.put(("error", str(exc)))


def _add_publication_process(workspace_id, project_id, content_id, worker_id, result_queue):
    try:
        publication = add_publication(
            workspace_id, project_id, content_id,
            platform="Instagram", account_label=worker_id, status="draft",
        )
        result_queue.put(("ok", publication["id"]))
    except Exception as exc:
        result_queue.put(("error", str(exc)))


class ContentManagementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("Content Lab")
        self.project = create_project(self.workspace["id"], "Campaign")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_create_video_with_platform_variants(self):
        item = create_content(
            self.workspace["id"], self.project["id"], "Launch film",
            content_type="video", body="Full narration and production brief",
            platform_variants=[
                {"platform": "YouTube", "format": "16:9", "title": "Launch film", "body": "Description"},
                {"platform": "TikTok", "format": "9:16", "caption": "Watch this"},
            ],
        )
        loaded = get_content(self.workspace["id"], self.project["id"], item["id"])
        self.assertEqual(loaded["content_type"], "video")
        self.assertEqual(len(loaded["platform_variants"]), 2)

    def test_script_content_references_canonical_artifact_version_without_copying_body(self):
        script = create_artifact(
            self.workspace["id"], self.project["id"], "script", "Approved script",
            [{"label": "Hook", "text": "Canonical script text."}],
        )
        item = create_content(
            self.workspace["id"], self.project["id"], "Script deliverable",
            content_type="script", source_artifact_id=script["id"],
        )
        self.assertEqual(item["body"], "")
        self.assertEqual(item["source_artifact_id"], script["id"])
        self.assertEqual(item["source_artifact_version"], 1)
        update_artifact(
            self.workspace["id"], self.project["id"], script["id"],
            data=[{"label": "Hook", "text": "New script version."}],
        )
        pinned = get_content(self.workspace["id"], self.project["id"], item["id"])
        self.assertEqual(pinned["source_artifact_version"], 1)
        updated = update_content(
            self.workspace["id"], self.project["id"], item["id"],
            source_artifact_version=2,
        )
        self.assertEqual(updated["source_artifact_version"], 2)

    def test_content_pinned_script_version_survives_history_pruning(self):
        script = create_artifact(
            self.workspace["id"], self.project["id"], "script", "Long-running script",
            [{"label": "Hook", "text": "Pinned original."}],
        )
        item = create_content(
            self.workspace["id"], self.project["id"], "Pinned script",
            content_type="script", source_artifact_id=script["id"],
        )
        for number in range(2, 54):
            update_artifact(
                self.workspace["id"], self.project["id"], script["id"],
                data=[{"label": "Hook", "text": f"Revision {number}"}],
            )
        from engine.artifacts import get_artifact_version
        pinned = get_artifact_version(
            self.workspace["id"], self.project["id"], script["id"],
            item["source_artifact_version"],
        )
        self.assertEqual(pinned["data"][0]["text"], "Pinned original.")

    def test_script_link_rejects_wrong_artifact_type_and_duplicate_body(self):
        concept = create_artifact(
            self.workspace["id"], self.project["id"], "concept", "Concept",
            {"angle": "A distinct angle"},
        )
        with self.assertRaises(WorkspaceError):
            create_content(
                self.workspace["id"], self.project["id"], "Wrong link",
                content_type="script", source_artifact_id=concept["id"],
            )
        script = create_artifact(
            self.workspace["id"], self.project["id"], "script", "Script",
            [{"label": "Hook", "text": "Canonical text."}],
        )
        with self.assertRaises(WorkspaceError):
            create_content(
                self.workspace["id"], self.project["id"], "Duplicated script",
                content_type="script", body="Copy of canonical text.",
                source_artifact_id=script["id"],
            )

    def test_create_social_post_and_caption_content_types(self):
        post = create_content(self.workspace["id"], self.project["id"], "Launch post", content_type="social_post")
        caption = create_content(self.workspace["id"], self.project["id"], "Video caption", content_type="caption")
        self.assertEqual(post["content_type"], "social_post")
        self.assertEqual(caption["content_type"], "caption")

    def test_filter_by_type_and_status(self):
        create_content(self.workspace["id"], self.project["id"], "Article", content_type="article", status="draft")
        create_content(self.workspace["id"], self.project["id"], "Reel", content_type="short_video", status="approved")
        self.assertEqual(len(list_contents(self.workspace["id"], self.project["id"], content_type="article")), 1)
        self.assertEqual(len(list_contents(self.workspace["id"], self.project["id"], status="approved")), 1)

    def test_update_preserves_unsupplied_fields(self):
        item = create_content(self.workspace["id"], self.project["id"], "Post", content_type="social_post", body="Original")
        updated = update_content(self.workspace["id"], self.project["id"], item["id"], status="in_review")
        self.assertEqual(updated["body"], "Original")
        self.assertEqual(updated["status"], "in_review")

    def test_accept_custom_content_type(self):
        item = create_content(self.workspace["id"], self.project["id"], "Custom format", content_type="interactive_map")
        self.assertEqual(item["content_type"], "interactive_map")
        self.assertEqual(len(list_contents(self.workspace["id"], self.project["id"], content_type="interactive_map")), 1)

    def test_update_and_filter_custom_content_type(self):
        item = create_content(
            self.workspace["id"], self.project["id"], "Interactive",
            content_type="interactive_map",
        )
        updated = update_content(
            self.workspace["id"], self.project["id"], item["id"],
            content_type="immersive_experience",
        )
        self.assertEqual(updated["content_type"], "immersive_experience")
        self.assertEqual(
            [row["id"] for row in list_contents(
                self.workspace["id"], self.project["id"],
                content_type="immersive_experience",
            )],
            [item["id"]],
        )

    def test_reject_malformed_custom_content_type(self):
        with self.assertRaises(WorkspaceError):
            create_content(self.workspace["id"], self.project["id"], "Invalid", content_type="not a valid type")

    def test_reject_invalid_media_asset_id(self):
        with self.assertRaises(WorkspaceError):
            create_content(self.workspace["id"], self.project["id"], "Image", content_type="image", media_asset_ids=["../../secret"])

    def test_reject_variant_duplicate_platform_format(self):
        with self.assertRaises(WorkspaceError):
            create_content(
                self.workspace["id"], self.project["id"], "Post", content_type="social_post",
                platform_variants=[
                    {"platform": "Instagram", "format": "Reel"},
                    {"platform": "instagram", "format": "reel"},
                ],
            )


    def test_content_requires_asset_from_same_project(self):
        with self.assertRaises(WorkspaceError):
            create_content(
                self.workspace["id"], self.project["id"], "Video",
                content_type="video", media_asset_ids=["12345678-1234-1234-1234-123456789012"],
            )

    def test_content_can_link_registered_media_asset(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "clip.mp4"
            source.write_bytes(b"video")
            asset = import_asset(
                self.workspace["id"], self.project["id"], str(source),
                "Clip", asset_type="video",
            )
            content = create_content(
                self.workspace["id"], self.project["id"], "Short",
                content_type="short_video", media_asset_ids=[asset["id"]],
            )
            self.assertEqual(content["media_asset_ids"], [asset["id"]])


    def test_content_can_use_workspace_media_only_after_project_link(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "shared.mp4"
            source.write_bytes(b"shared media")
            asset = import_workspace_asset(
                self.workspace["id"], str(source), "Shared clip", asset_type="video",
            )
            with self.assertRaises(WorkspaceError):
                create_content(
                    self.workspace["id"], self.project["id"], "Unlinked clip",
                    content_type="video", media_asset_ids=[asset["id"]],
                )
            link_asset_to_project(self.workspace["id"], self.project["id"], asset["id"])
            item = create_content(
                self.workspace["id"], self.project["id"], "Linked clip",
                content_type="video", media_asset_ids=[asset["id"]],
            )
            self.assertEqual(item["media_asset_ids"], [asset["id"]])

    def test_concurrent_publication_appends_do_not_overwrite_each_other(self):
        item = create_content(
            self.workspace["id"], self.project["id"], "Concurrent post",
            content_type="social_post",
        )
        context = multiprocessing.get_context("spawn")
        results = context.Queue()
        workers = [
            context.Process(
                target=_add_publication_process,
                args=(
                    self.workspace["id"], self.project["id"], item["id"],
                    f"account-{index}", results,
                ),
            )
            for index in range(2)
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(15)
        outcomes = [results.get(timeout=2) for _ in range(2)]
        self.assertTrue(all(worker.exitcode == 0 for worker in workers))
        self.assertTrue(all(outcome[0] == "ok" for outcome in outcomes), outcomes)
        loaded = get_content(self.workspace["id"], self.project["id"], item["id"])
        self.assertEqual(len(loaded["publications"]), 2)
        self.assertEqual(
            {publication["account_label"] for publication in loaded["publications"]},
            {"account-0", "account-1"},
        )

    def test_concurrent_content_update_and_publication_mutation_preserve_both_writes(self):
        item = create_content(
            self.workspace["id"], self.project["id"], "Original title",
            content_type="social_post",
        )
        publication = add_publication(
            self.workspace["id"], self.project["id"], item["id"],
            platform="Instagram", account_label="Brand", status="draft",
        )
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(2)
        queue = context.Queue()
        processes = [
            context.Process(target=_update_content_process, args=(
                self.workspace["id"], self.project["id"], item["id"], "Updated title",
                barrier, queue,
            )),
            context.Process(target=_update_publication_process, args=(
                self.workspace["id"], self.project["id"], item["id"], publication["id"],
                "Updated notes", barrier, queue,
            )),
        ]
        for worker in processes:
            worker.start()
        for worker in processes:
            worker.join(20)
        outcomes = [queue.get(timeout=3) for _ in processes]
        self.assertTrue(all(worker.exitcode == 0 for worker in processes))
        self.assertTrue(all(outcome[0] == "ok" for outcome in outcomes), outcomes)
        loaded = get_content(self.workspace["id"], self.project["id"], item["id"])
        self.assertEqual(loaded["title"], "Updated title")
        self.assertEqual(loaded["publications"][0]["notes"], "Updated notes")
        self.assertEqual(loaded["publications"][0]["status"], "draft")

    def test_publication_tracking_without_claiming_to_publish(self):
        item = create_content(self.workspace["id"], self.project["id"], "Post", content_type="social_post")
        publication = add_publication(
            self.workspace["id"], self.project["id"], item["id"],
            platform="Instagram", account_label="Brand Main", status="scheduled",
            scheduled_at="2026-12-21T10:00:00+07:00",
        )
        updated = update_publication(
            self.workspace["id"], self.project["id"], item["id"], publication["id"],
            status="published", published_at="2026-12-21T10:02:00+07:00",
            post_url="https://www.instagram.com/p/example/",
        )
        loaded = get_content(self.workspace["id"], self.project["id"], item["id"])
        self.assertEqual(updated["status"], "published")
        self.assertEqual(updated["verification"], "user_reported")
        self.assertEqual(loaded["publications"][0]["post_url"], "https://www.instagram.com/p/example/")
        self.assertEqual(loaded["publications"][0]["verification"], "user_reported")

    def test_published_requires_a_recorded_post_reference(self):
        item = create_content(self.workspace["id"], self.project["id"], "Post", content_type="social_post")
        with self.assertRaisesRegex(WorkspaceError, "URL atau ID postingan"):
            add_publication(
                self.workspace["id"], self.project["id"], item["id"],
                platform="Instagram", status="published",
                published_at="2026-12-21T10:00:00+07:00",
            )

    def test_published_requires_timezone_aware_timestamp(self):
        item = create_content(self.workspace["id"], self.project["id"], "Post", content_type="social_post")
        with self.assertRaises(WorkspaceError):
            add_publication(
                self.workspace["id"], self.project["id"], item["id"],
                platform="Instagram", status="published", published_at="2026-12-21T10:00:00",
            )

    def test_publication_records_are_content_scoped(self):
        item = create_content(self.workspace["id"], self.project["id"], "Post", content_type="social_post")
        other_project = create_project(self.workspace["id"], "Other campaign")
        with self.assertRaises(WorkspaceError):
            add_publication(self.workspace["id"], other_project["id"], item["id"], platform="YouTube")

    def test_scheduled_publication_requires_timezone_aware_schedule(self):
        item = create_content(self.workspace["id"], self.project["id"], "Scheduled post", content_type="social_post")
        with self.assertRaisesRegex(WorkspaceError, "scheduled_at"):
            add_publication(
                self.workspace["id"], self.project["id"], item["id"],
                platform="Instagram", status="scheduled",
            )
        with self.assertRaises(WorkspaceError):
            add_publication(
                self.workspace["id"], self.project["id"], item["id"],
                platform="Instagram", status="scheduled", scheduled_at="2026-12-21T10:00:00",
            )
        draft = add_publication(
            self.workspace["id"], self.project["id"], item["id"],
            platform="Instagram", status="draft",
        )
        with self.assertRaisesRegex(WorkspaceError, "scheduled_at"):
            update_publication(
                self.workspace["id"], self.project["id"], item["id"], draft["id"],
                status="scheduled",
            )

if __name__ == "__main__":
    unittest.main()
