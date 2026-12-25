# CS-next Foundation Audit

**Audit date:** 20 December 2026  
**Scope:** Current `main` source and product decisions. This is a source-level architecture/product audit, not a runtime test.  
**Perspectives:** human user, machine/agent, and developer/device.

> **Historical snapshot notice (25 Dec 2026):** This audit records the 20 December foundation state. Its tables and statements such as “finished UI missing”, “no workflow/job system”, “no source capture”, and “no editing/rendering/export” are historical findings, not current status. Subsequent source work added product UI surfaces, Jobs/worker primitives, Research discovery/capture/evidence/review, creative artifacts and treatment, scoped Cybara/MCP integration, export foundations, and bounded image/video render operations. Those additions do not imply complete product acceptance. Use WORK_INVENTORY.md and STATUS.md for current evidence, and PRODUCT_SPECIFICATION.md for target behavior.

## Executive conclusion

The current domain modules form a substantial persistence foundation, but they do not yet form a usable Content Studio workflow. Workspace and Project are both necessary and must have distinct ownership: Workspace owns DNA, reusable Reference/Knowledge/Media libraries, social-account identities, and the Gallery index; each Project owns its brief, working Research ledger, creative artifacts/plans, Jobs, deliverables, publication records, and approvals. Projects link reusable Workspace resources instead of duplicating canonical records. Earlier audit notes below describe the state at that time; later implementation updates supersede them where explicitly stated.

The most important correction is not to add more modules indiscriminately. It is to define ownership, relationships, lifecycle, and handoffs so every concept has one job and other modules reference it rather than duplicate it.

**Current readiness:** expanded domain foundation, not a complete product workflow. Source now includes Workspace Reference/Knowledge/Media libraries and links, Workspace social-account registry, independent Concept/Script/Scene Plan artifacts with version lineage, persistent Jobs and worker-lease primitives, bounded Agent context, a read-only Gallery index, a manual publication handoff, and a scoped read-only CS MCP server. It still lacks a finished user-facing Content Studio UI, a verified Cybara execution adapter, live research/source-fetch execution, a production worker, real media editing/rendering/QC/export, Android SAF import, and remote publishing. Tests and runtime/device behavior remain unverified.

## 1. Ownership model: recommended target

Use this as the governing hierarchy:

- **Content Studio:** the application and capabilities. It is not another user-created container.
- **Workspace:** a durable creative environment / brand / channel / organization context. It owns one DNA, reusable reference and knowledge libraries, shared assets, connected account identities, and a Gallery index. It may contain many Projects.
- **Project:** one bounded content assignment, production, campaign, series episode, or other unit of work inside a Workspace. It owns the brief, goals, constraints, selected references/knowledge, concepts, scripts, production plan, task runs, project-specific assets, deliverables, and approvals.
- **DNA:** the Workspace's reusable creative identity and preferences. It informs work; it is not a brief, a research database, a task, or a production workflow.
- **Project brief:** the intent and constraints for this particular work. It may explicitly override DNA for this Project without silently changing the Workspace DNA.
- **Libraries:** reusable source/knowledge/assets owned by the Workspace. Projects attach/link selected items; they should not have to duplicate the underlying source record.
- **Project outputs:** versioned deliverables owned by the Project and surfaced in the Workspace Gallery.
- **Agent runtime:** an execution service behind CS. It is not a second Workspace/Project system and must not own the canonical content records.
- **Gallery:** a user-facing view/index of actual outputs, not a second copy of the files or a separate source of truth.

This preserves Workspace as the user's main environment and Project as a useful production boundary. It avoids the old ambiguity where Workspace and Project were treated as synonyms.

## 2. Audit of each foundational concept

