> **Two-pass execution map:** Follow [ACTIVE_BATCH.md](ACTIVE_BATCH.md) as the single execution plan. Pass 1 completes and commits all product implementation and integration work. Pass 2 runs final software acceptance checks, then performs one product debug APK build from the exact frozen Pass 1 commit. A third pass means FAILED. This note defines the execution sequence; it does not claim either pass has been completed.

# CS-next Work Inventory

**Snapshot:** 2026-12-26 · **Canonical branch:** `main` · **Latest MCP timeline slice:** `423678335b45a28b46d6f59f13aea88151fa7977` · **Documentation reconciliation:** completed in the current main history
**Purpose:** one deduplicated list of remaining work from current code to a usable product. Each work item is counted once. `STATUS.md`, `READINESS_ASSESSMENT.md`, and `SESSION_STATE.md` are evidence records; dated notes appended below are historical unless reflected in the current summary tables. The canonical product requirements remain in `PRODUCT_SPECIFICATION.md`.

**Branch reconciliation (2026-12-25):** The source paths in the divergent `feat/video-speed-render` branch were compared with `main`. The Engine, Bridge, account-performance, render, agent-context, Android LibraryActivity, and account/media test implementation files are identical. The only functional source/test difference found is `LibraryScreenRobolectricTest.kt`: `main` contains the corrected video-crop mock/assertions; the feature branch retains the stale image-crop expectation. The feature branch is 92 commits ahead / 2 behind in Git history, but this audit found no additional unintegrated product implementation in the compared paths. Do not merge it blindly; treat it as stale pending owner-directed cleanup.

## Already done — do not count again

- Python domain engine: Workspace/DNA, Project, Workspace reference/media/Knowledge libraries, Project links, Gallery index, Content, Publication records, Jobs/worker, Planning/Artifacts, Research (discovery, capture, evidence, review, assessment), Runtime settings, and a revisioned non-destructive Editing Project model.
- Authenticated loopback Bridge with allowlisted actions, media/export download, capability list.
- Text export: approved Content → `content.md` + `manifest.json`, checksum QC (`export.create`, `export.verify`).
- Manual publication handoff (`publication.prepare`) with clipboard copy in Studio.
- Android Studio: Workspace/Project selection, Bridge start/health, provider + MCP configuration, media picker + staging, approved Content selection, export Open/Share.
- Runtime proof on Xiaomi device (`.agent4`): Debian ARM64/PRoot, Cybara gateway, provider chat, CS MCP tool call — in the diagnostic package only.

## Remaining work

### A. Android product app — implemented in source (2026-12-24), device verification pending

| # | Item | State in code |
|---|---|---|
| A1 | Gallery screen | `LibraryActivity` loads `gallery.list` with search and type filter. |
| A2 | Jobs screen | `LibraryActivity` lists `job.list` and opens `job.get` detail. |
| A3 | Media library screen | `LibraryActivity` lists `media.list` and `workspace_media.list`, links and unlinks Project media. |
| A4 | Content creation and approval UI | Studio has a Content section: `content.create` draft, list, `content.update` to `in_review` and `approved`. |
| A5 | Agent chat in product UI | Studio sends a message to the registered Cybara agent via `/api/agents` and `/api/chat` (loopback, gateway key) and shows the reply. |
| A6 | Runtime provisioning in the product app | `RuntimeSetup.provision` (shared with the diagnostic screen) runs Debian/PRoot + engine + Cybara from `ProductShellActivity`. |
| A7 | Product app package | `-PproductBuild=true` sets `app.csnext` package, product label, version 0.3.0 and the ProductShell launcher; diagnostic launcher is disabled. Workflow builds a product APK artifact. |
| A8 | Media render UI in the product app | `LibraryActivity` Media Project has a Render control for supported image/video assets. It submits `render.create`, then `render.verify`, shows technical QC (size/dimensions/duration/checksum), and reloads the Project media list with the derivative asset. The exposed operation set is bounded; this is not a timeline editor. |

### B. Media production and export — implemented in source (2026-12-24), device verification pending

### B5 — Deeper editing system (2026-12-25)

**Product requirement:** Editing is broader than the currently exposed image scale/crop and video trim/speed/crop operations. The approved target is a non-destructive, revisioned editing workflow with suitable surfaces for different deliverable types, and a multi-track timeline for time-based work. See `PRODUCT_SPECIFICATION.md` §11 and `PRODUCT_ACCEPTANCE.md` §5.

