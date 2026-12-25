# Android Agent Runtime Spike — Evidence Update

**Snapshot:** 20 December 2026  
**Scope:** Cybara is selected as the agent platform. This document preserves the original source-level feasibility analysis and runtime harness; it is not the current product status.

> **Evidence update (25 Dec 2026):** The diagnostic runtime path was subsequently exercised on the target Xiaomi Android 13 device (.agent4): Debian ARM64/PRoot provisioning, Cybara ARM64 gateway, authenticated loopback health, keyless Kilo provider-backed chat, scoped CS MCP registration, and real read-only CS tool calls passed in the diagnostic package. Therefore the old blanket statement that Android device execution is pending is superseded for that diagnostic path. Product APK workflow, normal product UI, media production/editing, and end-to-end product acceptance remain separate and are not proven by .agent4. Consult STATUS.md and WORK_INVENTORY.md for current boundaries.

## Decision status

**Cybara is the selected agent platform/runtime for CS-next.** Hermes is not a parallel implementation candidate. Do not reopen platform selection unless Cybara fails a concrete acceptance test or material new evidence changes the trade-off.

The current implementation target is Cybara's Linux ARM64 gateway/CLI inside the app-private Debian-compatible userspace. Provider inference remains separate from platform licensing: Cybara is free to self-host, while model access depends on each provider's current quota, eligibility, and terms.

## Hermes Agent: alternative inspected, not selected

 the published Termux package is prefix-bound

The official Termux package is not a relocatable Linux application bundle.

Source inspection of the package builder and launchers shows:

- The Debian package payload is rooted at `data/data/com.termux/files/usr/`.
- The build assembles the runtime and Python virtual environment at the final absolute Termux prefix. Its own comments state that absolute paths and shebangs must already point to the on-device prefix.
- The package builder expects the staged Python interpreter at `data/data/com.termux/files/usr/bin/python3.14` and places the agent under `$PREFIX/lib/hermes-agent/`.
- Generated maintainer scripts use the absolute Termux shell path `/data/data/com.termux/files/usr/bin/sh`; launchers are installed under `$PREFIX/bin`.
- The official install guide explicitly requires the standard Termux prefix and says renamed Termux application packages are unsupported.

Consequently, extracting the existing `.deb` into CS's private data directory will not make it work. The package's interpreter, environment, launchers, and package scripts are built around Termux's fixed prefix. CS cannot assume it can write to another application's private directory.

A custom CS package remains technically conceivable, but it is a separate packaging/rebuild project: change the prefix at build time, rebuild or correctly stage the Bionic Python runtime and native wheels, regenerate launchers and environment paths, and validate the resulting package under the actual CS application UID. This must not be described as a simple relocation.

There is also an upstream availability issue: the official Android/Termux guide currently warns that Termux is broken, that only the canary channel is published, and that no stable Termux release is available. Android support is best-effort. The package omits Electron, bundled Chromium, desktop computer-use tools, and Docker; browser automation requires a system Chromium executable.

**Assessment:** Hermes remains a useful agent-quality/runtime comparison. Its current published Android package is not a drop-in runtime for CS-next.

## Cybara: stronger first test for the Debian ARM64 route

The inspected Cybara source currently reports version `1.0.2628` in its root package manifest.

Relevant evidence:

- The release workflow defines a `linux-arm64` standalone CLI build using Bun's `bun-linux-arm64` target. The Linux ARM64 desktop build uses the GNU/Linux ARM64 target. This is a Linux artifact, not an Android/Bionic artifact.
- The standalone build compiles the gateway entry path and embeds UI assets, but its build code deliberately leaves several packages external, including browser automation, Transformers/ONNX-related packages, and SSH support. The exact runtime dependency closure for the release artifact must be verified; do not assume the binary alone contains every feature.
- The normal Docker runtime is not a minimal binary: it installs root and UI dependencies, builds the server and UI, and runs the Bun gateway.
- The root dependency manifest includes a broad feature set (providers, channels, browser automation, media/vision packages, native modules, and other integrations). This is a footprint and compatibility risk on a phone. It does not prove every dependency is loaded at startup.
- The production guide confirms the mobile app is remote-first and connects to a separately running gateway. It is not an embedded runtime.
- Cybara supports a configurable `CYBARA_HOME`, SQLite state, loopback binding, and API-key authentication. These are useful integration properties for a CS-owned native UI and local service.

