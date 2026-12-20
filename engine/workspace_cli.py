"""JSON CLI for local Workspace operations: python -m engine.workspace_cli."""
from __future__ import annotations

import argparse
import json
import sys

from engine.projects import create_project, get_project, list_projects, update_project
from engine.references import create_reference, get_reference, list_references, update_reference
from engine.workspaces import (
    WorkspaceError,
    create_workspace,
    get_workspace,
    list_workspaces,
    update_workspace_dna,
)


def _json_object(raw: str) -> dict:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise WorkspaceError("Input DNA bukan JSON yang valid") from exc
    if not isinstance(value, dict):
        raise WorkspaceError("Input DNA harus berupa objek JSON")
    return value


def _json_list(raw: str) -> list:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise WorkspaceError("Input Tag bukan JSON yang valid") from exc
    if not isinstance(value, list):
        raise WorkspaceError("Input Tag harus berupa daftar JSON")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="csnext-workspace")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create", help="Buat Workspace baru")
    create.add_argument("--name", required=True)
    create.add_argument("--description", default="")
    create.add_argument("--dna", default="{}")

    commands.add_parser("list", help="Daftar Workspace")
    get = commands.add_parser("get", help="Baca Workspace")
    get.add_argument("workspace_id")

    update = commands.add_parser("update-dna", help="Perbarui DNA Workspace")
    update.add_argument("workspace_id")
    update.add_argument("--dna", required=True)

    project_create = commands.add_parser("create-project", help="Buat Project di dalam Workspace")
    project_create.add_argument("workspace_id")
    project_create.add_argument("--title", required=True)
    project_create.add_argument("--brief", default="")

    project_list = commands.add_parser("list-projects", help="Daftar Project dalam Workspace")
    project_list.add_argument("workspace_id")

    project_get = commands.add_parser("get-project", help="Baca Project")
    project_get.add_argument("workspace_id")
    project_get.add_argument("project_id")

    project_update = commands.add_parser("update-project", help="Perbarui Project")
    project_update.add_argument("workspace_id")
    project_update.add_argument("project_id")
    project_update.add_argument("--title")
    project_update.add_argument("--brief")
    project_update.add_argument("--status", choices=("draft", "research", "concept", "production", "review", "ready", "archived"))

    reference_create = commands.add_parser("create-reference", help="Tambahkan Referensi ke Project")
    reference_create.add_argument("workspace_id")
    reference_create.add_argument("project_id")
    reference_create.add_argument("--title", required=True)
    reference_create.add_argument("--url", default="")
    reference_create.add_argument("--type", dest="source_type", choices=("website", "article", "video", "image", "audio", "document", "social_post", "other"), default="website")
    reference_create.add_argument("--creator", default="")
    reference_create.add_argument("--notes", default="")
    reference_create.add_argument("--tags", default="[]")

    reference_list = commands.add_parser("list-references", help="Daftar Referensi dalam Project")
    reference_list.add_argument("workspace_id")
    reference_list.add_argument("project_id")

    reference_get = commands.add_parser("get-reference", help="Baca Referensi")
    reference_get.add_argument("workspace_id")
    reference_get.add_argument("project_id")
    reference_get.add_argument("reference_id")

    reference_update = commands.add_parser("update-reference", help="Perbarui Referensi")
    reference_update.add_argument("workspace_id")
    reference_update.add_argument("project_id")
    reference_update.add_argument("reference_id")
    reference_update.add_argument("--title")
    reference_update.add_argument("--url")
    reference_update.add_argument("--type", dest="source_type", choices=("website", "article", "video", "image", "audio", "document", "social_post", "other"))
    reference_update.add_argument("--creator")
    reference_update.add_argument("--notes")
    reference_update.add_argument("--tags")
    reference_update.add_argument("--status", choices=("inbox", "analyzed", "archived"))

    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            result = create_workspace(args.name, args.description, _json_object(args.dna))
        elif args.command == "list":
            result = {"workspaces": list_workspaces()}
        elif args.command == "get":
            result = get_workspace(args.workspace_id)
        elif args.command == "update-dna":
            result = update_workspace_dna(args.workspace_id, _json_object(args.dna))
        elif args.command == "create-project":
            result = create_project(args.workspace_id, args.title, args.brief)
        elif args.command == "list-projects":
            result = {"projects": list_projects(args.workspace_id)}
        elif args.command == "get-project":
            result = get_project(args.workspace_id, args.project_id)
        elif args.command == "update-project":
            result = update_project(
                args.workspace_id, args.project_id,
                title=args.title, brief=args.brief, status=args.status,
            )
        elif args.command == "create-reference":
            result = create_reference(
                args.workspace_id, args.project_id, args.title,
                source_url=args.url, source_type=args.source_type,
                creator=args.creator, notes=args.notes, tags=_json_list(args.tags),
            )
        elif args.command == "list-references":
            result = {"references": list_references(args.workspace_id, args.project_id)}
        elif args.command == "get-reference":
            result = get_reference(args.workspace_id, args.project_id, args.reference_id)
        else:
            result = update_reference(
                args.workspace_id, args.project_id, args.reference_id,
                title=args.title, source_url=args.url, source_type=args.source_type,
                creator=args.creator, notes=args.notes,
                tags=_json_list(args.tags) if args.tags is not None else None,
                status=args.status,
            )
        print(json.dumps({"ok": True, "data": result}, ensure_ascii=False))
        return 0
    except WorkspaceError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
