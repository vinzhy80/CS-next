> **Two-pass execution map:** Follow [ACTIVE_BATCH.md](ACTIVE_BATCH.md) as the single execution plan. Pass 1 completes and commits all product implementation and integration work. Pass 2 runs final software acceptance checks, then performs one product debug APK build from the exact frozen Pass 1 commit. A third pass means FAILED. This note defines the execution sequence; it does not claim either pass has been completed.

> **Owner scope clarification (28 December 2026):** Physical-device testing and release signing (keystore, credentials, signed-release APK) are excluded from delivery. They are not open tasks, blockers, acceptance gates, or completion deductions. The in-scope APK is a personal-use product APK built from current `main`. Historical device/signing notes below are retained only as records of past work and must not be interpreted as current requirements.

# CS-next Work Inventory

> **Pass 1 / Pass 2 current status (28 December 2026):** [PASS1_DISPOSITION_MATRIX.md](PASS1_DISPOSITION_MATRIX.md) records the requirement-by-requirement audit of Product Specification §§1–21, acceptance cases A–K, and inventory A–H. Frozen Pass 1 source commit: `795314d`. **Pass 1 in-scope executable source: closed.** **Pass 1 full product sign-off: INCOMPLETE** only for external-capability limits: live provider semantic multimodal inspection **SKIP** (no credentials; real verification path `engine/multimodal_verification.py` + test + manual workflow added), PDF visual/OCR NOT IMPLEMENTED, full interactive preview bounded. **Pass 2 verification on `795314d`: PASS** (Core tests run `52204693384`; Android compile + Robolectric + product debug APK run `52204771931`, artifact `cs-next-product-debug` ID `18014147105`, archive SHA-256 `836e7ec127c97f25b4ae46a16dac9cf24507ef3aba2ebf7cf9382f5a2efc1aec`). Current `main` HEAD `58e5eca` adds only the external multimodal verification harness/tests/manual workflow and docs; Core tests run `52207049327` PASS (local full suite 595 OK, 1 skipped). See `STATUS.md` top section for the canonical wording.

**Snapshot:** 2026-12-26 · **Canonical branch:** `main` · **Latest MCP timeline slice:** `423678335b45a28b46d6f59f13aea88151fa7977` · **Documentation reconciliation:** completed in the current main history
**Purpose:** one deduplicated list of remaining work from current code to a usable product. Each work item is counted once. `STATUS.md`, `READINESS_ASSESSMENT.md`, and `SESSION_STATE.md` are evidence records; dated notes appended below are historical unless reflected in the current summary tables. The canonical product requirements remain in `PRODUCT_SPECIFICATION.md`.

**Branch reconciliation (2026-12-25):** The source paths in the divergent `feat/video-speed-render` branch were compared with `main`. The Engine, Bridge, account-performance, render, agent-context, Android LibraryActivity, and account/media test implementation files are identical. The only functional source/test difference found is `LibraryScreenRobolectricTest.kt`: `main` contains the corrected video-crop mock/assertions; the feature branch retains the stale image-crop expectation. The feature branch is 92 commits ahead / 2 behind in Git history, but this audit found no additional unintegrated product implementation in the compared paths. Do not merge it blindly; treat it as stale pending owner-directed cleanup.

**Verification boundary:** CI results listed in this inventory are tied to their exact historical commits and workflows; they do not automatically verify the current `main` tree. The documentation reconciliation itself does not run tests, builds, analyzers, or device checks. Physical-device product acceptance, integrated editing, and live semantic audiovisual analysis remain open.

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

| # | Item | State in code |
|---|---|---|
| B1 | Media editing/rendering engine | engine/render.py supports image_scale, image_crop, video_trim, video_speed (0.5×–2× with audio tempo sync), and video_crop through render.create/render.verify. Crop validates coordinates and source-frame bounds, enforces exact output dimensions, and verifies video duration. Android LibraryActivity now exposes image/video crop controls and sends the explicit crop rectangle; Robolectric crop interaction coverage is added. Core CI #862 passed 471 tests on its named engine/test commit. The PR Android Robolectric run #217 was pending at the time of that historical note; it is not a current status claim. Real-media FFmpeg crop/speed output and physical-device interaction remain open unless newer evidence is recorded. |
| B2 | QC for rendered media | Render QC checks size, image/video stream, dimensions against request, duration tolerance for video, and SHA-256; recorded in the render record and re-checked by `render.verify`. |
| B3 | Binary/media export package | `export.create_archive`/`export.verify_archive` build a deterministic `archive.zip` (content.md, manifest.json, media files) with checksums and verification. |
| B4 | Android Open/Share for binary exports | Studio has an archive section: creates the ZIP, streams it with `CsBridgeClient.downloadToFile`, verifies it, then opens/shares it as `application/zip`. |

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

**Remaining editing work:**
- Extend the Android Editing Project surface with clip/track property editing beyond mute/lock, richer timeline editing semantics, and device acceptance. A first set of clip and track operations exists in engine, Bridge, and Android UI (see "Timeline clip and track operations" below).
- Timeline operations and interaction semantics: snapping, playhead navigation, drag interaction, linked audio behavior, and reliable undo/redo interaction. Split, ripple trim, reorder, remove, move between tracks, and per-clip audio/title/notes update (`editing.clip.update`) are implemented as explicit operations.
- Preview/render parity for the timeline renderer, plus safe cancellation/retry. `render.timeline` renders a video Edit Project (sequence with xfade transitions, media/text overlays, audio mix with gain/fades, ducking, loudness target, audio peak and loudness QC) or an audio deliverable (multi-track mix). A bounded draft preview (`preview=true`, 500–15000 ms prefix, max 640 px) uses the same renderer. Not implemented: full interactive playback preview, render cancellation, still/carousel/document editing renders.
- Visual composition execution: overlays, layers, and timed text/caption layers execute during timeline render. Not implemented: masks, picture-in-picture/split-screen presets, keyframed scale, keyframed text, and safe-area guides.
- Audio editing execution: multi-track mixing, per-clip gain/fade, keyframed gain (`gain_db`), track-music ducking (`sidechaincompress`), and loudness target normalization (`loudnorm`, QC within ±3 LU) exist. Not implemented: channel panning, EQ/compression effects, and per-track level controls beyond mute/gain.
- Autosave/recovery behavior in the editing UI, revision comparison, and source-to-derivative lineage through rendered outputs.
- Output-specific render/QC for still images, animation, carousel, and document deliverables (video and audio renders and their QC exist; text export exists separately).
- Adaptive edit planning from the brief, approved treatment, reference evidence, Scene Plan, source media properties, rights, and target platform; no universal editing preset.

