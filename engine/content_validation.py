"""Deterministic structural validation for Conversation content artifacts.

This module checks completeness and internal consistency only. It does not verify
facts, assess legal rights, or certify creative quality.
"""
from __future__ import annotations

import json
from typing import Any

from engine.workspaces import WorkspaceError

_MAX_BYTES = 256_000


def validate_content_payload(artifact_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(artifact_type, str) or artifact_type not in {
        "brief", "concept", "script", "scene_plan", "research_synthesis",
        "media_plan", "edit_plan", "delivery_package", "qc_report", "other",
    }:
        raise WorkspaceError("Jenis artifact tidak didukung untuk validasi")
    if not isinstance(payload, dict):
        raise WorkspaceError("Payload harus berupa objek")
    try:
        encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        raise WorkspaceError("Payload harus berupa JSON valid") from None
    if len(encoded.encode("utf-8")) > _MAX_BYTES:
        raise WorkspaceError("Payload melebihi batas 256 KB")

    checks: list[dict[str, str]] = []

    def add(check_id: str, status: str, detail: str) -> None:
        checks.append({"id": check_id, "status": status, "detail": detail})

    def present(*keys: str) -> bool:
        return any(
            key in payload and payload[key] not in (None, "", [], {})
            for key in keys
        )

    if artifact_type == "brief":
        fields = {
            "objective": ("objective", "goal", "purpose"),
            "audience": ("audience", "target_audience"),
            "format": ("format", "content_type", "deliverable_type"),
            "channel": ("channel", "platform"),
        }
        missing = [label for label, keys in fields.items() if not present(*keys)]
        add("brief.required_context", "pass" if not missing else "warning",
            "Konteks inti brief tersedia." if not missing else "Belum diisi: " + ", ".join(missing) + ".")
    elif artifact_type == "concept":
        has_concepts = isinstance(payload.get("concepts"), list) and bool(payload["concepts"])
        has_single = present("title", "name") and present("angle", "hook", "summary", "logline")
        add("concept.definition", "pass" if has_concepts or has_single else "warning",
            "Konsep memiliki arah yang dapat ditinjau." if has_concepts or has_single else
            "Tambahkan daftar concepts atau title beserta angle, hook, summary, atau logline.")
    elif artifact_type == "script":
        sections = payload.get("sections", payload.get("scenes", payload.get("blocks")))
        valid = isinstance(sections, list) and bool(sections) and all(
            isinstance(item, dict) and any(
                isinstance(item.get(key), str) and item[key].strip()
                for key in ("text", "content", "dialogue", "voice_over", "narration")
            ) for item in sections
        )
        valid = valid or (isinstance(payload.get("text"), str) and bool(payload["text"].strip()))
        add("script.content", "pass" if valid else "warning",
            "Naskah memiliki isi yang dapat ditinjau." if valid else
            "Tambahkan text atau sections/scenes/blocks berisi text, dialogue, voice_over, atau narration.")
    elif artifact_type == "scene_plan":
        scenes = payload.get("scenes", payload.get("shots"))
        valid = isinstance(scenes, list) and bool(scenes) and all(isinstance(item, dict) for item in scenes)
        add("scene_plan.structure", "pass" if valid else "error",
            "Daftar scene/shot tersedia." if valid else "Scene plan harus memiliki array scenes atau shots berisi objek.")
        if valid:
            missing_visual = sum(
                not any(isinstance(scene.get(key), str) and scene[key].strip()
                        for key in ("visual", "description", "action", "shot"))
                for scene in scenes
            )
            add("scene_plan.visual_detail", "pass" if missing_visual == 0 else "warning",
                "Semua scene memiliki deskripsi visual." if missing_visual == 0 else
                f"{missing_visual} scene belum memiliki visual/description/action/shot.")
    elif artifact_type == "research_synthesis":
        claims = payload.get("claims", payload.get("facts", []))
        if isinstance(claims, list) and claims:
            unsupported = sum(
                not isinstance(item, dict) or not any(item.get(key) for key in
                    ("evidence_ids", "source_ids", "sources", "citations"))
                for item in claims
            )
            add("research.claim_traceability", "pass" if unsupported == 0 else "warning",
                "Setiap klaim mencantumkan referensi bukti." if unsupported == 0 else
                f"{unsupported} klaim belum memiliki tautan bukti yang dicatat.")
        else:
            add("research.claims", "warning", "Belum ada claims/facts terstruktur untuk diperiksa.")
    elif artifact_type in {"media_plan", "edit_plan"}:
        items = payload.get("assets", payload.get("clips", payload.get("media", [])))
        add("media.items", "pass" if isinstance(items, list) and bool(items) else "warning",
            "Daftar media tersedia." if isinstance(items, list) and bool(items) else
            "Belum ada daftar assets/clips/media.")
        if isinstance(items, list) and items:
            def has_rights_evidence(item: Any) -> bool:
                if not isinstance(item, dict):
                    return False
                status = str(item.get("rights_status", item.get("license_status", "unknown"))).lower()
                documented = any(
                    isinstance(item.get(key), str) and item[key].strip()
                    for key in ("license_url", "rights_evidence_url", "rights_evidence", "ownership_note")
                )
                return status in {"cleared", "licensed", "public_domain", "user_owned"} and documented

            unresolved = sum(not has_rights_evidence(item) for item in items)
            add("media.rights_review", "pass" if unresolved == 0 else "warning",
                "Setiap item memiliki status dan referensi bukti yang dicatat; bukti tetap perlu ditinjau." if unresolved == 0 else
                f"{unresolved} item belum memiliki status hak dan referensi bukti yang memadai. Validasi ini bukan clearance hukum.")
    elif artifact_type == "delivery_package":
        add("delivery.outputs", "pass" if present("outputs", "files", "deliverables", "media") else "warning",
            "Paket mencantumkan output." if present("outputs", "files", "deliverables", "media") else
            "Paket belum mencantumkan outputs/files/deliverables/media.")
        add("delivery.metadata", "pass" if present("title", "description", "metadata") else "warning",
            "Metadata publikasi tersedia." if present("title", "description", "metadata") else
            "Tambahkan title, description, atau metadata yang relevan.")
    else:
        add("payload.object", "pass", "Payload JSON valid.")

    target = payload.get("target_duration_seconds", payload.get("duration_seconds"))
    items = payload.get("scenes", payload.get("shots"))
    if isinstance(target, (int, float)) and not isinstance(target, bool) and target > 0 and isinstance(items, list) and items:
        durations = [
            item.get("duration_seconds") for item in items
            if isinstance(item, dict) and isinstance(item.get("duration_seconds"), (int, float))
            and not isinstance(item.get("duration_seconds"), bool)
        ]
        if len(durations) == len(items):
            total = sum(durations)
            tolerance = max(2.0, float(target) * 0.10)
            status = "pass" if abs(total - float(target)) <= tolerance else "warning"
            add("timing.total_duration", status,
                f"Total durasi scene {total:g} detik; target {float(target):g} detik.")
        else:
            add("timing.scene_duration", "warning", "Durasi belum tersedia untuk semua scene.")
    elif target is not None and (not isinstance(target, (int, float)) or isinstance(target, bool) or target <= 0):
        add("timing.target_duration", "error", "Target durasi harus berupa angka positif.")

    errors = sum(item["status"] == "error" for item in checks)
    warnings = sum(item["status"] == "warning" for item in checks)
    status = "invalid" if errors else ("needs_review" if warnings else "ready_for_review")
    return {
        "validation_version": 1,
        "artifact_type": artifact_type,
        "status": status,
        "summary": {"checks": len(checks), "errors": errors, "warnings": warnings},
        "checks": checks,
        "limitations": [
            "Pemeriksaan ini bersifat struktural dan deterministik.",
            "Tidak memverifikasi kebenaran fakta, kualitas kreatif, hak cipta, atau legalitas lisensi.",
            "Status ready_for_review bukan persetujuan final dan tetap memerlukan pemeriksaan pengguna.",
        ],
    }
