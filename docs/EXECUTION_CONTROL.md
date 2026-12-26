# CS-next Execution Guidance

**Authoritative product definition:** [docs/PRODUCT_GOAL.md](PRODUCT_GOAL.md) and [docs/PRODUCT_SPECIFICATION.md](PRODUCT_SPECIFICATION.md). **Current implementation/evidence:** [docs/WORK_INVENTORY.md](WORK_INVENTORY.md), [docs/STATUS.md](STATUS.md), and [docs/READINESS_ASSESSMENT.md](READINESS_ASSESSMENT.md). Historical notes in SESSION_STATE are not current status when superseded by newer dated evidence.

Do not ask the owner to choose between finishing the Content Studio UI and delivering its Android APK. They are parts of one product goal. Inspect current source and evidence first; ask only for a genuinely unresolved decision, authorization, or physical-device action. Reload repository guidance into the active agent context; commits do not alter an already-running session.

CS-next exists to become a usable Content Studio. Work should produce working product behavior, not more process.

## Overall product direction

CS-next is one Android-first, general-purpose **Content Intelligence & Production System**, not an agent demo, chat clone, runtime manager, or collection of technical screens.

Its two connected intelligence foundations are:

1. **Adaptive Content Creation & Production Intelligence** — understand the brief, Workspace DNA, references, audience, research, available assets, and constraints; then develop original concepts and produce the requested content type with appropriate content grammar, media composition, pacing, editing, and quality checks.
2. **Adaptive Human–AI Interaction Intelligence** — understand user intent and working context, choose when to ask versus act, coordinate tools and agents, explain consequential choices, preserve progress, and adapt interaction to the task without making the user manage technical internals.

The main user surface is a visual/content-preview-first Creative Workspace with integrated conversational assistance and contextual actions. It is not a chat-only interface. Workspace DNA, Project brief, references, storyboard, assets, active output, and production state should remain connected and navigable. Keep the Android UI compact, neutral, touch-friendly, and useful on a phone; no orange by default, decorative clutter, or generic dashboard patterns.

Workspace owns reusable identity and context:
- **Core DNA:** identity, niche/positioning, audience, editorial principles, quality standards, and boundaries. Changes to foundational identity require user approval.
- **Creative DNA:** storytelling, tone, humor/emotion, visual/audio character, and editing preferences. It guides style without forcing identical outputs.
- **Adaptive DNA:** learned, evidence-backed preferences and performance signals. It may evolve within user-defined boundaries; it must not silently rewrite Core DNA.

A Project belongs to one Workspace and owns its brief, task-specific overrides, research, plans, jobs, deliverables, review, and approval. Explicit Project instructions take precedence over Workspace defaults for that work. Research and provenance remain available throughout the workflow.

## Product capability flow

The system must be able to move flexibly through:

**Intent/brief → research and reference understanding → concept → script or equivalent content plan → storyboard/scene plan → media discovery/acquisition → production and editing → QC/revision → variants and metadata → export/publishing handoff.**

This is a capability map, not a mandatory wizard. Users can enter at a relevant point, repeat steps, omit irrelevant artifacts, and work across video, image, text, audio, podcast, carousel, social posts, articles, and future formats. Do not force all deliverables into a video-only or fixed linear pipeline.

For accessible audiovisual references, actual image frames and audio signals must be inspected. Transcript, title, metadata, and thumbnail are supplementary only. Preserve original-media timestamps, source provenance, modality coverage, evidence, interpretations, and unknowns. A transport success, prompt instruction, or structured response is not proof of semantic perception. Partial access must remain explicitly partial.

## Execution priority

Prioritize by user-visible product value and dependency, not by whichever subsystem is easiest to integrate.

### P0 — Make the core creation loop real

- Close the critical path from Workspace/DNA and Project brief through research, reference intelligence, concept/scene planning, actual media output, review, and export.
- Finish and verify real multimodal reference understanding: prove that a compatible model receives actual image/audio payloads, interprets them, grounds observations in original-media locators, distinguishes observation from inference and unknowns, and persists the result for the correct reference.
- Ensure agent/tool execution operates against the active Workspace and Project scope, reports actual outcomes, resumes safely, and respects approvals and DNA boundaries.
- Keep the product app coherent: visual workspace, contextual AI assistance, research, assets, jobs, and outputs must be parts of one experience rather than separate diagnostic surfaces.

### P1 — Complete production capability

