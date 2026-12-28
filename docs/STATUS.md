> **Two-pass execution map:** Follow [ACTIVE_BATCH.md](ACTIVE_BATCH.md) as the single execution plan. Pass 1 completes and commits all product implementation and integration work. Pass 2 runs final software acceptance checks, then performs one product debug APK build from the exact frozen Pass 1 commit. A third pass means FAILED. This note defines the execution sequence; it does not claim either pass has been completed.

# CS-next — Current Status

**Current-main verification boundary:** Core workflow #962 passed 479 Python tests and Cybara smoke-harness syntax for commit `ccca70e18a64920661aa07bd61138ec18cd96136`, including scoped Editing MCP lifecycle/scope tests. Android workflow #302 compiled the app/test Kotlin sources, then failed one of six Robolectric tests (`galleryJobsMediaAndRenderControlsWorkAgainstTheBridgeContract`, `LibraryScreenRobolectricTest.kt:231`, `waitForText` timeout). The run did not proceed to the product APK steps. The Editing create/append/history/restore scenario was not the reported failure. No live device or Cybara Editing-tool acceptance is claimed.

**Branch reconciliation:** The divergent `feat/video-speed-render` branch is 92 commits ahead / 2 behind in Git history, but comparison of its source files against `main` found the Engine, Bridge, account-performance, render, agent-context, Android LibraryActivity, and account/media test implementation files identical. Its Robolectric test retains an outdated image-crop assertion; `main` contains the corrected video-crop assertion. Do not merge the feature branch blindly.

Historical CI/device entries below are evidence only for the exact earlier commits and environments named there; they must not be read as verification of the current `main` source head. For the latest deduplicated open-work list, use `WORK_INVENTORY.md`; for product requirements, use `PRODUCT_SPECIFICATION.md`.
## Previously verified capabilities (earlier source snapshots)

Android workflow #123 also passed diagnostic APK assembly, Robolectric product-manifest screen tests, and product debug APK upload. The historical release-variant artifact used the debug signing fallback. Current source removes that fallback; new release packaging is blocked without owner signing secrets. Artifacts are GitHub Actions build outputs; they have not been installed or exercised on the target phone.

## NOT VERIFIED (historical device-specific checks; excluded from owner scope)

- Installing and running the product APK on the Xiaomi M2012K11AG (ARM64).
- Provisioning from the product app (Debian ARM64/PRoot, CS engine, Cybara ARM64) and its resource use.
- Studio provider/MCP controls, agent chat, and the new "Periksa status MCP" check on device.
- Gallery/Jobs/Media screens, Content approval flow, archive Open/Share, real FFmpeg rendering inside the Debian guest.
- Visual acceptance of Workspace/Project/Studio/Research/Library screens.
- Release acceptance on a clean install (`PRODUCT_ACCEPTANCE.md` scenarios that need a person and the device).
- Core #727 later passed the locator/interpretation validation regression set; that historical result remains tied to commit `c1e6afe4`.

## Implemented capabilities (source)

- Engine: Workspace/DNA, Project, Workspace reference/media/Knowledge libraries, Project links, Gallery index, Content, Publication records, Jobs/worker, Planning/Artifacts, Research (discovery, text capture, evidence, review, assessment), Runtime settings, text export, archive (ZIP) export, media render (`image_scale`, `image_crop`, `video_trim`, `video_speed`, `video_crop`) with operation-specific QC, manual publication handoff.
- Reference media preparation: authorized direct image/video/audio URL acquisition with the pinned SSRF-aware transport; MIME/signature validation; FFprobe metadata; decoded image previews; video scene-change timestamps and extracted frames; bounded audio proxies; source hashes/provenance and persisted capture attempts; Bridge action `reference.capture_media`; MCP tool `cs.inspect_reference_media` returns actual image/audio content blocks and a ten-minute single-use inspection token; the scoped `cs.save_reference_media_analysis` tool requires that token and persists the completed result.
- Bridge: authenticated loopback API with allowlisted actions, capabilities, media/export download (including `archive.zip`), `render.create`/`render.verify`, `export.create_archive`/`export.verify_archive`.
- Android: product Compose shell (`ProductShellActivity`), `StudioActivity` (draft, research, discovery, provider/MCP, chat, explicit saved-reference multimodal analysis action with canonical Bridge save verification, Content approval, text export, archive export, publication handoff), `LibraryActivity` (Gallery/Jobs/Media plus initial Editing Project create, sequential clip append, list, and revision restore), `ResearchActivity`, shared `RuntimeSetup` provisioning, `CybaraConfiguration`, `CsBridgeClient` with streaming download. The Editing UI source is not yet compiled or exercised.
- Not implemented / not verified: real provider/model semantic inspection of image/audio blocks, social-platform media connectors, and richer Android Reference analysis visualization. A basic Reference media-preparation and saved-analysis surface exists. The source now prepares and exposes actual media inputs, enforces inspect-before-save with a same-reference single-use token, provides a bounded save operation for the nine-section result, configures the registered agent with the inspect → analyze → save sequence, and displays the persisted result in Studio. Synthetic transport tests do not prove that a real model has seen/heard or semantically interpreted media. Remote publishing/upload, scheduling, and automatic paid inference also remain unavailable.

