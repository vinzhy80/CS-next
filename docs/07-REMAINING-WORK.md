# 07 — Remaining implementation backlog

## Priority 0 — Conversation-first migration (supersedes the Project-first Home flow)

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| CF-01 | PARTIAL | Conversation persistence, Bridge actions, Android launcher, history, composer, message timeline, and first-run empty state now exist. Complete lifecycle/error handling and prove the launcher works on a fresh install without Workspace/Project setup. | Fresh install opens a usable conversation; thread creation, sending, history, restart recovery, and errors work end-to-end. |
| CF-02 | PARTIAL | Android document picker uploads files to private Conversation storage through the authenticated Bridge; SHA-256 and size are recorded and verified. Agent context extracts TXT/Markdown/CSV/TSV/JSON/XML/HTML/subtitles/RTF/DOCX. PDF and image/audio/video are retained as metadata only; there is no in-app download/reopen action yet. Add verified attachment retrieval, PDF extraction, multimodal inspection, and bounded storage cleanup. | User can attach a supported file, restart, inspect it again, and the agent uses actual extracted content without overstating unsupported formats. |
| CF-03 | PARTIAL | Provider inference supports Groq, OpenRouter, Google OpenAI-compatible, and Z.AI. Allowlisted public-source search and structured artifact creation are available; transient provider failures use bounded retries. Failed agent turns can be retried from the UI without duplicating the original user message. Optional Workspace DNA and linked legacy Project context are injected. Added deterministic artifact validation for brief, concept, script, scene plan, research synthesis, media plan, edit plan, and delivery package; the agent saves each result as a Conversation QC artifact. Remaining: richer research evidence/provenance, semantic reference analysis, full creative planning execution, streaming, approval policy, and provider recovery. PydanticAI remains deferred until a reliable embedded-runtime package path is demonstrated; the current adapter uses Python standard library. | Real provider response, actual research tool result, and saved artifact are visible in a Conversation; failures remain explicit and secrets are protected. |
| CF-04 | PARTIAL | Conversation-scoped jobs and artifacts persist independently of Project IDs. Android lists job status/errors, retries failed agent turns without duplicating user messages, and allows artifact JSON payloads to be edited and saved as a new version. Durable background worker recovery and long-running orchestration remain. | New Conversation can create, inspect, update, and version jobs/artifacts without a Project ID; long-running work resumes after process restart. |
| CF-05 | TODO | Migrate Project stage views into contextual artifact/editor surfaces opened from a conversation. Preserve old Project data and access during migration. | Existing records remain readable; new work is Conversation-first. |
| CF-06 | PARTIAL | The launcher supports active Conversation search, rename, archive, artifact cards, job status/error visibility, failed-agent retry, and versioned artifact editing. Streaming activity, cancellation of in-flight provider requests, approval prompts, and background worker recovery remain. | Long-running work is observable, cancellable where safe, and resumable after process restart. |
| CF-07 | DONE | The first screen is a Conversation composer; no Workspace, Project, DNA, or provider setup form blocks local conversation creation and message saving. Provider configuration is requested only when an AI response is needed. | First message can be sent without completing setup forms. |

The Conversation-first architecture decision is documented in [00-CONVERSATION-FIRST-ARCHITECTURE.md](00-CONVERSATION-FIRST-ARCHITECTURE.md). The Android launcher has local Conversation persistence, history, a composer, encrypted provider credentials, a provider-backed completion path, file upload to private Conversation storage, bounded text extraction for supported text/DOCX formats, durable job records, and versioned creative artifacts. Failed agent turns can be retried without appending a duplicate user turn. Artifacts can be edited as JSON and saved as a new version. A provider key is required for a live AI response, but not to open the app or save a local message. The agent adapter uses Python standard library and is not PydanticAI. PDF and media attachments are not yet semantically inspected; the app must not claim otherwise. Existing Workspace/Project functionality and records remain preserved.

### Verification evidence — 2026-12-29

All evidence below is for application source commit `8c5e28ee3d1175838056a0041bc9c4890f57d192` (the subsequent documentation-only update does not change app/test source):