- Expand real editing/composition beyond isolated transforms: multi-clip sequencing, overlays/text/captions, transitions, audio mixing, timing, and format/platform variants as required by the task.
- Make asset discovery, rights/access states, acquisition, source attribution, and media-library reuse work across supported asset types.
- Ensure QC checks the actual rendered artifact and user constraints, not only metadata or success flags.

### P2 — Close the learning and distribution loop

- Build on the account-performance foundation to support meaningful content/format cohorts, retention normalization, evidence-ranked recommendations, and user-reviewed learning.
- Add platform analytics/connectors only where authorized access and actual data retrieval are verified.
- Prepare publishing packages and manual handoff by default; connected publishing, scheduling, and analytics must not be claimed until implemented and authorized.

### Release acceptance — separate from feature development

- Continue independent source and product work without waiting for routine device checks.
- Use automated and JVM tests for deterministic behavior; use the physical Android device for behaviors that depend on ARM64 runtime, Android lifecycle, SAF, media codecs, system choosers, resource use, or real provider/network behavior.
- Keep diagnostic APKs separate from the product experience. The diagnostic flow must remain one integrated run with exactly two controls: `UJI SEMUA` and `COPY LOG`. Do not spend product effort polishing diagnostic scrolling or appearance.
- A successful build, test fixture, fake server, or diagnostic run proves only its stated scope. Product acceptance requires real end-to-end behavior on the target Android environment. Release signing must use owner-controlled credentials; never fall back to a debug key for release.

## Architecture and cost boundaries

- Android, Debian/PRoot, Python Engine, Cybara, MCP, Bridge, FFmpeg, providers, and adapters are replaceable infrastructure. Keep contracts stable where useful, but replace components that block a better working solution.
- The product must remain understandable and useful when an AI provider is unavailable. Support suitable free, BYOK, OAuth/CLI, local-service, and no-auth modes where actually available; do not assume every provider requires an API key.
- Never silently incur charges, switch to a paid provider, or require on-device local LLM inference.
- Keep runtime services private to the app, Bridge authenticated and loopback-only, credentials protected, and Workspace/Project access scoped.
- The user retains final approval for consequential edits, exports, and publishing.

## How to execute

- Work on the highest-value product task that can be advanced now. Prefer complete vertical slices over isolated scaffolding.
- Inspect the latest source, branch, tests, and evidence before changing code. The canonical integration branch is `main`; do not silently treat an unmerged feature branch as integrated.
- Keep changes focused. Do not create extra plans, stages, gates, templates, or documents unless they solve a demonstrated problem.
- Do not make the owner perform repository work or collect information available through connected tools.
- Ask only for a genuine product choice, access/credential authorization, destructive action, or physical-device action that cannot be performed remotely.
- Existing architecture, components, and provider choices may be replaced when a better practical solution is available. Do not preserve them merely for continuity.

## Mandatory focused execution order

Follow [Focused Execution Workflow](WORKFLOW.md) as the controlling day-to-day process. Select one concrete product outcome, inspect only the relevant current state, implement it, run small focused checks where useful, record the actual result, and continue to the next unblocked task. Keep the work aligned with the product goal; do not drift into repeated planning, unrelated cleanup, optional integrations, or broad troubleshooting.

Use **SKIP** for major blockers that are difficult or disproportionate to remove in the current task. Record the blocked behavior, reason, impact, attempts/evidence, and revisit condition in the work inventory/status. Skip only the blocked portion, preserve it as unfinished, and continue with independent work. SKIP never means deleting an approved requirement or claiming completion.

During development, checks must remain small and task-focused. Comprehensive testing belongs at the end, after implementation and source review are complete. The final order is: complete implementation → review accumulated changes → comprehensive final test/integration pass → fix critical failures and rerun only necessary affected checks → build APK/artifact → report evidence and remaining limitations. Do not run repeated full test campaigns or APK builds mid-development. Unavailable tests/devices must not stop independent implementation.

## Testing and evidence

- Run checks that are available and relevant to the change. A missing tool, unavailable device, or manual-only check is not a reason to stop unrelated implementation.
- Tie every result to the exact source snapshot, command, environment, and output. State PASS, FAIL, NOT VERIFIED, or SKIPPED accurately.
- Tests are a means of finding defects, not permission gates for unrelated work. During implementation, run only focused checks. Defer the comprehensive test/integration pass to the final stage described above.
- Android product APK workflow must run only after the matching Core tests workflow succeeds; it must run Android JVM/Robolectric screen tests before assembling diagnostic/product APKs. The separate runtime-diagnostic APK follows successful completion of that Android workflow. Manual build dispatch is an explicit override; do not treat a build as a substitute for failed or skipped tests.
- Never report a feature as complete based only on a file, screen, endpoint, record, or test definition. Describe the behavior actually exercised and its known limits.

