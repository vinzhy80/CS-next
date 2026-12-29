"""Safe durable file ingestion for Conversation attachments."""
from __future__ import annotations

import hashlib
import hmac
import mimetypes
import os
import re
import shutil
import stat
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.conversations import _conversation_dir, get_conversation
from engine.workspaces import WorkspaceError, _now

MAX_ATTACHMENT_BYTES = 512 * 1024 * 1024
_ALLOWED_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".jsonl", ".xml", ".html",
    ".pdf", ".docx", ".rtf", ".srt", ".vtt", ".png", ".jpg", ".jpeg", ".webp",
    ".gif", ".mp4", ".mov", ".mkv", ".webm", ".mp3", ".wav", ".m4a", ".aac",
    ".ogg", ".flac", ".zip",
}


def _attachment_dir(conversation_id: str, *, create: bool = False) -> Path:
    base = _conversation_dir(conversation_id)
    folder = base / "attachments"
    if folder.is_symlink():
        raise WorkspaceError("Direktori Attachment tidak aman")
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    if not folder.exists():
        return folder
    if not folder.is_dir() or folder.resolve(strict=True).parent != base:
        raise WorkspaceError("Direktori Attachment tidak aman")
    return folder.resolve(strict=True)


def _display_name(value: Any) -> str:
    if not isinstance(value, str):
        raise WorkspaceError("Nama file Attachment tidak valid")
    name = value.replace("\\", "/").split("/")[-1].strip()
    if not name or name in {".", ".."} or len(name) > 240 or any(ord(ch) < 32 for ch in name):
        raise WorkspaceError("Nama file Attachment tidak valid")
    return name


def import_conversation_attachment(
    conversation_id: str, filename: str, mime_type: str, source_path: str,
) -> dict[str, Any]:
    conversation = get_conversation(conversation_id)
    if conversation.get("status") != "active":
        raise WorkspaceError("Conversation yang diarsipkan tidak dapat menerima Attachment")
    name = _display_name(filename)
    extension = Path(name).suffix.lower()
    if not isinstance(mime_type, str) or len(mime_type) > 160 or any(ord(ch) < 32 for ch in mime_type):
        raise WorkspaceError("MIME type Attachment tidak valid")
    if extension not in _ALLOWED_EXTENSIONS:
        extension = mimetypes.guess_extension(mime_type.strip().lower()) or ""
    if extension not in _ALLOWED_EXTENSIONS:
        raise WorkspaceError("Jenis file belum didukung untuk Attachment Conversation")
    source = Path(source_path)
    try:
        info = source.lstat()
    except OSError:
        raise WorkspaceError("File upload sementara tidak ditemukan") from None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise WorkspaceError("Sumber Attachment harus berupa file reguler")
    if info.st_size < 1 or info.st_size > MAX_ATTACHMENT_BYTES:
        raise WorkspaceError("Ukuran Attachment harus 1 byte sampai 512 MB")

    folder = _attachment_dir(conversation_id, create=True)
    asset_id = str(uuid.uuid4())
    stored_extension = extension if re.fullmatch(r"\.[a-z0-9]{1,12}", extension) else ".bin"
    target = folder / f"{asset_id}{stored_extension}"
    temporary = None
    digest = hashlib.sha256()
    total = 0
    try:
        fd, temporary = tempfile.mkstemp(prefix=".attachment-", suffix=".tmp", dir=folder)
        with os.fdopen(fd, "wb") as output, source.open("rb") as incoming:
            while True:
                chunk = incoming.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_ATTACHMENT_BYTES:
                    raise WorkspaceError("Attachment melebihi batas 512 MB")
                digest.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        if total != info.st_size:
            raise WorkspaceError("Ukuran file berubah selama proses upload")
        os.replace(temporary, target)
        temporary = None
    except WorkspaceError:
        raise
    except OSError:
        raise WorkspaceError("Gagal menyimpan Attachment Conversation") from None
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except OSError:
                pass

    guessed = mimetypes.guess_type(name)[0]
    clean_mime = mime_type.strip().lower() or guessed or "application/octet-stream"
    return {
        "asset_id": asset_id,
        "name": name,
        "mime_type": clean_mime[:160],
        "size_bytes": total,
        "sha256": digest.hexdigest(),
        "source_uri": f"conversation://{conversation_id}/attachments/{asset_id}",
    }


def read_attachment_text(conversation_id: str, attachment: dict[str, Any], *, max_chars: int = 12_000) -> str:
    """Extract bounded plain text from safe text formats and DOCX; other media stays metadata-only."""
    if not isinstance(attachment, dict) or not isinstance(attachment.get("asset_id"), str):
        return ""
    asset_id = attachment["asset_id"]
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", asset_id, re.I):
        raise WorkspaceError("ID Attachment tidak valid")
    folder = _attachment_dir(conversation_id)
    matches = list(folder.glob(f"{asset_id.lower()}.*"))
    if len(matches) != 1:
        raise WorkspaceError("File Attachment tidak ditemukan")
    path = matches[0]
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != folder:
        raise WorkspaceError("Lokasi file Attachment tidak aman")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    expected = attachment.get("sha256", "")
    if expected and not hmac.compare_digest(digest.hexdigest(), str(expected).lower()):
        raise WorkspaceError("Checksum Attachment tidak cocok dengan file tersimpan")
    if path.stat().st_size != attachment.get("size_bytes"):
        raise WorkspaceError("Ukuran Attachment tidak cocok dengan metadata")
    extension = path.suffix.lower()
    if extension in {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".jsonl", ".xml", ".html", ".srt", ".vtt", ".rtf"}:
        with path.open("rb") as stream:
            raw = stream.read(2 * 1024 * 1024)
        return raw.decode("utf-8-sig", errors="replace")[:max_chars]
    if extension == ".docx":
        import zipfile
        import xml.etree.ElementTree as ET
        try:
            with zipfile.ZipFile(path) as archive:
                info = archive.getinfo("word/document.xml")
                if info.file_size > 4 * 1024 * 1024:
                    return ""
                root = ET.fromstring(archive.read("word/document.xml"))
            texts = [node.text or "" for node in root.iter() if node.tag.endswith("}t")]
            return "\n".join(texts)[:max_chars]
        except (OSError, KeyError, ValueError, zipfile.BadZipFile, ET.ParseError):
            raise WorkspaceError("Dokumen DOCX tidak dapat dibaca") from None
    return ""
