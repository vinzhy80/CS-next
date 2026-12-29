"""Conversation-first persistence for CS-next.

Conversations are independent of Workspace and legacy Project records. Optional
workspace_id provides reusable context; legacy_project_id preserves provenance
during migration without making Projects a prerequisite for new work.
"""
from __future__ import annotations

import json
import os
import re
import stat
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.file_lock import serialized_update
from engine.workspaces import WorkspaceError, _now, get_workspace

_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_ROLES = frozenset({"user", "assistant", "tool", "system", "event"})
_STATUSES = frozenset({"active", "archived"})
_MAX_MESSAGE_BYTES = 128 * 1024
_MAX_ATTACHMENT_COUNT = 20


def _root() -> Path:
    configured = os.environ.get("CSNEXT_CONVERSATIONS_DIR", "").strip()
    if configured:
        root = Path(configured).expanduser()
    else:
        data = os.environ.get("CSNEXT_DATA_DIR", "").strip()
        root = Path(data).expanduser() / "conversations" if data else Path.home() / ".cs-next" / "conversations"
    root = Path(os.path.abspath(os.path.normpath(str(root))))
    if root.parent.exists() and root.parent.is_symlink():
        raise WorkspaceError("Direktori induk Conversation tidak boleh berupa symlink")
    if root.exists() and root.is_symlink():
        raise WorkspaceError("Direktori Conversation tidak boleh berupa symlink")
    root.mkdir(parents=True, exist_ok=True)
    if not root.is_dir():
        raise WorkspaceError("Lokasi Conversation bukan direktori")
    return root.resolve()


def _uuid(value: Any, field: str, *, optional: bool = False) -> str | None:
    if optional and value in (None, ""):
        return None
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise WorkspaceError(f"{field} harus berupa UUID")
    return value.lower()


def _text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    clean = value.strip()
    if required and not clean:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(clean) > limit or any(ord(c) < 32 and c not in "\n\t\r" for c in clean):
        raise WorkspaceError(f"{field} tidak valid atau melebihi {limit} karakter")
    return clean


def _conversation_dir(conversation_id: Any) -> Path:
    identifier = _uuid(conversation_id, "ID Conversation")
    root = _root()
    candidate = root / identifier
    try:
        info = candidate.lstat()
    except FileNotFoundError as exc:
        raise WorkspaceError("Conversation tidak ditemukan") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise WorkspaceError("Lokasi Conversation tidak aman")
    resolved = candidate.resolve(strict=True)
    if resolved.parent != root:
        raise WorkspaceError("Conversation berada di luar direktori data")
    return resolved


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            value = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Data Conversation tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Conversation rusak atau tidak dapat dibaca") from exc
    if not isinstance(value, dict) or value.get("schema_version") != 1:
        raise WorkspaceError("Versi data Conversation tidak didukung")
    return value


