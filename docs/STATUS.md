> **Two-pass execution map:** Follow [ACTIVE_BATCH.md](ACTIVE_BATCH.md) as the single execution plan. Pass 1 completes and commits all product implementation and integration work. Pass 2 runs final software acceptance checks, then performs one product debug APK build from the exact frozen Pass 1 commit. A third pass means FAILED. This note defines the execution sequence; it does not claim either pass has been completed.

# CS-next — Current Status

**Snapshot:** 28 December 2026 · **Pass 1/Pass 2 verified+build source commit:** `795314d` · **Current `main` HEAD:** `1ab0cf5` (adds Android Studio accordion UX improvement and makes UI/UX explicitly part of overall progress) · **Audited baseline:** `67970ce6b3e0cda3a20586b986a6276dfa50d357` · **Pass 1 disposition matrix:** [PASS1_DISPOSITION_MATRIX.md](PASS1_DISPOSITION_MATRIX.md).
**Repository:** `vinzhy80/CS-next` · canonical integration branch: `main`

> **UI/UX progress update (28 December 2026):** UI/UX is part of the same overall 0–100% product-completion assessment; it is not optional polish or excluded from progress. Recent Android UI work includes the Workspace/Project shell, focused Research tabs, compact Library tabs, clearer creation actions, and a single-open accordion in Studio (`4fade7a`). The Studio screen still uses legacy Android View widgets; the accordion reduces simultaneous on-screen complexity but does not constitute a full Compose redesign. The latest Core tests workflow for `4fade7a` is still in progress (`52214809793`); no current-HEAD product APK build or visual acceptance is verified. Earlier build/test evidence below remains tied to its named historical commits.

## Canonical two-pass status (single source for status wording)

Verification status and product-capability status are separate. Do not read one as contradicting the other.

- **Pass 1 implementation — CLOSED for in-scope executable source:** all Product Specification §§1–21 dispositions, acceptance cases A–K, and inventory A–H are recorded in the matrix. Gap closure added Workspace asset rights review (engine, Bridge, Android Library UI), Wikimedia Commons video footage candidate search (Bridge + MCP), PDF per-page text extraction with explicit unextracted-page reporting, Android Studio three-option question UI, and original logo resources. Source frozen at `795314d`; later commits are evidence-only documentation. Focused local test run: 148 tests OK.
- **Pass 1 full product sign-off — INCOMPLETE (external capability limits only):** three required capabilities remain unresolved because the capability or credentials are unavailable: live provider/model semantic multimodal inspection (**SKIP** — no provider credentials in the local/CI environment; a real verification path now exists, see below); PDF visual/OCR extraction for image-based pages (**NOT IMPLEMENTED**); full interactive preview (**partial** — bounded prefix render only). No in-scope source regression, placeholder success path, or uncommitted fix remains.
- **Pass 2 final verification on frozen `795314d` — PASS:** GitHub Actions Core tests run `52204693384` **PASS** (full Python suite + Cybara/runtime shell syntax checks). Android diagnostic APK run `52204771931` **PASS** (Gradle Kotlin compile, Robolectric `testDebugUnitTest`, diagnostic APK, and product debug APK).
- **Product debug APK build (once, same commit) — PASS:** artifact `cs-next-product-debug`, artifact ID `18014147105`, size 39,756,499 bytes, archive SHA-256 `836e7ec127c97f25b4ae46a16dac9cf24507ef3aba2ebf7cf9382f5a2efc1aec`, workflow run `52204771931`, source commit `795314d`, expires 2027-01-11. Download: https://api.github.com/repos/vinzhy80/CS-next/actions/artifacts/18014147105/zip (GitHub authentication may be required). The APK is a personal-use debug build; it was not installed or exercised on a device.
- **Post-build verification-harness commit `58e5eca` — Core tests PASS:** Core tests run `52207049327` PASS for `58e5eca` (includes the new multimodal provider verification tests; live provider test SKIPPED with clear SKIP reason because no credentials exist). Local full suite: 595 tests OK, 1 skipped. This commit adds `engine/multimodal_verification.py`, its test, a manual workflow, and docs; it does not change product behavior or the APK evidence above.
- **Outcome under `docs/ACTIVE_BATCH.md`:** **FAILED / INCOMPLETE** for full-product success because Pass 1 required items remain unresolved; Pass 2 applicable checks and the one product debug APK build both **PASS**. Physical-device testing and release signing remain excluded from owner scope.

**Historical verification boundary (superseded for current source by the record above):** Core workflow #962 passed 479 Python tests and Cybara smoke-harness syntax for commit `ccca70e18a64920661aa07bd61138ec18cd96136`. Android workflow #302 compiled Kotlin sources, then failed one Robolectric test (`LibraryScreenRobolectricTest.kt:231`, `waitForText` timeout); it did not reach product APK steps. That failure belongs to that older commit only and is not the current status.

## Live multimodal provider verification path

A real, opt-in semantic verification path exists: `python3 -m engine.multimodal_verification` and test `tests/test_multimodal_provider_verification.py` (also runnable manually via GitHub workflow `.github/workflows/multimodal-verification.yml`). It generates a test PNG (red square on white) and a test WAV (440 Hz tone), sends them as OpenAI-compatible `image_url` and `input_audio` content blocks to the configured provider, and checks that the model's answers describe the red square and continuous tone.