- Canonical product requirements are consolidated in `docs/PRODUCT_SPECIFICATION.md`; agents are required to read it. The agent context now explicitly forbids claiming multimodal inspection from transcript/metadata alone.
- **PARTIALLY IMPLEMENTED IN SOURCE / NOT VERIFIED END-TO-END:** direct media URL acquisition, file validation, actual image decode, video frame/audio extraction, timestamp/provenance persistence, and MCP image/audio payload delivery. Semantic model inspection, platform-page connectors, product-app end-to-end integration, live semantic model interpretation, and device UI acceptance remain open. The diagnostic Cybara/provider path itself passed on-device in .agent4. Structured analysis persistence is implemented in source but its live agent invocation is not yet verified. See `docs/WORK_INVENTORY.md` items F1–F2.

## Next action

## 25 December implementation update

The semantic-save endpoint now structurally requires original-media locators for descriptive visual/audio/timeline observations and supporting evidence for interpretation claims. This reduces untraceable output but does not prove model perception or claim truth. Core #725 passed all 444 tests and shell syntax after the test fixtures were corrected. The cited Core/Android workflow statuses are historical and apply only to their named commits. The later .agent4 diagnostic runtime proof does not establish product-app acceptance.

**Multimodal locator validation update (25 Dec):** Core #748 passed the complete suite and Cybara/jq acceptance checks. Locator timestamps are now bounded to the source's supported 0–600 second duration; malformed, negative, oversized, out-of-range, and empty-ID locators are rejected. Interpretation claims require non-empty evidence. Android workflow #139 was in progress at the time of that historical note; later workflow #142 produced a product debug APK for its named source commit. Neither result verifies the current documentation/source snapshot.

## Adaptive creative treatment — source implementation (25 Dec 2026)

- Added Project-scoped creative treatment prompt preparation using Workspace DNA, Project brief, reference evidence and modality coverage, research evidence, available assets, and constraints.
- Added structured treatment validation with five independent media axes and bounded scene/beat fields, durations, asset requirements, and research evidence IDs.
- Added persistence as a versioned Project Concept artifact. Saving does not approve the Concept or mutate Core DNA.
- Exposed Bridge actions `creative.treatment.prepare`, `creative.treatment.validate`, and `creative.treatment.save`; exposed scoped MCP tools `cs.prepare_creative_treatment` and `cs.save_creative_treatment`.
- Updated the Cybara agent registration prompt, MCP contract expectations, product specification, and integration/inventory records.
- **Not tested:** no tests/builds/device checks were run, by explicit instruction. This does not complete script/storyboard lineage, asset-to-scene production, editing, multimodal timing, final QC, or performance learning.

- Reference pattern learning: cross-reference synthesis prompt and candidate Workspace Knowledge persistence are implemented in source. Techniques retain source IDs, evidence locators, confidence, use conditions, adaptation rules and anti-patterns; they remain candidates until review. MCP catalog now contains 16 scoped tools. Not tested by explicit instruction.

- Script and Scene Plan persistence: scoped `cs.save_creative_artifact` creates Script/Scene Plan artifacts; Scene Plans pin Script ID/version. Scene Plans now accept linked media asset IDs, structured media requirements, rights constraints, audio/editing direction, and transitions. Adaptive treatment scenes carry asset requirements into this schema. Not tested by explicit instruction; media discovery/acquisition, license verification and editing remain open.

## Editing scope correction — 25 Dec 2026

The current render implementation is a bounded set of operations (image scale/crop; video trim/speed/crop) with operation-specific validation. It is not a full editing system. The product requirement is expanded and clarified in `PRODUCT_SPECIFICATION.md` §11, with explicit acceptance scenarios in `PRODUCT_ACCEPTANCE.md` §5. The integrated editing workflow remains OPEN: multi-track assembly, non-destructive edit model, clip/track operations, compositing/layers, captions/overlays, transitions, keyframed motion, audio mixing/synchronization, preview/render parity, revision recovery, adaptive editing, and output-specific QC/export. Existing individual operations retain their accurate source/test/device status; this documentation change does not upgrade any implementation status. No tests, builds, or device checks were run for this documentation update.

