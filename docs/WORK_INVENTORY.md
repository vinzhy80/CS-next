# CS-next Work Inventory

**Snapshot:** 2026-12-25 · **Branch:** `feat/media-text-overlay` · **Commit:** `8ec3be5c`
**Purpose:** one deduplicated list of remaining work from current code to a usable product. Each work item is counted once. `STATUS.md`, `READINESS_ASSESSMENT.md`, and `SESSION_STATE.md` are maintained as current evidence records; the canonical product requirements remain in `PRODUCT_SPECIFICATION.md`.

**Verification update (2026-12-25):** Core CI #909 passed on `8ec3be5c`: 476 tests plus Cybara harness syntax checks. FFmpeg/FFprobe are now installed in Core CI; real FFmpeg image crop, video crop (with audio), and image-scale acceptance tests all executed and passed rather than being skipped. Android diagnostic workflow #251 is still running against the updated Android source/tests; do not mark Robolectric complete until its result is available. Physical-device acceptance and live provider-backed multimodal semantic inspection remain open. Earlier historical results below refer to older main-branch snapshots and must not be treated as the latest branch status. Core CI run #723 passed 444 tests and the Cybara shell syntax check at `ffe8f2f1`. New original-media locator validation and regression tests are in commits `b14a4cf7` and `c2bfbbc9`. Core #724 failed because two stale-token fixtures lacked the new locators; corrected fixtures in #725 passed all 444 tests and Cybara shell syntax. Android workflow #123 completed successfully: diagnostic APK, Robolectric product-manifest screen tests, product debug APK, and product release APK were assembled/uploaded. Release-variant artifact SHA-256: `884a2684f38758fe22d0273dbeaa2db9a720fd626740391624c02267029bdd96`. The historical artifact was debug-signed; current Gradle source now fails closed without owner signing credentials. The historical artifact remains private-test-only. Build success does not equal installation/device acceptance.

## Already done — do not count again

- Python domain engine: Workspace/DNA, Project, Workspace reference/media/Knowledge libraries, Project links, Gallery index, Content, Publication records, Jobs/worker, Planning/Artifacts, Research (discovery, capture, evidence, review, assessment), Runtime settings.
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
| A8 | Media render UI in the product app | `LibraryActivity` Media Project has a Render control for image/video assets: `image_scale`, `image_crop`, `video_trim`, `video_speed`, and `video_crop`; calls `render.verify`, shows QC/checksum, and reloads Project media with the new asset. |

### B. Media production and export — implemented in source (2026-12-24), device verification pending

| # | Item | State in code |
|---|---|---|
| B1 | Media editing/rendering engine | engine/render.py supports image_scale, image_crop, video_trim, video_speed (0.5×–2× with audio tempo sync), and video_crop through render.create/render.verify. Crop validates coordinates and source-frame bounds, enforces exact output dimensions, and verifies video duration. Android LibraryActivity exposes image/video crop controls and explicit crop rectangles. Core CI #909 passed 476 tests; with FFmpeg installed, real image crop, video crop with audio, and image-scale output/QC/verification all passed. Android Robolectric verification is still running; physical-device interaction and real-media video-speed/trim acceptance remain open. |
| B2 | QC for rendered media | Render QC checks size, image/video stream, dimensions against request, duration tolerance for video, and SHA-256; recorded in the render record and re-checked by `render.verify`. |
| B3 | Binary/media export package | `export.create_archive`/`export.verify_archive` build a deterministic `archive.zip` (content.md, manifest.json, media files) with checksums and verification. |
| B4 | Android Open/Share for binary exports | Studio has an archive section: creates the ZIP, streams it with `CsBridgeClient.downloadToFile`, verifies it, then opens/shares it as `application/zip`. |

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
| D2 | Product APK acceptance | **Build/assembly part done (25 Dec):** workflow #123 uploaded product debug and release-variant APKs for `app.csnext.product`, version `0.3.0`, ProductShell launcher. The historical release-variant artifact was debug-signed. Current source removes the debug fallback and blocks release packaging unless owner signing credentials are supplied. **OPEN:** proper owner signing, installation, and acceptance on the target device. |

