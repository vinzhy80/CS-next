# CS-next Readiness Assessment

**Date:** 2026-12-22  
**Scope:** repository `vinzhy80/CS-next`, current working tree.  
**Question:** is CS-next ready for an end-user release or APK build, and what must be completed next?

## Verdict

**NOT RELEASE READY.** CS-next is a working domain-engine foundation with a proven x86_64 Cybara integration contract. It is not yet a usable end-user Content Studio release because the Android product shell, device runtime proof, and real production/export workflow are still missing or unverified.

| Layer | Verdict | Evidence |
|---|---|---|
| Python domain engine | **PASS** | Full local suite passes: 336 tests on Linux x86_64 (rerun after the capability-contract correction below). Covers Workspace/DNA, Project, Research evidence, Planning/Artifacts, Media, Content, Jobs, Bridge, and agent context. |
| Research evidence pipeline | **PARTIAL PASS** | Public-index discovery, source capture with SSRF guard, evidence locators, source assessment, corroboration, and human review exist and are tested. Quality/independence signals are heuristic/editorial, not publisher-reputation or truth verification. |
| Cybara gateway and MCP contract | **PASS on Linux x86_64 only** | Pinned Cybara v1.0.2628 x64: policy, CS MCP tools, extension server, live skill install, live MCP install, audit log, Filesystem server start, 18-tool discovery, and one `read_text_file` call passed in disposable gateways. Registry MCP install used `bunx --bun`; that command failed under Bun 1.3.14 and only started after updating the server record to `npx`. |
| Android product app | **PARTIAL SOURCE / EMULATOR PASS (x86_64 shim)** | `StudioActivity` (authenticated Bridge health, Workspace/DNA → Project → reference → research → planning starter workflow, brief reload/edit, and document-picker staging), `CsBridgeClient`, and supervised `CsBridgeService` passed the Step 2 flow in an x86_64 API 28 software emulator with a test-only Python runtime shim. Evidence is under `docs/evidence/step2-emulator-2026-12-22/`. Real ARM64 PRoot/device run is still not verified. |
| ARM64 Debian/PRoot runtime | **NOT VERIFIED** | No target-device execution evidence for Debian ARM64, Cybara ARM64 startup, SQLite persistence, or resource use on the phone. |
| Production, QC, export | **NOT IMPLEMENTED** | No real editing/rendering/transcoding, QC pipeline, or export bundle. Publication remains a manual, human-approved handoff only. |

## What blocked readiness in this pass

1. **Capability contract contradicted implementation.** The Bridge `/v1/capabilities` endpoint listed `research_source_quality_assessment` and `research_independent_fact_verification` under `not_implemented`, while the engine and agent context already exposed source assessment, independence signals, and cross-source corroboration. The agent system prompt also said source discovery and source assessment were unavailable.
2. **Bun-based registry MCP startup risk.** The live MCP install contract proved install and audit, but the registry-installed `bunx --bun` command failed under Bun 1.3.14. The server started only after changing the record to `npx`. This must be validated or handled before offering unverified registry MCP installs to ordinary users.

### Correction applied

- `engine/bridge.py`: moved research source assessment, source quality assessment, source independence assessment, and independent fact verification (cross-source corroboration) to `implemented`; kept publisher-reputation assessment and absolute truth verification explicitly under `not_implemented`.
- `engine/agent_context.py`: aligned `research_semantics` and the agent system prompt with implemented discovery, capture, evidence, source assessment, and corroboration. The prompt no longer claims those capabilities are missing. It still states that corroboration does not establish factual truth and that `verification_state` stays `assessment_only`.
- `tests/test_bridge.py` and `tests/test_agent_context.py`: added regression guards for the capability flags and the agent instructions.

## Remaining release blockers

