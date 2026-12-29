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

## Mobile agent experience research

### Reference

Use [OpenCode Mobile Next](https://github.com/Eslamasabry/opencode-mobile-next) as an interaction and information-architecture reference, not as a product template. Its relevant patterns include:

- Home as the front door to recent conversations and work that needs attention, rather than a technical setup dashboard.
- A conversation/session as the durable unit of agent work.
- A readable activity timeline in which agent steps, tool activity, questions, and approvals are distinct and inspectable.
- Contextual decisions: answer a question or approve an action at the point where it blocks progress.
- A persistent composer for steering the active agent, with drafts and session context preserved.
- Technical setup and provider management kept out of the primary creative workflow unless setup is actually required.

### CS-next adaptation

CS-next is a content-production agent, not a coding agent. Keep the interaction patterns above, but replace coding concepts with content work:

- A **content session** owns the brief, active Workspace DNA, references, research, concept, script, scenes, media, edits, review decisions, and deliverables.
- The Home surface should prioritize recent content sessions, sessions that need the user's input, and a clear **Buat konten** action. Workspace selection and technical runtime status should remain accessible without dominating the page.
- Agent activity should read as creative-production steps: understanding the brief, researching sources, checking claims, developing concepts, planning scenes, preparing media, editing, and reviewing. Show only steps supported by real engine or agent state.
- Questions and approval requests should be actionable inline, with the relevant content context visible. Never imply a publish action has happened when the system only prepared a handoff package.
- Results should be inspectable content artifacts (research evidence, concept options, script sections, scene plans, media/timeline revisions, QC findings, and delivery packages), not code diffs.
- The active Workspace DNA should remain visible as context and govern recommendations throughout the session; it must not become a repeated onboarding form.

Do not copy OpenCode's Linux setup flow, coding terminology, agent catalogue, diff viewer, or developer-specific controls. Reuse only interaction principles that improve content work on a phone.

### First-run behavior

The first-run screen must not look like a setup console. Start runtime provisioning automatically as it does today, then show a quiet status message and a single next action only when user intervention is required. Keep technical details, provider configuration, and diagnostics in their appropriate settings surfaces. Once the runtime is ready, transition into the normal content workspace without requiring the user to understand Debian, Bridge, ports, or gateway internals.

### One-prompt content start

The primary Home action is a single natural-language brief, not a multi-field setup wizard. When the user submits an idea, CS-next reuses the active Workspace, otherwise reuses the existing primary Workspace, and creates a neutral default Workspace only when none exists. It creates a Project from the submitted brief and opens the Agent with that instruction already drafted. Workspace name, Project title, and initial brief are derived automatically; DNA, audience, format, duration, references, and other missing details are not mandatory form fields before work can begin. The Agent should infer safe provisional values from the brief and existing context, disclose assumptions, and ask at most one blocking question at a time. If Workspace DNA is empty, it may propose a concise DNA draft and save a partial update only after the user explicitly approves it through the scoped DNA-patch operation. It must not invent facts, sources, credentials, account access, or completed work.

### Low-friction Agent activation

The initial Agent path defaults to Kilo Auto Free (kilo-auto/free) with no provider API key or manual model ID. The app generates its local gateway credential itself. The user must explicitly acknowledge that prompts and outputs may be forwarded to third-party model providers, logged, and potentially used to improve their services before activating this route; do not submit secrets or sensitive data. Free-model availability and rate limits are not guaranteed. Other providers remain optional advanced choices. Do not silently send user content to a third-party inference provider without this acknowledgement.

Human decisions remain explicit where they cannot safely be automated: account authentication, legal/media-rights decisions, creative approval, and final publication. These should be requested only at the point they become necessary, not as prerequisites to starting a content brief.

## Current UI implementation

The Android entry point is `HomeActivity`. It provisions the app-private Debian runtime, starts the authenticated loopback Bridge, and connects to the Python engine. Workspace screens support creating/selecting Workspaces, editing DNA, and creating Projects.

The current interface pass keeps the Android-first Workspace and Project structure, with restrained neutral surfaces and contextual project actions. The first-run Home no longer presents runtime setup as a large dashboard card: provisioning continues automatically, the screen shows a concise state and progress, and exposes a single recovery or connection action only when needed. Once the Bridge is available, Home returns to the creative Workspace entry. A Workspace management surface now exposes reusable knowledge, references, social-account records, and provider/model metadata. Provider setup is deliberately described as metadata only; it does not imply that OAuth, credentials, or a provider connection has been created. Creation and editing dialogs disable confirmation when required fields are empty or invalid, and media import is bounded to 512 MB per file to prevent an unbounded copy into app cache.

The Home now also has a one-prompt content start. It reuses the active/primary Workspace or creates a default one, creates a Project from the user's natural-language brief, and opens the Agent with the original instruction drafted. The default Agent route uses Kilo Auto Free (kilo-auto/free), generates the local gateway key internally, and requires an explicit third-party data-processing acknowledgement; alternative provider/API-key setup is advanced. The scoped CS MCP now exposes no-key public source discovery across Wikipedia, Crossref and OpenAlex plus Project-linked source creation, so the Agent can capture real references, create unverified claims, capture source text, and attach exact evidence quotes without the user manually transcribing each item. Script and scene-plan artifact persistence is exposed to the Agent. This reduces data entry but does not claim that an AI-generated claim is human-verified or that free inference is always available.

The Project workspace now exposes six connected work areas:

- **Riset:** create claims, search public sources, promote discovery candidates into the reference library, capture source text, attach exact excerpts, review evidence, and prepare creator/reference analysis from supplied transcripts or notes.
- **Rencana:** create and revise concepts, script sections, and scene plans; existing sections and scenes can be edited or removed.
- **Media:** import files through Android's document picker into the Workspace media library, link assets to a Project, and record a human rights/licence review. Imported media defaults to `unknown` rights.
- **Editing:** build a timeline from a saved scene plan, add linked media clips, trim, split, reorder within a track, remove clips, and submit timeline renders to the local queue.
- **Review:** inspect render job status and QC payloads, retry/cancel eligible jobs, restore editing revisions, and move content drafts through human review to approval.
- **Serahkan:** select approved content and a Project-linked social account, create a manual publication handoff archive, verify its manifest and checksums, and save the ZIP through Android's document picker. This is a local export; it does not publish or schedule content remotely.

These flows are connected to existing engine contracts. They do not imply that semantic AI analysis has been executed, that all media licences are verified, or that a render has passed QC. The reference-analysis action stores text signals and prepares an agent prompt; semantic analysis awaits an agent. External social publishing remains a manual handoff. Physical-device usability and long-duration media workflows still require real-device verification.