**Existing source evidence (verified by source inspection on 2026-12-25):**
- `engine/editing.py` implements Project-scoped Edit Projects with durable JSON persistence, multiple typed tracks, clips with source ranges and properties, keyframes, transition metadata, bounded revision history, revision lookup/restore, and archive state.
- `engine/bridge.py` imports and dispatches the complete Editing Project lifecycle: create/list/get/update/archive and list/get/restore revisions.
- `engine/cs_mcp_server.py` now exposes six additional allowlisted Editing Project tools: create, list, get, update, list revisions, and restore revision. Every call is bound to the server's explicit Workspace/Project allowlist. The Cybara agent prompt now distinguishes saving an edit sequence from rendering real media; the MCP contract expects all 24 tools.
- The model is non-destructive at the project-data level: edits update the Edit Project record and retain revision snapshots; source Media Assets remain separately stored.
- Focused Python tests cover Edit Project persistence/validation/Bridge lifecycle and the new scoped MCP lifecycle, including out-of-scope Project rejection. Core workflow #962 passed 479 tests and Cybara smoke-harness shell syntax on commit `ccca70e`, including Editing Project persistence/validation/Bridge tests and scoped MCP lifecycle/scope tests. Android workflow #302 compiled the Kotlin app and test sources, then failed one of six Robolectric tests: `galleryJobsMediaAndRenderControlsWorkAgainstTheBridgeContract` timed out in `waitForText` (`LibraryScreenRobolectricTest.kt:231`). The new editing create/append/history/restore scenario was not the reported failing test. The test report was not uploaded in that old workflow; the revised workflow now uploads reports on failure. Android workflow #317 is currently rerunning the screen suite with the corrected test-before-build ordering; its result is pending.
- Android `LibraryActivity` now has an initial Editing Project surface (commits `fa089552`, `07e91791`): select a linked video/image/audio asset, create a revisioned Edit Project, append a selected asset as the next clip on its compatible track, list saved projects, inspect revision snapshots, and restore a selected revision. Clips append sequentially; there is still no drag/reorder/split/ripple-trim timeline, visual preview, or timeline renderer.
- `engine/render.py` exposes image_scale, image_crop, video_trim, video_speed, and video_crop. Render records verify selected technical properties and checksums; this is not equivalent to consuming an Edit Project timeline or full creative QC.

### B5 — Bounded timeline sequence render (2026-12-26)

### B5 — Timeline audio mix (2026-12-26)

- `render.timeline` now mixes audio: video clips with an audio stream and clips on enabled, unmuted `audio` tracks are trimmed by `source_in_ms`/`duration_ms`, delayed to `start_ms`, resampled to 48 kHz stereo, summed with `amix=normalize=0`, padded/trimmed to the timeline duration, and encoded as AAC 128 kbps. A muted visual track suppresses its clip audio; muted/disabled audio tracks are skipped. Audio clips are validated against the timeline duration and their asset duration/`source_out_ms`.
- QC reports `has_audio`, `audio_expected`, `audio_source_count`, and `audio_codec`; QC fails when audio is expected but no audio stream is found. The render record stores `audio_included` and `audio_sources` (kind, track, clip, asset, timing). `render.timeline.verify` returns the same audio fields. Capability `timeline_audio_mix` added; `integrated_timeline_preview_and_render` remains not implemented (no preview, no visual compositing).
- Android LibraryActivity shows the audio state in the render status (codec + source count, or "tanpa audio").
- Still missing: ducking, loudness targets/normalisation, per-track pan, keyframed audio, and audio-only/non-video audio deliverables. Clip gain/fades and output peak/clipping QC are implemented in the later B5 section below.

### B5 — Timeline clip and track operations (2026-12-26)

- `engine/editing.py` adds revisioned operations that commit a new revision: `split_edit_clip` (split at offset from clip start; preserves source ranges, drops the split-boundary transition, redistributes keyframes), `trim_edit_clip` (new duration and/or source-in, optional ripple that pulls later clips left), `move_edit_clip` (reorder within a track or move to a compatible track; target track is laid out sequentially, source track gap is closed), `remove_edit_clip` (optional ripple), `add_edit_track` (empty typed track), and `update_edit_track` (name, enabled, muted, locked). Locked tracks reject clip edits; archived projects reject edits; clip/track type compatibility is enforced; split cannot occur at or past the clip end.
- `engine/bridge.py`: allowlisted actions `editing.clip.split`, `editing.clip.trim`, `editing.clip.move`, `editing.clip.remove`, `editing.track.add`, `editing.track.update`; capabilities `timeline_clip_operations` and `timeline_track_management`.
- Android `LibraryActivity`: each Edit Project has "Kelola timeline" which loads and shows tracks and clips. Tracks have Mute/Unmute, Lock/Unlock, and "Pindah ke sini" when a compatible clip is selected; clips have select, Mundur/Maju (reorder by one position), Split (input seconds from clip start), Potong clip (input new duration, ripple), and Hapus clip; new empty tracks can be added by type (video/audio/image/graphics).
- Tests: `tests/test_editing.py` extended (split/trim/remove contiguity, reorder and cross-track move, track flags/locked/archived, Bridge actions and capabilities); `LibraryScreenRobolectricTest` adds `editingTimelineManagesClipsAndTracksThroughTheBridgeContract` against fake Bridge handlers.
- Still missing: snapping, playhead, drag gesture, linked audio behavior, interactive undo/redo beyond revision restore, and device verification. Scoped MCP tools for clip/track operations and clip gain/fade updates are now implemented; see the 26 December MCP section.

### B5 — Timeline audio gain, fade, and peak QC (2026-12-26)

- `engine/editing.py`: clips of type `video` or `audio` accept validated audio properties in `properties` (`gain_db` -60..24, `fade_in_ms`/`fade_out_ms` 0..clip duration, total fade <= duration); audio properties on image/text/graphic clips are rejected. New revisioned `update_edit_clip` sets title, notes, gain, and fades. `split_edit_clip` moves fade-in to the second clip and fade-out to the first; `split_edit_clip` and `trim_edit_clip` clamp fades that exceed the new duration.
- `engine/render.py`: timeline audio chains apply `volume=<gain>dB`, `afade=t=in`, and `afade=t=out` per clip; invalid stored audio parameters fail the render. QC measures output audio with FFmpeg `volumedetect` and reports `audio_mean_dbfs`, `audio_peak_dbfs`, and `audio_clipping`; QC fails when peak is above -0.1 dBFS (clipping) or when levels cannot be measured. `audio_sources` records gain/fade per source; `render.timeline.verify` returns the new QC fields.
- `engine/bridge.py`: allowlisted action `editing.clip.update`; capability `timeline_audio_gain_fade_qc`.
- Android `LibraryActivity`: selecting a video/audio clip loads its gain/fade values; fields for gain (dB), fade-in (s), fade-out (s) and a "Simpan audio clip" button call `editing.clip.update`; timeline render status shows the measured peak in dBFS.
- Tests: `tests/test_editing.py` (audio property validation, split/trim fade handover and clamping, locked/archived, Bridge); `tests/test_timeline_render.py` (filter graph with volume/afade, recorded sources, peak QC fields, clipping failure, unmeasurable-level failure, plus the existing real-FFmpeg render); `LibraryScreenRobolectricTest` timeline scenario now updates clip audio and checks the peak text.
- Not included: ducking, loudness targets, track-level gain/pan, keyframed audio, audio-only deliverables, preview, transitions/keyframes, multi-track visual compositing, device run.

