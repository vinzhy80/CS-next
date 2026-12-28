# User experience, onboarding, and visual direction

This document is binding for all Android screens and setup flows. A technically correct feature with a confusing or exhausting user journey is not a finished product.

## 1. The first-minute rule

A first-time user must be able to understand the app and begin a meaningful content task without:
- configuring a model/provider;
- entering API keys, URLs, tokens, ports, or shell commands;
- manually starting the Debian runtime or Bridge;
- completing a long Workspace DNA questionnaire;
- connecting social accounts;
- choosing technical workflow stages.

The first screen should answer three things immediately: what CS helps create, where to begin, and what will happen next. The primary action is to start from an idea, brief, or reference.

## 2. Setup must be progressive, useful, and low-friction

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

## 3. Make setup feel like progress, not administration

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

## 4. Main information architecture

Navigation should reflect user goals, not internal services. The final navigation can evolve, but must keep these conceptual destinations coherent:

- **Home:** resume work, start a new task, and see the next useful action.
- **Workspaces:** switch/create workspaces and manage identity, DNA, reusable resources, and accounts.
- **Projects:** access active and past content assignments and their artifacts.
- **Studio:** develop and execute the selected Project's creative work.
- **Research:** discover, capture, inspect, compare, and verify references/evidence.
- **Library:** reusable media, references, knowledge, and assets.
- **Editor:** revise and assemble deliverables appropriate to the content type.
- **Gallery/Deliverables:** review, open, share, export, and trace outputs.
- **Inbox/Jobs:** see work requiring attention, progress, failures, and resumable tasks.
- **Explore:** discover ideas, formats, methods, and supported sources without imposing a niche.
- **Copilot:** a contextual assistant that understands the current Workspace and Project; not a disconnected generic chatbot.
- **Settings/Providers:** optional configuration and diagnostics separated from creative tasks.

These are capability areas, not an instruction to put every item in a permanent bottom navigation bar. Use hierarchy, contextual entry points, and progressive disclosure to avoid a crowded mobile shell.

## 5. Interaction model

- Mobile-first Android-native behavior, with reliable one-handed use and reachable primary actions.
- One obvious primary action per screen or state.
- Keep context visible: current Workspace and Project should be clear without consuming excessive space.
- Use progressive disclosure for advanced settings and secondary metadata.
- Preserve drafts and state when navigating, backgrounding, or resuming.
- Make loading, empty, success, warning, failure, retry, and unavailable states distinct and actionable.
- Use clear Indonesian user-facing language by default; avoid exposing internal class names, provider codes, or infrastructure jargon.
- Controls must perform the action their labels promise. No decorative or dead controls.
- Avoid repetitive cards, giant rounded containers, dense dashboards, unnecessary metrics, ornamental icons, loud gradients, layered shadows, and orange as a default accent.
- Do not imitate a generic AI chat app. Use a distinctive, calm, content-workflow visual language.

## 6. Screen design test

Before considering a screen done, answer:
1. What user goal does this screen serve?
2. What is the single clearest next action?
3. What information is essential now, and what can wait?
4. What happens on loading, no data, failure, retry, and return?
5. Can a new user understand the labels without technical knowledge?
6. Does the screen preserve Workspace/Project context and user input?
7. Can the user complete the actual task end to end?

If these cannot be answered, the screen is not ready.
