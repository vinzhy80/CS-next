"""JSON CLI for Workspace, Project, Reference, Research, Planning, Content, and publication records."""
from __future__ import annotations

import argparse
import json
import sys

from engine.assets import get_asset, import_asset, list_assets
from engine.content import (
    add_publication, create_content, get_content, list_contents,
    update_content, update_publication,
)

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
        raise WorkspaceError("Input objek bukan JSON yang valid") from exc
    if not isinstance(value, dict):
        raise WorkspaceError("Input harus berupa objek JSON")
    return value


def _json_list(raw: str) -> list:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise WorkspaceError("Input daftar bukan JSON yang valid") from exc
    if not isinstance(value, list):
        raise WorkspaceError("Input harus berupa daftar JSON")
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


    content_create = commands.add_parser("create-content", help="Buat artikel, video, postingan, atau deliverable konten")
    content_create.add_argument("workspace_id")
    content_create.add_argument("project_id")
    content_create.add_argument("--title", required=True)
    content_create.add_argument("--type", dest="content_type", required=True, choices=("article", "blog_post", "newsletter", "video", "short_video", "long_video", "audio", "podcast", "social_post", "social_thread", "carousel", "story", "image", "thumbnail", "infographic", "caption", "other"))
    content_create.add_argument("--body", default="")
    content_create.add_argument("--summary", default="")
    content_create.add_argument("--status", choices=("idea", "draft", "in_review", "approved", "scheduled", "published", "archived"), default="draft")
    content_create.add_argument("--language", default="id")
    content_create.add_argument("--tags", default="[]")
    content_create.add_argument("--media-assets", default="[]")
    content_create.add_argument("--variants", default="[]")

    content_list = commands.add_parser("list-content", help="Daftar konten dalam Project")
    content_list.add_argument("workspace_id")
    content_list.add_argument("project_id")
    content_list.add_argument("--type", dest="content_type")
    content_list.add_argument("--status")

    content_get = commands.add_parser("get-content", help="Baca satu konten beserta variant dan riwayat publikasi")
    content_get.add_argument("workspace_id")
    content_get.add_argument("project_id")
    content_get.add_argument("content_id")

    content_update = commands.add_parser("update-content", help="Perbarui konten")
    content_update.add_argument("workspace_id")
    content_update.add_argument("project_id")
    content_update.add_argument("content_id")
    content_update.add_argument("--title")
    content_update.add_argument("--type", dest="content_type")
    content_update.add_argument("--body")
    content_update.add_argument("--summary")
    content_update.add_argument("--status")
    content_update.add_argument("--language")
    content_update.add_argument("--tags")
    content_update.add_argument("--media-assets")
    content_update.add_argument("--variants")

    publication_add = commands.add_parser("add-publication", help="Catat target akun dan status publikasi; tidak mengunggah konten")
    publication_add.add_argument("workspace_id")
    publication_add.add_argument("project_id")
    publication_add.add_argument("content_id")
    publication_add.add_argument("--platform", required=True)
    publication_add.add_argument("--account", default="")
    publication_add.add_argument("--status", choices=("draft", "ready", "scheduled", "published", "failed", "removed"), default="draft")
    publication_add.add_argument("--scheduled-at", default="")
    publication_add.add_argument("--published-at", default="")
    publication_add.add_argument("--url", default="")
    publication_add.add_argument("--external-id", default="")
    publication_add.add_argument("--notes", default="")

    publication_update = commands.add_parser("update-publication", help="Perbarui status dan metadata publikasi")
    publication_update.add_argument("workspace_id")
    publication_update.add_argument("project_id")
    publication_update.add_argument("content_id")
    publication_update.add_argument("publication_id")
    publication_update.add_argument("--platform")
    publication_update.add_argument("--account")
    publication_update.add_argument("--status", choices=("draft", "ready", "scheduled", "published", "failed", "removed"))
    publication_update.add_argument("--scheduled-at")
    publication_update.add_argument("--published-at")
    publication_update.add_argument("--url")
    publication_update.add_argument("--external-id")
    publication_update.add_argument("--notes")


    asset_import = commands.add_parser("import-asset", help="Salin file media ke Media Library Project")
    asset_import.add_argument("workspace_id")
    asset_import.add_argument("project_id")
    asset_import.add_argument("--source", required=True)
    asset_import.add_argument("--title", required=True)
    asset_import.add_argument("--type", dest="asset_type", required=True, choices=("image", "video", "audio", "document", "subtitle", "project_file", "other"))
    asset_import.add_argument("--description", default="")
    asset_import.add_argument("--tags", default="[]")

    asset_list = commands.add_parser("list-assets", help="Daftar aset media dalam Project")
    asset_list.add_argument("workspace_id")
    asset_list.add_argument("project_id")
    asset_list.add_argument("--type", dest="asset_type")

    asset_get = commands.add_parser("get-asset", help="Baca metadata dan verifikasi file Media Asset")
    asset_get.add_argument("workspace_id")
    asset_get.add_argument("project_id")
    asset_get.add_argument("asset_id")
    asset_get.add_argument("--verify-file", action="store_true")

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


        elif args.command == "import-asset":
            result = import_asset(
                args.workspace_id, args.project_id, args.source, args.title,
                asset_type=args.asset_type, description=args.description,
                tags=_json_list(args.tags),
            )
        elif args.command == "list-assets":
            result = {"assets": list_assets(args.workspace_id, args.project_id, asset_type=args.asset_type)}
        elif args.command == "get-asset":
            result = get_asset(args.workspace_id, args.project_id, args.asset_id, verify_file=args.verify_file)
        elif args.command == "create-content":
            result = create_content(
                args.workspace_id, args.project_id, args.title,
                content_type=args.content_type, body=args.body, summary=args.summary,
                status=args.status, language=args.language, tags=_json_list(args.tags),
                media_asset_ids=_json_list(args.media_assets),
                platform_variants=_json_list(args.variants),
            )
        elif args.command == "list-content":
            result = {"content": list_contents(
                args.workspace_id, args.project_id,
                content_type=args.content_type, status=args.status,
            )}
        elif args.command == "get-content":
            result = get_content(args.workspace_id, args.project_id, args.content_id)
        elif args.command == "update-content":
            result = update_content(
                args.workspace_id, args.project_id, args.content_id,
                title=args.title, content_type=args.content_type, body=args.body,
                summary=args.summary, status=args.status, language=args.language,
                tags=_json_list(args.tags) if args.tags is not None else None,
                media_asset_ids=_json_list(args.media_assets) if args.media_assets is not None else None,
                platform_variants=_json_list(args.variants) if args.variants is not None else None,
            )
        elif args.command == "add-publication":
            result = add_publication(
                args.workspace_id, args.project_id, args.content_id,
                platform=args.platform, account_label=args.account, status=args.status,
                scheduled_at=args.scheduled_at, published_at=args.published_at,
                post_url=args.url, external_post_id=args.external_id, notes=args.notes,
            )
        elif args.command == "update-publication":
            result = update_publication(
                args.workspace_id, args.project_id, args.content_id, args.publication_id,
                platform=args.platform, account_label=args.account, status=args.status,
                scheduled_at=args.scheduled_at, published_at=args.published_at,
                post_url=args.url, external_post_id=args.external_id, notes=args.notes,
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
