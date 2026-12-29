"""Project-scoped concept, script, and scene planning records for CS-next."""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.projects import _project_dir, get_project
from engine.assets import get_asset
from engine.references import get_reference
from engine.research import get_research_item
from engine.workspace_library import get_workspace_reference, is_reference_linked
from engine.workspaces import WorkspaceError, _now


def _text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise WorkspaceError(f"{field} harus berupa teks")
    cleaned = value.strip()
    if required and not cleaned:
        raise WorkspaceError(f"{field} wajib diisi")
    if len(cleaned) > limit:
        raise WorkspaceError(f"{field} maksimal {limit} karakter")
    if any(ord(char) < 32 and char not in "\n\t" for char in cleaned):
        raise WorkspaceError(f"{field} mengandung karakter kontrol")
    return cleaned


def _duration(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 86_400:
        raise WorkspaceError(f"{field} harus berupa bilangan bulat 1–86400 detik")
    return value


def _id_list(workspace_id: str, project_id: str, value: Any, kind: str) -> list[str]:
    if not isinstance(value, list) or len(value) > 100:
        raise WorkspaceError(f"Daftar {kind} harus berisi maksimal 100 ID")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise WorkspaceError(f"ID {kind} harus berupa teks")
        normalized = item.lower()
        if normalized in result:
            continue
        if kind == "Reference":
            try:
                get_reference(workspace_id, project_id, normalized)
            except WorkspaceError:
                if not is_reference_linked(workspace_id, project_id, normalized):
                    raise WorkspaceError("Reference harus berasal dari Project atau Workspace Reference Library yang tertaut")
                get_workspace_reference(workspace_id, normalized)
        else:
            get_research_item(workspace_id, project_id, normalized)
        result.append(normalized)
    return result


def _concept(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise WorkspaceError("Concept harus berupa objek JSON")
    allowed = {"angle", "hook", "audience", "promise", "format", "duration_seconds", "differentiator", "structure", "custom_fields"}
    custom_fields = value.get("custom_fields", {})
    if not isinstance(custom_fields, dict):
        raise WorkspaceError("Custom fields Concept harus berupa objek JSON")
    custom_fields = dict(custom_fields)
    for key in set(value) - allowed:
        custom_fields[key] = value[key]
    try:
        encoded_custom = json.dumps(custom_fields, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Custom fields Concept harus berisi data JSON yang valid") from exc
    if len(encoded_custom.encode("utf-8")) > 24_000:
        raise WorkspaceError("Custom fields Concept maksimal 24 KB")
    result = {
        "angle": _text(value.get("angle", ""), "Angle", 2_000, required=True),
        "hook": _text(value.get("hook", ""), "Hook", 1_000),
        "audience": _text(value.get("audience", ""), "Target audiens", 500),
        "promise": _text(value.get("promise", ""), "Janji konten", 1_000),
        "format": _text(value.get("format", ""), "Format", 120),
        "duration_seconds": _duration(value["duration_seconds"], "Durasi target") if "duration_seconds" in value and value["duration_seconds"] not in (None, 0) else None,
        "differentiator": _text(value.get("differentiator", ""), "Pembeda", 1_000),
        "structure": _text(value.get("structure", ""), "Struktur narasi", 4_000),
        "custom_fields": custom_fields,
    }
    return result


def _script(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list) or len(value) > 100:
        raise WorkspaceError("Script harus berupa daftar maksimal 100 bagian")
    result = []
    for index, item in enumerate(value):
        if not isinstance(item, dict) or set(item) - {"label", "text", "notes"}:
            raise WorkspaceError(f"Bagian Script ke-{index + 1} tidak valid")
        result.append({
            "label": _text(item.get("label", f"Bagian {index + 1}"), "Label Script", 80, required=True),
            "text": _text(item.get("text", ""), "Teks Script", 8_000, required=True),
            "notes": _text(item.get("notes", ""), "Catatan Script", 2_000),
        })
    if sum(len(item["text"]) for item in result) > 60_000:
        raise WorkspaceError("Total Script maksimal 60000 karakter")
    return result


def _scenes(workspace_id: str, project_id: str, value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > 200:
        raise WorkspaceError("Scene Plan harus berupa daftar maksimal 200 scene")
    result = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise WorkspaceError(f"Scene ke-{index + 1} harus berupa objek")
        allowed = {
            "title", "narration", "visual_direction", "on_screen_text",
            "duration_seconds", "reference_ids", "research_ids", "asset_ids",
            "media_requirements", "audio_direction", "editing_direction",
            "transition", "production_notes",
        }
        if set(item) - allowed:
            raise WorkspaceError(f"Field Scene ke-{index + 1} tidak dikenal")
        asset_ids = item.get("asset_ids", [])
        if not isinstance(asset_ids, list) or len(asset_ids) > 50:
            raise WorkspaceError(f"Asset IDs Scene ke-{index + 1} harus berupa daftar maksimal 50 item")
        normalized_assets = []
        for asset_id in asset_ids:
            if not isinstance(asset_id, str):
                raise WorkspaceError(f"Asset ID Scene ke-{index + 1} harus berupa teks")
            normalized_id = asset_id.lower()
            if normalized_id not in normalized_assets:
                get_asset(workspace_id, project_id, normalized_id)
                normalized_assets.append(normalized_id)
        requirements = item.get("media_requirements", [])
        if not isinstance(requirements, list) or len(requirements) > 20:
            raise WorkspaceError(f"Media requirements Scene ke-{index + 1} harus berisi maksimal 20 item")
        normalized_requirements = []
        for req_index, requirement in enumerate(requirements):
            if not isinstance(requirement, dict) or set(requirement) - {
                "media_type", "description", "visual_criteria", "audio_criteria",
                "intended_use", "rights_constraints", "search_query", "asset_assignment",
            }:
                raise WorkspaceError(f"Media requirement {req_index + 1} Scene {index + 1} tidak valid")
            assignment = requirement.get("asset_assignment")
            if assignment is not None:
                if not isinstance(assignment, str) or not re.fullmatch(
                    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", assignment, re.I,
                ):
                    raise WorkspaceError(f"asset_assignment Media requirement {req_index + 1} Scene {index + 1} harus berupa UUID")
                assignment = assignment.lower()
            media_type = requirement.get("media_type", "other")
            if not isinstance(media_type, str) or media_type not in {"video", "image", "audio", "graphic", "animation", "text", "other"}:
                raise WorkspaceError(f"Media type requirement Scene {index + 1} tidak valid")
            normalized_requirements.append({
                "media_type": media_type,
                "description": _text(requirement.get("description", ""), "Deskripsi kebutuhan media", 1_000, required=True),
                "visual_criteria": _text(requirement.get("visual_criteria", ""), "Kriteria visual", 1_000),
                "audio_criteria": _text(requirement.get("audio_criteria", ""), "Kriteria audio", 1_000),
                "intended_use": _text(requirement.get("intended_use", ""), "Tujuan penggunaan media", 500),
                "rights_constraints": _text(requirement.get("rights_constraints", ""), "Batasan hak media", 500),
                "search_query": _text(requirement.get("search_query", ""), "Query pencarian media", 500),
                "asset_assignment": assignment,
            })
        result.append({
            "title": _text(item.get("title", f"Scene {index + 1}"), "Judul Scene", 120, required=True),
            "narration": _text(item.get("narration", ""), "Narasi Scene", 4_000),
            "visual_direction": _text(item.get("visual_direction", ""), "Arahan visual", 4_000),
            "on_screen_text": _text(item.get("on_screen_text", ""), "Teks layar", 1_000),
            "duration_seconds": _duration(item.get("duration_seconds", 1), "Durasi Scene"),
            "reference_ids": _id_list(workspace_id, project_id, item.get("reference_ids", []), "Reference"),
            "research_ids": _id_list(workspace_id, project_id, item.get("research_ids", []), "Research"),
            "asset_ids": normalized_assets,
            "media_requirements": normalized_requirements,
            "audio_direction": _text(item.get("audio_direction", ""), "Arahan audio", 2_000),
            "editing_direction": _text(item.get("editing_direction", ""), "Arahan editing", 2_000),
            "transition": _text(item.get("transition", ""), "Transisi", 500),
            "production_notes": _text(item.get("production_notes", ""), "Catatan produksi", 2_000),
        })
    return result


def _path(workspace_id: str, project_id: str, *, create: bool = False) -> Path:
    get_project(workspace_id, project_id)
    project = _project_dir(workspace_id, project_id)
    directory = project / "planning"
    if directory.is_symlink():
        raise WorkspaceError("Direktori Planning tidak aman")
    if create:
        directory.mkdir(mode=0o700, exist_ok=True)
    if not directory.exists():
        raise WorkspaceError("Planning belum dibuat untuk Project ini")
    if not directory.is_dir() or directory.resolve(strict=True).parent != project:
        raise WorkspaceError("Lokasi Planning tidak aman")
    path = directory / "plan.json"
    if path.is_symlink():
        raise WorkspaceError("File Planning tidak aman")
    return path


def _read(path: Path) -> dict[str, Any]:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            record = json.load(stream)
    except FileNotFoundError as exc:
        raise WorkspaceError("Planning tidak ditemukan") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WorkspaceError("Data Planning rusak atau tidak dapat dibaca") from exc
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise WorkspaceError("Versi data Planning tidak didukung")
    return record


def _write(path: Path, record: dict[str, Any]) -> None:
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".plan-", suffix=".tmp", dir=path.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise WorkspaceError("Gagal menyimpan Planning") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def create_plan(
    workspace_id: str, project_id: str, *, concept: dict[str, Any],
    script: list[dict[str, Any]] | None = None,
    scenes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    path = _path(workspace_id, project_id, create=True)
    if path.exists():
        raise WorkspaceError("Planning sudah ada; gunakan update_plan")
    now = _now()
    record = {
        "schema_version": 1, "id": str(uuid.uuid4()),
        "workspace_id": workspace_id, "project_id": project_id,
        "revision": 1, "history": [],
        "concept": _concept(concept), "script": _script([] if script is None else script),
        "scenes": _scenes(workspace_id, project_id, [] if scenes is None else scenes),
        "created_at": now, "updated_at": now,
    }
    _write(path, record)
    return record


def get_plan(workspace_id: str, project_id: str) -> dict[str, Any]:
    path = _path(workspace_id, project_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
        raise WorkspaceError("Planning tidak cocok dengan Project")
    # Additive read-time migration for Planning records created before revision tracking.
    migrated = False
    if not isinstance(record.get("id"), str) or not record.get("id"):
        record["id"] = str(uuid.uuid4())
        migrated = True
    if "revision" not in record:
        record["revision"] = 1
        migrated = True
    if "history" not in record:
        record["history"] = []
        migrated = True
    if migrated:
        _write(path, record)
    return record


def update_plan(
    workspace_id: str, project_id: str, *,
    concept: dict[str, Any] | None = None,
    script: list[dict[str, Any]] | None = None,
    scenes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if concept is None and script is None and scenes is None:
        raise WorkspaceError("Tidak ada perubahan Planning yang diminta")
    path = _path(workspace_id, project_id)
    record = _read(path)
    if record.get("workspace_id") != workspace_id or record.get("project_id") != project_id:
        raise WorkspaceError("Planning tidak cocok dengan Project")
    # Preserve the exact prior editorial state before applying the new revision.
    history = record.setdefault("history", [])
    if not isinstance(history, list):
        raise WorkspaceError("Riwayat Planning rusak")
    current_revision = record.get("revision", 1)
    if isinstance(current_revision, bool) or not isinstance(current_revision, int) or current_revision < 1:
        raise WorkspaceError("Nomor revisi Planning tidak valid")
    history.append({
        "revision": current_revision,
        "saved_at": record.get("updated_at", record.get("created_at", _now())),
        "concept": record.get("concept", {}),
        "script": record.get("script", []),
        "scenes": record.get("scenes", []),
    })
    # Keep a bounded history so long-running Projects cannot grow this JSON forever.
    record["history"] = history[-50:]
    if concept is not None:
        record["concept"] = _concept(concept)
    if script is not None:
        record["script"] = _script(script)
    if scenes is not None:
        record["scenes"] = _scenes(workspace_id, project_id, scenes)
    record["revision"] = current_revision + 1
    record["updated_at"] = _now()
    _write(path, record)
    return record


def save_plan(
    workspace_id: str, project_id: str, *, concept: dict[str, Any],
    script: list[dict[str, Any]] | None = None,
    scenes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create or update a plan so clients can safely retry a draft save."""
    path = _path(workspace_id, project_id, create=True)
    if path.exists():
        return update_plan(
            workspace_id, project_id, concept=concept, script=script, scenes=scenes,
        )
    return create_plan(
        workspace_id, project_id, concept=concept, script=script, scenes=scenes,
    )


def list_plan_revisions(workspace_id: str, project_id: str) -> list[dict[str, Any]]:
    """List retained revision metadata, newest first, including the current revision."""
    record = get_plan(workspace_id, project_id)
    revisions = [{
        "revision": record.get("revision", 1),
        "saved_at": record.get("updated_at", record.get("created_at")),
        "current": True,
    }]
    for entry in record.get("history", []):
        revisions.append({
            "revision": entry.get("revision"),
            "saved_at": entry.get("saved_at"),
            "current": False,
        })
    return sorted(revisions, key=lambda item: item["revision"], reverse=True)


def get_plan_revision(workspace_id: str, project_id: str, revision: int) -> dict[str, Any]:
    """Return a read-only snapshot for a retained revision number."""
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
        raise WorkspaceError("Nomor revisi Planning tidak valid")
    record = get_plan(workspace_id, project_id)
    if record.get("revision", 1) == revision:
        return {
            "revision": revision, "saved_at": record.get("updated_at"),
            "concept": record["concept"], "script": record["script"], "scenes": record["scenes"],
        }
    for entry in record.get("history", []):
        if entry.get("revision") == revision:
            return entry
    raise WorkspaceError("Revisi Planning tidak ditemukan atau sudah melewati batas retensi")


def restore_plan_revision(workspace_id: str, project_id: str, revision: int) -> dict[str, Any]:
    """Restore a snapshot as a new revision; never rewrites or deletes history."""
    snapshot = get_plan_revision(workspace_id, project_id, revision)
    return update_plan(
        workspace_id, project_id, concept=snapshot["concept"],
        script=snapshot["script"], scenes=snapshot["scenes"],
    )


def validate_plan(workspace_id: str, project_id: str) -> dict[str, Any]:
    """Return actionable, read-only validation findings for a saved plan."""
    record = get_plan(workspace_id, project_id)
    concept = record.get("concept") or {}
    script = record.get("script") or []
    scenes = record.get("scenes") or []
    findings: list[dict[str, Any]] = []

    def add(code: str, severity: str, message: str, target: str = "project") -> None:
        findings.append({"code": code, "severity": severity, "message": message, "target": target})

    concept_fields = [
        ("angle", "Sudut konsep", True),
        ("hook", "Hook atau pembuka", False),
        ("audience", "Target audiens", True),
        ("promise", "Janji/manfaat utama", True),
        ("format", "Format atau medium", True),
        ("differentiator", "Pembeda/orisinalitas", False),
        ("structure", "Struktur atau alur", False),
    ]
    concept_coverage = []
    missing_concept_fields = []
    for field, label, required in concept_fields:
        value = concept.get(field)
        present = isinstance(value, str) and bool(value.strip())
        concept_coverage.append({
            "field": field, "label": label, "present": present,
            "importance": "required" if required else "recommended",
        })
        if not present:
            missing_concept_fields.append(field)
            severity = "error" if field == "angle" else "warning"
            add(
                f"concept.{field}_missing", severity,
                f"{label} belum dirumuskan.", "concept",
            )
    if not concept.get("duration_seconds"):
        add(
            "concept.duration_missing", "warning",
            "Durasi target belum ditentukan; tetapkan bila format konten memerlukannya.",
            "concept",
        )
    concept_covered = sum(item["present"] for item in concept_coverage)
    concept_review = {
        "status": "needs_input" if missing_concept_fields else "covered",
        "coverage_percent": round(concept_covered * 100 / len(concept_coverage)),
        "covered_fields": concept_covered,
        "total_fields": len(concept_coverage),
        "missing_fields": missing_concept_fields,
        "fields": concept_coverage,
        "interpretation": (
            "Ukuran kelengkapan field, bukan penilaian kualitas kreatif atau prediksi performa."
        ),
    }
    if not script:
        add("script.empty", "warning", "Naskah belum memiliki bagian.", "script")
    else:
        for index, part in enumerate(script):
            if not part.get("text", "").strip():
                add("script.empty_section", "error", f"Bagian naskah {index + 1} kosong.", f"script:{index}")
    if not scenes:
        add("scenes.empty", "warning", "Belum ada scene/struktur produksi.", "scenes")

    target_duration = concept.get("duration_seconds")
    scene_duration = sum(int(scene.get("duration_seconds", 0)) for scene in scenes)
    if target_duration and scenes:
        tolerance = max(5, round(target_duration * 0.15))
        difference = abs(scene_duration - target_duration)
        if difference > tolerance:
            add("duration.mismatch", "warning",
                f"Total durasi scene {scene_duration} detik, target {target_duration} detik (selisih {difference} detik).",
                "scenes")

    used_research: set[str] = set()
    seen_beats: dict[tuple[str, str, str], int] = {}
    for index, scene in enumerate(scenes):
        target = f"scene:{index}"
        beat = (
            " ".join(str(scene.get("title", "")).casefold().split()),
            " ".join(str(scene.get("narration", "")).casefold().split()),
            " ".join(str(scene.get("visual_direction", "")).casefold().split()),
        )
        if beat[1] or beat[2]:
            if beat in seen_beats:
                add("scene.repeated_beat", "warning",
                    f"Isi scene ini identik dengan scene {seen_beats[beat] + 1}; periksa pengulangan yang tidak disengaja.",
                    target)
            else:
                seen_beats[beat] = index
        if not scene.get("narration", "").strip() and not scene.get("visual_direction", "").strip():
            add("scene.no_direction", "warning",
                f"{scene.get('title') or 'Scene ' + str(index + 1)} belum memiliki narasi maupun arahan visual.", target)
        used_research.update(scene.get("research_ids", []))
        for requirement_index, requirement in enumerate(scene.get("media_requirements", [])):
            assignment = requirement.get("asset_assignment")
            if assignment is None:
                add("media.unassigned_requirement", "warning",
                    f"Kebutuhan media '{requirement.get('description', 'tanpa deskripsi')}' belum dipasangkan dengan aset.",
                    f"{target}:media:{requirement_index}")
            else:
                if assignment not in scene.get("asset_ids", []):
                    add("media.assignment_not_linked", "warning",
                        f"Aset yang dipilih untuk '{requirement.get('description', 'kebutuhan media')}' belum ditautkan ke daftar aset scene.",
                        f"{target}:media:{requirement_index}")
                try:
                    get_asset(workspace_id, project_id, assignment)
                except WorkspaceError:
                    add("media.assignment_missing", "error",
                        f"Aset yang dipasangkan pada kebutuhan '{requirement.get('description', 'media')}' tidak ditemukan.",
                        f"{target}:media:{requirement_index}")
        for asset_id in scene.get("asset_ids", []):
            try:
                asset = get_asset(workspace_id, project_id, asset_id)
            except WorkspaceError:
                add("asset.missing", "error", f"Aset {asset_id} pada {scene.get('title') or target} tidak ditemukan.", target)
                continue
            rights = asset.get("rights_review") if isinstance(asset.get("rights_review"), dict) else {}
            state = str(rights.get("decision", asset.get("rights_state", "unknown"))).lower()
            if state in {"restricted", "not_permitted", "rejected"}:
                add("rights.restricted_asset", "error",
                    f"Aset {asset.get('title') or asset_id} memiliki status hak terbatas.", target)
            elif state not in {"verified", "public_domain", "approved", "permitted", "cleared"}:
                add("rights.unresolved_asset", "warning",
                    f"Hak penggunaan aset {asset.get('title') or asset_id} belum dinyatakan jelas.", target)

    for research_id in sorted(used_research):
        try:
            item = get_research_item(workspace_id, project_id, research_id)
        except WorkspaceError:
            add("research.missing", "error", f"Research {research_id} yang dipakai scene tidak ditemukan.", "research")
            continue
        if item.get("verdict") != "supported" or item.get("verification_state") != "verified":
            add("research.not_verified", "warning",
                f"Klaim '{item.get('claim', research_id)}' belum berstatus verified; verdict/assessment saja bukan verifikasi final.",
                f"research:{research_id}")

    errors = sum(item["severity"] == "error" for item in findings)
    warnings = sum(item["severity"] == "warning" for item in findings)
    return {
        "workspace_id": workspace_id, "project_id": project_id,
        "plan_id": record.get("id"), "revision": record.get("revision", 1),
        "status": "blocked" if errors else ("needs_review" if warnings else "ready"),
        "scene_duration_seconds": scene_duration,
        "target_duration_seconds": target_duration,
        "summary": {"errors": errors, "warnings": warnings, "checks": len(findings)},
        "concept_review": concept_review,
        "findings": findings,
        "notice": "Validasi struktural dan kelengkapan; bukan penilaian kebenaran fakta, legal clearance, atau persetujuan editorial.",
    }