### C. Device and extension verification

### D. Release acceptance

### E. Documentation bookkeeping

**Markdown review map (23 files):**

| File | Role after reconciliation |
|---|---|
| `AGENTS.md` | Contributor entry point; points to active product/execution/evidence authorities |
| `BUILD_HANDOFF.md` | Android diagnostic/runtime technical handoff; distinguishes diagnostic and product APK paths |
| `README.md` | Repository orientation and current status links |
| `docs/AGENT_PLATFORM_EVALUATION.md` | Historical platform comparison; Cybara remains selected, diagnostic proof supersedes old pending state |
| `docs/AI_DEVELOPER_DELIVERY_PLAN.md` | Historical task allocation; no active Stage A or agent-ownership gate |
| `docs/ANDROID_RUNTIME_SPIKE.md` | Historical technical spike with .agent4 diagnostic-device evidence added |
| `docs/CODEX_RESEARCH_TRANSPORT_TASK.md` | Superseded task handoff; do not execute verbatim |
| `docs/CYBARA_FEATURE_SELECTION.md` | Selected Cybara feature scope |
| `docs/CYBARA_INTEGRATION.md` | Current MCP/integration contract with diagnostic-vs-product evidence boundaries |
| `docs/DECISIONS.md` | Approved domain, runtime, provider, and architecture decisions |
| `docs/EXECUTION_CONTROL.md` | Active execution guidance and priorities |
| `docs/FLEXIBLE_CONTENT_MODEL.md` | Cross-format flexibility and corrected implementation boundary |
| `docs/FOUNDATION_AUDIT.md` | Historical foundation audit; not a current implementation ledger |
| `docs/MIGRATION_MAP.md` | Legacy-component disposition; no blanket legacy migration |
| `docs/PRODUCT_ACCEPTANCE.md` | Observable human, system, device, editing, and end-to-end acceptance |
| `docs/PRODUCT_GOAL.md` | Overall product outcome |
| `docs/PRODUCT_SPECIFICATION.md` | Canonical product-wide behavior, including adaptive editing |
| `docs/READINESS_ASSESSMENT.md` | Release readiness and revision-bound evidence |
| `docs/RESEARCH_PIPELINE_AUDIT.md` | Historical Research audit; later implementation is documented elsewhere |
| `docs/SESSION_STATE.md` | Current session summary followed by an explicitly historical chronological log |
| `docs/STAGE0_AUDIT.md` | Historical Stage 0 audit; no active APK gate |
| `docs/STATUS.md` | Current evidence and verification boundary |
| `docs/WORK_INVENTORY.md` | Deduplicated remaining work and document map |

### F. Multimodal URL & Reference Intelligence

### Multimodal payload delivery correctness (2026-12-25)

The MCP inspection manifest now reports per-modality payload delivery (expected_assets, delivered_assets, omitted assets and reasons) separately from extraction coverage. Empty payloads, unsupported image/audio MIME types, oversized assets, missing/corrupt asset files, missing expected video frames, missing video audio-coverage state, and extracted audio with no asset are explicit omissions. One missing asset no longer aborts delivery of the remaining valid image/audio evidence. cs.save_reference_media_analysis records this report and fails closed to partial_by_agent / semantic_analysis_state=partial unless overall payload delivery is explicitly complete. Legitimate missing modalities such as no_audio_stream remain not_applicable. Regression tests cover omitted visual/audio payloads and partial persistence. This is still a transport/delivery guarantee, not proof that a model semantically perceived the supplied media; live multimodal provider execution remains a separate acceptance gate.

## Counting rule

### 2026-12-25 — Enforce original-media locators on semantic observations

The MCP save validator now rejects visual, audio, and audiovisual timeline claims that have descriptive observation/detail/event/interpretation text but no original-media locator (timestamp/time range, frame/image, asset, or source locator). Interpretation/claim records must also include supporting evidence. This is a structural provenance guard; it cannot establish whether the model's claim is true. Regression tests cover missing visual locators, missing audio locators, acceptance of a frame locator, and existing stale-token flows. Commits: `b14a4cf7` (validator), `c2bfbbc9` (tests). Core #724 exposed two outdated test fixtures; corrected fixture commit `c2bfbbc9` passed all 444 tests and Cybara shell syntax in Core #725. That Android workflow status is historical; consult the latest named workflow evidence before making a current build claim.

### Current-state corrections (2026-12-25)

### 2026-12-25 — Latest verification

### 25 December — strict media evidence locator verification

Core #748 passed after adding numeric/timecode bounds and tests for malformed, negative, huge-integer, >600-second, empty-ID, missing visual/audio locator, and missing interpretation-evidence cases. The live Cybara acceptance script uses the same jq filter and runs offline fixtures in Core CI. Android product workflow #139 is in progress after diagnostic APK assembly; final current-source APK artifact remains pending.

