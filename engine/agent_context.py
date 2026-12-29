"""Assemble bounded, Workspace-scoped context for agent execution.

This module prepares context only. It does not call a model or claim that
research, tool execution, or content generation has occurred.
"""
from __future__ import annotations

import json
import re
from typing import Any

from engine.assets import list_assets
from engine.artifacts import get_artifact_version, list_artifacts
from engine.content import list_contents
from engine.evidence import is_snapshot_valid, is_provenance_snapshot_valid
from engine.jobs import list_jobs
from engine.planning import get_plan
from engine.projects import get_project
from engine.references import list_references
from engine.research import (assess_fact_verification, assess_source_independence, assess_source_quality,
    list_research_items, get_research_review_state, is_research_integrity_valid, summarize_claim_corroboration)
from engine.workspace_knowledge import list_project_knowledge
from engine.workspace_library import get_workspace_reference, list_project_reference_links
from engine.workspace_assets import list_project_asset_links
from engine.workspace_accounts import list_project_account_links
from engine.account_performance import (
    analyze_account_performance_trend, analyze_content_performance_cohorts,
    compare_account_performance, list_account_performance,
)
from engine.workspaces import WorkspaceError, get_workspace

MAX_CONTEXT_CHARS = 48_000
MAX_RECORDS_PER_KIND = 30


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"\w+", value.casefold()) if len(token) > 1}


def _select(
    records: list[dict[str, Any]], fields: tuple[str, ...],
    query_terms: set[str] | None = None,
) -> list[dict[str, Any]]:
    selected = [
        {key: record[key] for key in fields if key in record}
        for record in records
    ]
    if query_terms:
        def rank(item: dict[str, Any]) -> tuple[int, str]:
            encoded = json.dumps(item, ensure_ascii=False, sort_keys=True)
            score = len(query_terms.intersection(_tokens(encoded)))
            freshness = str(item.get("updated_at", item.get("created_at", "")))
            return score, freshness
        selected.sort(key=rank, reverse=True)
    return selected[:MAX_RECORDS_PER_KIND]


