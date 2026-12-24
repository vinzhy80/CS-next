# CS-next Execution Guidance

**Authoritative product definition:** [docs/PRODUCT_GOAL.md](PRODUCT_GOAL.md). **Current implementation/evidence:** [docs/WORK_INVENTORY.md](WORK_INVENTORY.md) and [docs/STATUS.md](STATUS.md). Historical notes in SESSION_STATE are not current status when superseded by the dated 2026-12-24 snapshot.

Do not ask the owner to choose between finishing the Content Studio UI and delivering its Android APK. They are parts of one product goal. Inspect current source and evidence first; ask only for a genuinely unresolved decision, authorization, or physical-device action. Reload repository guidance into the active agent context; commits do not alter an already-running session.


CS-next exists to become a usable Content Studio. Work should produce working product behavior, not more process.

## Product direction

- One Android-first Content Studio. Agent/runtime components are internal implementation details.
- Workspace owns DNA, reusable references, knowledge, media, social accounts, and the Gallery index. Projects own briefs, working research, plans, deliverables, jobs, publication records, and approvals.
- Keep research available throughout creation. Generated claims must remain distinguishable from source evidence.
- The user retains final approval for exports and publishing.
- Prefer free access and BYOK. Never silently select a paid provider or fallback.
- Android UI should be mobile-first, native-feeling, compact, and neutral. No orange by default.

## How to work

- Work on the highest-value product task that can be advanced now. Do not wait for unrelated modules, agents, tests, device access, or documentation.
- Build complete, usable slices where practical. UI, engine, runtime, and production work may proceed in parallel when they do not edit the same code.
- Do not create stages, approval gates, task templates, extra documents, or mandatory handoffs unless they solve a demonstrated coordination problem.
- Do not make the owner perform repository work, collect information available through tools, or run manual checks that are not needed for the current task.
- Ask the owner only for a genuine product choice, access/credential authorization, destructive action, or a physical-device action that cannot be performed remotely.
- Existing architecture, components, provider choices, and decisions may be replaced when a better practical solution is available. Do not preserve them merely for continuity.
- Keep changes focused. Avoid unrelated refactors and avoid adding dependencies or paid services without a clear need.

## Testing and evidence

- Run checks that are available and relevant to the change. A missing tool, unavailable device, or manual-only check is not a reason to stop unrelated implementation.
- Do not invent test results. State what was actually run and what remains untested, briefly.
- Tests are a means of finding defects, not permission gates for unrelated work. Do not expand a task into exhaustive regression testing unless the change or risk requires it.
- Manual device checks should be requested only when the result genuinely depends on the physical device. Continue all other work while waiting.
- Build an installable test APK whenever it helps inspect or use the current product. A release build still needs appropriate release checks, but development APKs must not be blocked by release criteria.

## Repository and safety

- Repository: `vinzhy80/CS-next`, branch: `main`.
- Keep CS-next independent from legacy repositories unless the owner explicitly changes that direction.
- Protect user data, credentials, local files, and media provenance. Keep the Bridge authenticated and loopback-only.
- Never report a feature as complete based only on a file, screen, endpoint, or test definition. Describe actual behavior and known limits.