| Concept | Purpose and proper responsibility | Current source state | Finding |
|---|---|---|---|
| Workspace | Top-level user-visible environment; owns DNA and shared libraries/accounts/Gallery. | `workspaces.py` stores name, description, arbitrary DNA JSON. | **Relevant and necessary.** Core identity exists. Workspace-owned Reference, Knowledge and Media libraries plus a read-only Gallery index now exist; connected accounts and the user-facing Gallery UI remain missing. |
| DNA | Reusable creative identity: direction, voice, audience, visual language, standards and preferences. | Stored as any JSON object; only size/type validation. Injected into agent context. | **Relevant, but under-modelled.** No editor, schema guidance, versioning, precedence resolver, or validation of conflicting fields. It must not become a second brief or a rigid global prohibition. |
| Project | One bounded piece/campaign/production unit inside a Workspace. | Stores title, brief, status and timestamps. Child data is physically nested beneath it. | **Relevant.** Project owns the brief, working Research, selected links, plans and deliverables. New shared Reference/Knowledge/Media records are Workspace-owned and explicitly linked; legacy Project-local records remain readable. |
| Project status | Coarse lifecycle of the work unit. | Enum: draft, research, concept, production, review, ready, archived. | **Potentially useful.** Must describe Project progress only, not duplicate each deliverable's status. No transition rules or derived progress currently exist. |
| Reference | Source item: URL/document/video/image/audio/post plus provenance and extracted analysis. | New records are Workspace-owned and explicitly linked to Projects; legacy Project-local records remain readable. Records store title, URL, source type, creator, notes, tags, status and optional analysis JSON. | **Relevant.** Workspace ownership and Project links are now implemented. Analyzed status requires a persisted non-empty analysis object, but there is still no enforced analysis schema, source snapshot, transcript, timestamped evidence passage, or provenance capture. |
| Research / Knowledge | Evidence-backed claims, findings, uncertainty, source links and reusable knowledge. | Project-scoped claim, free-text assessment, reference IDs, verdict and limitations. A separate Workspace Knowledge Library stores curated sourced findings, optional originating Research provenance, and explicit Project links. | **Relevant and now separated.** Research remains a Project working ledger; Workspace Knowledge is a separate curated reusable finding with explicit source references. Neither is an automated research retrieval engine or evidence-extraction pipeline. |
| Concept | Candidate creative direction: angle, hook, audience, promise, format, duration, differentiator and structure. | Nested inside one Project-level Planning record. | **Relevant, but not independently managed.** Cannot compare multiple candidates, select/reject concepts, or retain a concept's own provenance and revisions. |
| Script | A textual production deliverable, linked to the selected concept and evidence. | List of labelled text sections nested inside Planning. | **Relevant, but wrong lifecycle/ownership.** Script is content and should be versioned/reviewable independently; it currently shares one update boundary with scenes and concept. |
| Scene plan | Execution breakdown of an approved script/concept into scenes, narration, visual direction, duration and linked references/research. | List nested inside Planning. | **Relevant.** Has useful source links, but no scene IDs, shot/asset requirements, dependencies, status, assigned production action, or relationship to actual rendered segments. |
| Production / Editing | Execute approved plan: acquire/create media, record/generate audio/video, edit, render, inspect, revise. | No production module or job/task execution system found. | **Missing.** Scene planning is not production. Do not label a scene plan as produced media. |
| Media Asset | A managed file plus technical metadata, provenance, checksum and relationships to work. | Project-local legacy import remains supported. New Workspace media imports store a canonical file and SHA-256 metadata once, then expose it to Projects through explicit links. | **Useful foundation.** Workspace sharing is implemented with explicit links and checksum verification. Android document-picker/content-URI import, preview/derivatives, usage graph, rights/licence metadata and media transformation remain absent. |
| Content / Deliverable | Actual authored or produced output: article, video, audio, image, caption, script, etc. | Project-scoped body, summary, type, status, tags, linked assets, platform variants and publication metadata. | **Relevant, but overloaded.** It combines artifact metadata, text body, distribution variants and publication records. No artifact version history or generated file/output location. |
| Gallery | Human-friendly view of outputs across a Workspace, filterable by Project/type/status/date. | A read-only Gallery index aggregates Project Content and Project-visible media by canonical IDs; no user-facing Gallery UI, export package, or rendered-output distinction yet. | **Partially implemented.** The index/view exists, but a human-facing Gallery UI and final export/render pipeline do not. |
| Platform variant | A tailored version of one deliverable for a platform/format. | Embedded list in Content with title/body/caption/hashtags/CTA/alt text. | **Useful.** Needs a clear parent deliverable and its own revision history; platform and format must remain extensible. |
| Connected account | A real channel/account identity and secure connection, reusable across Projects in one Workspace. | No account entity; only free-text `account_label` on publication. | **Missing.** Labels are not accounts, credentials, permissions, or connection status. |
| Publication | One delivery attempt/record for a deliverable to a specific account/platform. | Embedded metadata record with status, scheduled/published time, URL and external ID. | **Useful as tracking only.** No scheduler/uploader/API integration. Status can be manually set to published; it does not prove a post exists. |
| Agent context | Supply the correct, relevant Workspace DNA, Project brief, evidence and current instruction to the agent. | `agent_context.py` builds bounded context from Workspace + Project records, including explicitly linked Knowledge and media. It lexically ranks records against the current instruction, brief, DNA and overrides. | **Improved but incomplete.** It ranks up to 30 records per kind using lightweight token overlap, not semantic retrieval. It still has no stage-specific context policy and hard-fails when the prompt exceeds the character cap. |
| Workflow / task | Coordinate work across stages, preserve progress, retries, approvals and dependencies. | Project status plus separate record statuses; no workflow/task/job entity. | **Missing.** Current states do not orchestrate work or represent running/blocked/failed/retryable operations. |
| Conversation/session | Human-agent interaction attached to the relevant Workspace/Project and task. | No CS-owned conversation/session model or Cybara adapter in the inspected domain layer. | **Missing in CS integration.** Cybara may own runtime sessions, but CS needs stable links and user-facing history. |

