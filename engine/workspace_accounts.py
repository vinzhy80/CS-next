"""Workspace-owned social account registry with explicit Project links.

Only public account identity metadata is stored. Credentials, tokens, OAuth
sessions, posting and analytics integrations are intentionally out of scope.
"""
from __future__ import annotations
import json, os, re, tempfile, uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from engine.projects import _project_dir, get_project, list_projects
from engine.file_lock import serialized_update
from engine.workspaces import WorkspaceError, _workspace_dir, get_workspace, _now

KINDS = frozenset({"brand", "creator", "personal", "other"})
STATUSES = frozenset({"active", "paused", "archived"})

def _text(value: Any, field: str, limit: int, required: bool = False) -> str:
    if not isinstance(value, str): raise WorkspaceError(f"{field} harus berupa teks")
    value = value.strip()
    if required and not value: raise WorkspaceError(f"{field} wajib diisi")
    if len(value) > limit: raise WorkspaceError(f"{field} maksimal {limit} karakter")
    if any(ord(c) < 32 and c not in "\n\t" for c in value): raise WorkspaceError(f"{field} mengandung karakter kontrol")
    return value

def _url(value: Any) -> str:
    value = _text(value, "URL Profil", 2048)
    if not value: return ""
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password: raise ValueError
        parsed.port
    except ValueError as exc: raise WorkspaceError("URL Profil harus HTTP(S) valid tanpa kredensial") from exc
    return value

def _root(workspace_id: str, name: str, *, create: bool = False) -> Path:
    get_workspace(workspace_id); base = _workspace_dir(workspace_id); root = base / name
    if root.is_symlink(): raise WorkspaceError("Direktori Account tidak aman")
    if create: root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists(): return root
    if not root.is_dir() or root.resolve(strict=True).parent != base: raise WorkspaceError("Lokasi Account tidak aman")
    return root.resolve(strict=True)

def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as f: item = json.load(f)
    except FileNotFoundError as exc: raise WorkspaceError("Akun tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc: raise WorkspaceError("Data Akun rusak atau tidak dapat dibaca") from exc
    if not isinstance(item, dict) or item.get("schema_version") != 1: raise WorkspaceError("Versi data Akun tidak didukung")
    return item

def _write(root: Path, path: Path, item: dict[str, Any]) -> None:
    fd = None; tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix=".account-", suffix=".tmp", dir=root)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            fd = None; json.dump(item, f, ensure_ascii=False, indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path); tmp = None
    except OSError as exc: raise WorkspaceError("Gagal menyimpan Akun") from exc
    finally:
        if fd is not None: os.close(fd)
        if tmp is not None:
            try: os.unlink(tmp)
            except OSError: pass

def _id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value, re.I):
        raise WorkspaceError("ID Akun tidak valid")
    return value.lower()

def _account_path(workspace_id: str, account_id: str) -> Path:
    root = _root(workspace_id, "social_accounts"); path = root / f"{_id(account_id)}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != root: raise WorkspaceError("Akun tidak ditemukan atau tidak aman")
    return path

@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.social-accounts-update.lock')
def create_workspace_account(workspace_id: str, platform: str, display_name: str, *, handle: str = "", profile_url: str = "", account_kind: str = "brand", status: str = "active", notes: str = "") -> dict[str, Any]:
    if account_kind not in KINDS: raise WorkspaceError("Jenis akun tidak valid")
    if status not in STATUSES: raise WorkspaceError("Status akun tidak valid")
    root = _root(workspace_id, "social_accounts", create=True); now = _now()
    item = {"schema_version": 1, "id": str(uuid.uuid4()), "workspace_id": workspace_id,
        "platform": _text(platform, "Platform", 60, True), "display_name": _text(display_name, "Nama akun", 120, True),
        "handle": _text(handle, "Handle", 120), "profile_url": _url(profile_url), "account_kind": account_kind,
        "status": status, "notes": _text(notes, "Catatan akun", 2000), "created_at": now, "updated_at": now}
    _write(root, root / f"{item['id']}.json", item); return item

def get_workspace_account(workspace_id: str, account_id: str) -> dict[str, Any]:
    item = _read(_account_path(workspace_id, account_id))
    if item.get("workspace_id") != workspace_id or item.get("id") != account_id.lower(): raise WorkspaceError("Akun tidak cocok dengan Workspace")
    return item

def list_workspace_accounts(workspace_id: str, *, status: str | None = None, platform: str | None = None) -> list[dict[str, Any]]:
    root = _root(workspace_id, "social_accounts")
    if status is not None and status not in STATUSES: raise WorkspaceError("Status akun tidak valid")
    if not root.exists(): return []
    items = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file(): continue
        try:
            item = _read(path)
            if item.get("workspace_id") != workspace_id or item.get("id") != path.stem: continue
            if status is not None and item.get("status") != status: continue
            if platform is not None and item.get("platform", "").casefold() != platform.casefold(): continue
            items.append(item)
        except (OSError, WorkspaceError): continue
    return sorted(items, key=lambda x: x.get("updated_at", ""), reverse=True)

