# CS-next — Product and Architecture Decisions

**Status:** Initial baseline plus confirmed runtime decision. Revise only when implementation evidence or an explicit product decision warrants it.

## Product

1. CS-next is a general-purpose Content Studio, not a niche documentary tool.
2. A Workspace is the top-level creative environment. It owns DNA, its Project registry, reusable Reference/Knowledge/Media libraries, social-account identities, and a Gallery index across its Projects. Each Project owns its brief, working Research ledger, creative artifacts/plans, Jobs, deliverables, publication records, and approvals. Projects explicitly link reusable Workspace resources rather than duplicating their canonical records.
3. DNA describes identity, audience, voice, direction, visual language, and content standards. It informs creative decisions but does not globally restrict research, tools, engineering, or user overrides.
4. The production flow connects brief/idea, research, reference analysis, concept/script, scene and asset planning, production/editing, quality control, Gallery, export, and user-approved publishing. Users may enter at the appropriate step; this is not a rigid wizard.
5. Research, citations, and factual verification remain available throughout the workflow.
6. The agent is an internal capability of CS, not a separate product the user must operate. CS owns product experience, Workspace, DNA, content-domain data, and user-facing approval. The selected agent runtime owns agent execution, planning, memory, tool orchestration, and session management where its capabilities fit; CS integrates it through a replaceable adapter. Do not duplicate mature runtime capabilities merely to preserve custom architecture.

## Android product UX — owner decision (2026-12-29)

1. The existing Android UI and user journey are rejected as the product experience. Do not preserve the old screen composition, navigation model, onboarding/setup flow, forms, cards, or interaction patterns merely for visual or implementation continuity. Reassess and replace the presentation layer as a coherent product, not a cosmetic restyle.
2. CS must feel like a usable creative workspace, not a technical configuration console. The user should be able to enter the app and begin a meaningful creative task immediately, without first understanding providers, runtime internals, agent terminology, or infrastructure setup.
3. Remove mandatory or front-loaded setup from the creative entry path. Workspace creation, DNA configuration, provider setup, and other configuration must be progressive and contextual. Ask only for information necessary for the current action; infer safe defaults and allow later refinement. Never block basic product use on optional setup.
4. The first screen must answer three questions clearly: where the user is, what they can do now, and how to continue existing work. Give a direct primary action to create or resume content. Do not lead with an empty project form, setup dashboard, diagnostic controls, provider errors, or technical status.
5. Design the experience around user goals and content artifacts, not around internal modules or a rigid sequence. Let users start from an idea, brief, reference, existing asset, or desired output; reveal relevant tools and stages only when needed. Support interruption, resumption, and movement between related work without losing context.
6. Navigation must use a small, coherent information architecture with clear labels and consistent destinations. Avoid duplicate entry points, unexplained module names, redundant tabs, and screens that exist only because the backend has a separate endpoint.
7. Every screen must have a clear purpose, a useful default state, one obvious next action, and concise feedback for loading, empty, success, failure, and recovery. Errors must explain what failed in user language and provide a relevant recovery action; raw provider/runtime errors belong in diagnostics, not the primary creative UI.
8. The new UI must be designed as a complete system across Home, Workspace, Project, Studio, Research, Library, Editing, Inbox, Explore, Copilot, DNA, provider settings, and other existing product capabilities. Do not rebuild only the screenshot or one landing page while leaving the rest of the app on the rejected interaction model.
9. Native Android/Jetpack Compose remains the target. Prioritize thumb-reachable actions, readable hierarchy, restrained visual treatment, accessibility, responsive phone layouts, and low cognitive load. Do not use decorative complexity or arbitrary visual conventions as a substitute for usability.
10. Preserve and reconnect sound backend/domain capabilities. This decision rejects the old UI experience, not useful Engine, Bridge, persistence, runtime, API, or creative functionality. Replace or refactor contracts only where needed for a coherent, reliable user journey.
11. Provider configuration and agent/runtime setup must be separated from ordinary content creation. Provider/model selection must be validated against the currently discovered provider catalog before use. Missing or unavailable providers must not prevent browsing, drafting, or other tasks that do not require inference.
12. Acceptance is based on task completion and usability, not screenshot resemblance: a new user can enter and start creating without a setup gauntlet; a returning user can resume work; optional configuration can be deferred; the core journeys are understandable without technical knowledge; and failures provide actionable recovery. A visually different screen that retains the old friction is not a successful redesign.

## Workspace Knowledge semantics

