# Delivery and repository workflow

## 1. One source of truth

The canonical repository is `vinzhy80/CS-next`, branch `main`. Keep durable requirements, decisions, instructions, and evidence here. Do not create parallel instruction files, duplicate plans, or competing sources of truth.

The canonical documents are:
- `AGENTS.md` — rules for every agent.
- `docs/PRODUCT.md` — product definition and scope.
- `docs/EXPERIENCE.md` — UX, onboarding, setup, and visual direction.
- `docs/WORKFLOWS.md` — adaptive creative and agent behavior.
- `docs/TECHNICAL_BOUNDARIES.md` — architecture and security boundaries.
- `docs/ACCEPTANCE.md` — product and evidence acceptance.
- `docs/DELIVERY.md` — execution discipline.

Do not create another document to restate the same rules. Add material to the appropriate canonical file.

## 2. Task execution

1. Read the relevant canonical documents and inspect current implementation.
2. Identify the real user-visible problem and the source paths/contracts involved.
3. Make the smallest coherent change that genuinely solves it. For a foundational redesign, replace the obstructive foundation rather than layering another patch over it.
4. Ensure every task delivers an actual update, fix, or addition.
5. Run focused checks that directly support the change.
6. Update relevant canonical documentation when behavior or an approved decision changes.
7. Commit coherent work to `main` and report exact evidence.

Do not substitute a plan, audit, mock, screenshot, or documentation-only commit for implementation when the task calls for a working product change.

## 3. Redesign discipline

For a broad UI or onboarding redesign:
- inspect the whole current user journey, not only one screenshot;
- map user goals, entry points, navigation, screen responsibilities, states, and dependencies;
- design the new information architecture and first-use path before implementing screens;
- preserve valid domain/backend behavior and migrate contracts deliberately;
- remove old screens/components/navigation patterns that are replaced; do not leave both old and new journeys competing;
- remove dead controls and duplicated entry points;
- ensure setup is progressive and never blocks first value without a real technical reason;
- connect every new control to real behavior;
- update UX acceptance and focused tests alongside implementation.

A redesign is not complete because colors, typography, spacing, or cards changed. It must make the product easier to understand and materially easier to use.

## 4. Testing and build discipline

Use small, targeted checks during implementation. Do not run full test campaigns or build APKs after every minor change. After implementation is ready, run the applicable comprehensive checks, inspect failures, and build the intended product debug APK from the exact verified source revision. Do not use a diagnostic APK as a substitute.

Do not weaken tests or change acceptance criteria to force green. If an external provider or credential is unavailable, report the exact behavior as not verified and state its impact. Continue independent work where possible.

## 5. Blockers

Use SKIP only for a substantial blocker that is difficult or impractical to remove now, depends on unavailable access/hardware/external services, or would consume disproportionate effort while other valuable work can proceed.

Record the blocked behavior, exact reason/evidence, product impact, and condition for revisiting. SKIP does not mean the requirement is complete.

## 6. Progress and reporting

Assess progress from current source behavior, acceptance evidence, tests, and the current build—not old percentages or optimistic documentation. Include UI/UX in the overall product assessment.

Keep reports concise and use these headings:
- **Sudah:** real changes and evidence.
- **Belum:** remaining or unverified work.
- **Progres:** fresh evidence-based overall estimate and next concrete target.

Never claim a change, test, commit, build, provider connection, or verification that did not happen.
