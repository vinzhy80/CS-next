"""Build a validated, read-only manual publishing handoff from canonical records.

This prepares copy and verified media references for a human. It never uploads,
schedules, changes publication state, or claims that files were exported.
"""
from __future__ import annotations
from typing import Any

from engine.assets import get_asset
from engine.content import get_content
from engine.workspace_accounts import get_workspace_account, is_account_linked
from engine.workspace_assets import asset_rights_accepted
from engine.workspaces import WorkspaceError


def prepare_manual_publication(
    workspace_id: str, project_id: str, content_id: str, *,
    platform: str, account_id: str | None = None, format: str = "",
) -> dict[str, Any]:
    if not isinstance(platform, str) or not platform.strip() or len(platform.strip()) > 80:
        raise WorkspaceError("Platform tujuan wajib diisi")
    platform = platform.strip()
    if not isinstance(format, str) or len(format) > 80:
        raise WorkspaceError("Format tujuan tidak valid")
    content = get_content(workspace_id, project_id, content_id)
    variants = content.get("platform_variants", [])
    matching = [item for item in variants if item.get("platform", "").casefold() == platform.casefold()]
    selected = None
    if matching:
        if format:
            matching = [item for item in matching if item.get("format", "").casefold() == format.casefold()]
            if not matching:
                raise WorkspaceError("Variant platform dan format yang diminta tidak ditemukan")
        elif len(matching) > 1:
            raise WorkspaceError("Content memiliki beberapa format untuk platform ini; format harus dipilih")
        selected = matching[0]
    elif variants:
        raise WorkspaceError("Content belum memiliki variant untuk platform tujuan")
    else:
        selected = {
            "platform": platform, "format": format,
            "title": content.get("title", ""), "body": content.get("body", ""),
            "caption": "", "hashtags": "", "call_to_action": "", "alt_text": "",
        }

    account = None
    if account_id is not None:
        if not is_account_linked(workspace_id, project_id, account_id):
            raise WorkspaceError("Akun tujuan harus tertaut ke Project aktif")
        account = get_workspace_account(workspace_id, account_id)
        if account.get("status") != "active":
            raise WorkspaceError("Akun tujuan tidak aktif")
        if account.get("platform", "").casefold() != platform.casefold():
            raise WorkspaceError("Platform akun tidak cocok dengan tujuan publikasi")

    media = []
    warnings = []
    for asset_id in content.get("media_asset_ids", []):
        asset = get_asset(workspace_id, project_id, asset_id, verify_file=True)
        rights_state = str(asset.get("rights_state", "unknown"))
        rights_review = asset.get("rights_review") if isinstance(asset.get("rights_review"), dict) else None
        if rights_state in {"restricted", "not_permitted"}:
            raise WorkspaceError(
                f"Media '{asset.get('title') or asset_id}' memiliki status hak pakai {rights_state} dan tidak boleh masuk paket handoff"
            )
        if not asset_rights_accepted(asset):
            warnings.append("media_rights_unresolved")
        if rights_review:
            if rights_review.get("commercial_use") is False:
                warnings.append("media_commercial_use_not_allowed")
            if rights_review.get("modification_allowed") is False:
                warnings.append("media_modification_not_allowed")
            if rights_review.get("license") and not rights_review.get("attribution"):
                warnings.append("media_attribution_not_recorded")
        media.append({
            "id": asset["id"], "title": asset.get("title", ""),
            "asset_type": asset.get("asset_type", ""), "file_name": asset.get("file_name", ""),
            "mime_type": asset.get("mime_type", ""), "size_bytes": asset.get("size_bytes", 0),
            "sha256": asset.get("sha256", ""), "source_scope": asset.get("source_scope", "project"),
            "rights_state": rights_state, "rights_review": rights_review,
            "rights_accepted": asset_rights_accepted(asset),
            "download_path": f"/v1/media/download?workspace_id={workspace_id}&project_id={project_id}&asset_id={asset['id']}",
            "file_verified": True,
        })

    if content.get("status") != "approved":
        warnings.append("content_not_approved")
    if account is None:
        warnings.append("target_account_not_selected")
    if not media:
        warnings.append("no_media_attached")
    if not any(selected.get(key) for key in ("body", "caption")):
        warnings.append("no_copy_text")
    warnings = list(dict.fromkeys(warnings))
    return {
        "kind": "manual_publication_handoff",
        "workspace_id": workspace_id, "project_id": project_id,
        "content_id": content["id"], "content_title": content.get("title", ""),
        "content_status": content.get("status", ""),
        "platform": platform, "format": selected.get("format", ""),
        "account": None if account is None else {
            "id": account["id"], "platform": account["platform"],
            "display_name": account["display_name"], "handle": account.get("handle", ""),
            "profile_url": account.get("profile_url", ""),
        },
        "copy": {
            "title": selected.get("title", ""), "body": selected.get("body", ""),
            "caption": selected.get("caption", ""), "hashtags": selected.get("hashtags", ""),
            "call_to_action": selected.get("call_to_action", ""),
            "alt_text": selected.get("alt_text", ""),
        },
        "media": media,
        "warnings": warnings,
        "delivery": {
            "mode": "manual", "user_approval_required": True,
            "upload_performed": False, "schedule_created": False,
            "media_files_included": False,
        },
    }
