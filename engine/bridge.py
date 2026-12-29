"""Authenticated loopback HTTP bridge for the Android CS-next client.

The bridge exposes existing local domain operations; it does not pretend to
provide AI generation, media rendering, or remote publishing.
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import os
import re
import tempfile
from urllib.parse import parse_qs, urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from engine.agent_context import build_agent_context
from engine.planning_migration import migrate_legacy_planning
from engine.artifacts import (
    create_artifact, get_artifact, get_artifact_version, list_artifact_versions,
    list_artifacts, restore_artifact_version, transition_artifact, update_artifact,
)
from engine.jobs import (create_job, get_job, list_jobs, transition_job, complete_job_with_outputs, claim_job, heartbeat_job, finish_claimed_job, recover_expired_job)
from engine.runtime_settings import (
    create_runtime_setting, delete_runtime_setting, get_runtime_setting,
    get_selected_runtime_setting, list_runtime_settings, select_runtime_setting,
    update_runtime_setting,
)
from engine.assets import MAX_ASSET_BYTES, get_asset, list_assets, open_asset_stream
from engine.conversation_attachments import MAX_ATTACHMENT_BYTES, import_conversation_attachment, read_attachment_text
from engine.gallery import list_gallery_items
from engine.workspace_accounts import (
    create_workspace_account, get_workspace_account, list_workspace_accounts,
    update_workspace_account, link_account_to_project, unlink_account_from_project,
    list_project_account_links,
)
from engine.account_performance import (
    analyze_account_performance_trend, analyze_content_performance_cohorts, compare_account_performance,
    get_account_performance, list_account_performance,
    record_account_performance,
)
from engine.workspace_assets import (
    get_workspace_asset, import_workspace_asset, list_workspace_assets,
    link_asset_to_project, unlink_asset_from_project, review_workspace_asset_rights,
)
from engine.workspace_knowledge import (
    create_workspace_knowledge, get_workspace_knowledge, list_workspace_knowledge,
    update_workspace_knowledge, link_knowledge_to_project,
    unlink_knowledge_from_project, list_project_knowledge,
)
from engine.content import (
    add_publication, create_content, get_content, list_contents,
    update_content, update_publication,
)
from engine.publication_package import prepare_manual_publication
from engine.export_package import (
    create_archive_export, create_handoff_export, create_text_export, open_export_file,
    verify_archive_export, verify_handoff_export, verify_text_export,
)
from engine.render import render_edit_project, render_media, verify_render, verify_timeline_render
from engine.render_queue import (
    cancel_render_job, get_render_job, list_render_jobs, retry_render_job, submit_render_job,
)
from engine.variants import (
    create_platform_variant, get_platform_variant, list_platform_presets,
    list_platform_variants, verify_platform_variant,
)
from engine.captions import export_edit_srt, generate_captions, list_edit_captions
from engine.editing import (
    add_edit_clip, add_edit_track, archive_edit_project, compare_edit_revisions, create_edit_project,
    get_edit_project, get_edit_revision, list_edit_projects, list_edit_revisions, move_edit_clip,
    build_edit_project_from_plan, list_scene_plan_builds, plan_adaptive_edit,
    remove_edit_clip, restore_edit_revision, split_edit_clip, trim_edit_clip,
    update_edit_clip, update_edit_project, update_edit_track,
    _UNSET,
)
from engine.planning import (
    create_plan, get_plan, get_plan_revision, list_plan_revisions,
    restore_plan_revision, save_plan, update_plan,
)
from engine.projects import create_project, get_project, list_projects, update_project, patch_project_creative_overrides
from engine.references import create_reference, get_reference, list_references, update_reference
from engine.reference_intelligence import analyze_reference_text, build_reference_analysis_prompt
from engine.creative_intelligence import (
    build_adaptive_treatment_prompt, validate_adaptive_treatment, save_adaptive_treatment,
    build_creative_pattern_synthesis_prompt, save_creative_pattern_knowledge,
    build_creative_workflow_step_prompt, build_scene_media_manifest, build_starter_workflow_fallback,
    build_starter_workflow_prompt, get_creative_workflow,
)
from engine.media_source_capture import capture_reference_media
from engine.workspace_library import (
    create_workspace_reference, get_workspace_reference, list_workspace_references, list_project_reference_links,
    link_reference_to_project, unlink_reference_from_project, update_workspace_reference,
)
from engine.research_discovery import search_public_sources, search_media_sources
from engine.research import (
    create_research_item, get_research_item, list_research_items,
    update_research_item, capture_research_source, record_research_discovery,
    promote_research_discovery_candidate, add_claim_evidence,
    review_research_evidence, assess_research_source,
)
from engine.workspaces import (
    WorkspaceError, create_workspace, get_workspace, list_workspaces,
    update_workspace_dna, patch_workspace_dna,
)
from engine.conversations import (
    append_message, create_conversation, get_conversation, list_conversations,
    update_conversation,
)
from engine.agent_runtime import respond_to_conversation
from engine.conversation_work import (
    create_conversation_artifact, create_conversation_job,
    get_conversation_artifact, get_conversation_job,
    list_conversation_artifacts, list_conversation_jobs,
    transition_conversation_job, update_conversation_artifact,
)

MAX_BODY_BYTES = 256 * 1024

CAPABILITIES = {
    "domain_operations": [
        "conversation.list", "conversation.create", "conversation.get", "conversation.message.append", "conversation.update",
        "conversation.job.create", "conversation.job.list", "conversation.job.get", "conversation.job.transition", "agent.retry",
        "conversation.artifact.create", "conversation.artifact.list", "conversation.artifact.get", "conversation.artifact.update", "agent.respond",
        "workspace.list", "workspace.create", "workspace.get", "workspace.update_dna", "workspace.patch_dna",
        "project.list", "project.create", "project.get", "project.update", "project.patch_overrides",
        "reference.list", "reference.create", "reference.get", "reference.update", "reference.analyze_text", "reference.capture_media",
        "workspace_reference.list", "workspace_reference.create", "workspace_reference.get", "workspace_reference.update",
        "project.reference.link", "project.reference.unlink",
        "workspace_knowledge.list", "workspace_knowledge.create", "workspace_knowledge.get", "workspace_knowledge.update",
        "project.knowledge.list", "project.knowledge.link", "project.knowledge.unlink",
        "research.list", "research.create", "research.get", "research.update",
        "research.discovery.search", "media.discovery.search", "research.discovery.record", "research.discovery.promote", "research.capture_source", "research.source.assess", "research.evidence.add", "research.evidence.review",
        "planning.get", "planning.create", "planning.update", "planning.save",
        "creative.treatment.prepare", "creative.treatment.validate", "creative.treatment.save",
        "creative.patterns.prepare", "creative.patterns.save", "creative.media_manifest", "creative.workflow.get",
        "creative.workflow.prepare_step", "creative.workflow.prepare_starter", "creative.workflow.starter_fallback",
        "planning.revisions.list", "planning.revision.get", "planning.revision.restore",
        "artifact.create", "artifact.list", "artifact.get", "artifact.update",
        "artifact.transition", "artifact.versions.list", "artifact.version.get",
        "artifact.version.restore", "planning.migrate_legacy",
        "media.list", "media.get", "media.download",
        "workspace_media.list", "workspace_media.get", "workspace_media.import", "workspace_media.rights.review",
        "project.media.link", "project.media.unlink",
        "gallery.list",
        "content.list", "content.create", "content.get", "content.update",
        "publication.add", "publication.update", "publication.prepare",
        "export.create",
        "export.verify",
        "export.create_archive",
        "export.verify_archive",
        "publication.export_handoff",
        "export.verify_handoff",
        "render.create",
        "render.verify",
        "render.timeline",
        "render.timeline.verify",
        "render.queue.submit", "render.queue.list", "render.queue.get",
        "render.queue.cancel", "render.queue.retry",
        "platform.presets.list", "variant.create", "variant.list", "variant.get", "variant.verify",
        "editing.captions.list", "editing.captions.generate", "editing.captions.export_srt",
        "editing.project.create", "editing.project.list", "editing.project.get",
        "editing.project.update", "editing.project.archive",
        "editing.revisions.list", "editing.revision.get", "editing.revision.restore",
        "editing.revisions.compare", "editing.project.plan_adaptive",
        "editing.clip.split", "editing.clip.trim", "editing.clip.move", "editing.clip.remove",
        "editing.clip.add", "editing.clip.update", "editing.track.add", "editing.track.update",
        "editing.project.from_scene_plan", "editing.project.builds.list",
        "workspace_account.create", "workspace_account.list", "workspace_account.get", "workspace_account.update",
        "workspace_account.performance.record", "workspace_account.performance.list", "workspace_account.performance.get", "workspace_account.performance.compare", "workspace_account.performance.trend", "workspace_account.performance.cohorts",
        "project.account.list", "project.account.link", "project.account.unlink", "agent.context",
        "job.create", "job.list", "job.get", "job.transition", "job.complete_with_outputs",
        "job.claim", "job.heartbeat", "job.worker_finish", "job.recover_expired",
        "runtime_settings.list", "runtime_settings.get", "runtime_settings.create",
        "runtime_settings.update", "runtime_settings.delete", "runtime_settings.select",
    ],
    "implemented": {
        "local_persistence": True,
        "authenticated_loopback_api": True,
        "conversation_provider_inference": True,
        "conversation_research_tool_call": True,
        "conversation_scoped_jobs": True,
        "conversation_scoped_artifacts": True,
        "conversation_attachment_file_ingestion": True,
        "conversation_attachment_text_extraction": True,
        "workspace_scoped_agent_context": True,
        "workspace_reference_library": True,
        "project_reference_linking": True,
        "workspace_media_library": True,
        "workspace_asset_rights_review": True,
        "project_media_linking": True,
        "workspace_gallery_index": True,
        "authenticated_media_download": True,
        "authenticated_export_download": True,
        "manual_publication_handoff": True,
        "workspace_knowledge_library": True,
        "project_knowledge_linking": True,
        "persistent_workflow_jobs": True,
        "verified_job_output_linking": True,
        "leased_job_claims": True,
        "expired_lease_recovery": True,
        "planning_revision_history": True,
        "independent_creative_artifacts": True,
        "legacy_planning_migration": True,
        "workspace_social_account_registry": True,
        "project_social_account_linking": True,
        "workspace_account_performance_snapshots": True,
        "workspace_account_performance_comparison": True,
        "workspace_account_performance_trends": True,
        "workspace_account_performance_cohorts": True,
        "partial_metadata_patch": True,
        "research_source_capture": True,
        "reference_text_signal_analysis": True,
        "reference_agent_breakdown_prompt": True,
        "authorized_direct_media_acquisition": True,
        "video_frame_and_audio_preparation": True,
        "image_pixel_decode_preview": True,
        "research_discovery_candidate_registry": True,
        "research_public_search_wikipedia_crossref": True,
        "openverse_image_audio_candidate_discovery": True,
        "video_footage_candidate_discovery": True,
        "pdf_page_text_extraction": True,
        "research_discovery_candidates_in_agent_context": True,
        "research_claim_evidence": True,
        "research_human_review": True,
        "research_source_assessment": True,
        "research_source_quality_assessment": True,
        "research_source_independence_assessment": True,
        "research_independent_fact_verification": True,
        "research_cross_source_corroboration_only": True,
        "provider_model_settings": True,
        "job_worker_scheduler": True,
        "text_export_generation": True,
        "text_export_verification": True,
        "binary_media_export": True,
        "binary_media_export_verification": True,
        "handoff_package_export": True,
        "media_rendering_and_editing": True,
        "revisioned_non_destructive_edit_project_model": True,
        "media_render_qc": True,
        "timeline_sequence_video_render": True,
        "timeline_audio_mix": True,
        "timeline_clip_operations": True,
        "timeline_track_management": True,
        "timeline_audio_gain_fade_qc": True,
        "timeline_audio_only_render": True,
        "scene_plan_to_edit_project_build": True,
        "scene_plan_media_manifest": True,
        "timeline_visual_compositing": True,
        "timeline_text_overlays": True,
        "timeline_preview_render": True,
        "timeline_keyframes": True,
        "timeline_audio_ducking_loudness": True,
        "timeline_revision_comparison": True,
        "adaptive_edit_planning": True,
        "still_carousel_document_timeline_render": True,
        "integrated_timeline_preview_and_render": True,
        "render_queue_cancel_retry": True,
        "platform_variants_from_master": True,
        "variant_staleness_tracking": True,
        "still_carousel_overlay_compositing": True,
        "caption_generation_from_script": True,
        "srt_caption_export": True,
        "cybara_agent_execution": True,
        "android_document_picker": True,
        "authenticated_workspace_media_upload": True,
        "android_product_agent_chat": True,
    },
    "not_implemented": {
        "multimodal_semantic_ai_inspection": True,
        "social_platform_protected_media_access": True,
        "pdf_page_visual_extraction": True,
        "remote_publishing": True,
        "research_publisher_reputation_assessment": True,
        "research_absolute_truth_verification": True,
    },
}


def _boolean_option(data: dict[str, Any], key: str, *, default: bool = False) -> bool:
    value = data.get(key, default)
    if not isinstance(value, bool):
        raise WorkspaceError(f"Parameter {key} harus berupa boolean")
    return value


def dispatch(action: str, data: dict[str, Any]) -> Any:
    """Execute one explicitly allowlisted domain operation."""
    if not isinstance(action, str) or not isinstance(data, dict):
        raise WorkspaceError("Action dan input harus berupa objek yang valid")

    w = data.get("workspace_id")
    p = data.get("project_id")
    item = data.get("id")

    if action == "agent.context":
        return build_agent_context(
            w, p, current_instruction=data.get("current_instruction", ""),
            max_chars=data.get("max_chars", 48_000),
        )

    if action == "creative.treatment.prepare":
        return build_adaptive_treatment_prompt(
            w, p, instruction=data.get("instruction", ""),
            references=data.get("references", []),
            research_evidence=data.get("research_evidence", []),
            available_assets=data.get("available_assets", []),
            constraints=data.get("constraints", {}),
        )
    if action == "creative.treatment.validate":
        return validate_adaptive_treatment(data.get("treatment"))
    if action == "creative.treatment.save":
        return save_adaptive_treatment(
            w, p, data.get("treatment"), concept_id=data.get("concept_id"),
        )
    if action == "creative.patterns.prepare":
        return build_creative_pattern_synthesis_prompt(
            w, p, references=data.get("references", []), objective=data.get("objective", ""),
        )
    if action == "creative.patterns.save":
        return save_creative_pattern_knowledge(w, p, patterns=data.get("patterns"))
    if action == "creative.media_manifest":
        return build_scene_media_manifest(w, p, item)
    if action == "creative.workflow.get":
        return get_creative_workflow(w, p)
    if action == "creative.workflow.prepare_step":
        return build_creative_workflow_step_prompt(w, p)
    if action == "creative.workflow.prepare_starter":
        return build_starter_workflow_prompt(w, p, data.get("supplied"))
    if action == "creative.workflow.starter_fallback":
        return build_starter_workflow_fallback(w, p, data.get("supplied"))

    if action == "job.create":
        return create_job(
            w, p, data.get("type"), title=data.get("title"),
            input_data=data.get("input", {}), created_by=data.get("created_by", "user"),
        )
    if action == "job.list":
        return {"jobs": list_jobs(w, p, status=data.get("status"), job_type=data.get("type"))}
    if action == "job.get":
        return get_job(w, p, item)
    if action == "job.transition":
        return transition_job(
            w, p, item, data.get("status"),
            checkpoint=data.get("checkpoint"), result=data.get("result"),
            error=data.get("error"),
        )
    if action == "job.complete_with_outputs":
        return complete_job_with_outputs(
            w, p, item, data.get("output_asset_ids"),
            result=data.get("result"), worker_id=data.get("worker_id"),
            lease_token=data.get("lease_token"),
        )

    if action == "job.claim":
        return claim_job(w, p, item, data.get("worker_id"), lease_seconds=data.get("lease_seconds", 120))
    if action == "job.heartbeat":
        return heartbeat_job(
            w, p, item, data.get("worker_id"), data.get("lease_token"),
            lease_seconds=data.get("lease_seconds", 120),
        )
    if action == "job.recover_expired":
        return recover_expired_job(w, p, item)
    if action == "job.worker_finish":
        return finish_claimed_job(
            w, p, item, data.get("worker_id"), data.get("lease_token"),
            result=data.get("result"), error=data.get("error"),
            retryable=data.get("retryable", False), checkpoint=data.get("checkpoint"),
        )

    if action == "runtime_settings.list":
        return {"settings": list_runtime_settings(w), "selected": get_selected_runtime_setting(w)}
    if action == "runtime_settings.get":
        return get_runtime_setting(w, item)
    if action == "runtime_settings.create":
        return create_runtime_setting(
            w, data.get("provider"), data.get("model"),
            label=data.get("label", ""), tier=data.get("tier", "free"),
            free_tier_confirmed=data.get("free_tier_confirmed", False),
            paid_use_approved=data.get("paid_use_approved", False),
            notes=data.get("notes", ""),
        )
    if action == "runtime_settings.update":
        changes = {
            key: data[key] for key in (
                "provider", "model", "tier", "label", "notes",
                "free_tier_confirmed", "paid_use_approved",
            ) if key in data
        }
        return update_runtime_setting(w, item, **changes)
    if action == "runtime_settings.select":
        return select_runtime_setting(w, item)
    if action == "runtime_settings.delete":
        return delete_runtime_setting(w, item)

    if action == "workspace_account.create":
        return create_workspace_account(
            w, data.get("platform"), data.get("display_name"),
            handle=data.get("handle", ""), profile_url=data.get("profile_url", ""),
            account_kind=data.get("account_kind", "brand"), status=data.get("status", "active"),
            notes=data.get("notes", ""),
        )
    if action == "workspace_account.list":
        return {"accounts": list_workspace_accounts(w, status=data.get("status"), platform=data.get("platform"))}
    if action == "workspace_account.get":
        return get_workspace_account(w, item)
    if action == "workspace_account.update":
        changes = {key: data[key] for key in ("platform", "display_name", "handle", "profile_url", "account_kind", "status", "notes") if key in data}
        return update_workspace_account(w, item, **changes)
    if action == "workspace_account.performance.record":
        return record_account_performance(
            w, data.get("account_id"), period_start=data.get("period_start"),
            period_end=data.get("period_end"), metrics=data.get("metrics"),
            source=data.get("source", "manual"), source_ref=data.get("source_ref", ""),
            notes=data.get("notes", ""), project_id=data.get("project_id"),
            content_id=data.get("content_id"), content_variant=data.get("content_variant", ""),
        )
    if action == "workspace_account.performance.list":
        return {"snapshots": list_account_performance(
            w, account_id=data.get("account_id"), limit=data.get("limit", 100)
        )}
    if action == "workspace_account.performance.get":
        return get_account_performance(w, item)
    if action == "workspace_account.performance.compare":
        return compare_account_performance(
            w, data.get("current_snapshot_id"), data.get("previous_snapshot_id")
        )
    if action == "workspace_account.performance.trend":
        return analyze_account_performance_trend(
            w, data.get("account_id"), limit=data.get("limit", 12)
        )
    if action == "workspace_account.performance.cohorts":
        return analyze_content_performance_cohorts(
            w, data.get("account_id"), metric=data.get("metric", "views"),
            limit=data.get("limit", 100), min_contents=data.get("min_contents", 2),
        )
    if action == "project.account.list":
        return {"accounts": list_project_account_links(w, p)}
    if action == "project.account.link":
        return link_account_to_project(w, p, item)
    if action == "project.account.unlink":
        normalized_id = item.lower() if isinstance(item, str) else item
        for content_item in list_contents(w, p):
            for publication in content_item.get("publications", []):
                if publication.get("account_id") == normalized_id:
                    raise WorkspaceError("Akun masih dipakai catatan publikasi; ubah atau lepaskan akun dari publikasi sebelum unlink")
        unlink_account_from_project(w, p, item)
        return {"unlinked": True, "account_id": normalized_id}

    if action == "conversation.list":
        return {"conversations": list_conversations(status=data.get("status"), limit=data.get("limit", 100))}
    if action == "conversation.create":
        return create_conversation(
            data.get("title", ""), workspace_id=data.get("workspace_id"),
            legacy_project_id=data.get("legacy_project_id"),
        )
    if action == "conversation.get":
        return get_conversation(data.get("conversation_id", item))
    if action == "conversation.message.append":
        return append_message(data.get("conversation_id"), data.get("message"))
    if action == "conversation.update":
        changes = {key: data[key] for key in ("title", "status") if key in data}
        return update_conversation(data.get("conversation_id"), **changes)

    if action == "conversation.job.create":
        return create_conversation_job(
            data.get("conversation_id"), data.get("type", "agent"),
            data.get("title", "Pekerjaan baru"), input_data=data.get("input", {}),
        )
    if action == "conversation.job.list":
        return {"jobs": list_conversation_jobs(data.get("conversation_id"), status=data.get("status"))}
    if action == "conversation.job.get":
        return get_conversation_job(data.get("conversation_id"), data.get("job_id"))
    if action == "conversation.job.transition":
        return transition_conversation_job(
            data.get("conversation_id"), data.get("job_id"), data.get("status"),
            checkpoint=data.get("checkpoint"), result=data.get("result"), error=data.get("error"),
        )
    if action == "conversation.artifact.create":
        return create_conversation_artifact(
            data.get("conversation_id"), data.get("type"), data.get("title"),
            data.get("payload", {}), status=data.get("status", "draft"),
            source_job_id=data.get("source_job_id"),
        )
    if action == "conversation.artifact.list":
        return {"artifacts": list_conversation_artifacts(
            data.get("conversation_id"), artifact_type=data.get("type"),
        )}
    if action == "conversation.artifact.get":
        return get_conversation_artifact(data.get("conversation_id"), data.get("artifact_id"))
    if action == "conversation.artifact.update":
        return update_conversation_artifact(
            data.get("conversation_id"), data.get("artifact_id"),
            title=data.get("title"), payload=data.get("payload"), status=data.get("status"),
        )

    if action == "agent.respond":
        return respond_to_conversation(
            data.get("conversation_id"),
            data.get("message"),
            provider=data.get("provider"),
            model=data.get("model"),
            api_key=data.get("api_key"),
            attachments=data.get("attachments"),
        )
    if action == "agent.retry":
        conversation_id = data.get("conversation_id")
        previous = get_conversation_job(conversation_id, data.get("job_id"))
        if previous.get("type") != "agent.respond" or previous.get("status") != "failed":
            raise WorkspaceError("Hanya Job Agent yang gagal yang dapat dicoba ulang")
        original = previous.get("input", {})
        return respond_to_conversation(
            conversation_id,
            original.get("message"),
            provider=original.get("provider"),
            model=original.get("model"),
            api_key=data.get("api_key"),
            append_user_message=False,
        )

    if action == "workspace.list":
        return {"workspaces": list_workspaces()}
    if action == "workspace.create":
        return create_workspace(data.get("name"), data.get("description", ""), data.get("dna", {}))
    if action == "workspace.get":
        return get_workspace(w)
    if action == "workspace.update_dna":
        return update_workspace_dna(w, data.get("dna"))
    if action == "workspace.patch_dna":
        return patch_workspace_dna(w, data.get("patch"))

    if action == "project.list":
        return {"projects": list_projects(w)}
    if action == "project.create":
        return create_project(
            w, data.get("title"), data.get("brief", ""),
            creative_overrides=data.get("creative_overrides", {}),
        )
    if action == "project.get":
        return get_project(w, p)
    if action == "project.update":
        return update_project(
            w, p, title=data.get("title"), brief=data.get("brief"),
            status=data.get("status"), creative_overrides=data.get("creative_overrides"),
        )
    if action == "project.patch_overrides":
        return patch_project_creative_overrides(w, p, data.get("patch"))

    if action == "reference.list":
        references = list_references(w, p)
        for ref in references:
            ref["source_scope"] = "project"
        known_ids = {item.get("id") for item in references}
        for linked in list_project_reference_links(w, p):
            reference = dict(linked["reference"])
            reference["source_scope"] = "workspace_library"
            reference["linked_at"] = linked.get("linked_at", "")
            if reference.get("id") not in known_ids:
                references.append(reference)
            else:
                for existing in references:
                    if existing.get("id") == reference.get("id"):
                        existing["source_scope"] = "workspace_library"
                        existing["linked_at"] = linked.get("linked_at", "")
                        break
        return {"references": references}
    if action == "reference.create":
        return create_reference(
            w, p, data.get("title"), source_url=data.get("source_url", ""),
            source_type=data.get("source_type", "website"), creator=data.get("creator", ""),
            notes=data.get("notes", ""), tags=data.get("tags", []),
        )
    if action == "reference.get":
        return get_reference(w, p, item)
    if action == "reference.analyze_text":
        reference = get_reference(w, p, item)
        supplied_text = data.get("text")
        transcript_supplied = data.get("transcript_supplied", False)
        if not isinstance(transcript_supplied, bool):
            raise WorkspaceError("transcript_supplied harus berupa boolean")
        profile = analyze_reference_text(
            supplied_text, title=reference.get("title", ""),
            source_url=reference.get("source_url", ""),
            source_type=reference.get("source_type", "unknown"),
            transcript_supplied=transcript_supplied,
        )
        prompt = build_reference_analysis_prompt(
            title=reference.get("title", ""),
            source_url=reference.get("source_url", ""),
            source_type=reference.get("source_type", "unknown"),
            captured_text=supplied_text, lexical_analysis=profile,
        )
        saved = update_reference(w, p, item, analysis={
            **(reference.get("analysis") or {}),
            "text_profile": profile,
            "semantic_analysis": {
                "state": "awaiting_agent",
                "prompt_version": 1,
                "notice": "Belum merupakan hasil analisis semantik AI.",
            },
        })
        return {"reference": saved, "analysis_prompt": prompt}
    if action == "reference.capture_media":
        timeout = data.get("timeout", 15.0)
        max_bytes = data.get("max_bytes", 96 * 1024 * 1024)
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise WorkspaceError("timeout harus berupa angka")
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            raise WorkspaceError("max_bytes harus berupa bilangan bulat")
        return capture_reference_media(
            w, p, item, timeout=timeout, max_bytes=max_bytes,
        )
    if action == "reference.update":
        return update_reference(
            w, p, item, title=data.get("title"), source_url=data.get("source_url"),
            source_type=data.get("source_type"), creator=data.get("creator"),
            notes=data.get("notes"), tags=data.get("tags"), status=data.get("status"),
            analysis=data.get("analysis"),
        )
    if action == "workspace_reference.list":
        return {"references": list_workspace_references(w)}
    if action == "workspace_reference.create":
        return create_workspace_reference(
            w, data.get("title"), source_url=data.get("source_url", ""),
            source_type=data.get("source_type", "website"), creator=data.get("creator", ""),
            notes=data.get("notes", ""), tags=data.get("tags", []), analysis=data.get("analysis"),
        )
    if action == "workspace_reference.get":
        return get_workspace_reference(w, item)
    if action == "workspace_reference.update":
        return update_workspace_reference(
            w, item, title=data.get("title"), source_url=data.get("source_url"),
            source_type=data.get("source_type"), creator=data.get("creator"),
            notes=data.get("notes"), tags=data.get("tags"), status=data.get("status"),
            analysis=data.get("analysis"),
        )
    if action == "project.reference.link":
        return link_reference_to_project(w, p, item)
    if action == "project.reference.unlink":
        normalized_id = item.lower() if isinstance(item, str) else item
        for research_item in list_research_items(w, p):
            if normalized_id in [value.lower() for value in research_item.get("reference_ids", []) if isinstance(value, str)]:
                raise WorkspaceError(
                    "Referensi masih dipakai Research; ganti atau lepaskan bukti Research sebelum unlink"
                )
        unlink_reference_from_project(w, p, item)
        return {"unlinked": True, "reference_id": normalized_id}

    if action == "workspace_knowledge.list":
        return {"knowledge": list_workspace_knowledge(
            w, status=data.get("status"), category=data.get("category")
        )}
    if action == "workspace_knowledge.create":
        return create_workspace_knowledge(
            w, data.get("title"), data.get("statement"),
            source_reference_ids=data.get("source_reference_ids", []),
            category=data.get("category", "general"), status=data.get("status", "candidate"),
            notes=data.get("notes", ""), tags=data.get("tags", []),
            provenance=data.get("provenance"),
        )
    if action == "workspace_knowledge.get":
        return get_workspace_knowledge(w, item)
    if action == "workspace_knowledge.update":
        return update_workspace_knowledge(
            w, item, title=data.get("title"), statement=data.get("statement"),
            category=data.get("category"), status=data.get("status"),
            source_reference_ids=data.get("source_reference_ids"),
            notes=data.get("notes"), tags=data.get("tags"),
        )
    if action == "project.knowledge.list":
        return {"knowledge": list_project_knowledge(w, p)}
    if action == "project.knowledge.link":
        return link_knowledge_to_project(w, p, item)
    if action == "project.knowledge.unlink":
        unlink_knowledge_from_project(w, p, item)
        return {"unlinked": True, "knowledge_id": item}

    if action == "research.list":
        return {"research": list_research_items(w, p)}
    if action == "research.create":
        return create_research_item(
            w, p, data.get("claim"), assessment=data.get("assessment", ""),
            reference_ids=data.get("reference_ids", []), verdict=data.get("verdict", "unverified"),
            limitations=data.get("limitations", ""),
        )
    if action == "research.get":
        return get_research_item(w, p, item)
    if action == "research.update":
        return update_research_item(
            w, p, item, claim=data.get("claim"), assessment=data.get("assessment"),
            reference_ids=data.get("reference_ids"), verdict=data.get("verdict"),
            limitations=data.get("limitations"),
        )
    if action == "research.discovery.search":
        found = search_public_sources(
            data.get("query"), provider=data.get("provider", "wikipedia"),
            limit=data.get("limit", 10), timeout=data.get("timeout", 8.0),
        )
        stored = record_research_discovery(
            w, p, item, found["query"], found["provider"], found["results"],
        )
        return {**stored, "notice": found["notice"]}
    if action == "media.discovery.search":
        return search_media_sources(
            data.get("query"), media_type=data.get("media_type", "image"),
            limit=data.get("limit", 10), timeout=data.get("timeout", 8.0),
        )
    if action == "research.discovery.record":
        return record_research_discovery(
            w, p, item, data.get("query"), data.get("provider"), data.get("results", []),
        )
    if action == "research.discovery.promote":
        return promote_research_discovery_candidate(w, p, item, data.get("candidate_id"))
    if action == "research.capture_source":
        return capture_research_source(
            w, p, item, data.get("reference_id"),
            timeout=data.get("timeout", 8.0),
            max_bytes=data.get("max_bytes", 1_000_000),
        )
    if action == "research.source.assess":
        return assess_research_source(
            w, p, item, data.get("reference_id"), reviewer=data.get("reviewer"),
            publisher_name=data.get("publisher_name", ""), author_name=data.get("author_name", ""),
            source_role=data.get("source_role", "unknown"), independence_group=data.get("independence_group", ""),
            relationship=data.get("relationship", "unknown"), methodology=data.get("methodology", "unknown"),
            expertise=data.get("expertise", "unknown"), editorial_standards=data.get("editorial_standards", "unknown"),
            funding_disclosure=data.get("funding_disclosure", "unknown"), notes=data.get("notes", ""),
        )

    if action == "research.evidence.add":
        return add_claim_evidence(
            w, p, item, data.get("reference_id"), data.get("quote"),
            relation=data.get("relation", "supports"),
        )
    if action == "research.evidence.review":
        return review_research_evidence(
            w, p, item, reviewer=data.get("reviewer"),
            decision=data.get("decision"), notes=data.get("notes", ""),
        )

    if action == "planning.migrate_legacy":
        return migrate_legacy_planning(w, p)
    if action == "planning.get":
        return get_plan(w, p)
    if action == "planning.create":
        return create_plan(
            w, p, concept=data.get("concept", {}),
            script=data.get("script", []), scenes=data.get("scenes", []),
        )
    if action == "planning.save":
        return save_plan(
            w, p, concept=data.get("concept", {}),
            script=data.get("script"), scenes=data.get("scenes"),
        )
    if action == "planning.update":
        return update_plan(
            w, p, concept=data.get("concept"), script=data.get("script"),
            scenes=data.get("scenes"),
        )
    if action == "planning.revisions.list":
        return {"revisions": list_plan_revisions(w, p)}
    if action == "planning.revision.get":
        return get_plan_revision(w, p, data.get("revision"))
    if action == "planning.revision.restore":
        return restore_plan_revision(w, p, data.get("revision"))

    if action == "artifact.create":
        return create_artifact(
            w, p, data.get("artifact_type"), data.get("title"), data.get("data"),
            concept_id=data.get("concept_id"), script_id=data.get("script_id"),
            script_version=data.get("script_version"),
        )
    if action == "artifact.list":
        return {"artifacts": list_artifacts(
            w, p, artifact_type=data.get("artifact_type"), status=data.get("status"),
            concept_id=data.get("concept_id"), script_id=data.get("script_id"),
        )}
    if action == "artifact.get":
        return get_artifact(w, p, item)
    if action == "artifact.update":
        return update_artifact(
            w, p, item, title=data.get("title"), data=data.get("data"),
            concept_id=data.get("concept_id"), script_id=data.get("script_id"),
            script_version=data.get("script_version"),
        )
    if action == "artifact.transition":
        return transition_artifact(w, p, item, data.get("status"))
    if action == "artifact.versions.list":
        return {"versions": list_artifact_versions(w, p, item)}
    if action == "artifact.version.get":
        return get_artifact_version(w, p, item, data.get("version"))

    if action == "artifact.version.restore":
        return restore_artifact_version(w, p, item, data.get("version"))

    if action == "media.list":
        return {"assets": list_assets(w, p, asset_type=data.get("asset_type"))}
    if action == "media.get":
        return get_asset(w, p, item, verify_file=_boolean_option(data, "verify_file"))
    if action == "workspace_media.list":
        return {"assets": list_workspace_assets(w, asset_type=data.get("asset_type"))}
    if action == "workspace_media.get":
        return get_workspace_asset(w, item, verify_file=_boolean_option(data, "verify_file"))
    if action == "workspace_media.rights.review":
        return review_workspace_asset_rights(
            w, item, data.get("decision"), reviewer=data.get("reviewer"),
            license=data.get("license", ""), license_url=data.get("license_url", ""),
            attribution=data.get("attribution", ""), source_url=data.get("source_url", ""),
            commercial_use=data.get("commercial_use"),
            modification_allowed=data.get("modification_allowed"),
            territory=data.get("territory", ""), evidence=data.get("evidence", ""),
            notes=data.get("notes", ""),
        )
    if action == "workspace_media.import":
        staging_dir = os.environ.get("CSNEXT_IMPORT_DIR", "").strip()
        if not staging_dir:
            raise WorkspaceError("Direktori staging impor belum dikonfigurasi; Android SAF belum terhubung")
        return import_workspace_asset(
            w, data.get("source_path"), data.get("title"),
            asset_type=data.get("asset_type"), description=data.get("description", ""),
            tags=data.get("tags", []), allowed_root=staging_dir,
        )
    if action == "project.media.link":
        return link_asset_to_project(w, p, item)
    if action == "project.media.unlink":
        normalized_id = item.lower() if isinstance(item, str) else item
        for content_item in list_contents(w, p):
            if normalized_id in [value.lower() for value in content_item.get("media_asset_ids", []) if isinstance(value, str)]:
                raise WorkspaceError(
                    "Media Asset masih dipakai Content; lepaskan dari Content sebelum unlink"
                )
        unlink_asset_from_project(w, p, item)
        return {"unlinked": True, "asset_id": normalized_id}
    if action == "gallery.list":
        return {"items": list_gallery_items(
            w, project_id=data.get("project_id"), item_type=data.get("item_type"),
            search=data.get("search", ""), publication_status=data.get("publication_status")
        )}

    if action == "content.list":
        return {"content": list_contents(w, p, content_type=data.get("content_type"), status=data.get("status"))}
    if action == "content.create":
        return create_content(
            w, p, data.get("title"), content_type=data.get("content_type"),
            body=data.get("body", ""), summary=data.get("summary", ""),
            status=data.get("status", "draft"), language=data.get("language", "id"),
            tags=data.get("tags", []), media_asset_ids=data.get("media_asset_ids", []),
            platform_variants=data.get("platform_variants", []),
            source_artifact_id=data.get("source_artifact_id"),
            source_artifact_version=data.get("source_artifact_version"),
        )
    if action == "content.get":
        return get_content(w, p, item)
    if action == "content.update":
        return update_content(
            w, p, item, title=data.get("title"), content_type=data.get("content_type"),
            body=data.get("body"), summary=data.get("summary"), status=data.get("status"),
            language=data.get("language"), tags=data.get("tags"),
            media_asset_ids=data.get("media_asset_ids"),
            platform_variants=data.get("platform_variants"),
            source_artifact_id=data.get("source_artifact_id"),
            source_artifact_version=data.get("source_artifact_version"),
        )

    if action == "publication.prepare":
        return prepare_manual_publication(
            w, p, item, platform=data.get("platform"),
            account_id=data.get("account_id"), format=data.get("format", ""),
        )
    if action == "export.create":
        return create_text_export(w, p, item)
    if action == "export.verify":
        return verify_text_export(w, p, item)
    if action == "export.create_archive":
        return create_archive_export(w, p, item)
    if action == "export.verify_archive":
        return verify_archive_export(w, p, item)
    if action == "publication.export_handoff":
        return create_handoff_export(
            w, p, item, platform=data.get("platform"),
            account_id=data.get("account_id"), format=data.get("format", ""),
        )
    if action == "export.verify_handoff":
        return verify_handoff_export(w, p, item)
    if action == "render.create":
        return render_media(
            w, p, data.get("asset_id"),
            operation=data.get("operation"), options=data.get("options"),
        )
    if action == "render.verify":
        return verify_render(w, p, item)
    if action == "render.timeline":
        if data.get("output_kind") == "audio":
            edit = get_edit_project(w, p, data.get("edit_project_id"))
            if (edit.get("data") or {}).get("deliverable_type") != "audio":
                raise WorkspaceError("Deliverable audio hanya tersedia untuk Edit Project berdeliverable audio")
            return render_edit_project(w, p, edit["id"])
        return render_edit_project(
            w, p, data.get("edit_project_id"),
            width=data.get("width"), height=data.get("height"),
            preview=data.get("preview", False),
            preview_duration_ms=data.get("preview_duration_ms"),
            still_time_ms=data.get("still_time_ms"),
        )
    if action == "render.timeline.verify":
        return verify_timeline_render(w, p, item)
    if action == "render.queue.submit":
        return submit_render_job(
            w, p, data.get("job_kind", data.get("kind")),
            {
                **data, "workspace_id": w, "project_id": p,
                "edit_project_id": data.get("edit_project_id"),
            },
        )
    if action == "render.queue.list":
        edit_filter = data.get("edit_project_id")
        if edit_filter is not None and not isinstance(edit_filter, str):
            raise WorkspaceError("edit_project_id harus berupa teks")
        return {"jobs": list_render_jobs(
            w, p, edit_project_id=edit_filter or None, limit=data.get("limit", 20),
        )}
    if action == "render.queue.get":
        return get_render_job(w, p, item)
    if action == "render.queue.cancel":
        return cancel_render_job(w, p, item)
    if action == "render.queue.retry":
        return retry_render_job(w, p, item)
    if action == "platform.presets.list":
        return {"presets": list_platform_presets()}
    if action == "variant.create":
        return create_platform_variant(
            w, p, data.get("master_edit_id"), data.get("destination"),
            title=data.get("edit_title") or data.get("title"),
            metadata=data.get("metadata"),
            max_duration_seconds=data.get("max_duration_seconds"),
            width=data.get("width"), height=data.get("height"),
        )
    if action == "variant.list":
        master_filter = data.get("master_edit_id")
        if master_filter is not None and not isinstance(master_filter, str):
            raise WorkspaceError("master_edit_id harus berupa teks")
        return {"variants": list_platform_variants(w, p, master_edit_id=master_filter or None)}
    if action == "variant.get":
        return get_platform_variant(w, p, item)
    if action == "variant.verify":
        return verify_platform_variant(w, p, item)
    if action == "editing.captions.list":
        return list_edit_captions(w, p, item)
    if action == "editing.captions.generate":
        return generate_captions(
            w, p, item, chars_per_second=data.get("chars_per_second", 14.0),
            min_duration_ms=data.get("min_duration_ms", 1200),
            max_chars=data.get("max_chars", 42), start_ms=data.get("start_ms", 0),
            replace_existing=data.get("replace_existing", True),
        )
    if action == "editing.captions.export_srt":
        return export_edit_srt(w, p, item)
    if action == "editing.project.create":
        return create_edit_project(w, p, data.get("title"), data.get("data", {}), edit_id=data.get("edit_id"))
    if action == "editing.project.from_scene_plan":
        payload = data.get("data") if isinstance(data.get("data"), dict) else {}
        return build_edit_project_from_plan(
            w, p,
            title=data.get("edit_title") or data.get("title")
            or payload.get("edit_title") or payload.get("title"),
            settings=data.get("settings") or payload.get("settings"),
            scene_plan_revision=data.get("scene_plan_revision")
            or payload.get("scene_plan_revision"),
        )
    if action == "editing.project.builds.list":
        return {"builds": list_scene_plan_builds(w, p, item)}
    if action == "editing.project.list":
        return {"edit_projects": list_edit_projects(w, p)}
    if action == "editing.project.get":
        return get_edit_project(w, p, item)
    if action == "editing.project.update":
        return update_edit_project(w, p, item, title=data.get("title"), data=data.get("data"))
    if action == "editing.project.archive":
        return archive_edit_project(w, p, item)
    if action == "editing.revisions.list":
        return {"revisions": list_edit_revisions(w, p, item)}
    if action == "editing.revisions.compare":
        return compare_edit_revisions(
            w, p, item, data.get("from_revision"), data.get("to_revision"),
        )
    if action == "editing.project.plan_adaptive":
        return plan_adaptive_edit(
            w, p,
            deliverable_type=data.get("deliverable_type"),
            aspect_ratio=data.get("aspect_ratio"),
            platform=data.get("platform"),
            target_duration_seconds=data.get("target_duration_seconds"),
            title=data.get("edit_title") or data.get("title"),
            notes=data.get("notes"),
        )
    if action == "editing.revision.get":
        return get_edit_revision(w, p, item, data.get("revision"))
    if action == "editing.revision.restore":
        return restore_edit_revision(w, p, item, data.get("revision"))
    if action == "editing.clip.split":
        return split_edit_clip(w, p, item, data.get("track_id"), data.get("clip_id"), data.get("at_ms"))
    if action == "editing.clip.trim":
        return trim_edit_clip(
            w, p, item, data.get("track_id"), data.get("clip_id"),
            duration_ms=data.get("duration_ms"), source_in_ms=data.get("source_in_ms"),
            ripple=data.get("ripple", False),
        )
    if action == "editing.clip.move":
        return move_edit_clip(
            w, p, item, data.get("track_id"), data.get("clip_id"),
            target_track_id=data.get("target_track_id"), position=data.get("position"),
        )
    if action == "editing.clip.remove":
        return remove_edit_clip(
            w, p, item, data.get("track_id"), data.get("clip_id"),
            ripple=data.get("ripple", True),
        )
    if action == "editing.clip.add":
        return add_edit_clip(
            w, p, item, data.get("track_id"), clip_type=data.get("clip_type"),
            asset_id=data.get("asset_id"), title=data.get("title", ""),
            start_ms=data.get("start_ms", 0), duration_ms=data.get("duration_ms"),
            source_in_ms=data.get("source_in_ms", 0), source_out_ms=data.get("source_out_ms"),
            properties=data.get("properties"), notes=data.get("notes", ""),
            keyframes=data.get("keyframes"),
            transition_in=data.get("transition_in"),
            transition_out=data.get("transition_out"),
        )
    if action == "editing.clip.update":
        return update_edit_clip(
            w, p, item, data.get("track_id"), data.get("clip_id"),
            title=data.get("title"), notes=data.get("notes"), gain_db=data.get("gain_db"),
            fade_in_ms=data.get("fade_in_ms"), fade_out_ms=data.get("fade_out_ms"),
            properties=data.get("properties"), keyframes=data.get("keyframes"),
            transition_in=data.get("transition_in", _UNSET) if "transition_in" in data else _UNSET,
            transition_out=data.get("transition_out", _UNSET) if "transition_out" in data else _UNSET,
        )
    if action == "editing.track.add":
        return add_edit_track(
            w, p, item, name=data.get("name"), track_type=data.get("track_type", "video"),
            order=data.get("order"),
        )
    if action == "editing.track.update":
        return update_edit_track(
            w, p, item, data.get("track_id"), name=data.get("name"),
            enabled=data.get("enabled"), muted=data.get("muted"), locked=data.get("locked"),
        )
    if action == "publication.add":
        return add_publication(
            w, p, item, platform=data.get("platform"), account_id=data.get("account_id"), account_label=data.get("account_label", ""),
            status=data.get("status", "draft"), scheduled_at=data.get("scheduled_at", ""),
            published_at=data.get("published_at", ""), post_url=data.get("post_url", ""),
            external_post_id=data.get("external_post_id", ""), notes=data.get("notes", ""),
        )
    if action == "publication.update":
        return update_publication(
            w, p, item, data.get("publication_id"), platform=data.get("platform"), account_id=data.get("account_id"),
            account_label=data.get("account_label"), status=data.get("status"),
            scheduled_at=data.get("scheduled_at"), published_at=data.get("published_at"),
            post_url=data.get("post_url"), external_post_id=data.get("external_post_id"),
            notes=data.get("notes"), detach_account=data.get("detach_account", False),
        )

    raise LookupError("Action tidak dikenal")


def make_handler(token: str) -> type[BaseHTTPRequestHandler]:
    if not isinstance(token, str) or len(token) < 32:
        raise ValueError("CSNEXT_BRIDGE_TOKEN harus berisi minimal 32 karakter")

    class Handler(BaseHTTPRequestHandler):
        server_version = "CSNextBridge/1"
        sys_version = ""

        def log_message(self, fmt: str, *args: Any) -> None:
            # Avoid logging request bodies, credentials, or user content.
            return

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if not hmac.compare_digest(self.headers.get("Authorization", ""), f"Bearer {token}"):
                self._send(401, {"ok": False, "error": "Autentikasi diperlukan"})
                return
            if self.path == "/v1/health":
                self._send(200, {
                    "ok": True,
                    "service": "csnext-bridge",
                    "bridge_ready": True,
                    "product_ready": False,
                })
                return
            if self.path == "/v1/capabilities":
                self._send(200, {"ok": True, "data": CAPABILITIES})
                return
            parsed = urlsplit(self.path)
            if parsed.path == "/v1/export/download":
                stream = None
                try:
                    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
                    if set(query) != {"workspace_id", "project_id", "export_id", "file"} or any(
                        len(values) != 1 or not values[0] for values in query.values()
                    ):
                        raise ValueError("Parameter download export tidak lengkap atau tidak valid")
                    file_name = query["file"][0]
                    if file_name not in {
                        "content.md", "manifest.json", "archive.zip",
                        "handoff.md", "handoff.json", "handoff.zip",
                    }:
                        raise ValueError("File export tidak valid")
                    stream, size = open_export_file(
                        query["workspace_id"][0],
                        query["project_id"][0],
                        query["export_id"][0],
                        file_name,
                    )
                    mime_type = {
                        "content.md": "text/markdown",
                        "manifest.json": "application/json",
                        "archive.zip": "application/zip",
                        "handoff.md": "text/markdown",
                        "handoff.json": "application/json",
                        "handoff.zip": "application/zip",
                    }[file_name]
                    self.send_response(200)
                    self.send_header("Content-Type", mime_type)
                    self.send_header("Content-Length", str(size))
                    self.send_header("Content-Disposition", f'attachment; filename="{file_name}"')
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                    return
                except WorkspaceError:
                    self._send(404, {"ok": False, "error": "Export tidak ditemukan atau tidak dapat diverifikasi"})
                    return
                except ValueError as exc:
                    self._send(400, {"ok": False, "error": str(exc)})
                    return
                finally:
                    if stream is not None:
                        stream.close()
            if parsed.path == "/v1/media/download":
                stream = None
                try:
                    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
                    if set(query) != {"workspace_id", "project_id", "asset_id"} or any(
                        len(values) != 1 or not values[0] for values in query.values()
                    ):
                        raise ValueError("Parameter download media tidak lengkap atau tidak valid")
                    stream, asset = open_asset_stream(
                        query["workspace_id"][0], query["project_id"][0], query["asset_id"][0]
                    )
                    filename = os.path.basename(asset.get("file_name", "media.bin"))
                    filename = re.sub(r"[^A-Za-z0-9._-]", "_", filename)[:120] or "media.bin"
                    mime_type = asset.get("mime_type", "")
                    if not isinstance(mime_type, str) or not re.fullmatch(r"[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+", mime_type):
                        mime_type = "application/octet-stream"
                    self.send_response(200)
                    self.send_header("Content-Type", mime_type)
                    self.send_header("Content-Length", str(asset["size_bytes"]))
                    self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                    return
                except WorkspaceError:
                    self._send(404, {"ok": False, "error": "Media Asset tidak ditemukan atau tidak dapat diverifikasi"})
                    return
                except ValueError as exc:
                    self._send(400, {"ok": False, "error": str(exc)})
                    return
                finally:
                    if stream is not None:
                        stream.close()
            self._send(404, {"ok": False, "error": "Endpoint tidak ditemukan"})

        def do_PUT(self) -> None:
            if not hmac.compare_digest(self.headers.get("Authorization", ""), f"Bearer {token}"):
                self._send(401, {"ok": False, "error": "Autentikasi diperlukan"})
                return
            parsed = urlsplit(self.path)
            if parsed.path == "/v1/conversations/attachments":
                temporary_path = None
                try:
                    query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
                    required = {"conversation_id", "filename", "mime_type"}
                    if set(query) != required or any(len(values) != 1 or not values[0] for values in query.values()):
                        raise ValueError("Parameter upload Attachment tidak lengkap atau tidak valid")
                    length = int(self.headers.get("Content-Length", ""))
                    if length < 1 or length > MAX_ATTACHMENT_BYTES:
                        raise ValueError("Ukuran Attachment harus 1 byte sampai 512 MB")
                    filename = query["filename"][0]
                    suffix = os.path.splitext(os.path.basename(filename))[1].lower()
                    if not re.fullmatch(r"\.[a-z0-9]{1,12}", suffix):
                        suffix = ".bin"
                    fd, temporary_path = tempfile.mkstemp(prefix="csnext-conversation-upload-", suffix=suffix)
                    total = 0
                    with os.fdopen(fd, "wb") as output:
                        while total < length:
                            chunk = self.rfile.read(min(1024 * 1024, length - total))
                            if not chunk:
                                raise ValueError("Upload Attachment terputus sebelum selesai")
                            total += len(chunk)
                            output.write(chunk)
                        output.flush()
                        os.fsync(output.fileno())
                    attachment = import_conversation_attachment(
                        query["conversation_id"][0], filename, query["mime_type"][0], temporary_path,
                    )
                    self._send(201, {"ok": True, "data": {"attachment": attachment}})
                except (ValueError, TypeError, WorkspaceError) as exc:
                    self._send(400, {"ok": False, "error": str(exc)})
                except Exception:
                    self._send(500, {"ok": False, "error": "Upload Attachment gagal karena kesalahan internal"})
                finally:
                    if temporary_path:
                        try:
                            os.unlink(temporary_path)
                        except OSError:
                            pass
                return
            if parsed.path != "/v1/media/upload":
                self._send(404, {"ok": False, "error": "Endpoint tidak ditemukan"})
                return
            temporary_path = None
            try:
                query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
                required = {"workspace_id", "title", "asset_type", "filename"}
                if set(query) != required or any(len(values) != 1 or not values[0] for values in query.values()):
                    raise ValueError("Parameter upload media tidak lengkap atau tidak valid")
                try:
                    length = int(self.headers.get("Content-Length", ""))
                except ValueError as exc:
                    raise ValueError("Content-Length tidak valid") from exc
                if length < 1 or length > MAX_ASSET_BYTES:
                    raise ValueError("Ukuran file harus lebih dari 0 dan maksimal 20 GiB")
                filename = os.path.basename(query["filename"][0])
                suffix = os.path.splitext(filename)[1].lower()
                if not re.fullmatch(r"\.[a-z0-9]{1,12}", suffix):
                    suffix = ".bin"
                fd, temporary_path = tempfile.mkstemp(prefix="csnext-upload-", suffix=suffix)
                total = 0
                with os.fdopen(fd, "wb") as output:
                    while total < length:
                        chunk = self.rfile.read(min(1024 * 1024, length - total))
                        if not chunk:
                            raise ValueError("Upload terputus sebelum seluruh file diterima")
                        total += len(chunk)
                        output.write(chunk)
                    output.flush()
                    os.fsync(output.fileno())
                asset = import_workspace_asset(
                    query["workspace_id"][0], temporary_path, query["title"][0],
                    asset_type=query["asset_type"][0], description="",
                )
                self._send(200, {"ok": True, "data": asset})
            except (ValueError, TypeError, WorkspaceError) as exc:
                self._send(400, {"ok": False, "error": str(exc)})
            except Exception:
                self._send(500, {"ok": False, "error": "Upload media gagal karena kesalahan internal"})
            finally:
                if temporary_path:
                    try:
                        os.unlink(temporary_path)
                    except OSError:
                        pass

        def do_POST(self) -> None:
            if not hmac.compare_digest(self.headers.get("Authorization", ""), f"Bearer {token}"):
                self._send(401, {"ok": False, "error": "Autentikasi diperlukan"})
                return
            if self.path != "/v1/execute":
                self._send(404, {"ok": False, "error": "Endpoint tidak ditemukan"})
                return
            if self.headers.get_content_type() != "application/json":
                self._send(415, {"ok": False, "error": "Content-Type harus application/json"})
                return
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self._send(400, {"ok": False, "error": "Content-Length tidak valid"})
                return
            if length < 1 or length > MAX_BODY_BYTES:
                self._send(413, {"ok": False, "error": "Ukuran permintaan tidak diizinkan"})
                return
            try:
                raw = self.rfile.read(length)
                request = json.loads(raw.decode("utf-8"))
                if not isinstance(request, dict) or set(request) - {"action", "input"}:
                    raise ValueError("Bentuk permintaan tidak valid")
                result = dispatch(request.get("action"), request.get("input", {}))
                self._send(200, {"ok": True, "data": result})
            except LookupError as exc:
                self._send(404, {"ok": False, "error": str(exc)})
            except (UnicodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
                self._send(400, {"ok": False, "error": str(exc)})
            except Exception:
                # Do not expose filesystem paths, stack traces, or internal state.
                self._send(500, {"ok": False, "error": "Operasi gagal karena kesalahan internal"})

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    address = ipaddress.ip_address(host)
    if not address.is_loopback:
        raise ValueError("Bridge hanya boleh bind ke alamat loopback")
    token = os.environ.get("CSNEXT_BRIDGE_TOKEN", "")
    handler = make_handler(token)
    server = ThreadingHTTPServer((str(address), int(port)), handler)
    server.daemon_threads = True
    try:
        server.serve_forever(poll_interval=0.25)
    finally:
        server.server_close()


if __name__ == "__main__":
    serve(
        os.environ.get("CSNEXT_BRIDGE_HOST", "127.0.0.1"),
        int(os.environ.get("CSNEXT_BRIDGE_PORT", "8765")),
    )
