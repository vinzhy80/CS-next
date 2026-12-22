# CS-next — Current Status

**Snapshot:** 22 December 2026
**Repository:** `vinzhy80/CS-next`  
**Latest implementation focus:** Workspace-owned reference, media, and knowledge libraries; Project links; Gallery index; and relevance-ranked agent context. This is domain foundation work, not an APK/runtime completion claim.

**Current readiness verdict (2026-12-22):** **NOT RELEASE READY.** The Python domain suite passes locally and the Cybara contract is proven on Linux x86_64, but the Android product shell, target-device ARM64/PRoot proof, and real production/export path are still missing. See [READINESS_ASSESSMENT.md](READINESS_ASSESSMENT.md) for the evidence and completion steps. Older snapshot sections below are historical records, not current status.

**Local suite at commit `51df765` (22 December 2026):** PASS — 341 tests, `python3 -m unittest discover -s tests`, Python 3.12.3, exit 0. Older entries below that report 9/9, 277, 285, or "NOT VERIFIED" tests are historical and do not describe the current suite.

**Current cross-session authority:** Read [docs/SESSION_STATE.md](SESSION_STATE.md) before every session and append a handoff after every session. Follow [docs/EXECUTION_CONTROL.md](EXECUTION_CONTROL.md) for ownership and stage gates. This restriction is not project-wide and does not prohibit other assigned agents. Record exact execution evidence. APK build remains gated until system and end-to-end readiness conditions pass.

## Completed in CS-next

- Private repository created; owner verified as `vinzhy80`.
- Added project README, shared agent guidance, product/architecture decisions, migration map and status.
- Added `.gitignore` for secrets, local Workspace/runtime data, build output and generated APKs.
- Added minimal Python package metadata with no runtime dependencies and a `csnext-workspace` CLI entry point.
- Implemented the first local Workspace domain slice:
  - `engine/workspaces.py`: create, list, get and update DNA.
  - Workspace records use isolated UUID directories and atomic JSON persistence.
  - Name validation, duplicate-name checks, bounded DNA size, ID validation and symlink/path checks are included.
  - `engine/workspace_cli.py`: JSON CLI for create/list/get/update-dna.
  - `tests/test_workspaces.py`: tests for persistence, isolation, duplicate names, invalid input, traversal and symlink rejection.
- Added a lightweight Python unittest GitHub Actions workflow.
- No legacy source files have been copied yet.
- No changes made to `vinzhy80/CS` or `vinzhy80/HH`.
- Added `docs/AGENT_PLATFORM_EVALUATION.md` with deeper source-based evaluation of Cybara, Hermes Agent, Pydantic AI, Dify/Langflow, and OpenHands.
- Inspected Cybara's official API, mobile companion, production, configuration, security, and agent-runtime documentation. Confirmed its mobile app is a remote client, while the Bun gateway exposes REST and SSE/WebSocket interfaces and supports local authenticated operation.
- Inspected Hermes Agent's current Android/Termux, platform support, gateway, API server, mobile, and browser documentation. Its Android aarch64/Bionic package is Tier 2 best-effort, uses a fixed Termux prefix, and upstream warns that Android background processes may be terminated. Hermes was not selected.
- Revised `docs/DECISIONS.md` and `AGENTS.md`: CS-next may adopt a ready-made agent runtime and replace its own orchestration if evidence supports it. Existing architecture is not protected from replacement.

## Legacy source inspection

- Read legacy README, AGENTS, AI_START_HERE, PROJECT_STATE and ROADMAP.
- Read Product Constitution, System Architecture, Local Linux Runtime, and partial Source Inventory.
- Inspected Android Gradle configuration, manifest, MainActivity, StudioCoreIntegrity, Bridge entrypoint and provider registry.
- Confirmed substantial source exists, but this inspection is not a full code audit or runtime validation.
- Important runtime finding: legacy Android packages a Termux-derived ARM64 userspace in app-private storage; it is not a separate Linux kernel/VM and first boot downloads additional packages.

## Workspace, media, Knowledge, and Gallery foundation — 20 December 2026

- New Project reference creation now writes one canonical Workspace reference and adds an explicit Project link. Workspace reference CRUD and Project link/unlink operations are exposed through the Bridge. Legacy Project-local reference records remain readable; no automatic migration or deletion is performed.
- Workspace Media Library now stores reusable media files once with SHA-256 metadata. Projects explicitly link Workspace assets; Project media listings and Content asset validation can resolve those linked assets. Legacy Project-local media remains supported.
- Workspace Knowledge Library now stores curated findings with explicit Workspace Reference IDs, optional originating Project/Research provenance, and candidate/accepted/deprecated states. Accepted Knowledge requires at least one source; if derived from Research, the originating verdict must be supported or mixed and all source references must be retained. Knowledge must be explicitly linked to a Project before it enters that Project's agent context.
- Workspace Gallery is implemented as a read-only index over Project Content and Project-visible media. It returns canonical resource IDs and does not duplicate files or claim that rendering/export has happened.
- Agent context now includes linked Workspace Knowledge and ranks bounded records using the active instruction, Project brief, Workspace DNA, and Project overrides. This is lightweight lexical relevance ranking, not semantic/vector retrieval.
- Bridge exposes Workspace media, Workspace Knowledge, Project linking, and Gallery operations. Tests have been added for these domain and Bridge flows.
- Bridge media import is restricted to the dedicated CSNEXT_IMPORT_DIR staging root, mounted by the Debian launcher at /mnt/csimport. The native Android Storage Access Framework adapter that copies selected content URIs into staging is still NOT IMPLEMENTED; therefore media import is not ready for the native UI.
- These are source changes only. **Unit tests have NOT BEEN EXECUTED** in this environment. No GitHub Actions workflow was triggered for this work. Do not treat test definitions or committed source as runtime proof.

## Verification

- Workspace implementation, CLI, package metadata and test definitions are present.
- **GitHub Actions execution: NOT VERIFIED**. No run was returned for the workflow push commit.
- **Repository unit-test suite: NOT VERIFIED**. Test definitions have not yet been executed against the checked-out repository.
- **CS-next build/APK/install/Android ARM64 runtime: NOT VERIFIED**.
- **End-to-end Workspace UI flow: NOT IMPLEMENTED**.
- Provider calls, research, media import, rendering, Gallery playback and export remain NOT VERIFIED in CS-next.
- Provider free quota/availability and physical-device memory/lifecycle behavior remain NOT VERIFIED.
- Bun/Cybara startup inside the intended embedded Debian ARM64 userspace remains NOT VERIFIED.
- Hermes Android/Bionic package relocation into CS app-private storage remains NOT VERIFIED; upstream's Termux package is currently flagged broken and Tier 2 best-effort.
- Hermes gateway startup and browser/tool availability inside CS's Android runtime remain NOT VERIFIED.
- Cybara gateway integration with CS Workspace/DNA, one CS-owned tool, and the Android app lifecycle remains NOT VERIFIED.
- Hermes runtime/browser compatibility on the target Android device remains NOT VERIFIED.

## Next implementation work

1. Continue only with the selected Cybara Linux ARM64 gateway/sidecar inside the intended Debian-compatible userspace; verify startup, SQLite persistence, authenticated loopback API, SSE, shutdown, restart, and recovery.
2. Validate provider-backed chat and tool calling using currently free Groq API-tier and OpenRouter free-model options; verify account eligibility, current quotas, model tool-calling support, and that no paid fallback can occur.
3. Inject CS Workspace/DNA context and one CS-owned tool through documented Cybara extension points; verify approval and data-boundary behavior.
4. Measure resource use and Android lifecycle behavior on the actual target device. Verify sandbox assumptions before exposing filesystem/process tools.
5. Build the CS adapter and product integration around Cybara after the sidecar contract is proven. Do not restart platform selection absent a concrete blocker or material new evidence.
6. Continue independent Content Studio domain/UI work; APK build remains delegated. Execute tests when usable runner/local evidence is available.

This status is an evidence snapshot, not a rigid phase gate. Independent work may proceed when a particular validation path is unavailable.


## Android runtime source inspection update — 20 December 2026

- Inspected Hermes Termux package build, environment assembly, generated launchers, validation, and installation documentation. The published package is fixed to `/data/data/com.termux/files/usr`; its Python environment and launchers are assembled with absolute prefix paths. **Unchanged extraction into CS app-private storage is not a viable integration path.** A custom CS-prefix Bionic build would be a separate rebuild effort.
- Confirmed the upstream Hermes Android guide currently warns that Termux is broken, only canary is published, and the package requires the standard Termux prefix.
- Inspected Cybara's current package manifest, Linux ARM64 release workflow, standalone build script, packaging script, Dockerfile, production guide, and configuration. Cybara has a Linux ARM64 gateway build path and configurable private state/API auth, but its standalone build externalizes some optional dependencies and its full feature dependency set is broad.
- Updated candidate order: Cybara is first for the Debian ARM64 runtime spike; Hermes is a custom Bionic rebuild/benchmark candidate only. No runtime is approved.
- Added `docs/ANDROID_RUNTIME_SPIKE.md` with source evidence, constraints, test scope, and explicit verification boundaries.
- **Still NOT VERIFIED:** any candidate running inside the intended embedded Debian userspace or on the target phone; provider calls; Workspace/DNA injection; RAM/storage/lifecycle behavior; APK integration.


## Immediate next step

The next executable target is the Cybara Linux ARM64 **gateway sidecar plus its required runtime resources**, not the desktop/mobile UI. Upstream `scripts/build-sidecar.ts` explicitly maps this target and stages its resources. Prepare a minimal CS-specific package profile that starts the gateway and verifies authenticated loopback API + SQLite first; leave browser, computer-use, Docker sandbox, LSP, messaging, and local embedding disabled until independently justified and measured.

Hermes's existing Termux package no longer needs a relocation investigation: source inspection established that unchanged relocation is incompatible with its fixed prefix. Revisit Hermes only if a custom Bionic package build becomes a worthwhile separate path.


## Cybara smoke harness — 20 December 2026

- Added `spikes/cybara/run-smoke.sh` to validate a built Linux ARM64 sidecar in the intended Debian-compatible userspace: authenticated loopback health, unauthenticated request rejection, sessions API, SQLite creation, SIGTERM shutdown, restart, and SQLite persistence.
- Shell syntax check: **PASS** (`bash -n` on the same script content before commit).
- Runtime execution: **NOT VERIFIED**. The script has not been run against a Cybara ARM64 sidecar or on the target Android device.
- The harness does not make provider calls and does not claim to test agent quality, Workspace/DNA injection, browser automation, or RAM limits.


## Workspace validation and CI investigation — 20 December 2026

