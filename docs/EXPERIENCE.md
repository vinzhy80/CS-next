# User experience, onboarding, and visual direction

This document is binding for all Android screens and setup flows. A technically correct feature with a confusing or exhausting user journey is not a finished product.

## 1. Design identity: distinctive, fluid, and alive

CS must have a recognizable visual identity of its own. Do not assemble a generic SaaS dashboard, a ChatGPT clone, a template marketplace, or a collection of identical rounded cards. Do not mistake novelty for random decoration.

The design should feel like a contemporary creative instrument: confident, expressive, calm, responsive, and purpose-built for making things. It must be visually memorable without sacrificing clarity, accessibility, speed, or consistency.

### Visual principles

- **Distinctive, not derivative:** establish a coherent visual language through typography, hierarchy, spatial rhythm, composition, navigation, and purposeful motion. Do not copy a competitor's screen or rely on a familiar dashboard template.
- **Dynamic, not restless:** layouts may change according to task, content, state, and available space. Motion must communicate continuity, cause-and-effect, progress, or focus; never animate merely to look busy.
- **Expressive, not ornamental:** use contrast, scale, layering, imagery, and editorial composition when they improve meaning. Remove decoration that competes with the task.
- **Fluid, not shapeless:** navigation and transitions should feel connected, while spatial rules and interaction behavior remain predictable.
- **Adaptive, not inconsistent:** different work contexts may have different compositions, but controls, semantics, accessibility, and interaction patterns remain coherent.
- **Quiet confidence:** avoid loud gradients, excessive shadows, decorative emoji, meaningless colorful icons, oversized rounded containers, dense dashboard metrics, and orange as a default accent. Color must communicate hierarchy, state, or identity.
- **Content-led:** let actual creative material, previews, references, and deliverables occupy the visual focus when relevant. Do not bury the work beneath administration UI.

Do not prescribe one universal layout, card system, color palette, or screen template for the entire product. Create a design system with clear principles and reusable primitives, then compose each surface for its purpose.

## 2. Unique interactive layouts: every area earns its own interaction model

**All primary areas must have purpose-designed layouts and interactions.** Do not clone one page template and change its heading, icon, and data. Uniqueness is required at the level of composition, information hierarchy, navigation within the area, and direct manipulation—not merely colors or decoration.

The areas must still share a coherent design language: typography roles, spacing logic, motion principles, accessibility semantics, feedback behavior, and component quality. Reuse reliable primitives and interaction conventions, not whole-page compositions that do not fit the task.

### Area-specific interaction intent

- **Home — activity-driven:** a living entry point that prioritizes resume, create, and the next relevant action. Content adapts to current work; do not turn it into a metrics dashboard.
- **Workspace — identity-driven:** an explorable creative environment for DNA, references, knowledge, resources, and connected accounts. Support contextual editing and review rather than a long settings form.
- **Projects — task-driven:** make active work, status, next actions, and deliverables easy to scan, resume, sort, and manage. Keep project identity and Workspace context clear.
- **Studio — creation-driven:** organize the creative process around the selected outcome and current artifact. Let the work surface adapt to writing, visual, audio, video, or mixed-media tasks.
- **Research — exploration-driven:** support source discovery, comparison, inspection, evidence tracing, and claim review. Make provenance and uncertainty accessible without overwhelming the main view.
- **Library — collection-driven:** make assets and knowledge easy to browse, search, filter, preview, reuse, and understand in context.
- **Editor — direct-manipulation-driven:** prioritize the artifact and its natural editing controls. Use a timeline, canvas, text surface, or other specialized surface only when appropriate to the deliverable.
- **Gallery/Deliverables — output-driven:** foreground previews, versions, readiness, export, sharing, and lineage. Avoid turning finished work into rows of administrative metadata.
- **Inbox/Jobs — attention-driven:** surface what needs the user's attention, what is running, what failed, and what can resume. Group and prioritize by actionable consequence, not internal job codes.
- **Explore — discovery-driven:** support curiosity and useful discovery without imposing a fixed genre or flooding the user with generic templates.
- **Copilot — context-driven:** provide assistance in the current Workspace/Project and relevant artifact. It must understand context and offer actionable changes, not become a disconnected chat destination.
- **Settings/Providers — configuration-driven:** use clear, compact, predictable controls, explanations, validation, and recovery. Technical complexity belongs here, not in creative screens.

These are interaction intentions, not mandatory screen layouts. Designers must discover the best composition for each actual workflow and validate it against user tasks.

### Interaction patterns to explore where appropriate

Use a purposeful mix of direct manipulation, inline editing, contextual toolbars, expandable detail, split or layered work surfaces, adaptive panels, searchable collections, preview-first selection, draggable/reorderable objects, timeline or canvas interaction, and focused conversational input. Do not force all patterns into every area.