## 25 December — Editing implementation resumed

## 25 December — Scoped Editing MCP integration and focused verification

- Added six Project-allowlisted MCP operations for Edit Project create/list/get/update, revision listing, and revision restore. The Cybara agent prompt now explains how to persist edit decisions and explicitly prohibits claiming that sequence persistence equals preview, render, or export.
- Updated the Cybara MCP contract to expect all 24 scoped tools and added tests for the editing lifecycle and out-of-scope Project rejection.
- Fixed the Python schema booleans and corrected dispatch placement after the first CI run exposed import/runtime failures. Updated the safety test to allow explicitly scoped domain writes while still forbidding shell/filesystem tools.
- **Core #962: PASS — 479 tests, 1 skipped; Cybara smoke-harness shell syntax PASS** for commit `ccca70e18a64920661aa07bd61138ec18cd96136`.
- The MCP contract script was updated but has not yet been run against a live Cybara gateway. Editing MCP operations are source-integrated, not yet device-verified.
- The Android Editing UI still supports only create, sequential clip append, project listing, and revision restore. Full clip manipulation, timeline preview/render, audio mixing, compositing, and output-specific QC/export remain OPEN.

## Android screen-test finding and build-order correction — 25 December 2026

- The automatically triggered Android workflow #302 compiled Kotlin app and test sources, then reported **1 failed / 5 passed** Robolectric tests. Failure: `LibraryScreenRobolectricTest.galleryJobsMediaAndRenderControlsWorkAgainstTheBridgeContract`, at the shared `waitForText` timeout helper (line 231). The old workflow did not upload its XML report, so the exact missing UI text is not yet confirmed.
- The product APK assembly steps were not reached after the failing Robolectric task. A new sequential Android workflow #317 is now running the same screen suite before any APK assembly; result pending. The earlier diagnostic debug assembly step ran before tests under the old workflow ordering; its artifact was not uploaded after failure.
- Corrected the CI sequence: Core tests → Android JVM/Robolectric tests → diagnostic/product APK assembly. Runtime-diagnostic APK is now chained after successful completion of the Android workflow. Build workflows only use the latest main-branch source snapshot after successful tests; manual dispatch remains an explicit override. Test reports are uploaded if the Android screen suite fails.
- The next Android run must capture the failure report if the same screen test still fails. Do not mark Android editing UI acceptance complete until the screen suite passes and product behavior is reviewed.

## 26 December — Bounded timeline sequence render and Android JVM verification

## 26 December — Timeline audio mix

## 26 December — Timeline clip and track operations

## 26 December — Timeline audio gain, fade, and peak QC

## 26 December — Scoped MCP timeline editing tools

- Added seven scoped MCP tools for split, trim/ripple, move/reorder, remove, add track, update track, and update clip audio/title/notes. They use existing revisioned Engine operations and enforce the explicit Workspace/Project allowlist.
- Added schema/server-side validation and regression coverage for tool discovery, dispatch, and invalid split/gain inputs.
- Commit: `423678335b45a28b46d6f59f13aea88151fa7977`. The first two CI attempts exposed and then narrowed integration defects; both were fixed. Core CI run `51955421641` passed for commit `7e3b675` (unit suite and Cybara smoke-harness syntax).

## 26 December — Part 1 delivered: timeline visual compositing, text/caption layers, MCP render tools