**Status:** PARTIALLY IMPLEMENTED — durable revisioned Editing Project data model, Bridge lifecycle, Android create/list/append/revision-restore UI, clip and track operations (split, trim, move/reorder, remove, add track, mute/lock), and a bounded timeline sequence renderer with audio mix (`render.timeline` / `render.timeline.verify`) exist. Focused Python tests (fake and real FFmpeg) and the Android JVM/Robolectric suite passed locally on 2026-12-26. The integrated editing workflow remains OPEN: no preview, no transitions/keyframes, no multi-track compositing, no drag/snapping/playhead interaction, and no physical-device verification. Do not claim those until actual outputs and relevant acceptance scenarios are verified.

### B5 — Bounded timeline sequence render (2026-12-26)

- `engine/render.py`: `render_edit_project` renders one enabled contiguous video/image track of a `video` Edit Project to one MP4 with FFmpeg (trim from `source_in_ms`, scale/pad to target dimensions, concat, libx264, no audio). It rejects archived projects, non-video deliverables, more than one active visual track, gaps/overlaps, source ranges outside the asset, odd dimensions, and timelines over the duration limit. Output is imported as a new video Media Asset with QC (dimensions, duration vs timeline, clip count, checksum, `has_audio`). `verify_timeline_render` re-checks the stored output and reports `rendered_revision` vs `current_revision` (`stale`).
- `engine/bridge.py`: allowlisted actions `render.timeline` and `render.timeline.verify`; capability `timeline_sequence_video_render` added. `integrated_timeline_preview_and_render` stays in `not_implemented` because preview, audio, transitions, and multi-track compositing are still missing.
- Android `LibraryActivity`: the Editing Project list has a "Render timeline" control that calls `render.timeline` then `render.timeline.verify`, shows QC + verification + new asset ID, reports a changed revision after render, and refreshes Project media.
- Tests: `tests/test_timeline_render.py` (fake FFmpeg graph assertions, validation failures, Bridge actions, revision staleness, and one real-FFmpeg two-clip render). `LibraryScreenRobolectricTest` editing scenario now covers append → history → restore → render timeline → verify against the fake Bridge.
- Not included: transitions, keyframes, overlays/captions, multiple visual tracks, preview, split/reorder UI, MCP tool for timeline render, physical-device run.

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

| # | Item | State |
|---|---|---|
| C1 | Full product flow on device | **Partially verified on JVM (24 Dec), OPEN on device.** `StudioFlowRobolectricTest` runs the real StudioActivity View UI against loopback fake Bridge/Cybara servers: starter draft workflow, brief update, Content draft → review → approved, text export, ZIP archive download + verify, agent chat, MCP status check. `ProductShellRobolectricTest` covers Workspace/DNA/Project/brief and Studio navigation; `LibraryScreenRobolectricTest` covers Gallery/Jobs/Media/Render. **Still open (needs physical device):** real Bridge + Debian/PRoot ARM64 runtime provisioning, real Cybara provider chat, SAF media import, Open/Share chooser, force-stop/restart persistence on Android. |
| C2 | Visual acceptance of product UI | **Partial visual evidence on JVM (24 Dec), OPEN on device.** Robolectric-rendered screenshots of Library (incl. Render form), ProductShell (Project detail), Studio (export/archive/output) are in `docs/evidence/robolectric-ui-2026-12-24/`. **Still open:** screenshots and interaction on the real Android device (density, keyboard, chooser sheets). |
| C3 | Third-party MCP install safety | **Done in source (24 Dec).** `manage-extensions.sh install-mcp` now reads `GET /api/mcp/servers` after install and fails with a recovery hint when the server is not `running`; Studio has a "Periksa status MCP" check that marks non-running servers. Device run of the check is not verified. |

### D. Release acceptance

| # | Item | State |
|---|---|---|
| D1 | Run the 11 scenarios in `PRODUCT_ACCEPTANCE.md` on a clean install | **Machine part done (24 Dec):** `tests/test_release_acceptance.py` runs scenarios 1–11 at the authenticated Bridge/engine level (including real FFmpeg image scale, which now runs and passes without a skip). **UI-level part done on JVM (24 Dec):** Robolectric tests drive the text-export/archive/Content-approval/chat/MCP flows through the real activities. **OPEN:** human and physical-device parts on a clean install. |
| D2 | Product APK acceptance | **Historical build evidence exists (25 Dec):** earlier Android workflows uploaded product debug and a release-variant APK for `app.csnext.product`; the old release-variant artifact was debug-signed. Current source removes the debug fallback and blocks release packaging unless owner signing credentials are supplied. **OPEN:** rebuild current source as needed, configure owner signing, install the product APK, and complete target-device acceptance. |

### E. Documentation bookkeeping

| # | Item | State |
|---|---|---|
| E1 | Repository-wide Markdown reconciliation | **Completed as a documentation/source-of-truth pass (25 Dec 2026).** All 23 Markdown paths were inventoried and classified; stale active instructions, historical audit claims, product-wide scope, provider/runtime evidence, release-signing statements, and editing boundaries were reconciled. No tests/builds/device checks were run. This completion refers only to the documentation reconciliation, not product implementation or release acceptance. |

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

| # | Item | Required behavior | State |
|---|---|---|---|
| F1 | Authorized direct-media acquisition and multimodal input preparation | For direct public image/video/audio file URLs: use the existing SSRF-hardened pinned transport; validate MIME and file signatures; bound bytes, duration, redirects and processing; import the original file; decode image pixels; probe video/audio streams; detect scene changes; extract timestamped frames and a bounded audio proxy; persist source provenance, checksums, coverage and success/failure attempts; expose actual image/audio bytes to a scoped read-only MCP tool. Studio attempts this path before falling back to bounded webpage text capture. | **Implemented in source; PASS in Core tests run #599 (415 tests at commit `836da77`).** This prepares real media inputs but does NOT mean an AI model has seen/heard them. Physical-device runtime, FFmpeg availability, and Cybara delivery of MCP image/audio blocks remain unverified. Direct media files only; platform pages are not bypassed. |
| F2 | End-to-end semantic multimodal URL understanding | Support authorized webpage/social-platform media connectors and user uploads; deliver actual image frames and audio signals to a model that demonstrably supports both modalities; inspect available coverage; align observations to original timestamps; synthesize visual/audio relationships; persist structured observation/inference/unknown records; present results in the Android Reference workspace; pass PRODUCT_SPECIFICATION.md §20. | **PARTIALLY IMPLEMENTED IN SOURCE; LIVE SEMANTIC ACCEPTANCE OPEN.** Source includes authorized direct-media preparation, image decoding, video frame/audio extraction, provenance/coverage metadata, MCP image/audio payload blocks, a same-reference single-use inspection token, a bounded nine-section save validator, and a basic Android Research/Reference preparation and saved-result surface. The .agent4 device proof establishes diagnostic Cybara provider chat and scoped read-only CS tool execution; it does not prove that a model semantically inspected audiovisual payloads. Remaining: run a multimodal-capable provider against real reference media, inspect saved claims against original frames/audio and timestamps, complete coverage/error reporting, improve timestamped result visualization, and support additional authorized platform-page connectors. Product-app device acceptance remains separate. |


