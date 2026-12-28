# 06 — Delivery and execution rules

## Work-item definition

Every task must produce at least one tangible result:
- **UPDATE** — improve or extend existing behavior;
- **FIX** — correct a demonstrated defect;
- **ADD** — introduce a required capability.

If a task cannot progress because of a concrete blocker, mark it **SKIP**, record the reason and the condition for reconsideration, then continue with an unblocked task. Do not label an unfinished task complete.

## Execution order

1. Read the relevant product and architecture constraints.
2. Inspect the current implementation, callers, data contracts, and existing evidence.
3. Identify the smallest complete change that advances the product.
4. Implement the change without breaking unrelated runtime or engine behavior.
5. Perform focused checks when they provide useful feedback.
6. Review remaining work and dependencies.
7. At the agreed completion point, perform the appropriate final verification and then produce the requested build artifact.

Avoid repeated broad testing during every small change. Do not skip a necessary final verification when claiming a release or completed deliverable.

## Progress accounting

Progress must be independently assessed against product requirements and acceptance criteria using:
- implemented behavior, not just file presence;
- integration between UI, Bridge, engine, and persistence;
- relevant tests and current build evidence;
- remaining gaps, blockers, and regressions.

Progress notes are supporting evidence and may be stale. Do not use a percentage from an old note as a fixed baseline. Do not count private release signing or keystore setup as a product-completion requirement when the target is a personally sideloaded APK; do count whether a usable APK can be built from current source and whether essential workflows function.

## Build and verification reporting

Report separately:
- source changes committed;
- build requested or started;
- build result and artifact availability;
- tests or checks actually executed;
- device-level behavior actually observed.

A cancelled workflow is not a successful build. A successful compile is not proof of end-to-end product behavior. A generated APK is not proof that it installs or works on the target device.

## Change management

- Keep changes focused and preserve unrelated user work.
- Do not introduce credentials, signing keys, or private tokens into Git.
- Do not silently replace established data contracts or delete runtime components while changing the UI.
- If a foundational replacement is necessary, migrate required behavior explicitly and remove the obsolete implementation rather than layering a new skin over it.
- Keep commit messages specific and truthful.

## Handoff format

A useful handoff states:
1. **UPDATE / FIX / ADD / SKIP**
2. files and behavior changed;
3. commit reference;
4. verification and its exact result;
5. remaining work and blockers.
