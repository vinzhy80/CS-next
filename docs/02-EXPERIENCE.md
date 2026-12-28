# 02 — Experience and interface principles

## Primary experience: Conversation

CS-next opens directly into a persistent AI Conversation. Conversation is the primary navigation and work surface, not an optional chatbot attached to a Project-management UI. A first-time user can type or attach a reference immediately; no Workspace, Project, DNA, provider, or social-account setup is required before the first message.

The composer is the central action. The conversation timeline presents user messages, assistant responses, attachments, citations, tool activity, approval requests, job progress, errors, and versioned deliverables. Specialized editors open from relevant artifacts and return the user to the originating conversation.

## Interaction principles

- One clear primary action: send a message or attach material.
- Understand ordinary language; do not turn every request into a form.
- Reuse available conversation context and supplied references; do not ask users to re-enter information already available.
- Let the agent propose and execute the next useful step when safe. Ask only for genuinely blocking details.
- Keep important actions within practical thumb reach.
- Use concise Indonesian labels and plain explanations.
- Present work as reviewable artifacts and actionable steps, not undifferentiated text.
- Show progress only when it reflects real persisted or reported state.
- Make errors actionable and preserve drafts, attachments, and outputs across restarts.
- Request approval for consequential external or destructive actions.

## Progressive disclosure

Workspace identity/DNA, reusable knowledge, references, asset libraries, social accounts, provider connections, and advanced controls are secondary context/settings surfaces. They are available when useful, but never block the first conversation. Configuration should be requested at the point of need, with a clear explanation of why it is required.

## Visual direction

Use a restrained, quiet visual system with strong typography, clear hierarchy, and deliberate spacing. Neutral surfaces and a limited functional accent are preferred. The experience should feel like a polished Android productivity application, not a desktop SaaS dashboard compressed onto a phone.

Do not use orange unless the owner explicitly selects it. Avoid:
- setup dashboards and onboarding forms on Home;
- generic SaaS dashboard layouts and vanity statistics;
- decorative gradients and layered shadows;
- large rounded containers repeated everywhere;
- decorative emoji and meaningless colorful icons;
- UI elements that look interactive but have no working action;
- dense stage chips and mandatory Project-centric navigation.

## Information architecture

1. **Conversation** — default Home, history, composer, attachments, agent activity, approvals, and deliverables.
2. **Library** — reusable Workspace identity/DNA, references, knowledge, media, and accounts.
3. **Settings** — optional provider/model connections, runtime status, privacy, and advanced configuration.
4. **Artifact editors** — contextual specialist surfaces for scripts, scene plans, timelines, QC, and delivery, opened from a conversation artifact.

These are conceptual areas, not a mandate for four permanent bottom-navigation tabs. Use compact navigation appropriate to a 360dp phone screen.

## Domain language

"Project" is not a primary user-facing concept in the rebuilt experience. New work starts and continues in Conversations. Existing Project records remain preserved and may be shown as legacy provenance or migrated/associated with a Conversation; never delete them as a shortcut to changing navigation.

## Current implementation status

The current HomeActivity is still Workspace/Project-first and does not satisfy this experience contract. It must be replaced as the launcher experience, not cosmetically restyled. The Conversation-first architecture and migration requirements are specified in [00 — Conversation-first architecture](00-CONVERSATION-FIRST-ARCHITECTURE.md). No claim of a working chat should be made until conversation persistence, provider-backed inference, CS tool execution, and failure recovery are connected.
