"""JSON CLI for local Workspace, Project, Reference, and Research operations."""
from __future__ import annotations

import argparse
import json
import sys

from engine.projects import create_project, get_project, list_projects, update_project
from engine.planning import create_plan, get_plan, update_plan
from engine.references import create_reference, get_reference, list_references, update_reference
from engine.research import create_research_item, get_research_item, list_research_items, update_research_item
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
    parser = argparse.ArgumentParser(prog="csnext")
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

    research_create = commands.add_parser("create-research", help="Catat klaim dan bukti riset")
    research_create.add_argument("workspace_id")
    research_create.add_argument("project_id")
    research_create.add_argument("--claim", required=True)
    research_create.add_argument("--assessment", default="")
    research_create.add_argument("--references", default="[]")
    research_create.add_argument("--verdict", choices=("unverified", "supported", "contradicted", "mixed", "insufficient_evidence"), default="unverified")
    research_create.add_argument("--limitations", default="")

    research_list = commands.add_parser("list-research", help="Daftar catatan riset dalam Project")
    research_list.add_argument("workspace_id")
    research_list.add_argument("project_id")

    research_get = commands.add_parser("get-research", help="Baca catatan riset")
    research_get.add_argument("workspace_id")
    research_get.add_argument("project_id")
    research_get.add_argument("research_id")

    research_update = commands.add_parser("update-research", help="Perbarui klaim dan penilaian riset")
    research_update.add_argument("workspace_id")
    research_update.add_argument("project_id")
    research_update.add_argument("research_id")
    research_update.add_argument("--claim")
    research_update.add_argument("--assessment")
    research_update.add_argument("--references")
    research_update.add_argument("--verdict", choices=("unverified", "supported", "contradicted", "mixed", "insufficient_evidence"))
    research_update.add_argument("--limitations")

    plan_create = commands.add_parser("create-plan", help="Buat Concept, Script, dan Scene Plan")
    plan_create.add_argument("workspace_id")
    plan_create.add_argument("project_id")
    plan_create.add_argument("--concept", required=True)
    plan_create.add_argument("--script", default="[]")
    plan_create.add_argument("--scenes", default="[]")

    plan_get = commands.add_parser("get-plan", help="Baca planning Project")
    plan_get.add_argument("workspace_id")
    plan_get.add_argument("project_id")

    plan_update = commands.add_parser("update-plan", help="Perbarui bagian planning Project")
    plan_update.add_argument("workspace_id")
    plan_update.add_argument("project_id")
    plan_update.add_argument("--concept")
    plan_update.add_argument("--script")
    plan_update.add_argument("--scenes")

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
        elif args.command == "update-reference":
            result = update_reference(
                args.workspace_id, args.project_id, args.reference_id,
                title=args.title, source_url=args.url, source_type=args.source_type,
                creator=args.creator, notes=args.notes,
                tags=_json_list(args.tags) if args.tags is not None else None,
                status=args.status,
            )
        elif args.command == "create-plan":
            result = create_plan(
                args.workspace_id, args.project_id,
                concept=_json_object(args.concept),
                script=_json_list(args.script), scenes=_json_list(args.scenes),
            )
        elif args.command == "get-plan":
            result = get_plan(args.workspace_id, args.project_id)
        elif args.command == "update-plan":
            result = update_plan(
                args.workspace_id, args.project_id,
                concept=_json_object(args.concept) if args.concept is not None else None,
                script=_json_list(args.script) if args.script is not None else None,
                scenes=_json_list(args.scenes) if args.scenes is not None else None,
            )
        elif args.command == "create-research":
            result = create_research_item(
                args.workspace_id, args.project_id, args.claim,
                assessment=args.assessment, reference_ids=_json_list(args.references),
                verdict=args.verdict, limitations=args.limitations,
            )
        elif args.command == "list-research":
            result = {"research": list_research_items(args.workspace_id, args.project_id)}
        elif args.command == "get-research":
            result = get_research_item(args.workspace_id, args.project_id, args.research_id)
        else:
            result = update_research_item(
                args.workspace_id, args.project_id, args.research_id,
                claim=args.claim, assessment=args.assessment,
                reference_ids=_json_list(args.references) if args.references is not None else None,
                verdict=args.verdict, limitations=args.limitations,
            )
        print(json.dumps({"ok": True, "data": result}, ensure_ascii=False))
        return 0
    except WorkspaceError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
