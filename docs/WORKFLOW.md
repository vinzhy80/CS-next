# CS-next — Focused Execution Workflow

This document defines the mandatory day-to-day execution order for all contributors and agents. The goal is to finish useful CS-next product work without allowing avoidable process, repeated troubleshooting, or oversized test cycles to derail delivery.

## 1. Establish the current direction

1. Work in `vinzhy80/CS-next`, on the canonical `main` branch unless a task explicitly requires an isolated branch.
2. Read `docs/EXECUTION_CONTROL.md` (including its authoritative five-part completion schedule), the authoritative product goal/specification, and this workflow. Check the current work inventory and status before choosing work.
3. Identify the next concrete, user-visible outcome that advances the product. Respect existing decisions and completed work; do not restart, duplicate, or broaden work without evidence.
4. Keep the active task and its acceptance outcome explicit. Do not switch to unrelated cleanup, architecture exploration, optional integrations, or documentation work unless they are necessary to deliver that outcome.

## 2. Follow one clear execution loop

For each task, use this sequence:

1. **Choose:** Select the highest-value unfinished task that can make progress now.
2. **Scope:** Define the behavior to deliver, the relevant files/components, dependencies, and a practical completion condition.
3. **Inspect:** Check the current implementation and only the evidence needed to understand the task.
4. **Implement:** Make the smallest coherent end-to-end change that delivers real behavior. Continue through independent parts rather than stopping at scaffolding or a plan.
5. **Focused check:** Run only small, relevant checks that quickly detect defects in the changed area. Fix issues directly related to the task.
6. **Record:** Update the actual work status and commit the completed change. Clearly distinguish implemented, verified, unverified, and skipped work.
7. **Continue:** Move to the next unfinished task. Reassess priorities only when new evidence materially changes them.

Do not repeatedly re-plan the same work. Do not stop after reporting findings when implementation can proceed. Do not wait for unrelated work, another agent, a device, an external service, or an unavailable tool when independent work remains.

## 3. Use SKIP for major, difficult blockers

Use **SKIP** when a blocker is substantial, difficult or impractical to remove in the current task, depends on unavailable access/hardware/external services, or would consume disproportionate time while other valuable work can continue.

When marking something SKIP:

- Record the exact blocked behavior, why it is blocked, what was attempted or established, the impact, and what condition would make it reasonable to revisit.
- Keep the item visible in the work inventory/status. Do not silently erase it, mark it complete, or disguise it as verified.
- Continue with the next independent task or implementable portion immediately.
- Revisit only when the required dependency becomes available, a materially better solution appears, or the blocker becomes the next critical path.
- If a task has both blocked and unblocked parts, skip only the blocked part; complete the rest.

SKIP is a scheduling and progress-protection decision, not permission to reduce the approved product scope, remove an acceptance requirement, or permanently abandon a capability. Do not use SKIP for ordinary bugs, small uncertainties, or defects that can be resolved with a focused change.

## 4. Keep checks proportional; reserve comprehensive testing for the end

During implementation:
- Use small, targeted source checks or tests only when they help validate the current change or prevent a likely regression.
- Avoid repeated full-suite runs, broad integration campaigns, repeated device testing, or rebuilding APKs after every small change.
- Do not let test setup, test infrastructure, unavailable devices, or unrelated failures block implementation of independent work.
- Record checks that were not run as NOT RUN / SKIPPED with the reason. Never imply that they passed.

Final sequence, after all planned implementation and source-level review are complete:
1. Review the accumulated changes and resolve obvious issues.
2. Run the required comprehensive test and integration pass once, as the final verification stage.
3. Triage failures by relevance and severity; fix release-blocking issues and rerun only the affected checks or the necessary final suite.
4. After the final test stage is accepted, build the intended APK/artifact.
5. Report the exact commit, test scope/results, build result, and remaining limitations.

Do not move comprehensive testing into the middle of development. Do not start the final build before the final comprehensive test stage. A build is not evidence that tests passed.

## 5. Maintain focus and honest progress

- Keep one primary task in focus; parallelize only independent work with clearly separated ownership and files.
- Avoid branch proliferation, duplicate agents, repeated handoffs, and conflicting instruction files.
- Do not create extra plans, audits, process documents, or test campaigns unless they directly remove a demonstrated obstacle. This workflow is the shared process reference.
- Preserve approved product breadth. Do not narrow CS-next to one content genre, format, example, subsystem, or currently convenient implementation.
- Never claim completion based on a plan, file, screen, endpoint, mock, or test definition alone. Describe the real behavior delivered and its evidence.
- Every progress report must contain **Sudah** and **Belum**. Under Sudah, list concrete changes and commit(s). Under Belum, list unfinished, unverified, and SKIP items explicitly.
- Keep reports concise and actionable. Do not change statuses between reports without new evidence.

## 6. Completion standard

A task is complete only when its intended behavior is implemented, relevant focused checks have been performed where practical, the change is committed to the intended branch, and remaining limitations are stated accurately. The overall product is complete only against the approved product specification and its end-to-end acceptance outcomes—not merely because a subsystem or APK builds.

## Owner-mandated completion schedule

The five-part schedule is defined **only** in [docs/EXECUTION_CONTROL.md](EXECUTION_CONTROL.md), under **Owner directive — five separate completion increments**. Read and follow that section before selecting work. Do not copy, reinterpret, or create a competing schedule here. Current sequence begins at the agreed 50% baseline; Part 1 is the next separate execution and targets 60%. Already-running agents must reload repository guidance.