**Assessment:** Cybara is selected for CS-next. Its Linux ARM64 release/build path matches the intended Debian-compatible userspace better than Hermes's fixed-prefix Termux package. This selection is not a compatibility or performance claim. Bun's Linux ARM64 artifact still needs to be exercised in the exact app-private Debian userspace and under Android's process/lifecycle constraints.

## Minimal test scope

Keep the first test deliberately small. Do not bring up every Cybara capability on the phone at once.

1. Verify the pinned Linux ARM64 artifact's provenance, checksum, license notices, dynamic-library requirements, and external runtime files.
2. Start the gateway inside the same Debian-compatible userspace planned for the APK. Use an app-private `CYBARA_HOME`.
3. Confirm it binds only to loopback, requires authentication, serves its health endpoint, and can shut down cleanly.
4. Verify SQLite persistence across a stop/restart.
5. Connect a custom CS test client and verify one authenticated chat request and streaming/status updates.
6. Configure one explicitly free provider or a user-supplied BYOK provider. Verify one model response; do not infer free availability from a provider name.
7. Verify Workspace/DNA context injection and one minimal CS-owned tool through a documented extension point.
8. Measure cold start, idle/active RSS, CPU, storage growth, and behavior after screen-off, backgrounding, and process death on the target phone.
9. Keep browser, computer-use, Docker/Podman, messaging channels, wallet features, and other optional subsystems disabled until their individual Android compatibility and resource costs are demonstrated.
10. Verify approval semantics and filesystem/process boundaries before exposing tools that can modify user files or run commands.

## Evidence boundaries

| Item | Status |
|---|---|
| Hermes package requires the standard Termux prefix | PASS — source inspection |
| Hermes package can be extracted unchanged into CS app-private storage | FAIL — fixed prefix and absolute paths make unchanged relocation incompatible |
| A custom Hermes Bionic build for CS's own prefix is possible | NOT VERIFIED |
| Hermes upstream Termux package is currently a stable supported install | FAIL — upstream docs warn it is broken and only canary is published |
| Cybara provides a Linux ARM64 standalone build path | PASS — source inspection |
| Cybara standalone artifact contains every optional runtime dependency | NOT VERIFIED |
| Cybara starts inside CS's embedded Debian ARM64 userspace | PASS — diagnostic .agent4 device run |
| Cybara gateway, SQLite, authentication, streaming, and CS tool integration work on Android | PARTIAL PASS — .agent4 verified authenticated gateway, provider-backed chat, and scoped read-only CS MCP calls; do not infer every persistence/streaming/lifecycle case |
| Any candidate meets the practical 4 GB RAM target | NOT VERIFIED |

## Source files inspected

Hermes Agent:
- `scripts/termux/build_deb.sh`
- `scripts/termux/build.py`
- `scripts/termux/launchers.py`
- `scripts/termux/build_environment.py`
- `scripts/termux/validate_installed.py`
- `apps/docs/content/en/getting-started/termux.md`

Cybara:
- `package.json`
- `.github/workflows/release.yml`
- `Dockerfile`
- `scripts/build-standalone-cli.ts`
- `scripts/package.ts`
- `src/index.ts`
- `docs/production.md`
- `docs/configuration.md`

Upstream references:
- https://github.com/NousResearch/hermes-agent
- https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/getting-started/termux.md
- https://github.com/metaspartan/cybara
- https://github.com/metaspartan/cybara/blob/main/.github/workflows/release.yml
- https://github.com/metaspartan/cybara/blob/main/scripts/build-standalone-cli.ts
- https://github.com/metaspartan/cybara/blob/main/docs/production.md


## Cybara sidecar build path — additional source inspection

The upstream `scripts/build-sidecar.ts` is a more relevant reference than treating the CLI release binary as a complete package:

