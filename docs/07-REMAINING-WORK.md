# 07 — Remaining implementation backlog

This document is the active gap register for completing CS-next as a usable Content Studio. It records unfinished behavior, not aspirational feature names. A capability is complete only when its domain operation, persisted state, Android interaction, failure/recovery behavior, and acceptance evidence are connected.

Status meanings:
- **PARTIAL** — a real implementation exists, but important behavior or integration is missing.
- **TODO** — not implemented to an acceptable product level.
- **BLOCKED** — cannot be completed responsibly without an external dependency, credential, human decision, or physical device.
- **VERIFY** — implementation exists but current end-to-end evidence is insufficient.

## A. Research, discovery, references, and evidence

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| R-01 | PARTIAL | Add OpenAlex as a third no-key scholarly discovery adapter and provider-native offset pagination for Wikipedia, Crossref and OpenAlex. Android now exposes Wikipedia/Crossref/OpenAlex selection and a next-page control, and refreshes persisted candidates after each page. Remaining: richer filters and query refinement. | Search Wikipedia, Crossref and OpenAlex; normalized results expose provider, stable provider ID, URL, title, date, author and publisher where available. Engine returns provider-native next offsets and has_more; Android paging controls are connected, while richer filters and query refinement remain. |
| R-02 | PARTIAL | Engine now supports provider-native offset pagination for Wikipedia, Crossref and OpenAlex; existing candidate registry deduplicates by canonical URL and records provider/query provenance. Remaining: query refinement and filters; next-page controls are now connected in the Project Research UI. | Repeated searches do not create duplicate reference records; pagination is deterministic and UI can advance pages. |
| R-03 | PARTIAL | Improve source capture so canonical URL, title, publisher, author, publication date, retrieval time, content hash, and capture errors are retained where available. | Open a captured source offline and inspect its provenance. |
| R-04 | TODO | Add source credibility assessment as explicit, explainable dimensions (primary/secondary, expertise, recency, corroboration, conflicts); never label a source absolutely true. | Reviewer can inspect and revise each assessment and its rationale. |
| R-05 | PARTIAL | Add evidence-to-claim coverage, conflicting evidence, missing-evidence indicators, and traceability from script/scene statements back to evidence. | Every factual claim in a plan can be traced to evidence or marked unsupported. |
| R-06 | TODO | Add research collections/tags and link references/evidence to more than one project/workflow stage without copying records. | A workspace reference can be reused across projects and remains workspace-isolated. |
| R-07 | TODO | Add structured research synthesis with fact, interpretation, uncertainty, and open-question separation. | Saved synthesis retains source links and uncertainty notes. |

## B. Creator and reference analysis

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| C-01 | PARTIAL | Android Project now has an Agent chat surface, authenticated local Cybara REST client, provider/gateway setup, persisted session IDs, prepared creator-analysis prompts can be handed directly into Agent chat, and active Workspace:Project MCP scope is re-applied before each turn. Unsent prompts are now persisted per Workspace:Project and restored after app recreation; the Bridge capability map records the initial local Agent chat as implemented while keeping product execution partial. Remaining: build/real-gateway verification, visible session activity and recoverable run state, cancellation/queue controls, structured output handoff, and source-linked result persistence. | A real configured provider returns a persisted result; the UI shows queued/running/failed/completed states, can resume or cancel safely, and links outputs to the active Project and source. |
| C-02 | TODO | Integrate available Cybara MCP analysis operations for text and media inspection, with bounded payloads and explicit user consent. | Text/media analysis returns a persisted result linked to the source reference. |
| C-03 | TODO | Extract transferable craft dimensions: hook, narrative beats, pacing, framing, visual grammar, editing rhythm, sound, captions, transitions, and audience framing. | Analysis output has typed fields, examples, confidence/limitations and source offsets where possible. |
| C-04 | TODO | Separate observable facts from model inference and recommendations; avoid copying source expression or reconstructing protected material. | UI labels evidence vs inference and requires user review before reuse. |
| C-05 | TODO | Add compare mode for multiple references and save reusable craft patterns to workspace knowledge. | User can compare references and selectively save patterns into workspace knowledge. |
| C-06 | BLOCKED | Actual semantic model quality depends on an available provider, gateway configuration, credentials/quota, and network access. Current Android setup supports Kilo's keyless gateway path and selected BYOK providers; OAuth/CLI session reuse and broader no-auth sources are not integrated. No provider response may be fabricated. | A real configured provider returns a traceable result; otherwise UI reports provider unavailable and does not imply free or unlimited access. |

