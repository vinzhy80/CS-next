# CS-next — Two-Pass Completion Map

**Canonical branch:** `main`  
**Execution limit:** exactly two work passes. A third pass, retry cycle, follow-up batch, or deferred implementation pass means this execution FAILED.  
**Current assignment:** Pass 1 — complete all in-scope product work. Pass 2 — final verification, then one product debug APK build.  
**Authority:** this is the only active execution map. The complete product requirements remain in `PRODUCT_SPECIFICATION.md`; `PRODUCT_GOAL.md`, `PRODUCT_ACCEPTANCE.md`, `FLEXIBLE_CONTENT_MODEL.md`, `DECISIONS.md`, `EXECUTION_CONTROL.md`, and the current source/inventory provide the detailed requirements and evidence. This map does not narrow them.

## Owner's execution rule

The owner authorizes no more than two executions:

1. **PASS 1 — IMPLEMENT EVERYTHING.** One integrated implementation pass that audits the complete current product, resolves every in-scope gap, integrates all product surfaces, updates evidence/docs, and commits the finished source to `main`. Do not build the APK in Pass 1.
2. **PASS 2 — FINAL CHECKS + ONE APK BUILD.** From the exact final Pass 1 commit, run the complete applicable software/CI acceptance checks once. Only if they pass, build the personal-use product debug APK once from that exact source and preserve the artifact/evidence. Do not start another implementation cycle.

A third pass is failure, not an invitation to split the work into more batches. If Pass 1 cannot close an item, Pass 2 must report the execution as **FAILED / INCOMPLETE**; it must not hide the gap, relabel it complete, or silently defer it. If final checks or the APK build fail in Pass 2, report **FAILED** with the exact evidence. Do not claim success or schedule a third pass.

Small, targeted checks during Pass 1 are allowed when they directly support implementation. The comprehensive final check belongs to Pass 2 and must happen before the APK build. The APK must be built only once, after final checks, from the same commit that passed them.

## Pass 1 — Complete the product, not just the checklist

### 1. Establish the real scope and baseline

- Read `AGENTS.md`, this map, the complete `PRODUCT_SPECIFICATION.md`, `PRODUCT_GOAL.md`, `PRODUCT_ACCEPTANCE.md`, `FLEXIBLE_CONTENT_MODEL.md`, `DECISIONS.md`, `EXECUTION_CONTROL.md`, `WORK_INVENTORY.md`, `STATUS.md`, and relevant architecture/implementation docs.
- Inspect the actual latest `main` source, tests, workflows, and current CI evidence. Reconcile stale claims; do not treat historical notes, percentages, or documentation as implementation proof.
- Build a deduplicated requirement-to-code-to-acceptance matrix covering every applicable requirement in Product Specification §§1–21 and every still-open inventory item. Mark each as implemented with evidence, fixed in Pass 1, explicitly out of scope by approved product decision, or unresolved. No silent omissions.
- Inspect all app screens, Engine, Bridge, MCP/agent contracts, runtime/provisioning, provider paths, persistence, exports, renderers, and workflows as one product. Reuse sound code; replace or remove foundations that block correct behavior.

### 2. Close all product capability gaps

The following domains are mandatory audit and completion lanes. They are not separate batches and must be integrated in this one pass.

### 3. Close the inventory without carrying stale work forward

- Re-audit every remaining-work item and historical note in `WORK_INVENTORY.md`; verify against current source before accepting it.
- Explicitly reconcile A–H and all later dated implementation entries, including scene media readiness, editing/timeline, multimodal reference intelligence, adaptive workflow, account performance, captions, variants, render queue, cross-screen recovery, and Studio artifact forms.
- Preserve already-working capabilities; do not rebuild or count them twice. Fix regressions and incomplete integration rather than adding duplicate endpoints/screens.
- For every requirement, record the exact source path/behavior and acceptance evidence. If genuinely impossible because an external capability/credential is unavailable, record **SKIP / NOT VERIFIED**, exact reason and impact. A required acceptance item left unresolved makes the two-pass execution **INCOMPLETE**, not 100%.
- Update `WORK_INVENTORY.md`, `STATUS.md`, and `SESSION_STATE.md` so they describe the actual final Pass 1 source and distinguish implemented, software-tested, provider-verified, built, and not verified.

### 4. Pass 1 exit gate

Pass 1 is complete only when:
- every applicable Product Specification and Product Acceptance requirement has a disposition and none is silently omitted;
- all in-scope implementation and integration fixes are committed to `main`;
- focused checks needed during implementation have been run and failures corrected;
- no known in-scope regression, placeholder, dead control, mock-only success path, or disconnected backend-only feature is misrepresented as delivered;
- documentation and inventory match the actual source;
- the exact final Pass 1 commit SHA is recorded;
- no APK has been built in Pass 1.

If any required item remains unresolved, Pass 1 is not complete and the overall two-pass target cannot be reported as successful.

## Pass 2 — Final verification, then one APK build

## Explicit exclusions — never count as pending work

These exclusions are not blockers, acceptance gates, SKIPs, or progress deductions. A software/CI test is still in scope. Build target is the personal-use product debug APK.

## Required final report

Use only evidence tied to the exact final source:

- **Pass 1:** completion result, all implementation areas closed, commit SHA, unresolved required items (must be none for success).
- **Pass 2:** exact workflow/run and commit; each final check PASS/FAIL/NOT VERIFIED/SKIPPED; one product debug APK build result; artifact filename, size, SHA-256 and location.
- **Outcome:** **SUCCESS** only if Pass 1 is complete, Pass 2 applicable checks pass, and the one APK build succeeds. Otherwise **FAILED / INCOMPLETE** with exact remaining items.
- Never use an unsupported percentage, never call physical testing/signing unfinished, and never claim install/device verification.
