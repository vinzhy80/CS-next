# CS-next — Active Execution Batch

**Canonical branch:** `main`  
**Owner baseline:** 50%  
**Active batch:** none assigned. Physical-device testing and release signing are explicitly excluded from the owner's delivery scope; neither is a pending task or completion blocker. Product APK build from current source remains in scope.  
**Rule:** This file is the single concrete task assignment for the active batch. Root `AGENTS.md` is the entry point; this file defines what agents must actually deliver.

## How to execute

1. Read root `AGENTS.md`, this file, `docs/PRODUCT_SPECIFICATION.md`, and the relevant current implementation/evidence in `docs/WORK_INVENTORY.md`.
2. Inspect the latest `main` source before coding. Reuse working contracts and components; do not rebuild existing functionality.
3. Implement a complete, user-visible vertical slice. Prefer one integrated workflow over several disconnected features.
4. Keep work on `main` unless a genuine isolation need exists. Coordinate before editing the same files as another active agent.
5. Run focused software checks where useful. After implementation, perform the applicable source/CI checks and build the latest personal-use product APK. Do not perform or request physical-device testing; it is outside scope. Do not create or require a signed release APK.
6. Every task must produce a real update, fix, or addition. If a major blocker prevents one item, mark it **SKIP**, give evidence and a revisit condition, and continue with another useful item in this batch.
7. Do not start Part 2 until Part 1 is complete, committed, verified to the stated boundary, and reported using **Sudah / Belum / Progres**.

## Part 1 — Scene Media Readiness (completed in prior batches; see inventory)

**Target:** 50% → 60%  
**Outcome:** A user can move from a saved Project Scene Plan to scene-linked, rights-reviewed media assets inside the Android product app—not merely receive a backend manifest.

### Why this is the active slice

The current inventory shows that Scene Plan media requirements and the `creative.media_manifest` Bridge/MCP operation already exist. The manifest can identify per-scene requirements, candidate Project-visible assets, search queries, and rights constraints. The documented gaps are the Android review surface, explicit rights-clearance workflow, and supported candidate acquisition/import. This batch closes that existing backend-to-user workflow instead of duplicating the already-built editing engine operations.

### Required user workflow

1. Open a Project with a saved Concept/Scene Plan and request or refresh its scene media manifest.
2. See each scene's media requirements, intended use, visual/audio criteria, candidate assets, source/provenance, license/attribution information when available, and readiness state.
3. Discover candidates using only existing or newly implemented authorized adapters. Start with the currently supported image/audio discovery path where appropriate. Do not pretend unsupported video-footage discovery exists.
4. Present rights/access status explicitly. A candidate without sufficient rights evidence remains `rights_review_required`; discovery or download is not rights clearance.
5. Let the user review and explicitly approve/clear a candidate for its stated use. Persist the decision and its supporting license/attribution/provenance data using the repository's established data contracts; do not invent a weaker shortcut.
6. Acquire/import only assets whose source access and license permit the intended use. Preserve original source URL, provider, license, attribution, checksum, and acquisition outcome where available.
7. Let the user attach the imported Project-visible asset to the intended scene. Update readiness so the scene no longer appears asset-missing, while retaining the rights record and asset lineage.
8. Keep unsupported, unavailable, failed, and unreviewed states visible and truthful. Never silently assign a candidate or mark it cleared.

### Scope

- Android Studio/Research/Library UI needed to inspect and act on the scene media manifest.
- Required Engine/Bridge/MCP contracts for rights review, authorized acquisition/import, and scene attachment, reusing existing APIs where possible.
- Supported image/audio discovery and acquisition paths that can be completed safely with current providers.
- Project/Workspace scoping, source provenance, attribution, license constraints, explicit user approval, persistence, and useful error/retry states.
- Focused automated tests for the real contracts and UI interaction; final relevant test pass and current-source product APK build after implementation.

### Not required in this batch

- Do not implement unsupported video scraping or bypass platform login, DRM, signed URLs, or access controls.
- Do not claim a license is legally cleared merely because a provider returned a license label. Show the source terms and require explicit user review where the system cannot establish suitability.
- Do not build a general multi-track editor in this batch; the existing Editing Project/timeline work is separate.
- Do not add platform auto-publishing, paid services, or a new infrastructure stack.
- Do not count documentation, test definitions, isolated endpoints, or a backend-only manifest as the delivered outcome.

### Acceptance — all must be demonstrated

- A Project with a saved Scene Plan can open a scene-level media readiness view in the product Android app.
- The view distinguishes at least: asset needed, candidate found but rights review required, rights reviewed/cleared for stated use, imported/available, attached to scene, and unavailable/failed.
- A user can inspect a supported candidate's source and license/attribution details, explicitly record the review decision, acquire/import an eligible candidate, and attach it to the correct scene.
- The resulting Scene Plan/manifest and Project Media Library agree on the linked asset and its provenance; no source asset is destructively modified.
- Unsupported media types and incomplete rights/access information remain explicit; no false success or automatic clearance.
- Focused Engine/Bridge/MCP and Android UI tests pass on the final source. A product APK is built from that same final source after the relevant final checks.
- Report exactly what software checks and APK build were exercised. Physical-device testing and release signing are excluded, not outstanding acceptance items.

## Remaining batch map

The following are product-outcome lanes, not permission to start them early. At the end of each completed batch, re-check the latest inventory and choose the smallest complete vertical slice that advances the stated outcome without duplicating completed work.

| Batch | Target | Product outcome |
|---|---:|---|
| Part 1 — active | 50% → 60% | Scene Media Readiness: review, rights decision, supported acquisition/import, and scene attachment in the Android product app. |
| Part 2 | 60% → 70% | Reference Intelligence: complete the authorized reference-to-semantic-analysis user loop, including real model inspection of available modalities, timestamped evidence, honest coverage/unknowns, persistence, and visible results. |
| Part 3 | 70% → 80% | Adaptive Creative Workflow: connect Workspace DNA, Project brief, research/evidence, treatment, Script, Scene Plan, and agent execution into a resumable, user-reviewable workflow across content types. |
| Part 4 | 80% → 90% | Production & Editing: close the highest-value remaining editing/composition gaps with a usable preview/render/QC/revision workflow; support the required output types without treating video as the only format. |
| Part 5 | 90% → 100% | Product Integration & Delivery: close cross-screen persistence/recovery and export/handoff gaps, run final product acceptance, and build the installable APK from the final verified `main` source. |

Part scopes are reviewed at the transition between batches against the then-current source and inventory. Re-scope only to avoid duplicated work or respond to a material owner decision; record the reason. The overall product specification is never narrowed to fit a batch.

## Required report

### Sudah
- User-visible behavior delivered and how it was exercised.
- Exact commit SHA(s).
- Focused checks and final checks with PASS/FAIL/NOT VERIFIED/SKIPPED status.
- Product APK artifact/build evidence tied to the same final source, if built.

### Belum
- Every unfinished or unverified acceptance item.
- Every SKIP with evidence, impact, and revisit condition.

### Progres
- Baseline 50%, whether Part 1's 60% target is justified by delivered evidence, and the next authorized batch.
- Do not increase the percentage based on code volume, documentation, tests alone, or an APK build alone.