- **Python/core:** Core tests run #1345 passed: 623 tests in 39.791 seconds, 1 skipped. The only skip is the live multimodal provider semantic-inspection test because provider/model/API credentials are not configured. FFmpeg and FFprobe were installed in CI, and the real media-render tests ran.
- **Android JVM:** Android diagnostic workflow #461 passed the Robolectric product-manifest suite: 5 tests, 0 failures, 0 errors, 0 skipped.
- **Android lint:** `:app:lintDebug` passed with 0 errors, 12 warnings, and 2 informational findings. Remaining warnings include API-26 navigation-bar constants on minSdk 24, intentional Termux path references, dependency-age notices, and unused/icon resource notices.
- **APK/build:** Product APK workflow #150 passed and uploaded the debug APK. Android diagnostic workflow #461 also assembled and uploaded both diagnostic and product debug APKs. The release variant was intentionally not produced because no release keystore is configured; the explicit fail-closed release guard passed.
- **Artifact inspection:** The downloaded product APK is 39,999,709 bytes with SHA-256 `0cd1ec0bc5b3a65c08632a6e920906aa8912f92a5440ea352dcc18206cdeecd2`. APK, embedded ARM64 bootstrap ZIP, and embedded CS engine ZIP passed archive-integrity checks. Embedded Bash is an AArch64 Android ELF (API 24). All 24 packaged shell scripts passed `bash -n`; the multimodal acceptance-validator shell test passed; Python engine modules passed `compileall`; artifact-validation smoke checks passed.
- **Not verified:** No physical-device installation, first-run Debian rootfs provisioning, live provider inference, or end-to-end media rendering on the target phone is claimed.


This document is the active gap register for completing CS-next as a usable Content Studio. It records unfinished behavior, not aspirational feature names. A capability is complete only when its domain operation, persisted state, Android interaction, failure/recovery behavior, and acceptance evidence are connected.

Status meanings:
- **DONE** — the stated acceptance condition is implemented; broader product acceptance may still remain.
- **PARTIAL** — a real implementation exists, but important behavior or integration is missing.
- **TODO** — not implemented to an acceptable product level.
- **BLOCKED** — cannot be completed responsibly without an external dependency, credential, human decision, or physical device.
- **VERIFY** — implementation exists but current end-to-end evidence is insufficient.

## A. Research, discovery, references, and evidence

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| R-01 | PARTIAL | Expand discovery beyond the currently exposed Wikipedia and Crossref providers. Add provider adapters only where terms, access method, metadata quality, and rate limits are understood. | Search multiple providers; results show provider, URL, title, date, author and retrieval status. |
| R-02 | TODO | Add discovery pagination, query refinement, filters, duplicate detection, and stable result identity. | Repeated searches do not create duplicate reference records; pagination is deterministic. |
| R-03 | PARTIAL | Improve source capture so canonical URL, title, publisher, author, publication date, retrieval time, content hash, and capture errors are retained where available. | Open a captured source offline and inspect its provenance. |
| R-04 | TODO | Add source credibility assessment as explicit, explainable dimensions (primary/secondary, expertise, recency, corroboration, conflicts); never label a source absolutely true. | Reviewer can inspect and revise each assessment and its rationale. |
| R-05 | PARTIAL | Add evidence-to-claim coverage, conflicting evidence, missing-evidence indicators, and traceability from script/scene statements back to evidence. | Every factual claim in a plan can be traced to evidence or marked unsupported. |
| R-06 | TODO | Add research collections/tags and link references/evidence to more than one project/workflow stage without copying records. | A workspace reference can be reused across projects and remains workspace-isolated. |
| R-07 | TODO | Add structured research synthesis with fact, interpretation, uncertainty, and open-question separation. | Saved synthesis retains source links and uncertainty notes. |

## B. Creator and reference analysis

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| C-01 | PARTIAL | Connect the existing reference-analysis prompt to an actual configured agent execution path; current Android action only derives text signals and prepares a prompt. | UI submits a request, shows running/failed/completed state, and receives a structured result. |
| C-02 | TODO | Integrate available Cybara MCP analysis operations for text and media inspection, with bounded payloads and explicit user consent. | Text/media analysis returns a persisted result linked to the source reference. |
| C-03 | TODO | Extract transferable craft dimensions: hook, narrative beats, pacing, framing, visual grammar, editing rhythm, sound, captions, transitions, and audience framing. | Analysis output has typed fields, examples, confidence/limitations and source offsets where possible. |
| C-04 | TODO | Separate observable facts from model inference and recommendations; avoid copying source expression or reconstructing protected material. | UI labels evidence vs inference and requires user review before reuse. |
| C-05 | TODO | Add compare mode for multiple references and save reusable craft patterns to workspace knowledge. | User can compare references and selectively save patterns into workspace knowledge. |
| C-06 | BLOCKED | Actual semantic model quality depends on an available provider, gateway configuration, credentials/quota, and network access. No provider response may be fabricated. | A real configured provider returns a traceable result; otherwise UI reports provider unavailable. |