- It explicitly maps Linux ARM64 to Bun target `bun-linux-arm64` and Tauri target `aarch64-unknown-linux-gnu`.
- It compiles the gateway entry `src/index.ts` as a standalone sidecar, then stages companion resources beside it.
- Staged resources include a target-specific Bun runtime for language-server processes, bundled plugins, browser extension, `secp256k1.wasm`, selected `node_modules`, target-specific ONNX native assets when available, Playwright packages, and the built UI.
- The official desktop documentation describes the same sidecar contract and says Linux ARM64 is a custom/source packaging target rather than a normal supported Linux desktop release.
- The sidecar builder also stages a computer-use driver and a Docker browser sandbox context. Those features are not assumed usable inside an ordinary Android app sandbox and should not be enabled just because the files are present.

This makes the **gateway sidecar + explicitly selected resources** the right artifact to investigate for CS, rather than bundling Cybara's desktop/mobile GUI. It also means the true package is larger than one executable. A CS-specific packaging variant should measure and include only the dependencies needed for the enabled feature set, while preserving upstream license notices and dependency attribution.

The build path is still GNU/Linux ARM64. It does not prove Android compatibility, and its resource set may include optional capabilities that CS will deliberately leave off. The initial test should start the gateway and validate authenticated API + SQLite before adding browser, CUA, LSP, or local embedding support.


### Release workflow clarification

A second pass over the current release workflow and `scripts/build-sidecar.ts` confirms that the project has an explicit Linux ARM64 sidecar target (`bun-linux-arm64` / `aarch64-unknown-linux-gnu`). The Linux ARM64 Tauri packaging job is marked best-effort (`continue-on-error`), so the presence of a matrix entry is not proof that every release publishes a usable ARM64 package.

The sidecar build is more useful than the generic standalone CLI package for our integration:
- It compiles the gateway server entry (`src/index.ts`).
- It stages a platform-specific Bun sidecar and companion runtime assets.
- It stages selected `node_modules`, including platform-specific ONNX native assets when available, Playwright packages, UI assets, plugins, browser extension, CUA driver, and other support files.
- This package contract gives us a concrete starting point for a CS-specific, reduced-resource profile. It also confirms that the gateway executable alone is not the complete runtime package.

The upstream desktop documentation describes Linux ARM64 as a custom/source packaging target rather than part of the normal documented Linux desktop release set. For CS, we should build or obtain the sidecar plus its resources, extract only the needed runtime into app-private storage, and omit optional desktop-only pieces after verifying they are not required by the enabled gateway path.

This does not change the compatibility status: the artifact is GNU/Linux ARM64, not Android/Bionic, and it has not been run inside CS's embedded Debian userspace.


## Legacy CS Android runtime: reusable lifecycle, different Linux userspace

A read-only inspection of `vinzhy80/CS` confirms that the old APK already contains substantial Android runtime infrastructure. It must be treated as a source of reusable implementation patterns, not copied as a whole.

What exists in the legacy repository:

- The Android app uses Kotlin/Jetpack Compose and bundles a Termux ARM64 bootstrap inside the APK. It extracts the bootstrap to the app-private `filesDir/usr` prefix and uses `filesDir/home` for application/runtime data. A separate Termux app is not required.
- `BootstrapInstaller.kt` handles bootstrap archive extraction, symlink relocation, shebang rewriting, APT configuration, and prefix health checks.
- `LinuxRuntimeManager.kt` owns a loopback Bridge on port 18950, a random 256-bit per-install token in `noBackupFilesDir`, process launch, setup state, and runtime health. Its environment is explicitly Bionic/Termux-oriented: `PREFIX`, `TERMUX_PREFIX`, `LD_LIBRARY_PATH`, `LD_PRELOAD=libtermux-exec.so`, and Termux APT/DPKG paths.
- `StudioForegroundService.kt` manages the long-running local service and a notification stop action. `MainActivity.kt` starts setup and the service.
- The existing runtime document explicitly describes this as a Termux-derived ARM64 userspace, not Debian. First boot downloads and installs Node.js, Python/pip, CA certificates, and FFmpeg/FFprobe from Termux package repositories; the complete runtime is not offline-bundled.
- The legacy Android Gradle configuration is ARM64-first but uses `targetSdk 28` as a workaround for executing binaries from app data. That value must not be copied into CS-next without a separate Android compatibility and security review.
- `LinuxRuntimeManager.kt` is also a very large mixed file containing many product DTOs and Bridge API methods. It should not be ported wholesale as a runtime abstraction.

