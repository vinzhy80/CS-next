# CS-next — Instructions for Every AI Agent

**READ THIS FILE FIRST. Do not start work until you have read it.**

## Repository is the sole source of truth

- The canonical source of truth for CS-next is this repository on the `main` branch: product requirements, owner decisions, agent instructions, implementation, acceptance criteria, and progress evidence must be recorded here.
- Do not rely on ChatGPT memory, prior chat summaries, or an agent's remembered context as authority. They may be incomplete, stale, or unavailable.
- Before acting, read the relevant current files from `main` and inspect the actual implementation/evidence. If a required decision or constraint is not present in the repository, do not invent it or treat a chat recollection as an approved repository decision; record the uncertainty and seek the owner's direction when it materially blocks work.
- When the owner makes a durable product decision or changes a requirement, update the appropriate canonical repository document and commit it to `main`. A statement in chat is not a durable project rule until it is captured in the repository.
- Progress claims must be supported by current source, commits, tests, build artifacts, or other reproducible evidence in the repository/CI. Historical notes are pointers, not proof of current behavior.
- Keep handoff information in repository files so any authorized agent can resume without relying on private conversational memory.

## Single active task assignment

- `docs/ACTIVE_BATCH.md` is the **only** document that defines the concrete scope, deliverables, acceptance criteria, and two-pass completion map. Read it before choosing or starting implementation work.
- `docs/PRODUCT_SPECIFICATION.md` defines the complete product requirements; it outranks any narrow batch example.
- `docs/FLEXIBLE_CONTENT_MODEL.md` is the binding product standard for goal-directed adaptive intelligence, creative flexibility, conditional workflows, reference learning, and the acceptance cases that demonstrate those behaviors. Read it before changing creative workflows, agent behavior, content schemas, or production stages.
- `docs/WORK_INVENTORY.md` records implementation evidence and remaining gaps. Inspect current source before trusting historical notes.
- `docs/EXECUTION_CONTROL.md` contains engineering and cost boundaries. `docs/WORKFLOW.md` contains execution/reporting conventions.
- `docs/STATUS.md` and `docs/SESSION_STATE.md` are evidence/handoff records; they do not create or override task assignments.

If any historical note conflicts with `AGENTS.md` or `docs/ACTIVE_BATCH.md`, follow the latter and correct the stale note when it materially misdirects agents. Do not create another competing task plan.

## Non-negotiable product boundaries

- Build one general-purpose, Android-first Content Studio; do not narrow it to one genre or format.
- CS-next is a **goal-directed adaptive creative system**, not a rigid wizard, a fixed pipeline, or a collection of forms. Determine the outcome and context first; choose only relevant stages, artifacts, tools, and checks.
- Structure is a support mechanism, not a gate. A valid task may skip, repeat, reorder, or branch around stages. Never require an artifact (including Script, narration, subtitles, presenter, music, or video scenes) unless the selected deliverable genuinely needs it.
- Analyze references for transferable techniques and evidence; never overfit to one example or copy its subject as a universal template.
- Keep research and source verification available wherever factual claims or reference-derived decisions require them.
- Distinguish observed evidence, hypotheses, and preferences. Learning may create reviewable candidate knowledge; it must not silently rewrite user-owned DNA or approved rules.
- Be honest about capability boundaries. Do not simulate unavailable analysis, processing, provider access, or verification.
- Prioritize usable end-to-end product behavior over infrastructure, process, and documentation.
- Keep the user in control of consequential edits, export, and publishing approval.
- Do not silently incur paid-provider or infrastructure costs.
- Work on the canonical `main` branch unless isolation is genuinely required.
- Never claim work, tests, commits, or verification that did not happen.


If your agent session was already running before this instruction changed, reload this file and stop any work that conflicts with the active part.


## Owner communication and truthful execution

