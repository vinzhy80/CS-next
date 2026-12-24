# CS-next — Current Status

**Snapshot:** 24 December 2026 · **Specification update:** canonical product specification committed on `main`
**Repository:** `vinzhy80/CS-next`
**Readiness verdict:** **NOT RELEASE READY.** Source work for the product screens and media production is done and verified locally where tools exist. Physical-device acceptance has not run. See [WORK_INVENTORY.md](WORK_INVENTORY.md) for the single deduplicated list of remaining items and [READINESS_ASSESSMENT.md](READINESS_ASSESSMENT.md) for the assessment.

Older snapshots in this file's history (20–23 December) are replaced by this section. `SESSION_STATE.md` is the chronological log.

## Verified in this snapshot (local environment)

| Area | Result | Evidence |
|---|---|---|
| Python test suite | **PASS** — 389 tests | `python3 -m unittest discover -s tests -q` on Python 3.12.3, with FFmpeg/FFprobe on `PATH` |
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

- Engine: Workspace/DNA, Project, Workspace reference/media/Knowledge libraries, Project links, Gallery index, Content, Publication records, Jobs/worker, Planning/Artifacts, Research (discovery, capture, evidence, review, assessment), Runtime settings, text export, archive (ZIP) export, media render (`image_scale`, `video_trim`) with QC, manual publication handoff.
- Bridge: authenticated loopback API with allowlisted actions, capabilities, media/export download (including `archive.zip`), `render.create`/`render.verify`, `export.create_archive`/`export.verify_archive`.
- Android: product Compose shell (`ProductShellActivity`), `StudioActivity` (draft, research, discovery, provider/MCP, chat, Content approval, text export, archive export, publication handoff), `LibraryActivity` (Gallery/Jobs/Media), `ResearchActivity`, shared `RuntimeSetup` provisioning, `CybaraConfiguration`, `CsBridgeClient` with streaming download.
- Not implemented: remote publishing/upload, scheduling, and automatic paid inference. Those stay explicit user decisions.


- Canonical product requirements are consolidated in `docs/PRODUCT_SPECIFICATION.md`; agents are required to read it. The agent context now explicitly forbids claiming multimodal inspection from transcript/metadata alone.
- **NOT IMPLEMENTED / NOT VERIFIED:** end-to-end multimodal URL/reference inspection (actual video frame coverage, full audio processing, timestamp alignment, actual image inspection, and persisted modality evidence). See `docs/WORK_INVENTORY.md` item F1.

## Next action

Install `/tmp`-equivalent product APK build from CI on the target device and run the remaining C1/C2/D1/D2 acceptance work.