- **With credentials:** set `CSNEXT_MULTIMODAL_VERIFY_PROVIDER` (`openrouter`, `groq`, `google`, `z.ai`, `kilo`, or `custom`), `CSNEXT_MULTIMODAL_VERIFY_MODEL`, and `CSNEXT_MULTIMODAL_VERIFY_API_KEY` (optional for `kilo` anonymous free models; custom also needs `CSNEXT_MULTIMODAL_VERIFY_BASE_URL`). Models not confirmed free require explicit `CSNEXT_MULTIMODAL_VERIFY_ALLOW_PAID=1`. Result states: `PASS` (image + audio), `PARTIAL` (image verified; audio provider-rejected/disabled), `FAIL`, `SKIP`.
- **Without credentials (current local/CI state):** CLI prints JSON with `"state": "SKIP"` and exit code 77; the live unittest is reported as **skipped** with the reason and required env var names. It is not counted as PASS.
- **GitHub workflow:** manual `workflow_dispatch`; it reads the repository secret `CSNEXT_MULTIMODAL_VERIFY_API_KEY`. If the secret or inputs are missing, the run summary says **SKIP**.
- This harness verifies external provider perception only. Product-side semantic inspection remains listed in Bridge `not_implemented` until a live run actually passes with credentials.

**Branch reconciliation:** The divergent `feat/video-speed-render` branch is 92 commits ahead / 2 behind in Git history, but comparison of its source files against `main` found the Engine, Bridge, account-performance, render, agent-context, Android LibraryActivity, and account/media test implementation files identical. Its Robolectric test retains an outdated image-crop assertion; `main` contains the corrected video-crop assertion. Do not merge the feature branch blindly.

Historical CI/device entries below are evidence only for the exact earlier commits and environments named there; they must not be read as verification of the current `main` source head. For the latest deduplicated open-work list, use `WORK_INVENTORY.md`; for product requirements, use `PRODUCT_SPECIFICATION.md`.
## Previously verified capabilities (earlier source snapshots)

| Area | Result | Evidence |
|---|---|---|
| Python test suite | **PASS** — Core run #723 passed 444 tests and Cybara shell syntax check on `ffe8f2f1`. Locator-validation code commit `b14a4cf7` initially failed Core #724 because two stale-token test fixtures lacked the newly required locators; the fixtures were corrected in `c2bfbbc9`, and Core #725 passed all 444 tests plus shell syntax. Follow-up interpretation-evidence regression test passed in Core #727 (445 tests). | [Core run #723](https://github.com/vinzhy80/CS-next/actions/runs/51643188266) |
| Real FFmpeg render | **PASS** | `tests/test_release_acceptance.py::test_real_ffmpeg_image_scale_when_available` runs a real FFmpeg image scale and `render.verify` |
| Machine acceptance scenarios | **PASS** (Bridged) | `tests/test_release_acceptance.py`: scenarios 1–11 at the authenticated Bridge/engine level except provider-network and physical-device parts |
| Diagnostic APK build | **PASS** | Gradle 8.7 + AGP 8.5.1 + JDK 17, `:app:assembleDebug`, SHA-256 `4466b56cad523635393cc83d7bb190370b414025350dd1ad61279d68fcfac980` (39.7 MB, includes bootstrap asset) |
| Product APK build | **PASS** | `-PproductBuild=true`, package `app.csnext.product`, version `0.2.0`, label `CS-next`, ProductShellActivity enabled and MainActivity disabled (checked with `aapt2 dump xmltree`), SHA-256 `ed633e17a0013ad2918ecb38c40548b1d86b0dbb0d1b24876ec6c8d963d43aff` |
| Debian rootfs install script | **PASS** (syntax) | `bash -n spikes/android-runtime/install-debian-rootfs.sh`, includes `ffmpeg`/`ffprobe` |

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
- Android: product Compose shell (`ProductShellActivity`), `StudioActivity` (workflow forms, draft, research, discovery, provider/MCP, chat with question-choice actions, saved-reference multimodal analysis action, Content approval, text export, archive export, publication handoff), `LibraryActivity` (Gallery/Jobs/Media, Workspace media rights review, Editing Project and timeline controls, render/queue/variants/captions), `ResearchActivity`, shared `RuntimeSetup` provisioning, `CybaraConfiguration`, `CsBridgeClient` with streaming download. Kotlin compile and Robolectric screen tests passed in Android workflow run `52204771931` for source commit `795314d`.
- Not implemented in the product / verification SKIP until credentials exist: real provider/model semantic inspection of image/audio blocks (external verification harness added: `engine/multimodal_verification.py`), social-platform media connectors, and richer Android Reference analysis visualization. A basic Reference media-preparation and saved-analysis surface exists. The source now prepares and exposes actual media inputs, enforces inspect-before-save with a same-reference single-use token, provides a bounded save operation for the nine-section result, configures the registered agent with the inspect → analyze → save sequence, and displays the persisted result in Studio. Synthetic transport tests do not prove that a real model has seen/heard or semantically interpreted media. Remote publishing/upload, scheduling, and automatic paid inference also remain unavailable.


- Canonical product requirements are consolidated in `docs/PRODUCT_SPECIFICATION.md`; agents are required to read it. The agent context now explicitly forbids claiming multimodal inspection from transcript/metadata alone.
- **Media preparation and delivery — implemented and Python-tested; live semantic inspection SKIP (no credentials; harness path added):** direct media URL acquisition, file validation, actual image decode, video frame/audio extraction, timestamp/provenance persistence, and MCP image/audio payload delivery are implemented with tests. Live model semantic interpretation (actual image/audio understanding by a provider) is not run here and is marked **SKIP**; `engine/multimodal_verification.py` runs that check when credentials are supplied. Platform-page connectors remain unavailable. Structured analysis save with inspect token and locator validation is implemented and tested; live agent invocation through Cybara is not verified. See `docs/WORK_INVENTORY.md` and `docs/PASS1_DISPOSITION_MATRIX.md`.

## Next action

