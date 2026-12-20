"""Immutable-at-capture evidence snapshots for Research and Workspace Knowledge."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from engine.references import get_reference
from engine.workspace_library import get_workspace_reference, is_reference_linked
from engine.workspaces import WorkspaceError, _now

SNAPSHOT_FIELDS = (
    "id", "workspace_id", "project_id", "title", "source_url", "source_type",
    "creator", "notes", "tags", "status", "analysis", "created_at", "updated_at",
)


def capture_reference_snapshot(
    workspace_id: str, reference_id: str, *, project_id: str | None = None,
) -> dict[str, Any]:
    """Capture the source fields used as evidence; later edits cannot rewrite this copy."""
    if project_id is None:
        source = get_workspace_reference(workspace_id, reference_id)
        scope = "workspace_library"
    else:
        source = get_reference(workspace_id, project_id, reference_id)
        scope = "workspace_library" if is_reference_linked(workspace_id, project_id, reference_id) else "project_legacy"
    payload = {key: source[key] for key in SNAPSHOT_FIELDS if key in source}
    if payload.get("workspace_id") != workspace_id or payload.get("id") != reference_id.lower():
        raise WorkspaceError("Sumber bukti tidak cocok dengan Workspace")
    try:
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise WorkspaceError("Isi Referensi tidak dapat dibekukan sebagai snapshot JSON yang valid") from exc
    return {
        "reference_id": reference_id.lower(),
        "source_scope": scope,
        "captured_at": _now(),
        "content_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "source": payload,
    }


def capture_research_snapshots(
    workspace_id: str, project_id: str, reference_ids: list[str],
) -> list[dict[str, Any]]:
    return [
        capture_reference_snapshot(workspace_id, reference_id, project_id=project_id)
        for reference_id in reference_ids
    ]


def capture_knowledge_snapshots(
    workspace_id: str, reference_ids: list[str],
) -> list[dict[str, Any]]:
    return [
        capture_reference_snapshot(workspace_id, reference_id)
        for reference_id in reference_ids
    ]


def is_snapshot_valid(snapshot: Any) -> bool:
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("source"), dict):
        return False
    if snapshot.get("reference_id") != snapshot["source"].get("id"):
        return False
    expected = snapshot.get("content_sha256")
    if not isinstance(expected, str) or len(expected) != 64:
        return False
    try:
        canonical = json.dumps(
            snapshot["source"], ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        )
    except (TypeError, ValueError):
        return False
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest() == expected


def is_provenance_snapshot_valid(snapshot: Any) -> bool:
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("research"), dict):
        return False
    expected = snapshot.get("content_sha256")
    if not isinstance(expected, str) or len(expected) != 64:
        return False
    try:
        canonical = json.dumps(
            snapshot["research"], ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        )
    except (TypeError, ValueError):
        return False
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest() == expected
