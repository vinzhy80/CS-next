"""Create a small, inspectable text export from an approved Content record."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
import uuid
import zipfile
from pathlib import Path
from typing import Any

from engine.assets import get_asset, open_asset_stream
from engine.content import get_content
from engine.evidence import capture_reference_snapshot, is_snapshot_valid
from engine.planning import get_plan
from engine.research import get_research_item
from engine.projects import _project_dir, get_project
from engine.publication_package import prepare_manual_publication
from engine.workspaces import WorkspaceError, _now

_ID_PATTERN = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I,
)
_HANDOFF_FILES = {"handoff.md", "handoff.json", "handoff.zip"}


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
                f"  - rights_state: `{item.get('rights_state', 'unknown')}`",
                f"  - rights_accepted: `{bool(item.get('rights_accepted', False))}`",
            ])
            rights_review = item.get("rights_review")
            if isinstance(rights_review, dict):
                for key, label in (("license", "license"), ("license_url", "license_url"),
                                   ("source_url", "source_url"), ("attribution", "attribution"),
                                   ("commercial_use", "commercial_use"),
                                   ("modification_allowed", "modification_allowed")):
                    if rights_review.get(key) is not None and rights_review.get(key) != "":
                        lines.append(f"  - {label}: {rights_review[key]}")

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


def list_exports(workspace_id: str, project_id: str, *, limit: int = 50) -> dict[str, Any]:
    """List persisted export manifests without trusting unverified output files."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise WorkspaceError("Batas riwayat export harus 1 sampai 200")
    root = _export_root(workspace_id, project_id)
    if not root.exists():
        return {"exports": [], "count": 0}
    rows: list[dict[str, Any]] = []
    for directory in root.iterdir():
        if directory.is_symlink() or not directory.is_dir() or not _ID_PATTERN.fullmatch(directory.name):
            continue
        manifest_path = directory / "manifest.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(manifest, dict):
            continue
        if manifest.get("workspace_id") != workspace_id or manifest.get("project_id") != project_id:
            continue
        if manifest.get("id") != directory.name or manifest.get("schema_version") != 1:
            continue
        files = manifest.get("files") if isinstance(manifest.get("files"), list) else []
        rows.append({
            "id": directory.name,
            "kind": manifest.get("kind", "unknown"),
            "created_at": manifest.get("created_at", ""),
            "content_id": manifest.get("content_id", ""),
            "content_status": manifest.get("content_status", ""),
            "file_count": len(files),
            "files": [
                {
                    "name": item.get("name", ""),
                    "size_bytes": item.get("size_bytes", 0),
                    "sha256": item.get("sha256", ""),
                    "mime_type": item.get("mime_type", ""),
                }
                for item in files if isinstance(item, dict)
            ],
            "qc": manifest.get("qc") if isinstance(manifest.get("qc"), dict) else {},
            "manifest_present": True,
            "verification_required": True,
        })
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return {"exports": rows[:limit], "count": len(rows)}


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
    if file_name not in {"content.md", "manifest.json", "archive.zip"} | _HANDOFF_FILES:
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


