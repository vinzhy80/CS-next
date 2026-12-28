# CS-next — Two-Pass Completion Map

**Canonical branch:** `main`  
**Execution limit:** exactly two work passes. A third pass, retry cycle, follow-up batch, or deferred implementation pass means this execution FAILED.  
**Current assignment:** Pass 1 — complete all in-scope product work. Pass 2 — final verification, then one product debug APK build.  
**Authority:** this is the only active execution map. The complete product requirements remain in `PRODUCT_SPECIFICATION.md`; `PRODUCT_GOAL.md`, `PRODUCT_ACCEPTANCE.md`, `FLEXIBLE_CONTENT_MODEL.md`, `DECISIONS.md`, `EXECUTION_CONTROL.md`, and the current source/inventory provide the detailed requirements and evidence. This map does not narrow them.

## Owner's execution rule

The owner authorizes no more than two executions:

1. **PASS 1 — IMPLEMENT EVERYTHING.** One integrated implementation pass that audits the complete current product, resolves every in-scope gap, integrates all product surfaces, updates evidence/docs, and commits the finished source to `main`. Do not build the APK in Pass 1.
2. **PASS 2 — FINAL CHECKS + ONE APK BUILD.** From the exact final Pass 1 commit, run the complete applicable software/CI acceptance checks once. Only if they pass, build the personal-use product debug APK once from that exact source and preserve the artifact/evidence. Do not start another implementation cycle.

A third pass is failure, not an invitation to split the work into more batches. If Pass 1 cannot close an item, Pass 2 must report the execution as **FAILED / INCOMPLETE**; it must not hide the gap, relabel it complete, or silently defer it. If final checks or the APK build fail in Pass 2, report **FAILED** with the exact evidence. Do not claim success or schedule a third pass.

Small, targeted checks during Pass 1 are allowed when they directly support implementation. The comprehensive final check belongs to Pass 2 and must happen before the APK build. The APK must be built only once, after final checks, from the same commit that passed them.

## Pass 1 — Complete the product, not just the checklist

### 1. Establish the real scope and baseline

- Read `AGENTS.md`, this map, the complete `PRODUCT_SPECIFICATION.md`, `PRODUCT_GOAL.md`, `PRODUCT_ACCEPTANCE.md`, `FLEXIBLE_CONTENT_MODEL.md`, `DECISIONS.md`, `EXECUTION_CONTROL.md`, `WORK_INVENTORY.md`, `STATUS.md`, and relevant architecture/implementation docs.
- Inspect the actual latest `main` source, tests, workflows, and current CI evidence. Reconcile stale claims; do not treat historical notes, percentages, or documentation as implementation proof.
- Build a deduplicated requirement-to-code-to-acceptance matrix covering every applicable requirement in Product Specification §§1–21 and every still-open inventory item. Mark each as implemented with evidence, fixed in Pass 1, explicitly out of scope by approved product decision, or unresolved. No silent omissions.
- Inspect all app screens, Engine, Bridge, MCP/agent contracts, runtime/provisioning, provider paths, persistence, exports, renderers, and workflows as one product. Reuse sound code; replace or remove foundations that block correct behavior.

### 2. Close all product capability gaps

The following domains are mandatory audit and completion lanes. They are not separate batches and must be integrated in this one pass.

