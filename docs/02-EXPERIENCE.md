# 02 — Experience and interface principles

## Platform

The primary experience is an Android application designed for a phone-sized screen. The UI should feel native and operational rather than like a desktop web dashboard compressed onto mobile.

## Interaction principles

- One clear primary action per screen or task state.
- Keep important actions within practical thumb reach.
- Use concise Indonesian labels and plain explanations.
- Present generated work as structured, reviewable outputs and actionable steps, not long undifferentiated text.
- Show progress only when it reflects real persisted or reported state.
- Make errors actionable: explain what failed, what remains intact, and what the user can do next.
- Preserve user work and drafts across navigation and app restarts.

## Visual direction

Use a restrained, quiet visual system with strong typography, clear hierarchy, and deliberate spacing. Neutral surfaces and a limited functional accent are preferred.

Do not use orange unless the owner explicitly selects it. Avoid:
- generic SaaS dashboard layouts;
- the retired Home/Inbox/Explore/Copilot navigation model;
- decorative gradients and layered shadows;
- large rounded containers repeated everywhere;
- decorative emoji, meaningless colorful icons, and vanity statistics;
- UI elements that look interactive but have no working action.

## Information architecture

The product should be organized around meaningful work, not a collection of arbitrary tabs. The conceptual areas are:

1. **Workspace** — identity, DNA, knowledge, references, and accounts.
2. **Create** — brief, concept, research, and content plan.
3. **Produce** — assets, media preparation, editing, captions, and render tasks.
4. **Review** — factual checks, creative quality, workspace-DNA alignment, and revisions.
5. **Deliver** — export package, metadata, and publication handoff.

These are product domains, not a mandate to implement five permanent bottom-navigation tabs. Navigation must follow actual task context and screen constraints.

## Current UI implementation

The Android entry point is `HomeActivity`. It provisions the app-private Debian runtime, starts the authenticated loopback Bridge, and connects to the Python engine. Workspace screens support creating/selecting Workspaces, editing DNA, and creating Projects.

The current interface pass uses a compact Android-first Workspace home, a clear local-runtime status, restrained neutral surfaces, and compact stage chips inside the Project workspace. Project actions remain contextual rather than being spread across a permanent global tab bar. A Workspace management surface now exposes reusable knowledge, references, social-account records, and provider/model metadata. Provider setup is deliberately described as metadata only; it does not imply that OAuth, credentials, or a provider connection has been created. Creation and editing dialogs disable confirmation when required fields are empty or invalid, and media import is bounded to 512 MB per file to prevent an unbounded copy into app cache.

The Project workspace now exposes six connected work areas:

- **Riset:** create claims, search public sources, promote discovery candidates into the reference library, capture source text, attach exact excerpts, review evidence, and prepare creator/reference analysis from supplied transcripts or notes.
- **Rencana:** create and revise concepts, script sections, and scene plans; existing sections and scenes can be edited or removed.
- **Media:** import files through Android's document picker into the Workspace media library, link assets to a Project, and record a human rights/licence review. Imported media defaults to `unknown` rights.
- **Editing:** build a timeline from a saved scene plan, add linked media clips, trim, split, reorder within a track, remove clips, and submit timeline renders to the local queue.
- **Review:** inspect render job status and QC payloads, retry/cancel eligible jobs, restore editing revisions, and move content drafts through human review to approval.
- **Serahkan:** select approved content and a Project-linked social account, create a manual publication handoff archive, verify its manifest and checksums, and save the ZIP through Android's document picker. This is a local export; it does not publish or schedule content remotely.

These flows are connected to existing engine contracts. They do not imply that semantic AI analysis has been executed, that all media licences are verified, or that a render has passed QC. The reference-analysis action stores text signals and prepares an agent prompt; semantic analysis awaits an agent. External social publishing remains a manual handoff. Physical-device usability and long-duration media workflows still require real-device verification.
