"""Read-only Workspace Gallery index.

Gallery is a view over canonical Project content and media assets. It does not
copy files or create a second source of truth.
"""
from __future__ import annotations

from typing import Any

from engine.assets import list_assets
from engine.content import list_contents
from engine.jobs import list_jobs
from engine.projects import list_projects
from engine.workspaces import WorkspaceError, get_workspace


def list_gallery_items(
    workspace_id: str, *, project_id: str | None = None,
    item_type: str | None = None, search: str = "",
    publication_status: str | None = None,
) -> list[dict[str, Any]]:
    get_workspace(workspace_id)
    if item_type not in (None, "content", "media"):
        raise WorkspaceError("Jenis Gallery harus content atau media")
    if not isinstance(search, str) or len(search) > 200:
        raise WorkspaceError("Pencarian Gallery maksimal 200 karakter")
    needle = search.strip().casefold()
    allowed_publication_statuses = {"draft", "ready", "scheduled", "published", "failed", "removed"}
    if publication_status is not None and publication_status not in allowed_publication_statuses:
        raise WorkspaceError("Status publikasi Gallery tidak valid")
    projects = list_projects(workspace_id)
    if project_id is not None:
        projects = [item for item in projects if item.get("id") == project_id]
        if not projects:
            raise WorkspaceError("Project tidak ditemukan di Workspace ini")

    items: list[dict[str, Any]] = []
    for project in projects:
        pid = project["id"]
        production_jobs_by_asset: dict[str, list[dict[str, Any]]] = {}
        for job in list_jobs(workspace_id, pid):
            for output in job.get("outputs", []):
                asset_id = output.get("asset_id")
                if isinstance(asset_id, str):
                    production_jobs_by_asset.setdefault(asset_id, []).append({
                        "job_id": job.get("id", ""),
                        "job_type": job.get("type", ""),
                        "job_title": job.get("title", ""),
                        "job_status": job.get("status", ""),
                        "finished_at": job.get("finished_at", ""),
                    })
        if item_type in (None, "content"):
            for content in list_contents(workspace_id, pid):
                item = {
                    "workspace_id": workspace_id, "project_id": pid,
                    "resource_type": "content", "resource_id": content["id"],
                    "title": content.get("title", ""),
                    "content_type": content.get("content_type", ""),
                    "status": content.get("status", ""),
                    "language": content.get("language", ""),
                    "media_asset_ids": content.get("media_asset_ids", []),
                    "source_artifact_id": content.get("source_artifact_id"),
                    "source_artifact_version": content.get("source_artifact_version"),
                    "platform_variants": [
                        {"platform": variant.get("platform", ""), "format": variant.get("format", ""),
                         "has_title": bool(variant.get("title")), "has_body": bool(variant.get("body")),
                         "has_caption": bool(variant.get("caption")), "has_hashtags": bool(variant.get("hashtags")),
                         "has_call_to_action": bool(variant.get("call_to_action")), "has_alt_text": bool(variant.get("alt_text"))}
                        for variant in content.get("platform_variants", [])
                    ],
                    "publications": [
                        {key: publication.get(key, "") for key in (
                            "id", "platform", "account_id", "account_label", "status",
                            "scheduled_at", "published_at", "post_url", "external_post_id", "verification"
                        )}
                        for publication in content.get("publications", [])
                    ],
                    "created_at": content.get("created_at", ""),
                    "updated_at": content.get("updated_at", ""),
                }
                if publication_status is not None and not any(
                    publication.get("status") == publication_status for publication in item["publications"]
                ):
                    continue
                searchable = [item["title"], item["content_type"], item["status"], project.get("title", "")]
                searchable.extend(publication.get("platform", "") + " " + publication.get("account_label", "") for publication in item["publications"])
                searchable.extend(variant.get("platform", "") + " " + variant.get("format", "") for variant in item["platform_variants"])
                if not needle or needle in " ".join(searchable).casefold():
                    items.append(item)
        if item_type in (None, "media") and publication_status is None:
            for asset in list_assets(workspace_id, pid):
                item = {
                    "workspace_id": workspace_id, "project_id": pid,
                    "resource_type": "media", "resource_id": asset["id"],
                    "title": asset.get("title", ""),
                    "asset_type": asset.get("asset_type", ""),
                    "mime_type": asset.get("mime_type", ""),
                    "size_bytes": asset.get("size_bytes", 0),
                    "sha256": asset.get("sha256", ""),
                    "tags": asset.get("tags", []),
                    "file_name": asset.get("file_name", ""),
                    "source_scope": asset.get("source_scope", "project"),
                    "production_jobs": production_jobs_by_asset.get(asset["id"], []),
                    "created_at": asset.get("created_at", ""),
                    "updated_at": asset.get("updated_at", ""),
                }
                if not needle or needle in " ".join((
                    item["title"], item["asset_type"], item["mime_type"], project.get("title", "")
                )).casefold():
                    items.append(item)
    return sorted(
        items,
        key=lambda item: item.get("updated_at", item.get("created_at", "")),
        reverse=True,
    )