### E. Documentation bookkeeping

| # | Item | State |
|---|---|---|
| E1 | Refresh stale status docs | **Done (25 Dec).** `STATUS.md`, `READINESS_ASSESSMENT.md`, `PRODUCT_SPECIFICATION.md`, and `SESSION_STATE.md` reflect the current verified scope and explicit acceptance boundaries. |

### F. Multimodal URL & Reference Intelligence

| # | Item | Required behavior | State |
|---|---|---|---|
| F1 | Authorized direct-media acquisition and multimodal input preparation | For direct public image/video/audio file URLs: use the existing SSRF-hardened pinned transport; validate MIME and file signatures; bound bytes, duration, redirects and processing; import the original file; decode image pixels; probe video/audio streams; detect scene changes; extract timestamped frames and a bounded audio proxy; persist source provenance, checksums, coverage and success/failure attempts; expose actual image/audio bytes to a scoped read-only MCP tool. Studio attempts this path before falling back to bounded webpage text capture. | **Implemented in source; PASS in Core tests run #599 (415 tests at commit `836da77`).** This prepares real media inputs but does NOT mean an AI model has seen/heard them. Physical-device runtime, FFmpeg availability, and Cybara delivery of MCP image/audio blocks remain unverified. Direct media files only; platform pages are not bypassed. |
| F2 | End-to-end semantic multimodal URL understanding | Support authorized webpage/social-platform media connectors and user uploads; deliver actual image frames and audio signals to a model that demonstrably supports both modalities; inspect the complete available coverage; align observations to original timestamps; synthesize visual/audio relationships; persist structured observation/inference/unknown records and confidence; present results in the Android Reference workspace; pass all acceptance scenarios in `PRODUCT_SPECIFICATION.md` §20. | **PARTIALLY IMPLEMENTED IN SOURCE; END-TO-END MODEL SEMANTICS OPEN.** The MCP server exposes actual image/audio content blocks, adds a bounded `cs.save_reference_media_analysis` write for all nine required sections, requires a single-use ten-minute inspection token from `cs.inspect_reference_media`, and stores the result on the exact allowlisted reference. Cybara registration now expects the full nine-tool catalog; the disposable-gateway contract harness checks that image/audio blocks survive the MCP call and that a structured result persists. The provider registration script configures the agent to follow inspect → analyze → save, and `run-agent-check.sh` accepts an optional `CS_REFERENCE_ID` for a live provider-backed acceptance attempt. Studio now exposes an explicit action for the currently saved reference and verifies `reference.get` after the chat completes, rather than trusting the agent's natural-language confirmation. Core unit tests passed on runs #637–#644, including token enforcement and media-metadata preservation. Android run #79 passed diagnostic APK, Robolectric screen tests, product APK, and product release APK build/upload; run #81 is checking the newest source state. Live provider execution is pending. Synthetic transport fixtures do NOT prove that a real model actually understands the media. A basic Android Reference media-preparation surface is now implemented in `ResearchActivity`: each saved reference shows media preparation state, frame count, audio extraction state, and semantic-analysis state, with a per-reference `reference.capture_media` action and refresh from `reference.get`. Prepared references can be handed to Studio with their exact Workspace/Project/Reference IDs saved in the existing private Studio preferences, where the current agent analysis action targets that reference. Research now exposes a per-reference expandable result view for all nine persisted analysis sections (coverage/limitations, visual/audio observations, AV timeline, editing/pacing, story delivery, evidence-backed interpretations, unknowns/confidence, transferable techniques). Runtime diagnostic APK workflows passed for result-view commit `83dc2319` and follow-up initial-load correction `44431085`; the broader Android diagnostic workflows (including Robolectric screen tests and product APK variants) were still in progress at the last check. Physical-device execution remains open. The current view renders structured JSON; richer timestamped timeline/evidence visualization remains open. The save validator now rejects required sections that are empty or contain no substantive content; this is a structural guard only and does not prove model perception or evidence truth. The save path now preserves explicitly partial visual/audio coverage as `partial_by_agent` / `semantic_analysis_state=partial` rather than claiming completion; Studio and Research surface that distinction. A regression test covers partial scene-change sampling. The MCP inspect/save tool descriptions and Studio analysis instruction now explicitly require observation/inference/unknown separation, original time locators for temporal claims, image/frame locators for still images, modality provenance, explicit absent/unavailable/silent/partial-coverage reporting, and no fabricated events. This improves agent guidance but remains a prompt/tool-contract constraint, not semantic verification. Added a Core regression test that asserts the inspect/save tool descriptions retain the evidence-provenance requirements. Its first run exposed an overly literal assertion phrase; corrected in commit `30eb2d19` without changing production behavior. The corrected Core workflow is queued. Core tests initially exposed an existing token-rejection fixture with an empty required section; corrected fixture commit `c29d6347` is now queued for Core tests. Android diagnostic workflow for `9d27f539` passed. |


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