## 3. Duplication and boundary conflicts

### 3.1 Workspace vs Project ownership — high priority

The product decision says Workspace owns reusable references, research/knowledge, media and outputs. Current source code places references, research, media and content underneath each Project directory. This forces duplicate copies when two Projects use the same source or asset and prevents a Workspace-wide reusable library.

**Correction:** Workspace owns canonical reusable library records. Projects store explicit links/selections to those records. Project-specific research conclusions and production outputs remain Project-owned. A source can be reused by many Projects without duplicating the source object.

### 3.2 DNA vs Project brief — distinct, not duplicates

These concepts are not redundant if precedence is explicit:
- DNA = persistent default identity/preferences for the Workspace.
- Project brief = objective and constraints for this particular job.
- Current user instruction = immediate task direction.
- Explicit Project override = temporary departure from DNA, scoped to that Project.

Recommended precedence for a particular decision: safety/platform constraints → explicit current user instruction → explicit Project override/brief → Workspace DNA defaults. Do not silently mutate DNA when a Project deviates from it. Do not let DNA suppress research or tool use.

### 3.3 Reference vs Research — distinct, currently too thin

A Reference is a source object. Research is a claim/finding and its evidence assessment. One source may support multiple claims; one claim may need multiple sources. A reference note is not a verified fact, and a verdict without traceable evidence is not a research result.

Keep these separate. Add structured source analysis and evidence passages; connect claims to source snapshots/passages rather than relying only on free-text notes and a list of IDs.

### 3.4 Concept vs Script vs Scene plan — distinct stages, currently one storage unit

- Concept answers: what story/idea and why this angle?
- Script answers: what exactly will be said/written?
- Scene plan answers: how is the approved script expressed visually/audibly, scene by scene?
- Production answers: what work was actually executed and what assets resulted?

These are not duplicates, but bundling all three in one Planning record creates a shared update boundary, no candidate concept history, and no independent script versions. Split them into linked artifacts when the workflow layer is implemented. Do not split merely to create extra navigation screens.

### 3.5 Content vs Script vs Media Asset vs Gallery

A script can be a Content deliverable of type `script`; it should not also be an untracked string inside Planning and a second independent body in Content. The selected script version should be the source artifact used by scene planning. Media Asset is a file, not the editorial deliverable. Gallery is a view/index over deliverables and selected assets, not a second file store.

### 3.6 Status duplication

Project status, Reference status, Content status and Publication status can coexist because they describe different objects. The problem is not the existence of multiple status fields; it is the absence of documented transition rules and semantics. In particular, Reference status `analyzed` currently has no required analysis object, and Publication status `published` is metadata rather than proof of a real upload.

## 4. Three-perspective audit

### Human user

