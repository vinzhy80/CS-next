import multiprocessing
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.workspace_accounts import (
    create_workspace_account, get_workspace_account, list_workspace_accounts, link_account_to_project,
    list_project_account_links, unlink_account_from_project, update_workspace_account,
)
from engine.content import create_content, add_publication, update_publication
from engine.projects import create_project
from engine.workspaces import WorkspaceError, create_workspace
from engine.bridge import dispatch
from engine.agent_context import build_agent_context


def _publish_process(workspace_id, project_id, content_id, account_id, queue):
    try:
        add_publication(
            workspace_id, project_id, content_id,
            platform="Instagram", account_id=account_id,
        )
        queue.put(("ok", "publication"))
    except Exception as exc:
        queue.put(("error", str(exc)))


def _change_platform_process(workspace_id, account_id, queue):
    try:
        update_workspace_account(workspace_id, account_id, platform="TikTok")
        queue.put(("ok", "platform"))
    except Exception as exc:
        queue.put(("error", str(exc)))


def _unlink_process(workspace_id, project_id, account_id, queue):
    try:
        unlink_account_from_project(workspace_id, project_id, account_id)
        queue.put(("ok", "unlink"))
    except Exception as exc:
        queue.put(("error", str(exc)))


class WorkspaceSocialAccountTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(Path(self.temp.name) / "workspaces")})
        self.env.start()
        self.workspace = create_workspace("Social Accounts")
        self.project_a = create_project(self.workspace["id"], "Project A")
        self.project_b = create_project(self.workspace["id"], "Project B")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_unlimited_registry_and_account_can_link_to_multiple_projects(self):
        accounts = [
            create_workspace_account(self.workspace["id"], "YouTube", f"Channel {n}", handle=f"@channel{n}")
            for n in range(35)
        ]
        self.assertEqual(len(list_workspace_accounts(self.workspace["id"])), 35)
        link_account_to_project(self.workspace["id"], self.project_a["id"], accounts[0]["id"])
        link_account_to_project(self.workspace["id"], self.project_b["id"], accounts[0]["id"])
        self.assertEqual(len(list_project_account_links(self.workspace["id"], self.project_a["id"])), 1)
        self.assertEqual(len(list_project_account_links(self.workspace["id"], self.project_b["id"])), 1)

    def test_publication_requires_project_link_and_matching_active_platform(self):
        account = create_workspace_account(self.workspace["id"], "YouTube", "Main Channel", handle="@main")
        content = create_content(self.workspace["id"], self.project_a["id"], "Launch", content_type="video")
        with self.assertRaises(WorkspaceError):
            add_publication(self.workspace["id"], self.project_a["id"], content["id"], platform="YouTube", account_id=account["id"])
        link_account_to_project(self.workspace["id"], self.project_a["id"], account["id"])
        with self.assertRaises(WorkspaceError):
            add_publication(self.workspace["id"], self.project_a["id"], content["id"], platform="TikTok", account_id=account["id"])
        publication = add_publication(self.workspace["id"], self.project_a["id"], content["id"], platform="youtube", account_id=account["id"])
        self.assertEqual(publication["account_id"], account["id"])
        self.assertEqual(publication["account_label"], "@main")

    def test_inactive_account_cannot_be_used_for_new_publication(self):
        account = create_workspace_account(self.workspace["id"], "TikTok", "Shorts", status="paused")
        link_account_to_project(self.workspace["id"], self.project_a["id"], account["id"])
        content = create_content(self.workspace["id"], self.project_a["id"], "Short", content_type="short_video")
        with self.assertRaises(WorkspaceError):
            add_publication(self.workspace["id"], self.project_a["id"], content["id"], platform="TikTok", account_id=account["id"])

    def test_bridge_exposes_registry_and_project_linking(self):
        account = dispatch("workspace_account.create", {
            "workspace_id": self.workspace["id"], "platform": "Instagram", "display_name": "Brand"
        })
        linked = dispatch("project.account.link", {
            "workspace_id": self.workspace["id"], "project_id": self.project_a["id"], "id": account["id"]
        })
        self.assertEqual(linked["account"]["id"], account["id"])
        listed = dispatch("project.account.list", {
            "workspace_id": self.workspace["id"], "project_id": self.project_a["id"]
        })
        self.assertEqual(listed["accounts"][0]["account"]["id"], account["id"])

    def test_update_account_and_validate_linked_publication_guard(self):
        account = create_workspace_account(self.workspace["id"], "Instagram", "Brand", handle="@brand")
        link_account_to_project(self.workspace["id"], self.project_a["id"], account["id"])
        content = create_content(self.workspace["id"], self.project_a["id"], "Post", content_type="social_post")
        publication = add_publication(self.workspace["id"], self.project_a["id"], content["id"], platform="Instagram", account_id=account["id"])
        with self.assertRaises(WorkspaceError):
            dispatch("project.account.unlink", {
                "workspace_id": self.workspace["id"], "project_id": self.project_a["id"], "id": account["id"]
            })
        changed = update_workspace_account(self.workspace["id"], account["id"], handle="@brandnew")
        self.assertEqual(changed["handle"], "@brandnew")
        self.assertEqual(publication["account_id"], account["id"])

    def test_platform_cannot_change_after_publication_uses_account(self):
        account = create_workspace_account(
            self.workspace["id"], "Instagram", "Brand", handle="@brand"
        )
        link_account_to_project(self.workspace["id"], self.project_a["id"], account["id"])
        content = create_content(
            self.workspace["id"], self.project_a["id"], "Post", content_type="social_post"
        )
        add_publication(
            self.workspace["id"], self.project_a["id"], content["id"],
            platform="Instagram", account_id=account["id"],
        )
        with self.assertRaisesRegex(WorkspaceError, "riwayat publikasi"):
            update_workspace_account(
                self.workspace["id"], account["id"], platform="TikTok"
            )

    def test_concurrent_publication_and_platform_change_preserve_identity(self):
        account = create_workspace_account(
            self.workspace["id"], "Instagram", "Brand", handle="@brand"
        )
        link_account_to_project(self.workspace["id"], self.project_a["id"], account["id"])
        content = create_content(
            self.workspace["id"], self.project_a["id"], "Post", content_type="social_post"
        )
        context = multiprocessing.get_context("spawn")
        queue = context.Queue()
        processes = [
            context.Process(target=_publish_process, args=(
                self.workspace["id"], self.project_a["id"], content["id"], account["id"], queue,
            )),
            context.Process(target=_change_platform_process, args=(
                self.workspace["id"], account["id"], queue,
            )),
        ]
        for process in processes:
            process.start()
        for process in processes:
            process.join(15)
            self.assertEqual(process.exitcode, 0)
        results = [queue.get(timeout=2) for _ in processes]
        self.assertEqual(sum(result[0] == "ok" for result in results), 1, results)
        saved_account = get_workspace_account(self.workspace["id"], account["id"])
        from engine.content import get_content
        saved_content = get_content(self.workspace["id"], self.project_a["id"], content["id"])
        if saved_content["publications"]:
            self.assertEqual(saved_account["platform"], "Instagram")
            self.assertEqual(saved_content["publications"][0]["platform"], saved_account["platform"])
        else:
            self.assertEqual(saved_account["platform"], "TikTok")

    def test_concurrent_publication_and_account_unlink_are_serialized(self):
        account = create_workspace_account(
            self.workspace["id"], "Instagram", "Brand", handle="@brand"
        )
        link_account_to_project(self.workspace["id"], self.project_a["id"], account["id"])
        content = create_content(
            self.workspace["id"], self.project_a["id"], "Post", content_type="social_post"
        )
        context = multiprocessing.get_context("spawn")
        queue = context.Queue()
        processes = [
            context.Process(target=_publish_process, args=(
                self.workspace["id"], self.project_a["id"], content["id"], account["id"], queue,
            )),
            context.Process(target=_unlink_process, args=(
                self.workspace["id"], self.project_a["id"], account["id"], queue,
            )),
        ]
        for process in processes:
            process.start()
        for process in processes:
            process.join(15)
            self.assertEqual(process.exitcode, 0)
        results = [queue.get(timeout=2) for _ in processes]
        self.assertEqual(sum(result[0] == "ok" for result in results), 1, results)
        saved = list_project_account_links(self.workspace["id"], self.project_a["id"])
        from engine.content import get_content
        saved_content = get_content(self.workspace["id"], self.project_a["id"], content["id"])
        if saved_content["publications"]:
            self.assertEqual(len(saved), 1)
        else:
            self.assertEqual(saved, [])

    def test_platform_can_change_before_publication_uses_account(self):
        account = create_workspace_account(
            self.workspace["id"], "Instagram", "Brand", handle="@brand"
        )
        changed = update_workspace_account(
            self.workspace["id"], account["id"], platform="TikTok"
        )
        self.assertEqual(changed["platform"], "TikTok")

    def test_linked_accounts_are_available_to_agent_context(self):
        account = create_workspace_account(self.workspace["id"], "YouTube", "Main Channel", handle="@main")
        link_account_to_project(self.workspace["id"], self.project_a["id"], account["id"])
        context = build_agent_context(
            self.workspace["id"], self.project_a["id"],
            current_instruction="Prepare a YouTube publishing package",
        )
        self.assertEqual(context["context"]["social_accounts"][0]["id"], account["id"])
        self.assertEqual(context["context"]["social_accounts"][0]["handle"], "@main")

    
    def test_publication_account_can_be_detached_before_project_unlink(self):
        account = create_workspace_account(
            self.workspace["id"], "Instagram", "Brand", handle="@brand"
        )
        link_account_to_project(self.workspace["id"], self.project_a["id"], account["id"])
        content = create_content(
            self.workspace["id"], self.project_a["id"], "Post", content_type="social_post"
        )
        publication = add_publication(
            self.workspace["id"], self.project_a["id"], content["id"],
            platform="Instagram", account_id=account["id"],
        )
        detached = update_publication(
            self.workspace["id"], self.project_a["id"], content["id"], publication["id"],
            detach_account=True,
        )
        self.assertIsNone(detached["account_id"])
        self.assertEqual(detached["account_label"], "@brand")
        unlink_account_from_project(self.workspace["id"], self.project_a["id"], account["id"])
        self.assertFalse(
            any(link["account"]["id"] == account["id"]
                for link in list_project_account_links(self.workspace["id"], self.project_a["id"]))
        )

    def test_publication_detach_rejects_conflicting_account_update(self):
        account = create_workspace_account(self.workspace["id"], "Instagram", "Brand")
        link_account_to_project(self.workspace["id"], self.project_a["id"], account["id"])
        content = create_content(
            self.workspace["id"], self.project_a["id"], "Post", content_type="social_post"
        )
        publication = add_publication(
            self.workspace["id"], self.project_a["id"], content["id"],
            platform="Instagram", account_id=account["id"],
        )
        with self.assertRaises(WorkspaceError):
            update_publication(
                self.workspace["id"], self.project_a["id"], content["id"], publication["id"],
                account_id=account["id"], detach_account=True,
            )
