# CS-next Execution Guidance

**Start with [AGENTS.md](../AGENTS.md).** It contains the owner's current mandatory execution order and identifies the only active part. Do not infer a different schedule from older notes or historical task records.

This document is the supporting reference for product direction, priorities, architecture, and engineering constraints. It does not define a separate progress schedule or authorize agents to skip ahead.

## Overall product direction

CS-next is one Android-first, general-purpose **Content Intelligence & Production System**, not an agent demo, chat clone, runtime manager, or collection of technical screens.

Its two connected intelligence foundations are:

1. **Adaptive Content Creation & Production Intelligence** — understand the brief, Workspace DNA, references, audience, research, available assets, and constraints; then develop original concepts and produce the requested content type with appropriate content grammar, media composition, pacing, editing, and quality checks.
2. **Adaptive Human–AI Interaction Intelligence** — understand user intent and working context, choose when to ask versus act, coordinate tools and agents, explain consequential choices, preserve progress, and adapt interaction to the task without making the user manage technical internals.

The main user surface is a visual/content-preview-first Creative Workspace with integrated conversational assistance and contextual actions. It is not a chat-only interface. Workspace DNA, Project brief, references, storyboard, assets, active output, and production state should remain connected and navigable. Keep the Android UI compact, neutral, touch-friendly, and useful on a phone; no orange by default, decorative clutter, or generic dashboard patterns.

Workspace owns reusable identity and context:
- **Core DNA:** identity, niche/positioning, audience, editorial principles, quality standards, and boundaries. Changes to foundational identity require user approval.
- **Creative DNA:** storytelling, tone, humor/emotion, visual/audio character, and editing preferences. It guides style without forcing identical outputs.
- **Adaptive DNA:** learned, evidence-backed preferences and performance signals. It may evolve within user-defined boundaries; it must not silently rewrite Core DNA.

A Project belongs to one Workspace and owns its brief, task-specific overrides, research, plans, jobs, deliverables, review, and approval. Explicit Project instructions take precedence over Workspace defaults for that work. Research and provenance remain available throughout the workflow.

## Product capability flow

The system must be able to move flexibly through:

**Intent/brief → research and reference understanding → concept → script or equivalent content plan → storyboard/scene plan → media discovery/acquisition → production and editing → QC/revision → variants and metadata → export/publishing handoff.**

This is a capability map, not a mandatory wizard. Users can enter at a relevant point, repeat steps, omit irrelevant artifacts, and work across video, image, text, audio, podcast, carousel, social posts, articles, and future formats. Do not force all deliverables into a video-only or fixed linear pipeline.

For accessible audiovisual references, actual image frames and audio signals must be inspected. Transcript, title, metadata, and thumbnail are supplementary only. Preserve original-media timestamps, source provenance, modality coverage, evidence, interpretations, and unknowns. A transport success, prompt instruction, or structured response is not proof of semantic perception. Partial access must remain explicitly partial.

## Execution priority

Prioritize by user-visible product value and dependency, not by whichever subsystem is easiest to integrate.

### P0 — Make the core creation loop real

- Close the critical path from Workspace/DNA and Project brief through research, reference intelligence, concept/scene planning, actual media output, review, and export.
- Finish and verify real multimodal reference understanding: prove that a compatible model receives actual image/audio payloads, interprets them, grounds observations in original-media locators, distinguishes observation from inference and unknowns, and persists the result for the correct reference.
- Ensure agent/tool execution operates against the active Workspace and Project scope, reports actual outcomes, resumes safely, and respects approvals and DNA boundaries.
- Keep the product app coherent: visual workspace, contextual AI assistance, research, assets, jobs, and outputs must be parts of one experience rather than separate diagnostic surfaces.

### P1 — Complete production capability

- Expand real editing/composition beyond isolated transforms: multi-clip sequencing, overlays/text/captions, transitions, audio mixing, timing, and format/platform variants as required by the task.
- Make asset discovery, rights/access states, acquisition, source attribution, and media-library reuse work across supported asset types.
- Ensure QC checks the actual rendered artifact and user constraints, not only metadata or success flags.

### P2 — Close the learning and distribution loop

- Build on the account-performance foundation to support meaningful content/format cohorts, retention normalization, evidence-ranked recommendations, and user-reviewed learning.
- Add platform analytics/connectors only where authorized access and actual data retrieval are verified.
- Prepare publishing packages and manual handoff by default; connected publishing, scheduling, and analytics must not be claimed until implemented and authorized.

## Architecture and cost boundaries

- Android, Debian/PRoot, Python Engine, Cybara, MCP, Bridge, FFmpeg, providers, and adapters are replaceable infrastructure. Keep contracts stable where useful, but replace components that block a better working solution.
- The product must remain understandable and useful when an AI provider is unavailable. Support suitable free, BYOK, OAuth/CLI, local-service, and no-auth modes where actually available; do not assume every provider requires an API key.
- Never silently incur charges, switch to a paid provider, or require on-device local LLM inference.
- Keep runtime services private to the app, Bridge authenticated and loopback-only, credentials protected, and Workspace/Project access scoped.
- The user retains final approval for consequential edits, exports, and publishing.

## Engineering and verification

- Work on the highest-value unfinished product behavior in the active part specified by `AGENTS.md`.
- Inspect the latest source, branch, tests, work inventory, and status before changing code. The canonical integration branch is `main`; do not silently treat an unmerged feature branch as integrated.
- Prefer complete vertical slices. Do not create extra plans, stages, gates, templates, or documents unless they solve a demonstrated problem.
- Use **SKIP** only for major blockers; record evidence, impact, and revisit condition, then continue with independent work.
- During implementation, use only small, task-focused checks. Comprehensive testing belongs at the end of implementation, before the final APK/artifact build.
- Tie every result to the exact source snapshot, command, environment, and output. State PASS, FAIL, NOT VERIFIED, or SKIPPED accurately.
- Never report a feature as complete based only on a file, screen, endpoint, record, or test definition. Describe the behavior actually exercised and its known limits.
- Development APKs may be built when useful. Do not apply release-only signing requirements to ordinary personal development builds.
- Protect user data, credentials, local files, and media provenance. Keep the Bridge authenticated and loopback-only.
- Every progress report must use **Sudah**, **Belum**, and **Progres**, as defined in `AGENTS.md`.

## Repository

- Repository: `vinzhy80/CS-next`
- Canonical branch: `main`
- This document is supporting engineering guidance. The owner schedule and currently active part are controlled only by the root `AGENTS.md`.