### Multimodal payload delivery correctness (2026-12-25)

The MCP inspection manifest now reports per-modality payload delivery (expected_assets, delivered_assets, omitted assets and reasons) separately from extraction coverage. Empty payloads, unsupported image/audio MIME types, oversized assets, missing/corrupt asset files, missing expected video frames, missing video audio-coverage state, and extracted audio with no asset are explicit omissions. One missing asset no longer aborts delivery of the remaining valid image/audio evidence. cs.save_reference_media_analysis records this report and fails closed to partial_by_agent / semantic_analysis_state=partial unless overall payload delivery is explicitly complete. Legitimate missing modalities such as no_audio_stream remain not_applicable. Regression tests cover omitted visual/audio payloads and partial persistence. This is still a transport/delivery guarantee, not proof that a model semantically perceived the supplied media; live multimodal provider execution remains a separate acceptance gate.

## Counting rule

- Total items: 24 (A1–A8, B1–B4, C1–C3, D1–D2, E1, F1–F2, G1–G4).
- Done in source/local: A1–A8, B1–B4 (B1a speed path added; real-media/device proof open), C3, D1 machine part + JVM UI part, D2 APK build part, E1, G1 snapshot foundation, G2 deterministic comparison + bounded trend foundation, G3 initial manual performance workspace.
- Open/partial: C1 physical-device flow, C2 visual/device acceptance, D1 clean-install human/device acceptance, D2 owner-signed release + install acceptance, F2 live provider-backed multimodal semantics, G2 content/format cohorts + retention normalization + evidence-ranked recommendations, G3 richer visual comparison/content drill-down/platform-export import + device acceptance, G4 authorized platform analytics connectors. Robolectric uses fake loopback servers and does not replace Android runtime/device acceptance.
- A1–A3 are one new screen with three sections; each section is still a separate Bridge domain.
- A8 is the product UI for B1/B2; it exercises the same `render.create`/`render.verify` actions.
- B1 is the engine; B2 and B3 depend on it but are separate outputs; B4 depends on B3.
- C1 covers verification only; it does not duplicate A6 or B4.
- Done items listed above are excluded from the count.


### 2026-12-25 — Enforce original-media locators on semantic observations

The MCP save validator now rejects visual, audio, and audiovisual timeline claims that have descriptive observation/detail/event/interpretation text but no original-media locator (timestamp/time range, frame/image, asset, or source locator). Interpretation/claim records must also include supporting evidence. This is a structural provenance guard; it cannot establish whether the model's claim is true. Regression tests cover missing visual locators, missing audio locators, acceptance of a frame locator, and existing stale-token flows. Commits: `b14a4cf7` (validator), `c2bfbbc9` (tests). Core #724 exposed two outdated test fixtures; corrected fixture commit `c2bfbbc9` passed all 444 tests and Cybara shell syntax in Core #725. That Android workflow status is historical; consult the latest named workflow evidence before making a current build claim.


### Release signing boundary (2026-12-25)

Android workflow #123 produced `cs-next-product-release`, but `android/app/build.gradle.kts` explicitly falls back to the debug signing config when `CSNEXT_RELEASE_STORE_FILE` is absent. The workflow does not inject release-keystore variables. Treat this as a release-variant test APK only. A proper owner-signed release requires a keystore and credentials delivered through secure secrets; do not create or commit signing credentials in the repository.


### Current-state corrections (2026-12-25)

- A7 product version is **0.3.0** in the current Gradle configuration, not 0.2.0.
- D2 build evidence includes the workflow #123 product release-variant artifact, but it is debug-signed under the Gradle fallback. Proper owner release signing and target-device acceptance remain open.
- F2 remains open at the semantic-model and platform-connector level. The latest Android release-variant build does not change that acceptance state. Core #725 passed 444 tests; Core #726 exposed a regression-test expectation error; corrected in #727, which passed 445 tests plus Cybara shell syntax.


### 2026-12-25 — Latest verification

Core #727 (`51644711309`, commit `c1e6afe4`) passed **445 tests** and Cybara smoke-harness syntax. Android workflow #124 passed diagnostic APK assembly, Robolectric product-manifest screen tests, and product debug APK build/upload; product release-variant assembly is still in progress. The product release-variant APK from workflow #123 was a historical private-test artifact and was debug-signed; it is not a valid owner-signed release. Current source has a fail-closed signing gate.


### Release signing hardening (2026-12-25)

Removed the debug-key fallback from `android/app/build.gradle.kts`. Release packaging now depends on `verifyReleaseSigning` and fails unless an owner keystore file plus all signing credentials exist. `.github/workflows/android-build.yml` conditionally decodes the owner keystore from `CSNEXT_RELEASE_KEYSTORE_BASE64`, injects the other three signing secrets, and uploads a release APK only when signing is configured. With no secrets, CI retains the product debug APK for private testing, explicitly skips release output, and runs a negative assertion that unsigned release assembly is rejected. Android workflow #126 (`51645428987`) is verifying the complete workflow; #125 (`51645420134`) is an earlier intermediate commit run. CI result pending at this inventory update.


**Current release signing implementation:** Gradle's `release` build type has no debug-key fallback. `verifyReleaseSigning` is a dependency of release packaging tasks. CI only creates/uploads a release APK when the four owner-controlled secrets are configured; otherwise it skips release output and runs a negative assertion that unsigned `assembleRelease` fails with the expected guard. The first CI attempt found a Gradle Kotlin DSL scope error; moved `releaseStoreFile` to top-level in `3afd3d6b`. Android workflow #128 is queued/in progress; verification remains pending.


### 25 December — strict media evidence locator verification

Core #748 passed after adding numeric/timecode bounds and tests for malformed, negative, huge-integer, >600-second, empty-ID, missing visual/audio locator, and missing interpretation-evidence cases. The live Cybara acceptance script uses the same jq filter and runs offline fixtures in Core CI. Android product workflow #139 is in progress after diagnostic APK assembly; final current-source APK artifact remains pending.


### Current product test APK artifact

