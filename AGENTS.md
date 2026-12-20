# CS-next — Shared Agent Guidance

This repository is the active workspace for the next Content Studio implementation. Read this file, `README.md`, `docs/DECISIONS.md`, `docs/MIGRATION_MAP.md`, and `docs/STATUS.md`, and `docs/FLEXIBLE_CONTENT_MODEL.md` before changing architecture or porting source. Anyone assigned Android build/runtime work must also read `BUILD_HANDOFF.md`.

## Product ownership

- CS-next is one Content Studio product. Agent platforms/runtimes are internal capabilities, not a second user-facing app. Prefer integrating a mature ready-made runtime when it fits; do not build an equivalent system merely to preserve custom code.
- Workspace owns its DNA, projects, references, research, media, outputs, and connected accounts.
- DNA guides creative outputs; it does not block research, tools, engineering, or user overrides.\n- Niche, audience, style, storytelling, content types, formats, and workflow steps are user-configurable. Presets are optional; never enforce a fixed taxonomy or reject new creative fields without a concrete technical reason. Preserve unknown user-defined metadata during updates and migrations.
- Research and source verification are available throughout the workflow.
- User retains final approval for export and publishing.

## Engineering

- Preserve useful behavior from `vinzhy80/CS` only after inspecting its source, dependencies, runtime assumptions, and tests. Do not modify `CS` or `HH`.
- Existing CS-next architecture and earlier decisions are revisable. Replace or remove components when a better solution has stronger evidence; continuity is not a requirement.
- Prefer small, working vertical slices over disconnected screens or documentation-only milestones.
- Evaluate ready-made agent runtimes/platforms before building custom orchestration. Evaluate Cybara and Hermes Agent in parallel: Cybara via Bun/Linux ARM64, Hermes via its Android/Bionic package and gateway. Do not assume either is compatible until tested. Pydantic AI is a fallback framework, not a default.
- Existing routing, provider, storage, and orchestration code has no privileged status. Keep, replace, or remove it based on measured quality, portability, cost, and integration effort. Avoid duplicate layers only when they add no real value.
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
