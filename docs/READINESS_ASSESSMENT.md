# CS-next Readiness Assessment

**Date:** 2026-12-24
**Scope:** repository `vinzhy80/CS-next`, working tree after the 24 December product/media changes on top of commit `5915075`.
**Question:** is CS-next ready for an end-user release or APK build, and what must be completed next?

## Verdict

**NOT RELEASE READY.** Source implementation is now feature-complete for the scope listed in `WORK_INVENTORY.md` (A, B, C3, D1 machine part, E1) and builds two debug APKs locally. The remaining blocker is physical-device acceptance: the ARM64 runtime, the new product screens, agent chat, media render and archive Open/Share have not run on the target phone, and clean-install release acceptance has not run.

| Layer | Verdict | Evidence |
|---|---|---|
| Python domain engine | **PASS** | 389 tests, `python3 -m unittest discover -s tests -q`, Python 3.12.3 |
| Media render + QC | **PASS (local FFmpeg)** | `render.create`/`render.verify` tested with fake binaries and with real FFmpeg/FFprobe (`tests/test_release_acceptance.py`) |
| Text and archive export | **PASS** | Text export, archive ZIP export, checksum verification, tamper detection; authenticated download of `archive.zip` |
| Machine acceptance scenarios | **PARTIAL PASS** | `tests/test_release_acceptance.py` covers scenarios 1–11 at Bridge/engine level. Provider-network and device parts are NOT VERIFIED |
| Research evidence pipeline | **PARTIAL PASS** | Discovery, capture with SSRF guard, evidence locators, assessment, corroboration, human review exist and are tested; publisher reputation and absolute truth verification are not implemented and are labelled as such |
| Cybara gateway / MCP | **PASS on device (.agent4) and Linux x86_64** | Diagnostic proof from 2026-12-23; new product chat path and MCP status check are NOT VERIFIED on device |
| Android Kotlin/Gradle build | **PASS (local)** | Diagnostic and product debug APKs built with Gradle 8.7, AGP 8.5.1, JDK 17; manifest launcher flags checked with `aapt2` |
| Android product app behavior | **NOT VERIFIED** | No device or emulator run for provisioning, chat, Gallery/Jobs/Media, Content approval, archive Open/Share, FFmpeg render in guest |
| Release acceptance | **NOT VERIFIED** | No clean-install human/device run of `PRODUCT_ACCEPTANCE.md` |

## Changes since the 22 December assessment

- Product screens: Gallery/Jobs/Media (`LibraryActivity`), Content create/review/approve, agent chat, shared runtime provisioning from the product shell, and a product APK build variant (`app.csnext.product`, launcher `ProductShellActivity`).
- Media production: `engine/render.py` with `image_scale` and `video_trim`, output asset import, QC and verification; Debian rootfs installs FFmpeg/FFprobe.
- Export: `archive.zip` with content, manifest and media files; verification and Android Open/Share.
- MCP extension safety: `manage-extensions.sh install-mcp` now fails when the installed server is not `running` and prints a recovery hint; Studio has "Periksa status MCP".
- Documentation: this file, `STATUS.md` and `WORK_INVENTORY.md` are current for 24 December.

## Remaining work (no overlap with done items)

| Priority | Item | Why it is open |
|---|---|---|
| P0 | C1: run the full product flow on the target device | Requires the physical ARM64 phone; provisioning, Bridge, provider/MCP, chat, media import, Content approval, export, archive Open/Share, persistence |
| P0 | D2: accept the product APK on device | The product APK is built locally but not installed or used on hardware |
| P1 | C2: visual acceptance of product screens | No device screenshots or interaction log yet |
| P1 | D1: clean-install release acceptance run | Human/device scenarios in `PRODUCT_ACCEPTANCE.md`; machine-checkable part already passes |
| P2 | Verify new commits in GitHub Actions | CI has not run for the 24 December changes; local builds used the same Gradle/AGP/JDK/SDK versions as CI |

## Explicit non-goals for this stage

- Remote publishing or scheduling: not implemented by design; manual handoff only.
- Paid inference fallback: not implemented; free/BYOK configuration only.
- Play Store distribution: `targetSdk = 28` is a private sideload diagnostic/product setting, not a store-ready configuration.