Android workflow #139 built the current product debug APK from `2fe65c47`; diagnostic assembly and Robolectric product-manifest screen tests passed. Artifact ID `17792817195`, GitHub ZIP SHA-256 `2b634ae11029f32fad104180f29d45b0bb0fcbabeeb398bb2c3472861da2e156`; extracted APK SHA-256 `45caa053638db7558996520a646325b14384089ff9e3207d8a43ddd44f2d5c63`. Debug-signed/private testing only. This intermediate artifact predates the final 0–600 second timestamp bound and matching jq validator; Android #142 is the current-source build candidate. Device installation and owner-signed release remain open.


### Current-source product APK — 25 December

Android workflow #142 (`51646790659`, commit `801fd55f`) passed diagnostic APK assembly, Robolectric product screen tests, and product debug APK build/upload. Artifact ID `17793581244`, ZIP SHA-256 `4b5f04f5a22f394d622b1e3ff421f6269892e9153ac6c47682f7f630409c537e`; extracted APK SHA-256 `b30df6fc345e51862ca25c07fc9fd2ef05ef276abe838e0acc4952773e4272b4`. Contains final source timeline bounds and current Cybara acceptance validator. Debug-signed private-test APK only. Device acceptance, provider-backed semantic analysis, and owner release signing remain open. Final negative release assertion in #142 was in progress at last poll; previously passed #128.

### B1a Android test correction — 2026-12-25

- Android workflow #144 (`51691240764`, branch `feat/video-speed-render`, head `04caf44d`) assembled the diagnostic APK successfully, then failed one Robolectric test. The failure was a stale test expectation: the fake Bridge returns and the UI displays `Render sampel`, while the test incorrectly waited for `Render Foto sampel`.
- Corrected the test expectation only; no production UI behavior was changed. The speed-specific Robolectric test was not the failing test. Core CI #752 passed 447 tests on the same feature head.
- Re-run Android CI on the correction commit before marking the JVM screen suite passed. Real FFmpeg media and physical-device verification remain open.

### G. Account performance intelligence — initial data foundation

