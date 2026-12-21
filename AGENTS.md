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
- Cybara is free/open-source software, but model inference is provider-billed or quota-limited. Start by validating currently free Google AI, Groq API-tier, OpenRouter free-model, Z.AI GLM Flash, and Kilo Gateway anonymous free-model access; verify actual account eligibility, quotas, tool-calling compatibility, and provider terms. Kilo Gateway works without a user API key through the `anonymous` placeholder key on free models only. Never assume unlimited free inference.
- No mandatory paid service, silent paid fallback, or required on-device LLM.
- CS owns Workspace/DNA context, product workflows, content data, and user approvals. Cybara owns agent execution and orchestration. Keep the integration adapter narrow and replaceable.
- Android target: native-feeling Compose UI plus private embedded Debian-compatible ARM64 runtime. Bridge must remain authenticated and loopback-only.
- Keep UI compact, calm, and neutral. Do not introduce orange by default or generic dashboard styling.
- Protect workspace data, credentials, local files, and media provenance.

## Execution ownership and tool routing

- **ChatGPT in this workspace:** product/architecture reasoning, acceptance criteria, source review, focused repository edits through the GitHub connector, and handoff coordination. It does not have a verified shell attached to this repository. It must not claim Python tests, runtime execution, APK builds, or device tests passed unless a separate execution environment returns evidence. It must not initiate or retry GitHub Actions. This restriction applies to ChatGPT's own actions, not to Codex/Kilo or the repository as a whole; another agent may use Actions when that is part of its assigned task and appropriately authorized.
- **Primary code execution and test environment: GitHub Codespaces + Codex CLI.** Use a Codespace created from this repository for a real Linux terminal, dependency installation, direct Python/Gradle commands, logs, and artifacts. Use Codex CLI as the coding agent inside that same workspace when agentic multi-file edits are needed. Codex is included on Free with plan-dependent usage limits; Codex Cloud is not included on Free. GitHub Free personal accounts currently include 120 Codespaces core-hours and 15 GB-month storage. ChatGPT must not initiate Actions-based prebuilds. This does not create a project-wide ban on Actions for other agents. Keep the Codespace stopped when idle. This is the default execution route, not a guarantee that every build will fit the free quota.
- **Agent runtime: Cybara.** Cybara remains the selected runtime inside the intended Debian-compatible ARM64 environment. It is not the repository's general-purpose code editor or test runner. Its real gateway/provider/tool execution remains unverified until the smoke test evidence is returned.
- **Android app/runtime/APK implementation: Freebuff handoff.** Freebuff is the designated Android implementation/build agent from the existing project handoff, but capability is not presumed. Require a proof task and the evidence contract in `BUILD_HANDOFF.md`; if it cannot build/test, report that blocker rather than repeatedly reassigning the same work to ChatGPT.
- **Alternative Android build service: Limrun Gradle sandbox.** It can run a repository Gradle wrapper remotely without GitHub Actions, but it is credit-metered and requires its own setup/API access. Use only if Freebuff and Codespaces cannot perform the required Gradle build, after the owner approves any cost. Do not make it a default paid dependency.
- **Not selected:** Replit (owner rejected it), Firebase Studio (sunsetting; new workspace creation has ended), and paid browser IDE subscriptions without a demonstrated need. GitHub Actions is not globally prohibited; ChatGPT itself must not initiate or retry runs.
- **Human owner:** product decisions, account authorization, paid-service approval, and final acceptance/publication. Do not make the owner operate developer tooling when an assigned agent can do it.

## Collaboration

- Inspect current branch and latest commit before editing.
- ChatGPT must not initiate or retry GitHub Actions, including workflow triggers, reruns, prebuilds, or delegated build/test processes. This is a ChatGPT-specific operating constraint, not a repository-wide or all-agent prohibition.
- Route every command that needs a shell to Codespaces or the explicitly assigned execution platform. If no such environment is available to the current agent, state that limitation and do not simulate command results.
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
