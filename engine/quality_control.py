"""Consolidated, evidence-aware Project QC report for CS-next.

The report combines deterministic checks with explicit manual-review gates.
It never treats metadata as proof of factual truth, visual quality, or media rights.
"""
from __future__ import annotations

import json
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

from engine.assets import get_asset
from engine.captions import list_edit_captions
from engine.editing import get_edit_project
from engine.planning import validate_plan
from engine.projects import _project_dir, get_project
from engine.research import get_research_review_state, list_research_items
from engine.render import verify_timeline_render
from engine.render_queue import list_render_jobs
from engine.workspaces import WorkspaceError, _now, get_workspace


def _qc_root(workspace_id: str, project_id: str) -> Path:
    project_dir = _project_dir(workspace_id, project_id)
    root = project_dir / "qc_reports"
    if root.is_symlink():
        raise WorkspaceError("Direktori QC tidak aman")
    root.mkdir(mode=0o700, exist_ok=True)
    if not root.is_dir() or root.resolve(strict=True).parent != project_dir.resolve(strict=True):
        raise WorkspaceError("Lokasi laporan QC tidak aman")
    return root.resolve(strict=True)


def _write_report(root: Path, report: dict[str, Any]) -> None:
    target = root / (report["id"] + ".json")
    fd = None
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".qc-", suffix=".tmp", dir=root)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            fd = None
            json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        temporary = None
    except (OSError, TypeError, ValueError, RecursionError) as exc:
        raise WorkspaceError("Gagal menyimpan laporan QC") from exc
    finally:
        if fd is not None:
            os.close(fd)
        if temporary is not None:
            try:
                os.unlink(temporary)
            except OSError:
                pass