- **Product foundation and security:** app lifecycle, authenticated private loopback Bridge, Workspace/Project isolation, validation, safe file/media handling, provenance, rights/access boundaries, error states, cancellation/retry, and truthful capability reporting.
- **Workspace and Project:** flexible Workspace DNA, Project brief and overrides, references/Knowledge/media libraries, multiple Projects, extensible metadata, non-destructive edits, persistence, revision lineage, restart/recovery, and user-controlled approvals.
- **Research and Reference Intelligence:** authorized source discovery/capture, evidence and claim provenance, assessment/uncertainty, direct media preparation, actual image/audio/video modality handoff, timestamp/coverage reporting, semantic analysis when a suitable provider is available, structured persistence and visible results. Never represent metadata/transcript as actual audiovisual inspection. Do not bypass login, DRM, access controls, or platform restrictions.
- **Adaptive creative intelligence:** outcome/context/DNA/evidence-aware decisions; minimum-sufficient workflow; stage skipping/reordering/repetition/branching; flexible content types; optional Script/narration/presenter/music/captions/video; treatment, Concept, Script, Scene Plan, agent execution and resumable review where genuinely applicable. Meet every materially different case in `FLEXIBLE_CONTENT_MODEL.md`; do not force a single genre or sequence.
- **Media readiness and rights:** scene-linked requirements, candidate discovery through supported authorized sources, explicit rights/attribution review, user approval, eligible acquisition/import, scene attachment, provenance, and truthful unavailable/failed states.
- **Production and editing:** non-destructive revisioned Edit Projects; appropriate tracks/clips; clip/track operations; sequencing, trim/split/reorder/move/remove; transitions/composition/text/overlays; audio mix/gain/fades/ducking/loudness where required; preview/render parity; queue/cancel/retry; platform variants; output-specific render paths. Do not call a limited operation set a complete editor.
- **All deliverable types:** video, audio, still image, animation, carousel, document/article/social copy and extensible custom types. A valid non-video task must not be forced into video scenes. Implement only the format capabilities promised by the specification and expose unsupported capabilities honestly.
- **Quality, export, and delivery:** content/creative/technical/rights/platform QC as applicable; real output files; checksums and source/revision lineage; captions/subtitles with honest timing/ASR status; export/archive integrity; Open/Share; manual publishing handoff; user final approval. No false claims of upload or scheduling.
- **Accounts and learning:** multiple Workspace accounts without arbitrary small limits; performance snapshots, comparable trends, evidence-ranked recommendations and clear unavailable connector states. Do not invent metrics or silently mutate DNA. Platform API connectors/automated publishing are not required unless an approved decision and supported authorized integration exist.
- **Android product experience — complete rebuild, not a restyle:** treat the current UI and user journey as rejected. Replace the full presentation layer and interaction model across Home, Workspace, Project, Studio, Research, Library, Editing, Inbox, Explore, Copilot, DNA, provider settings, and all other existing product surfaces. Do not preserve old screen compositions, setup-first flows, forms/cards, navigation, or interaction patterns for continuity. Build a goal-first creative workspace: launch directly into a clear create/resume action; defer optional Workspace DNA/provider/runtime configuration until contextually needed; allow useful work without optional setup; reveal only the controls relevant to the current task; make navigation and recovery understandable without technical knowledge. Keep provider/runtime diagnostics out of ordinary creative screens. Preserve and reconnect sound backend/domain functionality; do not discard working Engine, Bridge, persistence, runtime, or creative capabilities merely because their UI is replaced. Every screen needs a clear purpose, useful default/empty state, primary next action, loading/success/failure/retry feedback, state continuity, accessible responsive phone layout, and task-level acceptance evidence. A visual restyle that retains the old friction is a failure. Verify source and Robolectric/JVM behavior, not physical-device behavior. Follow the full owner decision in `docs/DECISIONS.md` under “Android product UX — owner decision (2026-12-29).”
- **Runtime, providers, and cost:** product-managed Debian-compatible ARM64 runtime and private Bridge; Cybara integration as currently decided; truthful provider availability and keyless/BYOK/CLI/OAuth modes where supported; no mandatory on-device LLM; no silent paid provider/infrastructure use; practical resource and security bounds.
- **Integration and recovery:** ensure screens, agent, Bridge, Engine, MCP, persistence, Jobs, assets, revisions, render outputs, export and publication handoff use matching contracts and IDs end to end. Resolve broken links, stale state, duplicate workflows, and cross-screen inconsistencies.

### 3. Close the inventory without carrying stale work forward

