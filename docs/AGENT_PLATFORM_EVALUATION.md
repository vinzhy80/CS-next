# Agent Platform Evaluation — Initial Evidence

> **Decision/evidence update (25 Dec 2026):** Cybara remains the single selected agent runtime. The original 20 Dec candidate comparison is historical and must not be treated as an open platform-selection exercise. The diagnostic ARM64 Debian/PRoot path, provider-backed Kilo chat, scoped MCP registration, and read-only CS tool invocation subsequently passed on the target Xiaomi Android 13 device (.agent4). This does not establish product-app integration or complete product acceptance. Current evidence is in STATUS.md and WORK_INVENTORY.md.

**Snapshot:** 20 December 2026  
**Decision:** Cybara is the selected agent platform for CS-next. Historical candidate assessments below explain the selection but do not constitute parallel implementation tracks.

## Product requirement

CS-next needs an internal agent capability with a usable graphical interface during development, reusable skills/tools, research and browser capability, multi-step execution, provider flexibility (free models and BYOK), and a path to integration inside the Content Studio Android APK. The platform must not force a paid hosted service or require a second user-facing app.

## Candidate findings

### Cybara — selected agent platform

Official project material describes a self-hosted MIT-licensed platform with a Bun-based runtime, web/desktop GUI, CLI/TUI, Android companion, skills, plugins, MCP, ACP, browser/computer-use tools, persistent memory, subagents, multi-agent routing, and a broad model-provider catalog.

Important distinction: Cybara's Android app is a **mobile companion that connects to a separately running gateway**. Its own Google Play description says the runtime does not need to run on the phone. Therefore, the Android app is not evidence that Cybara can be embedded into the CS-next APK. The project advertises Linux ARM64 packages and ARM64 container images, but this does not establish compatibility with CS-next's app-private Android userspace, lifecycle, storage, or resource budget.

Potential value:
- Could provide a substantial agent runtime and tool ecosystem instead of rebuilding these capabilities.
- Provider adapters, skill registry, MCP, browser tools, memory, and subagents overlap with capabilities CS needs.
- Self-hosted/BYOK design and MIT license are promising.

Risks / unknowns:
- Bun runtime and full dependency footprint on Android ARM64.
- Gateway lifecycle, process supervision, filesystem sandbox, browser automation and container-dependent tools in an Android app sandbox.
- Runtime RAM, storage, startup time, battery use, and background behavior on a 4 GB practical budget.
- Exact API/extension points for embedding CS Workspace/DNA/context without forking heavily.
- Actual free-model availability is provider-dependent; the platform itself does not make inference free.
- Need inspect repository activity, dependency tree, security model, and license notices before vendoring or forking.

Sources:
- https://cybara.ai/
- https://cybara.ai/features
- https://cybara.ai/download
- https://play.google.com/store/apps/details?id=com.ck.cybara
- https://cybara.ai/privacy

### Hermes Agent — strong ready-made agent, weaker direct-fit evidence

Official material describes an MIT-licensed self-hostable agent with persistent memory, self-generated skills, subagents, web search/browser automation, vision, scheduling, and desktop/CLI/web/mobile surfaces. The official plan page distinguishes self-hosted open-source use from hosted Nous Portal plans and provider costs. Hermes Mobile's hosted experience uses Nous cloud; that should not be confused with a locally embedded runtime.

Potential value: mature ready-made agent behavior and reusable skills; useful as a benchmark or possible backend.
Unknowns: embedding API, Android ARM64 runtime footprint, local UI/runtime separation, and whether its execution model fits CS Workspace/DNA cleanly.

Sources:
- https://hermesagent.com/
- https://github.com/NousResearch/hermes-agent
- https://play.google.com/store/apps/details?id=ai.nousresearch.hermes.mobile

### OpenHands — specialist, not the general CS agent

OpenHands is an established open-source coding-agent ecosystem with a self-hosted control center and support for multiple coding-agent backends. Its center of gravity is software engineering, so it is not the default choice for a general content research/production agent.

