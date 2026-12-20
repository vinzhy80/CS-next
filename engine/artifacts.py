"""First-class, Project-scoped creative artifacts for CS-next.

Concepts, Scripts and Scene Plans are independently addressable records.
Updates preserve prior versions; links are validated inside the same Project.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.projects import _project_dir, get_project
from engine.file_lock import serialized_update
from engine.planning import _concept, _script, _scenes
from engine.workspaces import WorkspaceError, _now

ARTIFACT_TYPES = frozenset({"concept", "script", "scene_plan"})
STATUSES = {
    "concept": frozenset({"draft", "selected", "rejected", "archived"}),
    "script": frozenset({"draft", "approved", "archived"}),
    "scene_plan": frozenset({"draft", "ready", "archived"}),
}
MAX_VERSIONS = 50


def _directory(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    directory = project / "artifacts"
    if directory.is_symlink():
        raise WorkspaceError("Direktori Artifacts tidak aman")
    if create:
        directory.mkdir(mode=0o700, exist_ok=True)
    if not directory.exists():
        return directory
    if not directory.is_dir() or directory.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi Artifacts tidak aman")
    return directory.resolve(strict=True)


def _artifact_path(workspace_id: str, project_id: str, artifact_id: str) -> Path:
    if not isinstance(artifact_id, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", artifact_id, re.I
    ):
        raise WorkspaceError("ID Artifact tidak valid")
    directory = _directory(workspace_id, project_id)
    path = directory / f"{artifact_id.lower()}.json"
    if path.is_symlink() or not path.is_file() or path.resolve(strict=True).parent != directory:
        raise WorkspaceError("Artifact tidak ditemukan atau tidak aman")
    return path


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Artifact tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Artifact rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data Artifact tidak didukung")
    return record


def _write(directory: Path, path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".artifact-", suffix=".tmp", dir=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except (OSError, TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Gagal menyimpan Artifact: data tidak valid atau penyimpanan gagal") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _title(value: Any) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 240:
        raise WorkspaceError("Judul Artifact wajib diisi dan maksimal 240 karakter")
    if any(ord(char) < 32 and char not in "\n\t" for char in value):
        raise WorkspaceError("Judul Artifact mengandung karakter kontrol")
    return value.strip()


def _payload(workspace_id: str, project_id: str, artifact_type: str, value: Any) -> Any:
    if artifact_type == "concept":
        return _concept(value)
    if artifact_type == "script":
        return _script(value)
    if artifact_type == "scene_plan":
        return _scenes(workspace_id, project_id, value)
    raise WorkspaceError("Jenis Artifact tidak didukung")


def _linked_artifact(workspace_id: str, project_id: str, artifact_id: Any, expected_type: str) -> str | None:
    if artifact_id is None or artifact_id == "":
        return None
    if not isinstance(artifact_id, str):
        raise WorkspaceError(f"ID {expected_type} harus berupa teks")
    linked = get_artifact(workspace_id, project_id, artifact_id)
    if linked["artifact_type"] != expected_type:
        raise WorkspaceError(f"Artifact terkait harus bertipe {expected_type}")
    return linked["id"]


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".artifact-update.lock")
def create_artifact(
    workspace_id: str, project_id: str, artifact_type: str, title: str, data: Any,
    *, concept_id: str | None = None, script_id: str | None = None,
    script_version: int | None = None, artifact_id: str | None = None,
    migration_source_id: str | None = None,
) -> dict[str, Any]:
    if artifact_id is not None and (not isinstance(artifact_id, str) or not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", artifact_id, re.I)):
        raise WorkspaceError("ID Artifact tidak valid")
    if not isinstance(artifact_type, str) or artifact_type not in ARTIFACT_TYPES:
        raise WorkspaceError("Jenis Artifact harus concept, script, atau scene_plan")
    directory = _directory(workspace_id, project_id, create=True)
    normalized_concept = _linked_artifact(workspace_id, project_id, concept_id, "concept")
    normalized_script = _linked_artifact(workspace_id, project_id, script_id, "script")
    if artifact_type == "concept" and (normalized_concept or normalized_script):
        raise WorkspaceError("Concept tidak boleh memiliki induk Concept atau Script")
    if artifact_type == "script" and normalized_script:
        raise WorkspaceError("Script tidak boleh memiliki induk Script")
    if artifact_type == "scene_plan" and not normalized_script:
        raise WorkspaceError("Scene Plan harus terhubung ke Script")
    normalized_script_version = None
    if artifact_type == "scene_plan":
        parent_script = get_artifact(workspace_id, project_id, normalized_script)
        normalized_script_version = parent_script["version"] if script_version is None else script_version
        parent_snapshot = get_artifact_version(
            workspace_id, project_id, normalized_script, normalized_script_version
        )
        parent_concept = parent_snapshot.get("concept_id")
        if normalized_concept is None:
            normalized_concept = parent_concept
        elif parent_concept is not None and normalized_concept != parent_concept:
            raise WorkspaceError("Concept Scene Plan harus konsisten dengan versi Script yang ditautkan")
    elif script_version is not None:
        raise WorkspaceError("script_version hanya berlaku untuk Scene Plan")
    now = _now()
    record_id = artifact_id.lower() if artifact_id else str(uuid.uuid4())
    target = directory / f"{record_id}.json"
    if target.exists() or target.is_symlink():
        raise WorkspaceError("ID Artifact sudah digunakan")
    record = {
        "schema_version": 1, "id": record_id,
        "workspace_id": workspace_id, "project_id": project_id,
        "artifact_type": artifact_type, "title": _title(title),
        "status": "draft", "version": 1, "history": [],
        "data": _payload(workspace_id, project_id, artifact_type, data),
        "concept_id": normalized_concept, "script_id": normalized_script,
        "script_version": normalized_script_version,
        "created_at": now, "updated_at": now,
    }
    if migration_source_id is not None:
        record["migration_source_id"] = migration_source_id
    _write(directory, target, record)
    return record


def get_artifact(workspace_id: str, project_id: str, artifact_id: str) -> dict[str, Any]:
    record = _read(_artifact_path(workspace_id, project_id, artifact_id))
    if (record.get("workspace_id") != workspace_id or record.get("project_id") != project_id
            or record.get("id") != artifact_id.lower()):
        raise WorkspaceError("Artifact tidak cocok dengan Project")
    return record


def list_artifacts(
    workspace_id: str, project_id: str, *, artifact_type: str | None = None,
    status: str | None = None, concept_id: str | None = None, script_id: str | None = None,
) -> list[dict[str, Any]]:
    if artifact_type is not None and (not isinstance(artifact_type, str) or artifact_type not in ARTIFACT_TYPES):
        raise WorkspaceError("Jenis Artifact tidak didukung")
    directory = _directory(workspace_id, project_id)
    if not directory.exists():
        return []
    records = []
    for path in directory.glob("*.json"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            record = _read(path)
            if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id or record.get("id") != path.stem:
                continue
            if artifact_type is not None and record.get("artifact_type") != artifact_type:
                continue
            if status is not None and record.get("status") != status:
                continue
            if concept_id is not None and record.get("concept_id") != concept_id:
                continue
            if script_id is not None and record.get("script_id") != script_id:
                continue
            records.append(record)
        except (OSError, WorkspaceError):
            continue
    return sorted(records, key=lambda item: item.get("updated_at", ""), reverse=True)


def _trim_history(
    workspace_id: str, project_id: str, artifact_id: str, artifact_type: str,
    history: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    # Keep the latest 50 versions plus any Script versions pinned by Content records.
    pinned: set[int] = set()
    if artifact_type == "script":
        content_dir = _project_dir(workspace_id, project_id) / "content"
        if content_dir.is_dir() and not content_dir.is_symlink():
            for path in content_dir.glob("*.json"):
                if path.is_symlink() or not path.is_file():
                    continue
                try:
                    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
                    with os.fdopen(fd, "r", encoding="utf-8") as stream:
                        content = json.load(stream)
                    version = content.get("source_artifact_version") if isinstance(content, dict) else None
                    if (
                        isinstance(content, dict)
                        and content.get("workspace_id") == workspace_id
                        and content.get("project_id") == project_id
                        and content.get("source_artifact_id") == artifact_id
                        and isinstance(version, int) and not isinstance(version, bool) and version > 0
                    ):
                        pinned.add(version)
                except (OSError, UnicodeError, json.JSONDecodeError):
                    continue
    artifact_dir = _project_dir(workspace_id, project_id) / "artifacts"
    if artifact_type == "script" and artifact_dir.is_dir() and not artifact_dir.is_symlink():
        for path in artifact_dir.glob("*.json"):
            if path.is_symlink() or not path.is_file():
                continue
            try:
                linked = _read(path)
                version = linked.get("script_version")
                if (
                    linked.get("workspace_id") == workspace_id
                    and linked.get("project_id") == project_id
                    and linked.get("artifact_type") == "scene_plan"
                    and linked.get("script_id") == artifact_id
                    and isinstance(version, int) and not isinstance(version, bool) and version > 0
                ):
                    pinned.add(version)
            except (OSError, WorkspaceError):
                continue
    recent = {item.get("version") for item in history[-MAX_VERSIONS:]}
    return [
        item for item in history
        if item.get("version") in recent or item.get("version") in pinned
    ]


def _snapshot(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "version": record["version"], "saved_at": record["updated_at"],
        "title": record["title"], "status": record["status"], "data": record["data"],
        "concept_id": record.get("concept_id"), "script_id": record.get("script_id"),
        "script_version": record.get("script_version"),
    }


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".artifact-update.lock")
def update_artifact(
    workspace_id: str, project_id: str, artifact_id: str, *,
    title: str | None = None, data: Any = None,
    concept_id: str | None = None, script_id: str | None = None,
    script_version: int | None = None,
) -> dict[str, Any]:
    if title is None and data is None and concept_id is None and script_id is None and script_version is None:
        raise WorkspaceError("Tidak ada perubahan Artifact yang diminta")
    path = _artifact_path(workspace_id, project_id, artifact_id)
    record = get_artifact(workspace_id, project_id, artifact_id)
    if record["status"] in {"rejected", "archived"}:
        raise WorkspaceError("Artifact rejected/archived tidak dapat diedit")
    directory = path.parent
    record.setdefault("history", []).append(_snapshot(record))
    record["history"] = _trim_history(
        workspace_id, project_id, artifact_id.lower(), record["artifact_type"], record["history"]
    )
    if title is not None:
        record["title"] = _title(title)
    if data is not None:
        record["data"] = _payload(workspace_id, project_id, record["artifact_type"], data)
    if concept_id is not None:
        if record["artifact_type"] == "concept":
            raise WorkspaceError("Concept tidak boleh memiliki induk Concept")
        record["concept_id"] = _linked_artifact(workspace_id, project_id, concept_id, "concept")
    if script_id is not None:
        if record["artifact_type"] != "scene_plan":
            raise WorkspaceError("Hanya Scene Plan yang boleh terhubung ke Script")
        record["script_id"] = _linked_artifact(workspace_id, project_id, script_id, "script")
        record["script_version"] = None
    if script_version is not None:
        if record["artifact_type"] != "scene_plan":
            raise WorkspaceError("script_version hanya berlaku untuk Scene Plan")
        record["script_version"] = script_version
    if record["artifact_type"] == "scene_plan":
        if not record.get("script_id"):
            raise WorkspaceError("Scene Plan harus tetap terhubung ke Script")
        parent_script = get_artifact(workspace_id, project_id, record["script_id"])
        if record.get("script_version") is None:
            record["script_version"] = parent_script["version"]
        parent_snapshot = get_artifact_version(
            workspace_id, project_id, record["script_id"], record["script_version"]
        )
        parent_concept = parent_snapshot.get("concept_id")
        if parent_concept is not None and record.get("concept_id") not in {None, parent_concept}:
            raise WorkspaceError("Concept Scene Plan harus konsisten dengan versi Script yang ditautkan")
        if record.get("concept_id") is None:
            record["concept_id"] = parent_concept
    record["version"] += 1
    record["updated_at"] = _now()
    _write(directory, path, record)
    return record


@serialized_update(lambda args, kwargs: _project_dir(args[0], args[1]) / ".artifact-update.lock")
def transition_artifact(workspace_id: str, project_id: str, artifact_id: str, status: str) -> dict[str, Any]:
    record = get_artifact(workspace_id, project_id, artifact_id)
    allowed = STATUSES.get(record["artifact_type"], frozenset())
    if not isinstance(status, str) or status not in allowed:
        raise WorkspaceError(f"Status tidak valid untuk {record['artifact_type']}")
    if record["status"] == status:
        return record
    if record["status"] == "archived" or record["status"] == "rejected":
        raise WorkspaceError("Artifact archived/rejected tidak dapat diubah statusnya")
    if record["artifact_type"] == "concept" and status == "selected":
        selected = [
            item for item in list_artifacts(workspace_id, project_id, artifact_type="concept", status="selected")
            if item["id"] != artifact_id.lower()
        ]
        if selected:
            raise WorkspaceError("Project hanya boleh memiliki satu Concept terpilih; arsipkan atau ubah pilihan sebelumnya")
    path = _artifact_path(workspace_id, project_id, artifact_id)
    record.setdefault("history", []).append(_snapshot(record))
    record["history"] = _trim_history(
        workspace_id, project_id, artifact_id.lower(), record["artifact_type"], record["history"]
    )
    record["status"] = status
    record["version"] += 1
    record["updated_at"] = _now()
    _write(path.parent, path, record)
    return record


def list_artifact_versions(workspace_id: str, project_id: str, artifact_id: str) -> list[dict[str, Any]]:
    record = get_artifact(workspace_id, project_id, artifact_id)
    versions = [{"version": record["version"], "saved_at": record["updated_at"], "current": True}]
    versions.extend({
        "version": item["version"], "saved_at": item["saved_at"], "current": False,
    } for item in record.get("history", []))
    return sorted(versions, key=lambda item: item["version"], reverse=True)


def get_artifact_version(workspace_id: str, project_id: str, artifact_id: str, version: int) -> dict[str, Any]:
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise WorkspaceError("Nomor versi Artifact tidak valid")
    record = get_artifact(workspace_id, project_id, artifact_id)
    if record["version"] == version:
        return _snapshot(record)
    for item in record.get("history", []):
        if item["version"] == version:
            return item
    raise WorkspaceError("Versi Artifact tidak ditemukan atau sudah melewati batas retensi")



def restore_artifact_version(
    workspace_id: str, project_id: str, artifact_id: str, version: int,
) -> dict[str, Any]:
    """Restore a retained snapshot as a new version without rewinding version identity."""
    snapshot = get_artifact_version(workspace_id, project_id, artifact_id, version)
    current = get_artifact(workspace_id, project_id, artifact_id)
    if current["status"] in {"rejected", "archived"}:
        raise WorkspaceError("Artifact rejected/archived tidak dapat dipulihkan sebelum statusnya diubah")
    changes: dict[str, Any] = {
        "title": snapshot["title"],
        "data": snapshot["data"],
    }
    if current["artifact_type"] != "concept":
        changes["concept_id"] = snapshot.get("concept_id") or ""
    if current["artifact_type"] == "scene_plan":
        changes["script_id"] = snapshot.get("script_id") or ""
        changes["script_version"] = snapshot.get("script_version")
    return update_artifact(workspace_id, project_id, artifact_id, **changes)