Reusable ideas to extract after review: Android foreground-service lifecycle, explicit process ownership/shutdown, loopback-only authenticated Bridge, app-private token storage, bootstrap integrity checks, safe archive extraction, and resumable setup state. Do not carry over the Termux-specific package manager, Bionic preload environment, old target SDK, old UI, or monolithic manager without a clear reason.

## Debian userspace route: PRoot is plausible, with material trade-offs

The official Termux PRoot-Distro project documents running Debian/other Linux ARM64 userspaces on Android without root or a Docker daemon. It uses PRoot to emulate chroot/mount behavior by intercepting system calls through `ptrace`.

This creates a possible bridge between the existing Android app-private runtime pattern and Cybara's GNU/Linux ARM64 binary:

1. Keep only the minimal Android/Bionic host components needed to launch and supervise PRoot.
2. Store a minimal Debian ARM64 root filesystem under CS app-private storage.
3. Launch the Cybara Linux ARM64 gateway as a foreground child process inside that Debian rootfs.
4. Keep the native CS UI and authenticated local Bridge outside the Debian rootfs; expose only the required loopback API.
5. Do not launch Cybara in daemon/detach mode. Android owns the PRoot process lifecycle and restarts it deliberately after process death.

Important limitations from upstream PRoot documentation:

- Every guest syscall is intercepted by `ptrace`; filesystem-heavy work and package installation are noticeably slower.
- PRoot does not provide real root, namespaces, cgroups, FUSE, or a working full init/service-manager environment.
- A PRoot process cannot detach from the process it is tracing. The app must supervise the foreground process tree.
- It cannot run nested inside another PRoot.
- This is not equivalent to a VM or a kernel container.

Bun's current official Linux documentation says it recommends kernel 5.6+, but can run on kernels as old as 3.10 with graceful fallback. Its Linux ARM64 build is a glibc target; the Debian rootfs supplies glibc. This is a compatibility hypothesis, not proof for the target phone. The device's actual kernel version, PRoot behavior, Bun startup, and Cybara process lifecycle must be measured on-device.

**Updated runtime hypothesis:** a small Bionic host layer + minimal Debian ARM64 rootfs under PRoot + Cybara gateway sidecar is currently the most direct way to preserve the requested Debian userspace while reusing the legacy Android lifecycle concepts. It is not approved until the target-device spike passes and the overhead fits the practical 4 GB RAM budget.

Sources:
- https://github.com/termux/proot-distro
- https://bun.com/docs/installation
- https://bun.com/docs/compiler/executables


### PRoot wrapper hardening and source-verified contract

A review against the upstream Termux PRoot source and man page confirmed that `--rootfs`, `--change-id`, `--kill-on-exit`, `--link2symlink`, `--cwd`, and `--bind` are supported by the Termux PRoot build. The wrapper has been narrowed to bind only `/dev/null`, `/dev/zero`, `/dev/urandom`, `/proc`, and the two explicit CS-owned package/scratch directories; it no longer binds the entire host `/dev` or `/sys`. It also checks for the core utilities used by the smoke harness before launch.

**Security qualification:** PRoot is not a security boundary or a VM. The Debian process runs with the Android app's real UID and can access paths available to that UID plus any explicitly bound host paths. The fake root identity does not grant Android root privileges. The wrapper is a process/runtime compatibility test only; it must not be used as justification to expose broad filesystem, shell, browser, or computer-use tools to the agent.

