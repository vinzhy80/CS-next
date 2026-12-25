# Build Agent Handoff — CS-next

> **Scope clarification (25 Dec 2026):** This is a technical handoff for the Android runtime/diagnostic path and its historical setup evidence; it is not the product definition or a blanket build gate. CS-next now also has a product APK source variant and product UI source. Use [docs/PRODUCT_GOAL.md](docs/PRODUCT_GOAL.md), [docs/PRODUCT_SPECIFICATION.md](docs/PRODUCT_SPECIFICATION.md), [docs/WORK_INVENTORY.md](docs/WORK_INVENTORY.md), and [docs/STATUS.md](docs/STATUS.md) for current product scope and evidence. Development builds and implementation may proceed independently of release acceptance. Follow [docs/EXECUTION_CONTROL.md](docs/EXECUTION_CONTROL.md).

This document defines the current build assignment and the boundaries around it. Read it before changing Android build/runtime files.

## Repository identity

- Repository: `vinzhy80/CS-next`
- Default branch: `main`
- Current product repository: this repository only.
- Do not modify `vinzhy80/CS` or `vinzhy80/HH`.
- Do not create a replacement repository or move work to Vercel/Replit.

## Important: what currently exists

The diagnostic build variant under `android/` is a **runtime diagnostic APK**, not the finished Content Studio application. Separately, source includes a product build variant and product-facing Compose surfaces (`ProductShellActivity`, `StudioActivity`, `ResearchActivity`, and `LibraryActivity`). Product UI source and CI/JVM evidence must not be confused with physical-device product acceptance. The diagnostic variant validates this chain:

1. Extract the pinned ARM64 Termux bootstrap into app-private storage.
2. Relocate the bootstrap's symlinks and script paths.
3. Run the Bionic PRoot host preparation script.
4. Provision a digest-pinned Debian 12 ARM64 rootfs using PRoot-Distro.
5. Execute the Debian PRoot probe.

It does not yet contain the Content Studio UI, a local Bridge, Workspace screens, Project screens, Research UI, media workflows, or an integrated agent runtime. Do not describe this diagnostic APK as a finished CS APK.

## Build assignment

Keep diagnostic and product build variants distinct. Build/debug APK work may support implementation, UI inspection, or a concrete runtime investigation; it is not blocked by release readiness. A release candidate still requires the separate acceptance and owner-signing evidence in `PRODUCT_ACCEPTANCE.md` and `READINESS_ASSESSMENT.md`. GitHub Actions may upload short-lived development artifacts; an artifact upload is not product acceptance or a public release.

Build and validate the existing diagnostic Android project without changing product architecture:

- Gradle project: `android/`
- Artifact-only diagnostic build workflow: `.github/workflows/android-diagnostic-apk.yml` (manual dispatch or Android/runtime source changes; no public release)
- Expected debug artifact: `android/app/build/outputs/apk/debug/app-debug.apk`
- For the next manual retest, use Gradle properties `-PdiagnosticApplicationId=app.csnext.diagnostic.agent1` and `-PdiagnosticAppLabel="CS-next Runtime Probe (Agent check 1)"` to build a side-by-side package. The diagnostic workflow now builds this `.agent1` side-by-side package.
- Bootstrap download/checksum script: `android/scripts/download-bootstrap.sh`
- Runtime setup scripts: `spikes/android-runtime/`

Use JDK 17, Gradle 8.7, Android Gradle Plugin 8.5.1, Kotlin Gradle Plugin 2.0.21, compile SDK 34, and build-tools 34.0.0 as currently configured. Check the actual project files before overriding versions.

The bootstrap archive is intentionally downloaded during the build and is not committed. Run the existing downloader and verify the pinned SHA-256 before building.

### Android 13 relocated APT and dpkg paths

The pinned Termux bootstrap is not generally relocatable: a checksum-verified scan found 591 archive entries with `/data/data/com.termux` paths, including 325 ELF files and many scripts. Rewriting symlink targets and shebangs alone cannot relocate those compiled-in references. APT's config points `apt-key` at the private prefix; dpkg receives private `--admindir` and `--instdir` options for the first PRoot installation. After that bootstrap step, host APT/dpkg operations run under PRoot with the app-owned prefix bound at the bootstrap's compiled path. PRoot-Distro is launched with the relocated Python home and explicit prefix variables. This compatibility path is covered by host-side tests, but remains unverified on Android. Android-source pushes build the standard APK and a versioned side-by-side APT retest artifact, preserving existing diagnostic installations/data.

