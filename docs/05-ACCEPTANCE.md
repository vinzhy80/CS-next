# 05 — Acceptance criteria

Acceptance is based on observable behavior and evidence. A source file, screen mockup, placeholder button, or documentation statement alone does not establish that a capability works.

## Product-level criteria

### Workspace and DNA
- Users can create, reopen, and manage multiple workspaces.
- Each workspace can retain its own DNA, references, knowledge, and account relationships.
- DNA is applied consistently to concept development, planning, and review.
- Work in one workspace does not leak into another.

### Research and references
- Users can capture and organize references and research sources.
- Source records retain provenance and useful metadata.
- Evidence and assessments can be reviewed and revised.
- Reference analysis extracts reusable craft and structure without copying source expression.
- Research can inform more than one workflow stage.

### Creation and planning
- Users can define a brief that accommodates different content formats and durations.
- Concepts can be compared, selected, revised, and saved.
- Plans can adapt to the selected format rather than forcing one template.
- Existing work survives app restart and can be resumed.

### Production and delivery
- Media can be imported and organized without losing source identity.
- Editing and rendering operations expose meaningful progress and failure states.
- Generated artifacts are stored and retrievable.
- Review findings can be addressed before final approval.
- Export packages contain the approved outputs and relevant metadata.
- External publishing is never reported as complete unless the external platform confirms it.

### Android and local runtime
- A product APK can be built from the current source.
- First-run provisioning can install and prepare the app-private runtime.
- Runtime and Bridge states survive activity recreation and are accurately surfaced.
- The authenticated local Bridge can be started, reached, and stopped safely.
- App restart does not silently corrupt workspace or content data.

## UX acceptance

- The primary action is clear on each screen.
- Layouts are usable at phone width and do not rely on desktop-sized controls.
- Every visible control performs its stated action or is clearly disabled with an explanation.
- Empty, loading, success, and error states are designed intentionally.
- The old Home/Inbox/Explore/Copilot shell is not present.
- The interface does not introduce orange unless explicitly requested.

## Evidence standard

For each accepted capability, retain enough evidence to identify:
- the exact source revision;
- the relevant implementation path;
- the observable scenario and result;
- any limitations or unverified conditions.

Do not retain stale screenshots or test artifacts as proof of a later implementation. Evidence must be regenerated for the revision being assessed.

## Current known limitation

The Android UI now connects runtime startup, Bridge access, Workspace creation/selection, editable DNA fields, Project creation, unverified research-claim capture, concept angle/hook persistence, and draft-content creation/listing. These are source-level integrations; their end-to-end behavior on a physical device remains unverified.

The remaining product surface is substantial: source discovery and capture, reference analysis, claim evidence and source assessment, adaptive plans/scripts/scenes, workspace knowledge and accounts, media import/rights review, editing timeline and render queue, review/QC, and verified publication handoff/export. Each needs an actual UI flow connected to the existing engine contracts and evidence appropriate to the operation.