| Priority | Blocker | Why it blocks a user release |
|---|---|---|
| P0 | Android product UI and navigation for Workspace/DNA, Project, Research, artifacts, Jobs, Media/Gallery, approvals | A normal user cannot complete content work yet. |
| P0 | App-owned runtime lifecycle: Bridge token, Debian/PRoot provisioning, Cybara supervision, restart recovery | The app does not yet run the proven stack end to end on a phone. |
| P0 | Android document-picker/content-URI import into `CSNEXT_IMPORT_DIR` | Native media import is not usable yet. |
| P1 | Device proof of ARM64 Debian, Cybara gateway, MCP, provider chat, SQLite persistence, and resource use | x86_64 evidence does not prove the target device. |
| P1 | One continuous user workflow from brief through research, plan, generated artifact, media, edit, QC, export, and manual publication handoff | Isolated module tests do not prove a usable product path. |
| P1 | Real media production/editing/QC/export implementation | The product currently stores metadata and plans, not finished media outputs. |
| P2 | Registry MCP installation verification and safe command handling | Third-party servers may install but fail to start, as the Filesystem server proved under `bunx`. |
| P2 | Release acceptance on a clean install with resource, storage, network-loss, and interruption tests | Device acceptance has not run. |

## Completion steps

### Step 1 — lock the truthful contracts (done in this pass)

- Keep the domain/capability contract tested.
- Exit criterion: focused tests for Bridge capabilities and agent context pass; no feature is advertised above what the code proves.

### Step 2 — complete the Android product shell

**Status (2026-12-22): x86_64 API 28 software-emulator flow PASSED with a test-only Python shim; ARM64 Debian/PRoot and real-device run NOT VERIFIED.**

- Added `StudioActivity` with an authenticated loopback Bridge health display, starter Workspace/DNA → Project → reference → research → planning workflow, project brief edit/reload, and a document picker that copies a selected content URI into `filesDir/csdata/import-staging` and calls `workspace_media.import` plus `project.media.link`.
- Added `CsBridgeClient` (bounded loopback HTTP client with bearer auth and no redirects) and `CsBridgeService` (foreground PRoot launcher that reads the app-owned token from private SharedPreferences and passes it only through the process environment).
- Added loopback-only cleartext network security config and wired the shell from `MainActivity`.
- Runtime test evidence: `docs/evidence/step2-emulator-2026-12-22/` records create, brief edit, close/reopen, document-picker staging, media import/link, authenticated health with an unreachable system proxy, token creation before Start, logs, and screenshots.
- Status details: token is created and committed before the Bridge service starts; loopback HTTP uses `Proxy.NO_PROXY`; staging is under `filesDir/csdata/import-staging`; build script includes `kotlin-stdlib.jar` and runtime assets.
- Remaining exit work: run the same flow on a real ARM64 device with the real Debian/PRoot rootfs (not the x86_64 test shim), and capture final device logs/screenshots.

### Step 3 — prove the runtime on the target device

- Install the engine package (or `CS_ENGINE_DIR`), provision Debian ARM64, start the Cybara gateway under app supervision, apply baseline policy, and register both CS MCP servers with a real Project scope.
- Verify authenticated loopback access, unauthenticated rejection, SQLite persistence across restart, forced-stop recovery, memory/storage use, and offline/network-loss behavior.
- Exit criterion: target-device logs show clean startup, restart, MCP discovery/call, and safe shutdown without orphan processes.

### Step 4 — complete one real content workflow

- Run a provider-backed Job through CS context and MCP with no paid fallback.
- Produce inspectable source evidence, editable artifacts, real imported media, and checksum-verified outputs.
- Implement the smallest real production step needed for one chosen deliverable format, plus QC and export file generation.
- Exit criterion: one representative workflow produces a real openable file with provenance, QC result, and truthful state transitions.

### Step 5 — make extension installs safe and verifiable

- Verify each installed MCP server can start, or report startup failure clearly to the operator.
- Avoid relying on an unvalidated `bunx` path; use a pinned runtime command or explicit operator repair step.
- Keep every install attempt/result in the mode-600 audit log.
- Exit criterion: an installed MCP server starts and exposes its tools on the target runtime, or the UI blocks/warns with a concrete recovery action.

### Step 6 — run release acceptance and only then build the APK

- Execute the scenarios in [PRODUCT_ACCEPTANCE.md](PRODUCT_ACCEPTANCE.md) with a first-time user, machine assertions, and device evidence.
- Build the APK only after the P0/P1 blockers are closed or explicitly scoped out by the owner.
- Exit criterion: clean-install acceptance, security checks, persistence/recovery, and resource measurements are recorded against the release revision.