### Current product test APK artifact

### Current-source product APK — 25 December

### B1a Android test correction — 2026-12-25

### G. Account performance intelligence — initial data foundation

The account-performance loop is still partial. Snapshot capture, Project/Content/variant attribution, comparisons, trends, and descriptive cohort analysis exist in source. Inputs are explicit manual/platform-export records only; retention normalization, evidence-ranked recommendations, and automatic platform sync are not implemented.

### G2 — deterministic performance comparison (2026-12-25)

### G2 expansion — multi-period trend summary (2026-12-25)

- Added `analyze_account_performance_trend` and Bridge action `workspace_account.performance.trend`.
- Trend summaries use 3–24 recent snapshots. A direction is emitted only when the metric exists in every observation and periods have equal lengths with no overlap. Otherwise the result marks incomplete coverage, unequal periods, or overlapping periods; no trend direction is guessed.
- Relevant agent context includes a bounded trend summary when at least three snapshots exist. The comparison and trend outputs remain descriptive, not predictive or causal.
- Regression tests cover upward trend, incomplete metric coverage, unequal period lengths, minimum observation bounds, Bridge exposure, and agent context. CI is pending on the latest test-correction commit.
- G2 now includes content/format cohort analysis. Robust retention normalization and evidence-ranked recommendations remain open. G3 Android performance workspace and G4 authorized platform connectors remain open.

### G3 initial Android performance workspace (2026-12-25)

### CI evidence update — G2 green, G3 screen verification pending (2026-12-25)

### Final verification checkpoint — 2026-12-25

- Core CI #51695597398 passed **465 tests** on `573b6cc2`, covering the current G1/G2 engine, Bridge, and agent-context changes.
- Android workflow #51695754924 on `573b6cc2`: diagnostic APK assembly **PASS**; Robolectric **FAIL** in `galleryJobsMediaAndRenderControlsWorkAgainstTheBridgeContract` (one `waitForText` timeout; Gradle summary omits the awaited label); product APK steps were skipped. The Core workflow #51695597398 passed 465 tests. The failure is isolated to this screen test and does not invalidate the already-passing Core performance engine tests.
- Current source head should be rechecked before additional edits. PR #2 remains draft/open; no merge has been performed.

### 2026-12-25 — B1b bounded crop/framing engine

### B1b — Crop/framing implementation update (2026-12-25)

### H. Adaptive Creative Treatment — implementation checkpoint (2026-12-25)

| # | Item | State |
|---|---|---|
| H1 | Project-scoped adaptive treatment preparation, validation, and persistence | **Implemented in source; NOT TESTED by explicit instruction.** Added `engine/creative_intelligence.py`: prepares a model-facing creative-director prompt from Workspace DNA, Project brief, references with explicit modality coverage, research evidence, available assets, and constraints; requires independent human-visibility, delivery, information-delivery, audio-bed, and visual-language axes; validates structured treatments and scene/beat timing; saves the treatment inside a versioned Project Concept artifact without auto-approval or Core DNA mutation. Authenticated Bridge exposes `creative.treatment.prepare/validate/save`; scoped MCP exposes `cs.prepare_creative_treatment` and `cs.save_creative_treatment`. Cybara registration prompt now directs the agent through prepare → reason → save. MCP contract scripts and integration/specification docs were updated for the expanded catalog. This is a usable orchestration and persistence foundation, not proof of model reasoning quality or end-to-end content production. |

**Still open after H1–H4:** scene-level asset discovery/acquisition and rights verification; multimodal music/dialogue/visual timing; actual multi-clip composition, overlays, captions, transitions, audio mixing, render QC against creative intent; adaptive content-type-specific final QC; creative learning from approved outputs and performance. multimodal music/dialogue/visual timing; actual multi-clip composition, overlays, captions, transitions, audio mixing, render QC against creative intent; adaptive content-type-specific final QC; creative learning from approved outputs and performance. No tests, builds, or device checks were run for H1.

### H2 — Evidence-linked creative pattern learning

**Implemented in source; NOT TESTED by explicit instruction.** Added cross-reference synthesis prompt preparation that separates shared patterns, unique techniques, incompatibilities, and synthesis opportunities. Added saving of atomic transferable techniques as Workspace Knowledge candidates, each retaining source Reference IDs, evidence locators, confidence, use conditions, adaptation rules, and anti-patterns. Candidate knowledge is not auto-accepted and does not mutate Creative DNA. Exposed Bridge actions `creative.patterns.prepare/save` and scoped MCP tools `cs.prepare_creative_pattern_synthesis` / `cs.save_creative_patterns`; updated the Cybara agent workflow and MCP catalog expectations to 17 tools. This is a source-backed learning/persistence path, not proof of model analysis accuracy.

### H3 — Script and Scene Plan persistence

**Implemented in source; NOT TESTED by explicit instruction.** Added the scoped MCP tool `cs.save_creative_artifact` for creating Project Script and Scene Plan artifacts. Existing artifact validation enforces Project ownership and requires Scene Plans to pin the exact Script ID/version. Agent guidance maps generated dialogue/text into Script segments and visual/audio beats into Scene Plan fields only when applicable. This creates structured planning records but does not itself generate, render, or assemble media assets.

### H4 — Scene-level asset and media requirement links

