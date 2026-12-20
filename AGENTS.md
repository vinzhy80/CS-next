# CS-next — Shared Agent Guidance

This repository is the standalone workspace for CS-next. **Before every work session, read `docs/SESSION_STATE.md` first**; it is the canonical cross-session source of truth for active work, decisions, ownership, blockers, and handoff. Update its session log before ending every session. Also read this file and the relevant subsystem contracts before changing code. Anyone assigned Android build/runtime work must also read `BUILD_HANDOFF.md`.

## Product ownership

- CS-next is one Content Studio product. Its agent platform is an internal capability, not a second user-facing app. Integrate the selected mature runtime; do not build an equivalent system merely to preserve custom code.
- Workspace owns DNA, its Project registry, reusable Reference/Knowledge/Media libraries, social-account identities, and the Workspace Gallery index. Each Project owns its brief, working Research ledger, creative artifacts/plans, Jobs, deliverables, publication records, and approvals. Projects explicitly link reusable Workspace resources; do not duplicate their canonical records.
- DNA guides creative outputs; it does not block research, tools, engineering, or user overrides.
- Niche, audience, style, storytelling, content types, formats, and workflow steps are user-configurable. Presets are optional; never enforce a fixed taxonomy or reject new creative fields without a concrete technical reason. Preserve unknown user-defined metadata during updates and migrations.
- Research and source verification are available throughout the workflow.
- User retains final approval for export and publishing.

## Engineering

- CS-next is standalone. Do not inspect, copy from, depend on, or modify the old `CS` or `HH` repositories.
- Existing CS-next architecture and earlier decisions are revisable. Replace or remove components when a better solution has stronger evidence; continuity is not a requirement.
- Prefer small, working vertical slices over disconnected screens or documentation-only milestones.
- **Cybara is the selected agent runtime for CS-next.** Do not evaluate Hermes and other platforms in parallel or reopen platform selection without a concrete Cybara blocker or material new evidence. The current implementation target is the Cybara Linux ARM64 gateway/sidecar inside the intended Debian-compatible ARM64 userspace.
- Cybara is free/open-source software, but model inference is provider-billed or quota-limited. Start by validating currently free Groq API-tier and OpenRouter free-model access; verify actual account eligibility, quotas, tool-calling compatibility, and provider terms. Never assume unlimited free inference.
- No mandatory paid service, silent paid fallback, or required on-device LLM.
- CS owns Workspace/DNA context, product workflows, content data, and user approvals. Cybara owns agent execution and orchestration. Keep the integration adapter narrow and replaceable.
- Android target: native-feeling Compose UI plus private embedded Debian-compatible ARM64 runtime. Bridge must remain authenticated and loopback-only.
- Keep UI compact, calm, and neutral. Do not introduce orange by default or generic dashboard styling.
- Protect workspace data, credentials, local files, and media provenance.

## Collaboration

- Inspect current branch and latest commit before editing.
- Never run or retry GitHub Actions. Use local checks available in the current environment; report exact command, revision, environment, and result.
- Every session must update `docs/SESSION_STATE.md` with changes, evidence, commit, remaining blockers, and one concrete next action.
- Keep changes focused and leave a concise handoff with commit, files/behavior changed, checks run, and remaining uncertainty.
- Do not create extra branches, rules, plans, or checkpoint files without a concrete need.
- Ask only for a genuine product decision, destructive action, or paid/external-account action.

## Evidence

- **PASS:** the relevant check ran and passed on the stated revision/runtime.
- **FAIL:** the relevant check ran and failed.
- **NOT VERIFIED:** execution evidence is missing or insufficient.
- **SKIPPED:** intentionally not run.

Never report a feature as complete because a file, screen, endpoint, or test definition exists.