Source:
- https://github.com/All-Hands-AI/OpenHands

### Dify and Langflow — visual builders, not drop-in finished agents

These are useful for visually composing LLM apps and workflows. They may help prototype specialized research or production flows, but adopting either as the whole CS agent runtime risks creating a second platform and duplicating CS's product workflow. Evaluate only if a concrete workflow gap justifies it.

Sources:
- https://github.com/langgenius/dify
- https://github.com/langflow-ai/langflow

## Current recommendation

1. Cybara is selected as the single agent runtime for CS-next; do not run parallel Hermes/OpenHands/Dify/Langflow implementation spikes.
2. Continue the Cybara integration spike: Linux ARM64 startup, authenticated loopback API, provider-backed chat, tool call, Workspace/DNA injection, structured results, approval flow, and resource/lifecycle measurement.
3. Keep provider adapters replaceable. Validate current free-tier providers and model quotas at use time; Cybara's MIT license does not make inference free.
4. Reopen platform selection only if Cybara fails a concrete acceptance test or material new evidence changes the trade-off.


## Deeper integration findings — 20 December 2026

### Cybara's actual integration shape

The official source tree and production/mobile documentation clarify the architecture:

- Cybara is a single Bun gateway/runtime with REST APIs and SSE/WebSocket status streams. Its documented API includes chat/session, agent, provider, skills, memory, MCP, task, browser, terminal, and system surfaces.
- The mobile app is explicitly a remote API client. It does not bundle or manage the gateway. Its QR pairing issues revocable per-device tokens.
- Cybara's production guide documents a remote-first mobile shell; Docker images are available for ARM64, but Docker/container support is not equivalent to running the gateway directly inside an Android app sandbox.
- The runtime uses a local SQLite database and a configurable CYBARA_HOME; the API defaults to 127.0.0.1:4269 and supports bearer-token authentication.
- The Linux ARM64 desktop/CLI artifacts are promising for a Debian-compatible userspace. Bun's official installation documentation lists Linux ARM64 binaries and Linux kernel requirements, but does not list Android/Bionic as a supported platform. Therefore the Debian userspace route is plausible but still unproven on the target phone.

This suggests a concrete integration path worth testing: run the Cybara gateway as an app-private local service and use its REST/SSE API from the CS native UI. CS would retain its own Workspace, project, DNA, research/production UI and approval experience; a thin integration layer would map CS context/tools to Cybara agents and return structured work. Do not embed Cybara's mobile companion UI as the Content Studio UI.

### Android-specific constraints

- Bun's official support matrix documents Linux ARM64, glibc and musl distributions, but not Android/Bionic. A Debian-compatible userspace may supply glibc; it does not by itself prove kernel syscall, process lifecycle, filesystem, or Android background-execution compatibility.
- Cybara documents sandbox runtime choices including Podman, Docker, remote, and Apple sandbox. Docker/Podman are not assumed available in a normal Android app sandbox. Any tools that depend on container isolation need to be disabled, replaced, or delegated to a suitable sandbox backend; do not silently run them unsandboxed.
- Browser automation is another independent compatibility item. The platform's embedded browser and computer-use stack may carry substantial storage/RAM costs. Keep browser interaction optional and measure it separately from basic chat/tool execution.
- The phone app must supervise the gateway lifecycle, bind only to loopback, protect the gateway key in app-private storage, and handle Android process death/restart cleanly.

### Hermes browser/runtime observation

Hermes documents a local Chromium browser path and explicitly notes that on Android/Termux it expects a system Chromium package where available. That means its browser feature is not automatically portable to the embedded Debian runtime either. It remains a useful comparison for agent quality, skills, memory, and task execution, but the browser path needs a separate Android feasibility test.

### Updated candidate assessment

