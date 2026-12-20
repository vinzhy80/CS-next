"""JSON CLI for local Workspace operations: python -m engine.workspace_cli."""
from __future__ import annotations

import argparse
import json
import sys

from engine.projects import create_project, get_project, list_projects, update_project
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
        else:
            result = update_project(
                args.workspace_id, args.project_id,
                title=args.title, brief=args.brief, status=args.status,
            )
        print(json.dumps({"ok": True, "data": result}, ensure_ascii=False))
        return 0
    except WorkspaceError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