Core test runs #637–#644 passed, including inspection-token enforcement and media-metadata preservation. Android workflow #123 passed diagnostic, Robolectric, product debug, and product release-variant build/upload. The previously uploaded release-variant APK is debug-signed; current source now blocks unsigned release packaging. The remaining multimodal acceptance is a live provider-backed `spikes/cybara/run-agent-check.sh` using a prepared `CS_REFERENCE_ID`; verify that a multimodal-capable model actually inspects the original visual/audio payload and that saved claims match the original media. Product-app target-device acceptance is a separate open item. Synthetic tests and successful APK assembly do not satisfy this gate.


## 25 December implementation update

The semantic-save endpoint now structurally requires original-media locators for descriptive visual/audio/timeline observations and supporting evidence for interpretation claims. This reduces untraceable output but does not prove model perception or claim truth. Core #725 passed all 444 tests and shell syntax after the test fixtures were corrected. The cited Core/Android workflow statuses are historical and apply only to their named commits. The later .agent4 diagnostic runtime proof does not establish product-app acceptance.


**Release-signing status:** a release-variant APK exists, but it is signed with the debug key under the current Gradle fallback. A properly signed owner release build requires a dedicated release keystore and credentials supplied through secure build secrets; none are configured in this workflow. Do not distribute the current artifact as an official release.


**Core verification update:** run #727 passed **445 tests** and the Cybara smoke-harness syntax check for commit `c1e6afe4`. This includes original-media locator enforcement and interpretation-evidence validation. Later Android workflows and release-signing source changes supersede this intermediate #124 status; see the current evidence summary at the top of this file and READINESS_ASSESSMENT.md.


## 25 December — Release signing hardening

The Android Gradle release variant no longer falls back to the public debug signing key. `packageRelease` tasks depend on `verifyReleaseSigning`, which requires the owner keystore file, store password, alias, and key password. The Android CI workflow now creates/uploads a release APK only when all four owner-controlled GitHub secrets are configured; otherwise it skips release packaging and explicitly tests that `assembleRelease` fails closed. Product debug APK remains available for private testing. Workflow runs #125/#126 are verifying this change; do not mark it CI-verified until the relevant latest run completes.


**Latest signing-source state (25 Dec):** Gradle now fails closed for release packaging; Android CI only creates a release artifact when the owner supplies `CSNEXT_RELEASE_KEYSTORE_BASE64`, `CSNEXT_RELEASE_STORE_PASSWORD`, `CSNEXT_RELEASE_KEY_ALIAS`, and `CSNEXT_RELEASE_KEY_PASSWORD`. Without them, CI builds the product debug APK, skips release upload, and asserts that `assembleRelease` is rejected. Commits `55562e72`, `15d74d50`, `24e13232`, `3afd3d6b`. Android #125–#127 exposed a Gradle scope regression; the top-level declaration was corrected in `3afd3d6b`. #128 is pending verification. Historical debug-signed release artifact must not be distributed.


**Multimodal locator validation update (25 Dec):** Core #748 passed the complete suite and Cybara/jq acceptance checks. Locator timestamps are now bounded to the source's supported 0–600 second duration; malformed, negative, oversized, out-of-range, and empty-ID locators are rejected. Interpretation claims require non-empty evidence. Android workflow #139 was in progress at the time of that historical note; later workflow #142 produced a product debug APK for its named source commit. Neither result verifies the current documentation/source snapshot.


**Current test APK (25 Dec):** Product debug APK built from commit `2fe65c47` in Android workflow #139; Robolectric product screen tests passed. GitHub artifact `cs-next-product-debug` (ID `17792817195`) ZIP SHA-256 `2b634ae11029f32fad104180f29d45b0bb0fcbabeeb398bb2c3472861da2e156`. Extracted APK SHA-256 `45caa053638db7558996520a646325b14384089ff9e3207d8a43ddd44f2d5c63`. This is a private-test/debug-signed APK. It predates the final 0–600 second timestamp bound and matching jq validator; do not treat it as the current-source test APK. Android #142 is rebuilding the accumulated current source. Proper owner-signed release remains unavailable until owner keystore secrets are configured. Physical-device acceptance and live provider semantic inspection remain open.


**Current-source product APK (25 Dec):** Android #142 passed diagnostic assembly, Robolectric product screen tests, product debug APK assembly and upload. Artifact ID `17793581244`, ZIP SHA-256 `4b5f04f5a22f394d622b1e3ff421f6269892e9153ac6c47682f7f630409c537e`; extracted APK SHA-256 `b30df6fc345e51862ca25c07fc9fd2ef05ef276abe838e0acc4952773e4272b4`. Includes the final 0–600 second locator validation and matching Cybara jq acceptance validator. Debug-signed/private-test only. Device acceptance and live provider semantic inspection remain open. Android #142's final negative release-signing assertion was still in progress at the last historical poll; the same guard had passed #128. This is not a current-head workflow status.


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

- Source inspection confirmed `engine/editing.py` and Bridge lifecycle operations already provide a Project-scoped, revisioned Edit Project model with typed tracks/clips, keyframes, transition metadata, and revision restore.
- Added focused Python coverage in `tests/test_editing.py` (commit `c7f49411`) for persistence, multi-track data, revision restore, scope validation, invalid input, archive behavior, and Bridge dispatch. **NOT RUN.**
- Added initial Android `LibraryActivity` Editing Project UI (commits `fa089552`, `07e91791`): create a one-clip Edit Project from linked video/image/audio media, append selected media sequentially to a compatible track, list projects, inspect revisions, and restore a revision.
- Added a Robolectric test for create → append → revision history → restore (commits `08cccab7`, `b82f0b47`). **NOT RUN.** No Kotlin compile or APK build has been performed for these changes.
- This is a partial editing workflow. Interactive clip manipulation, timeline preview/render, transitions/keyframes execution, compositing, audio mixing, output-specific QC, and device acceptance remain open.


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