**What makes sense:** Workspace as the home environment; DNA as a reusable identity; Project as a specific piece of work; references/research as evidence; concepts/scripts/scenes as stages; Gallery as the place to find outputs.

**What will confuse a normal user today:**
- The source has no product navigation or human-facing workflows. Users cannot discover these concepts through an app.
- Workspace and Project boundaries are not expressed as a simple mental model.
- “Planning” contains Concept, Script and Scenes, so users cannot tell whether they are brainstorming, writing, or preparing production.
- “Reference analyzed” has no inspectable analysis output.
- Publication records can look like publishing even though there is no upload/scheduler.
- Content body and platform variants do not explain where the actual rendered/exported file lives.
- There is no visible task progress, failure recovery, version comparison, or Gallery.

**Human acceptance requirement:** a first-time user should be able to create a Workspace, start a Project from ordinary language, ask for research, inspect sources, choose a concept, review a script/scene plan, produce and revise an output, find it in Gallery, export it, and explicitly approve any real publication—without learning technical terms.

### Machine / agent

**What is present:** Workspace DNA and Project brief can be assembled with references, research, planning, assets and content metadata. The context prompt tells the agent not to invent sources/results and to respect Workspace/Project boundaries.

**What is absent or weak:**
- No actual agent execution in the domain layer; context preparation is not agent work.
- No canonical library/link model for shared Workspace sources.
- No stage/task graph, tool registry contract, execution record, cancellation, retry or checkpoint.
- No relevance-based context selection; only first-N records by update ordering.
- No source snapshot/evidence passage model; a URL can change or disappear.
- No artifact provenance/version lineage linking claim → concept → script → scene → production task → asset → deliverable.
- No structured DNA/brief override resolution.
- No machine-verifiable production, QC, export or publish result.

**Machine acceptance requirement:** the agent must receive only the active scope and relevant evidence, plan work, call actual tools, inspect returned artifacts, persist intermediate results, recover from interruption, and report success only when the resulting artifact or external action is verified.

### Developer / device

**What is present:** standard-library Python modules, per-record JSON persistence, atomic file replacement patterns, Workspace/Project scope checks, media checksum import, an authenticated loopback Bridge.

**What is weak or absent:**
- The directory hierarchy encodes Project ownership for records that product decisions assign to Workspace.
- JSON files are manageable for a prototype but lack transactions across related records, migrations beyond schema version 1, indexes, and referential cleanup.
- Cross-record consistency is not transactional (e.g. deleting/moving sources or assets is not represented).
- No Android content-URI import adapter; engine currently accepts a filesystem path.
- No native UI or lifecycle supervisor connected to the Bridge.
- No versioned deliverable store, task/job persistence, or background execution policy.
- No production engine, renderer, export manager, or account connector.
- Automated tests are defined but recent CI execution has not been verified; do not treat source presence as passing evidence.

## 5. Concrete source-level defects / inconsistencies

1. **Custom content type inconsistency:** `create_content()` uses `_content_type()` and accepts custom slugs, but `update_content()` and `list_contents()` use `_enum(..., CONTENT_TYPES, ...)`. A custom type can be created but then cannot reliably be updated or filtered. Make all three paths use the same custom-type validator.
2. **Reference analysis is only a status:** `REFERENCE_STATUSES` includes `analyzed`, but the record has no analysis payload, extraction version, analysis timestamp, or evidence/technique breakdown. Do not present it as completed analysis.
3. **Planning is a singleton per Project:** `create_plan()` rejects a second plan. This prevents multiple concept candidates or alternative scene/script plans from being retained.
4. **Concept is embedded, not a first-class candidate:** one Project has one concept object, so there is no candidate comparison/selection/rejection lifecycle.
5. **Content custom type update/list mismatch:** see finding 1; this is a reproducible logic inconsistency visible in source, though tests have not been executed here.
6. **No version history:** updates overwrite current Project, DNA, Planning, Reference, Research, and Content records. Timestamps do not provide revision recovery or comparison.
7. **Publication status is not an external fact:** the data layer allows a publication record to carry `published` plus a timestamp/URL; no integration verifies the external post.
8. **Context assembly is not retrieval:** `agent_context.py` takes the first 30 records per kind and errors if the full prompt exceeds the character budget. It does not rank by current task relevance or let the user/agent select context.
9. **Project status is not workflow orchestration:** setting status to `production` does not start production; there is no task executor behind it.
10. **Project-scoped media import is not Android import:** `import_asset()` copies a path accessible to Python. It does not handle Android SAF/content URIs or permission lifetimes.

