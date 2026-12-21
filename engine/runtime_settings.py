"""Workspace-scoped provider/model settings for Cybara agent inference.

Only the chosen provider, model, tier, and explicit user confirmation flags
are stored. Provider API keys are never accepted or persisted here; the app
and the Cybara gateway own credentials. A paid model requires explicit
``paid_use_approved=True`` consent. There is no automatic provider or model
fallback.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.file_lock import serialized_update
from engine.workspaces import WorkspaceError, _now, _workspace_dir, get_workspace

PROVIDERS = frozenset({"groq", "openrouter", "google", "z.ai", "kilo"})
TIERS = frozenset({"free", "paid"})
SETTINGS_FILE = "runtime-settings.json"
_MODEL_PATTERN = re.compile(r"[A-Za-z0-9._:/@+-]{1,200}")
_ZAI_FREE_MODEL = re.compile(r"glm-[0-9]+(?:\.[0-9]+)?v?-flash", re.I)
_ID_PATTERN = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_LOCK_NAME = ".runtime-settings-update.lock"


def _text(value: Any, field: str, limit: int, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    value = value.strip()
    if required and not value:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(value) > limit:
        raise WorkspaceError(f"{field} maksimal {limit} karakter")
    if any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise WorkspaceError(f"{field} mengandung karakter kontrol")
    return value


def _flag(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise WorkspaceError(f"{field} harus berupa boolean")
    return value


def _settings_path(workspace_id: str) -> Path:
    get_workspace(workspace_id)
    base = _workspace_dir(workspace_id)
    path = base / SETTINGS_FILE
    if path.is_symlink():
        raise WorkspaceError("File pengaturan runtime tidak aman")
    return path


def _normalize(values: dict[str, Any]) -> dict[str, Any]:
    provider = values["provider"]
    if not isinstance(provider, str) or provider not in PROVIDERS:
        raise WorkspaceError("Provider harus groq, openrouter, google, z.ai, atau kilo")
    model = values["model"]
    if not isinstance(model, str) or not _MODEL_PATTERN.fullmatch(model):
        raise WorkspaceError("ID model tidak valid")
    tier = values["tier"]
    if not isinstance(tier, str) or tier not in TIERS:
        raise WorkspaceError("Tier model harus free atau paid")
    free_confirmed = _flag(values["free_tier_confirmed"], "free_tier_confirmed")
    paid_approved = _flag(values["paid_use_approved"], "paid_use_approved")
    if tier == "free":
        if provider == "openrouter" and not model.endswith(":free"):
            raise WorkspaceError("Model OpenRouter gratis harus berakhiran :free")
        if provider == "kilo" and not (model.endswith(":free") or model.endswith("/free")):
            raise WorkspaceError("Model Kilo gratis harus berakhiran :free atau /free (misalnya kilo-auto/free)")
        if provider == "z.ai" and not _ZAI_FREE_MODEL.fullmatch(model):
            raise WorkspaceError("Model Z.AI gratis harus model GLM Flash (misalnya glm-4.7-flash)")
        if not free_confirmed:
            raise WorkspaceError("Konfirmasi free_tier_confirmed diperlukan sebelum memakai kuota gratis")
        if paid_approved:
            raise WorkspaceError("Model gratis tidak boleh ditandai paid_use_approved")
    else:
        if not paid_approved:
            raise WorkspaceError("Model berbayar memerlukan persetujuan paid_use_approved")
        if free_confirmed:
            raise WorkspaceError("Model berbayar tidak boleh ditandai free_tier_confirmed")
    return {
        "provider": provider,
        "model": model,
        "tier": tier,
        "label": _text(values.get("label", ""), "Label", 120),
        "notes": _text(values.get("notes", ""), "Catatan", 1000),
        "free_tier_confirmed": free_confirmed,
        "paid_use_approved": paid_approved,
    }


def _read(workspace_id: str) -> dict[str, Any]:
    path = _settings_path(workspace_id)
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            data = json.load(stream)
    except FileNotFoundError:
        return {"schema_version": 1, "workspace_id": workspace_id, "settings": []}
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data pengaturan runtime rusak atau tidak dapat dibaca") from exc
    if (
        not isinstance(data, dict)
        or data.get("schema_version") != 1
        or data.get("workspace_id") != workspace_id
        or not isinstance(data.get("settings"), list)
    ):
        raise WorkspaceError("Versi data pengaturan runtime tidak didukung")
    return data


def _write(workspace_id: str, data: dict[str, Any]) -> None:
    path = _settings_path(workspace_id)
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".runtime-settings-", suffix=".tmp", dir=path.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        temporary = None
    except (OSError, TypeError, ValueError) as exc:
        raise WorkspaceError("Gagal menyimpan pengaturan runtime") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _setting_id(value: Any) -> str:
    if not isinstance(value, str) or not _ID_PATTERN.fullmatch(value):
        raise WorkspaceError("ID pengaturan runtime tidak valid")
    return value.lower()


def _find(data: dict[str, Any], setting_id: str) -> dict[str, Any]:
    for item in data["settings"]:
        if isinstance(item, dict) and item.get("id") == setting_id:
            return item
    raise WorkspaceError("Pengaturan runtime tidak ditemukan")


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / _LOCK_NAME)
def create_runtime_setting(
    workspace_id: str, provider: str, model: str, *,
    label: str = "", tier: str = "free",
    free_tier_confirmed: bool = False, paid_use_approved: bool = False,
    notes: str = "",
) -> dict[str, Any]:
    clean = _normalize({
        "provider": provider, "model": model, "tier": tier, "label": label,
        "notes": notes, "free_tier_confirmed": free_tier_confirmed,
        "paid_use_approved": paid_use_approved,
    })
    data = _read(workspace_id)
    now = _now()
    record = {
        "schema_version": 1,
        "id": str(uuid.uuid4()),
        "workspace_id": workspace_id,
        "provider": clean["provider"],
        "model": clean["model"],
        "tier": clean["tier"],
        "label": clean["label"] or clean["provider"],
        "notes": clean["notes"],
        "free_tier_confirmed": clean["free_tier_confirmed"],
        "paid_use_approved": clean["paid_use_approved"],
        "selected": False,
        "created_at": now,
        "updated_at": now,
    }
    data["settings"].append(record)
    _write(workspace_id, data)
    return record


def get_runtime_setting(workspace_id: str, setting_id: str) -> dict[str, Any]:
    return _find(_read(workspace_id), _setting_id(setting_id))


def list_runtime_settings(workspace_id: str) -> list[dict[str, Any]]:
    data = _read(workspace_id)
    return sorted(
        (item for item in data["settings"] if isinstance(item, dict)),
        key=lambda item: item.get("created_at", ""),
    )


def get_selected_runtime_setting(workspace_id: str) -> dict[str, Any] | None:
    for item in list_runtime_settings(workspace_id):
        if item.get("selected") is True:
            return item
    return None


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / _LOCK_NAME)
def update_runtime_setting(workspace_id: str, setting_id: str, **changes: Any) -> dict[str, Any]:
    allowed = {
        "provider", "model", "tier", "label", "notes",
        "free_tier_confirmed", "paid_use_approved",
    }
    if not changes or set(changes) - allowed:
        raise WorkspaceError("Perubahan pengaturan runtime tidak valid")
    data = _read(workspace_id)
    record = _find(data, _setting_id(setting_id))
    merged = {
        "provider": changes.get("provider", record.get("provider")),
        "model": changes.get("model", record.get("model")),
        "tier": changes.get("tier", record.get("tier")),
        "label": changes.get("label", record.get("label", "")),
        "notes": changes.get("notes", record.get("notes", "")),
        "free_tier_confirmed": changes.get("free_tier_confirmed", record.get("free_tier_confirmed", False)),
        "paid_use_approved": changes.get("paid_use_approved", record.get("paid_use_approved", False)),
    }
    clean = _normalize(merged)
    record.update(clean)
    record["label"] = clean["label"] or clean["provider"]
    record["updated_at"] = _now()
    _write(workspace_id, data)
    return record


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / _LOCK_NAME)
def select_runtime_setting(workspace_id: str, setting_id: str) -> dict[str, Any]:
    data = _read(workspace_id)
    target = _find(data, _setting_id(setting_id))
    now = _now()
    for item in data["settings"]:
        if not isinstance(item, dict):
            continue
        item["selected"] = item.get("id") == target["id"]
        if item["selected"]:
            item["updated_at"] = now
    _write(workspace_id, data)
    return target


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / _LOCK_NAME)
def delete_runtime_setting(workspace_id: str, setting_id: str) -> dict[str, Any]:
    data = _read(workspace_id)
    target_id = _setting_id(setting_id)
    target = _find(data, target_id)
    was_selected = target.get("selected") is True
    data["settings"] = [item for item in data["settings"] if not (isinstance(item, dict) and item.get("id") == target_id)]
    _write(workspace_id, data)
    return {"deleted": True, "id": target_id, "selection_cleared": was_selected}