def build_project_qc_report(
    workspace_id: str,
    project_id: str,
    *,
    edit_project_id: str | None = None,
    render_id: str | None = None,
) -> dict[str, Any]:
    """Build and persist one consolidated report for the current Project state."""
    get_project(workspace_id, project_id)
    workspace = get_workspace(workspace_id)
    try:
        plan_report = validate_plan(workspace_id, project_id)
    except WorkspaceError as exc:
        plan_report = {
            "status": "blocked",
            "summary": {"errors": 1, "warnings": 0, "checks": 1},
            "findings": [{
                "severity": "error", "code": "planning.missing",
                "message": str(exc),
            }],
            "concept_review": {},
        }
    findings = list(plan_report.get("findings", []))
    research_rows = list_research_items(workspace_id, project_id)
    research = {
        "claims": len(research_rows),
        "verified_with_current_review": 0,
        "needs_review": 0,
        "stale_review": 0,
        "without_evidence": 0,
        "items": [],
    }
    for item in research_rows:
        evidence = item.get("evidence") if isinstance(item.get("evidence"), list) else []
        review = get_research_review_state(item)
        human = item.get("human_review") if isinstance(item.get("human_review"), dict) else {}
        accepted = review == "current" and human.get("decision") == "accepted"
        if accepted:
            research["verified_with_current_review"] += 1
        elif review == "stale":
            research["stale_review"] += 1
        else:
            research["needs_review"] += 1
        if not evidence:
            research["without_evidence"] += 1
        research["items"].append({
            "id": item.get("id", ""),
            "claim": str(item.get("claim", ""))[:300],
            "verification_state": item.get("verification_state", "unverified"),
            "review_state": review,
            "evidence_count": len(evidence),
            "human_decision": human.get("decision", ""),
        })

    edit = None
    captions: dict[str, Any] = {"available": False, "cue_count": 0, "findings": []}
    referenced_ids: set[str] = set()
    if edit_project_id:
        edit = get_edit_project(workspace_id, project_id, edit_project_id)
        data = edit.get("data") if isinstance(edit.get("data"), dict) else {}
        for track in data.get("tracks", []):
            if not isinstance(track, dict):
                continue
            for clip in track.get("clips", []):
                if isinstance(clip, dict) and isinstance(clip.get("asset_id"), str):
                    referenced_ids.add(clip["asset_id"])
        caption_data = list_edit_captions(workspace_id, project_id, edit_project_id)
        rows = caption_data.get("captions", [])
        captions = {"available": True, "cue_count": len(rows), "findings": []}
        previous_end = -1
        duration = int(data.get("duration_ms", 0) or 0)
        for index, cue in enumerate(rows, start=1):
            start = cue.get("start_ms")
            end = cue.get("end_ms")
            text = cue.get("text")
            if not isinstance(text, str) or not text.strip():
                captions["findings"].append({"severity": "error", "code": "caption.empty", "cue": index})
            if not isinstance(start, int) or not isinstance(end, int) or start < 0 or end <= start or end > duration:
                captions["findings"].append({"severity": "error", "code": "caption.invalid_timing", "cue": index})
            elif start < previous_end:
                captions["findings"].append({"severity": "warning", "code": "caption.overlap", "cue": index})
            if isinstance(end, int):
                previous_end = max(previous_end, end)

    rights = {"referenced_assets": len(referenced_ids), "restricted": 0, "unknown_or_unresolved": 0, "checked": []}
    for asset_id in sorted(referenced_ids):
        asset = get_asset(workspace_id, project_id, asset_id, verify_file=True)
        state = str(asset.get("rights_state", "unknown"))
        if state in {"restricted", "not_permitted"}:
            rights["restricted"] += 1
            findings.append({"severity": "error", "code": "rights.restricted", "message": f"Media {asset.get('title', asset_id)} dibatasi atau tidak diizinkan."})
        elif state not in {"verified", "approved", "public_domain"}:
            rights["unknown_or_unresolved"] += 1
            findings.append({"severity": "warning", "code": "rights.unresolved", "message": f"Status hak media {asset.get('title', asset_id)} belum jelas."})
        rights["checked"].append({
            "asset_id": asset_id, "title": asset.get("title", ""),
            "rights_state": state, "sha256": asset.get("sha256", ""),
            "file_verified": True,
        })

    render = {"available": False, "verified": False, "qc": {}, "manual_visual_review_required": True}
    selected_render_id = render_id
    if not selected_render_id and edit_project_id:
        for job in list_render_jobs(workspace_id, project_id, edit_project_id=edit_project_id, limit=30):
            if job.get("status") == "completed" and isinstance(job.get("render_id"), str):
                selected_render_id = job["render_id"]
                break
            output = job.get("output") if isinstance(job.get("output"), dict) else {}
            candidate = output.get("render_id")
            if job.get("status") == "completed" and isinstance(candidate, str):
                selected_render_id = candidate
                break
    if selected_render_id:
        verified = verify_timeline_render(workspace_id, project_id, selected_render_id)
        render = {
            "available": True,
            "render_id": selected_render_id,
            "verified": bool(verified.get("verified")),
            "stale": bool(verified.get("stale")),
            "qc": verified.get("qc") if isinstance(verified.get("qc"), dict) else {},
            "manual_visual_review_required": True,
        }
        if not render["verified"]:
            findings.append({"severity": "error", "code": "render.integrity_failed", "message": "Integritas atau verifikasi hasil render belum lulus."})
        if render["stale"]:
            findings.append({"severity": "warning", "code": "render.stale", "message": "Hasil render berasal dari revisi timeline yang lebih lama."})
        qc = render["qc"]
        if qc.get("audio_clipping") is True:
            findings.append({"severity": "error", "code": "audio.clipping", "message": "QC render mendeteksi clipping audio."})

    dna = workspace.get("dna") if isinstance(workspace.get("dna"), dict) else {}
    dna_rules = dna.get("rules", []) if isinstance(dna.get("rules"), list) else []
    dna_review = {
        "rule_count": len(dna_rules),
        "rules": dna_rules[:100],
        "state": "manual_review_required" if dna_rules else "no_structured_rules",
        "note": "Aturan DNA berbentuk teks tidak dinilai otomatis sebagai patuh/tidak patuh; pemilik harus meninjau hasil terhadap DNA Workspace.",
    }
    plan_errors = int((plan_report.get("summary") or {}).get("errors", 0))
    plan_warnings = int((plan_report.get("summary") or {}).get("warnings", 0))
    errors = plan_errors + sum(1 for item in findings if item.get("severity") == "error" and not str(item.get("code", "")).startswith("planning."))
    warnings = plan_warnings + sum(1 for item in findings if item.get("severity") == "warning" and not str(item.get("code", "")).startswith("planning."))
    manual_checks = ["workspace_dna", "visual_quality", "factual_truth_and_source_context", "caption_sync_with_audio"]
    status = "blocked" if errors else "needs_owner_review"
    report = {
        "kind": "csnext_project_qc_report",
        "id": str(uuid.uuid4()),
        "workspace_id": workspace_id,
        "project_id": project_id,
        "edit_project_id": edit.get("id") if edit else None,
        "edit_revision": edit.get("revision") if edit else None,
        "render_id": selected_render_id,
        "created_at": _now(),
        "status": status,
        "summary": {"errors": errors, "warnings": warnings, "manual_checks_required": len(manual_checks)},
        "planning": plan_report,
        "concept_review": plan_report.get("concept_review", {}),
        "research": research,
        "media_rights": rights,
        "captions": captions,
        "render": render,
        "workspace_dna": dna_review,
        "manual_checks_required": manual_checks,
        "findings": findings,
        "limitations": [
            "Sumber dan kutipan yang tercatat bukan jaminan kebenaran mutlak.",
            "Metadata hak pakai bukan pengganti bukti lisensi/izin yang sah.",
            "QC teknis tidak menggantikan pemeriksaan visual dan sinkronisasi audio-caption oleh manusia.",
        ],
    }
    root = _qc_root(workspace_id, project_id)
    _write_report(root, report)
    return report