## 6. Recommended target flow and where each concept works

1. **Workspace setup:** user creates Workspace → sets/edits DNA → optionally adds shared references, knowledge and accounts. DNA is not required to be fully configured before starting.
2. **Start Project:** user describes the work → Project brief captures purpose, audience for this work, deliverable, constraints, deadline and success criteria. Agent reads DNA defaults and asks only for missing details that block execution.
3. **Discover and research:** Research can begin from any stage. Sources are saved once in the Workspace Reference Library; a Project links the sources it uses. Claims/findings retain their own evidence links, verdict, uncertainty and provenance.
4. **Reference analysis:** analyze selected sources for transferable structure, pacing, visual language, techniques and evidence. Keep source subject/facts separate from reusable creative techniques; analysis never silently edits DNA.
5. **Concept development:** create multiple candidate concepts; compare novelty, evidence strength, feasibility, fit to brief/DNA and anti-cliché differentiation. User or explicit policy selects a concept.
6. **Script/content drafting:** create a versioned script/content artifact linked to the chosen concept and evidence. Revisions create versions; they do not erase the approved baseline.
7. **Scene/production planning:** map approved script sections to scenes/shots/assets/audio/graphics, durations and dependencies. This is an executable plan, not proof that media exists.
8. **Production execution:** agent/runtime dispatches concrete tasks to tools/providers. Every task records inputs, selected provider/model/tool, cost class/consent, status, outputs and errors. Existing assets can be imported and linked.
9. **Editing and QC:** editing produces new asset/deliverable versions. QC records checks, failures, revisions and approval; do not equate model self-review with objective media validation.
10. **Gallery and export:** Gallery surfaces actual saved outputs across Projects. Export creates a real file/package and verifies its path, size, format and readability.
11. **Publishing:** prepare platform variants and choose a Workspace-connected account. User approves. A real connector performs upload/schedule; otherwise CS produces a manual posting package and records that no upload occurred.

Research, references and agent help remain callable throughout; the stages are navigable and repeatable, not a rigid wizard.

## 7. Priority order for correction

### P0 — settle the domain ownership before adding more CRUD
- Confirm and encode Workspace-owned shared libraries vs Project-owned work artifacts.
- Add explicit Project-to-Workspace library links for references/assets/knowledge rather than copying shared records.
- Define the precedence contract for Workspace DNA, Project brief/overrides and current instruction.
- Fix custom content type create/update/list inconsistency.
- Define status semantics and remove any state that claims work happened without an associated artifact/result.

### P1 — establish traceable creative artifacts
- Separate Concept candidates, Script versions and Scene/Production plans as linked artifacts.
- Add artifact version/provenance lineage.
- Add structured Reference Analysis and evidence passages.
- Add Workspace-level Gallery index/view.
- Add a persisted task/job model with progress, retry, cancel, approvals and recovery.

### P2 — complete actual production and delivery
- Production tool adapter and Cybara integration.
- Provider/model selection, free-tier/cost disclosure and no-paid-fallback enforcement.
- Android file picker/content-URI ingestion and managed asset import.
- Editing/render/QC pipeline and actual export package.
- Workspace connected-account model and real/manual publishing distinction.
- Human-facing Android UI and device/runtime E2E.

## 8. Do not implement these as separate duplicate concepts

- Do not create a second top-level container called “Project Workspace” or treat Workspace and Project as synonyms.
- Do not store a second DNA copy in every Project by default. Store scoped overrides only when needed.
- Do not make Reference notes, Research claims and Knowledge facts interchangeable.
- Do not store the same script independently in Planning and Content without an explicit canonical artifact/version relationship.
- Do not make Gallery a duplicate file store.
- Do not treat Publication metadata as an uploader/scheduler.
- Do not create a separate agent-facing Workspace/Project database that competes with CS's canonical records.

