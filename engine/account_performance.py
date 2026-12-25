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
DURATION_FIELDS = frozenset({"watch_time_seconds", "avg_view_duration_seconds", "video_duration_seconds"})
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
        if key == "video_duration_seconds" and number <= 0:
            raise WorkspaceError("Metrik video_duration_seconds harus lebih besar dari nol")
        if key in COUNT_FIELDS:
            if not number.is_integer():
                raise WorkspaceError(f"Metrik {key} harus berupa bilangan bulat")
            result[key] = int(number)
        else:
            result[key] = number
    return result


def _retention_percent(snapshot: dict[str, Any]) -> float | None:
    """Average viewed percentage for one attributed Content with a positive duration denominator."""
    if not isinstance(snapshot.get("content_id"), str) or not snapshot.get("content_id"):
        return None
    metrics = snapshot.get("metrics", {})
    if not isinstance(metrics, dict):
        return None
    average = metrics.get("avg_view_duration_seconds")
    duration = metrics.get("video_duration_seconds")
    if (
        isinstance(average, bool) or not isinstance(average, (int, float))
        or isinstance(duration, bool) or not isinstance(duration, (int, float))
        or not math.isfinite(float(average)) or not math.isfinite(float(duration))
        or average < 0 or duration <= 0
    ):
        return None
    return float(average) / float(duration) * 100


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
    has_content_attribution = any(value is not None and value != "" for value in content_fields)
    if "video_duration_seconds" in clean_metrics and not has_content_attribution:
        raise WorkspaceError("video_duration_seconds hanya valid untuk snapshot Content yang teratribusi")
    if has_content_attribution:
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