| Candidate | Ready-made agent runtime | GUI | Android embedded path | Current assessment |
|---|---|---|---|---|
| Cybara | Yes | Web/Tauri, desktop, mobile companion | Linux ARM64 gateway executed in Debian/PRoot on target Android device (.agent4); product-app acceptance remains open | Selected runtime; continue product integration |
| Hermes Agent | Yes | CLI/TUI plus web/mobile/desktop surfaces | Python runtime may be adaptable; browser depends on Chromium availability | Historical comparison only — not selected; no parallel benchmark |
| Pydantic AI | No; framework | No built-in product GUI | Python dependency path likely easier to isolate, but agent product must be built | Fallback if runtime platforms do not fit |
| Dify / Langflow | Agent/workflow builders | Yes, visual GUI | Server stack likely heavier and overlaps CS UI/workflow | Use only for a specific capability gap |
| OpenHands | Coding-agent platform | Yes | Server/container-oriented and coding-focused | Not the general CS agent |


### New Android-native evidence for Hermes Agent

The current official Hermes documentation changes the comparison materially:

- Hermes publishes an Android/Termux APT package for aarch64 devices. It targets Android API 24 with Bionic-native wheels and includes Python, Node.js, npm, uv, ripgrep, FFmpeg, and a prebuilt TUI/runtime closure. This is a more direct Android-native execution path than assuming a glibc Linux binary will work on Android.
- The package currently has an explicit upstream warning: **Termux is broken right now**, only the canary APT channel is published, and no stable Termux release exists yet. Android support is Tier 2 best-effort, not Tier 1.
- The Hermes Android package does not include Electron, bundled Chromium, desktop computer-use tools, Docker, or Nemo relay. Browser automation requires a system Chromium package available on PATH; background processes can still be suspended or killed by Android.
- Hermes has a gateway/Webapp architecture used by its desktop, mobile, CLI, and browser clients. It also documents an OpenAI-compatible API server. This offers integration surfaces for a custom CS UI, although the exact Workspace/DNA injection and tool-extension contract still needs verification.
- Hermes Desktop is a separate Electron surface and is not the target for CS. Its runtime/gateway can be evaluated independently from the desktop UI.

At the time of the original comparison, this made Hermes a plausible alternative for the Android runtime spike. The subsequent package inspection found its fixed Termux prefix and upstream Android limitations. The later explicit platform decision selected Cybara; Hermes is retained here only as historical comparison evidence.

### Release freshness

At the 20 December 2026 review:
- Hermes stable v1.0.7 was released 17 December, with a canary release dated 19 December.
- The latest Cybara release found was v1.0.2596, dated 19 November.

This is a recency observation only, not a quality or stability verdict. Hermes has more recent visible releases; Cybara still offers a promising Debian/Linux ARM64 gateway path.

## Historical next executable spike — superseded by .agent4 device proof

Do not vendor the full platform or copy its UI yet. First create a disposable, reproducible integration test outside the production app:

1. Pin a Cybara release/commit and inspect its license, dependency tree, install scripts, and ARM64 release artifacts.
2. Run the Bun ARM64 binary inside the same Debian-compatible userspace strategy intended for CS-next. Verify Bun version, kernel compatibility, filesystem writes, SQLite, and clean shutdown.
3. Start the Cybara gateway on loopback with authentication enabled. Verify /api/health, authenticated API access, and SSE status.
4. Configure a genuinely free provider or a BYOK provider, and verify one simple chat plus one tool call. Do not assume a provider catalog entry means the provider is free or operational.
5. Add one minimal CS-owned tool and inject a test Workspace/DNA context through the documented API/runtime extension point.
6. Measure idle/active RSS, startup time, storage growth, CPU, battery impact, and behavior after Android backgrounding/process death on the actual device.
7. Verify approval behavior and sandbox policy. If isolation cannot be maintained on Android, disable risky process/file tools or delegate them; never quietly downgrade security.
8. Only after these checks, decide whether to integrate Cybara directly, fork/adapt a small runtime layer, or select Hermes/Pydantic AI instead.

