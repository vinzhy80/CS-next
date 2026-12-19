# CS-next — Shared Agent Guidance

This repository is the active workspace for the next Content Studio implementation. Read this file, `README.md`, `docs/DECISIONS.md`, `docs/MIGRATION_MAP.md`, and `docs/STATUS.md` before changing architecture or porting source.

## Product ownership

- CS-next is one Content Studio product. Agent frameworks are internal implementation components, not a second user-facing app.
- Workspace owns its DNA, projects, references, research, media, outputs, and connected accounts.
- DNA guides creative outputs; it does not block research, tools, engineering, or user overrides.
- Research and source verification are available throughout the workflow.
- User retains final approval for export and publishing.

## Engineering

- Preserve useful behavior from `vinzhy80/CS` only after inspecting its source, dependencies, runtime assumptions, and tests. Do not modify `CS` or `HH`.
- Prefer small, working vertical slices over disconnected screens or documentation-only milestones.
- Reuse existing routing, provider, storage, and orchestration capabilities when they prove suitable. Do not add duplicate frameworks or routers without a demonstrated gap.
- No mandatory paid service, silent paid fallback, or required on-device LLM.
- Android target: native-feeling Compose UI plus private embedded Debian-compatible ARM64 runtime. Bridge must remain authenticated and loopback-only.
- Keep UI compact, calm, and neutral. Do not introduce orange by default or generic dashboard styling.
- Protect workspace data, credentials, local files, and media provenance.

## Collaboration

- Inspect current branch and latest commit before editing.
- Keep changes focused and leave a concise handoff with commit, files/behavior changed, checks run, and remaining uncertainty.
- Do not create extra branches, rules, plans, or checkpoint files without a concrete need.
- Ask only for a genuine product decision, destructive action, or paid/external-account action.

## Evidence

- **PASS:** the relevant check ran and passed on the stated revision/runtime.
- **FAIL:** the relevant check ran and failed.
- **NOT VERIFIED:** execution evidence is missing or insufficient.
- **SKIPPED:** intentionally not run.

Never report a feature as complete because a file, screen, endpoint, or test definition exists.