## C. Brief, concept, script, and scene planning

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| P-01 | PARTIAL | Expand the brief to cover objective, audience, channel, content type, format, duration, tone, constraints, CTA, resources, and output requirements. | Brief can be saved, reopened, and revised without losing fields. |
| P-02 | TODO | Build concept generation/comparison/selection using brief, workspace DNA, research evidence, originality and feasibility. | Multiple concepts are compared with rationale and can be selected/rejected. |
| P-03 | TODO | Connect research evidence and reference craft patterns to concept/script development. | Generated factual statements cite evidence; unsupported statements are flagged. |
| P-04 | PARTIAL | Expand script structures beyond basic editable sections; support format-aware structures, voice-over, dialogue, on-screen text, narration, CTA, and production notes. | At least more than one content format can be planned without forcing video scenes. |
| P-05 | PARTIAL | Improve scene plans with shot size, angle, movement, location, talent/subject, asset requirements, audio, text overlays, transitions, timing, and continuity. | Scene plan contains enough production detail to execute and can be revised safely. |
| P-06 | TODO | Add structured validation for duration totals, missing assets, unsupported claims, repeated beats, continuity and workspace DNA conflicts. | Validation reports actionable findings and does not silently rewrite user content. |
| P-07 | TODO | Add regeneration/revision at concept, section, scene, and field level while preserving approved user edits. | Targeted regeneration leaves unrelated approved content unchanged. |
| P-08 | TODO | Support non-video deliverable plans (image, carousel, document, audio and other supported formats) with appropriate structures. | Plan schema and UI adapt to selected deliverable type. |

## D. Media import, asset library, and rights

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| M-01 | PARTIAL | Add import progress, cancellation, retry, duplicate detection, resumable handling where feasible, and clearer storage-limit errors. | Large import failures preserve existing assets and can be retried safely. |
| M-02 | PARTIAL | Add richer asset metadata: duration, dimensions, codecs, file size, checksum, thumbnails/previews, audio streams, and source provenance. | Asset details are visible and persisted after app restart. |
| M-03 | TODO | Add asset search, sorting, filters, collections, tags, and bulk linking/unlinking. | User can locate and organize assets across a workspace. |
| M-04 | PARTIAL | Improve rights review with license type, license URL, source URL, creator, attribution text, commercial-use and modification permissions, evidence, reviewer and review date. | Review record is auditable and can be revised; unknown remains unknown. |
| M-05 | TODO | Add a rights checklist and block/flag risky use in production/export when rights are unknown, incompatible, or missing attribution. | Export identifies assets with unresolved rights and does not silently mark them cleared. |
| M-06 | BLOCKED | Legal permission cannot be conclusively verified by the app without authoritative license/permission evidence and, in ambiguous cases, a human rights decision. | User supplies evidence and explicitly approves; the app records the decision and provenance. |
| M-07 | TODO | Add safe preview/thumbnail generation and cleanup policy for temporary imports and derived files. | Preview generation does not mutate originals; temporary storage is reclaimed safely. |

## E. Editing, rendering, and job orchestration

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| E-01 | PARTIAL | Extend timeline UI beyond add/trim/split/remove: clip reorder is now exposed; track management, cross-track movement, duration/position editing, mute/volume, fades, transitions, and supported effects remain. | Timeline operations persist and produce the expected rendered result. |
| E-02 | PARTIAL | Expose existing engine support for supported clip properties, transitions, text/image overlays, and adaptive edit planning through validated UI controls. | Each control maps to an allowlisted domain operation and round-trips through persisted state. |
| E-03 | TODO | Add timeline zoom, playhead, scrubbing, preview frames, snapping, and visual track/clip representation. | User can navigate and inspect a timeline at phone width. |
| E-04 | PARTIAL | Verify and complete caption workflow: generation, manual edit, timing, style, track placement, SRT export and burn-in where supported. | Captions remain editable and appear correctly in the rendered output. |
| E-05 | PARTIAL | Add audio controls: track placement, gain, mute, fades, source selection and basic mix validation. | Rendered audio is audible, correctly timed, and passes peak/clipping checks. |
| E-06 | PARTIAL | Complete render queue observability: queued/running/progress/failed/cancelled/completed, logs/errors, retry safety, and app-restart recovery. | A long job can be followed and recovered without duplicate output or lost source assets. |
| E-07 | PARTIAL | Verify render worker invokes FFmpeg/FFprobe in the packaged Debian runtime and that required binaries/codecs are actually provisioned. | On-device render produces a playable artifact and QC metadata. |
| E-08 | TODO | Add render profiles for output dimensions, frame rate, codec, bitrate/quality, audio settings and platform presets. | Chosen profile is recorded and verified against output metadata. |
| E-09 | TODO | Add render preview and compare-before/after for revisions. | User can inspect output before approval. |
| E-10 | BLOCKED | Sustained performance, thermal behavior, storage pressure, codec compatibility and long renders cannot be established from CI alone. | Must be exercised on the target Android device with representative files. |

