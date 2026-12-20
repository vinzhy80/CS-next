"""Explicit, non-destructive migration from combined Planning to creative artifacts."""
from __future__ import annotations

import json
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.artifacts import create_artifact, get_artifact
from engine.planning import get_plan
from engine.projects import _project_dir, get_project
from engine.workspaces import WorkspaceError, _now

MIGRATION_ID = "planning-to-independent-artifacts-v1"
_NAMESPACE = uuid.UUID("d42f8b26-5c85-4bb2-8d4f-38e8b94a55b1")


def _manifest_path(workspace_id: str, project_id: str) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    path = project / "planning-migration-v1.json"
    if path.is_symlink():
        raise WorkspaceError("File migrasi Planning tidak aman")
    return path


def _read_manifest(path: Path) -> dict[str, Any] | None:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            value = json.load(stream)
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Manifest migrasi rusak atau tidak dapat dibaca") from exc
    if (not isinstance(value, dict) or value.get("migration_id") != MIGRATION_ID
            or not isinstance(value.get("artifacts"), dict)
            or not isinstance(value.get("source_planning_id"), str)
            or not isinstance(value.get("source_revision"), int)
            or value.get("state") not in {"in_progress", "completed"}):
        raise WorkspaceError("Manifest migrasi tidak valid")
    return value


def _write_manifest(path: Path, value: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".planning-migration-", suffix=".tmp", dir=path.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan manifest migrasi Planning") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _stable_id(workspace_id: str, project_id: str, plan_id: str, kind: str) -> str:
    return str(uuid.uuid5(_NAMESPACE, f"{workspace_id}:{project_id}:{plan_id}:{kind}"))


def migrate_legacy_planning(workspace_id: str, project_id: str) -> dict[str, Any]:
    """Migrate the current Planning snapshot once; keep the original Planning record intact."""
    path = _manifest_path(workspace_id, project_id)
    plan = get_plan(workspace_id, project_id)
    manifest = _read_manifest(path)

    if manifest is not None:
        if manifest.get("source_planning_id") != plan.get("id"):
            raise WorkspaceError("Manifest migrasi merujuk Planning sumber yang berbeda")
        if manifest.get("source_revision") != plan.get("revision", 1):
            raise WorkspaceError("Planning berubah setelah migrasi dimulai; manifest lama dipertahankan dan perlu ditinjau manual")
        if manifest.get("workspace_id") != workspace_id or manifest.get("project_id") != project_id:
            raise WorkspaceError("Manifest migrasi tidak cocok dengan Project")
        if manifest.get("state") == "completed":
            for artifact_id in manifest["artifacts"].values():
                existing = get_artifact(workspace_id, project_id, artifact_id)
                if existing.get("migration_source_id") != plan["id"]:
                    raise WorkspaceError("Artifact hasil migrasi tidak cocok dengan sumber Planning")
            return manifest
    else:
        manifest = {
            "migration_id": MIGRATION_ID,
            "workspace_id": workspace_id,
            "project_id": project_id,
            "source_planning_id": plan["id"],
            "source_revision": plan.get("revision", 1),
            "state": "in_progress",
            "artifacts": {},
            "unmigrated": [],
            "created_at": _now(),
        }
        _write_manifest(path, manifest)

    def obtain(kind: str, artifact_type: str, title: str, data: Any, **links: Any) -> dict[str, Any]:
        artifact_id = _stable_id(workspace_id, project_id, plan["id"], kind)
        try:
            existing = get_artifact(workspace_id, project_id, artifact_id)
        except WorkspaceError:
            existing = None
        if existing is not None:
            if (existing.get("artifact_type") != artifact_type
                    or existing.get("migration_source_id") != plan["id"]):
                raise WorkspaceError("ID Artifact migrasi bertabrakan dengan data lain")
            return existing
        return create_artifact(
            workspace_id, project_id, artifact_type, title, data,
            artifact_id=artifact_id, migration_source_id=plan["id"], **links,
        )

    concept_data = plan.get("concept")
    if (not isinstance(concept_data, dict) or not isinstance(concept_data.get("angle"), str)
            or not concept_data["angle"].strip()):
        raise WorkspaceError("Concept Planning lama tidak valid; sumber tidak diubah")
    concept = obtain("concept", "concept", concept_data["angle"].strip()[:240], concept_data)
    manifest["artifacts"]["concept"] = concept["id"]
    _write_manifest(path, manifest)

    script_data = plan.get("script", [])
    script = None
    if isinstance(script_data, list) and script_data:
        script = obtain(
            "script", "script", f"Script from Planning r{manifest['source_revision']}",
            script_data, concept_id=concept["id"],
        )
        manifest["artifacts"]["script"] = script["id"]
        _write_manifest(path, manifest)

    scenes_data = plan.get("scenes", [])
    manifest["unmigrated"] = []
    if isinstance(scenes_data, list) and scenes_data:
        if script is None:
            manifest["unmigrated"].append({
                "kind": "scene_plan",
                "reason": "legacy_script_empty",
                "source_count": len(scenes_data),
            })
        else:
            scene_plan = obtain(
                "scene_plan", "scene_plan",
                f"Scene Plan from Planning r{manifest['source_revision']}",
                scenes_data, concept_id=concept["id"], script_id=script["id"],
                script_version=script["version"],
            )
            manifest["artifacts"]["scene_plan"] = scene_plan["id"]
    manifest["state"] = "completed"
    manifest["completed_at"] = _now()
    _write_manifest(path, manifest)
    return manifest
