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

The Android entry point is `HomeActivity`. It provisions and monitors the app-private runtime, starts the authenticated local Bridge, and connects to the Python engine. The current screen supports creating and selecting Workspaces, editing core DNA fields, creating Projects, and opening a Project workspace to record unverified research claims, save a concept angle/hook, and create draft content.

This is the first connected product slice, not the complete Content Studio. Research source discovery and evidence review, full concept/script/scene planning, media import and rights review, editing timeline, rendering, QC, account management, and delivery/export still need dedicated user-facing flows. Do not present these areas as complete merely because the engine or Bridge supports them.
