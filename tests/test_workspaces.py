import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.workspaces import (
    WorkspaceError,
    create_workspace,
    get_workspace,
    list_workspaces,
    update_workspace_dna,
    patch_workspace_dna,
)


class WorkspacePersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "private" / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_create_and_reopen_workspace(self):
        created = create_workspace("Studio Utama", "Konten edukasi", {"voice": "jelas"})
        reopened = get_workspace(created["id"])
        self.assertEqual(reopened["name"], "Studio Utama")
        self.assertEqual(reopened["dna"], {"voice": "jelas"})
        self.assertTrue((self.root / created["id"] / "workspace.json").is_file())

    def test_workspace_data_isolated(self):
        first = create_workspace("Alpha", dna={"tone": "calm"})
        second = create_workspace("Beta", dna={"tone": "bold"})
        update_workspace_dna(first["id"], {"tone": "documentary"})
        self.assertEqual(get_workspace(second["id"])["dna"], {"tone": "bold"})

    def test_list_workspaces(self):
        create_workspace("Alpha")
        create_workspace("Beta")
        self.assertEqual({item["name"] for item in list_workspaces()}, {"Alpha", "Beta"})

    def test_duplicate_names_are_case_insensitive(self):
        create_workspace("My Studio")
        with self.assertRaisesRegex(WorkspaceError, "sudah digunakan"):
            create_workspace("my studio")

    def test_rejects_invalid_names(self):
        for value in ("", "x", "../escape", "..\\escape", ".", "..", "two\nlines", 42):
            with self.subTest(value=value):
                with self.assertRaises(WorkspaceError):
                    create_workspace(value)

    def test_rejects_non_object_dna(self):
        with self.assertRaises(WorkspaceError):
            create_workspace("Studio", dna=["not", "an", "object"])

    def test_rejects_unknown_workspace_id(self):
        with self.assertRaises(WorkspaceError):
            get_workspace("../../outside")

    def test_rejects_workspace_directory_symlink(self):
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        self.root.mkdir(parents=True)
        link = self.root / "00000000-0000-0000-0000-000000000001"
        link.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(WorkspaceError):
            get_workspace(link.name)

    def test_update_persists_dna_and_timestamp(self):
        created = create_workspace("DNA Lab")
        updated = update_workspace_dna(created["id"], {"audience": "creators"})
        self.assertEqual(get_workspace(created["id"])["dna"], {"audience": "creators"})
        self.assertEqual(updated["id"], created["id"])


    def test_patch_dna_preserves_unmentioned_nested_and_custom_fields(self):
        created = create_workspace("Patch DNA", dna={
            "voice": "clear", "audience": {"age": "adult", "region": "ID"},
            "custom": {"keep": True},
        })
        updated = patch_workspace_dna(created["id"], {
            "audience": {"region": "SEA"}, "new_rule": ["cite", "sources"],
        })
        self.assertEqual(updated["dna"], {
            "voice": "clear", "audience": {"age": "adult", "region": "SEA"},
            "custom": {"keep": True}, "new_rule": ["cite", "sources"],
        })
        removed = patch_workspace_dna(created["id"], {"audience": {"age": None}})
        self.assertEqual(removed["dna"]["audience"], {"region": "SEA"})
        self.assertIn("custom", removed["dna"])

    def test_patch_dna_rejects_non_object_and_oversized_result(self):
        created = create_workspace("Invalid Patch", dna={"keep": True})
        with self.assertRaises(WorkspaceError):
            patch_workspace_dna(created["id"], ["not", "object"])
        with self.assertRaises(WorkspaceError):
            patch_workspace_dna(created["id"], {"invalid_number": float("nan")})
        with self.assertRaises(WorkspaceError):
            patch_workspace_dna(created["id"], {"too_large": "x" * 33_000})
        self.assertEqual(get_workspace(created["id"])["dna"], {"keep": True})

    def test_create_and_update_reject_non_finite_dna(self):
        with self.assertRaises(WorkspaceError):
            create_workspace("NaN DNA", dna={"score": float("nan")})
        with self.assertRaises(WorkspaceError):
            create_workspace("Infinite DNA", dna={"score": float("inf")})
        created = create_workspace("Finite DNA")
        with self.assertRaises(WorkspaceError):
            update_workspace_dna(created["id"], {"score": float("nan")})
        self.assertEqual(get_workspace(created["id"])["dna"], {})

if __name__ == "__main__":
    unittest.main()