The MCP save validator now rejects visual, audio, and audiovisual timeline claims that have descriptive observation/detail/event/interpretation text but no original-media locator (timestamp/time range, frame/image, asset, or source locator). Interpretation/claim records must also include supporting evidence. This is a structural provenance guard; it cannot establish whether the model's claim is true. Regression tests cover missing visual locators, missing audio locators, acceptance of a frame locator, and existing stale-token flows. Commits: `b14a4cf7` (validator), `c2bfbbc9` (tests). Core #724 exposed two outdated test fixtures; corrected fixture commit `c2bfbbc9` passed all 444 tests and Cybara shell syntax in Core #725. Android workflow #124 for the implementation commit is still running.


### Release signing boundary (2026-12-25)

Android workflow #123 produced `cs-next-product-release`, but `android/app/build.gradle.kts` explicitly falls back to the debug signing config when `CSNEXT_RELEASE_STORE_FILE` is absent. The workflow does not inject release-keystore variables. Treat this as a release-variant test APK only. A proper owner-signed release requires a keystore and credentials delivered through secure secrets; do not create or commit signing credentials in the repository.


### Current-state corrections (2026-12-25)

- A7 product version is **0.3.0** in the current Gradle configuration, not 0.2.0.
- D2 build evidence includes the workflow #123 product release-variant artifact, but it is debug-signed under the Gradle fallback. Proper owner release signing and target-device acceptance remain open.
- F2 remains open at the semantic-model and platform-connector level. The latest Android release-variant build does not change that acceptance state. Core #725 passed 444 tests; Core #726 exposed a regression-test expectation error; corrected in #727, which passed 445 tests plus Cybara shell syntax.


### 2026-12-25 — Latest verification

Core #727 (`51644711309`, commit `c1e6afe4`) passed **445 tests** and Cybara smoke-harness syntax. Android workflow #124 passed diagnostic APK assembly, Robolectric product-manifest screen tests, and product debug APK build/upload; product release-variant assembly is still in progress. The product release-variant APK from workflow #123 has been downloaded and extracted for handoff; archive SHA-256 matches GitHub's artifact digest. It remains debug-signed and is for private testing only.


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
| G2 | Performance trend analysis and learning loop | **PARTIALLY IMPLEMENTED IN SOURCE; Core CI #909 passed (476 tests).** Includes two-snapshot comparison, bounded multi-period trends, content/format cohort analysis, and normalized average-viewed percentage (`avg_view_duration_seconds / video_duration_seconds × 100`) for comparisons, trends, and content cohorts. The video-duration denominator must be positive and the snapshot must be attributed to one Content; cross-content trend comparisons are withheld. Incomplete data withholds the derived metric/ranking. Evidence-ranked recommendations remain open. |
| G3 | Android performance workspace | **PARTIALLY IMPLEMENTED IN SOURCE; Android CI #251 pending.** `LibraryActivity` has Project-linked account selection, manual period/metric entry, snapshot persistence, recent history, trend summary, Project Content selection, Content-variant attribution, and a video-duration input shown for selected Content. Retention denominator entry requires a selected Content and non-empty variant; the Bridge payload includes Project/Content/variant IDs. Non-finite speed/trim values are rejected before Bridge submission. Still open: richer visual comparison, content-level drill-down, edit/import of platform exports, CI verification of the latest UI changes, and physical-device acceptance. |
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
- Current source head should be rechecked before additional edits. PR #2 was merged into `main` on 2026-12-25 (merge commit `c785ed12`).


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