**Implemented in source; NOT TESTED by explicit instruction.** Extended Scene Plan validation to carry Project-linked `asset_ids`, typed `media_requirements` (video/image/audio/graphic/animation/text/other), visual/audio criteria, intended use, rights constraints, search query, audio direction, editing direction, and transitions. Every attached asset ID is resolved against the active Project or its linked Workspace Media Library. Adaptive treatment scene schema now carries asset IDs and media requirements; agent guidance maps them into Scene Plans. This makes scene plans production-addressable but does not implement multi-provider discovery, acquisition, license verification, or timeline editing.

## 2026-12-25 — Scene media readiness workflow

### Sudah
- Added `build_scene_media_manifest` in `engine/creative_intelligence.py`.
- A saved Concept treatment can now be resolved into per-scene media requirements, candidate Project-visible assets, search queries, visual/audio criteria, intended use, and rights constraints.
- Candidate matching is conservative: explicit scene IDs are distinguished from metadata suggestions; no asset is auto-assigned.
- Requirements without a candidate are marked `asset_needed`; candidates without an explicit rights clearance remain `rights_review_required`.
- Exposed the manifest through authenticated Bridge action `creative.media_manifest` and scoped MCP tool `cs.build_scene_media_manifest`.
- Updated agent context instructions to call the manifest after saving a Concept, search Openverse only for supported image/audio candidates, preserve license/attribution metadata, and report unsupported video acquisition as a dependency.
- Commits: `04a2e2c`, `ff37dc1`, `d2e1ca1`, `ec2b523`.

### Belum
- No dedicated UI for reviewing the scene media manifest in Android Studio.
- No rights-review/approval workflow to turn candidate metadata into an explicitly cleared asset.
- No automated import/download of discovery candidates; source access, license checks, attribution and user approval remain manual.
- No video-footage discovery adapter is currently exposed by the Openverse search path.
- No end-to-end production timeline, compositing, caption/overlay, transition, audio mixing or export orchestration is completed by this slice.
- No tests, builds or device checks were run for this change, per instruction.

### B5 — Scoped MCP timeline editing operations (2026-12-26)

### B5 — Part 1: timeline visual compositing, text overlays, and MCP timeline render (2026-12-26)

## 2026-12-26 — Scene Plan → Edit Project build, audio-only render, Android output

### Sudah
- `editing.project.from_scene_plan` builds a new multi-clip Edit Project from the latest Scene Plan (visual clip per scene, optional audio clip, contiguous timeline), returns a `scene_plan` media manifest and a compact `build` summary, and records the build in `builds.json` (`editing.project.builds.list`).
- Scene Plan `media_requirements[].asset_assignment` is validated and stored (`engine/planning.py`).
- Audio-only timeline render (`deliverable_type: "audio"`, Bridge `output_kind: "audio"`) produces AAC `.m4a` without a video stream, with QC over the actual output and no video dimensions.
- Android Library Editing Project: "Build dari Scene Plan", manifest/build summary, "Riwayat build", audio-only QC view, and "Putar hasil render" (download + open via FileProvider).
- Commits: see the batch commit on `main` that adds these files.

## 2026-12-27 — Part 3: adaptive creative workflow snapshot connects research, stages, and agent jobs

### Sudah
- `engine/creative_intelligence.py` `get_creative_workflow` keeps the existing fields and adds: `research` (per-claim summary with evidence excerpts, verdict, review state/decision, and totals for items, evidence, accepted review, stale, pending review), `content` (content type/format from the saved treatment or concept, planned duration, scene count), `workflow` (ordered stages for Workspace DNA, Project brief, research, treatment, Concept, Script, Scene Plan with `complete`/`in_review`/`missing` status, `next_step`, and explicit `blockers`), and `jobs` (total count and recent agent jobs).
- `engine/cs_mcp_server.py` `cs.get_creative_workflow` returns the extended snapshot; only the tool description changed, the scoped-tool count is unchanged.
- Android `StudioActivity` "Muat Creative Workflow" now shows Project brief, Workspace DNA presence, content type/format, research review counts, per-stage statuses, next step, blockers, and recent agent jobs, while keeping the existing approve/transition buttons for Concept, Script, and Scene Plan.

## 2026-12-27 — Part 3: agent step execution from the adaptive workflow

### Sudah
- `engine/creative_intelligence.py` `build_creative_workflow_step_prompt` turns the workflow `next_step` into a bounded model prompt for the `treatment`, `script`, and `scene_plan` stages. It reuses the existing treatment prompt, maps linked references to the allowed reference-packet shape, includes evidence excerpts and script lineage, and returns `requires_user: true` with no prompt for Workspace DNA, Project brief, research review, and production.
- `engine/bridge.py` exposes `creative.workflow.prepare_step` (domain operation list and dispatch).
- Android `StudioActivity` adds "Jalankan langkah berikutnya": it asks the Bridge for the next step, sends the prompt to the Cybara agent, parses the JSON reply, validates and saves a treatment (`creative.treatment.validate` then `creative.treatment.save`), or creates a Script/Scene Plan artifact with its Concept/Script link, then reloads the workflow. Invalid replies and missing agent settings fail explicitly in the status and log.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 60 OK; Robolectric `StudioFlowRobolectricTest` — 2/2 OK, including the next-step treatment flow through the fake Bridge and gateway.

## 2026-12-27 — Part 3: automatic treatment → Script → Scene Plan chain with inline DNA, brief, and research review actions