@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.social-accounts-update.lock')
def update_workspace_account(workspace_id: str, account_id: str, **changes: Any) -> dict[str, Any]:
    allowed = {"platform", "display_name", "handle", "profile_url", "account_kind", "status", "notes"}
    if not changes or set(changes) - allowed: raise WorkspaceError("Perubahan Akun tidak valid")
    path = _account_path(workspace_id, account_id); item = _read(path)
    if item.get("workspace_id") != workspace_id or item.get("id") != account_id.lower(): raise WorkspaceError("Akun tidak cocok dengan Workspace")
    if "platform" in changes:
        new_platform = _text(changes["platform"], "Platform", 60, True)
        if new_platform.casefold() != str(item.get("platform", "")).casefold():
            # Preserve the platform identity recorded by existing publication history.
            # Account platform changes remain possible before the account is used to publish.
            from engine.content import list_contents
            for project in list_projects(workspace_id):
                if not is_account_linked(workspace_id, project["id"], account_id):
                    continue
                for content in list_contents(workspace_id, project["id"]):
                    if any(
                        publication.get("account_id") == account_id.lower()
                        for publication in content.get("publications", [])
                    ):
                        raise WorkspaceError(
                            "Platform akun tidak dapat diubah karena masih tercatat pada riwayat publikasi"
                        )
    limits = {"platform": ("Platform",60,True), "display_name": ("Nama akun",120,True), "handle": ("Handle",120,False), "notes": ("Catatan akun",2000,False)}
    for key, (label, limit, required) in limits.items():
        if key in changes: item[key] = _text(changes[key], label, limit, required)
    if "profile_url" in changes: item["profile_url"] = _url(changes["profile_url"])
    if "account_kind" in changes:
        if changes["account_kind"] not in KINDS: raise WorkspaceError("Jenis akun tidak valid")
        item["account_kind"] = changes["account_kind"]
    if "status" in changes:
        if changes["status"] not in STATUSES: raise WorkspaceError("Status akun tidak valid")
        item["status"] = changes["status"]
    item["updated_at"] = _now(); _write(path.parent, path, item); return item

def _links_root(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id); base = _project_dir(workspace_id, project_id); root = base / "social_account_links"
    if root.is_symlink(): raise WorkspaceError("Direktori tautan Akun tidak aman")
    if create: root.mkdir(mode=0o700, exist_ok=True)
    if not root.exists(): return root
    if not root.is_dir() or root.resolve(strict=True).parent != base: raise WorkspaceError("Lokasi tautan Akun tidak aman")
    return root.resolve(strict=True)

@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.social-accounts-update.lock')
def link_account_to_project(workspace_id: str, project_id: str, account_id: str) -> dict[str, Any]:
    account = get_workspace_account(workspace_id, account_id); root = _links_root(workspace_id, project_id, create=True)
    path = root / f"{account_id.lower()}.json"
    if path.is_symlink(): raise WorkspaceError("Tautan Akun tidak aman")
    if path.exists():
        old = _read(path)
        if old.get("workspace_id") == workspace_id and old.get("project_id") == project_id and old.get("account_id") == account_id.lower():
            return {"account": account, "linked_at": old.get("linked_at", "")}
        raise WorkspaceError("Tautan Akun sudah ada dengan data tidak cocok")
    link = {"schema_version":1,"workspace_id":workspace_id,"project_id":project_id,"account_id":account_id.lower(),"linked_at":_now()}
    _write(root, path, link); return {"account":account,"linked_at":link["linked_at"]}

@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / '.social-accounts-update.lock')
def unlink_account_from_project(workspace_id: str, project_id: str, account_id: str) -> None:
    normalized_id = _id(account_id)
    from engine.content import list_contents
    for content in list_contents(workspace_id, project_id):
        if any(item.get("account_id") == normalized_id for item in content.get("publications", [])):
            raise WorkspaceError("Akun masih dipakai catatan publikasi; ubah atau lepaskan akun dari publikasi sebelum unlink")
    path = _links_root(workspace_id, project_id) / f"{normalized_id}.json"
    if path.is_symlink() or not path.is_file(): raise WorkspaceError("Akun tidak tertaut ke Project ini")
    path.unlink()

def is_account_linked(workspace_id: str, project_id: str, account_id: str) -> bool:
    root = _links_root(workspace_id, project_id)
    if not root.exists(): return False
    path = root / f"{_id(account_id)}.json"
    if path.is_symlink() or not path.is_file(): return False
    try: link = _read(path)
    except WorkspaceError: return False
    return link.get("workspace_id") == workspace_id and link.get("project_id") == project_id and link.get("account_id") == account_id.lower()

def list_project_account_links(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    root = _links_root(workspace_id, project_id)
    if not root.exists(): return []
    items = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file(): continue
        try:
            link = _read(path)
            if link.get("workspace_id") != workspace_id or link.get("project_id") != project_id or link.get("account_id") != path.stem: continue
            account = get_workspace_account(workspace_id, link["account_id"])
            items.append({"account":account,"linked_at":link.get("linked_at","")})
        except (OSError, WorkspaceError): continue
    return sorted(items, key=lambda x:x.get("linked_at",""), reverse=True)