## F. Review, QC, revisions, and approval

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| Q-01 | PARTIAL | Consolidate factual, creative, DNA, rights, caption, audio, visual and technical checks into one review report. | Review report shows each check, result, severity, evidence and remediation. |
| Q-02 | TODO | Add automatic checks for unsupported factual claims, missing citations, rights gaps, duration mismatch, missing assets, blank scenes, caption overflow and media stream problems. | QC findings are reproducible and point to the affected item/time range. |
| Q-03 | PARTIAL | Strengthen revision workflow so findings can be assigned to a scene/clip/script item, corrected, and rechecked. | A finding can be resolved with a new revision and audit trail. |
| Q-04 | PARTIAL | Ensure approval is bound to an exact immutable output/revision and invalidated when the approved content changes. | Any post-approval change requires a new review/approval. |
| Q-05 | TODO | Add final approval summary and explicit unresolved-risk acknowledgement. | Owner sees unresolved issues before approval. |

## G. Delivery and publishing handoff

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| D-01 | TODO | Connect approved render to artifact/gallery and export-package UI. | User can retrieve the exact approved file and verify its checksum. |
| D-02 | PARTIAL | The Project UI now creates and verifies a manual handoff ZIP for approved content and a linked account, including available copy, media, manifest, and checksums. Complete the package with source/evidence provenance, full metadata coverage, platform variants, and a durable export history. | Export archive contains all selected deliverables and a manifest, with every included file and media checksum verified. |
| D-03 | PARTIAL | Add export verification, file integrity checks, and clear destination/storage handling. | Export can be reopened and verified after app restart. |
| D-04 | BLOCKED | Direct posting requires platform-specific APIs, OAuth credentials, permissions, policy compliance and user authorization. It must not be simulated. | Only claim published after the platform confirms the post. |
| D-05 | TODO | Add manual publishing checklist and record external URL/status after user posts. | User can record handoff/published state without pretending CS performed the upload. |

## H. Workflow continuity, reliability, and Android

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| S-01 | VERIFY | Verify workspace/project state, selected tab, drafts, uploads and job state after activity recreation and process restart. | Repeatable Android scenarios show no lost or cross-workspace data. |
| S-02 | TODO | Add persisted workflow-stage status derived from actual records and jobs, including blocked and awaiting-approval states. | Stage status never advances based only on button taps. |
| S-03 | PARTIAL | Project stages now share clearer loading/error feedback, and required creation/edit inputs are guarded. Continue with consistent empty/offline states, per-operation retry affordances, and recovery guidance across all stages. | Every operation communicates success/failure and preserves prior data. |
| S-04 | VERIFY | Verify Bridge authentication, request-size limits, upload bounds, lifecycle, restart, and concurrent requests on device. | Security and reliability scenarios pass on the packaged runtime. |
| S-05 | BLOCKED | Physical install, document-provider behavior, battery/thermal impact, and real-device usability require access to a target Android device. | Install and complete a representative end-to-end project on device. |
| S-06 | TODO | Add backup/restore and workspace export/import with integrity checks. | Workspace can be restored without broken asset links. |

## Newly connected capability in this implementation batch

`engine/content_validation.py` now performs bounded, deterministic structure/completeness checks for brief, concept, script, scene plan, research synthesis, media plan, edit plan, and delivery package payloads. The Conversation agent exposes this as `content_artifact_validate` and persists the report as a versionable `qc_report` artifact. Checks can flag missing planning context, incomplete scenes, duration mismatches, claims without recorded evidence links, and unresolved media-rights status. A `ready_for_review` result is not approval, factual verification, or legal rights clearance.

## Work that cannot be truthfully completed by source changes alone

1. **Physical-device verification** — requires installing and operating the APK on the target Android phone.
2. **Semantic AI result** — requires a configured, reachable agent/provider and real returned output. Prompt construction is not analysis.
3. **Rights clearance** — requires reliable license/permission evidence and, where ambiguous, a human decision.
4. **External publishing** — requires platform integrations, OAuth scopes, credentials and user authorization; a manual handoff is not a published post.
5. **Long-duration rendering/performance** — requires real media files and sustained execution on the target device.
6. **Source truth certification** — automated discovery and corroboration can support assessment but cannot guarantee that a claim is absolutely true.

## Execution order

1. Complete high-value engine/UI connections that can be implemented locally: agent execution contract, richer research provenance/evidence, planning validation, timeline operations, QC and export handoff.
2. Complete safe asset metadata and rights safeguards without auto-clearing unknown rights.
3. Integrate and verify render worker/profiles/previews using the packaged runtime.
4. Run focused checks during implementation; perform the full end-to-end acceptance pass after implementation is complete, then build the current APK.
5. Mark external/device-dependent work as BLOCKED with the exact evidence or access needed. Do not inflate completion percentages for placeholders or unverified controls.

## Completion rule

A task is complete only when code, UI, persistence, error handling, and acceptance evidence agree. If it cannot proceed, mark **BLOCKED** with the dependency and continue with another task that produces a real update, fix, or addition. Never represent a prompt, placeholder, mock result, or unverified action as a working capability.