### 2026-12-25 — Retention normalization (G2/G3)

- Added `video_duration_seconds` as a positive-denominator metric and `_retention_percent` to derive average viewed percentage only when both average view duration and video duration are valid.
- Comparison returns previous/current average-viewed percentage and percentage-point delta. Trend analysis treats this as a derived series and withholds direction if any observation lacks valid duration inputs. Content/format cohort analysis accepts `average_viewed_percentage` and ranks only with complete per-content duration coverage and comparable reporting periods.
- Android Performa akun now accepts average view duration and video duration in seconds and submits them with the manual snapshot; a Robolectric assertion checks both fields reach the Bridge payload.
- New tests cover valid ratio/delta, rejection of zero video-duration denominator, trend observations, and cohort ranking. Core/Android CI status is pending; do not report pass until the workflow result is read.
- PR #2 is merged to main at `c785ed1245bf67680ed59707165782bc0b26c05a`. New work is on `feat/media-text-overlay`; no draft-only holding pattern for completed work.


### G2/G3 retention scope correction (2026-12-25)

- Normalized average viewed percentage is a Content-level metric, not a Workspace/account aggregate. `video_duration_seconds` is rejected unless the snapshot has full Project/Content/variant attribution.
- Snapshot comparison derives average viewed percentage only when both snapshots refer to the same Content. Trend direction is withheld when observations span multiple Content IDs (`mixed_content_scope`). Content/format cohort ranking computes a per-Content ratio before aggregating cohort statistics.
- Retention percentage is not clamped at 100%; replay/loop behavior can legitimately produce average viewed time greater than nominal duration. Interpret the measure with platform-specific definitions and provenance.


### 2026-12-25 — G3 retention attribution and Android test correction

- The Android performance form now loads Content records through `content.list`, lets the user select a Project Content and enter its variant, and sends `project_id`, `content_id`, and `content_variant` with the manual snapshot. Entering `video_duration_seconds` without Content + variant is rejected in the UI before Bridge submission, matching the engine attribution contract.
- Robolectric fake Bridge coverage now returns a Content item and asserts that the retention snapshot includes all three attribution fields. The existing video crop test was also corrected to test `video_crop` on its selected video asset and provide both crop dimensions; it previously expected an image operation on a video asset.
- `waitForText` failure diagnostics now include the Bridge action sequence and Compose semantics tree to identify the remaining screen-test timeout. These changes are source-level only until the Android workflow runs against the latest branch head. Do not mark G3 or B1 acceptance complete from this change alone.


### 2026-12-25 — Real-media CI and Android performance form corrections

- Core workflow installs FFmpeg/FFprobe instead of silently skipping real-media acceptance. Core run #909 on `8ec3be5c` passed 476 tests and Cybara shell checks; real image crop, video crop (with audio), and image scale tests executed and passed.
- Robolectric exposed a missing Android field: `performanceVideoDuration` had state/validation but no visible input. Added the field with test tag `performance_video_duration`.
- Android render controls now reject non-finite speed and trim-duration inputs before constructing Bridge JSON. Added Robolectric tests for `NaN` speed and duration.
- Expanded `waitForText` failure diagnostics to include Bridge payloads and visible Compose semantics. Android workflow #251 is pending; it must verify the UI changes before G3 is marked green.