- Re-audit every remaining-work item and historical note in `WORK_INVENTORY.md`; verify against current source before accepting it.
- Explicitly reconcile A–H and all later dated implementation entries, including scene media readiness, editing/timeline, multimodal reference intelligence, adaptive workflow, account performance, captions, variants, render queue, cross-screen recovery, and Studio artifact forms.
- Preserve already-working capabilities; do not rebuild or count them twice. Fix regressions and incomplete integration rather than adding duplicate endpoints/screens.
- For every requirement, record the exact source path/behavior and acceptance evidence. If genuinely impossible because an external capability/credential is unavailable, record **SKIP / NOT VERIFIED**, exact reason and impact. A required acceptance item left unresolved makes the two-pass execution **INCOMPLETE**, not 100%.
- Update `WORK_INVENTORY.md`, `STATUS.md`, and `SESSION_STATE.md` so they describe the actual final Pass 1 source and distinguish implemented, software-tested, provider-verified, built, and not verified.

### 4. Pass 1 exit gate

Pass 1 is complete only when:
- every applicable Product Specification and Product Acceptance requirement has a disposition and none is silently omitted;
- all in-scope implementation and integration fixes are committed to `main`;
- focused checks needed during implementation have been run and failures corrected;
- no known in-scope regression, placeholder, dead control, mock-only success path, or disconnected backend-only feature is misrepresented as delivered;
- documentation and inventory match the actual source;
- the exact final Pass 1 commit SHA is recorded;
- no APK has been built in Pass 1.

If any required item remains unresolved, Pass 1 is not complete and the overall two-pass target cannot be reported as successful.

## Pass 2 — Final verification, then one APK build

1. Freeze the exact Pass 1 `main` commit. No source edits after the final verification begins.
2. Run the complete applicable final software acceptance set against that exact commit: full Python/domain suite; Android Kotlin compile and Robolectric/JVM suite; MCP/Cybara contract and script checks; real-media/FFmpeg checks available in CI; security/validation regressions; product acceptance scenarios that can be exercised without a physical device or unavailable external credentials.
3. Review every result. Any failure means **FAILED**. Do not bypass, weaken, delete, or relabel a failing test to force green. A check requiring unavailable external credentials must be explicitly **NOT VERIFIED/SKIPPED**, with its product impact stated; it cannot be described as passed.
4. Only after applicable final checks pass, run the supported product debug APK build **once** from the same frozen commit. Do not build diagnostic APK as a substitute. Do not build a release variant.
5. Verify build exit status, artifact existence, package/application ID, product launcher/manifest, version, artifact size and SHA-256; upload/preserve the product debug APK artifact and record its exact workflow/run, source commit and download location.
6. Update `STATUS.md`, `WORK_INVENTORY.md`, and `SESSION_STATE.md` with exact test/build evidence and final disposition. These documentation updates must not change the source commit that was tested/built; if a source change is needed, the two-pass execution has failed rather than silently triggering another build.

## Explicit exclusions — never count as pending work

- Physical-device testing, installation on the owner's phone, device screenshots, clean-install device acceptance, and device-only runtime checks.
- Release signing, signed-release APK, owner keystore, signing credentials/secrets, and release distribution.
- Automatic social-platform publishing or analytics connectors where no authorized supported integration has been approved; manual publishing handoff is the required foundation.
- Paid inference/infrastructure without explicit owner opt-in.
- Bypassing DRM, login, private access, or platform restrictions.

These exclusions are not blockers, acceptance gates, SKIPs, or progress deductions. A software/CI test is still in scope. Build target is the personal-use product debug APK.

## Required final report

Use only evidence tied to the exact final source:

- **Pass 1:** completion result, all implementation areas closed, commit SHA, unresolved required items (must be none for success).
- **Pass 2:** exact workflow/run and commit; each final check PASS/FAIL/NOT VERIFIED/SKIPPED; one product debug APK build result; artifact filename, size, SHA-256 and location.
- **Outcome:** **SUCCESS** only if Pass 1 is complete, Pass 2 applicable checks pass, and the one APK build succeeds. Otherwise **FAILED / INCOMPLETE** with exact remaining items.
- Never use an unsupported percentage, never call physical testing/signing unfinished, and never claim install/device verification.
