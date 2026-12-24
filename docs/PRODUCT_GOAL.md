# CS-next — Product Goal

## The product we are building

CS-next is a complete, general-purpose, AI-assisted Content Studio delivered as one installable Android application.

It is a working environment for developing content from an initial idea through research, creative development, production, review, and final delivery. It is not an agent demo, a collection of technical screens, a Bridge controller, a runtime installer, or a debug APK presented as the finished product. Agents, providers, engines, the Debian environment, and the Bridge are internal capabilities that serve the Content Studio. The user should experience one coherent product.

The primary delivery target is an Android APK. The app owns and manages its private Debian-compatible ARM64 runtime and supporting services. Initial provisioning and normal startup should be handled by the app; ordinary users must not need to enter URLs, tokens, shell commands, Bridge settings, or manually start services. Technical diagnostics may exist, but they must be separate from the normal product experience.

## What users must be able to do

1. **Create and manage Workspaces.** Each Workspace has its own editable DNA: identity, goals, audience, voice, style, creative direction, standards, exclusions, references, reusable knowledge, media library, accounts, and Gallery. DNA is flexible user-owned context, not a rigid mandatory form.
2. **Create Projects from briefs.** A Project belongs to a Workspace and describes a specific content task or campaign. Its brief and explicit instructions can override Workspace preferences for that work.
3. **Research and understand references.** Discover and acquire accessible source material, inspect article/page text and available video/audio/image material, and preserve source links, capture metadata, excerpts, timestamps where genuinely available, attribution, and provenance. Analyze more than the topic or summary: identify hook, setup/payoff, narrative structure, pacing, visual grammar, editing patterns, storytelling, rhetorical devices, emotional progression, and transferable creative techniques. Understand overlapping content modes and tone, including entertainment, memes, humor mechanisms, irony, sarcasm, satire, parody, education, promotion, documentary, serious editorial delivery, and mixed forms. Distinguish subject seriousness from presentation tone; assess context and sensitivity before recommending humor. Sarcasm and satire require contextual evidence, not keyword matching. Separate observable evidence, interpretation, and unknowns; never claim visual/audio understanding when only text is available. Verify factual claims, preserve citations and provenance, and keep research available throughout the workflow rather than confining it to one preliminary step.
4. **Develop original concepts and plans.** Turn the brief and verified research into suitable concepts, angles, formats, scripts, outlines, storyboards, scene plans, and production instructions. Learn from reference techniques without copying their subject, wording, or protected expression. Avoid clichés where relevant and explain meaningful assumptions.
5. **Produce and manage deliverables.** Support the actual requested content type: video, short-form video, article, social post, carousel, image, audio, podcast, and extensible future formats. Manage source files, footage, images, audio, scripts, captions, subtitles, thumbnails, platform variants, intermediate outputs, and final assets. Do not force every task into a video-only or fixed linear workflow.
6. **Edit, render, and check media.** Where the format requires it, provide real production operations such as trimming, cutting, sequencing, transitions, effects, captions, speed changes, resizing, rendering, and quality checks. Show the actual resulting artifact and its state. A record, mock control, endpoint, or success message alone is not a completed production capability.
7. **Use an integrated AI agent.** The agent helps users research, reason, plan, create, operate available tools, and move work forward in context. It must use the active Workspace DNA, Project brief, relevant research and assets, and current user instructions. It must report tool outcomes truthfully, preserve work, expose progress/errors, and never claim an operation happened when it did not.
8. **Review, export, and distribute.** Users can inspect and revise outputs, approve them, export usable files in the requested formats, and prepare platform-specific publishing packages. The user retains final approval. Manual publishing handoff is acceptable where a platform integration is not available; actual upload, scheduling, and analytics must not be claimed until implemented and connected.
9. **Manage multiple accounts and channels.** A Workspace must be able to organize multiple social/platform accounts and create appropriate variants for different destinations. Do not impose an arbitrary small account limit. Keep account connections and publication actions explicit and secure.
10. **Return to ongoing work.** Workspaces, Projects, research, drafts, media, decisions, jobs, and outputs must persist across app restarts. Users can understand what is complete, in progress, waiting, or failed and safely resume.