- Engine `editing.py`: validated visual property sets for media overlays (`scale` 0.05–1, `x`/`y`/`opacity` 0–1) and text clips (`text` required, `font_size` 8–300, `font_color`/`box_color` #RRGGBB, `box`, `align`, `x`, `y`, `opacity`); unknown/irrelevant properties per clip type are rejected. New revisioned `add_edit_clip` appends a clip to a compatible, unlocked track with overlap rejection. `update_edit_clip` accepts a `properties` patch (null removes a key, text cannot be removed).
- Engine `render.py`: `render.timeline` now uses the lowest-order enabled video/image track as the contiguous base and composites higher enabled visual tracks: image/graphic/video overlay clips (scaled relative to output width, positioned by normalized x/y, alpha via opacity, timed by `start_ms`/`duration_ms`, video trimmed from `source_in_ms`) and text/caption clips rendered as timed ASS subtitles (per-clip font size/color/box/align/position/opacity, text limited to 500 characters without `{ } \`). Base video audio and audio tracks are mixed as before; overlay video audio is not mixed. QC and render records report `visual_track_count`, `overlay_count`, `text_count`, and per-layer `overlays` metadata; `render.timeline.verify` returns the same counts.
- Bridge: `editing.clip.add` allowlisted and dispatched; `editing.clip.update` forwards `properties`; capabilities `timeline_visual_compositing` and `timeline_text_overlays` added. `integrated_timeline_preview_and_render` remains not implemented (no preview, transitions, or keyframes).
- Scoped MCP: added `cs.add_edit_clip`, `cs.render_edit_timeline`, and `cs.verify_edit_timeline_render` (34 scoped tools total); `cs.update_edit_clip` accepts `properties`. Schemas and server-side validation cover clip types, media `asset_id`, durations, property objects, and render dimensions. Cybara MCP contract script expectation updated to 34 tools.
- Android `LibraryActivity`: Editing Project timeline now has text/caption layer fields and "Tambah teks ke timeline", media overlay fields and "Tambah overlay media" (selected video/image), selected-clip visual/text property editing via "Simpan properti lapisan", and render status shows overlay/text counts. Robolectric fake-Bridge handler and a new UI test scenario were added. Runtime rootfs provisioning now installs `fonts-dejavu-core` so text rendering has fonts.
- Local verification (this environment, Python standard library): `tests.test_editing`, `tests.test_timeline_render`, `tests.test_cs_mcp_server`, `tests.test_bridge`, `tests.test_cybara_extensions` — 89 tests pass; includes a real-FFmpeg composite render of a base video with an image overlay where blue overlay pixels and red base pixels are present in the output frame. Text ASS document generation and its filter-graph wiring are covered by tests; the real-FFmpeg text render test is skipped here because this VM has no fontconfig fonts. Shell syntax checks for the changed Cybara/rootfs scripts were not run separately.

### Sudah (Part 1)
- Multi-track timeline visual compositing with media overlays and timed text/caption layers in `render.timeline`, with QC counts and stored overlay metadata.
- Revisioned clip add/update operations for overlay/text properties through Engine, Bridge, MCP (34 scoped tools), and Android Editing Project UI.
- MCP tools for timeline render and verification.

## 26 December — Part 2 delivered: timeline transitions

## 26 December — Scene Plan build, audio-only render, and Android output playback

## 27 December — Part 3: adaptive creative workflow snapshot with research, stages, and agent jobs

## 27 December — Part 3: run the next workflow step with the agent

## 27 December — Part 3: automatic treatment → Script → Scene Plan chain with inline DNA, brief, and research review actions

## 27 December — Part 3: starter flow prepares source, claim, and initial Concept with the agent

## 27 December — Part 3: edit Concept, Script, and Scene Plan drafts inline from the workflow screen

## 27 December — Part 3: resume the saved workflow on Studio launch and after the starter

## 27 December — Part 3: offline starter fallback without a configured agent

## 27 December — Part 3 delivered (80%): gap check and resume retry

## 27 December — Part 4 (in progress): bounded timeline draft preview

- `render.timeline` now accepts `preview` and `preview_duration_ms` (default 5000 ms, range 500–15000 ms): it trims a copy of the timeline to the prefix, clamps source ranges, fades, and transitions, caps video dimension at 640 px, labels the asset and record as preview, and still runs QC and verification. Audio deliverables use the same preview path.
- Bridge capability `timeline_preview_render` is implemented; `integrated_timeline_preview_and_render` is no longer marked not implemented. MCP `cs.render_edit_timeline` exposes `preview` and `preview_duration_ms`.
- Android Library adds "Preview 5 dtk" per Edit Project; status shows "Preview 5 dtk · QC … · verifikasi …" and the preview asset becomes the output for "Putar hasil render".
- Checks: `tests.test_timeline_render tests.test_bridge tests.test_cs_mcp_server` — 73 OK; Robolectric `LibraryScreenRobolectricTest` — 7/7 OK.
- Current position: Part 4 in progress (80% overall, target 90%). Still open: full interactive preview, keyframes, ducking/loudness targets, drag/snapping/playhead, device/live-provider/signing SKIP.

## 27 December — Part 4 (in progress): keyframes, ducking, loudness target

## 27 December — Part 4 delivered (90%): revision comparison, adaptive edit plan, still/carousel/document output

## 27 December — Part 5 delivered (100% under owner scope): publication handoff package and cross-screen recovery

## 27 December — Follow-up (idea #2): runtime resilience without device testing

## 27 December — Product completion: render queue, platform variants, captions, still/carousel overlays

## 28 December — Studio forms for Concept, Script, and Scene Plan

## Owner scope clarification (28 December 2026)
