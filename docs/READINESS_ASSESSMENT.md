# CS-next Readiness Assessment

**Date:** 2026-12-25
**Repository:** `vinzhy80/CS-next` · branch `main`
**Latest inspected implementation/test source:** `fa4bd0ef2cb3c3a77095e1d607b791d484c407d8` · later commits in this assessment pass are documentation-only.
**Purpose:** distinguish product-source progress, historical CI/device evidence, and actual release acceptance.

> **Owner scope clarification (28 December 2026):** Physical-device testing and release signing (keystore, credentials, signed-release APK) are excluded from delivery scope. They are not open tasks, blockers, or completion deductions. The in-scope artifact is a personal-use product debug APK built from `main`; hardware testing is not required for the two-pass target and is not claimed.

> **Evidence rule:** this assessment is not a live CI query. Workflow results below remain valid only for their named commits and runs. The current documentation pass does not run tests, builds, or device checks. For the current open-work list, use [WORK_INVENTORY.md](WORK_INVENTORY.md); for the current evidence log, use [STATUS.md](STATUS.md).

## Verdict

**NOT RELEASE READY.** Product UI source and product debug-APK build evidence exist in historical CI records; a properly owner-signed release APK is not available. Current Gradle release packaging is designed to fail closed unless the owner supplies release-signing secrets, so the older debug-signed release-variant artifact must not be distributed. The diagnostic runtime path (.agent4) passed on the target Xiaomi Android 13 device, including Debian ARM64/PRoot, Cybara, keyless Kilo chat, and scoped read-only CS MCP calls. That diagnostic result does not verify the product APK's complete UI/workflow on device. Integrated editing, real provider-backed audiovisual semantic understanding, clean-install product acceptance, and current-head build/test evidence remain open.

| Layer | Verdict | Evidence |
|---|---|---|
| Python domain engine | **PASS for baseline and current scoped editing slice** | Historical Core #723–#727 passed 444–445 tests on their named commits. Core #974 passed 479 tests plus Cybara smoke-harness shell syntax for `fa4bd0e`; includes `tests/test_editing.py`, scoped Editing MCP lifecycle/scope tests, and the expanded Cybara Editing contract script syntax. |
| Media render + QC | **PASS (historical local FFmpeg evidence)** | `render.create`/`render.verify` tested with fake binaries and with real FFmpeg/FFprobe (`tests/test_release_acceptance.py`); evidence is tied to earlier named source revisions |
| Text and archive export | **PASS** | Text export, archive ZIP export, checksum verification, tamper detection; authenticated download of `archive.zip` |
| Machine acceptance scenarios | **PARTIAL PASS** | `tests/test_release_acceptance.py` covers scenarios 1–11 at Bridge/engine level. Provider-network and device parts are NOT VERIFIED |
| Research evidence pipeline | **PARTIAL PASS** | Discovery, capture with SSRF guard, evidence locators, assessment, corroboration, human review exist and are tested; publisher reputation and absolute truth verification are not implemented and are labelled as such |
| Cybara gateway / MCP | **PASS on device (.agent4), diagnostic read-only path; Editing tools source-integrated** | Debian ARM64/PRoot, authenticated gateway, provider-backed Kilo chat, scoped CS MCP registration and read-only tool calls passed. The 24-tool catalog, including new Editing Project operations, passes core source tests but has not been exercised through a live Cybara gateway or device. |
| Android Kotlin/Gradle build | **Historical CI evidence; current head NOT VERIFIED** | Product debug APK assembly and Robolectric evidence exist for named earlier workflow commits. The historical release-variant artifact was debug-signed. Current source removes the debug-signing fallback and requires owner-controlled release secrets; no current-head build is claimed by this assessment. |
| Android product app behavior | **NOT VERIFIED** | The .agent4 diagnostic package verified runtime/provider/MCP behavior, not the complete product APK workflow. ProductShell/Studio/Research/Library screens, product-app provisioning/chat, SAF import, Content approval, archive Open/Share, render inside the product guest, and the Editing Project UI still need product-app compile/Robolectric/device acceptance |
| Release acceptance | **NOT VERIFIED** | No clean-install human/device run of `PRODUCT_ACCEPTANCE.md` |

## Changes since the 22 December assessment