def _content_markdown(content: dict[str, Any], media: list[dict[str, Any]]) -> bytes:
    title = content.get("title", "").strip()
    body = content.get("body", "").strip()
    summary = content.get("summary", "").strip()
    variants = content.get("platform_variants", [])
    lines = [
        f"# {title or 'Content tanpa judul'}", "",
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
            heading = " / ".join(item for item in (variant.get("platform", ""), variant.get("format", "")) if item)
            lines.extend(["", f"### {heading or 'Variant'}"])
            if variant.get("body"):
                lines.extend(["", variant["body"]])
            if variant.get("caption"):
                lines.extend(["", "**Caption:**", "", variant["caption"]])
    if media:
        lines.extend(["", "## Media provenance"])
        for item in media:
            lines.extend([
                "", f"- {item['title'] or item['file_name']}",
                f"  - asset_id: `{item['id']}`",
                f"  - archive_path: `{item.get('archive_path', '')}`",
                f"  - sha256: `{item['sha256']}`",
                f"  - source_scope: `{item['source_scope']}`",
            ])
    return ("\n".join(lines).rstrip() + "\n").encode("utf-8")


def _zip_file(zf: zipfile.ZipFile, name: str, *, data: bytes | None = None, stream=None) -> None:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o600 << 16
    with zf.open(info, "w") as output:
        if data is not None:
            output.write(data)
            return
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            output.write(chunk)


def create_archive_export(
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
    media = []
    for asset_id in content.get("media_asset_ids", []):
        asset = get_asset(workspace_id, project_id, asset_id, verify_file=True)
        suffix = Path(str(asset.get("file_name", ""))).suffix.lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,12}", suffix):
            suffix = ".bin"
        media.append({
            "id": asset["id"],
            "title": asset.get("title", ""),
            "asset_type": asset.get("asset_type", ""),
            "file_name": asset.get("file_name", ""),
            "mime_type": asset.get("mime_type", "application/octet-stream"),
            "size_bytes": asset.get("size_bytes", 0),
            "sha256": asset.get("sha256", ""),
            "source_scope": asset.get("source_scope", "project"),
            "rights_state": asset.get("rights_state", "unknown"),
            "rights_review": asset.get("rights_review") if isinstance(asset.get("rights_review"), dict) else None,
            "rights_accepted": str(asset.get("rights_state", "unknown")) in {"verified", "approved", "public_domain"},
            "archive_path": f"media/{asset['id']}{suffix}",
        })

    root = _export_root(workspace_id, project_id, create=True)
    export_id = str(uuid.uuid4())
    directory = root / export_id
    if directory.exists():
        raise WorkspaceError("ID export sudah digunakan")
    directory.mkdir(mode=0o700)
    try:
        content_data = _content_markdown(content, media)
        content_sha = _atomic_write(directory, directory / "content.md", content_data)
        files = [{
            "name": "content.md", "mime_type": "text/markdown",
            "size_bytes": len(content_data), "sha256": content_sha,
        }]
        for item in media:
            files.append({
                "name": item["archive_path"], "mime_type": item["mime_type"],
                "size_bytes": item["size_bytes"], "sha256": item["sha256"],
                "asset_id": item["id"],
            })
        now = _now()
        archive_name = "archive.zip"
        base_manifest = {
            "schema_version": 1,
            "kind": "csnext_archive_export",
            "id": export_id,
            "workspace_id": workspace_id,
            "project_id": project_id,
            "content_id": content["id"],
            "content_status": content.get("status", ""),
            "created_at": now,
            "files": files,
            "media": media,
            "qc": {
                "content_approved": True,
                "title_present": bool(content.get("title", "").strip()),
                "copy_present": bool(content.get("body", "").strip() or content.get("summary", "").strip()),
                "media_checksums_verified": True,
                "media_file_count": len(media),
            },
            "delivery": {
                "mode": "local_export_archive",
                "user_approval_required": True,
                "remote_publish_performed": False,
            },
        }
        inner_manifest = (json.dumps(base_manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        archive_path = directory / archive_name
        temporary = directory / f".{archive_name}.tmp"
        digest = hashlib.sha256()
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            _zip_file(zf, "content.md", data=content_data)
            _zip_file(zf, "manifest.json", data=inner_manifest)
            for item in media:
                stream, _ = open_asset_stream(workspace_id, project_id, item["id"])
                with stream:
                    _zip_file(zf, item["archive_path"], stream=stream)
        with open(temporary, "rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        archive_size = temporary.stat().st_size
        archive_sha = digest.hexdigest()
        os.replace(temporary, archive_path)
        manifest = dict(base_manifest)
        manifest["archive"] = {
            "name": archive_name, "size_bytes": archive_size, "sha256": archive_sha,
        }
        manifest_data = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        _atomic_write(directory, directory / "manifest.json", manifest_data)
    except Exception:
        for child in directory.iterdir() if directory.exists() else []:
            try:
                child.unlink()
            except OSError:
                pass
        try:
            directory.rmdir()
        except OSError:
            pass
        raise
    return manifest


def verify_archive_export(workspace_id: str, project_id: str, export_id: str) -> dict[str, Any]:
    if not isinstance(export_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        export_id,
        re.I,
    ):
        raise WorkspaceError("ID export tidak valid")
    root = _export_root(workspace_id, project_id)
    directory = root / export_id.lower()
    if (
        directory.is_symlink()
        or not directory.is_dir()
        or directory.resolve(strict=True).parent != root
    ):
        raise WorkspaceError("Export tidak ditemukan atau tidak aman")
    manifest_path = directory / "manifest.json"
    archive_path = directory / "archive.zip"
    if manifest_path.is_symlink() or archive_path.is_symlink() or not manifest_path.is_file() or not archive_path.is_file():
        raise WorkspaceError("Manifest atau arsip export tidak ditemukan")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Export tidak dapat diverifikasi") from exc
    if not isinstance(manifest, dict) or manifest.get("kind") != "csnext_archive_export":
        raise WorkspaceError("Manifest arsip export tidak valid")
    if (
        manifest.get("workspace_id") != workspace_id
        or manifest.get("project_id") != project_id
        or manifest.get("id") != export_id.lower()
    ):
        raise WorkspaceError("Manifest export tidak cocok dengan Project")
    archive = manifest.get("archive")
    files = manifest.get("files")
    if not isinstance(archive, dict) or not isinstance(files, list) or not files:
        raise WorkspaceError("Manifest arsip export tidak lengkap")
    expected_archive_sha = archive.get("sha256")
    if not isinstance(expected_archive_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_archive_sha):
        raise WorkspaceError("Checksum arsip tidak valid")
    archive_bytes = archive_path.read_bytes()
    if hashlib.sha256(archive_bytes).hexdigest() != expected_archive_sha:
        raise WorkspaceError("Checksum arsip export tidak cocok")
    verified_files = []
    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            names = zf.namelist()
            if len(names) != len(set(names)):
                raise WorkspaceError("Arsip export memuat nama file duplikat")
            for item in files:
                if not isinstance(item, dict):
                    raise WorkspaceError("Entri manifest arsip tidak valid")
                name = item.get("name")
                expected = item.get("sha256")
                if name not in names or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
                    raise WorkspaceError("Entri manifest arsip tidak ditemukan di dalam arsip")
                actual = hashlib.sha256(zf.read(name)).hexdigest()
                if actual != expected:
                    raise WorkspaceError("Checksum file di dalam arsip tidak cocok")
                verified_files.append({
                    "name": name, "size_bytes": item.get("size_bytes", 0),
                    "sha256": actual, "verified": True,
                })
    except zipfile.BadZipFile as exc:
        raise WorkspaceError("Arsip export rusak") from exc
    media_count = 0
    for item in manifest.get("media", []):
        asset_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(asset_id, str):
            raise WorkspaceError("Referensi media arsip tidak valid")
        asset = get_asset(workspace_id, project_id, asset_id, verify_file=True)
        if asset.get("sha256") != item.get("sha256"):
            raise WorkspaceError("Checksum Media Asset berubah setelah ekspor")
        media_count += 1
    return {
        "kind": "csnext_archive_export_verification",
        "id": export_id.lower(),
        "workspace_id": workspace_id,
        "project_id": project_id,
        "verified": True,
        "archive": {
            "name": archive.get("name", "archive.zip"),
            "size_bytes": len(archive_bytes),
            "sha256": expected_archive_sha,
            "verified": True,
        },
        "files": verified_files,
        "media_checksum_count": media_count,
    }


def _handoff_markdown(handoff: dict[str, Any], media: list[dict[str, Any]]) -> bytes:
    copy = handoff.get("copy", {})
    lines = [
        f"# {handoff.get('content_title') or 'Publication handoff'}", "",
        f"Platform: {handoff.get('platform', '')}",
        f"Format: {handoff.get('format', '')}",
    ]
    account = handoff.get("account")
    if isinstance(account, dict):
        label = " ".join(part for part in (account.get("display_name", ""), account.get("handle", "")) if part)
        if label:
            lines.append(f"Account: {label}")
    lines.extend(["", "## Copy"])
    for key, label in (
        ("title", "Title"), ("caption", "Caption"), ("body", "Body"),
        ("hashtags", "Hashtags"), ("call_to_action", "Call to action"), ("alt_text", "Alt text"),
    ):
        value = str(copy.get(key) or "").strip()
        if value:
            lines.extend(["", f"**{label}:**", "", value])
    provenance = handoff.get("source_provenance") or {}
    if provenance.get("available"):
        lines.extend(["", "## Research and source provenance"])
        lines.append(f"Planning revision: {provenance.get('plan_revision', 'n/a')}")
        for claim in provenance.get("research_claims", []):
            lines.extend(["", f"- Claim: {claim.get('claim') or claim.get('research_id')}",
                          f"  - verdict: {claim.get('verdict', 'unverified')}",
                          f"  - verification_state: {claim.get('verification_state', 'assessment_only')}"])
            for evidence in claim.get("evidence", []):
                lines.append(f"  - evidence ({evidence.get('relation', 'context')}): {evidence.get('quote', '')}")
        for snapshot in provenance.get("reference_snapshots", []):
            source = snapshot.get("source") if isinstance(snapshot.get("source"), dict) else {}
            lines.append(f"- Source: {source.get('title') or snapshot.get('reference_id')} · {source.get('source_url', '')} · snapshot SHA-256: {snapshot.get('content_sha256', '')}")
        if provenance.get("unresolved_reference_ids"):
            lines.append("- Unresolved source IDs: " + ", ".join(provenance["unresolved_reference_ids"]))
    warnings = handoff.get("warnings", [])
    if warnings:
        lines.extend(["", "## Warnings"])
        for warning in warnings:
            lines.append(f"- {warning}")
    if media:
        lines.extend(["", "## Media"])
        for item in media:
            lines.extend([
                "",
                f"- {item['title'] or item['file_name']}",
                f"  - asset_id: `{item['id']}`",
                f"  - archive_path: `{item['archive_path']}`",
                f"  - sha256: `{item['sha256']}`",
                f"  - source_scope: `{item['source_scope']}`",
            ])
    lines.extend([
        "", "## Delivery", "",
        "Manual handoff only. The user uploads and posts. No upload or schedule was performed.",
    ])
    return ("\n".join(lines).rstrip() + "\n").encode("utf-8")



def _handoff_source_provenance(workspace_id: str, project_id: str) -> dict[str, Any]:
    """Freeze the plan-linked claim/evidence trail into a manual handoff package."""
    try:
        plan = get_plan(workspace_id, project_id)
    except WorkspaceError:
        return {"available": False, "reason": "planning_not_found", "reference_snapshots": [], "research_claims": []}

    scene_reference_ids: set[str] = set()
    research_ids: set[str] = set()
    for scene in plan.get("scenes", []):
        scene_reference_ids.update(value for value in scene.get("reference_ids", []) if isinstance(value, str))
        research_ids.update(value for value in scene.get("research_ids", []) if isinstance(value, str))

    claims = []
    snapshots: dict[str, dict[str, Any]] = {}
    for research_id in sorted(research_ids):
        try:
            item = get_research_item(workspace_id, project_id, research_id)
        except WorkspaceError:
            claims.append({"research_id": research_id, "available": False, "reason": "research_not_found"})
            continue
        item_snapshots = item.get("reference_snapshots", [])
        if isinstance(item_snapshots, list):
            for snapshot in item_snapshots:
                if isinstance(snapshot, dict) and isinstance(snapshot.get("reference_id"), str):
                    snapshots[snapshot["reference_id"]] = snapshot
        claims.append({
            "research_id": item.get("id", research_id),
            "claim": item.get("claim", ""),
            "assessment": item.get("assessment", ""),
            "verdict": item.get("verdict", "unverified"),
            "verification_state": item.get("verification_state", "assessment_only"),
            "limitations": item.get("limitations", ""),
            "reference_ids": item.get("reference_ids", []),
            "evidence": [
                {key: evidence[key] for key in ("id", "reference_id", "relation", "quote", "locator", "source_text_sha256", "created_at") if key in evidence}
                for evidence in item.get("evidence", []) if isinstance(evidence, dict)
            ],
            "human_review": item.get("human_review") if isinstance(item.get("human_review"), dict) else None,
        })

    unresolved = []
    for reference_id in sorted(scene_reference_ids):
        if reference_id in snapshots:
            continue
        try:
            snapshots[reference_id] = capture_reference_snapshot(
                workspace_id, reference_id, project_id=project_id,
            )
        except WorkspaceError:
            unresolved.append(reference_id)

    return {
        "available": True,
        "plan_id": plan.get("id"),
        "plan_revision": plan.get("revision", 1),
        "scene_reference_ids": sorted(scene_reference_ids),
        "research_claims": claims,
        "reference_snapshots": [snapshots[key] for key in sorted(snapshots)],
        "unresolved_reference_ids": unresolved,
        "notice": "Snapshot sumber dan kutipan membuktikan jejak provenance, bukan kebenaran mutlak klaim.",
    }

def create_handoff_export(
    workspace_id: str, project_id: str, content_id: str, *,
    platform: str, account_id: str | None = None, format: str = "",
) -> dict[str, Any]:
    if not isinstance(content_id, str) or not _ID_PATTERN.fullmatch(content_id):
        raise WorkspaceError("ID Content tidak valid")
    content = get_content(workspace_id, project_id, content_id)
    if content.get("status") != "approved":
        raise WorkspaceError("Content harus berstatus approved sebelum paket handoff dibuat")
    handoff = prepare_manual_publication(
        workspace_id, project_id, content_id,
        platform=platform, account_id=account_id, format=format,
    )
    media = []
    for item in handoff.get("media", []):
        asset = get_asset(workspace_id, project_id, item["id"], verify_file=True)
        if asset.get("sha256") != item.get("sha256"):
            raise WorkspaceError("Checksum Media Asset berubah saat menyiapkan paket handoff")
        suffix = Path(str(asset.get("file_name", ""))).suffix.lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,12}", suffix):
            suffix = ".bin"
        media.append({
            "id": asset["id"],
            "title": asset.get("title", ""),
            "asset_type": asset.get("asset_type", ""),
            "file_name": asset.get("file_name", ""),
            "mime_type": asset.get("mime_type", "application/octet-stream"),
            "size_bytes": asset.get("size_bytes", 0),
            "sha256": asset.get("sha256", ""),
            "source_scope": asset.get("source_scope", "project"),
            "rights_state": asset.get("rights_state", "unknown"),
            "rights_review": asset.get("rights_review") if isinstance(asset.get("rights_review"), dict) else None,
            "rights_accepted": bool(asset.get("rights_accepted", False)),
            "source_url": asset.get("source_url", ""),
            "source_provider": asset.get("source_provider", ""),
            "creator": asset.get("creator", ""),
            "attribution": asset.get("attribution", ""),
            "archive_path": f"media/{asset['id']}{suffix}",
        })

    root = _export_root(workspace_id, project_id, create=True)
    export_id = str(uuid.uuid4())
    directory = root / export_id
    if directory.exists():
        raise WorkspaceError("ID export sudah digunakan")
    directory.mkdir(mode=0o700)
    try:
        now = _now()
        handoff_payload = dict(handoff)
        handoff_payload["media"] = media
        source_provenance = _handoff_source_provenance(workspace_id, project_id)
        handoff_payload["source_provenance"] = source_provenance
        handoff_markdown = _handoff_markdown({**handoff, "source_provenance": source_provenance}, media)
        handoff_json = (
            json.dumps(handoff_payload, ensure_ascii=False, indent=2) + "\n"
        ).encode("utf-8")
        md_sha = _atomic_write(directory, directory / "handoff.md", handoff_markdown)
        json_sha = _atomic_write(directory, directory / "handoff.json", handoff_json)
        files = [
            {"name": "handoff.md", "mime_type": "text/markdown",
             "size_bytes": len(handoff_markdown), "sha256": md_sha},
            {"name": "handoff.json", "mime_type": "application/json",
             "size_bytes": len(handoff_json), "sha256": json_sha},
        ]
        for item in media:
            files.append({
                "name": item["archive_path"], "mime_type": item["mime_type"],
                "size_bytes": item["size_bytes"], "sha256": item["sha256"],
                "asset_id": item["id"],
            })
        archive_name = "handoff.zip"
        archive_path = directory / archive_name
        temporary = directory / f".{archive_name}.tmp"
        digest = hashlib.sha256()
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            _zip_file(zf, "handoff.md", data=handoff_markdown)
            _zip_file(zf, "handoff.json", data=handoff_json)
            for item in media:
                stream, _ = open_asset_stream(workspace_id, project_id, item["id"])
                with stream:
                    _zip_file(zf, item["archive_path"], stream=stream)
        with open(temporary, "rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        archive_size = temporary.stat().st_size
        archive_sha = digest.hexdigest()
        os.replace(temporary, archive_path)
        manifest = {
            "schema_version": 1,
            "kind": "csnext_publication_handoff_export",
            "id": export_id,
            "workspace_id": workspace_id,
            "project_id": project_id,
            "content_id": content["id"],
            "content_title": handoff.get("content_title", ""),
            "content_status": content.get("status", ""),
            "platform": handoff.get("platform", ""),
            "format": handoff.get("format", ""),
            "account": handoff.get("account"),
            "copy": handoff.get("copy", {}),
            "warnings": handoff.get("warnings", []),
            "created_at": now,
            "files": files,
            "media": media,
            "source_provenance": source_provenance,
            "archive": {
                "name": archive_name, "size_bytes": archive_size, "sha256": archive_sha,
            },
            "qc": {
                "content_approved": True,
                "media_checksums_verified": True,
                "media_file_count": len(media),
                "warnings_count": len(handoff.get("warnings", [])),
                "source_claim_count": len(source_provenance.get("research_claims", [])),
                "source_snapshot_count": len(source_provenance.get("reference_snapshots", [])),
                "source_provenance_available": source_provenance.get("available", False),
            },
            "delivery": {
                "mode": "manual_handoff_package",
                "user_approval_required": True,
                "upload_performed": False,
                "schedule_created": False,
                "media_files_included": True,
            },
        }
        manifest_data = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        _atomic_write(directory, directory / "manifest.json", manifest_data)
    except Exception:
        for child in directory.iterdir() if directory.exists() else []:
            try:
                child.unlink()
            except OSError:
                pass
        try:
            directory.rmdir()
        except OSError:
            pass
        raise
    return manifest


def verify_handoff_export(workspace_id: str, project_id: str, export_id: str) -> dict[str, Any]:
    if not isinstance(export_id, str) or not _ID_PATTERN.fullmatch(export_id):
        raise WorkspaceError("ID export tidak valid")
    root = _export_root(workspace_id, project_id)
    directory = root / export_id.lower()
    if (
        directory.is_symlink()
        or not directory.is_dir()
        or directory.resolve(strict=True).parent != root
    ):
        raise WorkspaceError("Export tidak ditemukan atau tidak aman")
    manifest_path = directory / "manifest.json"
    archive_path = directory / "handoff.zip"
    if (
        manifest_path.is_symlink() or archive_path.is_symlink()
        or not manifest_path.is_file() or not archive_path.is_file()
    ):
        raise WorkspaceError("Manifest atau paket handoff tidak ditemukan")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Paket handoff tidak dapat diverifikasi") from exc
    if not isinstance(manifest, dict) or manifest.get("kind") != "csnext_publication_handoff_export":
        raise WorkspaceError("Manifest paket handoff tidak valid")
    if (
        manifest.get("workspace_id") != workspace_id
        or manifest.get("project_id") != project_id
        or manifest.get("id") != export_id.lower()
    ):
        raise WorkspaceError("Manifest paket handoff tidak cocok dengan Project")
    archive = manifest.get("archive")
    files = manifest.get("files")
    if not isinstance(archive, dict) or not isinstance(files, list) or not files:
        raise WorkspaceError("Manifest paket handoff tidak lengkap")
    expected_archive_sha = archive.get("sha256")
    if not isinstance(expected_archive_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_archive_sha):
        raise WorkspaceError("Checksum paket handoff tidak valid")
    archive_bytes = archive_path.read_bytes()
    if hashlib.sha256(archive_bytes).hexdigest() != expected_archive_sha:
        raise WorkspaceError("Checksum paket handoff tidak cocok")
    verified_files = []
    embedded_handoff = None
    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            names = zf.namelist()
            if len(names) != len(set(names)):
                raise WorkspaceError("Paket handoff memuat nama file duplikat")
            for item in files:
                if not isinstance(item, dict):
                    raise WorkspaceError("Entri manifest handoff tidak valid")
                name = item.get("name")
                expected = item.get("sha256")
                if name not in names or not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
                    raise WorkspaceError("Entri manifest handoff tidak ditemukan di dalam paket")
                data = zf.read(name)
                actual = hashlib.sha256(data).hexdigest()
                if actual != expected:
                    raise WorkspaceError("Checksum file di dalam paket handoff tidak cocok")
                if name == "handoff.json":
                    try:
                        embedded_handoff = json.loads(data.decode("utf-8"))
                    except (UnicodeError, json.JSONDecodeError) as exc:
                        raise WorkspaceError("handoff.json di dalam paket tidak valid") from exc
                verified_files.append({
                    "name": name, "size_bytes": item.get("size_bytes", 0),
                    "sha256": actual, "verified": True,
                })
    except zipfile.BadZipFile as exc:
        raise WorkspaceError("Paket handoff rusak") from exc
    if not isinstance(embedded_handoff, dict) or embedded_handoff.get("kind") != "manual_publication_handoff":
        raise WorkspaceError("handoff.json di dalam paket tidak cocok")
    if (
        embedded_handoff.get("workspace_id") != workspace_id
        or embedded_handoff.get("project_id") != project_id
        or embedded_handoff.get("content_id") != manifest.get("content_id")
        or embedded_handoff.get("platform") != manifest.get("platform")
        or embedded_handoff.get("format") != manifest.get("format")
    ):
        raise WorkspaceError("Isi handoff.json tidak cocok dengan manifest")
    provenance = embedded_handoff.get("source_provenance")
    if provenance != manifest.get("source_provenance"):
        raise WorkspaceError("Source provenance handoff tidak cocok dengan manifest")
    if isinstance(provenance, dict):
        for snapshot in provenance.get("reference_snapshots", []):
            if not is_snapshot_valid(snapshot):
                raise WorkspaceError("Snapshot Referensi dalam handoff tidak valid")

    media_count = 0
    for item in manifest.get("media", []):
        asset_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(asset_id, str):
            raise WorkspaceError("Referensi media handoff tidak valid")
        asset = get_asset(workspace_id, project_id, asset_id, verify_file=True)
        if asset.get("sha256") != item.get("sha256"):
            raise WorkspaceError("Checksum Media Asset berubah setelah paket handoff dibuat")
        media_count += 1
    return {
        "kind": "csnext_publication_handoff_export_verification",
        "id": export_id.lower(),
        "workspace_id": workspace_id,
        "project_id": project_id,
        "content_id": manifest.get("content_id"),
        "platform": manifest.get("platform"),
        "format": manifest.get("format"),
        "verified": True,
        "warnings": manifest.get("warnings", []),
        "archive": {
            "name": archive.get("name", "handoff.zip"),
            "size_bytes": len(archive_bytes),
            "sha256": expected_archive_sha,
            "verified": True,
        },
        "files": verified_files,
        "media_checksum_count": media_count,
        "delivery": manifest.get("delivery", {}),
    }


def verify_text_export(workspace_id: str, project_id: str, export_id: str) -> dict[str, Any]:
    if not isinstance(export_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        export_id,
        re.I,
    ):
        raise WorkspaceError("ID export tidak valid")
    root = _export_root(workspace_id, project_id)
    directory = root / export_id.lower()
    if (
        directory.is_symlink()
        or not directory.is_dir()
        or directory.resolve(strict=True).parent != root
    ):
        raise WorkspaceError("Export tidak ditemukan atau tidak aman")
    manifest_path = directory / "manifest.json"
    content_path = directory / "content.md"
    if (
        manifest_path.is_symlink()
        or content_path.is_symlink()
        or not manifest_path.is_file()
        or not content_path.is_file()
    ):
        raise WorkspaceError("Manifest atau file export tidak ditemukan")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        content = content_path.read_bytes()
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Export tidak dapat diverifikasi") from exc
    if not isinstance(manifest, dict) or manifest.get("kind") != "csnext_text_export":
        raise WorkspaceError("Manifest export tidak valid")
    if (
        manifest.get("workspace_id") != workspace_id
        or manifest.get("project_id") != project_id
        or manifest.get("id") != export_id.lower()
    ):
        raise WorkspaceError("Manifest export tidak cocok dengan Project")
    files = manifest.get("files")
    if not isinstance(files, list):
        raise WorkspaceError("Daftar file manifest tidak valid")
    content_entry = next((item for item in files if item.get("name") == "content.md"), None)
    if not isinstance(content_entry, dict):
        raise WorkspaceError("Checksum content.md tidak ada dalam manifest")
    expected = content_entry.get("sha256")
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise WorkspaceError("Checksum content.md tidak valid")
    actual = hashlib.sha256(content).hexdigest()
    if actual != expected:
        raise WorkspaceError("Checksum content.md tidak cocok")

    media_results = []
    media_failed = []
    for item in manifest.get("media", []):
        asset_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(asset_id, str):
            media_failed.append({"reason": "invalid_asset_reference"})
            continue
        try:
            asset = get_asset(workspace_id, project_id, asset_id, verify_file=True)
            media_results.append({
                "id": asset_id,
                "sha256": asset.get("sha256", ""),
                "verified": True,
            })
        except WorkspaceError:
            media_failed.append({"id": asset_id, "verified": False})
    if media_failed:
        raise WorkspaceError("Satu atau lebih media export gagal pemeriksaan checksum")
    return {
        "kind": "csnext_text_export_verification",
        "id": export_id.lower(),
        "workspace_id": workspace_id,
        "project_id": project_id,
        "verified": True,
        "content": {
            "name": "content.md",
            "size_bytes": len(content),
            "sha256": actual,
            "verified": True,
        },
        "media": media_results,
        "media_checksum_count": len(media_results),
    }