## 9. Evidence and limitations

This audit inspected the current repository tree and source for Workspace, Project, Reference, Research, Planning, Media Asset, Content, Agent Context, Bridge, product decisions, flexible content model, and acceptance criteria. It did not execute the Python test suite, run Android/PRoot, start Cybara, call a provider, or test a physical device. Findings about missing source-level modules are based on the inspected repository tree; runtime behavior remains unverified.

**Bottom line:** retain Workspace, DNA, Project, Reference, Research, Concept, Script, Scene Plan, Media Asset, Content and Publication as distinct concepts where their responsibilities differ. Correct their ownership and relationships. Add the missing production, task, version, Gallery, account and export capabilities only where they have a clear job. The current issue is not “too many names”; it is incomplete boundaries and missing handoffs.

## Implementation follow-up (2026-12-20)

The following source changes have been applied after the audit:

- New content type validation is consistent across create, update, and list filters. The starter vocabulary is not used as a closed allowlist.
- Agent context now states the creative precedence explicitly: safety/platform constraints, current user instruction, Project brief/override, then Workspace DNA defaults. Project overrides are scoped and do not mutate DNA. Projects now persist an optional extensible creative_overrides JSON object, and the Bridge/context expose it.
- New references created through the existing Project reference API are stored canonically in the Workspace reference library and linked to the active Project. The same Workspace reference can be linked to multiple Projects without copying its source record.
- Workspace reference library CRUD and Project link/unlink operations are exposed through the authenticated Bridge.
- Workspace media files now have a canonical library, checksum-backed file storage, explicit Project links, and Bridge operations. Project media views and Content asset validation resolve linked Workspace assets while preserving legacy Project-local assets.
- Bridge media import is restricted to the dedicated app-private staging directory; arbitrary paths outside CSNEXT_IMPORT_DIR are rejected. The Android SAF adapter that stages user-selected content URIs is still absent.
- A read-only Workspace Gallery index now aggregates Project Content and Project-visible media by canonical resource IDs. It does not duplicate records or claim that rendering/export has occurred.
- Workspace Knowledge now stores curated, source-linked findings separately from Project Research, supports explicit Project links, and is included in agent context only when linked to the active Project. Accepted Knowledge requires source references; when derived from Research, the source verdict must be supported or mixed and all originating source references must be retained.
- Legacy Project-local reference records remain readable and are not moved or deleted. They are treated as compatibility records; new records use the Workspace library.
- A Reference cannot enter analyzed status without a persisted, non-empty JSON analysis artifact.
- Publication records marked published now require a timestamp and a recorded post URL or external post ID. Their verification field is user_reported, never platform-confirmed; the system still does not upload or verify a post.

Tests were added or updated for these rules. **Execution remains NOT VERIFIED** until the repository test suite completes successfully in a real runner. The Workspace reference library migration is additive; existing Project-local records are not automatically migrated.


## Implementation follow-up — persistent workflow jobs (2026-12-20)

- Added a Project-scoped Job record as the durable execution ledger. It is distinct from Project status: a Project can contain many jobs, and a job can be retried or await approval without rewriting the Project lifecycle.
- Job states: queued → running → succeeded/failed/cancelled, with running → waiting_approval → queued for a human-approved continuation. Failed jobs may be re-queued within a three-attempt limit.
- Job records preserve structured input, checkpoint, result/error, attempt count, creator, and lifecycle timestamps. They are stored under the owning Project and written atomically.
- Authenticated Bridge exposes create/list/get/transition operations. No agent execution is triggered by creating or transitioning a Job.
- Remaining engineering risks before production use: concurrent worker claiming is not serialized with a lease/compare-and-swap; process-crash recovery and stale-running reconciliation are not implemented; cancellation is a persisted state only and does not signal a running process; no Cybara adapter or human-facing job UI exists.
- Tests have been authored for persistence, lifecycle, retries, isolation, invalid input, and Bridge dispatch, but **execution is NOT VERIFIED**.


## Implementation follow-up — Planning revision history (2026-12-20)

