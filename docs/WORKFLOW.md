# CS-next — Focused Execution Workflow

**Read the root [AGENTS.md](../AGENTS.md) first.** It identifies the only active work part, its target, the required report format, and the owner's current instruction. This file does not define or duplicate the progress schedule.

## Execute the active part

1. **Choose:** Work only on the currently active part authorized in `AGENTS.md`. Do not start a later part.
2. **Inspect:** Check the latest `main` branch, relevant implementation, `WORK_INVENTORY.md`, and `STATUS.md`. Reuse completed work; do not redo it.
3. **Scope:** Identify one coherent, user-visible capability that advances the approved product specification and fits the active part.
4. **Implement:** Deliver working behavior end to end. Documentation, planning, scaffolding, test-only changes, placeholder UI, and isolated endpoints do not count as a completed product outcome.
5. **Focused check:** Run small, relevant checks during development where useful. Do not launch broad test campaigns or routine device-testing cycles in the middle of implementation.
6. **Record:** Update actual implementation evidence/status and commit the change to `main`.
7. **Report:** Use the exact headings **Sudah**, **Belum**, and **Progres**. Include behavior delivered, commit SHA, actual checks/evidence, unfinished/unverified/SKIP items, evidence-based progress estimate, and the next authorized target.
8. **Stop:** After reporting the active part, do not begin the next part until the owner or coordinating instruction explicitly advances the schedule.

## Major blockers

Use **SKIP** only when a blocker is substantial, difficult or impractical to remove in the current part, depends on unavailable access/hardware/external services, or would consume disproportionate time while other valuable work can continue.

When marking something SKIP, record:
- the exact blocked behavior;
- why it is blocked and what was attempted or established;
- impact on the product;
- the condition that would make it reasonable to revisit.

Keep the skipped requirement visible. Skip only the blocked portion and continue with independent useful work. SKIP does not remove an approved requirement or count as completion.

## Testing and final build

During implementation, use only small, targeted checks that help validate the current change. Do not let unavailable tests, devices, test infrastructure, or unrelated failures block independent implementation.

After implementation for the overall product is complete:
1. Review accumulated changes and resolve obvious issues.
2. Run the required comprehensive test/integration pass as the final verification stage.
3. Fix critical failures and rerun only affected checks or the necessary final suite.
4. Build the intended APK/artifact after the final test stage.
5. Report exact commits, test scope/results, build result, and limitations.

Do not repeatedly run full suites or build APKs after every small change. A build does not prove tests passed.

## Working discipline

- Keep one primary task in focus. Parallelize only independent work with clear ownership and non-overlapping files.
- Avoid branch proliferation, duplicate agents, conflicting instructions, and repeated handoffs.
- Do not create extra plans, audits, process documents, or test campaigns unless they directly remove a demonstrated obstacle.
- Preserve the full approved product scope; do not narrow CS-next to one genre, format, example, or subsystem.
- Never claim completion based only on a plan, file, screen, endpoint, mock, or test definition.
- Every report must distinguish implemented, verified, unverified, and skipped work.