1. Reference is a source object. Project Research is a working claim/evidence assessment. Workspace Knowledge is a curated finding intended for reuse across Projects. These are separate domain objects.
2. Knowledge records are Workspace-owned and may be linked to multiple Projects. Project links do not duplicate the finding.
3. Every Knowledge record stores explicit Workspace Reference IDs as source provenance. An accepted Knowledge record must have at least one source.
4. If accepted Knowledge records provenance from a Project Research item, that Research verdict must be supported or mixed, and all of its source Reference IDs must remain attached. A contradicted or insufficient-evidence Research item cannot be promoted to accepted Knowledge.
4. When Knowledge is promoted from a Project Research item, provenance records the originating Project and Research ID. Every source used by that Research item must be included in the Knowledge record.
5. Creating or accepting Knowledge is an explicit operation. Research results are never silently promoted.
6. Linked Knowledge is included in that Project's agent context. Unlinked Workspace Knowledge is not silently injected into a Project.
7. Knowledge is not a replacement for original source material or the Research ledger; agents must preserve source IDs and avoid presenting a curated claim as stronger than its evidence.
8. Accepted Knowledge is curated, candidate Knowledge is provisional, and deprecated Knowledge is excluded from active agent context by default.

## Workspace Gallery semantics

1. Gallery is a read-only index/view over canonical Project Content deliverables and Project-visible media assets.
2. Gallery does not copy files, duplicate Content records, or become a second storage system.
3. Each Gallery item retains its Workspace ID, Project ID, resource type, and canonical resource ID so the client can open the owning record.
4. Gallery may filter by Project, resource type, and text search. It must not expose full Content bodies in index responses.
5. Export packages and rendered final outputs are not implied by a Gallery entry. A listed asset is only a stored media asset; a listed Content record is only the editorial deliverable currently persisted.

## Workspace media ownership

1. Workspace owns canonical reusable media files and their metadata in the Workspace Media Library.
2. A Project uses a Workspace media asset only after an explicit Project link exists. The link does not copy the file or create a second asset record.
3. A Workspace asset may be linked to multiple Projects. Unlinking removes only that Project's link; it does not delete the Workspace asset.
4. Project-local media assets created by older code remain readable as legacy records. They are not moved or deleted automatically. Any future migration must be additive, idempotent, and preserve IDs, source metadata, and Research links.
5. Content may reference a shared Workspace asset only when it is linked to the same Project. This prevents accidental cross-Project use.
6. The Project media list includes legacy local assets plus explicitly linked Workspace assets. The Workspace media list shows the complete reusable library.
7. Bridge media imports accept only files beneath the dedicated CSNEXT_IMPORT_DIR staging root. The Debian launcher mounts an app-private staging directory at /mnt/csimport. Android Storage Access Framework/content-URI integration must copy an explicitly user-selected file into this directory; it is not implemented yet and must not be advertised as a native picker.

## Domain ownership and status semantics

1. Workspace is the canonical owner of reusable reference records. A Project stores a link to a Workspace reference, not a duplicate copy. A reference can be linked to multiple Projects in the same Workspace.
2. New Project reference creation creates a Workspace-owned record and links it to that Project. The Workspace library is independently browsable; Projects receive only the references explicitly linked to them.
3. Existing Project-local reference files remain readable as legacy records. They are not moved or deleted automatically. Any future migration must be additive, idempotent, and preserve IDs, source metadata, and Research links.
4. Research claims and assessments remain Project-scoped work products. A Reference is a source object; Research is a claim/evidence assessment. Do not merge the two.
5. A Reference status of analyzed is valid only when a non-empty persisted analysis artifact exists.
6. Project and Content statuses are user/workflow markers, not proof that an agent executed a stage or that an output passed objective QC.
7. A Publication status of published means the user recorded a published result with a timestamp and post URL or external post ID. Its verification value is user_reported. It is not platform-confirmed and does not imply that CS uploaded or scheduled anything.

## Runtime and delivery

1. Primary target is an installable Android APK.
2. Android UI is native Kotlin/Jetpack Compose.
3. The APK carries and manages a private Debian-compatible ARM64 userspace/runtime in app-controlled storage. The exact bootstrap/runtime implementation remains subject to build and device evidence.
4. Local services bind to loopback only and require authenticated requests.
5. No Vercel, public server, laptop, ADB, separately installed Termux, or local LLM is a prerequisite for the core local workflow.
6. Target practical operation around 4 GB RAM; bound background work, concurrency, and temporary storage.
7. Web/PWA may be optional tooling or a secondary surface, never the required Android runtime.

## AI and providers

