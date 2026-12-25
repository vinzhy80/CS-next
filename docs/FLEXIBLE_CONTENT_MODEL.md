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