- Follow the owner's latest explicit instruction as written. Do not replace it with an assumption, an older plan, an agent's preference, or a convenient interpretation.
- Keep replies and progress reports concise. Do the work; do not substitute long explanations, repeated plans, or promises for implementation.
- Ask only when a missing decision genuinely blocks safe or correct execution. Do not ask for information already present in the repository.
- Never invent the owner's words, decisions, progress, approvals, or intent. If the exact instruction cannot be verified in the repository, say so plainly and ask only if it materially affects the work.
- Do not use fixed progress percentages or declare completion from historical status notes. Reassess actual current implementation against product requirements and acceptance evidence on `main`; distinguish implemented, tested, built, and device-verified states.
- **UI/UX is part of the product and MUST be included in the overall 0–100% completion assessment.** Count the actual Android user experience alongside backend/engine capabilities: navigation and screen coverage, clear next actions, understandable Indonesian labels, progressive disclosure, responsive/touch-friendly layouts, accessibility, loading/empty/error/retry feedback, state preservation, and end-to-end usability. A backend-complete feature with an absent, confusing, disconnected, or unusable user surface is not complete. Do not report UI as optional polish or exclude it from the overall percentage.
- A successful APK build does not prove that the product is adaptive, intelligent, or functionally complete. Validate the actual product behavior against `docs/PRODUCT_SPECIFICATION.md` and `docs/FLEXIBLE_CONTENT_MODEL.md`.
- **Physical-device testing is excluded from the CS-next completion/acceptance scope. Do not schedule it, request it, or count its absence as unfinished work.**
- **Release signing, owner keystore, and signed-release APK are excluded from the CS-next delivery scope. Do not request credentials, create signing tasks, or count their absence as unfinished work.**
- Build and verify the personal-use product APK using the repository's supported debug build path. Report build evidence separately from runtime/device verification; do not imply the APK was installed or tested.
- Report only concrete changes and evidence. If no change was made, say so; if a claim is not verified, label it NOT VERIFIED.

## Owner's operational constraints — 28 December 2026

These constraints apply to the current APK update/setup work and must be read together with the product scope above:

- **Do not shift avoidable work to the owner.** Use available repository and GitHub capabilities directly. Do not present a manual GitHub configuration step as if the requested fix were completed. If an operation genuinely requires owner-only access that the connected tools do not provide, state the exact limitation and what remains blocked.
- **APK updates must preserve app data.** Keep the product application ID and signing identity stable across builds, and increase versionCode. Never tell the owner to uninstall for an ordinary update. Uninstalling destroys the app-private Debian/PRoot runtime and forces first-run provisioning again.
- **First-run setup must be understandable.** Show meaningful named stages and explanations, retain the latest known stage while low-level logs continue, show only measured download percentages, and never invent an ETA or an overall percentage. Raw shell logs are not an acceptable user-facing progress experience.
- **Do not call the update/setup work complete merely because source or documentation changed.** Distinguish source changes, APK build availability, install compatibility, and actual runtime persistence. Do not claim an update-compatible APK exists until the build artifact and signing identity are evidenced.
- **Honor the owner's explicit test constraint for the task at hand.** If the owner says to complete a specific work item without testing, do not manually run tests or initiate a test workflow for that item. Report it as not tested; do not imply verification. This task-level instruction does not silently rewrite the product's general acceptance policy.

## Mandatory two-pass completion protocol

- `docs/ACTIVE_BATCH.md` is the sole execution map and authorizes exactly two passes: Pass 1 completes all in-scope product implementation/integration and commits the final source; Pass 2 runs final software acceptance checks and then performs one personal-use product debug APK build.
- Do not split work into more batches, ask the owner to authorize a third pass, or start another implementation/build cycle. A third pass means the two-pass execution FAILED.
- Pass 1 must audit the complete Product Specification and Acceptance requirements against current source and reconcile every open inventory item. No feature, screen, integration, deliverable type, or acceptance gap may be silently ignored.
- Do not build an APK during Pass 1. In Pass 2, freeze the Pass 1 commit, run final applicable checks first, then build the product debug APK exactly once from that same commit.
- Any unresolved required item, final-check failure, or APK build failure means FAILED/INCOMPLETE. Do not hide gaps as SKIP or claim success without evidence.
- Physical-device testing and release signing remain explicitly excluded, not pending work or blockers. The only APK target is the personal-use product debug APK.
