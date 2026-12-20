import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.workspace_accounts import (
    create_workspace_account, list_workspace_accounts, link_account_to_project,
    list_project_account_links, update_workspace_account,
)
from engine.content import create_content, add_publication
from engine.projects import create_project
from engine.workspaces import WorkspaceError, create_workspace
from engine.bridge import dispatch
from engine.agent_context import build_agent_context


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