## Evidence status

- PASS (source inspection only): Cybara documents REST APIs, SSE/WebSocket, bearer-token authentication, configurable data directory, Linux ARM64 artifacts, and a remote-first mobile companion.
- PASS (source inspection only): Bun documents Linux ARM64 distributions; it does not document Android/Bionic as a supported platform.
- PASS for diagnostic scope: Cybara ARM64 startup inside the app-private Debian/PRoot userspace on the target Android phone (.agent4).
- NOT VERIFIED: full memory/resource profile, all Android lifecycle edge cases, interactive approval behavior, and end-to-end product-app CS Workspace integration.
- PASS (source inspection only): Hermes publishes an Android aarch64/Bionic Termux package containing its core runtime dependencies and gateway entrypoint.
- NOT VERIFIED: Hermes package relocation into CS app-private storage, because the upstream package assumes the standard Termux prefix.
- NOT VERIFIED: Hermes stable Android operation; upstream currently labels Termux broken, provides only a canary package, and classifies Android support as Tier 2 best-effort.
- NOT VERIFIED: Hermes browser availability on the target Android phone; its Android package does not bundle Chromium and expects system Chromium on PATH.

Sources:
- https://github.com/metaspartan/cybara
- https://github.com/metaspartan/cybara/blob/main/apps/mobile/README.md
- https://github.com/metaspartan/cybara/blob/main/docs/api.md
- https://github.com/metaspartan/cybara/blob/main/docs/configuration.md
- https://github.com/metaspartan/cybara/blob/main/docs/production.md
- https://github.com/metaspartan/cybara/blob/main/docs/security.md
- https://bun.sh/docs/installation
- https://hermesagent.com/docs/user-guide/features/browser

## Non-decisions

- Cybara is selected architecturally; production/device compatibility is not yet verified.
- No agent framework or runtime has been added as a dependency.
- No claim is made that any candidate runs inside the CS-next APK.
- Existing CS-next architecture is open to revision if evidence shows a better integration path.


## Android package and artifact inspection — 20 December 2026

The source-level inspection is recorded in [ANDROID_RUNTIME_SPIKE.md](ANDROID_RUNTIME_SPIKE.md) and supersedes any assumption that the Hermes Termux package can simply be relocated.

- Hermes's official `.deb` is built around the absolute standard Termux prefix. Its package builder stages the Bionic Python/runtime and venv at that final path; generated maintainer scripts also use the Termux absolute shell path. Unchanged extraction into CS app-private storage is not viable. A custom prefix requires a dedicated Bionic rebuild/repackaging effort and device validation.
- The upstream Hermes Termux guide currently warns that the package is broken, only canary is published, and the standard Termux prefix is required. The Android package also omits bundled Chromium, Electron, Docker, and desktop computer-use tools.
- Cybara's inspected package manifest reports version 1.0.2628. Its release workflow defines a Linux ARM64 standalone build. The standalone build embeds UI assets but explicitly externalizes multiple optional packages; the complete runtime dependency closure must be checked rather than assuming a single binary is sufficient.
- Cybara's normal Docker deployment includes root/UI dependencies and the built UI. Its mobile app remains a remote-first client, not an embedded runtime. Its configurable CYBARA_HOME, SQLite state, loopback host, and API-key authentication remain useful integration surfaces.
- Historical recommendation at the time of this source snapshot: prioritize a minimal Cybara Linux ARM64 gateway test inside the planned Debian-compatible userspace. This was superseded by the explicit Cybara selection recorded below.



## Confirmed platform decision — 20 December 2026

Cybara is the only selected agent platform for CS-next. Hermes and other platforms are not parallel candidates. This selection does not claim the Android runtime is already operational. The next work is execution of the pinned Linux ARM64 gateway, provider-backed chat/tool tests, CS Workspace/DNA injection, and target-device resource/lifecycle checks.
