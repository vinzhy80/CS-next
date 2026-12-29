"""Workspace-owned reusable media library with explicit Project links.

New shared assets have one canonical Workspace owner. Project links are
metadata-only references; legacy Project-local assets remain supported.
"""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import stat
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.assets import ASSET_TYPES, MAX_ASSET_BYTES, _text
from engine.projects import _project_dir, get_project
from engine.workspaces import WorkspaceError, _workspace_dir, get_workspace, _now
from engine.file_lock import serialized_update

RIGHTS_STATES = frozenset({"verified", "partially_verified", "unknown", "restricted", "not_permitted"})
_RIGHTS_ACCEPTED = frozenset({"verified", "approved", "public_domain"})


def _library_root(workspace_id: str, *, create: bool = False) -> Path:
    get_workspace(workspace_id)
    workspace = _workspace_dir(workspace_id)
    root = workspace / "media_library"
    if root.is_symlink():
        raise WorkspaceError("Direktori Media Library tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != workspace:
        raise WorkspaceError("Lokasi Media Library tidak aman")
    return root.resolve(strict=True)


def _child(root: Path, name: str, *, create: bool = False) -> Path:
    path = root / name
    if path.is_symlink():
        raise WorkspaceError(f"Direktori Media Library {name} tidak aman")
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    if not path.exists() or not path.is_dir() or path.resolve(strict=True).parent != root:
        raise WorkspaceError(f"Direktori Media Library {name} tidak ditemukan atau tidak aman")
    return path.resolve(strict=True)


def _make_asset_thumbnail(source: Path, target: Path, asset_type: str) -> dict[str, Any] | None:
    """Create a bounded JPEG preview when the packaged FFmpeg runtime supports it."""
    if asset_type not in {"image", "video", "audio"}:
        return None
    binary = os.environ.get("CSNEXT_FFMPEG", "").strip() or "ffmpeg"
    command = [binary, "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    if asset_type == "video":
        command.extend(["-ss", "0.5"])
    command.extend(["-i", str(source)])
    if asset_type == "audio":
        command.extend(["-filter_complex", "showwavespic=s=640x160:colors=white", "-frames:v", "1"])
    else:
        command.extend(["-frames:v", "1", "-vf", "scale=480:480:force_original_aspect_ratio=decrease"])
    command.extend(["-q:v", "5", str(target)])
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=20)
        if not target.is_file() or target.is_symlink():
            return None
        size = target.stat().st_size
        if size <= 0 or size > 2 * 1024 * 1024:
            target.unlink(missing_ok=True)
            return None
        digest = hashlib.sha256()
        with target.open("rb") as stream:
            for chunk in iter(lambda: stream.read(128 * 1024), b""):
                digest.update(chunk)
        return {"thumbnail_path": f"files/{target.name}", "thumbnail_size_bytes": size, "thumbnail_sha256": digest.hexdigest(), "thumbnail_state": "available"}
    except (OSError, subprocess.SubprocessError):
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        return {"thumbnail_state": "unavailable"}


def _normalize_id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value, re.I
    ):
        raise WorkspaceError("ID Media Asset tidak valid")
    return value.lower()