### Sudah
- `engine/creative_intelligence.py` `get_creative_workflow` now orders `next_step` so user-owned stages (Workspace DNA, Project brief, research) come first; after that the agent stages chain on saved drafts (treatment draft → Script → Scene Plan), and once every draft exists the next step is the first incomplete review stage (Concept `in_review`, `requires_user: true`), then `production` when all stages are complete.
- Android `StudioActivity` "Jalankan langkah berikutnya" now runs up to four automatic rounds in one click: it prepares the step, asks the Cybara agent, validates/saves treatment, creates linked Script and Scene Plan artifacts, stops when a step needs the user, records the detail in the workflow panel, and reloads the snapshot. `loadCreativeWorkflow` now updates the workflow button from the UI thread so reloads triggered by actions do not fail.
- Workflow screen actions for user-owned stages: "Simpan DNA Workspace" (`workspace.update_dna`, JSON object or plain text stored as `identity`), "Simpan brief Project" (`project.update`), and "Setujui review riset terbaru" (`research.evidence.review`, reviewer "Studio user", decision `accepted`), with DNA/brief prefilled from the snapshot and the review button enabled only when a claim with evidence is not yet accepted.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 60 OK; Robolectric `StudioFlowRobolectricTest` — 2/2 OK (DNA save, brief save, research review accept, and the four-round chain through treatment, Script, Scene Plan, then the Concept review stop).

## 2026-12-27 — Part 3: starter flow prepares source, claim, and initial Concept with the agent

### Sudah
- `engine/creative_intelligence.py` `build_starter_workflow_prompt` checks the five starter fields (reference title, reference URL, claim, angle, script draft), lists the missing ones, and builds one bounded model prompt from Workspace DNA, Project title, Project brief, and user-supplied values. It returns `requires_agent: false` with no prompt when everything is supplied, and the prompt tells the model to use only real public source URLs and never invent URLs, quotes, or facts. `engine/bridge.py` exposes `creative.workflow.prepare_starter`.
- Android starter flow ("Simpan riset dan draf baru") now requires only studio name, project title, and project brief. Empty source, claim, angle, and script fields are filled by one agent call through `creative.workflow.prepare_starter`; user-entered values win, user-entered titles/angles/scripts are kept, and missing URL/claim fail with an explicit message. Without an agent or provider, the message tells the user to start the agent or fill the fields.
- If no exact excerpt is typed, the starter takes the first 300 characters of the captured source text as the evidence quote and adds it through `research.evidence.add`, so the claim gets a real source-backed excerpt. The starter also creates an initial Concept artifact (`artifact.create`, type `concept`) with the angle and brief beside the legacy planning draft.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 61 OK; Robolectric `StudioFlowRobolectricTest` — 3/3 OK (new `starterPrepsSourceClaimAndConceptWithAgent` covers the minimal-input starter through the fake Bridge and gateway).

## 2026-12-27 — Part 3: edit Concept, Script, and Scene Plan drafts inline from the workflow screen

### Sudah
- Android `StudioActivity` workflow panel now has an inline draft editor: "Muat Concept ke editor", "Muat Script ke editor", and "Muat Scene Plan ke editor" load the latest saved artifact data from the workflow snapshot as formatted JSON into one editor field; "Simpan perubahan draf" validates the JSON locally (object for Concept, list for Script/Scene Plan), sends `artifact.update`, and reloads the workflow with a visible note.
- Invalid JSON and wrong JSON shape fail before any Bridge call and stay visible in the workflow status. Editor load buttons enable only when the matching artifact and its data exist; the save button enables after a draft is loaded.
- Checks: Robolectric `StudioFlowRobolectricTest` — 3/3 OK, including loading and saving edited Script and Scene Plan drafts through the fake Bridge and a rejected invalid-JSON edit that sends no `artifact.update`.

## 2026-12-27 — Part 3: resume the saved workflow on Studio launch and after the starter

### Sudah
- Android `StudioActivity` now resumes the saved Workspace/Project workflow automatically when Studio opens with a saved Workspace and Project, without a manual "Muat Creative Workflow" tap. If the local Bridge is not ready yet, the load fails visibly and the existing load button stays available for retry.
- After the starter finishes saving the source-backed draft, it now loads the workflow snapshot automatically and shows the note "Starter selesai; jalankan langkah berikutnya." so the next step is visible at once.
- Checks: Robolectric `StudioFlowRobolectricTest` — 4/4 OK, including the new `studioResumesSavedWorkflowOnLaunch` (saved Workspace/Project in preferences, relaunch, snapshot text appears, next-step and editor buttons enabled).

## 2026-12-27 — Part 3: offline starter fallback without a configured agent

### Sudah
- `engine/creative_intelligence.py` `build_starter_workflow_fallback` derives missing starter values only from the Project brief and title: reference title from the user or Project title, empty source URL, claim and angle from brief sentences, script draft from the brief text, plus an explicit notice that the claim has no external evidence yet. It never calls a model and never invents a URL or fact. `engine/bridge.py` exposes `creative.workflow.starter_fallback`.
- Android starter flow now uses this fallback when a starter field is missing and the agent/provider is not configured, instead of failing. The fallback reference is saved as a local brief note (`source_type: other`, offline note, empty URL); capture is skipped when there is no URL, and in fallback mode a failed capture no longer stops the draft. The status says the draft was saved without an AI agent and that the claim has no external evidence; the workflow note tells the user to complete the source before the research review.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 62 OK; Robolectric `StudioFlowRobolectricTest` — 5/5 OK, including the new `starterFallsBackOfflineWithoutAgent` (no `prepare_starter` call, no capture or evidence call, offline note reference, claim/angle/Concept filled from the brief).

## 2026-12-27 — Part 3 gap check, resume retry fix, and progress recap