1. **Selected agent platform: Cybara.** It is the primary agent runtime for CS-next. Hermes Agent and OpenClaw are not parallel implementation candidates. Do not restart broad platform comparisons unless Cybara fails a concrete acceptance test or a material new fact changes the decision.
2. Selection rationale: Cybara is an existing self-hosted agent platform (not merely an SDK), with persistent sessions, tool execution, skills, MCP, sub-agents, browser capabilities, provider routing, credential pools, and a documented Linux ARM64/Bun distribution path. Its runtime is a closer match to the intended Debian ARM64 environment than Hermes's Android/Termux package, which upstream classifies as best-effort Tier 2 and builds only on selected releases.
3. Cybara is MIT-licensed and its runtime is free to self-host. **This does not make model inference free.** Cybara does not bundle a guaranteed free model or provider quota. Provider access, model use, quotas, and terms are controlled by each provider.
4. Provider options are capability- and terms-dependent, not a fixed guaranteed-free list. The keyless Kilo Gateway path (`kilo-auto/free`) has been exercised for diagnostic provider-backed chat; Groq, Google AI, OpenRouter, and Z.AI may be configured when their current model/quota/eligibility conditions are verified. BYOK remains supported where the provider requires it. Never describe a provider/model as unlimited or guaranteed free; disclose quota, data handling, and cost before use.
5. No paid provider may be invoked without explicit user opt-in and clear cost disclosure. Never silently fall back to paid inference. A provider/model marked free must be checked against current provider terms and account eligibility before use.
6. No required local LLM inference on the phone.
7. CS owns Workspace/DNA context, content-domain data, user-facing workflow, and approval. Cybara owns agent orchestration and execution. Integrate through a narrow, replaceable adapter; do not duplicate Cybara's mature runtime capabilities.
8. The selection is an architectural decision, not a claim of runtime verification. Before product integration is considered proven, validate the Cybara Linux ARM64 sidecar in the intended embedded Debian userspace, authenticated loopback API, session persistence, provider-backed chat, tool execution, CS Workspace/DNA context injection, process lifecycle, and actual-device resource use. Until those checks run, mark runtime/device compatibility NOT VERIFIED.
9. Existing CS routing, provider, storage, and orchestration code has no privileged status. Keep, replace, or remove it based on measured quality, portability, cost, and integration effort.

## Migration

The old CS repository is evidence and a source of reusable components, not the new product's governing architecture by default. Port only components whose behavior, dependencies, ownership boundaries, and tests have been inspected. Do not copy old generated artifacts, stale instructions, secrets, or unrelated Web/Vercel assumptions.

## Android runtime packaging and target SDK

The app-private Debian/PRoot/Cybara executable strategy is coupled to Android's W^X policy. Android 10+ blocks direct execution of files in writable app home directories for apps targeting API 29+. For the current private sideloaded Android 13 target, a targetSdk 28 build is the first compatibility path to test because the legacy CS app uses it for this exact reason. This is not a general recommendation for public Play distribution. A modern-target build requires a different executable packaging/loader design. Do not change targetSdk independently of the runtime packaging architecture.

## Metadata updates must preserve unmentioned DNA fields

Workspace DNA and Project creative overrides are extensible user-owned JSON objects. Existing full-replacement operations remain available for explicit replacement and compatibility. For partial edits, use `workspace.patch_dna` or `project.patch_overrides` with JSON Merge Patch semantics: nested objects merge recursively, `null` removes a key, and arrays/scalars replace. Never reconstruct and overwrite the full object from only the fields currently visible in a partial UI form.

## Evidence snapshot semantics

1. A Research record captures a point-in-time snapshot of every cited Reference when it is created. The snapshot includes the source metadata and analysis fields used by CS, a capture timestamp, source scope, and SHA-256 content digest.
2. Editing a Reference does not rewrite existing Research evidence snapshots. A Research source snapshot is refreshed only when the user explicitly submits a new `reference_ids` list through a Research update. Passing the same IDs intentionally re-captures their current content.
3. Workspace Knowledge captures its own source Reference snapshots and, when promoted from Research, a point-in-time snapshot of the originating Research claim, assessment, verdict, limitations, source IDs, and source snapshots. Later Knowledge validation uses that pinned Research snapshot rather than a subsequently edited Research record.
4. Updating the originating Research record does not rewrite the Knowledge provenance snapshot. Knowledge source snapshots are refreshed only when `source_reference_ids` is explicitly supplied in a Knowledge update.
5. Snapshot digests detect accidental or unauthorized content mismatch; they are not digital signatures or proof that the original source publisher authored the content. Preserve original source URLs and state the limits of verification.
6. Existing Research/Knowledge records created before snapshot support may not have snapshots. They must be marked as historical evidence without a pinned snapshot, never silently backfilled from the current mutable Reference and represented as original historical content.
7. Agent context must expose valid snapshots and explicitly flag missing or invalid snapshot IDs. The current Reference record is a live library entry, not a replacement for the captured evidence.
