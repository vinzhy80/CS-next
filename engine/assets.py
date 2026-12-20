"""Project-scoped media asset registry and safe file import for CS-next."""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import shutil
import stat
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.projects import _project_dir, get_project
from engine.workspaces import WorkspaceError, _now

ASSET_TYPES = frozenset({"image", "video", "audio", "document", "subtitle", "project_file", "other"})
MAX_ASSET_BYTES = 20 * 1024 * 1024 * 1024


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


def _root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    root = project / "media"
    if root.is_symlink():
        raise WorkspaceError("Direktori Media tidak aman")
    if create:
        root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists():
        return root
    if not root.is_dir() or root.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi Media tidak aman")
    return root.resolve(strict=True)


def _asset_dir(root: Path, name: str, *, create: bool = False) -> Path:
    directory = root / name
    if directory.is_symlink():
        raise WorkspaceError(f"Direktori Media {name} tidak aman")
    if create:
        directory.mkdir(mode=0o700, exist_ok=True)
    if not directory.exists() or not directory.is_dir() or directory.resolve(strict=True).parent != root:
        raise WorkspaceError(f"Direktori Media {name} tidak ditemukan atau tidak aman")
    return directory.resolve(strict=True)


def _asset_path(workspace_id: str, project_id: str, asset_id: str) -> tuple[Path, Path]:
    if not isinstance(asset_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", asset_id, re.I
    ):
        raise WorkspaceError("ID Media Asset tidak valid")
    root = _root(workspace_id, project_id)
    directory = _asset_dir(root, "assets")
    path = directory / f"{asset_id.lower()}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != directory:
        raise WorkspaceError("Media Asset tidak ditemukan atau tidak aman")
    return root, path


def _validated_stored_path(record: dict[str, Any], asset_id: str) -> str:
    stored = record.get("stored_path", "")
    if not isinstance(stored, str) or not re.fullmatch(rf"files/{re.escape(asset_id)}\\.[a-z0-9]{{1,12}}", stored):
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
        raise WorkspaceError("Media Asset tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Metadata Media Asset rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi metadata Media Asset tidak didukung")
    return record


def _write(directory: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".asset-", suffix=".tmp", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan metadata Media Asset") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def import_asset(
    workspace_id: str, project_id: str, source_path: str, title: str, *,
    asset_type: str, description: str = "", tags: list[str] | None = None,
) -> dict[str, Any]:
    if not isinstance(asset_type, str) or asset_type not in ASSET_TYPES:
        raise WorkspaceError(f"Jenis Media Asset harus salah satu dari: {', '.join(sorted(ASSET_TYPES))}")
    clean_title = _text(title, "Nama Media Asset", 240, required=True)
    clean_description = _text(description, "Deskripsi Media Asset", 4_000)
    clean_tags = []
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
        root = _root(workspace_id, project_id, create=True)
        asset_dir = _asset_dir(root, "assets", create=True)
        files_dir = _asset_dir(root, "files", create=True)
    except Exception:
        os.close(source_fd)
        raise
    asset_id = str(uuid.uuid4())
    suffix = source.suffix.lower()
    if not re.fullmatch(r"\.[a-z0-9]{1,12}", suffix):
        suffix = ".bin"
    stored_name = f"{asset_id}{suffix}"
    final_file = files_dir / stored_name
    fd = None
    temporary = None
    digest = hashlib.sha256()
    copied = 0
    try:
        fd, temporary = tempfile.mkstemp(prefix=".import-", suffix=".tmp", dir=files_dir)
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
        raise WorkspaceError("Gagal mengimpor file ke Media Library") from exc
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

    now = _now()
    record = {
        "schema_version": 1, "id": asset_id,
        "workspace_id": workspace_id, "project_id": project_id,
        "title": clean_title,
        "asset_type": asset_type, "description": clean_description,
        "file_name": source.name, "stored_path": f"files/{stored_name}",
        "mime_type": mimetypes.guess_type(source.name)[0] or "application/octet-stream",
        "size_bytes": copied, "sha256": digest.hexdigest(), "tags": clean_tags,
        "created_at": now, "updated_at": now,
    }
    try:
        _write(asset_dir, asset_dir / f"{asset_id}.json", record)
    except Exception:
        try:
            final_file.unlink()
        except OSError:
            pass
        raise
    return record