### Sudah
- Gap inspected on `main` at `5d14b09`: the saved workflow auto-load did not retry when the local Bridge became ready after Studio launch. `StudioActivity` now records the loaded Workspace/Project key and `checkHealth` re-runs the workflow load when the Bridge reports ready and the saved Workspace/Project has not been loaded yet. A failed load clears the key so a later health check retries; a successful load does not loop.
- Checks: Robolectric `StudioFlowRobolectricTest` — 6/6 OK, including the new `resumeRetriesWhenBridgeHealthBecomesReady` (auto-load fails while the Bridge returns an error, health becomes ready, the snapshot then loads without tapping "Muat Creative Workflow"). Python checks from the previous slice remain: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 62 OK.
- Part 3 recap based on source and test evidence: the Adaptive Creative Workflow now connects Workspace DNA, Project brief, research/evidence with user review, treatment, Concept, Script, and Scene Plan through a resumable workflow screen: snapshot of stages/next step/blockers/research/jobs; agent step prompts; one-click chain up to four rounds stopping at user review; inline DNA, brief, and research review actions; starter that fills source, claim, and initial Concept with an agent or an honest offline fallback; inline JSON draft editor for Concept/Script/Scene Plan; auto-resume on launch, after the starter, and when health becomes ready.
- Progress estimate updated to 80% overall (Part 3 target reached at code/test level): baseline 50%, Part 1 delivered (60%), Part 2 delivered (70%), Part 3 delivered (80%). Evidence is Python 62 OK, Robolectric StudioFlowRobolectricTest 6/6 OK, and CI `unit` success on the pushed commits. Next authorized batch: Part 4 (80% → 90%).

## 2026-12-27 — Part 4: bounded timeline draft preview (render, QC, verify, Android, MCP)

## 2026-12-27 — Part 4 delivered (90%): revision comparison, adaptive edit plan, still/carousel/document deliverables

### Sudah
- Revision comparison: `engine/editing.py` `compare_edit_revisions` returns a read-only diff between two revisions of one Edit Project (title, deliverable type, duration delta, settings changes, tracks added/removed/changed, clips added/removed/changed including moves between tracks and clip field changes, totals, `changed` flag). Never writes the Edit Project or any asset.
- Adaptive edit plan: `engine/editing.py` `plan_adaptive_edit` proposes an Edit Project payload from the current Scene Plan (scene order, durations, linked/suggested media, audio) and the latest Concept/treatment content type. It derives the deliverable type (`video`, `audio`, `image`, `carousel`, `document`), aspect ratio/dimensions (default 16:9, 9:16 for vertical platforms), frame rate, a loudness target default of -14 LUFS with an explicit "common streaming default, not a platform rule" note, and reports rationale plus honest gaps (rejected media, unknown rights, missing audio, target-duration mismatch). The returned `plan` payload is directly saveable with `editing.project.create`; nothing is saved automatically (`saved: false`).
- Non-video deliverable render in `engine/render.py` `render_edit_project`:
  - `image`: renders one PNG frame of the base visual track at `still_time_ms` (default 0), with FFprobe dimension QC; output imported as an image Media Asset.
  - `carousel`: renders one PNG slide per base visual clip (frame at clip midpoint) as separate image Media Assets and bundles the slides plus a `manifest.json` (source asset IDs, timings, checksums) into a deterministic ZIP (`project_file` asset).
  - `document`: renders a Markdown document from the timeline order, clip notes, source asset IDs/titles, and text-layer contents; imported as a `document` Media Asset.
  - Still/carousel reject active overlay/text tracks with an explicit error; document records that it does not render frames.
- Bridge: `editing.revisions.compare`, `editing.project.plan_adaptive`; `render.timeline` forwards `still_time_ms`; `render.timeline.verify` reports `slide_count` and `still_time_ms`; capabilities `timeline_revision_comparison`, `adaptive_edit_planning`, `still_carousel_document_timeline_render`.
- MCP: `cs.compare_edit_revisions` and `cs.plan_adaptive_edit` with schema/argument validation; `cs.render_edit_timeline` accepts `still_time_ms` and documents all deliverable types. Catalog is now 36 scoped tools; `spikes/cybara/test-mcp-contract.sh` expectation updated to 36.
- Android `LibraryActivity`: "Rencanakan edit adaptif" and "Simpan rencana edit" controls with plan/rationale/gap summary; "Bandingkan dengan revisi N" per revision; render status distinguishes still, carousel slides, and Markdown document; output opening maps PNG/ZIP/Markdown MIME types to file extensions.
- Tests: new `tests/test_edit_delivery_plan.py` (12 tests, including a real-FFmpeg still PNG check and real-FFmpeg two-slide carousel ZIP). Focused run `tests.test_editing tests.test_bridge tests.test_cs_mcp_server tests.test_timeline_render tests.test_edit_delivery_plan` — 113 tests OK on this source tree.

## 2026-12-27 — Part 5 delivered (100% under owner scope): verified publication handoff package and cross-screen recovery

