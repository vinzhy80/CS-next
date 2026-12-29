# Agent instructions — CS-next

## Authority and scope

- Work against repository `vinzhy80/CS-next`, branch `main`, unless the owner explicitly selects another branch.
- The current repository contents and the owner's latest explicit direction are authoritative. Do not treat old conversations, generated plans, stale status notes, or an agent's assumptions as product truth.
- `docs/00-CONVERSATION-FIRST-ARCHITECTURE.md` is the controlling product/architecture decision for the Conversation-first migration. Read it before changing Home, navigation, agent runtime, persistence, or workflow scope.
- Read this file and the relevant files under `docs/` before making product or architecture changes.
- Do not reintroduce deleted screens, navigation, documentation, or legacy concepts for continuity.
- Do not broaden or narrow the product based on one example, genre, content format, or recent task.

## Engineering behavior

- Inspect the implementation and call sites before changing code. Preserve working runtime, engine, data, and security behavior unless the task explicitly requires changing them.
- Prefer a complete, coherent implementation over superficial UI reskinning, placeholder controls, or duplicated abstractions.
- Every work item must produce a real update, fix, or addition. If blocked, record the concrete blocker and mark the item `SKIP` with its revisit condition; continue with work that can progress.
- Do not silently change product scope, accepted decisions, data contracts, or build behavior.
- Do not claim a feature, build, test, APK, or deployment succeeded unless current evidence demonstrates it.
- Never fabricate test output, screenshots, runtime status, or completion percentages.
- Do not run broad tests merely for reassurance. Use focused checks during implementation when useful; perform the agreed final verification at the appropriate completion stage.

## Product and UX constraints

- CS-next is a general-purpose AI-powered Content Studio, not a single-genre or single-format application.
- Conversation is the primary product surface and durable unit of work. The user must be able to begin without creating a Workspace or Project, filling DNA, or configuring a provider.
- Project-first Home, mandatory setup forms, and manual data-entry-first flows are rejected. New work must be Conversation-scoped; preserve legacy Project records during migration.
- Workspace identity and rules are optional reusable context represented by DNA. When a Workspace is attached, research, references, and source quality must inform creative decisions and respect its DNA.
- The agent must perform real work through CS tools and workflow operations. Preparing a prompt, storing metadata, or creating a job is not equivalent to completed AI work.
- Cybara is not the product's core agent architecture. Follow the PydanticAI/provider-adapter decision in `docs/00-CONVERSATION-FIRST-ARCHITECTURE.md`; keep Cybara only as a temporary optional adapter until replacement acceptance passes.
- Design for Android first: compact, quiet, task-oriented, readable, and usable on a phone.
- Avoid the retired Home/Inbox/Explore/Copilot tab shell and do not restore it.
- Do not use orange unless the owner explicitly chooses it. Avoid generic SaaS dashboards, decorative gradients, noisy statistics, ornamental icons, and oversized layered cards.
- Indonesian is the default interface language unless the owner requests otherwise.

## Documentation

- The canonical document set is linked from `README.md`.
- Keep one authoritative explanation per subject. Update links when a canonical document is renamed or replaced.
- Separate product intent from implemented behavior and verified evidence.
- Do not create competing instruction files, duplicate specifications, speculative status reports, or dated handoff documents.
- A documentation reset means deleting the previous documentation set and creating a new set, not patching old prose.

## Completion report

Report only:
1. what changed;
2. exact files or commit;
3. what remains incomplete or blocked;
4. verification actually performed and its result.
