# Flexible Content Model

## Product rule

CS-next is general-purpose. It must not force a Workspace into a predefined niche, style, storytelling formula, content type, platform, or production sequence. Presets and examples are optional starting points only. Users can create, rename, combine, replace, or leave any of these dimensions undefined.

**Flexible by default, structured when useful.** Structure helps the user and agent understand work; it must not become a gate that blocks a valid creative approach.

## Separate the dimensions

- **Workspace DNA:** reusable identity and preferences for one creative environment. It can contain any user-defined JSON fields and can be edited over time. Niche, audience, voice, visual language, storytelling preferences, editorial standards, exclusions, and examples are optional concepts, not required schema sections.
- **Project brief:** the intent and constraints of one piece/campaign. It may override or temporarily depart from Workspace DNA. The user has final say.
- **Project creative overrides:** an optional, extensible JSON object for explicit per-Project creative departures (for example tone, visual approach, format, or custom rules). It is scoped to that Project, may be empty, and never writes back into Workspace DNA. Current explicit user instructions still take precedence.
- **Content type:** a descriptive label for the deliverable (video, article, podcast, interactive map, course, live stream, etc.). Built-in labels are suggestions; custom labels are valid.
- **Format/specification:** technical or editorial properties (aspect ratio, duration, dimensions, language, platform-native format, accessibility, etc.). These vary by deliverable and platform; they must not be inferred from content type alone.
- **Platform/account:** distribution destination. One deliverable may have multiple platform variants and multiple account publication records. Platform lists must remain extensible.
- **Workflow:** a set of useful capabilities and states, not a mandatory linear wizard. Users can enter at the appropriate stage, skip irrelevant stages, repeat stages, or define their own sequence.
- **Deliverables/assets:** final and intermediate outputs such as script, footage, edit, rendered video, thumbnail, caption, subtitle, transcript, post copy, carousel slides, metadata, and source files. These are linked but remain independently manageable.

## Goal-directed adaptive intelligence

CS-next MUST behave as a goal-directed creative system, not as a fixed sequence of forms or a macro that blindly executes predefined steps. For each request, it must determine the intended outcome, context, constraints, available evidence/assets, and applicable Workspace DNA/Project overrides before choosing a method.

The system's decisions must be observable in product behavior. A prompt or document that says the system is intelligent is not implementation evidence.

### Required decision loop

1. **Understand the outcome:** identify what the user wants to make or achieve, for whom, and under which explicit constraints. Do not assume a video, platform, genre, audience, or production method when it was not specified.
2. **Assemble relevant context:** use the current request, Project brief, applicable DNA/overrides, linked references and research, available assets, prior approved work, and actual system capabilities. Preserve provenance so the user can tell where important decisions came from.
3. **Explore viable approaches:** consider materially different creative treatments when they could change the result. Analyze references for transferable craft—such as structure, hook, pacing, visual grammar, sound design, transitions, emotional progression, and editing rhythm—not just topic or surface appearance. Compare multiple references where available; distinguish shared patterns, unique traits, contradictions, and opportunities to combine them.
4. **Choose the minimum sufficient workflow:** select only the stages, artifacts, tools, and checks needed for this outcome. A stage may be skipped, repeated, reordered, or branched when appropriate. Do not create an artifact merely to satisfy a fixed pipeline.
5. **Produce and validate:** generate the requested deliverable using the selected treatment. Validate against the user's goal, explicit constraints, source evidence, format/platform requirements, and relevant quality criteria.
6. **Explain and learn:** communicate material assumptions, trade-offs, skipped steps, and unresolved limitations. Use user corrections and outcome evidence to improve future recommendations without silently changing user-owned DNA or approved rules.

### Adaptation requirements

- No creative dimension is universally mandatory. Narration, dialogue, presenter, human faces, subtitles, on-screen text, music, sound effects, footage, animation, a conventional script, or even video itself may be absent when the task does not need it.
- Treat creative dimensions independently. For example, a music-led visual edit may use original footage, beat-synchronized cuts, speed changes, and effects without narration or captions. A chat-story may use dialogue, message timing, avatars, and music. These are possible treatments, not templates that every task must follow.
- Do not require Script before Scene Plan, or any other artifact dependency, unless the selected deliverable genuinely depends on it. A Scene Plan may be built directly from a Creative Treatment, brief, references, and assets when no conventional script applies.
- Research and source verification must remain available wherever factual claims or reference-derived decisions are involved. Creative style does not excuse unsupported factual claims.
- A reference is evidence and inspiration, not permission to copy protected expression, and not an instruction to change the Workspace's niche or DNA. Extract reusable techniques and create a distinct result.
- Do not overfit to the latest example, a small sample of references, one genre, or the easiest currently implemented feature. Support user-defined and unfamiliar approaches through extensible data and capability-aware composition.
- Prefer a sensible, reversible default over interrupting the user for minor details. Ask only when ambiguity materially changes the result, creates a consequential risk, or requires user authorization.
- Be capability-aware. Do not promise or simulate unavailable analysis, media processing, provider access, or automation. State what can be done now, what requires a configured capability, and what remains unverified.
- Keep consequential changes, final export, and publication under the user's approval. Learning may propose changes; it must not silently rewrite Core DNA, approved Creative DNA, or user-authored constraints.