The upstream PRoot-Distro documentation confirms ptrace syscall overhead, no real namespaces/cgroups/FUSE, and no full init/service-manager support. The first runtime profile must therefore remain a single foreground gateway process supervised by the Android foreground service, not systemd or detached daemons.


## Android executable-code policy: critical targetSdk constraint

A further Android platform check reveals a constraint that must be resolved before selecting the runtime packaging model:

- Android 10's official behavior-change documentation states that apps targeting API 29 or later cannot directly `execve()` files from their writable app home directory. This is the W^X restriction; downloaded/extracted executables under `filesDir` are affected.
- The legacy CS app explicitly uses `targetSdk = 28` for this reason. This is not an arbitrary old setting: it is directly connected to the chosen app-private executable-runtime design.
- The current PRoot wrapper assumes both the Bionic PRoot executable and the Debian/Cybara files are executable from app-private storage. That assumption is only viable under the targetSdk/SELinux behavior actually present on the device. PRoot does not automatically bypass the host app's executable-file policy.
- For a private sideloaded APK on the user's Android 13 device, retaining targetSdk 28 is a candidate compatibility strategy consistent with the legacy app's tested design, but it is not yet verified on the target device and has Android behavior/notification/background-service trade-offs. It must not be silently raised to 29+ while continuing to execute binaries from writable app data.
- A modern-target alternative would require packaging executable code in APK-controlled native-library locations (or another supported loader/package architecture) and carefully handling the glibc Debian rootfs and dynamically loaded executables. That is a separate design, not a trivial Gradle setting.

**Updated decision:** before writing the CS-next Android shell, make the APK delivery mode explicit: private sideloaded build can test the targetSdk 28 path first; a Play-distributed/modern-target build needs a different executable packaging strategy. Do not assume the two modes can share an identical runtime installer.


## Bionic PRoot host preparation: package and loader contract

The legacy CS bootstrap is a Termux-derived Bionic prefix with APT/DPKG. It does not prove that PRoot is already installed. The official Termux package recipe identifies PRoot's runtime dependencies as `libandroid-shmem` and `libtalloc`, and installs the unbundled guest loader under `$TERMUX_PREFIX/libexec/proot/loader`. The package build also compiles a Termux-prefix default for that loader path.

The upstream PRoot source confirms that runtime `PROOT_LOADER` takes precedence over the compiled-in default. That makes a relocated app-private Termux prefix viable in principle, provided the app supplies the matching library path and the guest loader explicitly. The Termux execution documentation also explains why `LD_PRELOAD` must be cleared before PRoot launches Debian/glibc programs: Termux's `termux-exec` preload is specific to the Bionic host environment.

A new preparation script, `spikes/android-runtime/prepare-proot.sh`, installs the official `proot` package through the bootstrap's signed APT repositories, verifies the host executable and loader exist, sets `APT_CONFIG` to the app-private prefix configuration, sets `PROOT_LOADER` to the relocated app-private path, clears `LD_PRELOAD`, and runs the PRoot help command as a first host-side smoke check. Explicit `APT_CONFIG` is required because the relocated bootstrap's APT binary otherwise looks for its compiled-in Termux path and cannot find the app-private dpkg state. This is a package-manager installation path, not an APK-bundled binary yet; it requires network access during setup and a working Termux APT keyring.

**Not yet proven:** the exact pinned bootstrap archive's package state, APT keyring freshness, PRoot launch under the CS app UID, Debian guest execution, and Android targetSdk executable policy. The preparation script must run inside the app's own process environment; a shell success on a desktop does not establish Android compatibility.

The current test sequence is now:
1. Install the existing Bionic bootstrap into app-private storage.
2. Run `prepare-proot.sh` and capture package version, loader path, and host smoke result.
3. Run `run-debian-proot-probe.sh` with `PROOT_BIN` pointing to the installed PRoot binary and with the relocated loader/library environment.
4. Only after that passes, proceed to the Cybara gateway smoke test.

Upstream source references:
- https://github.com/termux/termux-packages/blob/master/packages/proot/build.sh
- https://github.com/termux/proot/blob/master/src/execve/enter.c
- https://github.com/termux/termux-packages/wiki/Termux-execution-environment

