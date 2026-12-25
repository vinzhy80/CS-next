"""Workspace-owned performance snapshots for registered social accounts.

Snapshots preserve explicitly supplied raw metrics and provenance. This module
does not scrape platforms, infer missing values, or claim that manual imports
are platform-verified.
"""
from __future__ import annotations

import math
import re
import uuid
from datetime import date, datetime, timezone
from typing import Any

from engine.file_lock import serialized_update
from engine.content import get_content
from engine.workspace_accounts import (
    _id,
    _read,
    _root,
    _write,
    get_workspace_account,
    is_account_linked,
)
from engine.workspaces import WorkspaceError, _workspace_dir, _now

COUNT_FIELDS = frozenset({
    "views", "reach", "impressions", "likes", "comments", "shares", "saves",
    "followers_gained", "followers_lost", "posts_published",
})
DURATION_FIELDS = frozenset({"watch_time_seconds", "avg_view_duration_seconds"})
METRIC_FIELDS = COUNT_FIELDS | DURATION_FIELDS
MAX_METRIC = 10**12


def _period(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) > 40:
        raise WorkspaceError(f"{field} harus berupa tanggal ISO-8601")
    raw = value.strip()
    try:
        parsed = date.fromisoformat(raw) if len(raw) == 10 else datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise WorkspaceError(f"{field} harus berupa tanggal ISO-8601 yang valid") from exc
    if isinstance(parsed, datetime):
        if parsed.tzinfo is None:
            raise WorkspaceError(f"{field} harus menyertakan zona waktu")
        return parsed.astimezone(timezone.utc).isoformat()
    return parsed.isoformat()


def _metrics(value: Any) -> dict[str, int | float]:
    if not isinstance(value, dict) or not value:
        raise WorkspaceError("metrics harus berisi setidaknya satu metrik")
    unknown = set(value) - METRIC_FIELDS
    if unknown:
        raise WorkspaceError(f"Metrik tidak dikenal: {', '.join(sorted(unknown))}")
    result: dict[str, int | float] = {}
    for key, raw in value.items():
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise WorkspaceError(f"Metrik {key} harus berupa angka")
        try:
            number = float(raw)
        except (OverflowError, ValueError) as exc:
            raise WorkspaceError(f"Metrik {key} berada di luar rentang angka yang didukung") from exc
        if not math.isfinite(number) or number < 0 or number > MAX_METRIC:
            raise WorkspaceError(f"Metrik {key} harus finite dan berada dalam rentang 0–{MAX_METRIC}")
        if key in COUNT_FIELDS:
            if not number.is_integer():
                raise WorkspaceError(f"Metrik {key} harus berupa bilangan bulat")
            result[key] = int(number)
        else:
            result[key] = number
    return result


def _snapshot_path(workspace_id: str, snapshot_id: str):
    root = _root(workspace_id, "account_performance")
    path = root / f"{_id(snapshot_id)}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != root:
        raise WorkspaceError("Snapshot performa tidak ditemukan atau tidak aman")
    return path


@serialized_update(lambda args, kwargs: _workspace_dir(args[0]) / ".account-performance-update.lock")
def record_account_performance(
    workspace_id: str,
    account_id: str,
    *,
    period_start: str,
    period_end: str,
    metrics: dict[str, Any],
    source: str = "manual",
    source_ref: str = "",
    notes: str = "",
    project_id: str | None = None,
    content_id: str | None = None,
    content_variant: str = "",
) -> dict[str, Any]:
    account = get_workspace_account(workspace_id, account_id)
    start = _period(period_start, "period_start")
    end = _period(period_end, "period_end")
    def comparable(value: str) -> datetime:
        if len(value) == 10:
            return datetime.combine(date.fromisoformat(value), datetime.min.time(), tzinfo=timezone.utc)
        return datetime.fromisoformat(value)

    start_value = comparable(start)
    end_value = comparable(end)
    if end_value <= start_value:
        raise WorkspaceError("period_end harus lebih besar dari period_start")
    if not isinstance(source, str) or source not in {"manual", "platform_export"}:
        raise WorkspaceError("source harus manual atau platform_export")
    if not isinstance(source_ref, str) or len(source_ref) > 2048:
        raise WorkspaceError("source_ref maksimal 2048 karakter")
    if not isinstance(notes, str) or len(notes) > 2000:
        raise WorkspaceError("notes maksimal 2000 karakter")
    clean_metrics = _metrics(metrics)
    content_fields = (project_id, content_id, content_variant)
    if any(value is not None and value != "" for value in content_fields):
        if not all(isinstance(value, str) and value.strip() for value in content_fields):
            raise WorkspaceError("project_id, content_id, dan content_variant harus diisi bersama")
        get_content(workspace_id, project_id, content_id)
        if not is_account_linked(workspace_id, project_id, account["id"]):
            raise WorkspaceError("Akun harus ditautkan ke Project sebelum metrik Content dicatat")
        if len(content_variant) > 120:
            raise WorkspaceError("content_variant maksimal 120 karakter")
    root = _root(workspace_id, "account_performance", create=True)
    record = {
        "schema_version": 1,
        "id": str(uuid.uuid4()),
        "workspace_id": workspace_id,
        "account_id": account["id"],
        "account_platform": account["platform"],
        "account_label": account.get("handle") or account["display_name"],
        "project_id": project_id,
        "content_id": content_id,
        "content_variant": content_variant.strip() if isinstance(content_variant, str) else "",
        "period_start": start,
        "period_end": end,
        "metrics": clean_metrics,
        "source": source,
        "source_ref": source_ref.strip(),
        "notes": notes.strip(),
        "captured_at": _now(),
    }
    _write(root, root / f"{record['id']}.json", record)
    return record


def get_account_performance(workspace_id: str, snapshot_id: str) -> dict[str, Any]:
    return _read(_snapshot_path(workspace_id, snapshot_id))


def list_account_performance(
    workspace_id: str, *, account_id: str | None = None, limit: int = 100,
) -> list[dict[str, Any]]:
    root = _root(workspace_id, "account_performance")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise WorkspaceError("limit harus berupa bilangan bulat antara 1 dan 500")
    normalized_account = _id(account_id) if account_id is not None else None
    if normalized_account is not None:
        get_workspace_account(workspace_id, normalized_account)
    if not root.exists():
        return []
    records = []
    for path in root.glob("*.json"):
        if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != root:
            continue
        item = _read(path)
        if normalized_account is None or item.get("account_id") == normalized_account:
            records.append(item)
    records.sort(key=lambda item: (item.get("period_end", ""), item.get("captured_at", "")), reverse=True)
    return records[:limit]