- `render.timeline` / `render.timeline.verify` added (see `WORK_INVENTORY.md` B5). The renderer consumes one contiguous enabled video/image track of a `video` Edit Project, trims video clips from `source_in_ms`, scales/pads to target dimensions, concatenates to MP4 without audio, runs QC (dimensions, duration vs timeline, clip count, checksum), imports the output as a new video asset, and reports revision staleness on verify.
- Still `not_implemented`: preview, audio/mixing, transitions/keyframes, multi-track compositing, split/reorder UI, MCP tool for timeline render.
- Local verification on commit after `a0b9966` (source fix `a0b9966` pushed to `main`):
  - Python: `tests.test_timeline_render`, `test_editing`, `test_media_production`, `test_bridge` — 45 tests pass, including one real-FFmpeg two-clip render (160x90, 2.0 s, video-only).
  - Android (JDK 17, SDK 34, Gradle 8.7, product flags): `:app:testDebugUnitTest` (all 7 JVM/Robolectric tests) passes; product debug APK assembles (`-PproductBuild=true`).
- Not verified on a physical device. CI status for the new commits was not checked when this note was written.

## 26 December — Timeline audio mix

- `render.timeline` now mixes audio from video clips that have sound and from enabled, unmuted audio-track clips (trim, delay to `start_ms`, 48 kHz stereo, `amix=normalize=0`, pad/trim to timeline duration, AAC 128 kbps). Muted visual track suppresses clip audio; muted/disabled audio tracks are skipped.
- QC reports `has_audio`, `audio_expected`, `audio_source_count`, `audio_codec` and fails if audio is expected but missing. Record stores `audio_included` and `audio_sources`; `render.timeline.verify` returns the same audio fields. Android status shows audio codec and source count or "tanpa audio".
- Local checks: `tests.test_timeline_render` 10 tests pass, including a real-FFmpeg render with one video clip with sound + one audio-track clip (AAC output, ~2.0 s, `audio_source_count=2`). Android `LibraryScreenRobolectricTest` 4 tests pass. Physical-device acceptance, gain/fades/ducking, loudness QC, and preview remain open.

## 26 December — Timeline clip and track operations

- `engine/editing.py` and `engine/bridge.py` now expose revisioned timeline operations: split clip, trim clip (duration/source-in with optional ripple), move/reorder clip within a track or to a compatible track, remove clip (ripple), add empty track, and update track name/enabled/muted/locked. Locked tracks and archived projects reject edits; clip-track compatibility is enforced. Capabilities `timeline_clip_operations` and `timeline_track_management` added.
- Android `LibraryActivity` Editing Project has "Kelola timeline": tracks with Mute/Unmute, Lock/Unlock, "Pindah ke sini"; clips with select, Mundur/Maju, Split, Potong clip, Hapus clip; add empty track by type.
- Local checks: `tests.test_editing` + `tests.test_timeline_render` — 20 tests pass. Android `LibraryScreenRobolectricTest` — 5 tests pass (new timeline clip/track scenario included). Not verified on a physical device. Preview, drag/snapping/playhead, transitions/keyframes, multi-track compositing, audio gain/fades/loudness QC, and MCP tools for these operations remain open.

## 26 December — Timeline audio gain, fade, and peak QC

- Clip audio properties `gain_db`, `fade_in_ms`, `fade_out_ms` are validated in the Edit Project model (video/audio clips only, total fade within clip duration), edited through the new revisioned `editing.clip.update` ep in the Bridge action list, and applied in `render.timeline` as `volume`/`afade` filters. QC measures output audio with `volumedetect` and reports `audio_mean_dbfs`, `audio_peak_dbfs`, `audio_clipping`; clipping above -0.1 dBFS or unmeasurable levels fail QC. Android timeline editor now has gain/fade fields and shows the peak dBFS in render status.
- Local checks: `tests.test_editing tests.test_timeline_render` 24/24 OK (includes real-FFmpeg audio mix render); Android `LibraryScreenRobolectricTest` 5/5 OK. Physical-device acceptance, owner release signing, and live provider acceptance remain SKIP (device/credentials unavailable).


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

### Belum / SKIP (Part 1)
- Transitions (`transition_in`/`transition_out`) and keyframe execution are still not rendered; preview does not exist.
- Overlay video audio is not mixed.
- Real-FFmpeg ASS text output was not executed in this VM (no system fonts); physical-device text rendering and Debian rootfs font provisioning are NOT VERIFIED.
- Android Kotlin/Robolectric compile and UI test run were NOT RUN here (no JDK/Android SDK in this environment).
- No CI run has been checked for these commits.
- Next: Part 2 targets 70% overall completion.

## 26 December — Part 2 delivered: timeline transitions

- `engine/editing.py`: transition model already present (`transition_in`/`transition_out` with type, duration_ms, alignment, properties); normalized and validated. `add_edit_clip` and `update_edit_clip` now accept `transition_in`/`transition_out` (sentinel-aware for updates).
- `engine/bridge.py`: `editing.clip.add`/`editing.clip.update` forward transition fields (absent keys do not clear).
- `engine/cs_mcp_server.py`: `cs.add_edit_clip` and `cs.update_edit_clip` expose `transition_in`/`transition_out`.
- `engine/render.py`: `render.timeline` detects per-boundary transitions and renders xfade crossfades (video) with duration accounting; base audio delays remapped; QC/record/verify include `transition_count`. No transitions → unchanged concat path.
- Android `LibraryActivity`: transition duration field + save button on selected clip; render status text updated.
- Docs: current position updated to Part 2 delivered (70%).
- Verification: py_compile OK; `tests.test_editing`, `tests.test_timeline_render`, `tests.test_bridge`, `tests.test_cs_mcp_server` pass; Android compile + Robolectric pass; manual real-FFmpeg transition render produced transition_count=1, duration 1.7s and verify OK.
- Still open: keyframes, preview, video-overlay audio, drag/snapping, device acceptance.