Interactions must:
- expose clear affordances and immediate feedback;
- preserve work and selection when users move between related areas;
- support undo/recovery for meaningful destructive or rearrangement actions where feasible;
- avoid hidden gesture-only functionality for essential actions;
- remain usable on narrow Android screens and with one hand;
- provide accessible labels, touch targets, focus behavior, and reduced-motion support;
- avoid modal chains and navigation detours for routine actions;
- distinguish selection, editing, running, saving, and completion states.

A screen may be visually different from its neighbors when its task requires it. It must not become unfamiliar in basic operation. Novelty must never make navigation, controls, or system status ambiguous.

## 3. UX must be designed from user goals

Design the journey before designing isolated screens. Map:
- user intent and entry points;
- what the user already knows or has supplied;
- the shortest successful path;
- decisions the user must make and decisions the system can safely handle;
- where context, Workspace DNA, Project data, and references are needed;
- loading, empty, partial, blocked, error, recovery, completion, and return states;
- how the user moves between related work without losing orientation or input.

Do not make users understand CS's internal architecture. Labels, actions, and navigation must describe the work users want to do, not the service or agent responsible for it.

Every screen must have a clear purpose and a clear next action, but not every screen needs a large primary button. Use the interaction best suited to the task: direct manipulation, contextual actions, inline editing, a focused prompt, a canvas-like work area, a timeline, a list, or a compact setting.

Reduce cognitive load. Avoid asking the same question twice, exposing advanced choices too early, hiding essential actions in unexplained menus, and making users navigate several screens to perform a simple task.

## 3. The first-minute rule

A first-time user must be able to understand the app and begin a meaningful content task without:
- configuring a model/provider;
- entering API keys, URLs, tokens, ports, or shell commands;
- manually starting the Debian runtime or Bridge;
- completing a long Workspace DNA questionnaire;
- connecting social accounts;
- choosing technical workflow stages.

The first screen should answer three things immediately: what CS helps create, where to begin, and what will happen next. The primary action is to start from an idea, brief, or reference.

## 4. Setup must be progressive, useful, and low-friction

Setup is necessary, but it must not become the product's opening obstacle.

### First launch

1. Show a concise welcome and one clear explanation of the product.
2. Start app-managed runtime preparation in the background when needed. Show a calm, human-readable status only if the user needs to wait or take action.
3. Offer a useful starting point: create from an idea/brief/reference, or open a ready-to-edit starter Workspace.
4. Allow the user to begin with a sensible default Workspace. Workspace naming and deeper DNA can be completed later.
5. Do not block first content creation on provider configuration. If AI execution is required and unavailable, explain the exact missing capability at the moment it matters and offer an appropriate next step.

### Progressive Workspace setup

Create a usable Workspace with minimal input. Gather identity and creative direction through a short conversation or optional guided prompts, not a long mandatory form. Start with a few high-value signals such as purpose, audience, and preferred character only when they help the current task. Infer nothing that should be treated as approved fact. Let the user skip, edit, or defer each optional detail.

Offer AI-assisted DNA drafting as an optional convenience. Show a reviewable draft and explain what it changes. Never overwrite approved DNA without consent. Manual editing remains available, but is not the default gate.

### Provider setup

Keep provider configuration in a dedicated advanced/settings area. Explain provider choices in plain language: what works without a key, what needs a key, whether it is free or paid, and what data is sent. Default to no-cost routes only when availability is actually verified. Do not label a provider "free" based only on a product name or assume a keyless route always works. Never silently fall back to a paid model. Validate model IDs against the live discovered catalog before use and return actionable errors.

### Runtime setup

The app owns routine provisioning, service startup, recovery, and health checks. Do not expose internal service URLs, bearer tokens, shell scripts, package-manager commands, or port settings in the normal journey. Technical diagnostics may exist behind a separate advanced/diagnostic surface. Show meaningful progress, explain a real user action if required, and provide retry/recovery without making users decipher logs.

## 5. Make setup feel like progress, not administration

- Use short steps with a visible purpose and a clear sense of completion.
- Prefer a useful choice or small action over a large blank form.
- Provide defaults, examples, and skip/defer options.
- Save progress automatically and allow interruption/resume.
- Explain why a question matters in the context of the user's goal.
- Avoid repeating questions already answered in the brief or Workspace.
- Do not front-load optional configuration.
- Avoid fake progress bars, arbitrary percentages, endless spinners, and repeated setup cards.
- When possible, let the user see a useful artifact being created while background setup continues.
- Error messages must say what failed, what it affects, and what the user can do. Keep raw technical details available for diagnostics, not as the primary message.

## 6. Navigation must be reinvented, not carried forward