Next retest artifact (`.agent2`): fixes the two blockers from the `.agent1` Step 4 device log. (1) Bridge authenticated `/v1/health` returned HTTP 401 because the earlier `.aptfix7` diagnostic package still held loopback port 8765 with a different token. `MainActivity` now probes the preferred loopback port with its own token/key, moves to the next free port when another process holds it, and persists it; `CsBridgeService` and `CybaraGatewayService` re-read the saved token/key/port on every restart. (2) The MCP scope field held an invalid all-zero placeholder. Step 4 now resolves the scope through the authenticated Bridge: it keeps the field when it names an existing Workspace/Project, otherwise it lists or creates a Workspace and Project (`workspace.create`, `project.create`) and saves that pair as `mcp_scope`. The button "Run Step 4 agent check (provider chat + CS tool)" starts the Bridge and Cybara gateway services, saves the selected provider/model to Cybara, applies the baseline gateway policy, registers the CS MCP servers, then runs `run-debian-agent-check.sh` inside the guest. That script finds the saved agent, sends one provider-backed `POST /api/chat` turn and requires the `CSNEXT_ANDROID_AGENT_OK` marker and a session ID, then makes real read-only `cs.list_research` and `cs.get_context` MCP calls through `POST /api/mcp/{id}/call` and requires `isError: false`. A keyed provider needs its API key entered in the provider field before the check; Kilo works anonymously on free models (`kilo-auto/free`, 200 requests/hour/IP). The workflow builds this package as `app.csnext.diagnostic.agent2` (label `CS-next Runtime Probe (Agent check 2)`, artifact `cs-next-runtime-diagnostic-agent2`). The earlier `.agent1` package (CI run `51240949540`, artifact id `17623074777`) failed Step 4 on the device with those two errors; `.agent2` device result is NOT VERIFIED.

Historical device retest (.aptfix7): the Xiaomi Android 13 log passed the initial Debian/PRoot diagnostic chain. This was superseded by the later .agent4 diagnostic run, which additionally verified provider-backed Cybara chat and scoped CS MCP calls on device. `prepare-proot.sh` passes. `install-debian-rootfs.sh` exports the relocated CA bundle and runs `proot-distro` through the wrapper; `proot-distro 5.12.0` installs `debian:bookworm-20261218@sha256:d56727949fb4f9227aeabd3a517e10b93351c379e59a05211c9a5242ee02a482` as `cs-debian`, then installs `curl`, `jq`, `python3`, `ca-certificates`, `procps` and their dependencies. `run-debian-proot-probe.sh` reports `guest_uname=aarch64`, `guest_glibc=glibc 2.36`, and passes the Debian shell, glibc, proc, and app-private rootfs write checks. The CS engine is extracted (30 files), Cybara v1.0.2628 ARM64 (194 MB) downloads and passes SHA-256 verification, and 1-tap setup completes. Step 3 self-check starts `CsBridgeService` and `CybaraGatewayService`, reports Bridge ready in 2034 ms (auth=200, unauth=401), Cybara ready in 1050 ms (health=200, unauth=401, auth=200), applies the Cybara gateway security policy, and passes a POSIX flock check inside Debian PRoot. This `.aptfix7` log predates the .agent4 provider/MCP device proof. Do not use its old NOT VERIFIED statement as current diagnostic-runtime status; product-app acceptance remains separate and open.

Previous retest: the `.aptfix4` Xiaomi Android 13 log shows the `DPkg::Path` fix works: `apt-config dump DPkg::Path` prints the app-private bin path, dpkg resolves its helpers, and APT unpacks and configures `libandroid-shmem`, `libtalloc`, and `proot`. The run then fails at `PRoot package did not install <prefix>/bin/proot` (exit 10). Root cause: Termux `.deb` payloads are rooted at `data/data/com.termux/files/usr/`, so with `--instdir=<prefix>` dpkg extracted them to `<prefix>/data/data/com.termux/files/usr/bin/proot`, not `<prefix>/bin/proot`. Fix: `configureApt()` now creates a private install root at `<filesDir>/apt-root` with `data/data/com.termux/files/usr` symlinked to the app-private prefix, sets `--instdir=<filesDir>/apt-root`, and adds `--force-script-chrootless` so maintainer scripts can run without a chroot on Android. `prepare-proot.sh` prints the apt-root symlink and both candidate proot paths on failure. Earlier `.aptfix4` build proved the relocated `DPkg::Path` works. This remains a diagnostic APK; no Android device/runtime acceptance is claimed.

## Android compatibility constraint

