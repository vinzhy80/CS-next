# Android Agent Runtime Spike — Evidence Update

**Snapshot:** 20 December 2026  
**Scope:** Source-level feasibility assessment only. No package was installed and no Android device execution was performed.

## Decision status

No agent runtime is selected. The source inspection changes the implementation order:

1. Test Cybara's Linux ARM64 gateway inside the intended Debian-compatible userspace first.
2. Treat Hermes as a possible custom Android/Bionic rebuild, not as a package that can simply be extracted into CS app storage.
3. Do not vendor either platform until the minimal runtime, integration, licensing, and resource checks pass.

## Hermes Agent: the published Termux package is prefix-bound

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

**Assessment:** Cybara is the first candidate to test in the Debian-compatible ARM64 userspace because its upstream Linux ARM64 release/build path is closer to the selected runtime strategy. This is a test priority, not a compatibility claim. Bun's Linux ARM64 artifact still needs to be exercised in the exact app-private Debian userspace and under Android's process/lifecycle constraints.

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
| Cybara starts inside CS's embedded Debian ARM64 userspace | NOT VERIFIED |
| Cybara gateway, SQLite, authentication, streaming, and CS tool integration work on Android | NOT VERIFIED |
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
