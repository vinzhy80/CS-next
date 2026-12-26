# CS-next — Contributor Guidance

Build CS-next into a usable Android-first Content Studio. Prefer working product changes over plans, process, and documentation-only work.

## Authoritative product goal

Read [Product Goal](docs/PRODUCT_GOAL.md), [Canonical Product Specification](docs/PRODUCT_SPECIFICATION.md), [Execution Guidance](docs/EXECUTION_CONTROL.md), and the mandatory [Focused Execution Workflow](docs/WORKFLOW.md) before product or architecture work. Check [Work Inventory](docs/WORK_INVENTORY.md) and [Current Status](docs/STATUS.md) before selecting work or making implementation claims. The Product Specification defines detailed approved behavior and acceptance criteria; Product Goal defines the overall outcome; DECISIONS records architecture decisions. Apply the precedence rules in the specification. Do not substitute vague interpretations for its observable requirements. The product goal is one coherent Android Content Studio, not a debug/runtime/Bridge tool. Historical audits, task handoffs, and dated session logs are evidence archives, not active work orders when superseded by the current authority documents.

- Do not ask the owner to choose between completing the product UI and delivering the APK. They are both required parts of the same goal.
- Do not treat the current UI, architecture, agent framework, or runtime implementation as final merely because it exists. Evaluate and replace weak foundations when justified.
- Inspect repository state and available evidence before asking questions. Ask only for a genuine unresolved product decision, required authorization, destructive action, or physical-device action that cannot be performed remotely.
- A compiled APK, implemented screen, endpoint, passing isolated test, or successful runtime startup does not by itself mean the Content Studio is complete.
- Keep moving on implementable work when a device, test, provider, or another contributor is unavailable. Report the exact verification boundary; do not turn it into a general stop condition.


## READ FIRST — mandatory five-part owner schedule

Before doing any work, read [docs/EXECUTION_CONTROL.md](docs/EXECUTION_CONTROL.md), especially **Owner directive — five separate completion increments**. It is the single source of truth for the owner's required sequence: baseline 50%, then five separate execution batches targeting 60%, 70%, 80%, 90%, and 100%. Do not combine parts or start the next part before reporting the previous one. Follow [docs/WORKFLOW.md](docs/WORKFLOW.md) for execution. If your agent session was already running, reload these repository instructions before continuing.

## Product

- One Content Studio; agent/runtime systems are internal capabilities.
- Workspace owns DNA and reusable libraries/accounts. Projects own briefs, working research, plans, deliverables, jobs, publication records, and approvals.
- Keep research and source evidence available throughout the creative workflow.
- The user retains final approval for export and publishing.
- Support flexible niches, styles, formats, content types, and workflows. Do not impose a fixed taxonomy.
- Prefer free access and BYOK. Never silently incur paid inference or infrastructure costs.
- Android UI: mobile-first, compact, native-feeling, neutral. No orange by default.

## Mandatory execution workflow

Follow [docs/WORKFLOW.md](docs/WORKFLOW.md) in order. Keep one clear task in focus, implement useful unblocked work, and use **SKIP** for major blockers that are difficult or disproportionate to remove now. Record the blocker and revisit condition, then continue with independent work. Use only small, task-focused checks during development. Reserve comprehensive testing for the final verification stage after implementation is complete; build the APK/artifact only after that final test stage. Every progress report must contain **Sudah** and **Belum**, with concrete changes/commits and explicit unfinished, unverified, and SKIP items.

## Engineering

- Existing code and architecture are candidates, not obligations. Replace or remove them when a better practical solution is available.
- Prefer complete vertical slices that a user can actually use.
- UI, engine, runtime, and production work may proceed in parallel when changes do not conflict.
- Do not create process rules, stage gates, checklists, handoff templates, or documentation-only tasks without a concrete need.
- Do not let unavailable tests, devices, tools, or another agent block independent implementation.
- Run relevant checks when possible. Report only checks actually run; mark physical-device or unavailable-environment behavior as unverified without stopping unrelated work.
- Build development APKs when useful. Do not apply release-only requirements to ordinary development builds.
- Keep changes focused and avoid unnecessary dependencies or paid services.
- Protect user data, credentials, local files, and media provenance. The local Bridge must remain authenticated and loopback-only.

## Collaboration

- Work from the current `main` branch. Avoid creating extra branches unless needed.
- Ask the owner only for genuine product decisions, access/credential authorization, destructive actions, or physical-device actions that cannot be performed remotely.
- Do not claim completion without describing the behavior that now works and any important limitation.