- Product screens: Gallery/Jobs/Media (`LibraryActivity`), Content create/review/approve, agent chat, shared runtime provisioning from the product shell, and a product APK build variant (`app.csnext.product`, launcher `ProductShellActivity`).
- Media production: `engine/render.py` exposes bounded image/video operations (`image_scale`, `image_crop`, `video_trim`, `video_speed`, `video_crop`) with operation-specific QC/verification; this is not an integrated editing system.
- Export: `archive.zip` with content, manifest and media files; verification and Android Open/Share.
- MCP extension safety: `manage-extensions.sh install-mcp` now fails when the installed server is not `running` and prints a recovery hint; Studio has "Periksa status MCP".
- Documentation: current assessment updated 25 December; `STATUS.md` and `WORK_INVENTORY.md` now record workflow #123 and the latest pending Core runs.
- Multimodal semantic-save validation: descriptive visual/audio/timeline claims now require original-media locators; interpretation claims require supporting evidence. New Core verification is pending.

## Remaining work (no overlap with done items)

| Priority | Item | Why it is open |
|---|---|---|
| P0 | C1: run the full product flow on the target device | Requires the physical ARM64 phone; provisioning, Bridge, provider/MCP, chat, media import, Content approval, export, archive Open/Share, persistence |
| P0 | D2: accept the product APK on device and configure proper release signing | The release-variant artifact is debug-signed and not installed or used on hardware; owner keystore/secrets are not configured |
| P1 | Integrated Editing workflow | A revisioned Editing Project model and initial Android create/append/list/revision-restore UI exist in source; focused tests were added but are NOT RUN, and timeline preview/render plus direct clip manipulation remain unimplemented |\n| P1 | C2: visual acceptance of product screens | No device screenshots or interaction log yet |
| P1 | D1: clean-install release acceptance run | Human/device scenarios in `PRODUCT_ACCEPTANCE.md`; machine-checkable part already passes |
| P1 | Rebuild and accept current product APK | No build is claimed for the current documentation/source snapshot; owner signing configuration and target-device product acceptance remain open |

## Explicit non-goals for this stage

- Remote publishing or scheduling: not implemented by design; manual handoff only.
- Paid inference fallback: not implemented; free/BYOK configuration only.
- Play Store distribution: `targetSdk = 28` is a private sideload diagnostic/product setting, not a store-ready configuration.


## 25 December verification boundary

Historical workflow #123 completed for commit `d01a5006` and uploaded a release-variant APK using the then-configured debug-signing fallback. Later source changes removed that fallback and made release packaging fail closed without owner credentials. This historical artifact is not a valid signed release and is not current-head verification. Core #727 and later Core evidence are tied to their exact revisions; the documentation pass itself did not rerun them. The .agent4 diagnostic device proof is separate from product-app acceptance. Live provider-backed audiovisual semantic analysis and physical-device product acceptance remain open.


**Signing clarification:** An older release-variant APK used a debug-signing fallback and must not be distributed. Current source was changed to fail closed when owner-controlled release keystore secrets are absent. This assessment does not claim a newly signed release artifact.


**Historical Core test note:** Core #727 subsequently passed 445 tests and Cybara smoke-harness syntax on commit `c1e6afe4`; the earlier “queued” wording is obsolete. Later test results must be read only against their named commits, not generalized to the current source head.


**Historical CI update:** Core #727 passed 445 tests on `c1e6afe4`. Android workflow #124's intermediate state is superseded by later Android workflows and release-signing changes. No current-head build is claimed here; proper owner signing and product-app device acceptance remain open.


## Editing implementation update — 25 December 2026

A revisioned, Project-scoped Editing Project data model and Bridge lifecycle already existed in source. Core #962 passed the focused Python Editing Project tests and the new scoped MCP lifecycle tests as part of 479 tests. The Android surface creates a one-clip sequence, appends selected media sequentially, lists projects, and restores revisions. A Robolectric scenario was added for this flow, but it has not yet been confirmed green on the current source. The Kotlin UI remains uncompiled/unverified in the product app. Six scoped Editing MCP tools are available in source; live Cybara gateway execution is not yet verified. This does not establish an integrated editor. Clip split/trim/reorder, track management, timeline preview/render, executed transitions/keyframes, compositing, audio mixing, and full editing QC remain open.