The diagnostic currently sets `targetSdk 28` intentionally for private sideload testing. The runtime executes binaries extracted into writable app-private storage; Android 10+ applies executable-file restrictions to apps targeting API 29+. Do not raise targetSdk to 29+ as a cosmetic modernization while retaining this execution design.

This targetSdk 28 setting is a diagnostic compatibility experiment, not approval for Play Store distribution or a final release policy. A modern-target release needs a separately designed executable packaging/loader approach.

## Runtime and security constraints

- ARM64 only for this diagnostic.
- Keep the runtime app-private.
- PRoot is not a VM or security boundary; Debian processes run with the Android app's real UID.
- Keep service endpoints loopback-only and authenticated if/when a Bridge is added.
- Do not bind the entire host `/dev`, `/sys`, shared storage, or arbitrary host paths into Debian.
- Do not add root, Docker daemon, a separately installed Termux app, laptop, or ADB as a user prerequisite.
- Do not embed credentials, API keys, provider secrets, or private tokens in source/assets.
- First provisioning requires network access and can consume substantial storage/data. Report the actual footprint and failure point.

## Required evidence in the handoff

Report each result separately. Do not collapse them into a single "build passed":

| Check | Required evidence |
|---|---|
| Source/config review | Exact commit and files reviewed |
| Bootstrap download | Successful URL/release and SHA-256 match |
| Gradle compilation | Full build log and exit code |
| APK artifact | Artifact path, file size, SHA-256 |
| APK installation | Android version/device and install result |
| Bootstrap extraction | App-private path and preflight result |
| PRoot host | Package version, loader path, host probe result |
| Debian guest | Rootfs install and command execution result |
| Device lifecycle | Foreground/background, interruption, restart behavior |
| Resource use | Peak/idle RAM, storage, CPU, and observed battery impact |

A GitHub Actions job with no runner assigned or no steps/logs is an infrastructure failure with no build verdict. Do not guess a Gradle/Kotlin error from an empty job record.

## Scope boundaries

Do not:
- replace the diagnostic with a generic web/PWA app;
- introduce orange styling or generic dashboard UI;
- add paid APIs or silently invoke paid inference;
- Cybara is the selected agent runtime for CS-next. Continue its Debian ARM64 sidecar integration; do not reopen platform selection without a concrete blocker or material new evidence. Runtime compatibility remains unverified until the device smoke test passes.
- copy legacy CS/HH code wholesale;
- rewrite Workspace/Project domain code as part of a build-only task;
- claim the finished Content Studio exists because the diagnostic APK installs.

If a source defect blocks the build, make the smallest focused fix, explain it, and record the exact commit. If a fix changes runtime assumptions or product architecture, stop and document the decision rather than silently changing direction.

## Current source-of-truth documents

- `README.md` — product direction and current entry points.
- `AGENTS.md` — shared repository guidance.
- `docs/DECISIONS.md` — product and architecture decisions.
- `docs/MIGRATION_MAP.md` — legacy component dispositions.
- `docs/STATUS.md` — evidence-based implementation status.
- `docs/ANDROID_RUNTIME_SPIKE.md` — Android/PRoot technical constraints.
- `docs/AGENT_PLATFORM_EVALUATION.md` — source-based platform evaluation; Cybara is selected, while runtime compatibility remains unverified.

If this handoff conflicts with a newer explicit decision in those files or from the owner, follow the newer decision and update this document.


## Selected Cybara runtime handoff

Cybara is the selected agent runtime. Do not restart platform comparisons or add Hermes as a parallel runtime.

The Android runtime agent should perform the following in the app-private Debian ARM64 guest after provisioning the Bionic prefix and Debian rootfs:

