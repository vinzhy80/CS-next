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
 

## Owner directive: five separately executed completion parts

The exact owner-approved completion schedule is defined in [docs/EXECUTION_CONTROL.md](EXECUTION_CONTROL.md). It is mandatory for every human and AI agent contributing to this repository.

- The agreed baseline is **50% overall product completion**.
- Complete the remaining 50% in **five separate execution batches**, not as five subtasks in one batch:
  1. Part 1: 50% → 60%.
  2. Part 2: 60% → 70%.
  3. Part 3: 70% → 80%.
  4. Part 4: 80% → 90%.
  5. Part 5: 90% → 100%.
- One part must be completed and reported before the next part starts. Do not combine, reorder, skip, or silently redefine the five parts.
- Each part must deliver a coherent, working capability against the full approved product scope. Documentation, planning, issue creation, scaffolding, test-only work, placeholder UI, and isolated endpoints do not count as the required progress.
- Re-inspect the latest `main` branch before each part and do not count existing functionality twice. The seven MCP timeline operations in commit `7e3b6759044de54a021cc3646f254a5ff6ecd3f0` are already delivered and are not new progress for Part 1.
- The 10% target means **10 percentage points of overall product completion**, not 10% of the remaining work and not a percentage of a small task. Estimate against the complete approved product acceptance scope and state evidence. Never invent progress to hit a number.
- If a real blocker prevents part of the outcome, mark only that part **SKIP**, record evidence and revisit conditions, and continue with another unblocked capability within the same execution part. Do not call the part complete until its intended overall increment is supported by delivered behavior, or report the shortfall transparently.
- Every report must contain **Sudah** and **Belum**, exact commit(s), behavior delivered, verification evidence/status, remaining work, and the next part's target.
- Do not claim 100% until all required product acceptance outcomes are satisfied.

**Current position: Part 2 delivered (70%). Part 3 is next: deliver 80%.** Part 2 delivered timeline transitions (clip transition model, Bridge/MCP support, Android controls, xfade render, transition_count QC/verify). Part 1 delivered timeline visual compositing (media overlays, timed text/caption layers), Bridge clip add/update, Android layer controls, and scoped MCP timeline render/verify tools; see `docs/STATUS.md`. This schedule supersedes any earlier generic interpretation of "10% per batch". Agents must read the current guidance at the start of work; already-running agent sessions must reload repository instructions because a commit cannot update an existing session's loaded context.