**Delete and replace the entire legacy navigation model. Do not reuse it, preserve it for familiarity, or merely reskin it.** This includes the old bottom navigation and its Home / Inbox / Explore / Copilot arrangement, its destinations, tab order, visual treatment, routing assumptions, and interaction behavior. These are not the starting point for the new information architecture.

The new navigation must be designed from user journeys and task relationships after auditing the full product. Do not pre-decide that the replacement must be another bottom bar, a drawer, a sidebar, or a fixed set of tabs. Explore and validate the navigation pattern that best fits a one-handed Android creative tool. It may combine a contextual workspace switcher, task entry, adaptive navigation rail/sheet, direct transitions between related artifacts, and other patterns—but only when each solves a demonstrated usability need.

### Navigation design requirements

- Start from user intent and the user's current context, not a list of backend modules.
- Make the current Workspace, Project, and active artifact understandable without wasting screen space.
- Make the most frequent actions reachable quickly and less frequent destinations discoverable without clutter.
- Preserve navigation state, scroll position, drafts, selections, and editing context when moving between related tasks.
- Provide clear back behavior and predictable return paths; avoid dead ends and modal stacks.
- Allow direct movement between related research, creative work, assets, editing, and deliverables without forcing users to return to a generic home screen.
- Surface background jobs and required attention contextually; do not assume they deserve a permanent primary tab.
- Keep provider configuration and technical diagnostics out of primary creative navigation.
- Avoid duplicate destinations, ambiguous labels, hidden essential actions, and navigation that exposes internal service names.
- Support accessibility, touch ergonomics, narrow screens, orientation changes, and adaptive layouts.
- Do not preserve legacy route names or tab semantics just to reduce migration work. Migrate valid destination capabilities into the new user-centered structure, then remove obsolete navigation code.

### Required redesign process

1. Inventory every current route, screen, entry point, tab, deep link, and navigation state.
2. Map real user journeys and identify duplicate, orphaned, confusing, and technically exposed destinations.
3. Define a new information architecture and navigation model from scratch.
4. Prototype the critical journeys, including first launch, resume work, create from an idea/reference, switch Workspace, move through research and production, edit an output, recover a failed job, and return to an unfinished task.
5. Implement the new navigation as the sole product navigation. Do not leave old and new systems running side by side.
6. Remove obsolete navigation components, route definitions, tab labels, and dead destinations after migrating any still-needed capability.
7. Validate end-to-end task completion, orientation, state preservation, accessibility, and back behavior.

A redesign is not accepted if the old bottom navigation is still present, even with new styling or renamed tabs.

## 7. Interaction and motion system

- Mobile-first Android-native behavior, with reliable one-handed use and reachable primary actions.
- Keep context visible: current Workspace and Project should be clear without consuming excessive space.
- Use progressive disclosure for advanced settings and secondary metadata.
- Preserve drafts and state when navigating, backgrounding, or resuming.
- Make loading, empty, success, warning, failure, retry, and unavailable states distinct and actionable.
- Use clear Indonesian user-facing language by default; avoid exposing internal class names, provider codes, or infrastructure jargon.
- Controls must perform the action their labels promise. No decorative or dead controls.
- Motion must have a purpose: establish spatial continuity, show an item entering or leaving a workflow, communicate a state transition, or give feedback to a direct action.
- Keep motion brief and interruptible. Respect reduced-motion/accessibility preferences and avoid delaying task completion.
- Prefer direct manipulation where it makes creative work easier. Do not turn every task into a chat exchange or a multi-step wizard.
- Use responsive compositions that adapt to screen size, orientation, content type, and task state without breaking hierarchy.
- Avoid repetitive cards, giant rounded containers, dense dashboards, unnecessary metrics, ornamental icons, loud gradients, layered shadows, and orange as a default accent.
- Do not imitate a generic AI chat app. Use a distinctive, calm, content-workflow visual language.

## 8. Screen design and usability validation

Before considering a screen done, answer:
1. What user goal does this screen serve?
2. What is the clearest next action or useful interaction?
3. What information is essential now, and what can wait?
4. What happens on loading, no data, partial data, failure, retry, and return?
5. Can a new user understand the labels without technical knowledge?
6. Does the screen preserve Workspace/Project context and user input?
7. Can the user complete the actual task end to end?
8. Does the visual composition have a reason to exist beyond looking fashionable?
9. Does motion improve comprehension or feedback?
10. Is the interaction usable with one hand and accessible?

Validate complete journeys, not just isolated screenshots. Evaluate time-to-first-value, unnecessary decisions, navigation depth, error recovery, task completion, accessibility, and consistency across different content types. A visually attractive mockup is not evidence of a usable product.

If these cannot be answered, the screen is not ready.