### Sudah
- Handoff export package in `engine/export_package.py`: `create_handoff_export` builds a manual publishing package for an approved Content from the canonical `prepare_manual_publication` record: `handoff.md` (platform, format, account, copy, warnings, media provenance, delivery note), `handoff.json` (the full handoff record with verified media and archive paths), `handoff.zip` (handoff.md, handoff.json, and the verified media files at deterministic timestamps), plus `manifest.json` with file/archive checksums and delivery flags (`upload_performed: false`, `schedule_created: false`, `media_files_included: true`). `verify_handoff_export` re-checks the archive checksum, every zip entry checksum, the embedded `handoff.json` against the manifest, and each Media Asset checksum against the current file. Draft Content is rejected. `open_export_file` allows `handoff.zip`, `handoff.md`, and `handoff.json` for authenticated download.
- Bridge: allowlisted actions `publication.export_handoff` and `export.verify_handoff`; capability `handoff_package_export` implemented. No upload or schedule is performed or claimed.
- Cross-screen persistence and recovery in Android:
  - `LibraryActivity` and `ResearchActivity` take the Workspace/Project scope from the intent, fall back to the persisted `studio-settings` selection when extras are absent, and persist a supplied selection so a later launch or process restart keeps the same scope.
  - `LibraryActivity` persists the selected Edit Project ID (`edit_project_id`) and restores it when the Edit Project list loads: `loadEditProjects` reloads the saved timeline automatically, and a saved ID that no longer exists is cleared instead of failing silently. The last rendered output asset/MIME is stored per Project (`edit_output_asset_id_<project_id>`, `edit_output_mime_<project_id>`) so "Putar hasil render" still works after reopening the screen; a new Scene Plan build clears it.
  - `StudioActivity` prefills the approved Content ID from the persisted `content_id`, and adds "Buat paket handoff (ZIP)" and "Bagikan paket handoff": the app calls `publication.export_handoff`, downloads `handoff.zip`, verifies it with `export.verify_handoff`, shows the QC/warning/media count, and shares the ZIP.
- Tests: new `tests/test_handoff_export.py` (4 tests: full package/zip/checksum/verify/open, draft and unknown-platform rejection, tampered archive and changed media detection, Bridge capability); `tests/test_android_runtime_scripts.py` asserts the new Studio handoff actions and the Library/Research persistence and recovery code paths.
- Focused checks: `tests.test_handoff_export tests.test_publication_package tests.test_export_package tests.test_release_acceptance tests.test_android_runtime_scripts` — 59 tests OK; broader run `tests.test_bridge tests.test_cs_mcp_server tests.test_media_production tests.test_workflow_e2e tests.test_content tests.test_editing tests.test_timeline_render tests.test_edit_delivery_plan` plus the above — 207 tests OK on this source tree.

### Progres
- Baseline 50%. Delivered: Part 1 (60%), Part 2 (70%), Part 3 (80%), Part 4 (90%), Part 5 (100% under owner scope). Remaining open items are acceptance evidence that needs a device, credentials, signing secrets, or a full test/APK run; no further code batch is scheduled.

## 27 December — Product completion: render queue, platform variants, captions, overlays

### Sudah
- Render queue (`engine/render_queue.py`): persistent queue with submit/list/get/cancel/retry/wait; active FFmpeg subprocess is killed on cancel; completed requires output verification; interrupted jobs reconcile to `interrupted`. Bridge actions `render.queue.*` and capability `render_queue_cancel_retry`.
- Platform variants (`engine/variants.py`): `variant.create/list/get/verify` from a master Edit Project for 7 presets; creates a separate adapted Edit Project; warns when clips are trimmed for default duration limits; tracks master revision staleness. Capabilities `platform_variants_from_master`, `variant_staleness_tracking`.
- Still/carousel overlays and text: `engine/render.py` composites active overlay media and text layers for still (shot-time) and carousel slide renders; capability `still_carousel_overlay_compositing`.
- Captions (`engine/captions.py`): generate from latest non-archived Script or Scene Plan (or timeline text layers), with estimated timing and `speech_recognition_used: false`; export SRT with overlap warnings. Bridge actions `editing.captions.*`; MCP tools `cs.generate_captions`, `cs.list_edit_captions`, `cs.export_captions_srt`; capability `caption_generation_from_script`, `srt_caption_export`.
- MCP: 6 new tools (`cs.create_platform_variant`, `cs.list_platform_variants`, `cs.verify_platform_variant`, `cs.generate_captions`, `cs.list_edit_captions`, `cs.export_captions_srt`); TOOLS=43; contract shell script updated.
- Android: Library adds queue controls, platform variant controls, caption generation, SRT share download; `file_paths.xml` adds `renders/`; `LibraryScreenRobolectricTest` adds fake handlers and queue/variant/caption test.
- Python tests: `tests/test_product_completion.py` added (queue, variants, captions, real-FFmpeg still overlay pixel test); `tests/test_edit_delivery_plan.py` and `tests/test_timeline_render.py` updated.
- Local evidence: full `python3 -m unittest discover -s tests` — 573 tests OK; focused run — 140 tests OK; MCP contract script `bash -n` OK.

### Progres
- Owner-scope product completion batch implemented, locally tested on `engine` + MCP, and verified by CI on `main` (Core tests + Android Robolectric/APK workflows) at commit `6ed2df5`.

## 28 December — Studio forms for Concept, Script, and Scene Plan

### Sudah
- `StudioActivity` has native forms for Concept, Script, and Scene Plan instead of requiring JSON editing. Forms load saved workflow artifacts automatically and save through `artifact.update`; a missing artifact is created with `artifact.create` (`script` links `concept_id`; `scene_plan` links `script_id`). Concept `custom_fields` and existing scene link/media fields are preserved on save.
- Script sections and scenes support add/remove rows from the UI. The existing JSON editor remains available as an advanced fallback.
- `StudioFlowRobolectricTest` adds update and create form tests; the fake workflow returns normalized Concept `custom_fields`.

### Progres
- Studio draft editing no longer requires JSON for Concept, Script, or Scene Plan; verified by CI on `main` at commit `b9a526a`.