## 26 December — Scene Plan build, audio-only render, and Android output playback

- `editing.project.from_scene_plan` now builds a new multi-clip Edit Project from the latest saved Scene Plan: one visual clip per scene (contiguous from 0) plus an audio clip when the scene selects an audio asset, a `scene_plan` media manifest (`totals`: scenes, media_rows, accepted, rejected, pending_rights), and a build record (`builds.json`, via `editing.project.builds.list`). A stale `scene_plan_revision` is rejected. Scene `media_requirements[].asset_assignment` is accepted by Scene Plan validation. Old Edit Projects are never modified.
- `render.timeline` supports audio deliverables (`output_kind: "audio"` in the Bridge): AAC `.m4a` with no video stream, QC without dimensions, and audio-track clips mixed correctly (amix + apad/atrim fix). Video deliverables reject an active audio clip on a visual-only rule set; audio deliverables reject active visual tracks.
- Android `LibraryActivity`: "Build dari Scene Plan" with manifest summary, "Riwayat build" per Edit Project, audio-only render request when the Edit Project deliverable is `audio`, QC status showing `audio-only` instead of dimensions, and "Putar hasil render" that downloads the verified output via `/v1/media/download` and opens it with a chooser.
- Local checks: `tests.test_bridge tests.test_editing tests.test_timeline_render` — 59 tests OK (incl. real-FFmpeg video+audio and audio-only renders through the Bridge). Android verification (JDK 17, SDK 34, Gradle 8.7, product flags): `:app:testDebugUnitTest --tests LibraryScreenRobolectricTest` — 6/6 tests pass (incl. new `scenePlanBuildShowsBuildSummaryHistoryAndRenderedOutput`). Physical-device acceptance, owner release signing, and live provider acceptance remain SKIP.

## 27 December — Part 3: adaptive creative workflow snapshot with research, stages, and agent jobs

- `get_creative_workflow` (Bridge `creative.workflow.get`, MCP `cs.get_creative_workflow`) now connects research claims with evidence and review state, content type/format, ordered workflow stages (Workspace DNA, brief, research, treatment, Concept, Script, Scene Plan), blockers, next step, and recent agent jobs, in addition to DNA, references, and latest artifacts.
- Android `StudioActivity` "Muat Creative Workflow" shows the brief, DNA presence, content type/format, research totals, stage statuses, next step, blockers, and recent jobs; approve/transition actions reload the snapshot.
- Checks: `tests.test_creative_workflow tests.test_cs_mcp_server tests.test_bridge` — 58 OK; Robolectric `StudioFlowRobolectricTest` — 2/2 OK (includes workflow load and Concept approval through the fake Bridge).
- Still open in Part 3: automatic agent execution of the treatment/Script/Scene Plan stages and artifact creation from the workflow screen. Physical device, live provider/model runs, and release signing remain SKIP (no device/credentials/secrets).

## 27 December — Part 3: run the next workflow step with the agent

- `creative.workflow.prepare_step` (Bridge) prepares a model prompt for the next agent-runnable step (`treatment`, `script`, `scene_plan`) from the current workflow snapshot, including DNA, brief, research evidence, reference packet, and artifact lineage. User-owned stages (DNA, brief, research review, production) return `requires_user: true` with no prompt.
- Android Studio "Jalankan langkah berikutnya" sends that prompt to the Cybara agent, parses the JSON reply, validates/saves a treatment or creates a linked Script/Scene Plan artifact, and reloads the workflow. Errors stay visible and the button re-enables.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 60 OK; Robolectric `StudioFlowRobolectricTest` — 2/2 OK.
- Still open in Part 3: full automatic chain from starter flow through all stages, inline editing of missing DNA/brief/research, device/live-provider checks (SKIP: no device/credentials), and release signing (SKIP: secrets).

## 27 December — Part 3: automatic treatment → Script → Scene Plan chain with inline DNA, brief, and research review actions

- `get_creative_workflow` prioritizes user-owned stages (Workspace DNA, Project brief, research) in `next_step`, then chains agent stages on saved drafts (treatment draft → Script → Scene Plan) and ends at the first incomplete review stage (Concept `in_review`, `requires_user: true`) before `production`.
- Android Studio "Jalankan langkah berikutnya" loops up to four automatic rounds per click: prepare step → Cybara agent → validate/save treatment or create linked Script/Scene Plan artifact, then stops at the user step and reloads the workflow. The workflow panel now offers "Simpan DNA Workspace" (`workspace.update_dna`), "Simpan brief Project" (`project.update`), and "Setujui review riset terbaru" (`research.evidence.review`) with DNA/brief prefilled from the snapshot.
- `loadCreativeWorkflow` now updates the workflow button from the UI thread, fixing a reload failure after actions.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 60 OK; Robolectric `StudioFlowRobolectricTest` — 2/2 OK.
- Still open: the starter flow does not yet create the first sources/claims/concept automatically, inline review of Script/Scene Plan is not editable, and device/live-provider checks and release signing remain SKIP (no device/credentials/secrets).

## 27 December — Part 3: starter flow prepares source, claim, and initial Concept with the agent

- `creative.workflow.prepare_starter` (`build_starter_workflow_prompt`) lists missing starter fields (reference title/URL, claim, angle, script) and builds one bounded agent prompt from Workspace DNA, Project title, brief, and supplied values; it says not to invent URLs, quotes, or facts.
- Android starter flow now needs only studio name, project title, and project brief. One agent call fills empty source/claim/angle/script fields; the starter then creates the reference, claim, evidence quote (first 300 characters of captured text when no excerpt is typed), legacy planning draft, and an initial Concept artifact.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 61 OK; Robolectric `StudioFlowRobolectricTest` — 3/3 OK.
- Still open: no offline fallback when the agent is not configured; inline Script/Scene Plan review editing, device/live-provider checks, and release signing remain open or SKIP.

