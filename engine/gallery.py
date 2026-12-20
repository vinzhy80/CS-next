"""Read-only Workspace Gallery index.

Gallery is a view over canonical Project content and media assets. It does not
copy files or create a second source of truth.
"""
from __future__ import annotations

from typing import Any

from engine.assets import list_assets
from engine.content import list_contents
from engine.projects import list_projects
from engine.workspaces import WorkspaceError, get_workspace


def list_gallery_items(
    workspace_id: str, *, project_id: str | None = None,
    item_type: str | None = None, search: str = "",
) -> list[dict[str, Any]]:
    get_workspace(workspace_id)
    if item_type not in (None, "content", "media"):
        raise WorkspaceError("Jenis Gallery harus content atau media")
    if not isinstance(search, str) or len(search) > 200:
        raise WorkspaceError("Pencarian Gallery maksimal 200 karakter")
    needle = search.strip().casefold()
    projects = list_projects(workspace_id)
    if project_id is not None:
        projects = [item for item in projects if item.get("id") == project_id]
        if not projects:
            raise WorkspaceError("Project tidak ditemukan di Workspace ini")

    items: list[dict[str, Any]] = []
    for project in projects:
        pid = project["id"]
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
                    "created_at": content.get("created_at", ""),
                    "updated_at": content.get("updated_at", ""),
                }
                if not needle or needle in " ".join((
                    item["title"], item["content_type"], item["status"], project.get("title", "")
                )).casefold():
                    items.append(item)
        if item_type in (None, "media"):
            for asset in list_assets(workspace_id, pid):
                item = {
                    "workspace_id": workspace_id, "project_id": pid,
                    "resource_type": "media", "resource_id": asset["id"],
                    "title": asset.get("title", ""),
                    "asset_type": asset.get("asset_type", ""),
                    "mime_type": asset.get("mime_type", ""),
                    "size_bytes": asset.get("size_bytes", 0),
                    "sha256": asset.get("sha256", ""),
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