1. Download the pinned Cybara v1.0.2628 Linux ARM64 CLI/gateway using `spikes/cybara/download-linux-arm64.sh`. The script verifies SHA-256 against the GitHub Release asset digest. The artifact is approximately 204 MB; check app-private free storage before download.
2. Run `spikes/android-runtime/run-debian-cybara-smoke.sh` with the actual app-private `PROOT_PREFIX`, `PROOT_BIN`, `DEBIAN_ROOTFS`, `CYBARA_PACKAGE`, and `CS_DATA_DIR`. Capture the full output and Cybara gateway log if it fails.
3. Confirm authenticated loopback health, unauthenticated rejection, sessions API, SSE, SQLite creation, SIGTERM shutdown, restart, and persistence.
4. With a provider key/model configured, confirm provider credential testing, an agent chat response that reflects a synthetic Workspace DNA marker, the built-in todo tool call, and the persisted session plan. This is a runtime-context capability check, not proof that the production CS Workspace adapter is implemented. A plain chat response alone is not sufficient proof of tool execution.
5. To test provider-backed chat, set `CYBARA_PROVIDER` and `CYBARA_MODEL`. The keyless option is `CYBARA_PROVIDER=kilo` with a free model such as `kilo-auto/free`; it needs no `provider-key` file and uses Kilo Gateway anonymous access (200 requests/hour/IP, free models only, some routes log prompts). For keyed providers, place the key in the mode-600 file `CS_DATA_DIR/provider-key` (the guest reads it as `/mnt/csdata/provider-key`). Use an OpenRouter model ID ending in `:free`; for Groq, set `CYBARA_CONFIRM_GROQ_FREE=1` only after verifying the selected model and account are within the current free tier. The provider test uses disposable data and must not receive a production Cybara home.
6. To register Kilo persistently as the provider and agent in an already running guest Cybara gateway (the Android runtime wiring path, not the disposable smoke test), run `spikes/android-runtime/run-debian-register-provider.sh` with `PROOT_BIN`, `DEBIAN_ROOTFS`, `CS_DATA_DIR`, the gateway key `CYBARA_API_KEY`, `CYBARA_PROVIDER=kilo`, and `CYBARA_MODEL=kilo-auto/free`. No provider key file is needed for Kilo anonymous free access; a real Kilo key in `CYBARA_PROVIDER_KEY_FILE` or `CYBARA_PROVIDER_KEY` switches the same provider to BYOK. The wrapper removes any stale `CS_DATA_DIR/provider-key` before the run. The Android APK asset set now includes the shared `spikes/cybara` scripts beside the Android wrappers. In the diagnostic activity, the provider form selects Kilo (default), Groq, Google AI, OpenRouter, or Z.AI, takes the model ID, optional provider key, loopback gateway URL, gateway API key, and the Groq/Google free-tier checkbox, and runs the wrapper against an already running gateway. The native app does not yet start or supervise a persistent Cybara gateway.
7. To apply the CS-next baseline gateway security policy (approval `ask`, dangerous tool `block`, empty web allowlists, self-improving skills on per owner decision 2026-12-22, agent wallet access off), run `spikes/android-runtime/run-debian-apply-gateway-policy.sh` with `PROOT_BIN`, `DEBIAN_ROOTFS`, `CS_DATA_DIR`, `CYBARA_API_KEY`, and the loopback `CYBARA_GATEWAY_URL`. The diagnostic activity also exposes an "Apply security policy to Cybara" button for this. The script is idempotent and verifies the stored config through `GET /api/config`.
   After the gateway is running, register the CS MCP servers (`cs-next-project` and `cs-next-extensions`) with `spikes/android-runtime/run-debian-register-mcp-servers.sh` and `CS_ALLOW_SCOPE=WORKSPACE_UUID:PROJECT_UUID`, or use the "Register CS MCP servers" button plus scope field and the "Allow agent to save skills and install MCP/skills (audited)" checkbox. The gateway wrapper writes `/root/.cybara/gateway_key` (mode 600) and optionally binds `CS_DATA_DIR` and `CS_ENGINE_DIR`; the guest must have Python 3, curl, jq, and the CS `engine` package importable for MCP children. This specific earlier wrapper/UI implementation was not verified by the cited source-only evidence; the later .agent4 diagnostic result proves the selected diagnostic path, not every control described in this historical handoff.
8. The diagnostic activity's "Start Cybara gateway" button starts `CybaraGatewayService`, a foreground service that runs `spikes/android-runtime/run-debian-cybara-gateway.sh` (gateway bound to `127.0.0.1:4269` with auth required) and restarts it if it exits. "Stop Cybara gateway" stops the service. The app generates and stores a random gateway API key in app-private preferences and fills the gateway API key field with it. Log file: app-private `files/logs/cybara-gateway.log`. Verify start, notification, restart after process exit, Stop, and RAM use on the device; none of this is verified yet.
9. Report device model, Android version, targetSdk, available storage, download/checksum result, startup time, peak/idle RSS, and background/foreground lifecycle results. Never report PASS unless the test actually ran on the target device.

The smoke wrapper deletes `CS_DATA_DIR/provider-key` after the provider test (including failure cleanup); provide a temporary key file for this test only. No provider key is to be committed, embedded in APK assets, or written to repository logs. No paid model fallback is permitted. The current diagnostic APK is not the finished Content Studio product; this handoff tests only the embedded runtime path.