### Relocated prefix invocation

Both Android Debian wrappers now accept `PROOT_PREFIX`. When provided, they:
- clear `LD_PRELOAD` so Termux's Bionic exec hook is not inherited by the Debian guest;
- add `$PROOT_PREFIX/lib` to `LD_LIBRARY_PATH`;
- set `PROOT_LOADER=$PROOT_PREFIX/libexec/proot/loader` to override the standard Termux-prefix default;
- set a writable PRoot temporary directory under the app-private prefix.

The expected invocation after `prepare-proot.sh` is:
```bash
PREFIX=/app-private/files/usr bash spikes/android-runtime/prepare-proot.sh
PROOT_PREFIX=/app-private/files/usr \
PROOT_BIN=/app-private/files/usr/bin/proot \
DEBIAN_ROOTFS=/app-private/debian-rootfs \
bash spikes/android-runtime/run-debian-proot-probe.sh
```
The paths above are placeholders for values supplied by the Android app; they are not actual device paths. The command sequence is documented, not yet executed.
## Debian rootfs provisioning: pinned OCI image

Added `spikes/android-runtime/install-debian-rootfs.sh`. It installs the official Termux `proot-distro` package into the app-private Bionic prefix and uses its OCI pull/extraction implementation to provision Debian 12 Bookworm ARM64. The image is pinned to the ARM64 architecture-specific manifest digest for `debian:bookworm-20261218` (`sha256:d56727949fb4f9227aeabd3a517e10b93351c379e59a05211c9a5242ee02a482`), rather than trusting a mutable tag alone.

PRoot-Distro's current documentation supports Docker/OCI references pinned by digest and verifies the image document, architecture manifest, config, and layers. Its current Termux package recipe declares dependencies on `proot`, `python`, and `python-pip`; this is a nontrivial setup footprint, but Python is already part of the intended CS engine runtime. The app invokes it as an internal provisioning helper; the user does not install a separate Termux app.

The expected rootfs path follows the official PRoot-Distro storage layout: `$PREFIX/var/lib/proot-distro/containers/cs-debian/rootfs`. The installer checks for Bash and `/usr/bin/env` before reporting success. It does not yet prove guest execution; the next step is to run the separate Debian PRoot probe against this rootfs.

Image provenance and digest reference: https://docker.debian.net/ (Debian official image artifacts, 2026-12-18 snapshot).
PRoot-Distro references:
- https://github.com/termux/proot-distro/blob/master/README.md
- https://github.com/termux/proot-distro/blob/master/proot_distro/paths.py
- https://github.com/termux/termux-packages/blob/master/packages/proot-distro/build.sh

## Cybara decision and execution harness — 20 December 2026

- Cybara is the single selected agent platform for CS-next. Earlier candidate-comparison text in this document is historical evidence only; it does not reopen the decision.
- Pinned the inspected Linux ARM64 CLI release artifact at Cybara v1.0.2628. GitHub Release metadata reports SHA-256 `d3db648a9abb19c6a1d19e81b70163daefc46974fec5d0bbfd138e5939a1eede` and an artifact size of approximately 204 MB. This is a large download and must be included in storage budgeting.
- Added `spikes/cybara/download-linux-arm64.sh` to download the pinned artifact into an app-private package directory, verify SHA-256, check available storage, and report the binary version.
- Added `spikes/cybara/run-provider-smoke.sh` to configure/test a Groq or OpenRouter provider, create a disposable research agent, and verify a provider-backed chat response. It accepts a model ID explicitly; it does not assume a model is free or available.
- Wired the optional provider test into the existing Debian/PRoot smoke harness and added jq to Debian guest prerequisites. Provider credentials are never printed by the harness.
- Historical note superseded by .agent4: the pinned ARM64 Cybara runtime was downloaded/checksummed and executed in the target device's Debian/PRoot diagnostic path; authenticated provider-backed chat and scoped read-only CS MCP calls passed. Do not generalize this to full product-app acceptance, complete resource profiling, every lifecycle case, or real audiovisual semantic interpretation.
