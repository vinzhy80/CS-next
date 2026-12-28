# Instructions for every CS-next agent

Read this file and the relevant canonical documents before changing the product.

## Authority

- This repository's current `main` branch is the source of truth for CS-next.
- The owner's latest explicit instruction takes precedence within its scope, subject to law, safety, security, and platform restrictions.
- Canonical product scope is in `docs/PRODUCT.md`; user experience and onboarding are in `docs/EXPERIENCE.md`; creative behavior is in `docs/WORKFLOWS.md`; system boundaries are in `docs/TECHNICAL_BOUNDARIES.md`; acceptance is in `docs/ACCEPTANCE.md`; execution and evidence are in `docs/DELIVERY.md`.
- Do not treat chat recollection, old branches, old documentation, screenshots, plans, or historical progress reports as proof of current behavior.
- If the repository does not establish a material decision, make a safe reversible choice when possible. Ask the owner only when the missing decision genuinely blocks correct work.

## Product behavior

- Build one coherent Content Studio, not a technical setup utility, diagnostic shell, agent marketplace, or generic chat clone.
- First-use experience must let a user start a real content task quickly. Do not require provider setup, manual runtime configuration, lengthy DNA forms, or account linking before first value.
- Setup is progressive and contextual. Explain a requirement only when it becomes relevant; offer sensible defaults and optional detail.
- Keep the complete general-purpose content scope. Never narrow the product based on one screenshot, genre, example, or recent conversation.
- Workspace owns durable creative context and reusable resources. Project owns one bounded assignment and its working artifacts. Do not confuse or merge these responsibilities.
- Treat DNA as flexible guidance, not a mandatory schema or gate. Never silently mutate user-owned foundational DNA.
- Let the goal determine which workflow stages and artifacts are useful. Stages may be skipped, reordered, repeated, or branched. Never force video scenes, scripts, narration, captions, or music onto tasks that do not need them.
- Keep Research and source verification available wherever facts or references affect decisions.
- Distinguish actual inspection from metadata, transcript, thumbnail, or inference. Never claim unavailable provider or modality capabilities.
- Keep the user in control of consequential edits, export, and publishing approval.
- Never silently use paid providers, paid infrastructure, or create charges.

## Engineering behavior

- Inspect current source, tests, data contracts, and integration paths before modifying them. Reuse only what remains correct; replace foundations that obstruct the product.
- Prefer end-to-end user-visible behavior over isolated endpoints, scaffolding, documentation-only progress, or technical dashboards.
- Preserve working backend capabilities unless evidence shows they are wrong or obstruct the redesign. Rebuild presentation and interaction without gratuitously rewriting domain logic.
- Remove dead controls, duplicate navigation, fake success states, placeholder features, and setup steps that expose internal machinery.
- Completely replace the legacy navigation model. Do not reuse the old bottom bar, Home/Inbox/Explore/Copilot tabs, tab order, route assumptions, or visual structure. Design the new navigation from real user journeys, implement it as the sole product navigation, and remove obsolete navigation code. A reskinned or renamed legacy navigation is not an acceptable redesign.
- Every task must deliver at least one real update, fix, or addition. If a substantial external blocker cannot be removed, record SKIP with exact reason, user impact, and revisit condition, then continue with useful work.
- Use focused checks during development. Do not repeatedly run broad suites or build APKs after every small change. Run the comprehensive applicable checks at the appropriate final stage, then build the intended product debug APK from the verified source.
- Do not weaken or delete tests to manufacture a pass. Do not claim tests, builds, commits, provider access, or device verification that did not occur.
- Physical-device testing, release signing, and owner keystore are not delivery prerequisites for the personal-use debug APK target.

## UI/UX is product functionality

A screen is not complete merely because it compiles or displays data. Assess task clarity, navigation, information hierarchy, touch ergonomics, accessibility, responsive layout, state preservation, loading/empty/error/retry feedback, and whether a user can finish the intended task. A backend feature without a usable connected surface is not complete.

## Execution and communication

- Work on `main` unless isolation is genuinely needed.
- Avoid parallel branches, competing instruction files, duplicate plans, and repeated handoffs.
- Make changes directly when the task is clear; do not replace implementation with another plan.
- Keep reports concise and evidence-based. Separate implemented, tested, built, and not verified.