def _validated_stored_path(record: dict[str, Any], asset_id: str) -> str:
    stored = record.get("stored_path", "")
    if not isinstance(stored, str) or not re.fullmatch(rf"files/{re.escape(asset_id)}\.[a-z0-9]{{1,12}}", stored):
        raise WorkspaceError("Path file Media Asset tidak cocok dengan ID metadata")
    size = record.get("size_bytes")
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0 or size > MAX_ASSET_BYTES:
        raise WorkspaceError("Ukuran file Media Asset pada metadata tidak valid")
    if not isinstance(record.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"]):
        raise WorkspaceError("Checksum Media Asset pada metadata tidak valid")
    return stored


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Media Asset Workspace tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Metadata Media Asset Workspace rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi metadata Media Asset Workspace tidak didukung")
    return record


def _write(root: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".workspace-asset-", suffix=".tmp", dir=root)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan Media Asset Workspace") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def get_workspace_asset(workspace_id: str, asset_id: str, *, verify_file: bool = False) -> dict[str, Any]:
    asset_id = _normalize_id(asset_id)
    root = _library_root(workspace_id)
    directory = _child(root, "assets")
    path = directory / f"{asset_id}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != directory:
        raise WorkspaceError("Media Asset Workspace tidak ditemukan atau tidak aman")
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("id") != asset_id:
        raise WorkspaceError("Media Asset tidak cocok dengan Workspace")
    if verify_file:
        files = _child(root, "files")
        stored = record.get("stored_path", "")
        if not isinstance(stored, str) or not re.fullmatch(r"files/[0-9a-f-]{36}\.[a-z0-9]{1,12}", stored):
            raise WorkspaceError("Path file Media Asset tidak valid")
        file_path = root / stored
        try:
            fd = os.open(file_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            metadata = os.fstat(fd)
            if not stat.S_ISREG(metadata.st_mode):
                raise WorkspaceError("File Media Asset harus berupa file reguler")
            if metadata.st_size != record.get("size_bytes"):
                raise WorkspaceError("Ukuran file Media Asset tidak cocok dengan metadata")
            digest = hashlib.sha256()
            with os.fdopen(fd, "rb") as stream:
                fd = None
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != record.get("sha256"):
                raise WorkspaceError("Checksum file Media Asset tidak cocok dengan metadata")
            if record.get("thumbnail_state") == "available":
                thumbnail_path = record.get("thumbnail_path", "")
                if thumbnail_path != f"files/{asset_id}.thumbnail.jpg":
                    raise WorkspaceError("Path thumbnail Media Asset tidak valid")
                thumb = root / thumbnail_path
                thumb_fd = os.open(thumb, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
                try:
                    thumb_meta = os.fstat(thumb_fd)
                    if not stat.S_ISREG(thumb_meta.st_mode) or thumb_meta.st_size != record.get("thumbnail_size_bytes"):
                        raise WorkspaceError("Ukuran thumbnail Media Asset tidak cocok")
                    thumb_digest = hashlib.sha256()
                    with os.fdopen(thumb_fd, "rb") as thumb_stream:
                        thumb_fd = None
                        for chunk in iter(lambda: thumb_stream.read(128 * 1024), b""):
                            thumb_digest.update(chunk)
                    if thumb_digest.hexdigest() != record.get("thumbnail_sha256"):
                        raise WorkspaceError("Checksum thumbnail Media Asset tidak cocok")
                finally:
                    if thumb_fd is not None:
                        os.close(thumb_fd)
        except FileNotFoundError as exc:
            raise WorkspaceError("File Media Asset hilang atau tidak aman") from exc
        except OSError as exc:
            raise WorkspaceError("File Media Asset tidak dapat diverifikasi") from exc
        finally:
            if "fd" in locals() and fd is not None:
                os.close(fd)
    return record


def open_workspace_asset_stream(
    workspace_id: str, asset_id: str, *, variant: str = "original",
):
    """Open an integrity-checked original or generated preview from the Workspace library."""
    if variant not in {"original", "thumbnail"}:
        raise WorkspaceError("Varian Media Asset tidak dikenal")
    record = get_workspace_asset(workspace_id, asset_id, verify_file=True)
    root = _library_root(workspace_id)
    files = _child(root, "files")
    if variant == "thumbnail":
        if record.get("thumbnail_state") != "available":
            raise WorkspaceError("Thumbnail belum tersedia untuk Media Asset ini")
        expected = f"{record['id']}.thumbnail.jpg"
        if record.get("thumbnail_path") != f"files/{expected}":
            raise WorkspaceError("Path thumbnail Media Asset tidak valid")
        filename = expected
        mime_type = "image/jpeg"
        size_bytes = record.get("thumbnail_size_bytes")
    else:
        _validated_stored_path(record, record["id"])
        filename = Path(record["stored_path"]).name
        mime_type = record.get("mime_type", "application/octet-stream")
        size_bytes = record.get("size_bytes")
    path = files / filename
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != files:
        raise WorkspaceError("File Media Asset tidak ditemukan atau tidak aman")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    metadata = os.fstat(fd)
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_size != size_bytes:
        os.close(fd)
        raise WorkspaceError("Ukuran file Media Asset tidak cocok dengan metadata")
    result = dict(record)
    result["download_mime_type"] = mime_type
    result["download_size_bytes"] = size_bytes
    result["download_file_name"] = filename
    return os.fdopen(fd, "rb"), result


def list_workspace_assets(workspace_id: str, *, asset_type: str | None = None) -> list[dict[str, Any]]:
    root = _library_root(workspace_id)
    if not root.exists():
        return []
    if asset_type is not None and (
        not isinstance(asset_type, str) or asset_type not in ASSET_TYPES
    ):
        raise WorkspaceError("Jenis Media Asset tidak dikenal")
    directory = _child(root, "assets")
    records = []
    for path in directory.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            item = _read(path)
            if item.get("workspace_id") == workspace_id and item.get("id") == path.stem:
                if asset_type is None or item.get("asset_type") == asset_type:
                    records.append(item)
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


def import_workspace_asset(
    workspace_id: str, source_path: str, title: str, *, asset_type: str,
    description: str = "", tags: list[str] | None = None,
    allowed_root: str | None = None,
) -> dict[str, Any]:
    if not isinstance(asset_type, str) or asset_type not in ASSET_TYPES:
        raise WorkspaceError("Jenis Media Asset tidak dikenal")
    clean_title = _text(title, "Nama Media Asset", 240, required=True)
    clean_description = _text(description, "Deskripsi Media Asset", 4000)
    clean_tags: list[str] = []
    if tags is not None:
        if not isinstance(tags, list) or len(tags) > 40:
            raise WorkspaceError("Tag harus berupa daftar maksimal 40 item")
        for tag in tags:
            clean = _text(tag, "Tag", 60, required=True)
            if clean.casefold() not in {item.casefold() for item in clean_tags}:
                clean_tags.append(clean)
    if not isinstance(source_path, str) or not source_path.strip():
        raise WorkspaceError("Path file sumber wajib diisi")
    source = Path(source_path).expanduser()
    source_fd = None
    try:
        if source.is_symlink() or not source.is_file():
            raise WorkspaceError("File sumber tidak ditemukan atau berupa symlink")
        source = source.resolve(strict=True)
        if allowed_root is not None:
            if not isinstance(allowed_root, str) or not allowed_root.strip():
                raise WorkspaceError("Direktori staging impor belum dikonfigurasi")
            staging = Path(allowed_root).expanduser()
            if staging.is_symlink() or not staging.is_dir():
                raise WorkspaceError("Direktori staging impor tidak aman atau tidak ditemukan")
            staging = staging.resolve(strict=True)
            try:
                source.relative_to(staging)
            except ValueError as exc:
                raise WorkspaceError("File sumber berada di luar direktori staging impor") from exc
        source_fd = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        source_metadata = os.fstat(source_fd)
        if not stat.S_ISREG(source_metadata.st_mode):
            raise WorkspaceError("File sumber harus berupa file reguler")
        size = source_metadata.st_size
    except WorkspaceError:
        if source_fd is not None:
            os.close(source_fd)
        raise
    except OSError as exc:
        if source_fd is not None:
            os.close(source_fd)
        raise WorkspaceError("File sumber tidak dapat diakses atau berubah selama pemeriksaan") from exc
    if size <= 0 or size > MAX_ASSET_BYTES:
        os.close(source_fd)
        raise WorkspaceError("Ukuran file harus lebih dari 0 dan maksimal 20 GiB")

    try:
        root = _library_root(workspace_id, create=True)
        assets = _child(root, "assets", create=True)
        files = _child(root, "files", create=True)
    except Exception:
        os.close(source_fd)
        raise
    asset_id = str(uuid.uuid4())
    suffix = source.suffix.lower()
    if not re.fullmatch(r"\.[a-z0-9]{1,12}", suffix):
        suffix = ".bin"
    stored_name = f"{asset_id}{suffix}"
    final_file = files / stored_name
    fd = None
    temporary = None
    digest = hashlib.sha256()
    copied = 0
    try:
        fd, temporary = tempfile.mkstemp(prefix=".import-", suffix=".tmp", dir=files)
        source_stream = os.fdopen(source_fd, "rb")
        source_fd = None
        with os.fdopen(fd, "wb") as output, source_stream as input_file:
            fd = None
            while True:
                chunk = input_file.read(1024 * 1024)
                if not chunk:
                    break
                copied += len(chunk)
                if copied > MAX_ASSET_BYTES:
                    raise WorkspaceError("File melebihi batas impor 20 GiB")
                digest.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        if copied != size:
            raise WorkspaceError("Ukuran file berubah selama proses impor")
        os.replace(temporary, final_file)
        temporary = None
    except WorkspaceError:
        raise
    except OSError as exc:
        raise WorkspaceError("Gagal mengimpor file ke Workspace Media Library") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if source_fd is not None:
            os.close(source_fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass

    thumbnail_file = files / f"{asset_id}.thumbnail.jpg"
    thumbnail_info = _make_asset_thumbnail(final_file, thumbnail_file, asset_type) or {"thumbnail_state": "not_applicable"}

    now = _now()
    record = {
        "schema_version": 1, "id": asset_id, "workspace_id": workspace_id,
        "title": clean_title, "asset_type": asset_type, "description": clean_description,
        "file_name": source.name, "stored_path": f"files/{stored_name}",
        "mime_type": mimetypes.guess_type(source.name)[0] or "application/octet-stream",
        "size_bytes": copied, "sha256": digest.hexdigest(), "tags": clean_tags,
        **thumbnail_info,
        "rights_state": "unknown", "rights_review": None,
        "created_at": now, "updated_at": now,
    }
    try:
        _write(assets, assets / f"{asset_id}.json", record)
    except Exception:
        try:
            final_file.unlink()
            thumbnail_file.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return record


@serialized_update(lambda args, kwargs: _library_root(args[0]) / '.rights-update.lock')
@serialized_update(lambda args, kwargs: _library_root(args[0]) / ".metadata-update.lock")
def update_workspace_asset_tags(workspace_id: str, asset_id: str, tags: list[str]) -> dict[str, Any]:
    """Replace the collection tags on one Workspace asset."""
    normalized = _normalize_id(asset_id)
    if not isinstance(tags, list) or len(tags) > 40:
        raise WorkspaceError("Tag koleksi harus berupa daftar maksimal 40 item")
    clean: list[str] = []
    for tag in tags:
        value = _text(tag, "Tag koleksi", 60, required=True)
        if value.casefold() not in {item.casefold() for item in clean}:
            clean.append(value)
    root = _library_root(workspace_id)
    directory = _child(root, "assets")
    path = directory / f"{normalized}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != directory:
        raise WorkspaceError("Media Asset Workspace tidak ditemukan atau tidak aman")
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("id") != normalized:
        raise WorkspaceError("Media Asset tidak cocok dengan Workspace")
    if record.get("tags", []) == clean:
        return record
    record["tags"] = clean
    record["updated_at"] = _now()
    _write(directory, path, record)
    return record


def review_workspace_asset_rights(
    workspace_id: str, asset_id: str, decision: Any, *,
    reviewer: Any, license: Any = "", license_url: Any = "",
    attribution: Any = "", source_url: Any = "",
    commercial_use: Any = None, modification_allowed: Any = None,
    territory: Any = "", evidence: Any = "", notes: Any = "",
) -> dict[str, Any]:
    """Record an explicit user rights review for one Workspace media asset.

    Discovery or import never clears rights. ``verified`` requires a licence
    label plus supporting evidence; every state is a user decision with
    reviewer and timestamp, and the source file is never modified.
    """
    if not isinstance(decision, str) or decision not in RIGHTS_STATES:
        raise WorkspaceError("Keputusan hak pakai tidak dikenal")
    clean_reviewer = _text(reviewer, "Reviewer", 160, required=True)
    clean_license = _text(license, "Lisensi", 120)
    clean_license_url = _text(license_url, "URL lisensi", 1000)
    clean_attribution = _text(attribution, "Atribusi", 600)
    clean_source_url = _text(source_url, "URL sumber", 1000)
    clean_territory = _text(territory, "Wilayah", 200)
    clean_evidence = _text(evidence, "Bukti review", 2000)
    clean_notes = _text(notes, "Catatan", 2000)
    for label, value in (("URL lisensi", clean_license_url), ("URL sumber", clean_source_url)):
        if value and not re.fullmatch(r"https?://[^\s]+", value):
            raise WorkspaceError(f"{label} harus berupa URL http(s)")
    for field_name, value in (("commercial_use", commercial_use), ("modification_allowed", modification_allowed)):
        if value is not None and not isinstance(value, bool):
            raise WorkspaceError(f"{field_name} harus boolean atau null")
    if decision == "verified" and (not clean_license or not clean_evidence):
        raise WorkspaceError("Status verified membutuhkan lisensi dan bukti")

    asset_id = _normalize_id(asset_id)
    root = _library_root(workspace_id)
    directory = _child(root, "assets")
    path = directory / f"{asset_id}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != directory:
        raise WorkspaceError("Media Asset Workspace tidak ditemukan atau tidak aman")
    record = get_workspace_asset(workspace_id, asset_id)
    now = _now()
    record = dict(record)
    record["rights_state"] = decision
    record["rights_review"] = {
        "decision": decision, "reviewer": clean_reviewer, "reviewed_at": now,
        "license": clean_license, "license_url": clean_license_url,
        "attribution": clean_attribution, "source_url": clean_source_url,
        "commercial_use": commercial_use, "modification_allowed": modification_allowed,
        "territory": clean_territory, "evidence": clean_evidence, "notes": clean_notes,
    }
    record["updated_at"] = now
    _write(directory, path, record)
    return record


def asset_rights_accepted(asset: dict[str, Any]) -> bool:
    """True only for explicit verified public-domain/approved rights states."""
    return str(asset.get("rights_state", "unknown")) in _RIGHTS_ACCEPTED


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.media-link-update.lock')
def link_asset_to_project(workspace_id: str, project_id: str, asset_id: str) -> dict[str, Any]:
    asset_id = _normalize_id(asset_id)
    get_project(workspace_id, project_id)
    asset = get_workspace_asset(workspace_id, asset_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "media_links"
    if root.is_symlink():
        raise WorkspaceError("Direktori tautan Media tidak aman")
    root.mkdir(mode=0o700, exist_ok=True)
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi tautan Media tidak aman")
    path = root.resolve(strict=True) / f"{asset_id}.json"
    if path.is_symlink():
        raise WorkspaceError("Tautan Media Asset tidak aman")
    link = {
        "schema_version": 1, "workspace_id": workspace_id,
        "project_id": project_id, "asset_id": asset_id, "linked_at": _now(),
    }
    _write(root.resolve(strict=True), path, link)
    return {"link": link, "asset": asset}


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / '.media-link-update.lock')
def unlink_asset_from_project(workspace_id: str, project_id: str, asset_id: str) -> None:
    asset_id = _normalize_id(asset_id)
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "media_links"
    if root.is_symlink():
        raise WorkspaceError("Direktori tautan Media tidak aman")
    path = root / f"{asset_id}.json"
    if path.is_symlink() or not path.is_file():
        raise WorkspaceError("Tautan Media Asset tidak ditemukan")
    from engine.content import list_contents
    for content in list_contents(workspace_id, project_id):
        if asset_id in content.get("media_asset_ids", []):
            raise WorkspaceError(
                "Media Asset masih dipakai Content; lepaskan dari Content sebelum unlink"
            )
    path.unlink()


def is_asset_linked(workspace_id: str, project_id: str, asset_id: str) -> bool:
    asset_id = _normalize_id(asset_id)
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "media_links"
    if root.is_symlink() or not root.exists():
        return False
    path = root / f"{asset_id}.json"
    if path.is_symlink() or not path.is_file():
        return False
    try:
        link = _read(path)
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    return (
        isinstance(link, dict) and link.get("schema_version") == 1
        and link.get("workspace_id") == workspace_id
        and link.get("project_id") == project_id and link.get("asset_id") == asset_id
    )


def list_project_asset_links(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "media_links"
    if root.is_symlink():
        raise WorkspaceError("Direktori tautan Media tidak aman")
    if not root.exists():
        return []
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi tautan Media tidak aman")
    records = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            link = _read(path)
            if (
                not isinstance(link, dict) or link.get("schema_version") != 1
                or link.get("workspace_id") != workspace_id
                or link.get("project_id") != project_id or link.get("asset_id") != path.stem
            ):
                continue
            records.append({"link": link, "asset": get_workspace_asset(workspace_id, path.stem)})
        except (OSError, WorkspaceError, UnicodeError, json.JSONDecodeError):
            continue
    return sorted(records, key=lambda item: item["link"].get("linked_at", ""), reverse=True)
