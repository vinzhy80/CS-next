"""Create a small, inspectable text export from an approved Content record."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.assets import get_asset
from engine.content import get_content
from engine.projects import _project_dir, get_project
from engine.workspaces import WorkspaceError, _now


def _export_root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "exports"
    if root.is_symlink():
        raise WorkspaceError("Direktori export tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi export tidak aman")
    return root.resolve(strict=True)


def _atomic_write(directory: Path, path: Path, data: bytes) -> str:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".export-", suffix=".tmp", dir=directory)
        with os.fdopen(fd, "wb") as stream:
            fd = None
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan file export") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass
    return hashlib.sha256(data).hexdigest()


def create_text_export(
    workspace_id: str, project_id: str, content_id: str,
) -> dict[str, Any]:
    if not isinstance(content_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        content_id,
        re.I,
    ):
        raise WorkspaceError("ID Content tidak valid")
    content = get_content(workspace_id, project_id, content_id)
    if content.get("status") != "approved":
        raise WorkspaceError("Content harus berstatus approved sebelum diekspor")

    root = _export_root(workspace_id, project_id, create=True)
    export_id = str(uuid.uuid4())
    directory = root / export_id
    if directory.exists():
        raise WorkspaceError("ID export sudah digunakan")
    directory.mkdir(mode=0o700)

    title = content.get("title", "").strip()
    body = content.get("body", "").strip()
    summary = content.get("summary", "").strip()
    variants = content.get("platform_variants", [])

    lines = [
        f"# {title or 'Content tanpa judul'}",
        "",
        f"Type: {content.get('content_type', 'other')}",
        f"Language: {content.get('language', 'id')}",
    ]
    if summary:
        lines.extend(["", "## Summary", "", summary])
    if body:
        lines.extend(["", "## Copy", "", body])
    if variants:
        lines.extend(["", "## Platform variants"])
        for variant in variants:
            platform = variant.get("platform", "")
            fmt = variant.get("format", "")
            heading = " / ".join(item for item in (platform, fmt) if item)
            lines.extend(["", f"### {heading or 'Variant'}"])
            if variant.get("title"):
                lines.extend(["", f"**Title:** {variant['title']}"])
            if variant.get("body"):
                lines.extend(["", variant["body"]])
            if variant.get("caption"):
                lines.extend(["", "**Caption:**", "", variant["caption"]])
            if variant.get("hashtags"):
                lines.extend(["", f"**Hashtags:** {variant['hashtags']}"])
            if variant.get("call_to_action"):
                lines.extend(["", f"**CTA:** {variant['call_to_action']}"])
            if variant.get("alt_text"):
                lines.extend(["", f"**Alt text:** {variant['alt_text']}"])

    media = []
    for asset_id in content.get("media_asset_ids", []):
        asset = get_asset(workspace_id, project_id, asset_id, verify_file=True)
        media.append({
            "id": asset["id"],
            "title": asset.get("title", ""),
            "asset_type": asset.get("asset_type", ""),
            "file_name": asset.get("file_name", ""),
            "mime_type": asset.get("mime_type", ""),
            "size_bytes": asset.get("size_bytes", 0),
            "sha256": asset.get("sha256", ""),
            "source_scope": asset.get("source_scope", "project"),
        })
    if media:
        lines.extend(["", "## Media provenance"])
        for item in media:
            lines.extend([
                "",
                f"- {item['title'] or item['file_name']}",
                f"  - asset_id: `{item['id']}`",
                f"  - sha256: `{item['sha256']}`",
                f"  - source_scope: `{item['source_scope']}`",
            ])

    data = ("\n".join(lines).rstrip() + "\n").encode("utf-8")
    content_path = directory / "content.md"
    content_sha256 = _atomic_write(directory, content_path, data)
    now = _now()
    manifest = {
        "schema_version": 1,
        "kind": "csnext_text_export",
        "id": export_id,
        "workspace_id": workspace_id,
        "project_id": project_id,
        "content_id": content["id"],
        "content_status": content.get("status", ""),
        "created_at": now,
        "files": [{
            "name": "content.md",
            "mime_type": "text/markdown",
            "size_bytes": len(data),
            "sha256": content_sha256,
        }],
        "media": media,
        "qc": {
            "content_approved": True,
            "title_present": bool(title),
            "copy_present": bool(body or summary or any(
                variant.get("body") or variant.get("caption")
                for variant in variants
            )),
            "media_checksums_verified": True,
        },
        "delivery": {
            "mode": "local_export",
            "user_approval_required": True,
            "remote_publish_performed": False,
        },
    }
    manifest_data = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _atomic_write(directory, directory / "manifest.json", manifest_data)
    return manifest


def open_export_file(
    workspace_id: str,
    project_id: str,
    export_id: str,
    file_name: str,
):
    if not isinstance(export_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        export_id,
        re.I,
    ):
        raise WorkspaceError("ID export tidak valid")
    if file_name not in {"content.md", "manifest.json"}:
        raise WorkspaceError("File export tidak valid")
    root = _export_root(workspace_id, project_id)
    directory = root / export_id.lower()
    if (
        directory.is_symlink()
        or not directory.is_dir()
        or directory.resolve(strict=True).parent != root
    ):
        raise WorkspaceError("Export tidak ditemukan atau tidak aman")
    path = directory / file_name
    if (
        path.is_symlink()
        or not path.is_file()
        or path.resolve(strict=True).parent != directory.resolve(strict=True)
    ):
        raise WorkspaceError("File export tidak ditemukan atau tidak aman")
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        stream = os.fdopen(fd, "rb")
        metadata = os.fstat(stream.fileno())
    except OSError as exc:
        raise WorkspaceError("File export tidak dapat dibuka") from exc
    if not stat.S_ISREG(metadata.st_mode):
        stream.close()
        raise WorkspaceError("File export harus berupa file reguler")
    return stream, metadata.st_size