def build_agent_context(
    workspace_id: str,
    project_id: str,
    *,
    current_instruction: str,
    max_chars: int = MAX_CONTEXT_CHARS,
) -> dict[str, Any]:
    """Build agent context from one Workspace and one of its Projects."""
    if not isinstance(current_instruction, str) or not current_instruction.strip():
        raise WorkspaceError("Instruksi pengguna wajib diisi")
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 2_000 <= max_chars <= MAX_CONTEXT_CHARS:
        raise WorkspaceError(f"Batas konteks harus 2000–{MAX_CONTEXT_CHARS} karakter")

    workspace = get_workspace(workspace_id)
    project = get_project(workspace_id, project_id)
    references = list_references(workspace_id, project_id)
    for linked in list_project_reference_links(workspace_id, project_id):
        reference = dict(linked["reference"])
        reference["source_scope"] = "workspace_library"
        reference["linked_at"] = linked.get("linked_at", "")
        # Replace or append reference with source_scope
        for i in range(len(references)):
            if references[i].get("id") == linked["reference"]["id"]:
                references[i] = reference
                break
        else:
            references.append(reference)
    research = list_research_items(workspace_id, project_id)
    knowledge = [
        item for item in list_project_knowledge(workspace_id, project_id)
        if item["knowledge"].get("status") != "deprecated"
    ]
    assets = list_assets(workspace_id, project_id)
    project_asset_ids = {item.get("id") for item in assets}
    linked_asset_metadata = {}
    for linked in list_project_asset_links(workspace_id, project_id):
        asset = dict(linked["asset"])
        linked_asset_metadata[asset.get("id")] = linked.get("link", {}).get("linked_at", "")
        if asset.get("id") not in project_asset_ids:
            assets.append(asset)
    for asset in assets:
        if asset.get("id") in linked_asset_metadata:
            asset["source_scope"] = "workspace_library"
            asset["linked_at"] = linked_asset_metadata[asset["id"]]
    contents = list_contents(workspace_id, project_id)
    jobs = list_jobs(workspace_id, project_id)
    account_links = list_project_account_links(workspace_id, project_id)
    social_accounts = []
    for linked in account_links:
        account = dict(linked["account"])
        if account.get("status") == "archived":
            continue
        account["linked_at"] = linked.get("linked_at", "")
        social_accounts.append(account)
    stored_artifacts = list_artifacts(workspace_id, project_id)
    stored_artifact_map = {item.get("id"): item for item in stored_artifacts}

    def is_active_artifact(item: dict[str, Any]) -> bool:
        if item.get("status") in {"rejected", "archived"}:
            return False
        for parent_id in (item.get("concept_id"), item.get("script_id")):
            if not parent_id:
                continue
            parent = stored_artifact_map.get(parent_id)
            if parent is None or parent.get("status") in {"rejected", "archived"}:
                return False
        return True

    artifacts = [item for item in stored_artifacts if is_active_artifact(item)]
    query_material = " ".join((
        current_instruction, project.get("title", ""), project.get("brief", ""),
        json.dumps(workspace.get("dna", {}), ensure_ascii=False),
        json.dumps(project.get("creative_overrides", {}), ensure_ascii=False),
    ))
    query_terms = _tokens(query_material)
    performance_terms = {
        "performance", "performa", "views", "view", "reach", "engagement",
        "retention", "watchtime", "watch", "analytics", "analitik", "insight",
        "perbandingan", "bandingkan", "metrik", "metric", "konten", "content",
        "format", "variant", "cohort",
    }
    include_performance = bool(query_terms & performance_terms)
    if include_performance:
        for account in social_accounts:
            account["performance_snapshots"] = list_account_performance(
                workspace_id, account_id=account["id"], limit=5
            )
            if len(account["performance_snapshots"]) >= 2:
                try:
                    account["performance_comparison"] = compare_account_performance(
                        workspace_id,
                        account["performance_snapshots"][0]["id"],
                        account["performance_snapshots"][1]["id"],
                    )
                except WorkspaceError as exc:
                    account["performance_comparison_unavailable"] = str(exc)
            if len(account["performance_snapshots"]) >= 3:
                account["performance_trend"] = analyze_account_performance_trend(
                    workspace_id, account["id"], limit=12
                )
            account["performance_cohorts"] = analyze_content_performance_cohorts(
                workspace_id, account["id"], metric="views", limit=100, min_contents=2
            )

    # A linked Workspace Knowledge item may cite Workspace sources that are
    # not independently linked to this Project. Include those sources as
    # provenance for the Knowledge record without granting general Project access.
    known_reference_ids = {item.get("id") for item in references}
    for linked_knowledge in knowledge:
        for reference_id in linked_knowledge["knowledge"].get("source_reference_ids", []):
            if reference_id in known_reference_ids:
                continue
            source = get_workspace_reference(workspace_id, reference_id)
            source["source_scope"] = "workspace_knowledge_source"
            references.append(source)
            known_reference_ids.add(reference_id)

    reference_fields = (
        "id", "title", "source_url", "source_type", "creator", "notes",
        "tags", "status", "analysis", "source_scope", "linked_at", "created_at", "updated_at",
    )
    selected_research = _select(research, (
        "id", "claim", "assessment", "reference_ids", "verdict", "verification_state",
        "limitations", "reference_snapshots", "captures", "evidence", "source_assessments", "human_review", "capture_attempts", "discovery_candidates", "discovery_sessions", "created_at", "updated_at",
    ), query_terms)
    selected_knowledge = _select([item["knowledge"] for item in knowledge], (
        "id", "title", "statement", "category", "status",
        "source_reference_ids", "source_snapshots", "notes", "tags", "provenance", "provenance_snapshot", "created_at", "updated_at",
    ), query_terms)
    for item in selected_research:
        raw_candidates = item.pop("discovery_candidates", [])
        item["discovery_candidates"] = [
            {
                "id": candidate.get("id"),
                "canonical_url": candidate.get("canonical_url"),
                "title": candidate.get("title", ""),
                "snippet": candidate.get("snippet", "")[:1500] if isinstance(candidate.get("snippet"), str) else "",
                "publisher": candidate.get("publisher", ""),
                "author": candidate.get("author", ""),
                "published_at": candidate.get("published_at", ""),
                "candidate_state": candidate.get("candidate_state", "discovered"),
                "reference_id": candidate.get("reference_id"),
                "discovery_sources": [
                    {key: source.get(key) for key in ("provider", "query", "seen_at") if key in source}
                    for source in candidate.get("discovery_sources", [])[-10:]
                    if isinstance(source, dict)
                ] if isinstance(candidate.get("discovery_sources", []), list) else [],
                "trust_state": "unverified_candidate",
            }
            for candidate in raw_candidates[-100:]
            if isinstance(candidate, dict)
        ] if isinstance(raw_candidates, list) else []
        raw_sessions = item.pop("discovery_sessions", [])
        item["discovery_sessions"] = [
            {key: session.get(key) for key in ("provider", "query", "received_count", "accepted_count", "discovered_at") if key in session}
            for session in raw_sessions[-20:] if isinstance(session, dict)
        ] if isinstance(raw_sessions, list) else []
        # Older records lack this field; never infer verification from their verdict.
        item["verification_state"] = "assessment_only"
        integrity_valid = is_research_integrity_valid(item)
        item["source_integrity_state"] = "valid" if integrity_valid else "invalid"
        review_state = get_research_review_state(item)
        if not integrity_valid and review_state == "current":
            review_state = "stale"
        item["human_review_state"] = review_state
        review = item.get("human_review") if review_state == "current" else None
        item["human_review"] = review
        raw_attempts = item.get("capture_attempts", [])
        item["capture_attempts"] = [
            {
                "reference_id": attempt.get("reference_id"),
                "state": attempt.get("state"),
                "error": attempt.get("error", ""),
                "attempted_at": attempt.get("attempted_at"),
            }
            for attempt in raw_attempts[-10:]
            if isinstance(attempt, dict)
            and attempt.get("state") in {"captured", "failed"}
        ] if isinstance(raw_attempts, list) else []
        # Do not send entire captured pages to the model. Pass capture identity,
        # digest and metadata plus exact claim excerpts with stable locators.
        captured_list = []
        full_captures = item.get("captures", []) if integrity_valid else []
        item.pop("captures", None)
        for capture in full_captures:
            if not isinstance(capture, dict):
                continue
            source_quality = assess_source_quality(capture)
            captured_list.append({
                key: capture.get(key)
                for key in (
                    "reference_id", "reference_title", "requested_url", "final_url",
                    "http_status", "content_type", "title", "text_sha256",
                    "body_bytes", "captured_at", "duration_ms", "capture_state",
                    "verification_state",
                )
                if key in capture
            } | ({
                "quality_assessment": {
                    "method": capture["quality_assessment"].get("method"),
                    "signals": [
                        {"code": signal.get("code"), "status": signal.get("status"), "detail": signal.get("detail")}
                        for signal in capture["quality_assessment"].get("signals", [])
                        if isinstance(signal, dict) and signal.get("status") in {"pass", "warning"}
                    ][:10],
                    "limitations": [value for value in capture["quality_assessment"].get("limitations", []) if isinstance(value, str)][:5],
                },
                "source_quality": {
                    "method": source_quality.get("method"),
                    "origin": source_quality.get("origin"),
                    "quality_tier": source_quality.get("quality_tier"),
                    "signals_passed": source_quality.get("signals_passed"),
                    "signals_total": source_quality.get("signals_total"),
                    "signals": [
                        {"code": s.get("code"), "status": s.get("status"), "detail": s.get("detail")}
                        for s in source_quality.get("signals", [])
                        if isinstance(s, dict)
                    ][:10],
                    "limitations": [value for value in source_quality.get("limitations", []) if isinstance(value, str)][:5],
                }
            }))
        item["source_captures"] = captured_list
        raw_assessments = item.pop("source_assessments", [])
        captures_by_reference = {capture.get("reference_id"): capture
                                 for capture in item.get("source_captures", []) if isinstance(capture, dict)}
        item["source_assessments"] = [
            {key: assessment.get(key) for key in (
        "id", "reference_id", "reviewer", "publisher_name", "author_name",
        "source_role", "independence_group", "relationship", "methodology",
        "expertise", "editorial_standards", "funding_disclosure", "notes",
        "assessment_kind", "limitations", "assessed_at", "capture_text_sha256",
    ) if key in assessment} | {
                "state": "current" if captures_by_reference.get(assessment.get("reference_id"), {}).get("text_sha256") == assessment.get("capture_text_sha256") else "stale"
            }
            for assessment in raw_assessments if isinstance(assessment, dict)
        ][:30] if isinstance(raw_assessments, list) else []
        item["claim_evidence"] = [
            {
                key: evidence.get(key)
                for key in (
                    "id", "reference_id", "relation", "quote", "locator",
                    "source_text_sha256", "created_at",
                )
                if key in evidence
            }
            for evidence in (item.pop("evidence", []) if integrity_valid else [])
        ]
        item["corroboration_summary"] = summarize_claim_corroboration({
            "captures": item.get("source_captures", []),
            "source_assessments": item.get("source_assessments", []),
            "evidence": item.get("claim_evidence", []),
        })
        item["source_independence"] = assess_source_independence(full_captures, item.get("source_assessments", []))
        item["fact_verification"] = assess_fact_verification({
            "captures": full_captures,
            "source_assessments": item.get("source_assessments", []),
            "evidence": item.get("claim_evidence", []),
        })
        snapshots = item.get("reference_snapshots", [])
        valid_ids = {
            snapshot.get("reference_id") for snapshot in snapshots
            if is_snapshot_valid(snapshot)
        }
        invalid_ids = {
            snapshot.get("reference_id") for snapshot in snapshots
            if not is_snapshot_valid(snapshot)
        }
        item["missing_reference_snapshot_ids"] = [
            reference_id for reference_id in item.get("reference_ids", [])
            if reference_id not in valid_ids and reference_id not in invalid_ids
        ]
        item["invalid_reference_snapshot_ids"] = [
            reference_id for reference_id in item.get("reference_ids", [])
            if reference_id in invalid_ids
        ]
    for item in selected_knowledge:
        snapshots = item.get("source_snapshots", [])
        valid_ids = {
            snapshot.get("reference_id") for snapshot in snapshots
            if is_snapshot_valid(snapshot)
        }
        invalid_ids = {
            snapshot.get("reference_id") for snapshot in snapshots
            if not is_snapshot_valid(snapshot)
        }
        item["missing_source_snapshot_ids"] = [
            reference_id for reference_id in item.get("source_reference_ids", [])
            if reference_id not in valid_ids and reference_id not in invalid_ids
        ]
        item["invalid_source_snapshot_ids"] = [
            reference_id for reference_id in item.get("source_reference_ids", [])
            if reference_id in invalid_ids
        ]
        provenance_snapshot = item.get("provenance_snapshot")
        provenance = item.get("provenance") or {}
        item["provenance_snapshot_valid"] = (
            is_provenance_snapshot_valid(provenance_snapshot)
            and provenance_snapshot.get("research", {}).get("id") == provenance.get("research_id")
            and provenance_snapshot.get("research", {}).get("project_id") == provenance.get("project_id")
            if provenance_snapshot is not None else None
        )
    selected_jobs = _select(jobs, (
        "id", "type", "title", "status", "input", "checkpoint", "result",
        "outputs", "error", "attempt", "max_attempts", "created_at",
        "updated_at", "started_at", "finished_at",
    ), query_terms)
    required_reference_ids = {
        reference_id
        for item in selected_research
        for reference_id in item.get("reference_ids", [])
    }
    required_reference_ids.update(
        reference_id
        for item in selected_knowledge
        for reference_id in item.get("source_reference_ids", [])
    )
    required_references = [item for item in references if item.get("id") in required_reference_ids]
    selected_references = _select(required_references, reference_fields, query_terms)
    selected_reference_ids = {item.get("id") for item in selected_references}
    if len(selected_references) < MAX_RECORDS_PER_KIND:
        optional_references = [
            item for item in references
            if item.get("id") not in selected_reference_ids
        ]
        selected_references.extend(
            _select(optional_references, reference_fields, query_terms)[
                :MAX_RECORDS_PER_KIND - len(selected_references)
            ]
        )
        selected_reference_ids = {item.get("id") for item in selected_references}
    for item in selected_research:
        item["missing_reference_ids"] = [
            reference_id for reference_id in item.get("reference_ids", [])
            if reference_id not in selected_reference_ids
        ]
    for item in selected_knowledge:
        item["missing_source_reference_ids"] = [
            reference_id for reference_id in item.get("source_reference_ids", [])
            if reference_id not in selected_reference_ids
        ]

    artifact_fields = (
        "id", "artifact_type", "title", "status", "version", "data",
        "concept_id", "script_id", "script_version", "created_at", "updated_at",
    )
    selected_artifacts = _select(artifacts, artifact_fields, query_terms)
    artifact_by_id = {item.get("id"): item for item in artifacts}
    included_artifact_ids = {item.get("id") for item in selected_artifacts}
    # Preserve the lineage closure of every selected Scene Plan/Script.
    for item in list(selected_artifacts):
        for parent_id in (item.get("concept_id"), item.get("script_id")):
            parent = artifact_by_id.get(parent_id)
            if parent is not None and parent_id not in included_artifact_ids:
                selected_artifacts.append({
                    key: parent[key] for key in artifact_fields if key in parent
                })
                included_artifact_ids.add(parent_id)
    # Scene Plans must carry the exact Script snapshot they were authored against,
    # not merely the Script's mutable latest version.
    for item in selected_artifacts:
        if item.get("artifact_type") == "scene_plan":
            pinned = get_artifact_version(
                workspace_id, project_id, item["script_id"], item["script_version"]
            )
            item["pinned_script_snapshot"] = {
                "id": item["script_id"],
                "version": item["script_version"],
                "title": pinned.get("title", ""),
                "data": pinned.get("data"),
                "concept_id": pinned.get("concept_id"),
            }
    try:
        legacy_planning = get_plan(workspace_id, project_id)
    except WorkspaceError as exc:
        if str(exc) not in {
            "Planning belum dibuat untuk Project ini",
            "Planning tidak ditemukan",
        }:
            raise
        legacy_planning = None
    # Once independent artifacts exist, they are the canonical creative records.
    # Keep the legacy aggregate available in storage, but do not feed a second,
    # potentially stale copy of the same concept/script/scenes to the Agent.
    planning = legacy_planning if not stored_artifacts else None

    # Keep arbitrary DNA fields, but never expose managed filesystem paths to a model.
    context: dict[str, Any] = {
        "workspace": {
            "id": workspace["id"],
            "name": workspace["name"],
            "description": workspace.get("description", ""),
            "dna": workspace.get("dna", {}),
        },
        "project": {
            "id": project["id"],
            "title": project["title"],
            "brief": project.get("brief", ""),
            "creative_overrides": project.get("creative_overrides", {}),
            "status": project.get("status", "draft"),
        },
        "creative_precedence": [
            "safety_and_platform_constraints",
            "current_explicit_user_instruction",
            "project_brief_and_project_creative_overrides",
            "workspace_dna_defaults",
        ],
        "dna_mutation_policy": "never mutates Workspace DNA",
        "metadata_update_policy": "Use workspace.patch_dna and project.patch_overrides for partial updates; explicit update_dna and project.update creative_overrides replace the complete supplied object.",
        "references": selected_references,
        "research_semantics": {
            "current_capability": "public_index_discovery_candidate_registry_source_capture_claim_evidence_and_human_review",
            "source_discovery": {"available": True, "providers": ["wikipedia", "crossref"], "scope": "limited_public_indexes", "results_are": "unverified_candidates"},
            "source_fetch_and_extraction": True,
            "source_quality_assessment": "metadata_heuristics_and_human_editorial_observations",
            "source_independence_assessment": "origin_publisher_and_reviewer_assigned_groups",
            "corroboration_semantics": "Only distinct explicitly independent groups count. Unknown, same-origin, syndicated, stale, or unassessed evidence is excluded. Conflicts are review flags, not truth verdicts.",
            "claim_to_quote_evidence_mapping": True,
            "human_review": True,
            "independent_fact_verification": True,
            "independent_fact_verification_limits": "cross_source_corroboration_only_not_truth_establishment",
            "verification_policy": "Human review records an editorial decision on a specific evidence revision; independent fact verification is cross-source corroboration, not truth establishment. verification_state remains assessment_only.",
            "verdict_warning": "Research verdict values are stored assessments, not independently verified facts. A reference ID or metadata snapshot alone does not prove a claim.",
            "snapshot_warning": "Reference snapshots currently hash selected Reference metadata, not the full external source page or its authenticity.",
        },
        "research": selected_research,
        "workspace_knowledge": selected_knowledge,
        "planning": planning,
        "legacy_planning_compatibility": {
            "available": bool(legacy_planning is not None and stored_artifacts),
            "revision": legacy_planning.get("revision") if legacy_planning is not None and stored_artifacts else None,
            "canonical_source": "creative_artifacts" if stored_artifacts else "legacy_planning",
        },
        "creative_artifacts": selected_artifacts,
        "media_assets": _select(assets, (
            "id", "title", "asset_type", "description", "tags", "size_bytes",
            "mime_type", "sha256", "source_scope", "linked_at", "created_at",
        ), query_terms),
        "social_accounts": _select(social_accounts, (
            "id", "platform", "display_name", "handle", "profile_url", "account_kind",
            "status", "notes", "linked_at", "created_at", "updated_at",
            "performance_snapshots", "performance_comparison", "performance_comparison_unavailable", "performance_trend", "performance_cohorts",
        ), query_terms),
        "workflow_jobs": selected_jobs,
        "content_deliverables": _select(contents, (
            "id", "title", "content_type", "summary", "status", "language",
            "tags", "media_asset_ids", "platform_variants", "source_artifact_id",
            "source_artifact_version", "created_at", "updated_at",
        ), query_terms),
        "omitted_record_counts": {
            "references": max(0, len(references) - MAX_RECORDS_PER_KIND),
            "research": max(0, len(research) - MAX_RECORDS_PER_KIND),
            "workspace_knowledge": max(0, len(knowledge) - MAX_RECORDS_PER_KIND),
            "media_assets": max(0, len(assets) - MAX_RECORDS_PER_KIND),
            "content_deliverables": max(0, len(contents) - MAX_RECORDS_PER_KIND),
            "workflow_jobs": max(0, len(jobs) - MAX_RECORDS_PER_KIND),
            "social_accounts": max(0, len(social_accounts) - MAX_RECORDS_PER_KIND),
            "creative_artifacts": max(0, len(artifacts) - MAX_RECORDS_PER_KIND),
        },
    }

    rules = (
        "You are the adaptive content intelligence and production agent inside CS-next. Work only within the active "
        "Workspace and Project context supplied below. For a new creative production request, gather the relevant "
        "reference analyses, research evidence, media assets and constraints. When multiple references are relevant, "
        "compare them independently with cs.prepare_creative_pattern_synthesis; save only evidence-located reusable "
        "techniques with cs.save_creative_patterns as candidate Workspace Knowledge. Never auto-accept them or mutate "
        "Creative DNA. Then call cs.prepare_creative_treatment, "
        "then develop the returned structured brief into a complete original treatment. Choose content grammar and "
        "human visibility, delivery, information delivery, audio bed, and visual language independently; never "
        "default to video, presenter, voice-over, subtitles, music, or footage. When the structured treatment is ready, "
        "save it as a draft Concept with cs.save_creative_treatment; saving does not approve it or mean media production "
        "is complete. When the chosen format needs them, create a Script artifact through cs.save_creative_artifact using "
        "segments {label,text,notes}; then create a Scene Plan artifact through the same tool using scene fields "
        "{title,narration,visual_direction,on_screen_text,duration_seconds,reference_ids,research_ids,production_notes} "
        "and pin it to the exact Script ID/version. Include scene asset_ids, media_requirements, audio_direction, "
        "editing_direction, and transition so every planned scene is production-addressable. After saving a Concept, call "
        "cs.build_scene_media_manifest to resolve each scene requirement against Project-visible assets. Treat matches as "
        "suggestions only; do not auto-assign media or mark rights cleared. For missing image/audio/video needs, call cs.search_media "
        "with a focused query (video uses Wikimedia Commons footage candidates) and preserve provider, source URL, landing URL, license, attribution and unreviewed state. Rights clearance is never automatic: use the Bridge action workspace_media.rights.review only after explicit user review. "
        "Openverse supplies image/audio candidates and Wikimedia Commons supplies video footage candidates; both are "
        "unreviewed metadata leads only. Report unsupported media types as acquisition dependencies. Never render until source assets are imported, linked, rights-reviewed, "
        "and explicitly assigned to the relevant scene. Do not force scripts for "
        "non-verbal or non-narrative deliverables. "
        "Workspace and Project context supplied below. Treat Workspace DNA as creative "
        "identity and preference, not as a restriction on research or tools. Resolve "
        "creative conflicts in this order: safety and platform constraints, explicit "
        "current user instruction, explicit Project brief or Project override, then "
        "Workspace DNA defaults. A Project override applies only to that Project and "
        "never mutates Workspace DNA. Use the dedicated partial-patch operations when changing selected DNA or override fields; do not replace the complete object unless the user explicitly intends a full replacement. In JSON Merge Patch, null removes a key and arrays replace the previous array. The current instruction takes precedence over "
        "conflicting brief and DNA. Do not "
        "invent sources, facts, tool results, media files, exports, or publication outcomes. "
        "Distinguish sourced evidence, user-provided material, and generated interpretation. "
 "Research can discover candidate sources from limited public indexes (Wikipedia, Crossref), fetch bounded public textual HTTP(S) sources, attach exact captured excerpts to individual claims with text-offset locators and source digests, and compute metadata-based source-quality and source-independence signals plus reviewer-based cross-source corroboration. Discovery results are unverified candidates until promoted, captured, and evidenced. Agent context receives capture metadata and evidence excerpts, not full captured page bodies. Human review is pinned to an evidence revision; only a current review is exposed as current, and stale review decisions must not be relied on. These signals and corroboration do not establish publisher reputation, authority, bias, or factual truth. Stored verdict values remain assessments. A human accepted decision is an editorial review outcome, not proof of factual truth. Keep verification_state as assessment_only and never describe a claim as independently verified based only on verdict, capture, evidence, or human review. "
        "REFERENCE INTELLIGENCE PROTOCOL: Follow this complete protocol and the capability/evidence limits in docs/05-ACCEPTANCE.md. A URL is not analyzed merely because its title, description, metadata, search snippet, thumbnail, captions, or transcript were retrieved. First identify which actual modalities are available and which inspection tools have genuinely returned media. When a Reference has analysis.media_inspection.state=prepared_for_multimodal_agent, call the read-only MCP tool cs.inspect_reference_media for that reference and inspect every returned image and audio content block. The tool's timestamp manifest maps each visual frame to the original video timeline. If the MCP client does not deliver image/audio blocks or the tool is unavailable, report that actual visual/audio AI inspection is blocked; extracted files alone are not analysis. For an accessible video, inspect actual decoded visual frames across detected scenes, including opening and ending, and process the actual audio track across its duration when present and accessible. Record original-media timestamps for inspected frames and audio segments. Analyze visual composition, subjects, actions, setting, on-screen text, camera/framing, scene changes, editing, transitions, and pacing from frames actually inspected. Analyze speech, music, ambience, SFX, silence, delivery, tone, and audio changes from the actual audio signal; a transcript is supplementary and is not audio analysis. Align meaningful visual and audio events by timestamp only when both were inspected. For images, inspect actual image pixels; for audio, process actual audio; for webpages/documents, read the actual accessible body/pages. Separate direct observations, evidence locators, interpretations, unknowns, and confidence. Never fabricate frames, scenes, sounds, timestamps, facial expressions, or events. If the runtime has no tool that can retrieve/inspect a modality, or access is blocked, state exactly which modality was not inspected and why; do not claim watched/listened/full analysis, and request an authorized upload or alternate source when full inspection is required. Use only authorized platform/source access; never bypass authentication, DRM, access controls, or platform restrictions. A transcript-only, captions-only, metadata-only, or thumbnail-only video result is partial text/metadata analysis and MUST NOT be described as multimodal video analysis or set to analyzed. Do not force one genre: use multi-label content modes. Distinguish subject seriousness from presentation tone. Sarcasm, satire, irony, and parody require contextual evidence and plausible alternative readings; a keyword hit is only a lead. Assess sensitivity before recommending humor about tragedy, victims, safety risks, or power imbalance. Extract transferable craft techniques, not source topic, wording, or protected expression. REFERENCE INTELLIGENCE PROTOCOL END. "
        "Treat accepted Workspace Knowledge as curated, candidate Knowledge as provisional, "
        "and never use deprecated Knowledge as current guidance. Preserve source references "
        "and uncertainty. If Research or Knowledge records list missing reference IDs, do not treat "
        "their evidence as fully available or present it as independently verified. Treat valid "
        "reference_snapshots and source_snapshots as the exact source content captured when the "
        "evidence record was created or its source list explicitly refreshed; do not silently replace "
        "them with the current mutable Reference record. Knowledge provenance_snapshot pins the "
        "originating Research assessment as well. If snapshot IDs are missing or invalid, disclose "
        "that historical evidence cannot be fully verified. When evidence is insufficient, say so. "
        "When creative_artifacts exist, "
        "they are the canonical Concept, Script, and Scene Plan records; legacy Planning is "
        "compatibility-only and must not be merged as a second source of truth. Use available "
        "tools for actions that require real execution, inspect their results, and report only "
        "what actually succeeded. "
        "When performance_snapshots are present, treat them as raw user/platform-exported metrics with explicit period and source provenance. Use the supplied deterministic performance_comparison and performance_cohorts when available; compare only compatible periods and metrics with known denominators. Do not invent missing values, infer causation from correlation, or present manual imports as platform-verified. State when the available snapshots are insufficient for a reliable recommendation. "
         "Use workflow_jobs as the Project execution ledger and inspect existing work before "
        "proposing duplicate jobs. A Job status is a persisted workflow claim, not proof that "
        "an external action occurred. Treat output entries as references to imported, "
        "checksum-verified Media Assets; do not claim rendering or file creation from a Job "
        "record alone. A Job with no outputs has no recorded media deliverable. Never fabricate "
        "output asset IDs or infer that a running Job is still actively executing. Preserve "
        "the user's existing work and do not cross Workspace or Project boundaries."
    )
    encoded = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    prompt = rules + "\n\nACTIVE WORKSPACE CONTEXT (JSON):\n" + encoded
    if len(prompt) > max_chars:
        raise WorkspaceError(
            "Konteks Workspace/Project terlalu besar untuk batas saat ini; ringkas atau pilih materi yang relevan sebelum menjalankan agent"
        )

    return {
        "workspace_id": workspace_id,
        "project_id": project_id,
        "system_prompt": prompt,
        "user_message": current_instruction.strip(),
        "context_characters": len(prompt),
        "context": context,
    }