| # | Item | State |
|---|---|---|
| G1 | Workspace account performance snapshots | **Implemented in source; Core CI passed (465 tests on `573b6cc2`).** `engine/account_performance.py` stores per-account period snapshots with typed metrics, period validation, source provenance (`manual` or `platform_export`), optional Project/Content/variant attribution, and bounded listing. Bridge actions: `workspace_account.performance.record/list/get`. Relevant agent tasks receive the latest snapshots only for accounts linked to the active Project. Raw values are preserved; no metrics are invented or silently inferred. |
| G2 | Performance trend analysis and learning loop | **PARTIALLY IMPLEMENTED IN SOURCE; Core CI passed (#51695597398, 465 tests on `573b6cc2`).** Includes two-snapshot comparison, bounded multi-period trends, content/format cohort analysis, Bridge actions, and relevant Agent-context delivery. Cohorts use the latest snapshot per content, require minimum cohort size, and withhold ranking when metric coverage or period lengths are not comparable. Retention analysis with valid denominators and evidence-ranked recommendations remain open. |
| G3 | Android performance workspace | **PARTIALLY IMPLEMENTED IN SOURCE; Android CI pending for latest screen test.** `LibraryActivity` now has a Performa akun surface for Project-linked account selection, manual period/metric entry, snapshot persistence, recent snapshot history, and a descriptive trend summary. Robolectric coverage verifies the manual capture path against a fake Bridge. Still open: richer visual comparison, content-level drill-down, edit/import of platform exports, and physical-device acceptance. |
| G4 | Platform analytics connectors | **NOT IMPLEMENTED.** No platform API scraping or automatic account data access is claimed. Any future connector must be explicitly authorized and respect platform access limits. |

The account-performance loop is still partial. Snapshot capture, Project/Content/variant attribution, comparisons, trends, and descriptive cohort analysis exist in source. Inputs are explicit manual/platform-export records only; retention normalization, evidence-ranked recommendations, and automatic platform sync are not implemented.

### G2 — deterministic performance comparison (2026-12-25)

- Added `compare_account_performance` and Bridge action `workspace_account.performance.compare`.
- Comparison requires snapshots from the same account and chronological non-overlapping periods. Raw metric deltas are retained; percentage change is suppressed for unequal period lengths and zero baselines. Engagement rate by reach is computed only when reach and all four interaction counts are present in both snapshots.
- Provenance and limitations travel with the result. The system explicitly avoids causal claims and does not upgrade manual imports into platform-verified data.
- Relevant agent context now includes the latest two-snapshot comparison for accounts linked to the active Project when the instruction is performance-related. If periods are incompatible, the context carries an explicit unavailability reason.
- Added tests for equal/unequal periods, zero baseline, cross-account rejection, overlap rejection, Bridge action, and agent-context delivery. Latest G2 CI result pending.
- G2 remains partial: bounded multi-period trend summaries are implemented, while robust retention analysis and evidence-ranked recommendations remain open; content/format cohort analysis is implemented in source. G3 initial Android UI is now implemented in source; richer visual analysis and device acceptance remain open. G4 platform connectors remain not implemented.

### G2 expansion — multi-period trend summary (2026-12-25)

- Added `analyze_account_performance_trend` and Bridge action `workspace_account.performance.trend`.
- Trend summaries use 3–24 recent snapshots. A direction is emitted only when the metric exists in every observation and periods have equal lengths with no overlap. Otherwise the result marks incomplete coverage, unequal periods, or overlapping periods; no trend direction is guessed.
- Relevant agent context includes a bounded trend summary when at least three snapshots exist. The comparison and trend outputs remain descriptive, not predictive or causal.
- Regression tests cover upward trend, incomplete metric coverage, unequal period lengths, minimum observation bounds, Bridge exposure, and agent context. CI is pending on the latest test-correction commit.
- G2 now includes content/format cohort analysis. Robust retention normalization and evidence-ranked recommendations remain open. G3 Android performance workspace and G4 authorized platform connectors remain open.

### G3 initial Android performance workspace (2026-12-25)

- Added a Performa akun section to the Project Media/Library screen. It loads only social accounts linked to the active Project, supports manual period + views/reach/likes/comments/shares/saves entry, persists snapshots through the authenticated Bridge, and displays up to five recent snapshot periods/source/metric values plus a descriptive trend summary.
- No platform scraping or automatic account sync is claimed. Manual input is labeled as manual and must not be treated as platform-verified.
- Added Robolectric fake-Bridge coverage for loading a linked account and recording a manual snapshot. Android/Core CI pending; physical-device UX and richer chart/cohort exploration remain open.

### CI evidence update — G2 green, G3 screen verification pending (2026-12-25)

- Core CI #51695427609 passed **465 tests** on `2aeb85c`, covering the G2 comparison/trend engine, Bridge, and agent-context delivery.
- Android workflow #51695427710 is still running on `2aeb85c`; an earlier Android runtime build exposed a stale `performanceLoading` reference, which was removed in `e0c9e2f`. A follow-up Robolectric test correction in `e8748b8` now matches the account/snapshot summary by substring; its Android and Core workflows are queued.
- Do not mark G3 Android acceptance complete until the latest Robolectric suite and product APK build pass. Physical-device acceptance remains open regardless of CI.

### Final verification checkpoint — 2026-12-25

- Core CI #51695597398 passed **465 tests** on `573b6cc2`, covering the current G1/G2 engine, Bridge, and agent-context changes.
- Android workflow #51695754924 on `573b6cc2`: diagnostic APK assembly **PASS**; Robolectric **FAIL** in `galleryJobsMediaAndRenderControlsWorkAgainstTheBridgeContract` (one `waitForText` timeout; Gradle summary omits the awaited label); product APK steps were skipped. The Core workflow #51695597398 passed 465 tests. The failure is isolated to this screen test and does not invalidate the already-passing Core performance engine tests.
- Current source head should be rechecked before additional edits. PR #2 remains draft/open; no merge has been performed.


### 2026-12-25 — B1b bounded crop/framing engine

- Added image_crop and video_crop to the allowlisted render.create operations. Both accept an explicit crop rectangle (x/y/width/height), reject malformed or negative coordinates, probe source dimensions and reject rectangles outside the source frame, and require QC dimensions to match the requested crop exactly.
- Video crop re-encodes video/audio into the existing MP4 output path and verifies that output duration remains within the source-duration tolerance. Original media remains unchanged; successful output is imported as a new Project media asset with the existing checksum/QC/verification record.
- Added regression tests for image/video filter construction, output asset types, exact dimensions, duration preservation, invalid options, negative coordinates, out-of-frame crops, and render verification.
- This is engine/Bridge capability only at this checkpoint. Android crop controls, real FFmpeg crop samples, and device acceptance remain open. Do not describe it as a completed end-user UI flow.


### B1b — Crop/framing implementation update (2026-12-25)

- Engine and authenticated Bridge now support image_crop and video_crop with crop-rectangle validation, source-bound checks, exact output-dimension QC, video-duration QC, checksum records, and new output Media Assets.
- Android LibraryActivity exposes Crop mode for both image and video assets, with X/Y/width/height inputs. Existing image scale, video trim, and video speed modes remain available.
- Added Core regression tests for both crop operations and Robolectric coverage for the image crop form/payload. Core run #862 passed 471 tests after correcting a test-fixture scope issue (the out-of-bounds video case must keep its FFprobe mock active). Current PR Android run #217 is queued/pending; do not claim the UI test passed until its result is available.
- Real FFmpeg media output, target-device interaction, and more advanced editing (clip assembly, overlays/captions, audio mixing) remain open. Product-wide work continues independently across multimodal semantic acceptance and account-performance learning.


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

- `engine/cs_mcp_server.py` now exposes seven additional Workspace/Project-allowlisted tools: `cs.split_edit_clip`, `cs.trim_edit_clip`, `cs.move_edit_clip`, `cs.remove_edit_clip`, `cs.add_edit_track`, `cs.update_edit_track`, and `cs.update_edit_clip`. The tools delegate to existing revisioned Editing Engine operations; clip removal never deletes the source Media Asset.
- Tool schemas and server-side validation constrain IDs, operation parameters, booleans, gain range, fade values, track types, and ordering. Every call still passes the MCP server's explicit Workspace/Project allowlist before execution.
- Focused regression tests cover tool catalog exposure, dispatch to each Engine operation, and rejection of invalid split/gain parameters. The initial runs exposed two integration defects (Python boolean literals, then dispatch placement); both were corrected. Core CI run `51955421641` passed for commit `7e3b675` (standard-library test suite and Cybara smoke-harness syntax).
- This closes the agent/MCP access gap for existing clip/track operations; it does not add preview, drag interaction, multi-track compositing, transitions, keyframe execution, or device acceptance.

### B5 — Part 1: timeline visual compositing, text overlays, and MCP timeline render (2026-12-26)

- `engine/editing.py`: visual clip properties validated (`scale`, `x`, `y`, `opacity` for video/image/graphic overlays; `text`, `font_size`, `font_color`, `box`, `box_color`, `align`, `x`, `y`, `opacity` for text clips) and rejected on incompatible clip types. New `add_edit_clip` adds a typed clip to a compatible unlocked track with overlap rejection; `update_edit_clip` accepts a `properties` patch.
- `engine/render.py`: `render.timeline` keeps the lowest-order enabled video/image track as the contiguous base and composites higher enabled visual tracks as timed media overlays (scale/position/opacity) and timed text/caption layers (ASS subtitles). QC and render records include `visual_track_count`, `overlay_count`, `text_count`, and `overlays`; verify returns the same counts. Overlay video audio is not mixed; transitions and keyframes are not executed.
- `engine/bridge.py`: `editing.clip.add` action; `editing.clip.update` properties; capabilities `timeline_visual_compositing` and `timeline_text_overlays`.
- `engine/cs_mcp_server.py`: adds `cs.add_edit_clip`, `cs.render_edit_timeline`, `cs.verify_edit_timeline_render`; `cs.update_edit_clip` accepts `properties`. Catalog count is 34 scoped tools; `spikes/cybara/test-mcp-contract.sh` was updated.
- Android `LibraryActivity`: text/caption layer creation, media overlay creation, selected-clip overlay/text property editing, and overlay/text counts in render status. `LibraryScreenRobolectricTest` fake Bridge and a new layer-scenario test were updated/added. Rootfs install script now installs `fonts-dejavu-core`.
- Focused local checks: `tests.test_editing`, `tests.test_timeline_render`, `tests.test_cs_mcp_server`, `tests.test_bridge`, `tests.test_cybara_extensions` — 89 tests pass; includes a real-FFmpeg image-overlay composite verified by output pixel colors. Real-FFmpeg text render test is skipped on this VM (no fontconfig fonts). Android compile/Robolectric and CI were not run in this environment.
- Still open: transitions, keyframes, preview, video-overlay audio, drag/snapping/playhead interaction, ducking/loudness targets, device acceptance, and live provider acceptance.

## 2026-12-26 — Scene Plan → Edit Project build, audio-only render, Android output

### Sudah
- `editing.project.from_scene_plan` builds a new multi-clip Edit Project from the latest Scene Plan (visual clip per scene, optional audio clip, contiguous timeline), returns a `scene_plan` media manifest and a compact `build` summary, and records the build in `builds.json` (`editing.project.builds.list`).
- Scene Plan `media_requirements[].asset_assignment` is validated and stored (`engine/planning.py`).
- Audio-only timeline render (`deliverable_type: "audio"`, Bridge `output_kind: "audio"`) produces AAC `.m4a` without a video stream, with QC over the actual output and no video dimensions.
- Android Library Editing Project: "Build dari Scene Plan", manifest/build summary, "Riwayat build", audio-only QC view, and "Putar hasil render" (download + open via FileProvider).
- Commits: see the batch commit on `main` that adds these files.

### Belum
- Android compile/Robolectric run: done in a fresh toolchain (JDK 17, SDK 34, Gradle 8.7); 6/6 tests OK. Physical-device run still open.
- Physical-device acceptance (SKIP: no device), owner release signing (SKIP: secrets), live multimodal provider acceptance (SKIP: credentials).
- Editing preview, transitions/keyframes, multi-track compositing, playhead/snap/drag, ducking, loudness targets, keyframed audio, and MCP tools for timeline render/build remain open.

## 2026-12-27 — Part 3: adaptive creative workflow snapshot connects research, stages, and agent jobs

### Sudah
- `engine/creative_intelligence.py` `get_creative_workflow` keeps the existing fields and adds: `research` (per-claim summary with evidence excerpts, verdict, review state/decision, and totals for items, evidence, accepted review, stale, pending review), `content` (content type/format from the saved treatment or concept, planned duration, scene count), `workflow` (ordered stages for Workspace DNA, Project brief, research, treatment, Concept, Script, Scene Plan with `complete`/`in_review`/`missing` status, `next_step`, and explicit `blockers`), and `jobs` (total count and recent agent jobs).
- `engine/cs_mcp_server.py` `cs.get_creative_workflow` returns the extended snapshot; only the tool description changed, the scoped-tool count is unchanged.
- Android `StudioActivity` "Muat Creative Workflow" now shows Project brief, Workspace DNA presence, content type/format, research review counts, per-stage statuses, next step, blockers, and recent agent jobs, while keeping the existing approve/transition buttons for Concept, Script, and Scene Plan.

### Belum
- Part 3 is still open: the Studio starter workflow does not yet run the agent/treatment/Script/Scene Plan stages automatically, and the workflow screen shows status but does not create missing artifacts.
- Physical-device acceptance (SKIP: no device), owner release signing (SKIP: secrets), and live provider/model acceptance (SKIP: credentials) remain open.
- Integrated preview, keyframe execution, and the remaining editing gaps stay outside this slice.

## 2026-12-27 — Part 3: agent step execution from the adaptive workflow

### Sudah
- `engine/creative_intelligence.py` `build_creative_workflow_step_prompt` turns the workflow `next_step` into a bounded model prompt for the `treatment`, `script`, and `scene_plan` stages. It reuses the existing treatment prompt, maps linked references to the allowed reference-packet shape, includes evidence excerpts and script lineage, and returns `requires_user: true` with no prompt for Workspace DNA, Project brief, research review, and production.
- `engine/bridge.py` exposes `creative.workflow.prepare_step` (domain operation list and dispatch).
- Android `StudioActivity` adds "Jalankan langkah berikutnya": it asks the Bridge for the next step, sends the prompt to the Cybara agent, parses the JSON reply, validates and saves a treatment (`creative.treatment.validate` then `creative.treatment.save`), or creates a Script/Scene Plan artifact with its Concept/Script link, then reloads the workflow. Invalid replies and missing agent settings fail explicitly in the status and log.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 60 OK; Robolectric `StudioFlowRobolectricTest` — 2/2 OK, including the next-step treatment flow through the fake Bridge and gateway.

### Belum
- Part 3 is still open: the Studio starter flow does not yet run the whole chain end to end automatically, and the workflow screen does not yet let the user edit missing Project brief/DNA/research review inline.
- Physical-device acceptance (SKIP: no device), owner release signing (SKIP: secrets), and live provider/model acceptance (SKIP: credentials) remain open.
- Production/render/preview gaps remain outside this slice.

## 2026-12-27 — Part 3: automatic treatment → Script → Scene Plan chain with inline DNA, brief, and research review actions

### Sudah
- `engine/creative_intelligence.py` `get_creative_workflow` now orders `next_step` so user-owned stages (Workspace DNA, Project brief, research) come first; after that the agent stages chain on saved drafts (treatment draft → Script → Scene Plan), and once every draft exists the next step is the first incomplete review stage (Concept `in_review`, `requires_user: true`), then `production` when all stages are complete.
- Android `StudioActivity` "Jalankan langkah berikutnya" now runs up to four automatic rounds in one click: it prepares the step, asks the Cybara agent, validates/saves treatment, creates linked Script and Scene Plan artifacts, stops when a step needs the user, records the detail in the workflow panel, and reloads the snapshot. `loadCreativeWorkflow` now updates the workflow button from the UI thread so reloads triggered by actions do not fail.
- Workflow screen actions for user-owned stages: "Simpan DNA Workspace" (`workspace.update_dna`, JSON object or plain text stored as `identity`), "Simpan brief Project" (`project.update`), and "Setujui review riset terbaru" (`research.evidence.review`, reviewer "Studio user", decision `accepted`), with DNA/brief prefilled from the snapshot and the review button enabled only when a claim with evidence is not yet accepted.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 60 OK; Robolectric `StudioFlowRobolectricTest` — 2/2 OK (DNA save, brief save, research review accept, and the four-round chain through treatment, Script, Scene Plan, then the Concept review stop).

### Belum
- Part 3 remains open end to end: the starter flow still requires the user to create the initial sources/claims/concept before the chain runs, inline review/approval of Script and Scene Plan artifacts is still button-based rather than editable, and production/render/preview gaps remain outside this slice.
- Physical-device acceptance (SKIP: no device), owner release signing (SKIP: secrets), and live provider/model acceptance (SKIP: credentials) remain open.

## 2026-12-27 — Part 3: starter flow prepares source, claim, and initial Concept with the agent

### Sudah
- `engine/creative_intelligence.py` `build_starter_workflow_prompt` checks the five starter fields (reference title, reference URL, claim, angle, script draft), lists the missing ones, and builds one bounded model prompt from Workspace DNA, Project title, Project brief, and user-supplied values. It returns `requires_agent: false` with no prompt when everything is supplied, and the prompt tells the model to use only real public source URLs and never invent URLs, quotes, or facts. `engine/bridge.py` exposes `creative.workflow.prepare_starter`.
- Android starter flow ("Simpan riset dan draf baru") now requires only studio name, project title, and project brief. Empty source, claim, angle, and script fields are filled by one agent call through `creative.workflow.prepare_starter`; user-entered values win, user-entered titles/angles/scripts are kept, and missing URL/claim fail with an explicit message. Without an agent or provider, the message tells the user to start the agent or fill the fields.
- If no exact excerpt is typed, the starter takes the first 300 characters of the captured source text as the evidence quote and adds it through `research.evidence.add`, so the claim gets a real source-backed excerpt. The starter also creates an initial Concept artifact (`artifact.create`, type `concept`) with the angle and brief beside the legacy planning draft.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 61 OK; Robolectric `StudioFlowRobolectricTest` — 3/3 OK (new `starterPrepsSourceClaimAndConceptWithAgent` covers the minimal-input starter through the fake Bridge and gateway).

### Belum
- The starter still needs a configured agent for missing fields; there is no offline fallback. Inline review editing of Script/Scene Plan, production/render/preview gaps, physical-device acceptance (SKIP: no device), release signing (SKIP: secrets), and live provider/model acceptance (SKIP: credentials) remain open.

## 2026-12-27 — Part 3: edit Concept, Script, and Scene Plan drafts inline from the workflow screen

### Sudah
- Android `StudioActivity` workflow panel now has an inline draft editor: "Muat Concept ke editor", "Muat Script ke editor", and "Muat Scene Plan ke editor" load the latest saved artifact data from the workflow snapshot as formatted JSON into one editor field; "Simpan perubahan draf" validates the JSON locally (object for Concept, list for Script/Scene Plan), sends `artifact.update`, and reloads the workflow with a visible note.
- Invalid JSON and wrong JSON shape fail before any Bridge call and stay visible in the workflow status. Editor load buttons enable only when the matching artifact and its data exist; the save button enables after a draft is loaded.
- Checks: Robolectric `StudioFlowRobolectricTest` — 3/3 OK, including loading and saving edited Script and Scene Plan drafts through the fake Bridge and a rejected invalid-JSON edit that sends no `artifact.update`.

### Belum
- The inline editor uses JSON text, not a field-by-field form. Script/Scene Plan approval still uses the existing status buttons after saving. Production/render/preview gaps, physical-device acceptance (SKIP: no device), release signing (SKIP: secrets), and live provider/model acceptance (SKIP: credentials) remain open.

## 2026-12-27 — Part 3: resume the saved workflow on Studio launch and after the starter

### Sudah
- Android `StudioActivity` now resumes the saved Workspace/Project workflow automatically when Studio opens with a saved Workspace and Project, without a manual "Muat Creative Workflow" tap. If the local Bridge is not ready yet, the load fails visibly and the existing load button stays available for retry.
- After the starter finishes saving the source-backed draft, it now loads the workflow snapshot automatically and shows the note "Starter selesai; jalankan langkah berikutnya." so the next step is visible at once.
- Checks: Robolectric `StudioFlowRobolectricTest` — 4/4 OK, including the new `studioResumesSavedWorkflowOnLaunch` (saved Workspace/Project in preferences, relaunch, snapshot text appears, next-step and editor buttons enabled).

### Belum
- The auto-resume does not retry by itself when the Bridge starts later; the user must tap "Muat Creative Workflow" in that case. JSON text editor, production/render/preview gaps, physical-device acceptance (SKIP: no device), release signing (SKIP: secrets), and live provider/model acceptance (SKIP: credentials) remain open.

## 2026-12-27 — Part 3: offline starter fallback without a configured agent

### Sudah
- `engine/creative_intelligence.py` `build_starter_workflow_fallback` derives missing starter values only from the Project brief and title: reference title from the user or Project title, empty source URL, claim and angle from brief sentences, script draft from the brief text, plus an explicit notice that the claim has no external evidence yet. It never calls a model and never invents a URL or fact. `engine/bridge.py` exposes `creative.workflow.starter_fallback`.
- Android starter flow now uses this fallback when a starter field is missing and the agent/provider is not configured, instead of failing. The fallback reference is saved as a local brief note (`source_type: other`, offline note, empty URL); capture is skipped when there is no URL, and in fallback mode a failed capture no longer stops the draft. The status says the draft was saved without an AI agent and that the claim has no external evidence; the workflow note tells the user to complete the source before the research review.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 62 OK; Robolectric `StudioFlowRobolectricTest` — 5/5 OK, including the new `starterFallsBackOfflineWithoutAgent` (no `prepare_starter` call, no capture or evidence call, offline note reference, claim/angle/Concept filled from the brief).

### Belum
- Offline fallback has no external evidence, so the research stage stays unverified until the user adds a real source URL and captures it. JSON text editor, production/render/preview gaps, physical-device acceptance (SKIP: no device), release signing (SKIP: secrets), and live provider/model acceptance (SKIP: credentials) remain open.

## 2026-12-27 — Part 3 gap check, resume retry fix, and progress recap

### Sudah
- Gap inspected on `main` at `5d14b09`: the saved workflow auto-load did not retry when the local Bridge became ready after Studio launch. `StudioActivity` now records the loaded Workspace/Project key and `checkHealth` re-runs the workflow load when the Bridge reports ready and the saved Workspace/Project has not been loaded yet. A failed load clears the key so a later health check retries; a successful load does not loop.
- Checks: Robolectric `StudioFlowRobolectricTest` — 6/6 OK, including the new `resumeRetriesWhenBridgeHealthBecomesReady` (auto-load fails while the Bridge returns an error, health becomes ready, the snapshot then loads without tapping "Muat Creative Workflow"). Python checks from the previous slice remain: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 62 OK.
- Part 3 recap based on source and test evidence: the Adaptive Creative Workflow now connects Workspace DNA, Project brief, research/evidence with user review, treatment, Concept, Script, and Scene Plan through a resumable workflow screen: snapshot of stages/next step/blockers/research/jobs; agent step prompts; one-click chain up to four rounds stopping at user review; inline DNA, brief, and research review actions; starter that fills source, claim, and initial Concept with an agent or an honest offline fallback; inline JSON draft editor for Concept/Script/Scene Plan; auto-resume on launch, after the starter, and when health becomes ready.
- Progress estimate updated to 80% overall (Part 3 target reached at code/test level): baseline 50%, Part 1 delivered (60%), Part 2 delivered (70%), Part 3 delivered (80%). Evidence is Python 62 OK, Robolectric StudioFlowRobolectricTest 6/6 OK, and CI `unit` success on the pushed commits. Next authorized batch: Part 4 (80% → 90%).

### Belum
- SKIP: physical-device acceptance (no device), live provider/model acceptance (no credentials), owner-signed release APK (no signing secrets). These are separate acceptance evidence and do not block other code work.
- Residual Part 3 limits: the draft editor is JSON text (no per-field form); the workflow always lists Script and Scene Plan stages and does not yet omit artifacts that do not apply to a content type; the offline fallback has no external evidence until a real source is added; Script/Scene Plan approval still uses status buttons after saving. Full-suite final checks and the product APK build remain reserved for the final Part 5 acceptance pass.

## 2026-12-27 — Part 4: bounded timeline draft preview (render, QC, verify, Android, MCP)

### Sudah
- `engine/render.py` `render_edit_project` accepts `preview` and `preview_duration_ms` (default 5000 ms, allowed 500–15000 ms). In preview mode it works on a copy of the timeline trimmed to the prefix: clips starting after the limit are dropped, the crossing clip is shortened with its source range, fades, boundary transitions, and a trailing outgoing transition clamped. Video preview resolution is capped at 640 px on the long side (aspect kept, even dimensions). The output asset is titled `Preview …` and the render record carries `preview: true`, `preview_duration_ms`, and a limitation note that it is a draft, not the final output. Audio-only deliverables support the same preview path.
- `engine/bridge.py` forwards `preview` and `preview_duration_ms` for `render.timeline`; capability `timeline_preview_render` is implemented and `integrated_timeline_preview_and_render` is now false in `not_implemented` (keyframes, multi-track gaps, and device acceptance remain open). `engine/cs_mcp_server.py` `cs.render_edit_timeline` exposes and validates the same preview fields.
- Android `LibraryActivity`: each Edit Project row has "Preview 5 dtk" beside "Render timeline". It calls `render.timeline` with `preview: true` and `preview_duration_ms: 5000`, verifies with `render.timeline.verify`, shows "Preview 5 dtk · QC … · verifikasi …" plus the new preview asset, and makes the preview the output for "Putar hasil render".
- Checks: `tests.test_timeline_render tests.test_bridge tests.test_cs_mcp_server` — 73 OK (new preview test covers truncation, source range, resolution cap, record flags, verify, and invalid duration rejection); Robolectric `LibraryScreenRobolectricTest` — 7/7 OK (editing scenario covers the preview button payload and status).

### Belum
- Preview is a bounded draft prefix, not full-timeline interactive playback; keyframes, ducking/loudness targets, drag/snapping/playhead interaction, and device acceptance stay open. Physical-device acceptance (SKIP: no device), live provider/model acceptance (SKIP: credentials), and owner-signed release APK (SKIP: secrets) remain open. Part 4 is still in progress at 80% overall until its remaining editing/composition gaps are delivered.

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

### Belum
- (Historical note for that commit; superseded by current status at top.) Android compile/Robolectric for the new LibraryActivity controls was not run locally (no JDK/Android toolchain). Current-head Android compile and Robolectric are **PASS** in Android workflow run `52204771931` on frozen commit `795314d`.
- Residual Part 4 limits: no drag/snapping/playhead gesture interaction (move is still position-based; still frame time is an explicit input); still/carousel do not composite overlay/text tracks; no masks, picture-in-picture presets, keyframed scale, keyframed text, safe-area guides; no render cancellation/retry queue; no channel panning/EQ/compression; single-asset create form still picks deliverable from the selected asset type (carousel/document are reached through the adaptive plan).
- SKIP: physical-device acceptance (no device), live provider/model acceptance (no credentials), owner-signed release APK (no signing secrets). Full-suite final checks and product APK build remain reserved for Part 5.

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

### Belum
- Android Kotlin changes (Studio handoff package controls, Library/Research persistence fallback, Edit Project and output recovery) were NOT compiled or run here: no JDK/Android toolchain in this environment. Robolectric fake handlers for the new handoff actions were added to `StudioFlowRobolectricTest`, but no new Robolectric scenario was run. The source-level assertions in `tests/test_android_runtime_scripts.py` pass.
- Owner instruction excludes large/full test suites and the product APK build from the 100% definition; neither was run in this batch. Final clean-install acceptance, product APK build from final verified `main`, and installation remain separate evidence.
- SKIP: physical-device acceptance (no device), live provider/model acceptance (no credentials), owner-signed release APK (no signing secrets).
- Residual product limits recorded earlier stay open: drag/snapping/playhead interaction, masks/PiP/keyframed scale/text, render cancellation, audio panning/EQ, platform connectors, remote publishing/upload.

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

### Belum
- Android Kotlin/Robolectric for the new Library controls was NOT compiled or run locally (no JDK/Android toolchain); GitHub Actions on `main` for commit `6ed2df5` passed Core tests (`52189665646`), Android diagnostic APK (`52189744968`, including Robolectric `testDebugUnitTest` and diagnostic APK), and Android runtime diagnostic APK (`52190415086`).
- Captions are text-derived with estimated timing; real speech recognition is not implemented (no ASR provider).
- Platform connectors and auto-publishing remain out of scope; delivery stays manual via handoff package.
- SKIP: physical-device acceptance (no device), live provider/model runs (no credentials), owner-signed release APK (no signing secrets).

### Progres
- Owner-scope product completion batch implemented, locally tested on `engine` + MCP, and verified by CI on `main` (Core tests + Android Robolectric/APK workflows) at commit `6ed2df5`.

## 28 December — Studio forms for Concept, Script, and Scene Plan

### Sudah
- `StudioActivity` has native forms for Concept, Script, and Scene Plan instead of requiring JSON editing. Forms load saved workflow artifacts automatically and save through `artifact.update`; a missing artifact is created with `artifact.create` (`script` links `concept_id`; `scene_plan` links `script_id`). Concept `custom_fields` and existing scene link/media fields are preserved on save.
- Script sections and scenes support add/remove rows from the UI. The existing JSON editor remains available as an advanced fallback.
- `StudioFlowRobolectricTest` adds update and create form tests; the fake workflow returns normalized Concept `custom_fields`.

### Belum
- Android Kotlin/Robolectric was not run locally (no JDK/Android toolchain). CI on `main` for commit `b9a526a`: Core tests run `52195285199` success; Android diagnostic APK run `52195387075` success (Robolectric `testDebugUnitTest` including the new form tests, diagnostic and product debug APK assembly); Android runtime diagnostic APK run `52195892295` success.
- SKIP: physical-device acceptance (no device), live provider/model runs (no credentials), owner-signed release APK (no signing secrets).

### Progres
- Studio draft editing no longer requires JSON for Concept, Script, or Scene Plan; verified by CI on `main` at commit `b9a526a`.