## Product principles

- **One product, not exposed infrastructure.** Technical subsystems exist to make Content Studio work; they are not the user's primary workflow.
- **General-purpose and adaptable.** Do not hard-code one niche, creator style, content format, platform, or mandatory sequence. Presets are optional starting points.
- **Research-led and evidence-aware.** Preserve source links, uncertainty, factual verification, and asset/content provenance. Creativity does not excuse unsupported factual claims.
- **User-directed.** Current explicit instructions take precedence over defaults and Workspace preferences. The user controls consequential actions, approvals, export, and publishing.
- **Agent-capable, not agent-dependent.** The product remains understandable and useful when an AI provider is unavailable. Do not make one agent framework or provider the product itself.
- **Cost-transparent.** Prefer free and low-cost options where practical; support suitable provider modes (including BYOK and non-key flows where available). Never silently incur charges or switch to a paid provider. Do not require local LLM inference on the phone.
- **Android-first.** Design for a phone, touch interaction, changing orientation, readable screens, and practical device resource limits. Use a compact, calm, native-feeling interface. Avoid unnecessary technical forms, dashboard clutter, oversized cards, decorative noise, and orange by default.
- **Safe and private.** Keep runtime services private to the app, authenticate the loopback Bridge, protect credentials and user data, and enforce Workspace/Project boundaries.
- **Replace what blocks progress.** Existing components, architecture, libraries, and decisions are implementation choices, not sacred history. Keep what demonstrably helps; replace or remove what blocks a better working product.

## Expected end-to-end experience

A user installs and opens the APK → the app prepares and manages its required runtime automatically → the user creates or opens a Workspace and defines its DNA → starts a Project with an ordinary-language brief → researches sources and references → develops a concept and plan → creates and edits the requested deliverables → reviews actual outputs and quality checks → exports or prepares distribution → gives final approval for publishing.

This is a flexible capability flow, not a mandatory wizard. Users may enter at a relevant point, repeat research or editing, skip irrelevant steps, and work on multiple Projects.

## What counts as a finished product

CS-next is not finished merely because:
- an APK compiles or installs;
- a package has a product name or release signature;
- a screen, button, mockup, endpoint, Bridge action, or database record exists;
- a runtime or agent starts successfully;
- isolated unit tests pass; or
- a document says a feature is implemented.

The product is finished when the installed Android app provides a coherent, usable Content Studio experience and its promised workflows work end to end in the real target environment. The APK must open directly into the product, manage its runtime without technical setup by the user, preserve user work, and let users complete the supported creation and delivery tasks. Each capability must be described according to evidence: implemented, tested in a simulated environment, verified on a real device, or not yet implemented. Never blur these states.

A release-quality build must be a properly configured, signed Android release package, distinct from diagnostic/debug builds. Release packaging is one part of completion, not a substitute for completing the product.

## Decision rule for all contributors and agents

When choosing the next action, ask: **Does this materially move CS-next toward a coherent, working, end-to-end Content Studio on Android?**

Prefer implementing and integrating the highest-value missing product behavior. Inspect the actual repository and current evidence before asking the owner questions. Do not ask the owner to choose between UI completion and APK delivery: both are parts of the same product goal. Ask only for a genuinely unresolved product decision, required authorization, or a physical-device action that cannot be performed remotely. Do not stop at another plan or checklist when implementation can proceed.


## Mandatory multimodal reference understanding

For accessible video references, CS-next must inspect actual visual frames across the content and process the actual audio track when present and accessible. It must align meaningful visual/audio events by original-media timestamps. Transcript, subtitles, title, description, metadata, and thumbnail are supplementary inputs; none substitutes for inspecting the audiovisual media. Image references require inspection of actual image pixels. Audio references require processing the actual audio signal. If a modality cannot be accessed through an authorized method, the system must identify that exact limitation and must not claim complete analysis. Detailed pipeline requirements and acceptance tests are defined in [Canonical Product Specification](PRODUCT_SPECIFICATION.md), §§4 and 20.