## Repository and safety

- Repository: `vinzhy80/CS-next`, canonical integration branch: `main`.
- Keep CS-next independent from legacy repositories unless the owner explicitly changes that direction.
- Protect user data, credentials, local files, and media provenance. Keep the Bridge authenticated and loopback-only. 

## Owner execution directive — delivery speed and minimum batch value

The owner's latest instruction is to finish CS-next as soon as reasonably possible, with no avoidable delay, stalled work, or progress theater.

- Treat one completed execution batch as a substantial product increment targeting at least **10 percentage points of overall product completion**, measured against the approved product acceptance scope—not 10% of a tiny subtask or number of files.
- A batch must deliver working, user-visible behavior across a coherent vertical slice. Documentation, planning, issue creation, scaffolding, test-only changes, UI-only placeholders, or isolated endpoints do not count toward the 10-point target.
- Do not promise that every individual commit or technically indivisible fix will independently add 10 points. Group necessary small changes into one coherent delivery batch and report the measured product impact honestly. If a meaningful 10-point batch cannot be achieved because of a real dependency, record that blocker as **SKIP**, its evidence and revisit condition, then immediately continue with another independent high-value batch.
- Prefer finishing one end-to-end capability over spreading effort across many incomplete subsystems. Prioritize the shortest critical path to a personally usable APK and the owner's full product goal.
- Do not pause for optional architecture debate, routine device testing, broad test cycles, release signing, public distribution, or provider integrations that are not needed for the active slice. Preserve security and data-integrity requirements.
- Keep the work inventory current after each completed batch. Every report must show **Sudah** and **Belum**, exact commits, delivered behavior, evidence, and remaining blockers.
- Do not claim a percentage increase from code volume. Recalculate against weighted acceptance outcomes and count only newly working behavior.



## Owner directive — five separate completion increments (authoritative, 2026-12-26)

The owner has clarified the completion target. This section supersedes any earlier wording that describes the target as "10 percentage points", "10% of remaining work", or otherwise interprets it differently.

- The agreed starting baseline is **50% overall product completion**.
- The remaining **50%** must be delivered as **five separately executed work parts**, each targeting a **10 percentage-point increase in overall product completion**:
  1. Part 1: 50% → 60%.
  2. Part 2: 60% → 70%.
  3. Part 3: 70% → 80%.
  4. Part 4: 80% → 90%.
  5. Part 5: 90% → 100%.
- **One part is one distinct execution batch.** Do not combine all five parts into one batch, and do not treat five subtasks inside one batch as satisfying the owner's instruction. Complete and report one part before starting the next.
- Each part must deliver a coherent, working product capability or vertical slice against the approved product scope. Documentation, planning, issue creation, scaffolding, test-only changes, placeholder UI, and isolated endpoints do not count as the required progress.
- Before each part, inspect the current `main` branch and evidence. Reuse completed work; do not redo features already implemented. Select and finish the highest-value deliverable that fits that part.
- The percentages are overall product-completion estimates against the full approved product acceptance scope, not percentages of the remaining balance, a single subsystem, or code volume. Recalculate honestly from newly satisfied acceptance outcomes. Do not force a 10% claim if evidence does not support it; explain the gap and continue work within the same part until the intended outcome is delivered, or mark a genuine blocker **SKIP** with evidence and revisit condition.
- Keep the part sequence and current baseline visible to every agent in its active instructions. Agents must read this file and `docs/WORKFLOW.md` before acting. If an agent session is already running, its operator must reload the repository guidance; a Git commit cannot update an already-loaded context.
- Every part's report must contain **Sudah** and **Belum**, delivered behavior, exact commit(s), verification evidence/status, remaining work, and the next part's target. Never claim 100% while any required product acceptance outcome remains incomplete.

**Current execution position:** Part 2 delivered (70%); Part 3 is next and targets 80%. Part 2 added timeline transitions (clip transition_in/transition_out model, validation, Bridge and MCP support, Android transition controls, and xfade render with duration accounting, transition_count in QC/verify). Part 1 delivered timeline visual compositing (media overlay layers and timed text/caption layers), Bridge clip add/update, Android layer controls, and scoped MCP timeline render/verify tools. Verification and remaining limits are recorded in `docs/STATUS.md`. Keyframes, preview, and physical-device acceptance remain open.
