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

## Current implementation limits

The Android UI is now connected to Workspace/Project management, source discovery and promotion, source capture, exact-quote evidence review, transcript-based reference signal analysis, concept/script/scene planning, Android document-picker media import, rights review, Project media linking, timeline construction and clip add/trim/split/reorder/remove operations, render queue controls, revision restore, and human content approval.

The following remain incomplete or require further integration:
- Semantic AI creator analysis is not run by the lexical analysis action; it prepares a prompt for an agent. Do not claim AI analysis until an agent returns and persists a result.
- Source reputation is not independently certified. Human source assessments and corroboration are observations, not proof of absolute truth.
- Full creative agent generation, automatic source-to-script synthesis, and DNA-aware automatic review are not represented as complete solely by these manual UI controls.
- Advanced editing controls (effects/keyframes/transitions/audio mixing/captions), render previews, and long-running media reliability need broader UI and device validation.
- Publication is still a human-reviewed export/handoff; no third-party social platform posting is performed.
- Physical-device installation, file-picker permissions across providers, large-file storage pressure, and sustained render execution have not been verified in this change set.

Acceptance still requires observable behavior, current-source evidence, and explicit limits for each capability.
