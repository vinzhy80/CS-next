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

## Where the detailed rules live

- `docs/EXECUTION_CONTROL.md`: product direction, priorities, and engineering constraints.
- `docs/WORKFLOW.md`: how to execute and report work.
- `docs/PRODUCT_GOAL.md` and `docs/PRODUCT_SPECIFICATION.md`: approved product outcome and acceptance scope.
- `docs/WORK_INVENTORY.md` and `docs/STATUS.md`: current implementation evidence and unfinished work.

Read the relevant product and workflow references after this file. They are supporting references; **they do not change the five-part order above**. If any old note or task conflicts with this owner instruction, follow this file and the latest owner decision.

## Non-negotiable product boundaries

- Build one general-purpose, Android-first Content Studio; do not narrow it to one genre or format.
- Prioritize usable end-to-end product behavior over infrastructure, process, and documentation.
- Keep the user in control of consequential edits, export, and publishing approval.
- Do not silently incur paid-provider or infrastructure costs.
- Work on the canonical `main` branch unless isolation is genuinely required.
- Never claim work, tests, commits, or verification that did not happen.

**Active position: baseline 50%; Part 1 is the only part currently authorized to execute; target 60%.**

If your agent session was already running before this instruction changed, reload this file and stop any work that conflicts with the active part.