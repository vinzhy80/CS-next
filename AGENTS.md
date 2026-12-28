# CS-next — Instructions for Every AI Agent

**READ THIS FILE FIRST. Do not start work until you have read it.**

## Current owner instruction — mandatory

The owner set the current overall completion baseline at **50%**. Finish the remaining work in **five separate execution batches**, in this exact order:

1. **Part 1:** 50% → 60%
2. **Part 2:** 60% → 70%
3. **Part 3:** 70% → 80%
4. **Part 4:** 80% → 90%
5. **Part 5:** 90% → 100%

**One part = one separate work session/batch.** Do Part 1 only, finish it, commit it, and report it before anyone starts Part 2. Never combine the five parts into one batch. Do not split one part across agents in a way that causes overlapping or competing work. If another agent is already handling the active part, coordinate instead of starting a second implementation.

Each part must deliver a real, usable product capability—not documentation, planning, scaffolding, test-only work, or isolated endpoints. Inspect `main` and current evidence first; do not redo completed features. Work toward the target honestly: percentages are overall product completion, not code volume or percentage of remaining work. Do not claim the target was reached without evidence. If a genuine major blocker prevents one item, record **SKIP**, its evidence and revisit condition, then continue with another useful item within the same part.

Every part must be reported with these exact headings:
- **Sudah** — working behavior delivered, commit SHA, and checks/evidence.
- **Belum** — unfinished, unverified, or SKIP items.
- **Progres** — baseline, completed part, evidence-based current estimate, and next part.

## Critical terminology — do not confuse progress parts with product data

In owner instructions and progress discussions, **"Bagian 1", "Bagian 2", "Bagian 3", "Bagian 4", and "Bagian 5" mean only the five overall product-completion stages listed above**. They do not mean:
- an item/section/row in a script, storyboard, scene list, plan, document, or UI;
- a field or record such as `label`, `text`, or `notes`;
- a function, module, endpoint, database object, workspace, or project;
- a third implementation subtask inside a feature.

The active owner instruction is **Part 1 (50% → 60%)**. Therefore, if the owner or coordinator says "work on the next part", "Bagian 1", or refers to one of the five numbered completion parts without explicitly naming a product artifact, treat it as the overall completion stage. Do not reinterpret it as a script section or code object because a matching name appears in the source.

Only treat "part/section 3" as a product artifact when the surrounding instruction explicitly identifies that artifact—for example, "scene 3 in this storyboard" or "third section of the script". If the context is genuinely insufficient, ask one concise clarification; do not invent field values or request workspace/project IDs that are not required for the identified task.

**Do not ask the owner for `workspace_id`, `project_id`, `label`, `text`, or `notes` merely because the phrase "Bagian 3" appears.** First identify whether the request refers to the owner-mandated progress schedule. For the current schedule, Part 3 is 70% → 80%, and it is not the active part yet.

## Repository is the sole source of truth

- The canonical source of truth for CS-next is this repository on the `main` branch: product requirements, owner decisions, agent instructions, implementation, acceptance criteria, and progress evidence must be recorded here.
- Do not rely on ChatGPT memory, prior chat summaries, or an agent's remembered context as authority. They may be incomplete, stale, or unavailable.
- Before acting, read the relevant current files from `main` and inspect the actual implementation/evidence. If a required decision or constraint is not present in the repository, do not invent it or treat a chat recollection as an approved repository decision; record the uncertainty and seek the owner's direction when it materially blocks work.
- When the owner makes a durable product decision or changes a requirement, update the appropriate canonical repository document and commit it to `main`. A statement in chat is not a durable project rule until it is captured in the repository.
- Progress claims must be supported by current source, commits, tests, build artifacts, or other reproducible evidence in the repository/CI. Historical notes are pointers, not proof of current behavior.
- Keep handoff information in repository files so any authorized agent can resume without relying on private conversational memory.

## Single active task assignment

- `docs/ACTIVE_BATCH.md` is the **only** document that defines the concrete scope, deliverables, acceptance criteria, and five-batch outcome map. Read it before choosing or starting implementation work.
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

**Active position: baseline 50%; Part 1 delivered (60%); Part 2 delivered (70%); Part 3 delivered (80%); Part 4 delivered (90%); Part 5 delivered (100%) on 27 December 2026. Owner instruction excludes large/full tests and the product APK build from the 100% definition; those remain separate final acceptance evidence, together with physical-device acceptance, live provider/model runs, and owner-signed release APK (SKIP).**

If your agent session was already running before this instruction changed, reload this file and stop any work that conflicts with the active part.