### Evidence-based creative learning

Reference analysis and production feedback may produce **candidate Workspace Knowledge**: reusable observations with source/reference locators, confidence, scope, and supporting examples. Candidate knowledge is not automatically an instruction or a DNA mutation.

When learning from multiple references or outcomes, the system should identify:
- recurring techniques supported by more than one example;
- distinctive techniques that are useful only in a particular context;
- conflicting signals and the conditions under which each may work;
- observed results versus hypotheses or subjective interpretation;
- the scope where a lesson is likely to transfer, and where it should not be generalized.

The system may use approved knowledge as context for later work. Changes to foundational identity or approved standards require the user's direction/approval under the Canonical Product Specification. Preserve the source and history of learned recommendations so they can be reviewed, corrected, or rejected.

### Acceptance criteria for adaptive behavior

A capability is not accepted merely because a prompt, form, schema, or specification describes it. Relevant implementation must demonstrate behavior across materially different cases, including:

1. a music-led visual edit with no narration, dialogue, or captions;
2. a chat-story whose dialogue and visual message timing are central;
3. a factual commentary/explainer requiring research and source verification;
4. a footage-led or presenter-led treatment when the brief calls for it;
5. a non-video deliverable that must not be forced into video scenes or editing stages;
6. a task that enters midway, skips an irrelevant stage, or revises an earlier artifact without restarting the whole workflow;
7. multiple references with shared, unique, and conflicting techniques, without copying their subject or turning one example into a universal rule;
8. an underspecified brief where the system makes safe, useful assumptions and asks only for genuinely blocking information.

For each supported case, verify the actual end-to-end behavior: the system selects an appropriate workflow, does not demand irrelevant artifacts, preserves relevant context, produces the correct deliverable shape, and exposes meaningful limitations. Record unimplemented cases as gaps; do not mark the product adaptive based on documentation alone.

## Agent behavior

1. Read the active Workspace DNA and Project brief before creative work.
2. Treat DNA as context and preference, not immutable policy. Resolve conflicts in favor of explicit current user instructions; ask only when a genuine ambiguity blocks the task.
3. Research is available at any stage. A creative style or niche must never suppress source discovery or fact-checking.
4. Extract transferable techniques from references (structure, pacing, visual grammar, hooks, transitions), not merely copy their subject or wording.
5. Suggest relevant formats and production steps based on the requested output. Do not force video scenes for an article, captions for a podcast, or platform packaging when not requested.
6. Explain assumptions and offer alternatives where useful. Do not invent niche, style, audience, platform, or story formula when the user has not specified them.
7. Preserve user overrides and record provenance for generated/edited deliverables.

## Current implementation boundary

Implemented in source:
- Workspace DNA is stored as a per-Workspace JSON object without a fixed field schema.
- Concept records now preserve arbitrary JSON creative fields under `custom_fields`; known common fields remain convenient shortcuts.
- Content types now accept custom slug labels; the exported `CONTENT_TYPES` collection is a starter vocabulary, not a closed validator.
- Content records can carry platform variants, linked media assets, and publication tracking metadata.

Not implemented or not verified:
- A native DNA editor and schema/version migration UX.
- DNA inheritance/override resolution between Workspace, Project, and individual deliverables.
- Complete stage-aware agent context assembly that injects DNA, brief, evidence, and deliverable state consistently across every stage.
- User-defined workflow templates, stage skipping/reordering, and repeatable branches.
- A fully integrated general deliverable/asset graph across every supported content type with complete revision lineage.
- Per-format technical specifications and validation profiles.
- Full automated multimodal reference analysis and end-to-end research orchestration across all supported source types; current source has partial text/media preparation, evidence, and scoped save paths.
- A complete integrated editing/rendering system. Bounded image/video render operations exist, but a non-destructive revisioned editor, multi-track timeline, full composition/audio editing, preview/render parity, and output-specific QC remain open.
- Platform/account connection, upload, scheduling, and analytics integrations.
- Test definitions and historical runs exist for selected extensibility and domain behavior; do not infer current-head verification. See STATUS.md for exact revision-bound evidence.

## Change policy

Do not turn the examples in this document into mandatory fields. Add a new fixed field only when it provides stable cross-format value; otherwise preserve user-defined data in extensible fields. Never silently discard unknown creative metadata during read/update/migration.