def compare_account_performance(
    workspace_id: str,
    current_snapshot_id: str,
    previous_snapshot_id: str,
) -> dict[str, Any]:
    """Compare two snapshots for one account without inventing missing metrics.

    Percentage changes and derived engagement rates are emitted only when
    period lengths are equal. Raw deltas remain visible when lengths differ,
    but are explicitly marked non-comparable.
    """
    current = get_account_performance(workspace_id, current_snapshot_id)
    previous = get_account_performance(workspace_id, previous_snapshot_id)
    if current.get("account_id") != previous.get("account_id"):
        raise WorkspaceError("Snapshot harus berasal dari akun yang sama")

    def as_datetime(value: str) -> datetime:
        if len(value) == 10:
            return datetime.combine(date.fromisoformat(value), datetime.min.time(), tzinfo=timezone.utc)
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            raise WorkspaceError("Snapshot memiliki periode tanpa zona waktu")
        return parsed.astimezone(timezone.utc)

    current_start = as_datetime(current["period_start"])
    current_end = as_datetime(current["period_end"])
    previous_start = as_datetime(previous["period_start"])
    previous_end = as_datetime(previous["period_end"])
    if current_start < previous_end:
        raise WorkspaceError("Periode snapshot terbaru tidak boleh mendahului/bertumpang tindih dengan periode pembanding")
    current_days = (current_end - current_start).total_seconds() / 86400
    previous_days = (previous_end - previous_start).total_seconds() / 86400
    equal_periods = math.isclose(current_days, previous_days, rel_tol=0, abs_tol=1e-9)

    current_metrics = current.get("metrics", {})
    previous_metrics = previous.get("metrics", {})
    common = sorted(set(current_metrics) & set(previous_metrics))
    metrics: dict[str, Any] = {}
    for key in common:
        before = previous_metrics[key]
        now = current_metrics[key]
        delta = now - before
        metrics[key] = {
            "previous": before,
            "current": now,
            "delta": delta,
            "change_percent": (
                (delta / before) * 100
                if equal_periods and before != 0 else None
            ),
            "status": (
                "comparable" if equal_periods and before != 0
                else "zero_baseline" if equal_periods
                else "unequal_period_length"
            ),
        }

    derived: dict[str, Any] = {}
    previous_retention = _retention_percent(previous)
    current_retention = _retention_percent(current)
    same_content = bool(current.get("content_id")) and current.get("content_id") == previous.get("content_id")
    if same_content and previous_retention is not None and current_retention is not None:
        derived["average_viewed_percentage"] = {
            "previous": previous_retention,
            "current": current_retention,
            "delta_percentage_points": current_retention - previous_retention,
            "formula": "avg_view_duration_seconds / video_duration_seconds * 100",
            "status": "comparable" if equal_periods else "unequal_period_length",
        }
    interaction_fields = ("likes", "comments", "shares", "saves")
    if (
        equal_periods
        and "reach" in current_metrics and "reach" in previous_metrics
        and current_metrics["reach"] > 0 and previous_metrics["reach"] > 0
        and all(key in current_metrics and key in previous_metrics for key in interaction_fields)
    ):
        previous_interactions = sum(previous_metrics[key] for key in interaction_fields)
        current_interactions = sum(current_metrics[key] for key in interaction_fields)
        previous_rate = previous_interactions / previous_metrics["reach"] * 100
        current_rate = current_interactions / current_metrics["reach"] * 100
        derived["engagement_rate_by_reach_percent"] = {
            "previous": previous_rate,
            "current": current_rate,
            "delta_percentage_points": current_rate - previous_rate,
            "formula": "(likes + comments + shares + saves) / reach * 100",
        }

    return {
        "account_id": current["account_id"],
        "account_platform": current.get("account_platform"),
        "account_label": current.get("account_label"),
        "current_snapshot_id": current["id"],
        "previous_snapshot_id": previous["id"],
        "current_period": {"start": current["period_start"], "end": current["period_end"]},
        "previous_period": {"start": previous["period_start"], "end": previous["period_end"]},
        "period_lengths_equal": equal_periods,
        "comparability": "equal_period_length" if equal_periods else "unequal_period_length",
        "metrics": metrics,
        "derived_metrics": derived,
        "limitations": [
            "Perbandingan hanya memakai metrik yang tersedia pada kedua snapshot.",
            "Persentase perubahan tidak dihitung jika baseline nol atau panjang periode berbeda.",
            "Rasio engagement hanya dihitung jika semua komponen interaksi dan reach tersedia pada kedua periode.",
            "Perubahan metrik tidak membuktikan hubungan sebab-akibat.",
            "Provenance tetap mengikuti snapshot sumber; data manual tidak dianggap terverifikasi platform.",
        ],
        "sources": {
            "current": {"source": current.get("source"), "source_ref": current.get("source_ref", "")},
            "previous": {"source": previous.get("source"), "source_ref": previous.get("source_ref", "")},
        },
    }


