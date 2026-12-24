# CS-next Readiness Assessment

**Date:** 2026-12-25
**Scope:** repository `vinzhy80/CS-next`, including multimodal source-provenance safeguards through commit `c2bfbbc9`.
**Question:** is CS-next ready for an end-user release or APK build, and what must be completed next?

## Verdict

**NOT RELEASE READY.** Android workflow #123 has successfully assembled and uploaded diagnostic, product debug, and product release-variant APKs. The release variant uses the debug signing fallback because no owner release keystore is configured. This closes an assembly check only, not proper release signing or device acceptance. The remaining blocker is physical-device acceptance: installation, ARM64 runtime provisioning, product screens, provider/MCP chat, media render, archive Open/Share, persistence, resource use, and clean-install human acceptance have not been verified on the target phone. Real provider-backed audiovisual semantic analysis also remains open.

| Layer | Verdict | Evidence |
|---|---|---|
| Python domain engine | **PASS for baseline** | Core run #723 passed 444 tests on `ffe8f2f1`; later locator-validation commits `b14a4cf7` and `c2bfbbc9` await runs #724/#725. |
| Media render + QC | **PASS (local FFmpeg)** | `render.create`/`render.verify` tested with fake binaries and with real FFmpeg/FFprobe (`tests/test_release_acceptance.py`) |
| Text and archive export | **PASS** | Text export, archive ZIP export, checksum verification, tamper detection; authenticated download of `archive.zip` |
| Machine acceptance scenarios | **PARTIAL PASS** | `tests/test_release_acceptance.py` covers scenarios 1–11 at Bridge/engine level. Provider-network and device parts are NOT VERIFIED |
| Research evidence pipeline | **PARTIAL PASS** | Discovery, capture with SSRF guard, evidence locators, assessment, corroboration, human review exist and are tested; publisher reputation and absolute truth verification are not implemented and are labelled as such |
| Cybara gateway / MCP | **PASS on device (.agent4) and Linux x86_64** | Diagnostic proof from 2026-12-23; new product chat path and MCP status check are NOT VERIFIED on device |
| Android Kotlin/Gradle build | **PASS (CI assembly)** | Workflow #123 passed diagnostic, Robolectric screen tests, product debug APK, and product release-variant APK assembly/upload. Release variant is debug-signed; no owner release keystore was configured. Artifact SHA-256 `884a2684f38758fe22d0273dbeaa2db9a720fd626740391624c02267029bdd96`. |
| Android product app behavior | **NOT VERIFIED** | No device or emulator run for provisioning, chat, Gallery/Jobs/Media, Content approval, archive Open/Share, FFmpeg render in guest |
| Release acceptance | **NOT VERIFIED** | No clean-install human/device run of `PRODUCT_ACCEPTANCE.md` |

## Changes since the 22 December assessment

- Product screens: Gallery/Jobs/Media (`LibraryActivity`), Content create/review/approve, agent chat, shared runtime provisioning from the product shell, and a product APK build variant (`app.csnext.product`, launcher `ProductShellActivity`).
- Media production: `engine/render.py` with `image_scale` and `video_trim`, output asset import, QC and verification; Debian rootfs installs FFmpeg/FFprobe.
- Export: `archive.zip` with content, manifest and media files; verification and Android Open/Share.
- MCP extension safety: `manage-extensions.sh install-mcp` now fails when the installed server is not `running` and prints a recovery hint; Studio has "Periksa status MCP".
- Documentation: current assessment updated 25 December; `STATUS.md` and `WORK_INVENTORY.md` now record workflow #123 and the latest pending Core runs.
- Multimodal semantic-save validation: descriptive visual/audio/timeline claims now require original-media locators; interpretation claims require supporting evidence. New Core verification is pending.

## Remaining work (no overlap with done items)

| Priority | Item | Why it is open |
|---|---|---|
| P0 | C1: run the full product flow on the target device | Requires the physical ARM64 phone; provisioning, Bridge, provider/MCP, chat, media import, Content approval, export, archive Open/Share, persistence |
| P0 | D2: accept the product APK on device and configure proper release signing | The release-variant artifact is debug-signed and not installed or used on hardware; owner keystore/secrets are not configured |
| P1 | C2: visual acceptance of product screens | No device screenshots or interaction log yet |
| P1 | D1: clean-install release acceptance run | Human/device scenarios in `PRODUCT_ACCEPTANCE.md`; machine-checkable part already passes |
| P1 | Verify new multimodal locator-validation commits | Core runs #724/#725 are pending; keep the change unverified until both complete |

## Explicit non-goals for this stage

- Remote publishing or scheduling: not implemented by design; manual handoff only.
- Paid inference fallback: not implemented; free/BYOK configuration only.
- Play Store distribution: `targetSdk = 28` is a private sideload diagnostic/product setting, not a store-ready configuration.


## 25 December verification boundary

Android workflow #123 completed successfully for commit `d01a5006`, including product release APK assembly and artifact upload. This is not a device acceptance result and does not make the application release-ready. Core run #723 passed 444 tests for `ffe8f2f1`; the newer locator-validation commits are awaiting CI. Provider-backed multimodal analysis and physical-device acceptance remain separate release gates.


**Signing clarification:** The current `cs-next-product-release.apk` is a Gradle release-variant build signed with the debug key fallback (`signingConfigs.getByName("debug")`). It is suitable only for private installation/testing and must not be represented as a properly signed release. Owner-controlled release keystore configuration remains open.
