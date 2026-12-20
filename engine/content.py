"""Project-scoped content deliverables and publication tracking for CS-next.

This module stores editorial content and publication records. It does not upload,
render, schedule, or publish media to third-party platforms.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from engine.projects import _project_dir, get_project
from engine.workspaces import _workspace_dir
from engine.file_lock import serialized_update
from engine.assets import get_asset
from engine.workspace_assets import get_workspace_asset, is_asset_linked
from engine.artifacts import get_artifact, get_artifact_version
from engine.workspaces import WorkspaceError, _now
from engine.workspace_accounts import get_workspace_account, is_account_linked

# Suggested built-in labels for UI discovery only. Validation intentionally accepts
# user-defined labels through _content_type(); do not use this set as an allowlist.
CONTENT_TYPES = frozenset({
    "article", "blog_post", "newsletter", "video", "short_video", "long_video",
    "audio", "podcast", "social_post", "social_thread", "carousel", "story",
    "image", "thumbnail", "infographic", "caption", "other",
})
CONTENT_STATUSES = frozenset({
    "idea", "draft", "in_review", "approved", "scheduled", "published", "archived",
})
PUBLICATION_STATUSES = frozenset({"draft", "ready", "scheduled", "published", "failed", "removed"})


def _text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    cleaned = value.strip()
    if required and not cleaned:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(cleaned) > limit:
        raise WorkspaceError(f"{field} maksimal {limit} karakter")
    if any(ord(char) < 32 and char not in "\n\t\r" for char in cleaned):
        raise WorkspaceError(f"{field} mengandung karakter kontrol")
    return cleaned


def _enum(value: Any, allowed: frozenset[str], field: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise WorkspaceError(f"{field} harus salah satu dari: {', '.join(sorted(allowed))}")
    return value


def _content_type(value: Any) -> str:
    """Validate a user-defined content type; built-ins are suggestions, not a closed enum."""
    if not isinstance(value, str):
        raise WorkspaceError("Jenis Content harus berupa teks")
    cleaned = value.strip().casefold()
    if not cleaned or len(cleaned) > 80 or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", cleaned):
        raise WorkspaceError("Jenis Content harus berupa ID teks 1–80 karakter (huruf, angka, titik, garis, garis bawah)")
    return cleaned


def _tags(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 40:
        raise WorkspaceError("Tag harus berupa daftar maksimal 40 item")
    result = []
    for item in value:
        tag = _text(item, "Tag", 60, required=True)
        if tag.casefold() not in {x.casefold() for x in result}:
            result.append(tag)
    return result


def _asset_ids(workspace_id: str, project_id: str, value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 100:
        raise WorkspaceError("Media asset IDs harus berupa daftar maksimal 100 item")
    result = []
    for item in value:
        if not isinstance(item, str) or not re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", item, re.I
        ):
            raise WorkspaceError("Setiap Media Asset ID harus berupa UUID")
        normalized = item.lower()
        if normalized not in result:
            try:
                get_asset(workspace_id, project_id, normalized)
            except WorkspaceError:
                if not is_asset_linked(workspace_id, project_id, normalized):
                    raise WorkspaceError("Media Asset harus berasal dari Project atau Workspace Library yang tertaut")
                get_workspace_asset(workspace_id, normalized)
            result.append(normalized)
    return result


def _variants(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list) or len(value) > 50:
        raise WorkspaceError("Platform variants harus berupa daftar maksimal 50 item")
    result = []
    seen = set()
    for index, item in enumerate(value):
        if not isinstance(item, dict) or set(item) - {
            "platform", "format", "title", "body", "caption", "hashtags", "call_to_action", "alt_text"
        }:
            raise WorkspaceError(f"Platform variant ke-{index + 1} tidak valid")
        platform = _text(item.get("platform", ""), "Platform", 80, required=True)
        fmt = _text(item.get("format", ""), "Format platform", 80)
        key = (platform.casefold(), fmt.casefold())
        if key in seen:
            raise WorkspaceError("Platform dan format variant tidak boleh duplikat")
        seen.add(key)
        result.append({
            "platform": platform,
            "format": fmt,
            "title": _text(item.get("title", ""), "Judul variant", 300),
            "body": _text(item.get("body", ""), "Isi variant", 30_000),
            "caption": _text(item.get("caption", ""), "Caption variant", 10_000),
            "hashtags": _text(item.get("hashtags", ""), "Hashtag variant", 2_000),
            "call_to_action": _text(item.get("call_to_action", ""), "CTA variant", 1_000),
            "alt_text": _text(item.get("alt_text", ""), "Alt text variant", 1_000),
        })
    return result


def _aware_datetime(value: Any, field: str) -> str:
    cleaned = _text(value, field, 80)
    if not cleaned:
        return ""
    try:
        parsed = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError
    except ValueError as exc:
        raise WorkspaceError(f"{field} harus ISO-8601 dengan zona waktu") from exc
    return cleaned


def _url(value: Any, field: str) -> str:
    cleaned = _text(value, field, 2_048)
    if not cleaned:
        return ""
    try:
        parsed = urlsplit(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError
        parsed.port
    except ValueError as exc:
        raise WorkspaceError(f"{field} harus berupa URL HTTP(S) valid tanpa kredensial") from exc
    return cleaned


def _root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "content"
    if root.is_symlink():
        raise WorkspaceError("Direktori Content tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi Content tidak aman")
    return root.resolve(strict=True)


def _path(workspace_id: str, project_id: str, content_id: str) -> Path:
    if not isinstance(content_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", content_id, re.I
    ):
        raise WorkspaceError("ID Content tidak valid")
    root = _root(workspace_id, project_id)
    candidate = root / f"{content_id.lower()}.json"
    if candidate.is_symlink() or not candidate.is_file():
        raise WorkspaceError("Content tidak ditemukan atau tidak aman")
    if candidate.resolve(strict=True).parent != root:
        raise WorkspaceError("Content berada di luar Project")
    return candidate


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Content tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Content rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data Content tidak didukung")
    return record


def _write(root: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".content-", suffix=".tmp", dir=root)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except (OSError, TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Gagal menyimpan Content: data tidak valid atau penyimpanan gagal") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _publication(value: dict[str, Any], publication_id: str | None = None) -> dict[str, Any]:
    allowed = {
        "platform", "account_id", "account_label", "status", "scheduled_at", "published_at",
        "post_url", "external_post_id", "notes",
    }
    if not isinstance(value, dict) or set(value) - allowed:
        raise WorkspaceError("Publication record tidak valid")
    status = _enum(value.get("status", "draft"), PUBLICATION_STATUSES, "Status publikasi")
    published_at = _aware_datetime(value.get("published_at", ""), "Waktu publikasi")
    scheduled_at = _aware_datetime(value.get("scheduled_at", ""), "Waktu jadwal")
    post_url = _url(value.get("post_url", ""), "URL postingan")
    external_post_id = _text(value.get("external_post_id", ""), "ID postingan eksternal", 240)
    account_id = value.get("account_id")
    if account_id is not None and (not isinstance(account_id, str) or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", account_id, re.I)):
        raise WorkspaceError("ID Akun publikasi tidak valid")
    if status == "scheduled" and not scheduled_at:
        raise WorkspaceError("Publikasi berstatus scheduled harus memiliki scheduled_at")
    if status == "published" and not published_at:
        raise WorkspaceError("Publikasi berstatus published harus memiliki published_at")
    if status == "published" and not (post_url or external_post_id):
        raise WorkspaceError("Publikasi published harus memiliki URL atau ID postingan sebagai bukti yang dicatat")
    return {
        "id": publication_id or str(uuid.uuid4()),
        "platform": _text(value.get("platform", ""), "Platform publikasi", 80, required=True),
        "account_id": account_id.lower() if account_id else None,
        "account_label": _text(value.get("account_label", ""), "Akun publikasi", 120),
        "status": status,
        "scheduled_at": scheduled_at,
        "published_at": published_at,
        "post_url": post_url,
        "external_post_id": external_post_id,
        "verification": "user_reported" if status == "published" else "not_verified",
        "notes": _text(value.get("notes", ""), "Catatan publikasi", 2_000),
    }


def _script_source(
    workspace_id: str, project_id: str, artifact_id: Any, version: Any = None,
) -> tuple[str | None, int | None]:
    if artifact_id in (None, ""):
        if version is not None:
            raise WorkspaceError("Versi Script tidak dapat ditetapkan tanpa Artifact Script")
        return None, None
    if not isinstance(artifact_id, str):
        raise WorkspaceError("ID Artifact Script harus berupa teks")
    artifact = get_artifact(workspace_id, project_id, artifact_id)
    if artifact.get("artifact_type") != "script":
        raise WorkspaceError("Content hanya dapat menautkan Artifact bertipe Script")
    selected_version = artifact["version"] if version is None else version
    get_artifact_version(workspace_id, project_id, artifact_id, selected_version)
    return artifact["id"], selected_version


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.artifact-update.lock')
@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.media-link-update.lock')
def create_content(
    workspace_id: str, project_id: str, title: str, *, content_type: str,
    body: str = "", summary: str = "", status: str = "draft",
    language: str = "id", tags: list[str] | None = None,
    media_asset_ids: list[str] | None = None,
    platform_variants: list[dict[str, Any]] | None = None,
    source_artifact_id: str | None = None, source_artifact_version: int | None = None,
) -> dict[str, Any]:
    root = _root(workspace_id, project_id, create=True)
    normalized_type = _content_type(content_type)
    source_id, source_version = _script_source(
        workspace_id, project_id, source_artifact_id, source_artifact_version
    )
    normalized_body = _text(body, "Isi Content", 100_000)
    if source_id and (normalized_type != "script" or normalized_body):
        raise WorkspaceError("Content yang menautkan Script harus bertipe script dan tidak boleh menyalin isi Script ke body")
    now = _now()
    record = {
        "schema_version": 1, "id": str(uuid.uuid4()),
        "workspace_id": workspace_id, "project_id": project_id,
        "title": _text(title, "Judul Content", 240, required=True),
        "content_type": normalized_type,
        "body": normalized_body,
        "source_artifact_id": source_id,
        "source_artifact_version": source_version,
        "summary": _text(summary, "Ringkasan Content", 4_000),
        "status": _enum(status, CONTENT_STATUSES, "Status Content"),
        "language": _text(language, "Bahasa", 24, required=True),
        "tags": _tags([] if tags is None else tags),
        "media_asset_ids": _asset_ids(workspace_id, project_id, [] if media_asset_ids is None else media_asset_ids),
        "platform_variants": _variants([] if platform_variants is None else platform_variants),
        "publications": [],
        "created_at": now, "updated_at": now,
    }
    _write(root, root / f"{record['id']}.json", record)
    return record


def get_content(workspace_id: str, project_id: str, content_id: str) -> dict[str, Any]:
    record = _read(_path(workspace_id, project_id, content_id))
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != content_id.lower():
        raise WorkspaceError("Content tidak cocok dengan Project")
    return record


def list_contents(
    workspace_id: str, project_id: str, *, content_type: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    root = _root(workspace_id, project_id)
    if not root.exists():
        return []
    if content_type is not None:
        content_type = _content_type(content_type)
    if status is not None:
        _enum(status, CONTENT_STATUSES, "Status Content")
    records = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            record = _read(path)
            if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != path.stem:
                continue
            if content_type is not None and record.get("content_type") != content_type:
                continue
            if status is not None and record.get("status") != status:
                continue
            records.append(record)
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.artifact-update.lock')
@serialized_update(lambda args, kwargs: _path(args[0], args[1], args[2]).with_suffix('.lock'))
@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.media-link-update.lock')
def update_content(
    workspace_id: str, project_id: str, content_id: str, *,
    title: str | None = None, content_type: str | None = None,
    body: str | None = None, summary: str | None = None,
    status: str | None = None, language: str | None = None,
    tags: list[str] | None = None, media_asset_ids: list[str] | None = None,
    platform_variants: list[dict[str, Any]] | None = None,
    source_artifact_id: str | None = None, source_artifact_version: int | None = None,
) -> dict[str, Any]:
    changes = (title, content_type, body, summary, status, language, tags, media_asset_ids, platform_variants, source_artifact_id, source_artifact_version)
    if all(value is None for value in changes):
        raise WorkspaceError("Tidak ada perubahan Content yang diminta")
    path = _path(workspace_id, project_id, content_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != content_id.lower():
        raise WorkspaceError("Content tidak cocok dengan Project")
    if title is not None:
        record["title"] = _text(title, "Judul Content", 240, required=True)
    if content_type is not None:
        record["content_type"] = _content_type(content_type)
    if body is not None:
        record["body"] = _text(body, "Isi Content", 100_000)
    if summary is not None:
        record["summary"] = _text(summary, "Ringkasan Content", 4_000)
    if status is not None:
        record["status"] = _enum(status, CONTENT_STATUSES, "Status Content")
    if language is not None:
        record["language"] = _text(language, "Bahasa", 24, required=True)
    if tags is not None:
        record["tags"] = _tags(tags)
    if media_asset_ids is not None:
        record["media_asset_ids"] = _asset_ids(workspace_id, project_id, media_asset_ids)
    if platform_variants is not None:
        record["platform_variants"] = _variants(platform_variants)
    if source_artifact_id is not None:
        source_id, source_version = _script_source(
            workspace_id, project_id, source_artifact_id, source_artifact_version
        )
        record["source_artifact_id"] = source_id
        record["source_artifact_version"] = source_version
    elif source_artifact_version is not None:
        source_id, source_version = _script_source(
            workspace_id, project_id, record.get("source_artifact_id"), source_artifact_version
        )
        record["source_artifact_id"] = source_id
        record["source_artifact_version"] = source_version
    if record.get("source_artifact_id") and (
        record.get("content_type") != "script" or record.get("body", "")
    ):
        raise WorkspaceError("Content yang menautkan Script harus bertipe script dan tidak boleh menyalin isi Script ke body")
    record["updated_at"] = _now()
    _write(path.parent, path, record)
    return record


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.social-accounts-update.lock')
@serialized_update(lambda args, kwargs: _path(args[0], args[1], args[2]).with_suffix('.lock'))
def add_publication(
    workspace_id: str, project_id: str, content_id: str, *,
    platform: str, account_id: str | None = None, account_label: str = "", status: str = "draft",
    scheduled_at: str = "", published_at: str = "", post_url: str = "",
    external_post_id: str = "", notes: str = "",
) -> dict[str, Any]:
    path = _path(workspace_id, project_id, content_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != content_id.lower():
        raise WorkspaceError("Content tidak cocok dengan Project")
    resolved_label = account_label
    if account_id is not None:
        if not is_account_linked(workspace_id, project_id, account_id):
            raise WorkspaceError("Akun publikasi harus tertaut ke Project aktif")
        account = get_workspace_account(workspace_id, account_id)
        if account.get("status") != "active":
            raise WorkspaceError("Akun publikasi tidak aktif")
        if account.get("platform", "").casefold() != str(platform).casefold():
            raise WorkspaceError("Platform publikasi tidak cocok dengan platform Akun")
        resolved_label = account.get("handle") or account.get("display_name", "")
    publication = _publication({
        "platform": platform, "account_id": account_id, "account_label": resolved_label, "status": status,
        "scheduled_at": scheduled_at, "published_at": published_at,
        "post_url": post_url, "external_post_id": external_post_id, "notes": notes,
    })
    record["publications"].append(publication)
    record["updated_at"] = _now()
    _write(path.parent, path, record)
    return publication


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.social-accounts-update.lock')
@serialized_update(lambda args, kwargs: _path(args[0], args[1], args[2]).with_suffix('.lock'))
def update_publication(
    workspace_id: str, project_id: str, content_id: str, publication_id: str, *,
    platform: str | None = None, account_id: str | None = None, account_label: str | None = None,
    status: str | None = None, scheduled_at: str | None = None,
    published_at: str | None = None, post_url: str | None = None,
    external_post_id: str | None = None, notes: str | None = None,
    detach_account: bool = False,
) -> dict[str, Any]:
    if not isinstance(detach_account, bool):
        raise WorkspaceError("detach_account harus berupa boolean")
    if detach_account and account_id is not None:
        raise WorkspaceError("Tidak dapat mengganti dan melepas akun dalam satu perubahan")
    changes = (platform, account_id, account_label, status, scheduled_at, published_at, post_url, external_post_id, notes)
    if detach_account:
        changes = (*changes, True)
    if all(value is None for value in changes):
        raise WorkspaceError("Tidak ada perubahan Publication yang diminta")
    path = _path(workspace_id, project_id, content_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != content_id.lower():
        raise WorkspaceError("Content tidak cocok dengan Project")
    current = next((item for item in record["publications"] if item.get("id") == publication_id.lower()), None)
    if current is None:
        raise WorkspaceError("Publication tidak ditemukan")
    merged = {key: current.get(key) for key in (
        "platform", "account_id", "account_label", "status", "scheduled_at", "published_at",
        "post_url", "external_post_id", "notes",
    )}
    if detach_account:
        merged["account_id"] = None
    for key, value in {
        "platform": platform, "account_id": account_id, "account_label": account_label, "status": status,
        "scheduled_at": scheduled_at, "published_at": published_at,
        "post_url": post_url, "external_post_id": external_post_id, "notes": notes,
    }.items():
        if value is not None:
            merged[key] = value
    if merged.get("account_id"):
        if not is_account_linked(workspace_id, project_id, merged["account_id"]):
            raise WorkspaceError("Akun publikasi harus tertaut ke Project aktif")
        account = get_workspace_account(workspace_id, merged["account_id"])
        if account.get("status") != "active" or account.get("platform", "").casefold() != str(merged.get("platform", "")).casefold():
            raise WorkspaceError("Akun publikasi tidak aktif atau platform tidak cocok")
        merged["account_label"] = account.get("handle") or account.get("display_name", "")
    updated = _publication(merged, publication_id=publication_id)
    record["publications"] = [updated if item.get("id") == publication_id.lower() else item for item in record["publications"]]
    record["updated_at"] = _now()
    _write(path.parent, path, record)
    return updated