## C. Brief, concept, script, and scene planning

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| P-01 | PARTIAL | Expand the brief to cover objective, audience, channel, content type, format, duration, tone, constraints, CTA, resources, and output requirements. | Brief can be saved, reopened, and revised without losing fields. |
| P-02 | PARTIAL | Project Plan now has a direct handoff that builds an adaptive treatment prompt from Workspace DNA, Project brief, reference metadata, Research items and available assets, then opens Agent chat. The instruction asks Agent to compare three distinct directions and justify a recommendation. Remaining: parse/validate structured response, persist multiple concept candidates, and support explicit select/reject. | Multiple concepts are compared with rationale and can be selected/rejected.
| P-03 | TODO | Connect research evidence and reference craft patterns to concept/script development. | Generated factual statements cite evidence; unsupported statements are flagged. |
| P-04 | PARTIAL | Expand script structures beyond basic editable sections; support format-aware structures, voice-over, dialogue, on-screen text, narration, CTA, and production notes. | At least more than one content format can be planned without forcing video scenes. |
| P-05 | PARTIAL | Improve scene plans with shot size, angle, movement, location, talent/subject, asset requirements, audio, text overlays, transitions, timing, and continuity. | Scene plan contains enough production detail to execute and can be revised safely. |
| P-06 | PARTIAL | Added read-only planning.validate operation and Android validation panel. It checks target-vs-scene duration, empty script/scenes, scene direction, unassigned media requirements, missing/restricted/unresolved assets, and Research items not explicitly verified. Exact repeated scene beats are flagged. Concept validation now reports structured field coverage for angle, hook, audience, promise, format, differentiation and structure, with actionable missing-field findings shown in Planning and Review; the coverage score measures completeness only, not creative quality. Remaining: concept candidate comparison/selection, broader continuity analysis and workspace DNA rule evaluation. | Validation reports actionable findings and does not silently rewrite user content.
| P-07 | TODO | Add regeneration/revision at concept, section, scene, and field level while preserving approved user edits. | Targeted regeneration leaves unrelated approved content unchanged. |
| P-08 | TODO | Support non-video deliverable plans (image, carousel, document, audio and other supported formats) with appropriate structures. | Plan schema and UI adapt to selected deliverable type. |

## D. Media import, asset library, and rights

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| M-01 | PARTIAL | Add import progress, cancellation, retry, duplicate detection, resumable handling where feasible, and clearer storage-limit errors. | Large import failures preserve existing assets and can be retried safely. |
| M-02 | PARTIAL | Media cards now display MIME type, file size, dimensions and a checksum prefix when available; duration is shown when extracted. Asset records already persist checksum and source metadata. Remaining: codec/audio stream details and safe thumbnail/preview generation. | Asset details are visible and persisted after app restart.
| M-03 | PARTIAL | Workspace Media UI now supports text filtering across title, type, MIME type and rights state, with deterministic title sorting. Remaining: collections, tags, bulk linking/unlinking and project-scoped filters. | User can locate and organize assets across a workspace.
| M-04 | PARTIAL | Improve rights review with license type, license URL, source URL, creator, attribution text, commercial-use and modification permissions, evidence, reviewer and review date. | Review record is auditable and can be revised; unknown remains unknown. |
| M-05 | PARTIAL | Manual handoff now blocks assets marked restricted/not_permitted and records warnings for unresolved rights, disallowed commercial use/modification, and missing recorded attribution; rights metadata is included in the handoff manifest. Extend equivalent safeguards to render/production and add a clearer pre-export review surface. | Restricted assets cannot enter a handoff; unresolved rights are visibly flagged with provenance and never marked cleared. |
| M-06 | BLOCKED | Legal permission cannot be conclusively verified by the app without authoritative license/permission evidence and, in ambiguous cases, a human rights decision. | User supplies evidence and explicitly approves; the app records the decision and provenance. |
| M-07 | TODO | Add safe preview/thumbnail generation and cleanup policy for temporary imports and derived files. | Preview generation does not mutate originals; temporary storage is reclaimed safely. |

