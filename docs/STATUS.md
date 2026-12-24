# CS-next — Current Status

**Snapshot:** 24 December 2026 · **Latest source update:** structured multimodal MCP analysis contract added; semantic inference remains unverified
**Repository:** `vinzhy80/CS-next`
**Readiness verdict:** **NOT RELEASE READY.** Source work for the product screens and media production is done and verified locally where tools exist. Physical-device acceptance has not run. See [WORK_INVENTORY.md](WORK_INVENTORY.md) for the single deduplicated list of remaining items and [READINESS_ASSESSMENT.md](READINESS_ASSESSMENT.md) for the assessment.

Older snapshots in this file's history (20–23 December) are replaced by this section. `SESSION_STATE.md` is the chronological log.

## Verified in this snapshot (local environment)

| Area | Result | Evidence |
|---|---|---|
| Python test suite | **PASS — 414 tests** on commit `ff15214` (Core tests run #597). Run #599 is checking the newest additional failure-path tests. | GitHub Actions Core tests run #599; 415 passed |
| Real FFmpeg render | **PASS** | `tests/test_release_acceptance.py::test_real_ffmpeg_image_scale_when_available` runs a real FFmpeg image scale and `render.verify` |
| Machine acceptance scenarios | **PASS** (Bridged) | `tests/test_release_acceptance.py`: scenarios 1–11 at the authenticated Bridge/engine level except provider-network and physical-device parts |
| Diagnostic APK build | **PASS** | Gradle 8.7 + AGP 8.5.1 + JDK 17, `:app:assembleDebug`, SHA-256 `4466b56cad523635393cc83d7bb190370b414025350dd1ad61279d68fcfac980` (39.7 MB, includes bootstrap asset) |
| Product APK build | **PASS** | `-PproductBuild=true`, package `app.csnext.product`, version `0.2.0`, label `CS-next`, ProductShellActivity enabled and MainActivity disabled (checked with `aapt2 dump xmltree`), SHA-256 `ed633e17a0013ad2918ecb38c40548b1d86b0dbb0d1b24876ec6c8d963d43aff` |
| Debian rootfs install script | **PASS** (syntax) | `bash -n spikes/android-runtime/install-debian-rootfs.sh`, includes `ffmpeg`/`ffprobe` |

Local tools were installed outside the repository for verification: JDK 17, Gradle 8.7, Android SDK platform 34/build-tools 34, static FFmpeg/FFprobe. APKs were built locally, not uploaded.

## NOT VERIFIED (needs the target Android device)

- Installing and running the product APK on the Xiaomi M2012K11AG (ARM64).
- Provisioning from the product app (Debian ARM64/PRoot, CS engine, Cybara ARM64) and its resource use.
- Studio provider/MCP controls, agent chat, and the new "Periksa status MCP" check on device.
- Gallery/Jobs/Media screens, Content approval flow, archive Open/Share, real FFmpeg rendering inside the Debian guest.
- Visual acceptance of Workspace/Project/Studio/Research/Library screens.
- Release acceptance on a clean install (`PRODUCT_ACCEPTANCE.md` scenarios that need a person and the device).
- GitHub Actions runs for the new commits.

## Implemented capabilities (source)

- Engine: Workspace/DNA, Project, Workspace reference/media/Knowledge libraries, Project links, Gallery index, Content, Publication records, Jobs/worker, Planning/Artifacts, Research (discovery, text capture, evidence, review, assessment), Runtime settings, text export, archive (ZIP) export, media render (`image_scale`, `video_trim`) with QC, manual publication handoff.
- Reference media preparation: authorized direct image/video/audio URL acquisition with the pinned SSRF-aware transport; MIME/signature validation; FFprobe metadata; decoded image previews; video scene-change timestamps and extracted frames; bounded audio proxies; source hashes/provenance and persisted capture attempts; Bridge action `reference.capture_media`; read-only MCP tool `cs.inspect_reference_media` returns actual image/audio content blocks.
- Bridge: authenticated loopback API with allowlisted actions, capabilities, media/export download (including `archive.zip`), `render.create`/`render.verify`, `export.create_archive`/`export.verify_archive`.
- Android: product Compose shell (`ProductShellActivity`), `StudioActivity` (draft, research, discovery, provider/MCP, chat, Content approval, text export, archive export, publication handoff), `LibraryActivity` (Gallery/Jobs/Media), `ResearchActivity`, shared `RuntimeSetup` provisioning, `CybaraConfiguration`, `CsBridgeClient` with streaming download.
- Not implemented / not verified: end-to-end semantic multimodal AI inspection, Cybara consumption of MCP image/audio blocks, social-platform media connectors, structured visual/audio analysis persistence, and full Android Reference UI. The source now prepares and exposes actual media inputs and supplies a structured evidence contract for the model response, but does not claim the AI has seen/heard or semantically interpreted them. Remote publishing/upload, scheduling, and automatic paid inference also remain unavailable.


- Canonical product requirements are consolidated in `docs/PRODUCT_SPECIFICATION.md`; agents are required to read it. The agent context now explicitly forbids claiming multimodal inspection from transcript/metadata alone.
- **PARTIALLY IMPLEMENTED IN SOURCE / NOT VERIFIED END-TO-END:** direct media URL acquisition, file validation, actual image decode, video frame/audio extraction, timestamp/provenance persistence, and MCP image/audio payload delivery. Semantic model inspection, platform-page connectors, structured analysis persistence, Cybara compatibility, and device UI remain open. See `docs/WORK_INVENTORY.md` items F1–F2.

## Next action

Verify Core tests run #602, then establish whether the active Cybara/provider actually consumes the MCP image/audio blocks and returns structured semantic observations before implementing persistence and Reference UI.