def get_asset(workspace_id: str, project_id: str, asset_id: str, *, verify_file: bool = False) -> dict[str, Any]:
    try:
        root, path = _asset_path(workspace_id, project_id, asset_id)
    except WorkspaceError as legacy_error:
        from engine.workspace_assets import get_workspace_asset, is_asset_linked
        if not is_asset_linked(workspace_id, project_id, asset_id):
            raise legacy_error
        return {**get_workspace_asset(workspace_id, asset_id, verify_file=verify_file), "project_id": project_id, "source_scope": "workspace_library"}
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != asset_id.lower():
        raise WorkspaceError("Media Asset tidak cocok dengan Project")
    if verify_file:
        files_dir = _asset_dir(root, "files")
        stored = record.get("stored_path", "")
        if not isinstance(stored, str) or not re.fullmatch(r"files/[0-9a-f-]{36}\.[a-z0-9]{1,12}", stored):
            raise WorkspaceError("Path file Media Asset tidak valid")
        file_path = root / stored
        if file_path.is_symlink() or not file_path.is_file() or file_path.resolve(strict=True).parent != files_dir:
            raise WorkspaceError("File Media Asset hilang atau tidak aman")
        if file_path.stat().st_size != record.get("size_bytes"):
            raise WorkspaceError("Ukuran file Media Asset tidak cocok dengan metadata")
        digest = hashlib.sha256()
        try:
            file_fd = os.open(file_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            with os.fdopen(file_fd, "rb") as stream:
                metadata = os.fstat(stream.fileno())
                if not stat.S_ISREG(metadata.st_mode) or metadata.st_size != record.get("size_bytes"):
                    raise WorkspaceError("File Media Asset tidak cocok dengan metadata")
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
        except WorkspaceError:
            raise
        except OSError as exc:
            raise WorkspaceError("File Media Asset tidak dapat dibuka dengan aman") from exc
        if digest.hexdigest() != record.get("sha256"):
            raise WorkspaceError("Checksum file Media Asset tidak cocok dengan metadata")
    return record


def open_asset_stream(workspace_id: str, project_id: str, asset_id: str):
    """Open one validated asset file for streaming without exposing its path."""
    import stat

    record = get_asset(workspace_id, project_id, asset_id, verify_file=False)
    stored = record.get("stored_path", "")
    if not isinstance(stored, str) or not re.fullmatch(r"files/[0-9a-f-]{36}\.[a-z0-9]{1,12}", stored):
        raise WorkspaceError("Path file Media Asset tidak valid")
    if record.get("source_scope") == "workspace_library":
        from engine.workspace_assets import _child, _library_root
        root = _library_root(workspace_id)
        files_dir = _child(root, "files")
    else:
        root = _root(workspace_id, project_id)
        files_dir = _asset_dir(root, "files")
    path = root / stored
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != files_dir:
        raise WorkspaceError("File Media Asset hilang atau tidak aman")
    stream = None
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        stream = os.fdopen(fd, "rb")
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size != record.get("size_bytes"):
            stream.close()
            raise WorkspaceError("File Media Asset tidak cocok dengan metadata")
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        if digest.hexdigest() != record.get("sha256"):
            stream.close()
            raise WorkspaceError("Checksum file Media Asset tidak cocok dengan metadata")
        stream.seek(0)
        return stream, record
    except WorkspaceError:
        if stream is not None and not stream.closed:
            stream.close()
        raise
    except OSError as exc:
        if stream is not None and not stream.closed:
            stream.close()
        raise WorkspaceError("File Media Asset tidak dapat dibuka") from exc


def list_assets(workspace_id: str, project_id: str, *, asset_type: str | None = None) -> list[dict[str, Any]]:
    if asset_type is not None and (
        not isinstance(asset_type, str) or asset_type not in ASSET_TYPES
    ):
        raise WorkspaceError(f"Jenis Media Asset harus salah satu dari: {', '.join(sorted(ASSET_TYPES))}")
    root = _root(workspace_id, project_id)
    records = []
    if root.exists():
        legacy_directory = root / "assets"
        if legacy_directory.is_symlink():
            raise WorkspaceError("Direktori Media Asset tidak aman")
        directory = _asset_dir(root, "assets") if legacy_directory.exists() else None
        for path in directory.glob("*.json") if directory is not None else ():
            if path.is_symlink() or not path.is_file():
                continue
            try:
                record = _read(path)
                if record.get("workspace_id") == workspace_id and record.get("project_id") == project_id and record.get("id") == path.stem:
                    if asset_type is None or record.get("asset_type") == asset_type:
                        records.append(record)
            except (OSError, WorkspaceError):
                continue
    from engine.workspace_assets import list_project_asset_links
    for linked in list_project_asset_links(workspace_id, project_id):
        record = {**linked["asset"], "project_id": project_id, "source_scope": "workspace_library", "linked_at": linked.get("linked_at", "")}
        if asset_type is None or record.get("asset_type") == asset_type:
            if not any(item.get("id") == record["id"] for item in records):
                records.append(record)
    return sorted(records, key=lambda item: item.get("updated_at", item.get("created_at", "")), reverse=True)