## 27 December — Part 3: edit Concept, Script, and Scene Plan drafts inline from the workflow screen

- Android Studio workflow panel adds an inline JSON draft editor: load the latest Concept, Script, or Scene Plan data from the snapshot, edit it, and save through `artifact.update`. Local checks reject invalid JSON or wrong shape (Concept object, Script/Scene Plan list) before the Bridge call.
- Checks: Robolectric `StudioFlowRobolectricTest` — 3/3 OK, including Script and Scene Plan edits and the rejected invalid edit.
- Still open: JSON text editor only (no field-by-field form); production/render/preview gaps, physical-device checks, live provider checks, and release signing remain open or SKIP.

## 27 December — Part 3: resume the saved workflow on Studio launch and after the starter

- Android Studio now loads the saved Workspace/Project workflow automatically on launch when preferences hold both IDs, and loads the workflow snapshot after the starter saves its draft with the note "Starter selesai; jalankan langkah berikutnya.".
- Checks: Robolectric `StudioFlowRobolectricTest` — 4/4 OK, including `studioResumesSavedWorkflowOnLaunch`.
- Still open: no automatic retry if the local Bridge becomes ready after launch; JSON draft editor only; production/render/preview gaps, device checks, live provider checks, and release signing remain open or SKIP.

## 27 December — Part 3: offline starter fallback without a configured agent