def analyze_account_performance_trend(
    workspace_id: str,
    account_id: str,
    *,
    limit: int = 12,
) -> dict[str, Any]:
    """Summarize bounded raw-metric trends without assigning causal meaning."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 3 <= limit <= 24:
        raise WorkspaceError("limit tren harus berupa bilangan bulat antara 3 dan 24")
    snapshots = list_account_performance(workspace_id, account_id=account_id, limit=limit)
    snapshots = list(reversed(snapshots))
    if len(snapshots) < 3:
        return {
            "account_id": account_id,
            "observation_count": len(snapshots),
            "metrics": {},
            "status": "insufficient_observations",
            "limitations": ["Diperlukan minimal tiga snapshot untuk membaca arah tren."],
        }

    def as_datetime(value: str) -> datetime:
        if len(value) == 10:
            return datetime.combine(date.fromisoformat(value), datetime.min.time(), tzinfo=timezone.utc)
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            raise WorkspaceError("Snapshot memiliki periode tanpa zona waktu")
        return parsed.astimezone(timezone.utc)

    spans = []
    for item in snapshots:
        start = as_datetime(item["period_start"])
        end = as_datetime(item["period_end"])
        spans.append((start, end, (end - start).total_seconds()))
    equal_lengths = all(math.isclose(span[2], spans[0][2], rel_tol=0, abs_tol=1e-9) for span in spans)
    non_overlapping = all(spans[index][0] >= spans[index - 1][1] for index in range(1, len(spans)))
    metric_names = sorted(set().union(*(set(item.get("metrics", {})) for item in snapshots)) | {"average_viewed_percentage"})
    results: dict[str, Any] = {}
    for name in metric_names:
        observations = []
        for item in snapshots:
            value = (
                _retention_percent(item)
                if name == "average_viewed_percentage"
                else item.get("metrics", {}).get(name)
            )
            if value is not None:
                observations.append({
                    "snapshot_id": item["id"],
                    "period_start": item["period_start"],
                    "period_end": item["period_end"],
                    "value": value,
                })
        retention_content_ids = {
            item.get("content_id") for item in snapshots
            if name == "average_viewed_percentage" and _retention_percent(item) is not None
        }
        if name == "average_viewed_percentage" and len(retention_content_ids) > 1:
            status = "mixed_content_scope"
            direction = None
        elif len(observations) != len(snapshots):
            status = "incomplete_coverage"
            direction = None
        elif not equal_lengths:
            status = "unequal_period_length"
            direction = None
        elif not non_overlapping:
            status = "overlapping_periods"
            direction = None
        else:
            first = observations[0]["value"]
            last = observations[-1]["value"]
            direction = "up" if last > first else "down" if last < first else "flat"
            status = "comparable"
        first_value = observations[0]["value"] if observations else None
        last_value = observations[-1]["value"] if observations else None
        delta = last_value - first_value if len(observations) >= 2 else None
        results[name] = {
            "status": status,
            "direction": direction,
            "observations": observations,
            "delta": delta,
            "change_percent": (
                delta / first_value * 100
                if status == "comparable" and first_value not in (None, 0) else None
            ),
        }

    return {
        "account_id": account_id,
        "account_platform": snapshots[-1].get("account_platform"),
        "account_label": snapshots[-1].get("account_label"),
        "observation_count": len(snapshots),
        "period_lengths_equal": equal_lengths,
        "periods_non_overlapping": non_overlapping,
        "metrics": results,
        "limitations": [
            "Arah tren dihitung dari snapshot tertua dan terbaru; ini bukan prediksi.",
            "Metrik dengan cakupan tidak lengkap atau periode tidak sebanding tidak diberi arah tren.",
            "Kenaikan tidak otomatis berarti hasil lebih baik; interpretasi bergantung pada jenis metrik dan tujuan.",
            "Tren tidak membuktikan hubungan sebab-akibat dan tidak mengidentifikasi penyebab perubahan.",
            "Provenance setiap observasi tetap mengikuti snapshot sumber.",
        ],
    }


def analyze_content_performance_cohorts(
    workspace_id: str,
    account_id: str,
    *,
    metric: str = "views",
    limit: int = 100,
    min_contents: int = 2,
) -> dict[str, Any]:
    """Compare content-variant cohorts using one latest snapshot per content.

    This is descriptive analytics, not a causal estimate. Cohort ranking is
    withheld when snapshot period lengths differ or metric coverage is uneven.
    """
    if metric not in METRIC_FIELDS and metric != "average_viewed_percentage":
        raise WorkspaceError("Metrik cohort tidak dikenal")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise WorkspaceError("limit cohort harus berupa bilangan bulat antara 1 dan 500")
    if isinstance(min_contents, bool) or not isinstance(min_contents, int) or not 2 <= min_contents <= 50:
        raise WorkspaceError("min_contents harus berupa bilangan bulat antara 2 dan 50")

    snapshots = list_account_performance(workspace_id, account_id=account_id, limit=limit)
    latest_by_content: dict[str, dict[str, Any]] = {}
    for item in snapshots:
        content_id = item.get("content_id")
        variant = item.get("content_variant")
        if not isinstance(content_id, str) or not content_id or not isinstance(variant, str) or not variant.strip():
            continue
        current = latest_by_content.get(content_id)
        if current is None or (item.get("period_end", ""), item.get("captured_at", "")) > (
            current.get("period_end", ""), current.get("captured_at", "")
        ):
            latest_by_content[content_id] = item

    def period_seconds(item: dict[str, Any]) -> float:
        def parse(value: str) -> datetime:
            if len(value) == 10:
                return datetime.combine(date.fromisoformat(value), datetime.min.time(), tzinfo=timezone.utc)
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                raise WorkspaceError("Snapshot memiliki periode tanpa zona waktu")
            return parsed.astimezone(timezone.utc)
        return (parse(item["period_end"]) - parse(item["period_start"])).total_seconds()

    groups: dict[str, list[dict[str, Any]]] = {}
    for item in latest_by_content.values():
        groups.setdefault(item["content_variant"].strip(), []).append(item)

    eligible: dict[str, list[dict[str, Any]]] = {}
    for variant, items in groups.items():
        if len(items) >= min_contents:
            eligible[variant] = items

    all_items = [item for items in eligible.values() for item in items]
    def metric_value(item: dict[str, Any]) -> float | int | None:
        if metric == "average_viewed_percentage":
            return _retention_percent(item)
        return item.get("metrics", {}).get(metric)

    complete_coverage = bool(all_items) and all(metric_value(item) is not None for item in all_items)
    durations = [period_seconds(item) for item in all_items]
    equal_periods = bool(durations) and all(
        math.isclose(value, durations[0], rel_tol=0, abs_tol=1e-9) for value in durations
    )
    comparable = complete_coverage and equal_periods
    cohorts: dict[str, Any] = {}
    for variant, items in sorted(eligible.items()):
        values = [value for item in items if (value := metric_value(item)) is not None]
        cohorts[variant] = {
            "content_count": len(items),
            "observed_count": len(values),
            "mean": sum(values) / len(values) if values else None,
            "median": (
                (sorted(values)[len(values) // 2 - 1] + sorted(values)[len(values) // 2]) / 2
                if len(values) and len(values) % 2 == 0
                else sorted(values)[len(values) // 2] if values else None
            ),
            "content_ids": sorted(item["content_id"] for item in items),
            "sources": sorted({item.get("source", "unknown") for item in items}),
            "status": "comparable" if comparable else (
                "incomplete_metric_coverage" if not complete_coverage else "unequal_period_length"
            ),
        }

    ranking = (
        sorted(
            ({"variant": name, "mean": item["mean"], "content_count": item["content_count"]}
             for name, item in cohorts.items()),
            key=lambda item: (-item["mean"], item["variant"]),
        )
        if comparable else []
    )
    return {
        "account_id": account_id,
        "metric": metric,
        "cohort_count": len(cohorts),
        "content_count": len(all_items),
        "comparable": comparable,
        "period_length_seconds": durations[0] if comparable else None,
        "cohorts": cohorts,
        "ranking_by_mean": ranking,
        "status": "comparable" if comparable else (
            "insufficient_cohorts" if not eligible else
            "incomplete_metric_coverage" if not complete_coverage else "unequal_period_length"
        ),
        "limitations": [
            "Satu snapshot terbaru dipakai untuk setiap Content agar pencatatan berulang tidak menggandakan konten.",
            "Perbandingan cohort hanya diranking jika seluruh konten memiliki metrik dan panjang periode yang sama.",
            "Rata-rata dan median bersifat deskriptif; hasil tidak membuktikan bahwa format menyebabkan performa.",
            "Hanya snapshot yang memiliki Content ID dan content_variant yang disertakan.",
            "Provenance mengikuti snapshot sumber; input manual tidak dianggap terverifikasi platform.",
        ],
    }