## E. Editing, rendering, and job orchestration

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| E-01 | PARTIAL | Extend timeline UI beyond add/trim/split/remove: clip reorder, add-track controls for all supported track types, track mute/lock, clip mute/volume and fades are exposed. Android now exposes compatible cross-track movement with backend validation; remaining: direct duration/position editing, transitions and supported effects. | Timeline operations persist and produce the expected rendered result. |
| E-02 | PARTIAL | Expose existing engine support for supported clip properties, transitions, text/image overlays, and adaptive edit planning through validated UI controls. | Each control maps to an allowlisted domain operation and round-trips through persisted state. |
| E-03 | TODO | Add timeline zoom, playhead, scrubbing, preview frames, snapping, and visual track/clip representation. | User can navigate and inspect a timeline at phone width. |
| E-04 | PARTIAL | Verify and complete caption workflow: generation, manual edit, timing, style, track placement, SRT export and burn-in where supported. | Captions remain editable and appear correctly in the rendered output. |
| E-05 | PARTIAL | Android timeline now exposes per-clip mute/unmute and +3 dB gain adjustment for audio/video clips, backed by existing bounded gain validation. Track placement exists. Android now exposes mute/unmute, +/-3 dB gain and 0.5-second fade-in/fade-out toggles for audio/video clips. Remaining: source selection, track-level mixing and mix validation. | Rendered audio is audible, correctly timed, and passes peak/clipping checks.
| E-06 | PARTIAL | Add measurable render progress and accessible logs/errors; verify retry/cancel races and app-process recovery on Android. The engine now re-enqueues persisted queued jobs after Bridge restart and marks orphaned running/cancelling jobs interrupted for explicit retry. | A queued job resumes after Bridge restart; an interrupted job can be retried safely; a long job exposes useful progress/failure detail without duplicate output or lost source assets. |
| E-07 | PARTIAL | Verify render worker invokes FFmpeg/FFprobe in the packaged Debian runtime and that required binaries/codecs are actually provisioned. | On-device render produces a playable artifact and QC metadata. |
| E-08 | TODO | Add render profiles for output dimensions, frame rate, codec, bitrate/quality, audio settings and platform presets. | Chosen profile is recorded and verified against output metadata. |
| E-09 | TODO | Add render preview and compare-before/after for revisions. | User can inspect output before approval. |
| E-10 | BLOCKED | Sustained performance, thermal behavior, storage pressure, codec compatibility and long renders cannot be established from CI alone. | Must be exercised on the target Android device with representative files. |

## F. Review, QC, revisions, and approval

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| Q-01 | PARTIAL | Review tab now exposes the read-only planning validation report; content approval runs the same preflight and is blocked on structural errors. It covers duration, scene direction, media assignment, asset existence/rights and unverified Research links. Review tab now also presents render QC dimensions, duration, codecs, peak/clipping, stream, clip and transition counts. Remaining: consolidate caption/audio/visual/technical render QC and DNA review into one report. | Review report shows each check, result, severity, evidence and remediation. |
| Q-02 | PARTIAL | Planning validation now flags Research not explicitly verified, duration mismatch, missing/restricted/unresolved assets, unassigned media requirements, empty script/scenes, missing scene direction and exact repeated beats. Render QC records stream/codec/audio peak/clipping/duration/dimensions and the Review UI displays these metrics. Remaining: caption overflow/timing checks, per-timecode findings and deeper visual continuity checks. | QC findings are reproducible and point to the affected item/time range. |
| Q-03 | PARTIAL | Strengthen revision workflow so findings can be assigned to a scene/clip/script item, corrected, and rechecked. | A finding can be resolved with a new revision and audit trail. |
| Q-04 | PARTIAL | Ensure approval is bound to an exact immutable output/revision and invalidated when the approved content changes. | Any post-approval change requires a new review/approval. |
| Q-05 | TODO | Add final approval summary and explicit unresolved-risk acknowledgement. | Owner sees unresolved issues before approval. |

## G. Delivery and publishing handoff

| ID | Status | Remaining work | Acceptance evidence |
|---|---|---|---|
| D-01 | TODO | Connect approved render to artifact/gallery and export-package UI. | User can retrieve the exact approved file and verify its checksum. |
| D-02 | PARTIAL | The Project UI creates and verifies a manual handoff ZIP for approved content and a linked account, including copy, media, manifest and checksums. The handoff JSON now retains each asset's rights decision/review, acceptance flag, source URL/provider, creator and attribution when present. Handoff now includes plan-linked Research claims, verdict/verification state, exact evidence quotes and immutable reference snapshots; verification checks snapshot hashes. Remaining: complete platform variant coverage and durable export history. | Export archive contains all selected deliverables and a manifest, with every included file and media checksum verified. |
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
| S-05 | BLOCKED | Physical install, document-provider behavior, battery/thermal impact, and real-device usability require access to a target Android device. The execution checklist and pass criteria are defined in docs/09-ANDROID-DEVICE-ACCEPTANCE.md; all scenarios remain NOT VERIFIED until run on-device. | Install and complete a representative end-to-end project on device. |
| S-06 | TODO | Add backup/restore and workspace export/import with integrity checks. | Workspace can be restored without broken asset links. |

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