- `creative.workflow.starter_fallback` derives missing starter fields from the Project brief and title only: local brief-note reference (empty URL), claim and angle from brief sentences, script draft from the brief, with a notice that no external evidence exists yet.
- Android starter uses the fallback when the agent/provider is not configured: it skips source capture without a URL, tolerates capture failure in fallback mode, and tells the user in the status and workflow note that the claim has no external evidence yet.
- Checks: `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 62 OK; Robolectric `StudioFlowRobolectricTest` — 5/5 OK.
- Still open: offline fallback has no external evidence (research stays unverified until a real source is added); JSON draft editor only; production/render/preview gaps, device/live-provider checks, and release signing remain open or SKIP.

## 27 December — Part 3 delivered (80%): gap check and resume retry

- Gap fix: `StudioActivity` now retries the saved workflow load in `checkHealth` when the local Bridge reports ready after launch and the saved Workspace/Project was not loaded yet. A failed load clears the loaded key; a successful load does not loop.
- Checks: Robolectric `StudioFlowRobolectricTest` — 6/6 OK (new `resumeRetriesWhenBridgeHealthBecomesReady`); Python `tests.test_creative_workflow tests.test_bridge tests.test_cs_mcp_server` — 62 OK.
- Current position: baseline 50%; Part 1 delivered (60%); Part 2 delivered (70%); Part 3 delivered (80%). Next authorized batch: Part 4 (80% → 90%). Evidence is the code and focused tests above plus CI `unit` success; it is not physical-device, live-provider, or owner-signed release acceptance.
- Residual limits: JSON draft editor only; Script/Scene Plan stages are always listed even when a content type may omit an artifact; offline fallback has no external evidence. SKIP: physical-device acceptance (no device), live provider/model acceptance (no credentials), owner-signed release APK (no signing secrets). Full-suite final checks and product APK build stay in the final Part 5 pass.

## 27 December — Part 4 (in progress): bounded timeline draft preview

- `render.timeline` now accepts `preview` and `preview_duration_ms` (default 5000 ms, range 500–15000 ms): it trims a copy of the timeline to the prefix, clamps source ranges, fades, and transitions, caps video dimension at 640 px, labels the asset and record as preview, and still runs QC and verification. Audio deliverables use the same preview path.
- Bridge capability `timeline_preview_render` is implemented; `integrated_timeline_preview_and_render` is no longer marked not implemented. MCP `cs.render_edit_timeline` exposes `preview` and `preview_duration_ms`.
- Android Library adds "Preview 5 dtk" per Edit Project; status shows "Preview 5 dtk · QC … · verifikasi …" and the preview asset becomes the output for "Putar hasil render".
- Checks: `tests.test_timeline_render tests.test_bridge tests.test_cs_mcp_server` — 73 OK; Robolectric `LibraryScreenRobolectricTest` — 7/7 OK.
- Current position: Part 4 in progress (80% overall, target 90%). Still open: full interactive preview, keyframes, ducking/loudness targets, drag/snapping/playhead, device/live-provider/signing SKIP.

## 27 December — Part 4 (in progress): keyframes, ducking, loudness target

- `engine/editing.py`: clip keyframes validate numeric values for x/y/opacity (0–1), scale (0.05–1), and gain_db (-60–24); `add_edit_clip`/`update_edit_clip` accept a full `keyframes` list. Edit settings accept `loudness_target_lufs` (-40 to -5) and normalized `ducking` (enabled, music_track_ids, threshold, ratio, attack_ms, release_ms, makeup). Audio-only deliverables may now mix parallel audio tracks (each track contiguous from 0).
- `engine/render.py`: timeline and audio-only renders execute media-overlay keyframes for x, y, and opacity (FFmpeg expressions with hold/linear/ease_in/ease_out/ease_in_out; geq alpha for opacity) and gain_db keyframes on audio/video clips (`volume=volume=...:eval=frame`). Settings ducking applies `sidechaincompress` with music tracks keyed from the other audio mix; `loudness_target_lufs` applies `loudnorm` and QC (`input_i`) fails outside ±3 LU. Unsupported keyframes (scale, text) fail with a clear error. Records add `audio_mix`, overlay `keyframed_properties`/`keyframe_count`, and QC `audio_integrated_lufs`/`audio_loudness_target_lufs`.
- `engine/bridge.py` / `engine/cs_mcp_server.py`: `editing.clip.add`/`editing.clip.update` forward and validate `keyframes`; capabilities `timeline_keyframes` and `timeline_audio_ducking_loudness`.
- Android `LibraryActivity`: selected clips get a keyframe editor (property x/y/opacity/gain_db, time, value, interpolation) and the timeline gets a loudness target control; render status shows integrated loudness/target and active ducking.
- Checks: Python `tests.test_timeline_render` (29 tests incl. real FFmpeg keyframed overlay and real FFmpeg ducking+loudness) OK; `tests.test_editing tests.test_bridge tests.test_cs_mcp_server` 71 OK; Robolectric `LibraryScreenRobolectricTest` 7/7 OK.
- Still open in Part 4: revision comparison UI, drag/snapping/playhead interaction, adaptive edit planning, non-video (still/carousel/document) editing renders. SKIP unchanged: physical device, live provider, owner signing.

## 27 December — Part 4 delivered (90%): revision comparison, adaptive edit plan, still/carousel/document output

- Revision comparison: `compare_edit_revisions` (Engine), Bridge `editing.revisions.compare`, MCP `cs.compare_edit_revisions`, and Android "Bandingkan dengan revisi N" show added/removed/changed tracks, clips, and settings between two revisions without modifying the Edit Project.
- Adaptive edit plan: `plan_adaptive_edit` (Engine), Bridge `editing.project.plan_adaptive`, MCP `cs.plan_adaptive_edit`, and Android "Rencanakan edit adaptif" / "Simpan rencana edit" build a proposal from the Scene Plan and Concept/treatment content type with deliverable, aspect ratio/dimensions, frame rate, default loudness target (-14 LUFS, labeled as a default), rationale, and gaps. Nothing is saved until the user saves it.
- Non-video deliverables: `render.timeline` now renders `image` (one PNG at `still_time_ms`), `carousel` (PNG per base clip plus deterministic ZIP with manifest, slides also imported as image assets), and `document` (Markdown from timeline order, notes, and text layers), each with QC and `render.timeline.verify` support.
- Checks: `tests.test_edit_delivery_plan` (new, 12 tests incl. real FFmpeg still and carousel), plus `tests.test_editing tests.test_bridge tests.test_cs_mcp_server tests.test_timeline_render` — 113 tests OK.
- Current position: baseline 50%; Part 1 (60%), Part 2 (70%), Part 3 (80%), Part 4 delivered (90%). Next authorized batch: Part 5 (90% → 100%: cross-screen persistence/recovery, export/handoff gaps, final acceptance, APK build from final verified source).
- Still open in Part 4 scope: drag/snapping/playhead interaction, overlay/text in still and carousel, masks/PiP/keyframed scale/keyframed text, render cancellation, audio effects beyond gain/fade/ducking/loudness. Android compile/Robolectric for the new controls was NOT run here (no JDK/toolchain). SKIP: physical device, live provider/model, owner-signed release APK.

## 27 December — Part 5 delivered (100% under owner scope): publication handoff package and cross-screen recovery

- Export/handoff: `engine/export_package.py` adds `create_handoff_export` and `verify_handoff_export` (Bridge `publication.export_handoff`, `export.verify_handoff`; capability `handoff_package_export`). For an approved Content, the package contains `handoff.md`, `handoff.json`, `handoff.zip` (copy, warnings, account, media files), and a `manifest.json` with checksums. Verification re-checks the archive, all zip entries, the embedded handoff record, and current Media Asset checksums. Delivery stays manual: no upload or schedule.
- Cross-screen persistence/recovery: `LibraryActivity` and `ResearchActivity` fall back to the persisted Workspace/Project selection when launch extras are absent and persist a supplied selection. `LibraryActivity` remembers the selected Edit Project (`edit_project_id`) and its last rendered output per Project, auto-reloads the saved timeline, and clears a stale saved ID. `StudioActivity` prefills the approved Content ID from `content_id` and adds "Buat paket handoff (ZIP)" and "Bagikan paket handoff" (create, download, verify, share).
- Checks: `tests.test_handoff_export tests.test_publication_package tests.test_export_package tests.test_release_acceptance tests.test_android_runtime_scripts` — 59 tests OK; broader focused run — 207 tests OK. Android Kotlin changes were NOT compiled or run here (no JDK/Android toolchain).
- Current position: baseline 50%; Parts 1–5 delivered (100% under owner scope: large tests and APK build excluded). SKIP: physical-device acceptance, live provider/model runs, owner-signed release APK, final full-suite/APK build evidence.

## 27 December — Follow-up (idea #2): runtime resilience without device testing

- Provisioning moved from the activity into `RuntimeProvisioningService` (foreground service, channel "Penyiapan ruang kerja"). It keeps the download/install running when the user leaves the screen, publishes the current step in the notification, and writes durable state (`runtime-provisioning.json`: RUNNING/READY/FAILED, message, error) under app-private files.
- `ProductShellActivity` starts that service instead of provisioning inline, follows the durable state while the screen is open, and on resume either picks up the running provisioning or restarts the Bridge and reconnects. A provisioning failure or an interrupted setup now shows the real reason, the missing runtime components, and "Coba lagi" instead of a generic timeout message.
- `RuntimeRecovery` centralizes the runtime readiness checklist (also used by `RuntimeSetup.isRuntimeReady`) and Bridge failure diagnosis: last `FAIL:` line from `logs/cs-bridge.log`, persisted Bridge state (`runtime-bridge.json`), token/port problems, and missing components. `CsBridgeService` now updates its notification on start/exit/restart and records its state and failure reason.
- Tests added: `RuntimeResilienceRobolectricTest` (checklist, Bridge failure text, provisioning service progress/notification/READY, FAILED persistence, interrupted RUNNING state) and `ProductShellBootRobolectricTest` (failure screen with reason, missing components, retry, and service request). Both run on the JVM with Robolectric; no device was used.
- Verification: GitHub Actions run `52131064910` (workflow_dispatch on branch commit `2667db0`) completed with conclusion `success`: Android JVM/Robolectric suite (23 tests, including both new classes) passed, diagnostic APK and product debug APK built. Owner-signed release APK still skipped (no signing secrets).
- Not verified on a real phone: behavior of the foreground provisioning notification, system kill/restart, and Bridge reconnect on a physical device. SKIP for the same reason as before (no device). Changes are on branch `freebuff/fe6c6f6a11f0d1fd09d38b3b`, not merged to `main`.

## 27 December — Product completion: render queue, platform variants, captions, still/carousel overlays

- Render queue (`engine/render_queue.py`): persistent single-worker queue with `queued`, `running`, `cancelling`, `cancelled`, `failed`, `interrupted`, and `completed` jobs. Bridge actions `render.queue.submit/list/get/cancel/retry`; the worker verifies the rendered output before marking a job completed, kills the active subprocess on cancel via `render_cancel_scope`, and reconciles interrupted jobs on restart. Capability `render_queue_cancel_retry` is implemented.
- Platform variants (`engine/variants.py`): presets for YouTube Shorts, Instagram Reels, TikTok, YouTube long, Instagram Feed, Instagram Carousel, and Article Document. `variant.create/list/get/verify` create a separate Edit Project adapted to the destination dimensions/duration, trim clips when needed, record warnings, and track staleness against master revision changes.
- Still and carousel overlays/text: `engine/render.py` composites active media overlays (keyframed x/y/opacity/scale) and text layers into still PNG and carousel slide PNG renders instead of rejecting them; capability `still_carousel_overlay_compositing`.
- Captions (`engine/captions.py`): `editing.captions.generate/list/export_srt` derive caption cues from the latest Script (or Scene Plan fallback) or timeline text layers, with estimated timing labelled `estimated_timing: true`, `speech_recognition_used: false`, and `review_required: true`; export produces SRT with overlap warnings. Capabilities `caption_generation_from_script` and `srt_caption_export`.
- MCP: six new tools (`cs.create_platform_variant`, `cs.list_platform_variants`, `cs.verify_platform_variant`, `cs.generate_captions`, `cs.list_edit_captions`, `cs.export_captions_srt`); `spikes/cybara/test-mcp-contract.sh` updated to 43 tools (`bash -n` OK).
- Android: `LibraryActivity` adds queued render submit/preview, queue list/cancel/retry, platform variant create/list with staleness text, caption generation, and SRT share export; `res/xml/file_paths.xml` adds the `renders/` cache path so rendered outputs and SRT files are shareable via FileProvider. `LibraryScreenRobolectricTest` adds fake Bridge handlers and `editingQueueVariantsAndCaptionsWorkThroughTheBridgeContract`.
- Checks here: `python3 -m unittest discover -s tests` — 573 tests OK; `bash -n spikes/cybara/test-mcp-contract.sh` OK. Android Kotlin/Robolectric was NOT compiled or run locally (no JDK/Android toolchain); CI on `main` for commit `6ed2df5` passed: Core tests run `52189665646`, Android diagnostic APK run `52189744968` (Robolectric `testDebugUnitTest` + diagnostic APK), Android runtime diagnostic APK run `52190415086`.
- SKIP unchanged: physical-device acceptance, live provider/model runs, owner-signed release APK. Captions remain text-derived with estimated timing (no speech recognition); platform connectors and auto-publishing remain out of scope.

## 28 December — Studio forms for Concept, Script, and Scene Plan

- `StudioActivity` now has native forms for Concept (angle, hook, audience, promise, format, duration, differentiator, structure), Script (dynamic list of sections with label, text, notes), and Scene Plan (dynamic list of scenes with title, duration, narration, visual direction, on-screen text, audio direction, editing direction, transition, production notes). Existing workflow data populates the forms; each form saves with `artifact.update` or creates a missing artifact with `artifact.create` (`concept`; `script` with `concept_id`; `scene_plan` with `script_id`). Concept `custom_fields` and existing scene fields such as `reference_ids`, `research_ids`, `asset_ids`, and `media_requirements` are preserved. The JSON editor remains available.
- `StudioFlowRobolectricTest` adds `studioEditsConceptScriptAndScenePlanWithFormsWithoutJson` and `studioCreatesConceptScriptAndScenePlanFromEmptyForms`; the fake workflow now returns normalized Concept `custom_fields`.
- Checks: Android Kotlin/Robolectric was NOT run locally (no JDK/Android toolchain). CI on `main` for commit `b9a526a` passed: Core tests run `52195285199`, Android diagnostic APK run `52195387075` (Robolectric `testDebugUnitTest` including the new form tests, diagnostic and product debug APK assembly, release-signing guard skipped/asserted), and Android runtime diagnostic APK run `52195892295`. Commit `45b450c` added a temporary compile-diagnostic workflow; it was removed in `b9a526a`.
- SKIP unchanged: physical-device acceptance, live provider/model runs, owner-signed release APK.


## Owner scope clarification (28 December 2026)

Physical-device testing and all release-signing activities (keystore, credentials, signed-release APK) are explicitly excluded. Do not list them as open work, blockers, acceptance gates, or reasons to reduce completion. The in-scope delivery artifact is a personal-use product APK built from current `main`; software/CI verification and APK build evidence must still be reported accurately. Historical references below to device acceptance or owner signing describe past plans/evidence only and do not override this scope.