- Found and fixed a real validation gap: Workspace names previously accepted path separators even though the test suite expected traversal-like names to be rejected. The name validator now rejects `/`, `\\`, `.` and `..`.
- Expanded invalid-name coverage to include POSIX-style and Windows-style path segments.
- Executed the fetched repository source snapshot locally in Python 3.13.5: **9/9 Workspace unit tests PASS**.
- Executed `bash -n` against the Cybara smoke harness in Bash 5.2.37: **PASS**.
- GitHub Actions run #2 and run #3 both concluded `failure`; the GitHub API returned no job steps and the job-log download returned `BlobNotFound`. Therefore the cause is **unresolved** and those runs do not establish whether the tests passed or failed on the runner.
- A new workflow run (#5) was queued after the expanded tests. Its result is pending at this snapshot.
- Do not label the repository CI as passing until a run exposes completed steps and a successful conclusion.


## CI follow-up — 20 December 2026

- GitHub Actions run #5 also concluded `failure` with an empty steps list; downloading its job log returned `BlobNotFound`.
- Three consecutive workflow jobs have failed without exposing step output. This is an unresolved runner/workflow execution problem, not evidence that the local test suite failed. The local source-snapshot result remains 9/9 passing.
- Further blind reruns are paused. Resume CI diagnosis only when job-level logs or runner diagnostics are available; meanwhile keep local test evidence separate from GitHub Actions status.


## Legacy Android runtime and Debian-host assessment — 20 December 2026

- Read-only inspection of `vinzhy80/CS` confirms its existing APK already has useful Android lifecycle and Bridge patterns: Kotlin/Compose, app-private bootstrap extraction, foreground service, loopback Bridge, random per-install auth token, process supervision, and runtime health/setup state.
- The legacy Linux userspace is explicitly Termux-derived/Bionic, not Debian. Its manager sets Termux paths and `LD_PRELOAD=libtermux-exec.so`; its first boot installs Node/Python/FFmpeg from Termux APT. Do not port this runtime wholesale into CS-next.
- Reusable Android concepts are documented in `docs/ANDROID_RUNTIME_SPIKE.md`. The legacy `targetSdk 28` workaround and monolithic `LinuxRuntimeManager.kt` require review rather than direct copying.
- Investigated the official PRoot-Distro approach: it can run Debian ARM64 userspace on Android without root, but incurs ptrace syscall overhead and lacks namespaces/cgroups/full init; processes must remain supervised in the foreground. This is a plausible way to run Cybara's glibc Linux ARM64 gateway while keeping the user-facing app native.
- **Next executable spike:** minimal Bionic PRoot launcher + Debian ARM64 rootfs + Cybara gateway sidecar, with loopback auth and process supervision. Measure kernel compatibility, startup, RSS, filesystem overhead, stop/restart, and Android background behavior before committing to this route.
- No files were changed in `vinzhy80/CS` or `vinzhy80/HH`.


## Debian PRoot smoke wrapper — 20 December 2026

- Added `spikes/android-runtime/run-debian-cybara-smoke.sh`. It runs the existing gateway smoke test inside an app-private Debian ARM64 rootfs through a host-side Android/Bionic PRoot executable, keeping PRoot in the foreground for Android service supervision.
- Wrapper shell syntax check: **PASS** (`bash -n` on the same script content before commit).
- Runtime execution: **NOT VERIFIED**. It requires a real Android/Bionic PRoot binary, Debian ARM64 rootfs, and Cybara sidecar resource package; none have been installed or executed on the target phone.


## PRoot wrapper hardening — 20 December 2026

- Reviewed the PRoot invocation against the upstream Termux PRoot source and man page; the selected options are supported by that PRoot build.
- Reduced host mounts: no whole `/dev` or `/sys` bind. The wrapper now exposes only null/zero/urandom device nodes, `/proc`, and the two explicit CS-owned package/scratch paths. Added checks for core utilities used by the smoke harness.
- Updated CI to syntax-check both shell harnesses.
- Reaffirmed that PRoot is not a security boundary: it runs under the Android app's real UID and fake root does not grant Android privileges. It cannot provide namespaces/cgroups/full init. Gateway stays foreground-supervised; no detached services.
- Syntax validation still needs a new GitHub Actions result; Android/PRoot runtime remains untested.


## Android W^X constraint — 20 December 2026

- Verified Android 10 official behavior-change documentation: apps targeting API 29+ cannot directly execute binaries from their writable app home directory. This directly affects the proposed app-private PRoot + Debian rootfs + Cybara binary model.
- Confirmed the legacy CS Gradle targetSdk 28 setting is intentional and tied to this restriction. It is a compatibility strategy, not a value to copy without considering distribution/security implications.
- The current PRoot wrapper's executable paths are viable only if the actual targetSdk/SELinux policy permits execution from the app-private data path. PRoot itself does not erase this restriction.
- For the user's private sideloaded Android 13 target, targetSdk 28 is the first candidate to test, matching the legacy app's design. It remains unverified on the actual device. A modern-target/Play distribution needs a different packaging/loader architecture.
- Before building the Android shell, preserve this as a delivery-mode decision. Do not silently set targetSdk 29+ and then expect app-private executable files to run.


## Standalone PRoot execution probe — 20 December 2026

- Added `spikes/android-runtime/run-debian-proot-probe.sh`, which tests only the Android/Bionic PRoot executable and Debian ARM64 rootfs before Cybara is introduced. It reports guest architecture and glibc, verifies `/proc`, and checks rootfs write access.
- This isolates failures into host executable launch, ptrace/PRoot startup, guest architecture/ELF loader, and filesystem behavior; it does not need a Cybara package or provider credentials.
- CI now syntax-checks all three shell scripts. Device execution remains NOT VERIFIED.


## Latest CI observation — 20 December 2026

- Workflow run #10 (after adding syntax checks for all three shell harnesses) also concluded `failure` with an empty steps list. Job-log retrieval returned `BlobNotFound` again.
- No further blind reruns are planned. The GitHub Actions status remains unresolved at runner/job initialization level; no test-step failure is visible.
- The PRoot probe and Cybara wrapper remain source artifacts only. Neither has been executed in Android app storage, and no Debian rootfs or Cybara sidecar has yet been built/downloaded for this repo.

## Bionic PRoot package preparation — 20 December 2026

- Inspected the legacy CS ARM64 Termux bootstrap and installer read-only. The bootstrap is pinned and checksum-verified, but its presence does not prove that the separate `proot` package is installed.
- Verified the official Termux PRoot package contract: runtime dependencies are `libandroid-shmem` and `libtalloc`; the guest loader is installed under `$PREFIX/libexec/proot/loader`. Upstream PRoot source confirms that runtime `PROOT_LOADER` overrides its compile-time default, which is important because the old package's default path points to the standard Termux prefix.
- Added `spikes/android-runtime/prepare-proot.sh`: installs the official package from the bootstrap's signed APT repositories, clears Termux's `LD_PRELOAD` hook, sets the relocated library/loader/temp paths, and smoke-checks PRoot's host executable.
- Updated both Debian probes to accept `PROOT_PREFIX` and configure the relocated loader environment before launching PRoot.
- Added the installer to the README and shell syntax-check workflow.
- Local syntax check: **PASS** for `prepare-proot.sh` (`bash -n`). The modified Debian wrappers have not yet been independently executed.
- Latest GitHub Actions run #14 failed before a runner was assigned: job response has `steps: []`, `runner_id: 0`, and an empty `runner_name`. This is not a test-step failure and provides no test result.
- **Still NOT VERIFIED:** APT/keyring health on the actual APK bootstrap, package installation under the CS app UID, PRoot execution, Debian guest launch, and target-device behavior. No APK has been built and no device test has run.
## Debian ARM64 rootfs provisioning — 20 December 2026

- Added `spikes/android-runtime/install-debian-rootfs.sh`. It installs the official Termux `proot-distro` package internally and provisions a Debian 12 Bookworm ARM64 rootfs from the Docker Official Image using an architecture-specific OCI manifest digest (`debian:bookworm-20261218`).
- The rootfs location follows the official PRoot-Distro layout: `$PREFIX/var/lib/proot-distro/containers/cs-debian/rootfs`. The script verifies Bash and `/usr/bin/env` before reporting success.
- The image digest is pinned; this avoids relying on a mutable image tag. Provisioning still requires network access and a healthy Termux APT signing keyring.
- Local Bash syntax validation: **PASS** for both `prepare-proot.sh` and `install-debian-rootfs.sh` (`bash -n`).
- GitHub Actions runs #15 and #16 both failed before runner allocation: each job returned `steps: []`, `runner_id: 0`, and empty `runner_name`. They do not contain test-step results.
- **Still NOT VERIFIED:** package installation from the APK bootstrap, OCI pull, rootfs extraction on Android, PRoot execution of Debian ARM64, Cybara startup, APK build, or target-device behavior.

## Debian rootfs provisioning refinement — 20 December 2026

- Checked the current official PRoot-Distro documentation. The earlier concern that its installer cannot accept OCI image references was incorrect: current PRoot-Distro explicitly supports Docker/OCI registry images, ARM64 selection, and digest-pinned references.
- Kept the existing digest-pinned image approach. The digest itself still needs a successful registry pull to prove it resolves and is available.
- Hardened `install-debian-rootfs.sh` to install and verify the guest-side prerequisites required by the next Cybara smoke test: `ca-certificates`, `curl`, `coreutils`, and `procps`.
- Guest packages are installed through PRoot-Distro's `login` command, rather than attempting to use host package paths inside the Debian filesystem.
- This is a source-level change only. Bash syntax, OCI download, guest package installation, PRoot execution, and target-device behavior are not yet verified.

 
## Native Android diagnostic APK slice — 20 December 2026

- Added a separate minimal Android application under `android/`, intentionally not a product UI or a port of the legacy Content Studio UI.
- The diagnostic activity extracts the pinned ARM64 Termux bootstrap into app-private storage, relocates Termux shebangs and symlinks, configures APT, then runs the existing PRoot and Debian setup/probe scripts.
- The APK uses `targetSdk 28` strictly for private sideload runtime investigation of app-private executable files. This is not approved as the final distribution target or Play Store configuration.
- Added a CI workflow to download the bootstrap with SHA-256 verification, build the debug APK, and publish it as a short-lived workflow artifact.
- Source has been committed, but no Android build has yet been observed. APK compilation, artifact creation, install, bootstrap package operations, Debian OCI pull, PRoot execution, and Poco F3 behavior remain NOT VERIFIED until the workflow and device tests complete.
- The diagnostic APK is a throwaway runtime validation surface. It is not the final Content Studio application and does not yet include Cybara or product features.

- Android diagnostic APK workflow run #1 was created but failed with no job steps exposed; the job log endpoint returned `BlobNotFound`, so there is no actionable build error to diagnose from that attempt.
- Workflow run #2 is queued. It now explicitly installs Android SDK platform 34/build-tools 34.0.0 before invoking Gradle 8.7. No APK artifact is available yet.

- Android diagnostic APK workflow run #2 also completed as failure before exposing any job steps. The job record has `steps: []`; its log download returns `BlobNotFound`. This is not evidence of a Gradle or Kotlin compilation failure because those steps were never surfaced. The workflow remains configured for another attempt, but repeated blind reruns are not useful until GitHub runner/log availability recovers.


## Runtime launcher environment correction — 20 December 2026

- Updated the Android diagnostic process launcher to establish the app-private Termux environment before starting the bootstrap Bash executable: `LD_LIBRARY_PATH`, `PREFIX`, `TERMUX_PREFIX`, `TERMUX__PREFIX`, `TERMUX__HOME`, `HOME`, `PATH`, and a dedicated PRoot temporary directory.
- Explicitly removes inherited `LD_PRELOAD` before launching setup scripts so the Termux exec hook cannot interfere with PRoot's supervision of Debian/glibc processes.
- Source change committed as `2d3d4f9f3f589bec00f1352e233aa301d7d20d42`.
- GitHub's commit-to-workflow lookup returned no run for this commit at the time checked. No Kotlin/Gradle build result or APK artifact is available; local Android SDK/Gradle are not installed in the current validation environment.
- The environment correction is source-reviewed only. Bootstrap extraction, APT, PRoot, Debian provisioning, and target-device execution remain NOT VERIFIED.


## Android build toolchain alignment — 20 December 2026

- Source review found the diagnostic project paired Kotlin Gradle Plugin 1.9.24 with Android Gradle Plugin 8.5.1 and Gradle 8.7. Kotlin's published compatibility table places KGP 1.9.20–1.9.25 below this AGP/Gradle combination.
- Updated KGP to 2.0.21. Kotlin's published compatibility table lists KGP 2.0.20–2.0.21 as supporting Gradle through 8.8 and AGP through 8.5; AGP 8.5 uses Gradle 8.7 and JDK 17.
- Change committed as `276e4781b7293fbb76393b242d863a1f6c574cd6`.
- GitHub commit-to-workflow lookup still returns no run for the Android source commits. No Gradle build, APK artifact, or device execution has been verified. Do not treat version alignment as proof of a successful build.


## Android bootstrap preflight — 20 December 2026

- Added a startup preflight after bootstrap extraction/reuse. It checks that Bash, APT, dpkg, and env exist and are executable, and that the APT source list is present and non-empty. This makes an incomplete or unusable bootstrap fail before package installation begins.
- Source commit: `2e057f0e6e75748d8daa3ede426443df81205a7b`.
- GitHub reports no workflow run associated with this commit. No Android build or APK artifact is available. Kotlin compilation and bootstrap checks remain NOT VERIFIED until the workflow runs and the diagnostic is installed on a device.
- Rechecked the current official PRoot-Distro v5 documentation: its OCI install syntax supports `--name`, `--architecture aarch64`, and digest-pinned Docker/OCI references; its container layout is `$RUNTIME_DIR/containers/<name>/rootfs`. The current installer path and command shape match that contract.


## Workspace-scoped Project engine — 20 December 2026

- Added `engine/projects.py`: create, list, read, and update content Projects within one owning Workspace.
- Project records have independent UUIDs and atomic JSON persistence under `<workspace>/projects/<project-id>/project.json`; project operations verify Workspace ownership and reject symlinked project directories.
- Added title/brief validation, case-insensitive duplicate-title checks within a Workspace, and explicit workflow statuses: draft, research, concept, production, review, ready, archived.
- Extended `engine.workspace_cli` with `create-project`, `list-projects`, `get-project`, and `update-project`.
- Added 9 project persistence tests and documented CLI usage in README.
- Local focused test run: **9/9 PASS** using a temporary Workspace storage shim to exercise the Project module. This is not a run against the complete checked-out repository or its real Workspace module; full repository test suite and GitHub Actions remain **NOT VERIFIED**.
- Project UI, automated reference analysis, automated/web-connected research, media, production, Gallery, export, provider integration, and Android Bridge remain **NOT IMPLEMENTED / NOT VERIFIED**.


## Repository handoff and CI evidence refresh — 20 December 2026

- Added root-level `BUILD_HANDOFF.md` to scope the separate Android build assignment. It explicitly identifies `android/` as a runtime diagnostic APK, not the finished Content Studio app, and records toolchain versions, targetSdk 28/W^X constraint, runtime boundaries, and the evidence required from the build agent.
- Linked the handoff from README and instructed Android build agents in AGENTS.md to read it.
- Repository audit at this revision: private repository `vinzhy80/CS-next`, default branch `main`, one branch (`main`), no open issues, and no pull requests. Legacy `CS` and backup `HH` remain separate and untouched.
- Latest observed Core tests runs #19–#33 (commits from `d3a609e` through `64b7745`) all concluded **failure**. Both run #24 and the latest run #33 job records explicitly report `runner_id: 0`, empty `runner_name`, and `steps: []`; the log endpoint returns `BlobNotFound`. This is a GitHub Actions runner/log infrastructure failure with no test-step verdict. Do not report the suite as passing or failing at code level from these records.
- Android diagnostic workflow runs #1–#7 also concluded failure without exposed build steps/logs. No APK artifact, Android installation, PRoot execution, Debian guest execution, or target-device test has been verified.
- Current product implementation remains intentionally limited: Workspace, Project, Reference, and Research evidence persistence/CLI exist; there is no product UI, automated reference analysis, automated/web-connected research, media workflow, rendering/editing pipeline, Gallery, provider settings, integrated agent runtime, or publishing workflow yet. These are not build tasks and must not be marked complete merely because the diagnostic build is delegated.


## Project References and Research evidence ledger — 20 December 2026

- Added `engine/references.py`: Project-scoped reference records with URL validation (HTTP/HTTPS only; no embedded credentials), source type, creator/source, notes, tags, and inbox/analyzed/archived status.
- Added `engine/research.py`: Project-scoped claim/evidence records with assessment, limitations, source Reference IDs, and explicit verdicts (unverified, supported, contradicted, mixed, insufficient evidence). Supported/contradicted/mixed verdicts require at least one Reference belonging to the same Project.
- Both modules use independent JSON records and atomic writes, validate Workspace/Project ownership, and reject symlinked record paths.
- Extended `engine.workspace_cli` with create/list/get/update commands for References and Research; README includes example commands.
- Added 9 Reference tests and 9 Research tests (36 test methods across the four domain test modules, including the existing 9 Workspace and 9 Project tests). Test definitions are committed; execution against the full repository is **NOT VERIFIED** because the available GitHub Actions runner records have no assigned runner/steps/logs and this environment has no local repository checkout or Gradle/Android SDK for an end-to-end run.
- This is a local evidence ledger, not an automated research agent: no web search, source extraction, citation verification, reference media import, or AI analysis is implemented yet.
- Current non-build product gaps still include native CS UI/navigation, Workspace/Project/Reference/Research screens, concept/script/scene planning, media library/import, editing/render pipeline, QC, Gallery/export, provider settings/adapters, agent runtime integration, account management, and publishing/performance feedback.


## Latest repository verification snapshot — 20 December 2026

- Source tree audit was performed at `53bb1e4b44fe0e864a90278d53c1828d91826003`; this status entry is a later documentation-only update.
- Root tree contains only the intended Android diagnostic, domain engine, tests, runtime spikes, and current documentation; no generated APK, bootstrap archive, old PWA/Vercel application, or legacy CS/HH source has been copied into the tree.
- Branches: `main` only. Open issues: 0. Open pull requests: 0.
- Core test workflow runs #25–#33, including commits adding Reference and Research modules, all show failure before a runner was assigned. Latest run #33 again reports `runner_id: 0`, empty runner name, and no steps. Therefore the new Reference/Research tests have not run in CI; do not infer their result.
- The build handoff is ready for the external build agent, but the APK itself remains a diagnostic artifact target, not a finished Content Studio release.


## Concept, Script, and Scene Planning — 20 December 2026

- Added `engine/planning.py` with one editable planning document per Project: a structured concept brief, ordered script sections, and scene-by-scene production directions.
- Concept fields cover angle, hook, audience, content promise, format, target duration, differentiator, and narrative structure. Script sections carry label, spoken/written text, and notes. Scene records carry narration, visual direction, on-screen text, duration, production notes, and linked source IDs.
- Scene Reference and Research links are validated against records in the same Project; foreign-project IDs are rejected. Updates can replace one planning section without overwriting the others.
- Added 9 persistence/validation tests and CLI commands: `create-plan`, `get-plan`, and `update-plan`. README includes usage examples.
- Source and tests are committed. **Execution is NOT VERIFIED**: GitHub Actions previously failed before runner allocation, and no local checkout is available in this session. The new tests must not be reported as passing until a runner actually executes them.
- This is structured planning storage, not AI concept generation, scriptwriting, reference analysis, story research, or automated scene generation. No production/rendering/editor pipeline is included in this slice.


## Planning CI follow-up — 20 December 2026

- The Core tests workflow was triggered by the new planning test file (run #35, ID `50559243815`). GitHub reports the run as failed, but the job exposes no steps (`steps: []`) and its log endpoint returns `BlobNotFound`.
- This is not a Python test verdict. The Planning module and its 9 test methods remain **NOT VERIFIED** until a runner executes the workflow steps or a complete local test run is available.
- The current committed test definitions total 45 methods across Workspace, Project, Reference, Research, and Planning tests. This count describes test definitions, not passing tests.


## Content deliverables and publication tracking — 20 December 2026

- Added `engine/content.py` for Project-scoped content records. Supported content types: article, blog post, newsletter, video, short/long video, audio, podcast, social post, social thread, carousel, story, image, thumbnail, infographic, caption, and other.
- Each content record stores title, body, summary, language, tags, editorial status, platform-specific variants (title/body/caption/hashtags/CTA/alt text), media asset ID references, and publication history.
- Editorial statuses: idea, draft, in_review, approved, scheduled, published, archived. One content item can be adapted for multiple platforms and can have multiple publication records for different accounts.
- Publication records track platform, account label, schedule timestamp, published timestamp, external post ID, post URL, status, and notes. Published records require a timezone-aware timestamp. This is tracking only: no API upload, scheduler, or automatic posting is implemented.
- Added create/list/get/update content and add/update publication operations to the JSON CLI. README documents content types and usage.
- Added 10 content-management tests. Total test definitions across Workspace, Project, Reference, Research, Planning, and Content modules: 55. Test execution remains **NOT VERIFIED** until a runner exposes actual test steps or a complete local test run is available.
- Media asset IDs are currently UUID-validated placeholders for the forthcoming Media Library; existence and file integrity are not yet checked against an asset registry. No actual media file import, storage, preview, transcoding, rendering, or upload is implemented by this module.


## Content CI observation — 20 December 2026

- Core tests run #39 (ID `50561088278`), triggered by the new `tests/test_content.py`, concluded failure. The job has no exposed steps (`steps: null`); no runner output or test log was available.
- This is not a code-level test result. Content module tests remain **NOT VERIFIED**. No test pass is claimed.


## Media Library — 20 December 2026

- Added `engine/assets.py` for Project-scoped media assets: image, video, audio, document, subtitle, project_file, and other.
- `import_asset` copies a user-selected local file into managed Project storage without modifying the original. Metadata records include original filename, MIME type, size, SHA-256, tags, and managed relative path. Import rejects symlink sources, empty files, and files larger than 20 GiB.
- `get_asset(..., verify_file=True)` verifies managed file existence, size, and SHA-256. Assets cannot be read across Project boundaries.
- Content records now validate every linked media asset ID against the Media Library in the same Project. Added CLI commands `import-asset`, `list-assets`, and `get-asset --verify-file`.
- Added 10 Media Library tests and 2 additional Content-to-Asset relationship tests. Total test definitions are now 67 across Workspace, Project, Reference, Research, Planning, Content, and Asset modules. Execution remains **NOT VERIFIED** until CI exposes test steps or a complete local run is available.
- This is a Python filesystem engine, not yet connected to Android's document picker, UI, media preview/player, thumbnail generation, video/audio transcoding, streaming, or production renderer. The 20 GiB upper bound is a validation ceiling, not a claim that the target phone can comfortably store or process files of that size.


## Media Library CI observation — 20 December 2026

- Core tests run #48 (ID `50561252428`), triggered by the Media Library test file, concluded failure. The unit job has `steps: null` and no downloadable job log.
- No Python test step is exposed; this is not a code-level test verdict. The 67 test definitions across the seven domain test modules remain **NOT VERIFIED**.
- Source audit confirmed that Content references resolve against the same Project's asset registry, and Media Library verification checks file size and SHA-256. Runtime import and filesystem behavior still need an actual test execution.


## Flexible content model correction — 20 December 2026

- Re-audit found two closed-schema constraints that contradicted the general-purpose/flexible product direction: Content type validation only accepted the starter enum, and Concept rejected every unrecognized creative field.
- Updated `engine/content.py`: built-in content types remain discoverable starter labels, while user-defined type slugs are accepted and filterable. Malformed labels are still rejected.
- Updated `engine/planning.py`: known common Concept fields remain normalized, while additional user-defined JSON fields are preserved under `custom_fields`. Explicit `custom_fields` is also supported and bounded to 24 KB.
- Updated tests to cover custom content types and custom niche/style/story-flow fields. Test definitions changed; they have **NOT VERIFIED** execution until a real test run completes.
- Added `docs/FLEXIBLE_CONTENT_MODEL.md` and linked it from README. It separates Workspace DNA, Project brief, content type, format, platform/account, workflow, and deliverables; explicitly prohibits treating examples/presets as mandatory.
- Still missing: native DNA editor; Workspace-to-Project-to-deliverable inheritance and override resolution; agent context assembly; user-defined workflow builder; deliverable/asset relationship graph and revision lineage; per-format specs/validation; automated reference/style analysis and research orchestration; actual editing/rendering/QC; connected accounts, publishing, and analytics.
- This is a source/documentation correction, not a complete implementation of those missing systems. Full test execution and Android runtime remain **NOT VERIFIED**.


## Agent platform decision — 20 December 2026

- **Selected: Cybara** as the single agent platform/runtime target for CS-next. This is an architectural selection, not a claim that the runtime has passed device integration.
- Cybara provides a ready-made self-hosted agent runtime with sessions, tools, skills, MCP, sub-agents, browser capabilities, provider routing, and a Linux ARM64/Bun distribution path.
- Cybara itself is MIT/free to self-host; model inference is not inherently free. Initial no-cost provider paths to validate are Groq's free API tier and OpenRouter's currently available free models. Quotas, eligibility, and model availability must be checked at configuration/use time. No silent paid fallback.
- Hermes Agent and OpenClaw are not parallel implementation candidates. Reopen the selection only if Cybara fails a concrete acceptance test or material new evidence changes the trade-off.
- Remaining proof: Cybara sidecar in the embedded Debian ARM64 userspace; provider-backed chat/tool calling; CS Workspace/DNA injection; authenticated Bridge; process lifecycle; actual-device resource use. All remain **NOT VERIFIED** until executed.


## Cybara runtime execution harness — 20 December 2026

- Added `spikes/cybara/download-linux-arm64.sh` for the pinned Cybara v1.0.2628 Linux ARM64 CLI/gateway artifact. The SHA-256 is pinned to the GitHub Release asset digest. The artifact is approximately 204 MB; the script checks for 420,000 KiB free before downloading and verifies the checksum before installing it in the package directory.
- Added `spikes/cybara/run-provider-smoke.sh`: registers Groq or OpenRouter in the disposable Cybara data directory, calls the provider test endpoint, creates a disposable research agent, verifies a synthetic Workspace DNA marker in the chat response, invokes Cybara's built-in todo tool, and checks the persisted session plan. This does not prove the production CS Workspace adapter.
- Integrated the provider smoke into `run-smoke.sh` and the Debian/PRoot wrapper when provider environment values are supplied. Added jq to the Debian guest package prerequisites and syntax-check workflow.
- **Not executed:** no binary download, checksum run, Debian/PRoot startup, provider API call, agent chat, tool execution, Workspace/DNA injection, or Android device test has been performed in this session. Do not treat source commits as runtime verification.
- **Next executable action:** the APK/runtime build agent must provision the Debian ARM64 rootfs, run `download-linux-arm64.sh`, then run the Debian Cybara smoke. Provider smoke requires a valid Groq or OpenRouter key and a currently available model ID; no key was supplied in this session.


## CI result for Cybara harness changes — 20 December 2026

- Core tests workflow run #65 was triggered by the Cybara harness syntax-check update. It concluded **failure**, but the job returned `steps: null` and no job logs. As with earlier runs, no runner step executed visibly; this does not provide a shell syntax verdict.
- The new provider/download harnesses are therefore **NOT VERIFIED** by CI. No local shell execution was available in this session. The scripts have been reviewed against the documented Cybara REST API and release metadata, but that is source review only.


## Latest CI observation — Cybara runtime harness

- Core tests run #77 and Android diagnostic build run #14 were triggered by the Cybara smoke-wrapper update. Both concluded **failure** with `steps: null` and no job logs. This repeats the repository's runner-initialization problem; neither run provides a shell syntax or APK build verdict.
- The provider smoke harness now validates the discovered provider model ID, refuses OpenRouter models without the `:free` suffix, requires an explicit Groq free-tier confirmation, pins the agent to the selected provider account with no fallback provider, verifies a synthetic Workspace DNA marker, invokes the built-in todo tool, and checks the persisted session plan.
- All of those checks remain **NOT VERIFIED** until executed against the downloaded Cybara ARM64 binary in the target Debian/Android runtime with a valid provider key/model.


## Provider credential cleanup hardening — 20 December 2026

- The provider smoke now creates a uniquely named temporary provider and agent, pins the agent to that provider account with no fallback provider, and removes both records after the test.
- The provider API key is read from the app-private `CS_DATA_DIR/provider-key` file. The smoke wrapper removes that temporary key file on normal completion and failure cleanup; it is not retained in the disposable Cybara database.
- The OpenRouter path refuses model IDs without the `:free` suffix. The Groq path requires an explicit free-tier confirmation flag. These gates reduce accidental paid use but do not replace checking provider account terms and quotas.
- The test includes a synthetic Workspace DNA marker in the agent system prompt and verifies the built-in todo tool plus persisted session plan. This proves only Cybara's runtime behavior under a supplied prompt; the production CS Workspace/DNA adapter remains unimplemented and unverified.
- Source-only changes. Shell syntax, provider calls, key cleanup, agent/tool execution, and Android runtime remain **NOT VERIFIED**.


## Latest runner observation — 20 December 2026

- Core tests run #85 (head `5f2da09965e5fccf11a5a4d54b3dd24dbd38d860`) and Android diagnostic build run #15 (head `8b25b18909ef8bde6e8c1fb5d6c0ee1eeb874ad5`) both concluded **failure** with `steps: null` and no job logs.
- The repeated empty-job failures do not establish a syntax, unit-test, or APK-build result. Do not mark the new Cybara scripts or Android diagnostic APK as passing based on these runs.

## Pre-APK system readiness audit — 20 December 2026

- User direction: do not start the APK build until system preparation and end-to-end readiness have been addressed. APK delivery remains important; this is a sequencing gate, not a cancellation.
- Current Android module is still a diagnostic-only Activity. It has no Content Studio navigation/UI, Android document picker, local Bridge client, runtime lifecycle service, provider settings, or production Workspace screens.
- Current Python engine implements local persistence modules for Workspace/DNA, Project, Reference, Research, Concept/Script/Scene planning, Media Library, Content deliverables, and publication tracking metadata.
- Added `tests/test_workflow_e2e.py` to exercise one cross-module local workflow: Workspace/DNA → Project → Reference → Research → Planning → Media import/checksum → Content with linked asset/platform variant → publication record → re-read persisted records.
- This test is a domain-engine E2E test only. It does not exercise Android, Debian/PRoot, Cybara, provider inference, AI tool orchestration, document-picker import, video processing, export, or real publishing.
- The local engine test suite and this new E2E test remain **NOT VERIFIED** because no functioning local checkout/test runner was available in this session and the observed GitHub Actions jobs have repeatedly failed before exposing execution steps/logs.
- APK build gate remains **NOT READY** until the Android product shell, authenticated loopback Bridge, persistent runtime lifecycle, CS↔Cybara adapter with Workspace/DNA context, provider configuration and free-model safeguards, user-facing content workflow, and end-to-end acceptance tests are implemented and executed. Device-only compatibility/resource checks then follow with the diagnostic APK; the final product APK follows only after those results.
- Known functional gaps remain: no automated web research/reference extraction; no production AI generation adapter; no editing/render/transcode/QC; no export package; no connected account management or actual upload/scheduling/analytics. These must be implemented or explicitly scoped out of the first usable release with a user-approved product boundary, not hidden behind a successful build.


## Three-perspective product work — 20 December 2026

- Added `docs/PRODUCT_ACCEPTANCE.md` defining separate acceptance evidence for (1) a normal human user, (2) the agent/system, and (3) Android/device/runtime. It includes continuous end-to-end scenarios and explicit NOT VERIFIED rules.
- Implemented `engine/bridge.py`: a stdlib-only authenticated loopback HTTP Bridge for the existing Workspace, Project, Reference, Research, Planning, Media metadata, Content, and publication-record operations. It binds only to loopback, requires a 32+ character bearer token, limits JSON requests to 256 KiB, rejects unknown actions, and does not expose shell execution or arbitrary filesystem paths.
- Added `tests/test_bridge.py` for bearer-token rejection, unknown-action rejection, token length validation, and a real HTTP Workspace → Project → Project-list flow. Added the `csnext-bridge` runner entry point and documented startup/API usage in README.
- Important boundary: this Bridge is not the Android client, runtime lifecycle manager, Cybara adapter, provider settings, document-picker import, media processor, export engine, or publishing integration. Those remain NOT IMPLEMENTED/NOT VERIFIED. The API implementation itself is also NOT VERIFIED until the test suite runs successfully; the previously observed GitHub Actions runner initialization failures remain unresolved.
- APK build remains blocked. Next implementation slice: make the Android app and embedded runtime own Bridge startup/token handoff, then integrate Cybara with active Workspace DNA and Project context. Continue to test from a first-time user's task flow rather than treating API coverage as product readiness.


## Workspace-aware agent context — 20 December 2026

- Added `engine/agent_context.py` to assemble one validated Workspace and Project into a bounded agent context. It includes arbitrary Workspace DNA fields, Project brief, reference and research evidence, planning, and selected media/content metadata.
- The current user instruction is carried separately from the system context so explicit current instructions can take precedence over DNA preferences.
- Context assembly is limited to 30 recent records per category and 48,000 characters by default. Private managed media filesystem paths and full media file contents are not sent to the model context.
- Added `agent.context` to the authenticated Bridge. Added tests for DNA/brief/source inclusion, cross-Workspace isolation, required user instruction, and private media path exclusion.
- This is context preparation only. No Cybara chat call, model inference, tool execution, provider selection, or user-visible agent session is wired yet.
- Core tests run #94 (head `802eb4d427167ce660a8d8d10c87cf2f8aaa86ae`) failed before exposing any steps or job logs (`steps: null`, `logs_url: null`). The test suite, Bridge, and context builder remain **NOT VERIFIED** by execution.


## Embedded Python Bridge runtime preparation — 20 December 2026

- Updated the Debian rootfs installer to install and verify `python3`; the prior guest package list did not include Python, so the CS Python engine could not have started inside the intended guest.
- Added `spikes/android-runtime/run-debian-bridge.sh`. It validates the PRoot/rootfs/engine inputs and token, binds the engine and data directories separately, then runs `python3 -m engine.bridge` in the foreground on loopback. The foreground design is intended for Android lifecycle supervision rather than an unmanaged daemon.
- Added shell syntax checking for the new launcher and documented the runtime invocation and readiness contract.
- The Android app still does not extract/package the engine, generate and securely hand off the token, supervise this process as a foreground service, or connect its UI to the Bridge. The script has not run inside Debian/PRoot or on an Android device. Runtime compatibility remains **NOT VERIFIED**.


## Latest implementation and verification snapshot — 20 December 2026

- Added authenticated Bridge readiness `GET /v1/health` and added a test for both authenticated and unauthenticated access.
- Added Workspace-aware agent context assembly and exposed it as the internal Bridge action `agent.context`. Context is bounded, scoped to one Workspace/Project, includes source/research/planning evidence, separates the current instruction, and excludes private managed media paths.
- Added tests for DNA and Project brief injection, evidence inclusion, cross-Workspace isolation, required user instruction, and media path privacy.
- Added the Debian foreground Bridge launcher and corrected the Debian rootfs prerequisite list to install Python 3. The launcher requires a 32+ character app-generated token and keeps the server in the foreground for future Android process supervision.
- GitHub Actions runs #94, #96, #97, and #98 failed with job `steps: null` and no job logs. The Android diagnostic workflow run #17 failed with the same empty-job condition. These results do not show test, shell syntax, Gradle, or APK build execution. No passing verification is claimed.
- Current implementation still lacks the Android product UI, engine asset extraction/packaging, secure token lifecycle, Android foreground runtime supervisor, live Bridge connection, Cybara agent/session adapter, provider/model settings, real provider-backed tool workflow, document-picker import, media rendering/editing/QC, export, and publishing integration.
- The current state is an implementation foundation, not a usable Content Studio release. APK build remains blocked until executable verification is restored and the missing product/runtime paths are implemented and tested.


## Bridge contract and end-to-end coverage — 20 December 2026

- Extended the authenticated Bridge with `GET /v1/capabilities`, an explicit machine-readable list of domain operations and declared implementation gaps.
- Changed `GET /v1/health` to report `bridge_ready` separately from `product_ready: false`. A live HTTP server can no longer be mistaken for a complete Content Studio product by a client that follows this contract.
- Added Bridge tests for capability disclosure and a full HTTP workflow: Workspace/DNA → Project → Reference → Research → Planning → Content → publication record → agent-context assembly → persisted read-back.
- The new tests have been committed but have not been executed in a working runner. They remain **NOT VERIFIED**. The repository's recent Actions jobs have failed before exposing execution steps; no pass is claimed.
- This improves the machine/client contract and verifies the intended path in test definitions. It does not add the Android client, Cybara execution adapter, provider settings, media processing, export, or actual publishing. APK build remains blocked.


## Persistent workflow job foundation — 20 December 2026

- Added `engine/jobs.py`: Project-scoped persistent jobs with queued, running, waiting_approval, succeeded, failed, and cancelled states.
- Jobs retain structured input, checkpoint, result/error, attempt count, timestamps, and creator metadata. JSON writes are atomic and job paths are constrained beneath the owning Project.
- Explicit lifecycle transitions reject invalid terminal-state changes. Failed jobs may be re-queued within a three-attempt limit; waiting-approval jobs may be returned to the queue after human approval.
- Added authenticated Bridge operations: `job.create`, `job.list`, `job.get`, and `job.transition`. The capability map advertises persistent job tracking.
- Added `tests/test_jobs.py` for lifecycle persistence, retry limits, terminal transitions, filtering, invalid payloads, project isolation, and Bridge dispatch.
- **Important boundary:** this is a job ledger/state machine only. It does not start a worker, execute Cybara, call an AI provider, run research, render media, or publish content. A scheduler/worker lease, crash recovery policy, cancellation signaling, and Cybara task adapter remain NOT IMPLEMENTED.
- **Test execution: NOT VERIFIED.** Test source was committed, but no test runner was executed in this session. No GitHub Actions workflow was triggered.


## Planning revision history — 20 December 2026

- Planning records now have a stable ID and monotonically increasing revision number.
- Before an edit, the previous Concept, Script, and Scene Plan are retained as an immutable snapshot. The latest 50 prior revisions are retained; older revisions are intentionally pruned to bound local storage.
- Added Bridge operations to list revisions, inspect a specific snapshot, and restore a snapshot. Restore creates a new revision instead of deleting or rewriting intervening work.
- Existing Planning JSON without revision metadata is migrated additively on first read: it receives a stable ID, revision 1, and an empty history without changing its Concept, Script, or Scene data.
- Added unit and Bridge integration test definitions for revision snapshots, bounded retention, restore semantics, and API exposure.
- **Test execution: NOT VERIFIED.** No test runner or GitHub Actions workflow was executed. This is version history for the combined Planning record, not yet independent Concept candidate management or a canonical Script-to-Content artifact lineage.


## Independent creative artifacts and Script lineage — 20 December 2026

- Added `engine/artifacts.py` with Project-scoped, independently addressable Concept, Script, and Scene Plan records. Each has its own ID, status, version counter, and bounded revision history.
- A Project can hold multiple Concept candidates. The transition layer rejects a second selected Concept while another is selected. This check is not transactionally serialized against simultaneous requests.
- Script artifacts can link to a Concept. Scene Plans require a Script link and inherit/check the Concept relationship so a scene plan cannot silently point at a different Concept from its Script.
- Added version listing, version inspection, and restore-as-new-version operations. The latest 50 revisions are retained, plus older Script revisions explicitly pinned by Content deliverables.
- Content can now reference a specific Script artifact version. A linked Script Content record must have an empty body, preventing a second independently editable copy of the same script.
- Agent context now includes independent creative artifacts and Content's pinned Script lineage.
- Authenticated Bridge operations are available for artifact create/list/get/update/transition and version list/get/restore.
- Added test definitions for artifact lifecycle, single selected Concept, Script/Scene lineage, cross-Project rejection, version restore, pinned Script retention, Content links, and agent context inclusion.
- The older combined `planning.get/create/update` API remains for compatibility. It is not automatically migrated into new independent artifact records, and existing Planning data is not deleted.
- **Test execution: NOT VERIFIED.** Tests were authored/updated but not executed. No GitHub Actions workflow was triggered. This is domain-layer source work; no Android UI, worker, Cybara execution, media rendering, or APK readiness is implied.


### Lineage hardening — exact Script versions

- Scene Plans now pin an exact Script artifact version, not merely the Script's mutable current ID. Editing a Script therefore does not silently change the source text version that an existing Scene Plan was prepared against.
- Scene Plan Concept lineage is resolved against that pinned Script version.
- Script history pruning now preserves versions referenced by either Content deliverables or Scene Plans, in addition to the newest 50 snapshots.
- Added tests for exact Script version pinning and retention. Execution remains **NOT VERIFIED**.


## Explicit legacy Planning migration — 20 December 2026

- Added `engine/planning_migration.py` and the authenticated Bridge operation `planning.migrate_legacy`. Migration is explicit; it does not run during ordinary reads or app startup.
- The migration creates independent Concept, Script, and Scene Plan artifacts from the current legacy Planning snapshot. The original `planning/plan.json` is never edited or deleted.
- A Project-scoped manifest records the source Planning ID/revision, deterministic artifact IDs, completion state, and any section that could not be migrated. Stable IDs plus provenance allow retries after an interrupted artifact/manifest write without creating duplicate artifacts.
- An empty legacy Script is not fabricated. If legacy Scenes exist without a Script, they remain in the migration report as `unmigrated` with reason `legacy_script_empty`.
- The migration does not automatically convert historical Planning revisions. It migrates only the current snapshot. If the source revision changes after migration starts, the migration refuses to silently mix revisions.
- Added unit test definitions for full migration, retry idempotency, source preservation, empty-Script handling, Project isolation, and Bridge exposure.
- **Test execution: NOT VERIFIED.** No test runner was executed and no GitHub Actions workflow was triggered. Migration source and tests are committed but not runtime-validated. Concurrent migration calls are not protected by a cross-process lock; invoke one migration per Project at a time.
## Cross-domain integration audit — Workspace libraries and Agent context

- Closed a data-flow gap: Project-linked Workspace Reference Library records now enter Agent context alongside legacy Project-local references. The Project reference listing returns both sets, with Workspace-owned records marked source_scope=workspace_library.
- Research evidence can cite either a legacy Project-local reference or a canonical Workspace reference, but a Workspace reference must be explicitly linked to the active Project before it can be used by that Project's Research ledger.
- Content deliverables can attach a Workspace media asset only after it is linked to the active Project. Existing Project-local media remains supported. Unlink protection still prevents detaching media referenced by Content.
- Agent context includes linked Workspace media with provenance metadata. It does not expose managed filesystem paths.
- Once independent creative artifacts exist in a Project, Agent context treats them as canonical and does not also feed the legacy Planning aggregate as a competing copy. The old Planning record remains stored and readable. When no artifacts exist, legacy Planning remains the compatibility fallback.
- Rejected and archived creative artifacts are excluded from active Agent context. Their records remain persisted.
- Workspace Knowledge remains a curated Workspace-level finding: its source IDs must refer to canonical Workspace references. If it carries Research provenance, all source references used by that Research record must be represented in the Knowledge source list.
- Added test definitions covering Workspace-reference-to-Research flow, Workspace-media-to-Content flow, Agent context inclusion, legacy Planning fallback, and artifact status filtering.
- Test execution: NOT VERIFIED. No test runner was executed and no GitHub Actions workflow was triggered. This is a source-level integration repair, not proof of runtime readiness.
- Evidence closure is preserved in bounded Agent context: Research and linked Workspace Knowledge source IDs are prioritized when selecting references, and any source IDs omitted by the context limit are explicitly reported as missing rather than silently appearing verified.
- Creative artifact context preserves lineage closure for selected Scene Plans and includes the exact pinned Script version snapshot. A Scene Plan therefore does not accidentally receive only the Script's newer mutable version.
- Dependent Script/Scene Plan records are excluded from active Agent context when a required parent artifact is rejected, archived, or missing. Rejected/archived artifacts themselves remain stored.


## Workspace social account registry — 20 December 2026

- Added `engine/workspace_accounts.py`: canonical Workspace-owned social account records with no artificial small account limit. Each record stores platform, display name, handle, public profile URL, account kind, status, notes and timestamps.
- Added explicit Project-to-Workspace account links. One Workspace account can be linked to multiple Projects; unlinking is blocked while a Project publication record references that account.
- Exposed Workspace account create/list/get/update and Project account list/link/unlink through the authenticated Bridge and its capability manifest.
- Publication records can now reference a canonical `account_id`. The selected account must be linked to the active Project, active, and on the same platform. A display-label snapshot is retained for history. Legacy publications that only contain `account_label` remain supported.
- Linked account metadata is included in the active Project's Agent context. Credentials, passwords, API tokens, OAuth sessions, actual upload, scheduling, and analytics are not implemented; posting remains manual.
- Added tests for multiple accounts, multi-Project links, publication validation, unlink protection, Bridge exposure and Agent context. **Execution remains NOT VERIFIED**; no GitHub Actions workflow was triggered.

## Gallery → Content → Publication visibility — 20 December 2026

- Extended the read-only Workspace Gallery index with canonical Content lineage (`source_artifact_id` and pinned Script version), platform-variant completeness indicators, and publication records (platform, account reference/label, status, schedule/published timestamps, recorded post URL/ID, and verification label).
- Gallery deliberately exposes only whether each platform variant has fields populated; it does not expose full Content bodies or caption text in list cards. Open the canonical Content record for the actual copy.
- Added publication-status filtering and search across platform, account label, and variant platform/format. Publication filters return Content records only, not unrelated media rows.
- Bridge `gallery.list` now supports Workspace-wide results when `project_id` is omitted and Project-scoped results when supplied. Previously the Bridge always forwarded the active Project ID, preventing a true Workspace-level Gallery through the API.
- Project media listings now preserve `source_scope=workspace_library` and link timestamp for shared Workspace assets, so Gallery can distinguish linked reusable media from Project-owned media.
- Added tests for publication visibility/filtering, content-body privacy in Gallery cards, Workspace-wide Bridge scope, Project filtering, and media provenance.
- **Execution remains NOT VERIFIED.** Tests are committed but not run. Gallery remains a derived metadata index; it does not create rendered video, export files, thumbnails, or a manual ZIP publishing package. Actual media rendering/export and publication remain unimplemented.

## Manual publication handoff — 20 December 2026

- Added `engine/publication_package.py` with a read-only `prepare_manual_publication` operation. It assembles a selected platform/format variant, optional linked active social account, and all Content-linked media references for human review.
- The handoff verifies each attached media file against its stored size and SHA-256 before returning its safe metadata. Managed filesystem paths are not exposed.
- If a platform has multiple variants, the caller must choose a format. If variants exist but none match the requested platform, preparation is rejected rather than silently reusing copy intended for another platform.
- The returned structure clearly marks manual delivery, required human approval, no upload, no schedule creation, and no binary media bundle. It is a structured handoff/preview, not a downloadable ZIP or export.
- Added authenticated Bridge operation `publication.prepare` and capability declaration `manual_publication_handoff`.
- Added tests for platform variant selection, linked account validation, verified Project and Workspace media, Bridge exposure, and no publication side effects.
- **Execution remains NOT VERIFIED.** Test source is committed but has not been run. Real media rendering, export/bundling, Android file transfer, scheduling, and remote publishing remain unimplemented.

## Authenticated media download path — 20 December 2026

- Added `open_asset_stream` to resolve a Project-owned or explicitly linked Workspace-owned asset, open it without following symlinks, verify its regular-file status and size, recompute SHA-256 on the opened file descriptor, then rewind it for streaming.
- Added authenticated loopback `GET /v1/media/download` with required Workspace, Project, and Asset IDs. The endpoint streams bytes in bounded chunks, sets a sanitized attachment filename, MIME type, content length, `no-store`, and `nosniff` headers, and does not disclose managed filesystem paths.
- The same endpoint works for Project media and Workspace Library media only when the latter is linked to the active Project through the asset resolver.
- Added `media.download` to the Bridge capability manifest and tests for authentication, successful byte-for-byte download, and rejection of tampered content.
- This is a local Bridge transport primitive, not an Android SAF integration or a ZIP/export generator. It has no HTTP Range/resume support yet. **Execution remains NOT VERIFIED**; tests have not been run and no GitHub Actions workflow was triggered.

- Each verified media entry in the manual handoff now carries the authenticated relative `download_path` for the Bridge endpoint, allowing a native client to retrieve the referenced binary without receiving a managed filesystem path.

## Job → verified production output → Gallery — 20 December 2026

- Added `job.complete_with_outputs`, which only completes a currently running Project Job after each supplied output ID resolves to an existing Project-visible Media Asset and its stored file passes size and SHA-256 verification.
- The completed Job stores output asset IDs plus a metadata snapshot (type, filename, MIME type, size, checksum, and source scope). The Gallery media index exposes the producing Job ID/type/title/status and completion time; the canonical binary remains the Media Library asset, not a duplicate stored in the Job.
- This operation records provenance only. It does not run an agent, render/edit/transcode media, or import a file; an actual production process must first create/import the output asset, then call the completion operation.
- Added tests for invalid/missing assets, verified output completion, Bridge exposure, and Gallery provenance. **Execution remains NOT VERIFIED**; tests have not been run and no GitHub Actions workflow was triggered.

## Agent context ↔ workflow job integration — 20 December 2026

- Agent context now includes the active Project's bounded workflow Job ledger: status, type, title, input, checkpoint, result/error, attempts, timestamps, and verified output metadata.
- This allows a future execution adapter to inspect existing work before creating duplicate tasks and to identify outputs already registered in the Media Library.
- Agent instructions explicitly distinguish Job state from proof of external execution. A Job status alone does not prove that a model call, research action, render, or upload occurred. Output records refer only to imported, checksum-verified Media Assets; Jobs without outputs have no recorded media deliverable.
- Added test definitions for completed Jobs with verified media outputs and successful non-media Jobs with no output assets. Test execution remains **NOT VERIFIED**; no runner or GitHub Actions workflow was started.

## Worker lease lifecycle — 20 December 2026

- Added explicit Bridge operations: `job.claim`, `job.heartbeat`, and `job.worker_finish`.
- A claim moves one named queued Job to running, increments its attempt, assigns a worker ID, and creates a bounded 30–900 second lease. The bearer token is returned only at claim time; only its SHA-256 digest is persisted and the digest is redacted from ordinary Job read/list responses.
- Heartbeat and finish require the matching worker ID, token, running state, and a live lease. Retryable worker failure requeues the Job while attempts remain; otherwise it becomes failed. Checkpoints/results can be persisted at finish.
- Job mutations are serialized with a process-local re-entrant lock for the current single Bridge process. This is **not** cross-process or multi-instance compare-and-swap; multiple Bridge processes sharing the same data directory are not supported by this claim mechanism.
- This is a worker coordination primitive, not an execution engine. It does not launch Cybara, call an LLM/provider, invoke tools, render media, or supervise a worker process. Lease expiry is rejected by heartbeat/finish; an explicit operator/adapter-triggered expired-lease recovery operation is now available, but no automatic scheduler or crash-side-effect reconciliation exists.
- Legacy `job.transition` remains for explicit/manual state changes and is not lease-authenticated. Production worker code must use claim/heartbeat/worker_finish and must not use the legacy transition route to mutate claimed work.
- Tests were authored for claim, heartbeat, token/worker authorization, retry, and Bridge dispatch. **They have NOT been executed.** No runtime or agent execution is verified.

## Cybara MCP ↔ CS-next read-only tools — 20 December 2026

- Added `engine/cs_mcp_server.py`, a stdio JSON-RPC MCP server implementing initialize, ping, tools/list, tools/call, and notification handling.
- Exposes five read-only tools: `cs.get_context`, `cs.list_research`, `cs.list_references`, `cs.list_artifacts`, and `cs.list_gallery`. The tools read canonical CS Workspace/Project data; no generic Bridge dispatch, filesystem, shell, credential, mutation, upload, or publish tool is exposed.
- Every MCP process requires explicit `--allow-scope WORKSPACE_UUID:PROJECT_UUID` entries. Every call is checked against that allowlist and the Project/Workspace ownership is revalidated. An unscoped MCP server refuses to start. List tools cap responses at 30 records and signal truncation.
- Added the `csnext-mcp` Python entry point, test definitions for protocol initialization/catalog, scope rejection, context retrieval, and read-only tool boundaries, plus `docs/CYBARA_INTEGRATION.md` with registration instructions.
- Cybara's documented MCP registration contract supports a child command and argument list; the integration guide deliberately does not assume an undocumented per-server environment field. The gateway must inherit the correct app-private `CSNEXT_WORKSPACES_DIR` and Python package environment, or a narrowly scoped launcher must supply them.
- **This is a real CS-owned tool interface, not proof of agent execution.** Tests have NOT been executed. Cybara has not yet launched this MCP process, discovered these tools, or invoked them. Provider-backed chat, approvals for future write tools, Android runtime compatibility, and resource use remain NOT VERIFIED.


## Cybara MCP input-boundary hardening — 20 December 2026

- Added server-side argument validation for every exposed MCP tool. Unknown keys are rejected; Workspace/Project IDs must be non-empty strings bounded to 128 characters; instruction/search lengths and enum values are validated before any domain read.
- Added test definitions for extra-argument rejection, oversized Project ID rejection, and unknown MCP method responses. These extend the existing MCP tests.
- This is source-level hardening only. Tests remain **NOT VERIFIED** because no Python test runner has been executed. Cybara registration, child-process launch, discovery, and real agent invocation remain **NOT VERIFIED**. No GitHub Actions workflow was used.

## Cybara MCP protocol hardening — 20 December 2026

- Hardened `engine/cs_mcp_server.py`: JSON-RPC notifications without IDs receive no response; null/boolean request IDs are rejected; initialization requires a protocol version; malformed JSON returns `-32700` instead of an internal-error response.
- The stdio reader now bounds individual input frames to 2 MiB and drains oversized frames before continuing. Diagnostics remain on stderr, not the JSON-RPC stdout channel.
- Added tests for notification semantics, invalid IDs, and required initialization protocol version.
- MCP compatibility remains intentionally pinned to `2024-11-05`; newer protocol revisions are not claimed. Cybara compatibility must be checked against the actual installed Cybara build.
- Tests remain **NOT EXECUTED**. No Cybara child launch, discovery, real tool call, Android runtime, or provider inference has been verified.

## Cybara MCP validation coverage update — 20 December 2026

- Extended MCP tests to cover malformed enum/filter types in addition to unexpected argument keys, oversized Project IDs, and unknown method responses.
- Added direct links to Cybara's official API and CLI references in the integration contract. The documented registration interface remains `name`, `command`, and `args`; no undocumented environment field is assumed.
- Test execution and live Cybara compatibility remain **NOT VERIFIED**. The current work improves the CS-side input boundary and integration documentation only.


## Cybara MCP child-process data-root configuration — 20 December 2026

- Added `--workspaces-dir ABSOLUTE_DIRECTORY` to `engine.cs_mcp_server`. Cybara's documented MCP registration accepts command arguments but does not document arbitrary per-server environment injection; the child can now receive the app-private Workspace data root directly through its supported `args` list.
- The option requires an absolute, existing, non-symlink directory and sets `CSNEXT_WORKSPACES_DIR` inside the MCP child before CS domain operations. No credentials or bearer tokens belong in command-line arguments.
- Added test definitions for applying an explicit data root and rejecting relative/missing paths. Updated the Cybara integration guide with the registration argument.
- The Python import environment still must make the installed CS-next package available to the child process. Actual Cybara process launch, registration, tool discovery, tool invocation, and Android runtime behavior remain **NOT VERIFIED**. Tests remain authored but unexecuted; no GitHub Actions workflow was used.

## MCP stdio subprocess integration test — 20 December 2026

- Added a subprocess-level test that launches `python -m engine.cs_mcp_server` with an explicit Workspace root and Project allowlist, sends newline-delimited `initialize`, `tools/list`, and `cs.get_context` requests, then checks the JSON-RPC responses and returned Workspace/Project identity.
- This exercises the actual process boundary and stdio framing when the test suite is run, rather than only calling the in-process message handler. The test is authored but **NOT EXECUTED** in this environment. Cybara registration/discovery and Android runtime remain **NOT VERIFIED**.


## Execution control and Stage 0 audit — 20 December 2026

- Added [docs/EXECUTION_CONTROL.md](EXECUTION_CONTROL.md) as the authoritative staged work order for ChatGPT, Cybara, Freebuff, and target-device validation. It defines bounded handoffs, evidence requirements, and the APK readiness gate.
- At that time, README and BUILD_HANDOFF deferred APK builds until readiness gates passed, and the diagnostic workflow was treated as historical. The owner later clarified that GitHub Actions are allowed when appropriate. Current policy has no blanket Actions prohibition; APK builds remain gated except for explicitly requested diagnostic tests, and the workflow only stores a short-lived Actions artifact (no public APK release).
- Corrected the stale Hermes evaluation table entry that described a parallel benchmark. Cybara remains the only selected runtime; Hermes is historical comparison material, not a parallel task.
- Source-level audit confirms important distinctions: the domain engine and MCP interfaces have source implementations, but tests have not been executed; Cybara has not been launched through the CS MCP server; provider-backed CS tool execution is not verified; production rendering/editing/QC/export are not verified; Android SAF import and finished product UI are not implemented.
- Current known engineering boundary: Job leases are coordination primitives, not a worker; CS MCP exposes read-only tools only; manual publication handoff is metadata/verified-media references, not an upload or ZIP export.
- No application code or runtime behavior was changed in this documentation alignment. No test runner, Android build, or GitHub Actions workflow was executed. Stage 0 remains in progress pending deeper source and interface audit.


## Worker lease enforcement for Job completion — 20 December 2026

- Closed a lifecycle bypass found during Stage 0 source audit: legacy `job.transition` could previously move a Job that was actively claimed by a worker, bypassing the lease-authenticated worker path.
- Legacy transitions now reject Jobs with active worker identity/lease metadata. `job.complete_with_outputs` also requires the matching worker ID and live lease token when completing a claimed Job; successful completion clears lease metadata.
- The Bridge forwards worker lease credentials for verified output completion. Unclaimed manually-running Jobs retain the existing compatibility path.
- Added tests for rejecting legacy transition bypass, rejecting missing/invalid lease credentials for claimed output completion, and completing a claimed Job with verified media through the Bridge.
- Tests are authored but **NOT EXECUTED**. Explicit expired-lease recovery is implemented as a callable operation; automatic scheduling and crash-side-effect reconciliation remain unimplemented.


## Partial metadata patch contract — 20 December 2026

- Stage 0 audit identified a data-loss risk: the original Workspace DNA and Project creative-overrides update operations replace the entire supplied JSON object. This remains supported for explicit full replacement and backward compatibility.
- Added RFC 7396-style JSON Merge Patch support in `engine/json_patch.py`. New Bridge operations: `workspace.patch_dna` and `project.patch_overrides`. Nested objects merge recursively; `null` explicitly removes a key; arrays/scalars replace; unknown fields not mentioned in the patch are preserved. The resulting object remains capped at 32 KB.
- Agent context now states that partial changes must use the patch operations and that full-object replacement must be intentional.
- Added unit test definitions for nested preservation, unknown-field preservation, explicit deletion, invalid patch rejection, size limits, and HTTP Bridge round-trip. **Tests have not been executed.**

- Follow-up hardening: the merge-patch helper now rejects non-standard JSON numeric values such as NaN (`allow_nan=False`); Workspace and Project test definitions cover this rejection. Still not executed.


## Artifact restore guard correction — 20 December 2026
- Corrected `restore_artifact_version` to check Artifact `status` (not `artifact_type`) before allowing restoration of retained versions.
- Added a regression test asserting archived Artifact restore is rejected and its status remains unchanged.
- Test definition only; execution remains pending.

## Expired Job lease recovery and Media import hardening — 20 December 2026

- Added explicit `job.recover_expired` domain/Bridge operation. It only accepts a `running` Job with worker lease metadata whose expiry has passed; a live lease or unclaimed manually-running Job is rejected.
- Recovery invalidates the previous lease token, records recovery count/time and previous worker identity, then requeues while attempts remain or marks the Job failed at the attempt limit. It does not run automatically and does not prove that an interrupted worker had no external side effects; downstream work must remain idempotent/reconciled.
- Added test definitions for live-lease rejection, unclaimed Job rejection, stale-token invalidation, requeue, attempt exhaustion, and Bridge exposure. Tests are **NOT EXECUTED**.
- Hardened Media import and checksum verification to use opened file descriptors with `O_NOFOLLOW`, require regular files via `fstat`, and hash/copy from those descriptors. This removes the path check-then-reopen race for source imports and stored-asset verification. The import still accepts a backend filesystem staging path; Android SAF URI staging is not implemented.
- Inspected publication tracking: a `published` record requires a timezone-aware timestamp plus URL or external post ID, and is explicitly labelled `user_reported`. It is not platform-verified. No change was needed in this pass.
- No tests, runtime, Cybara, Android, or APK build were executed. No GitHub Actions workflow was used.


### Workspace Media Library integrity follow-up — 20 December 2026
- Found a parity gap: Project-local Media import/checksum verification used an opened file descriptor with `O_NOFOLLOW` and `fstat`, while Workspace-owned reusable Media still checked a path and reopened it later.
- Updated Workspace Media import to open the resolved source once, validate it as a regular file through `fstat`, and copy/hash from that same descriptor. The optional staging-root boundary is checked before opening; file size is checked both from metadata and actual copied bytes.
- Updated Workspace Media stored-file verification to use `O_NOFOLLOW`, `fstat`, regular-file and size checks, then checksum the opened descriptor. Workspace media-link metadata reads now use the no-follow JSON reader rather than a separate path read.
- Added regression tests for source symlink rejection, stored-file symlink rejection, and checksum mismatch. Tests are authored, not executed.
- This does not implement Android SAF. The importer still receives a backend path; SAF URI staging, cancellation, cleanup, and lifecycle remain open.


### Social Account identity integrity follow-up — 20 December 2026
- Found an invariant gap: Workspace social-account metadata allowed changing an account's platform after one or more Project publication records referenced that account. This could leave historical records with a platform that no longer matched the canonical account identity and could make later publication-record edits fail validation.
- `update_workspace_account` now rejects a platform change when any publication record in a Project linked to that account references its ID. Display name, handle, profile URL, notes, and status remain independently editable under their existing validation.
- Platform changes remain allowed before the account is used by a publication record.
- Added regression tests for both cases in `tests/test_workspace_accounts.py`. Tests are authored, not executed.
- This is a source-level invariant guard, not a cross-process transaction. Concurrent publication writes and account updates still require a later storage-locking/transaction design.


### Cross-process Workspace/Project metadata update serialization — 20 December 2026
- Added `engine/file_lock.py` with Linux `fcntl.flock` advisory exclusive locking and `O_NOFOLLOW` lock-file opening; verifies the lock file is a regular file.
- Workspace DNA replacement and partial-patch read/modify/write operations now share a Workspace-scoped lock.
- Project metadata updates and creative-override partial patches now share a Project-scoped lock.
- This closes the known lost-update window among these cooperating CS-next mutation entry points across separate processes. It does not serialize every JSON record in the application: Content, Research, Artifacts, Jobs, social accounts, publication records and Media metadata still need their own record-level concurrency design.
- The lock is advisory and only coordinates processes using this helper. It is not a sandbox or security boundary against other processes running under the same Android app UID. It relies on Linux/POSIX `flock`, appropriate to the planned Debian runtime; Android target runtime compatibility remains unverified.
- Added a multiprocessing regression test using four independent spawned processes and a symlink lock-file rejection test in `tests/test_file_lock.py`. Tests are authored, not executed.


### Job lifecycle cross-process serialization — 20 December 2026
- Extended the advisory `flock` wrapper to every existing Job mutation already decorated with the in-process serializer: create, transition, output completion, claim, heartbeat, expired-lease recovery, and worker finish.
- Job mutations now take a Project-scoped `.jobs-update.lock` in addition to the existing thread lock. This prevents two cooperating CS-next processes from both claiming the same queued Job or overwriting each other's lifecycle updates.
- Added a two-process same-Job claim regression test in `tests/test_jobs.py`; exactly one process should obtain the claim.
- This still does not make multi-record operations transactional (for example, Content + Publication or Asset + Job output provenance). It also does not provide automatic expired-lease recovery, worker supervision, or protection from non-cooperating processes sharing the app UID.
- The multiprocessing tests and target Debian `flock` behavior remain unexecuted/unverified.


### Content / Publication record concurrency — 20 December 2026
- `update_content`, `add_publication`, and `update_publication` now use a Content-record-scoped advisory `flock` lock.
- This closes the lost-update case where two processes append different Publication records to the same Content JSON and the last atomic rename silently overwrites the earlier append.
- Added a multiprocessing regression test that appends two independent publication records to one Content record and verifies both remain present.
- Asset import currently writes the immutable media file and then its metadata record; Job completion verifies imported Asset checksum/size before recording output provenance. No Asset deletion operation was found in the inspected Project Asset module, so the previously feared delete-vs-completion race is not currently an exposed API path. Cross-record atomicity is still not guaranteed: a process crash can leave an imported file without metadata, or a verified Asset can become unavailable after Job completion if external filesystem damage occurs.
- Workspace Library link/unlink and publication account identity changes are not yet part of one shared transaction lock. This remains an open race to resolve before multi-process publication use.
- Content concurrency tests are authored, not executed.


### Workspace Media link ↔ Content reference serialization — 20 December 2026
- Project-scoped `.media-link-update.lock` now serializes `link_asset_to_project` and `unlink_asset_from_project` against `create_content` and `update_content`.
- This closes the validation-to-write race where Content could pass the linked-Workspace-Asset check while another process unlinked that Asset before Content was saved.
- Content/Publication record locks remain separate and consistently nested after the Project media-link lock where both are needed. Publication-only mutations do not acquire the media-link lock, avoiding unnecessary serialization.
- This is cooperative advisory locking, not a transaction spanning arbitrary external filesystem changes. The lock order and behavior still require multiprocessing tests in the target Debian runtime.

### Research / Artifact cross-process consistency — 20 December 2026
- Research updates now serialize complete read-modify-write operations with a Project-scoped `.research-update.lock`; concurrent partial edits no longer overwrite each other among cooperating CS-next processes.
- Artifact creation, updates, and status transitions now share a Project-scoped `.artifact-update.lock`. This protects revision history/version increments, the one-selected-Concept invariant, and Scene Plan creation against a simultaneous Script revision.
- Content creation and Content updates now also acquire the same Artifact lock while resolving/pinning Script versions. This prevents a Script history-pruning pass from deleting a version in the gap between Content reading that version and saving its pin.
- Added multiprocessing regression tests for concurrent Research partial updates and concurrent Artifact title/data revisions. The tests are authored, not executed.
- Scene Plans continue to reference an exact Script version; they do not silently follow later Script edits. Script versions referenced by Scene Plans and Content remain protected by the existing history-retention scan.
- These are cooperative advisory locks, not multi-record database transactions. Other future writers must use the same lock contract. Runtime flock, multiprocessing tests, and Android/Debian behavior remain unverified.

### Social Account ↔ Publication cross-process consistency — 20 December 2026
- Added one Workspace-scoped `.social-accounts-update.lock` shared by account creation/update, Project account link/unlink, and account-backed Publication add/update. Publication operations acquire the Workspace account lock before the Content-record lock; account updates use the same Workspace lock while checking publication history.
- This closes the previously documented race where an account platform/status change could overlap a new Publication and leave the Publication platform inconsistent with canonical account identity. The allowed concurrent outcome is serialized: either Publication is recorded first and an incompatible platform change is rejected, or the platform change wins and the incompatible Publication is rejected.
- Account unlink now performs its Publication-reference guard inside the same Workspace lock, not only in the Bridge precheck. This prevents a concurrent Publication from slipping between the guard and unlink.
- Added a multiprocessing regression test for concurrent Publication creation and account platform change. Test is authored, not executed.
- Locking is cooperative and Workspace-wide for account-backed publication mutations; it is not a general database transaction. Account metadata that does not affect platform/status is serialized too, favoring correctness over parallel write throughput.
- The target Debian/Android `flock` behavior and all tests remain unverified.
Additional regression coverage: `tests/test_workspace_accounts.py` now also races Publication creation against direct account unlink. The expected serialized outcome is either Publication succeeds and unlink is rejected, or unlink succeeds and Publication is rejected because the account is no longer linked. Test authored, not executed.

### Reference / Research / Knowledge consistency — source updated, runtime unverified
- Reference update, Project Reference link/unlink, Research create/update, and Workspace Knowledge create/update now share a Workspace-scoped advisory lock contract. Operations that touch Project Research also take the Project Research lock second.
- Unlink is rejected while a Project Research record cites the Reference; remove the source from Research before unlinking.
- A regression test covers the dependency guard and the valid release sequence. It has not been executed.
- Earlier audit finding: Reference content was mutable under a stable ID without pinned evidence. Superseded by the later “Evidence snapshots” implementation section: new Research/Knowledge records capture point-in-time evidence snapshots; legacy records remain unpinned.
- No Reference delete API was found. Target Debian `flock` behavior and all tests remain unverified.


### Evidence snapshots — implemented in source, not yet test-verified
- Research stores point-in-time Reference snapshots; Workspace Knowledge stores point-in-time source snapshots and pins its originating Research assessment.
- Existing snapshots survive later edits to their live Reference or originating Research. Explicitly supplying the source-ID list in an update refreshes the snapshot. Knowledge validation uses its pinned Research provenance, not a later mutable Research verdict.
- SHA-256 checksums are validated when constructing agent context; missing and invalid snapshots are surfaced. Checksums detect data mismatch but are not digital signatures or proof of source authenticity.
- Legacy records without snapshots remain unpinned and are not silently backfilled from current Reference content.
- Regression tests were authored for snapshot persistence, explicit refresh, digest tampering, and Knowledge provenance preservation. They have not been run.


## Research pipeline audit — 2026-12-20

The detailed source-level findings and proposed implementation contract are recorded in [RESEARCH_PIPELINE_AUDIT.md](RESEARCH_PIPELINE_AUDIT.md). The current Research module is a claim/Reference metadata ledger only. It does not discover sources, fetch or extract external content, assess source quality, map claims to quotations and precise locators, or independently verify facts. Stored verdict labels are assessments, not proof. Evidence snapshots currently hash selected Reference metadata rather than complete external source content. Agent context now carries this limitation explicitly so downstream generation cannot misrepresent a stored verdict or metadata snapshot as fact-checking. Research remains an open high-priority gap; no live research adapter or verification engine is claimed implemented.


## Research assessment-state correction — 20 December 2026

- New Research records now carry `verification_state: assessment_only`. Existing records are surfaced to agent context with the same state even if the stored field is absent.
- Existing verdict labels (`supported`, `contradicted`, `mixed`) remain backward-compatible assessment labels; they must not be interpreted as independent verification or fact-check completion.
- Added regression assertions in `tests/test_research.py` for create and update behavior.
- GitHub Actions Core tests run #426 was queued after these commits. Its result has not yet been observed; no test pass is claimed.


## Cross-session continuity protocol — 20 December 2026

- Added [docs/SESSION_STATE.md](SESSION_STATE.md) as the canonical shared handoff for every ChatGPT/coding-agent session.
- Updated `AGENTS.md` and `docs/EXECUTION_CONTROL.md` to require reading the shared state before work and updating it after each session.
- GitHub Actions may be used for authorized CI/build tasks. CS-next remains independent from the old CS/HH repositories.
- This protocol change does not implement Research Engine features and does not claim tests or runtime checks passed.


## Research discovery provider slice — 21 December 2026

- Added no-key, public-index search adapters for Wikipedia and Crossref. Bridge action: `research.discovery.search`; results are persisted as Discovery candidates with provider/query provenance.
- Search response size is capped at 1 MB, request timeout is bounded, and HTTP redirects are rejected. Search results are candidates only; they are not captured sources, evidence, or verified facts.
- Focused mocked-provider tests were added. **Tests NOT RUN** and no live provider request was made in this session. Availability and behavior inside the Android runtime remain unverified.
- Scope is deliberately limited to encyclopedia and scholarly metadata indexes; this is not general web search or independent fact verification.


### Research discovery provider metadata sanitization — 21 December 2026
- Wikipedia search snippets and Crossref abstracts are now converted from provider HTML fragments to bounded plain text before candidate persistence. Script/style/noscript content is discarded; character references are decoded. This reduces markup injection risk in downstream consumers but is not a substitute for output-context escaping in the UI.
- Regression test authored for markup removal and active-content suppression. **Not executed.** Live provider compatibility and Android runtime networking remain unverified.
- This does not complete the Research pipeline. Explicit candidate promotion, capture, evidence extraction, editorial review, and agent-context integration still require test execution and end-to-end verification.

### Research Discovery → Agent Context wiring — 21 December 2026
- Agent Context now receives bounded Discovery candidate/session metadata, including provider/query provenance and promotion state. Candidates are explicitly marked `unverified_candidate`; they are not represented as captured sources or evidence.
- Research capability metadata now reports the limited Wikipedia/Crossref public-index search capability instead of incorrectly declaring source discovery unavailable. This is not general web search or independent fact verification.
- Regression test authored for candidate visibility and unverified status. **Not executed.** End-to-end behavior remains runtime-unverified.
### Codex transport verification and Research integration coverage — 21 December 2026
- Codex reports the socket-pinned source-capture task verified: 28/28 focused transport tests and 3/3 mocked Research discovery-provider tests pass on Python 3.13.5. Commit `d321ae4ffa51d2c9ac269a03f9148ea77a2508e3` is confirmed as an ancestor of `origin/main`.
- Codex reports 6 failures and 31 errors in the 260-test full suite, attributed to pre-existing bridge/planning/migration issues after comparison against base `df54635`. This is externally reported evidence and has not been independently reproduced here. No live provider connection was tested.
- Added an integrated Bridge-to-Agent-Context regression covering Discovery record → explicit promotion → mocked capture → exact excerpt evidence → human review → downstream context. It preserves the distinction between unverified discovery candidates, captured evidence, human review and independent fact verification.
- Test source was read back from `main`; **new integrated test NOT RUN** in this session. Codex should run the focused modules and full suite on the current commit before this path is marked verified.

### Research focused-test blocker repairs — 21 December 2026
- Fixed invalid lowercase Python boolean literals in `engine/agent_context.py` Research semantics that caused `NameError` during Agent Context construction.
- Corrected the corroboration test fixture to use SHA-256 digests matching the captured source text. The prior fixture was invalid under the intended integrity check, so the production code correctly excluded it.
- Corrected the exact excerpt locator assertion to the exclusive end offset (35, not 36); production offset calculation was already correct.
- Commits: `b5f4cdabdda313ad58fbe21acf3b158f3a830291`, `e939bcd06fbdc14c955ec0b54724bd03cb36c824`. Read-back completed. **Tests NOT RUN in this session**; Codex must rerun all four focused modules on current `main`.
