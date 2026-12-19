# CS-next — Current Status

**Snapshot:** 20 December 2026  
**Repository:** `vinzhy80/CS-next`  
**Latest implementation focus:** Agent runtime/platform integration assessment. See repository history for the current commit.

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
- Revised `docs/DECISIONS.md` and `AGENTS.md`: CS-next may adopt a ready-made agent runtime and replace its own orchestration if evidence supports it. Existing architecture is not protected from replacement.

## Legacy source inspection

- Read legacy README, AGENTS, AI_START_HERE, PROJECT_STATE and ROADMAP.
- Read Product Constitution, System Architecture, Local Linux Runtime, and partial Source Inventory.
- Inspected Android Gradle configuration, manifest, MainActivity, StudioCoreIntegrity, Bridge entrypoint and provider registry.
- Confirmed substantial source exists, but this inspection is not a full code audit or runtime validation.
- Important runtime finding: legacy Android packages a Termux-derived ARM64 userspace in app-private storage; it is not a separate Linux kernel/VM and first boot downloads additional packages.

## Verification

- Workspace implementation, CLI, package metadata and test definitions are present.
- **GitHub Actions execution: NOT VERIFIED**. No run was returned for the workflow push commit.
- **Repository unit-test suite: NOT VERIFIED**. Test definitions have not yet been executed against the checked-out repository.
- **CS-next build/APK/install/Android ARM64 runtime: NOT VERIFIED**.
- **End-to-end Workspace UI flow: NOT IMPLEMENTED**.
- Provider calls, research, media import, rendering, Gallery playback and export remain NOT VERIFIED in CS-next.
- Provider free quota/availability and physical-device memory/lifecycle behavior remain NOT VERIFIED.
- Bun/Cybara startup inside the intended embedded Debian ARM64 userspace remains NOT VERIFIED.
- Cybara gateway integration with CS Workspace/DNA, one CS-owned tool, and the Android app lifecycle remains NOT VERIFIED.
- Hermes runtime/browser compatibility on the target Android device remains NOT VERIFIED.

## Next implementation work

1. Build a reproducible Cybara/Bun ARM64 runtime spike using the same Debian-compatible userspace strategy intended for CS-next; verify startup, SQLite, loopback API auth, SSE, shutdown, and process recovery.
2. Test one provider-backed chat and one tool call, then inject a test Workspace/DNA context and a minimal CS-owned tool through the documented API/runtime extension points.
3. Measure resource use and Android lifecycle behavior on the actual target device. Verify sandbox assumptions before exposing filesystem/process tools.
4. Compare Hermes Agent on the same representative task and resource constraints.
5. Select or reject a ready-made runtime based on evidence. Then build the native CS UI and adapter around the selected runtime rather than committing to a runtime prematurely.
6. Execute the existing Workspace tests and continue the APK/runtime work; the agent evaluation does not block independent product implementation.

This status is an evidence snapshot, not a rigid phase gate. Independent work may proceed when a particular validation path is unavailable.