- Added a stable ID and revision counter to the Project's combined Planning record.
- Every Planning update snapshots the prior Concept, Script, and Scene Plan before applying the change. A maximum of 50 prior snapshots is retained to cap storage growth.
- Added read-only revision listing and retrieval plus restore-as-new-revision. A restore does not rewind the revision counter or erase later work.
- Exposed all revision operations through the authenticated Bridge and added unit/integration test definitions.
- This reduces accidental loss of creative work. Independent creative artifacts and canonical Script-to-Content version links have since been added as described below. The legacy Planning aggregate remains for compatibility and is not automatically migrated into those artifacts.
- Test execution remains **NOT VERIFIED**. No GitHub Actions workflow was triggered.


## Implementation follow-up — independent creative artifacts and canonical Script lineage (2026-12-20)

- Added separate Project-owned artifact records for Concept, Script, and Scene Plan. Each record has a stable UUID, type-specific lifecycle, version counter, and retained snapshots.
- Multiple Concept candidates can coexist. Only one can be marked selected at a time under the current sequential check; concurrent selection requests are not protected by a transactional lock.
- Script artifacts may link to a Concept. Scene Plans require a Script link; their Concept link is inherited from or checked against the Script's Concept link.
- Artifact versions can be listed, inspected, and restored as a new version. Retention keeps the newest 50 snapshots plus Script versions pinned by Content deliverables.
- Content may reference a Script artifact and exact version. When linked, Content must be type `script` and keep `body` empty; the Script artifact remains the single canonical script source rather than copying its text into Content.
- Agent context includes the independent artifacts and exact Script version links. Bridge exposes the corresponding artifact lifecycle and version operations.
- Existing combined Planning records and APIs remain readable for compatibility. There is no automatic migration; an explicit, opt-in migration now converts the current legacy Planning snapshot to independent Concept/Script/Scene artifacts while preserving the source record. It does not migrate historical Planning revisions.
- Tests have been authored for domain, Bridge, Content lineage, retention, and agent-context behavior. **Execution remains NOT VERIFIED**; no GitHub Actions workflow was run.
- This does not implement UI selection/review, background execution, production tools, media editing, export, publication upload, or Android runtime integration.


### Lineage hardening — exact Script versions

Scene Plans now pin an exact Script artifact version. The Scene Plan's Concept relationship is checked against that version, rather than against the Script's mutable latest state. Script version retention preserves any version pinned by a Scene Plan or Content deliverable, even when it falls outside the newest 50 revisions. This avoids a subtle lineage failure where an old Scene Plan or deliverable could point to a pruned Script version. Test definitions cover this behavior; execution remains **NOT VERIFIED**.

## Cross-domain integration audit — 2026-12-20

- Workspace Reference Library and legacy Project-local references are separate storage models. Project-linked Workspace references are now included in Agent context and the Project reference-list response; legacy Project-local references remain supported.
- Research can cite a Workspace reference only when that reference is linked to the active Project. This closes the former gap where a shared source could be linked to a Project but rejected by the Research evidence validator.
- Workspace media linked to a Project is now valid in Content deliverables, not merely visible in the Project media listing. The unlink guard protects any asset ID referenced by Content.
- Agent context merges Project-local and linked Workspace media/references without duplicate IDs and labels Workspace-owned items with their source scope.
- Independent artifacts are canonical for Agent context once present. The legacy Planning aggregate is not injected alongside them, preventing stale duplicate instructions. Legacy Planning remains the fallback only for Projects that have no artifact records.
- Rejected and archived artifacts are excluded from the active Agent context. Workspace Knowledge remains curated and source-bound; its accepted status requires canonical Workspace reference sources and, when provenance is supplied, supported or mixed Research.
- Verification boundary: tests were authored/updated but not executed. No runtime, APK, worker, provider/model execution, media rendering, export, or remote publishing is verified.

### Agent context lineage and evidence closure

- Bounded context selection prioritizes source references cited by selected Research and linked Workspace Knowledge. Missing source IDs are exposed explicitly if the reference limit prevents inclusion.
- Selected Scene Plans include the exact pinned Script snapshot, not only the Script's latest mutable data. Required parent Concept/Script records are included as lineage dependencies.
- Rejected/archived artifacts and children whose required parents are rejected, archived, or missing are excluded from active Agent context; persisted records are not deleted.