def _write(directory: Path, path: Path, value: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".conversation-", suffix=".tmp", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        temporary = None
    except (OSError, TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Gagal menyimpan Conversation") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _message(value: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) - {"role", "content", "attachments", "metadata"}:
        raise WorkspaceError("Message memiliki field yang tidak didukung")
    role = value.get("role")
    if not isinstance(role, str) or role not in _ROLES:
        raise WorkspaceError("Role Message tidak valid")
    content = _text(value.get("content", ""), "Isi Message", 60_000, required=role in {"user", "assistant"})
    attachments = value.get("attachments", [])
    if not isinstance(attachments, list) or len(attachments) > _MAX_ATTACHMENT_COUNT:
        raise WorkspaceError("Attachments harus berupa daftar maksimal 20 item")
    clean_attachments = []
    total_attachment_bytes = 0
    for index, attachment in enumerate(attachments):
        if not isinstance(attachment, dict) or set(attachment) - {
            "name", "mime_type", "size_bytes", "sha256", "source_uri", "asset_id"
        }:
            raise WorkspaceError(f"Attachment ke-{index + 1} tidak valid")
        size = attachment.get("size_bytes", 0)
        if isinstance(size, bool) or not isinstance(size, int) or not 0 <= size <= 20 * 1024 * 1024 * 1024:
            raise WorkspaceError("Ukuran Attachment tidak valid")
        total_attachment_bytes += size
        if total_attachment_bytes > 512 * 1024 * 1024:
            raise WorkspaceError("Total Attachment per Message maksimal 512 MB")
        asset_id = _uuid(attachment.get("asset_id"), "Attachment asset_id", optional=True)
        digest = attachment.get("sha256", "")
        if digest != "" and (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest, re.I)):
            raise WorkspaceError("Checksum Attachment harus SHA-256")
        name = _text(attachment.get("name", ""), "Nama Attachment", 240, required=True)
        # Attachments store display names, never filesystem paths. Reject both
        # POSIX and Windows separators so metadata cannot become a path-traversal
        # primitive when a later importer materializes the file.
        if (
            name in {".", ".."}
            or "/" in name
            or "\\" in name
            or re.match(r"^[A-Za-z]:", name)
            or any(ord(char) < 32 for char in name)
        ):
            raise WorkspaceError("Nama Attachment tidak boleh berupa path")
        clean_attachments.append({
            "name": name,
            "mime_type": _text(attachment.get("mime_type", ""), "MIME Attachment", 160),
            "size_bytes": size,
            "sha256": digest.lower() if digest else "",
            "source_uri": _text(attachment.get("source_uri", ""), "Sumber Attachment", 2048),
            "asset_id": asset_id,
        })
    metadata = value.get("metadata", {})
    if not isinstance(metadata, dict):
        raise WorkspaceError("Metadata Message harus berupa objek")
    try:
        encoded = json.dumps(metadata, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Metadata Message harus JSON valid") from exc
    if len(encoded.encode("utf-8")) > 16_000:
        raise WorkspaceError("Metadata Message maksimal 16 KB")
    return {"role": role, "content": content, "attachments": clean_attachments, "metadata": metadata}


@serialized_update(lambda args, kwargs: _root() / ".conversation-create.lock")
def create_conversation(
    title: str = "", *, workspace_id: str | None = None,
    legacy_project_id: str | None = None,
) -> dict[str, Any]:
    """Create a thread without requiring a Workspace or Project."""
    clean_title = _text(title, "Judul Conversation", 160)
    ws_id = _uuid(workspace_id, "Workspace ID", optional=True)
    if ws_id:
        get_workspace(ws_id)
    legacy_id = _uuid(legacy_project_id, "Legacy Project ID", optional=True)
    root = _root()
    identifier = str(uuid.uuid4())
    directory = root / identifier
    directory.mkdir(mode=0o700)
    now = _now()
    record = {
        "schema_version": 1, "id": identifier,
        "title": clean_title or "Percakapan baru",
        "status": "active", "workspace_id": ws_id,
        "legacy_project_id": legacy_id,
        "messages": [], "created_at": now, "updated_at": now,
    }
    try:
        _write(directory, directory / "conversation.json", record)
    except Exception:
        try:
            directory.rmdir()
        except OSError:
            pass
        raise
    return record


def get_conversation(conversation_id: str) -> dict[str, Any]:
    directory = _conversation_dir(conversation_id)
    return _read(directory / "conversation.json")


def list_conversations(*, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    if status is not None and status not in _STATUSES:
        raise WorkspaceError("Status Conversation tidak valid")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise WorkspaceError("Limit Conversation harus 1–200")
    root = _root()
    records = []
    for child in root.iterdir():
        if child.is_symlink() or not child.is_dir():
            continue
        try:
            if child.resolve(strict=True).parent != root:
                continue
            record = _read(child / "conversation.json")
            if record.get("id") != child.name or (status and record.get("status") != status):
                continue
            # List previews omit message bodies and attachment metadata.
            messages = record.get("messages", [])
            preview = messages[-1] if messages else None
            records.append({
                key: record.get(key) for key in (
                    "id", "title", "status", "workspace_id", "legacy_project_id",
                    "created_at", "updated_at",
                )
            } | {
                "message_count": len(messages),
                "last_message": ({
                    "role": preview.get("role"),
                    "content": preview.get("content", "")[:240],
                    "created_at": preview.get("created_at"),
                } if isinstance(preview, dict) else None),
            })
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)[:limit]


@serialized_update(lambda args, kwargs: _conversation_dir(args[0]) / ".conversation-update.lock")
def append_message(conversation_id: str, message: dict[str, Any]) -> dict[str, Any]:
    directory = _conversation_dir(conversation_id)
    record = _read(directory / "conversation.json")
    if record.get("status") != "active":
        raise WorkspaceError("Conversation yang diarsipkan tidak dapat menerima Message")
    clean = _message(message)
    try:
        encoded = json.dumps(clean, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Message harus JSON valid") from exc
    if len(encoded.encode("utf-8")) > _MAX_MESSAGE_BYTES:
        raise WorkspaceError("Message melebihi batas 128 KB")
    saved = {"id": str(uuid.uuid4()), **clean, "created_at": _now()}
    record["messages"].append(saved)
    if len(record["messages"]) > 10_000:
        raise WorkspaceError("Conversation mencapai batas 10.000 Message")
    if record["title"] == "Percakapan baru" and saved["role"] == "user":
        record["title"] = saved["content"][:72].strip() or "Percakapan baru"
    record["updated_at"] = _now()
    _write(directory, directory / "conversation.json", record)
    return saved


@serialized_update(lambda args, kwargs: _conversation_dir(args[0]) / ".conversation-update.lock")
def update_conversation(conversation_id: str, *, title: str | None = None, status: str | None = None) -> dict[str, Any]:
    directory = _conversation_dir(conversation_id)
    record = _read(directory / "conversation.json")
    if title is not None:
        record["title"] = _text(title, "Judul Conversation", 160, required=True)
    if status is not None:
        if status not in _STATUSES:
            raise WorkspaceError("Status Conversation tidak valid")
        record["status"] = status
    record["updated_at"] = _now()
    _write(directory, directory / "conversation.json", record)
    return record
