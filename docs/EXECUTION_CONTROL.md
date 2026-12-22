# CS-next Execution Control

**Authority:** This document defines the work order and handoff boundaries for CS-next. The canonical cross-session state is [docs/SESSION_STATE.md](SESSION_STATE.md); every session and agent must read it before work and append a truthful handoff before ending. The owner’s latest instruction is to complete system preparation and end-to-end readiness before APK build.

## 1. Single source of truth

- Repository: `vinzhy80/CS-next`
- Branch: `main`
- Product: one Android-first Content Studio with an app-private Debian-compatible runtime.
- Keep all product work, implementation, and verification within this standalone repository. Do not inspect, copy from, depend on, or modify old repositories CS or HH.
- ChatGPT must not initiate or retry GitHub Actions. This is a ChatGPT-specific constraint, not a project-wide ban; Codex/Kilo or another assigned agent is not prohibited by this rule from using Actions within its task authority. Record exact execution evidence in docs/SESSION_STATE.md.
- Do not build an APK until the readiness gate in section 5 is met.

If this document conflicts with an older handoff, follow this document and the latest explicit owner decision.

## 2. Who does what

### ChatGPT — architecture and integration coordinator
Owns:
- repository audit and cross-module consistency;
- product behavior, data contracts, API/MCP contracts, and acceptance criteria;
- focused source changes that can be made and reviewed through the connected repository;
- review of Freebuff/Cybara outputs against the agreed scope;
- maintaining this document and evidence-based status.

Must not claim local tests, Android execution, Cybara runtime, provider calls, rendering, or APK builds succeeded without captured evidence.

### Cybara — selected agent runtime
Owns:
- agent sessions, model/provider inference, tool scheduling, and agent execution;
- exposing the configured agent runtime to CS through its documented API and MCP integration.

Initial integration is a compatibility spike, not an assumption of success. The first test is limited to gateway startup, authentication, persistence, provider-backed chat, and CS read-only MCP tool discovery/call. Do not enable broad shell/filesystem/browser/computer-use access for the agent.

### Freebuff — implementation and Android build environment
Owns only assigned code tasks:
- implement Android-native UI and app lifecycle integration;
- implement app-private runtime provisioning/supervision and the CS Bridge client;
- integrate the selected Cybara runtime according to the accepted contract;
- run source tests and target-device checks when its environment supports them;
- build the APK only after explicit readiness approval.

Freebuff must not redesign Workspace/Project/DNA semantics, replace Cybara, add paid dependencies, introduce a new repository, or change the architecture without an explicit decision.

### Owner — product decisions and physical-device acceptance
Required only where access or human judgement is unavoidable:
- provide access to the installed Cybara runtime and Freebuff environment;
- configure provider credentials privately when a provider test is approved;
- perform or authorize target-phone installation and observed usability/resource tests;
- approve final content and publishing.

Do not ask the owner to perform repository work or collect data that the available tools can retrieve.

## 3. Work sequence

### Stage 0 — source-of-truth and architecture audit
Location: GitHub repository, coordinated here.

Audit record: [docs/STAGE0_AUDIT.md](STAGE0_AUDIT.md). This is an initial source-level audit; unchecked items remain open and no runtime/test pass is implied.

- Reconcile conflicting documentation and stale build instructions.
- Audit Workspace/DNA/Project/Research/Artifacts/Jobs/Media/Gallery/Publication boundaries.
- Identify incomplete operations and missing tests.
- Separate implemented source from executed/verified behavior.
- Produce a bounded task list with acceptance evidence.

Exit condition: no unresolved contradictory instructions; each major subsystem has an owner, interface, and honest status.

### Stage 1 — domain engine validation
Location: ChatGPT or another Python-capable local coding environment; source remains in CS-next. Freebuff may run additional checks when its environment is available.

Stage 1 must also run concurrent Workspace Media link/unlink versus Content reference tests (or equivalent controlled multiprocessing tests), confirming the shared Project lock prevents stale link validation. Stage 1 must run `tests/test_content.py` concurrent Publication append regression and verify Content update/Publication mutations preserve independent concurrent writes. Stage 1 must run the cross-process same-Job claim test in `tests/test_jobs.py` and the generic multiprocessing lock tests in `tests/test_file_lock.py`, confirming only one process can claim a Job. It must also confirm POSIX `flock` availability in the target Debian runtime. Stage 1 must specifically verify the worker-lease enforcement changes in `engine/jobs.py`, `engine/bridge.py`, and `tests/test_jobs.py`, including that a claimed Job cannot be completed or transitioned without its matching live lease. It must also verify `job.recover_expired`: live leases and unclaimed running Jobs are rejected, expired leases invalidate the old token, requeue within the attempt limit, and become failed when the attempt limit is exhausted.
Stage 1 must also run the Workspace/Project JSON Merge Patch tests, including preservation of unknown nested metadata, explicit null deletion, size limits, malformed input, and non-standard numeric rejection.
Stage 1 must run the Artifact restore regression test and existing Script/Scene Plan lineage, pinned-version, and history-pruning tests. It must also run the concurrent Research partial-update and Artifact revision tests in tests/test_research.py and tests/test_artifacts.py, verify only one Concept can be selected under concurrent transitions, and verify Script version pinning cannot race history pruning when Content is created or repinned. It must also run Workspace Media Library source/stored-file symlink and checksum-integrity regression tests in `tests/test_workspace_assets.py`. Stage 1 must also run the social-account publication platform-identity regression tests in `tests/test_workspace_accounts.py`. It must run the multiprocessing lock regression tests in `tests/test_file_lock.py` and confirm POSIX `flock` availability in the target Debian runtime.

- Run `python -m unittest discover -s tests -v`.
- Fix actual failures, not hypothetical ones.
- Add missing tests for ownership boundaries, restart/recovery, job leases, media integrity, publication handoff, and MCP protocol.
- Report exact test count, failures, command, environment, and commit.

Exit condition: the test suite runs in a named environment and all release-critical tests pass. Tests merely present in source are not a pass.

### Stage 2 — Cybara integration proof
Location: Cybara runtime, with CS-next MCP server and disposable data.

- Pin and record the Cybara version/artifact checksum.
- Verify ARM64 Debian guest startup and gateway lifecycle.
- Verify authenticated loopback API and unauthenticated rejection.
- Register the CS MCP child with one explicit Workspace/Project allowlist.
- Verify the five read-only CS tools are discovered and one real tool call returns the expected synthetic Workspace/Project data.
- Verify provider/model selection and a real provider-backed response only after cost/quota is known and user consent is explicit.
- Verify a real tool call separately from plain model text.
- Capture startup time, RSS, storage, logs, and restart/persistence behavior.

Exit condition: evidence proves runtime, MCP, and provider paths independently. If Cybara fails a concrete gate, stop and document the blocker; do not silently switch platforms.

### Stage 3 — real content workflow
Location: CS-next engine plus Cybara integration.

Implement and verify the actual path:
Workspace DNA + Project brief → source research and verification → reference analysis → concept → script → scene plan → production request → imported media output → editing → QC → content variants → human-approved manual publication handoff.

- Research must remain active throughout the pipeline.
- Generated text is not evidence; a Job record is not proof of rendering.
- Production and editing must create real files and register checksum-verified outputs.
- Every failure, pause, retry, and approval must have truthful state.
- No paid fallback or silent provider switching.

Exit condition: at least one representative content workflow completes with inspectable source evidence, editable artifacts, actual media files, QC evidence, and a truthful publication handoff.

### Stage 4 — Android app and Debian runtime integration
Location: Freebuff implementation environment, then target Android phone.

- Build native screens for Workspace, DNA, Projects, Research, artifacts, Jobs, Media/Gallery, and approvals.
- Connect the UI to the authenticated loopback Bridge.
- Implement document-picker import using Android content URIs and private staging; never accept arbitrary host paths from UI input.
- Provision and supervise the Debian runtime from app-private storage.
- Handle startup/readiness, stop, crash, restart, force-stop, process death, low storage, and interrupted work.
- Protect credentials and tokens in app-private storage; never put secrets in APK assets, arguments, or logs.

Exit condition: native UI can complete the representative workflow against the local engine/runtime without shell use by an ordinary user.

### Stage 5 — APK readiness and build
Location: Freebuff build environment.

APK build is allowed only when:
1. Stage 1 release-critical tests pass.
2. Stage 2 Cybara integration proof passes or an explicitly approved non-agent fallback exists.
3. Stage 3 representative content workflow passes.
4. Stage 4 native UI/runtime integration passes.
5. No critical security or data-loss issue remains.
6. The owner approves the build candidate.

Then build, install, and report artifact SHA-256, device/Android version, lifecycle results, and resource measurements. A diagnostic APK is not the finished product.

An owner may explicitly request a one-off diagnostic APK before these release gates pass to investigate a target-device blocker. Such a build is only a test artifact; it does not waive the gates or establish release readiness. Record the request, exact build evidence, and remaining device checks in `docs/SESSION_STATE.md`.

## 4. Handoff format — mandatory

Every task sent to Cybara or Freebuff must contain:

1. **Objective:** one bounded outcome.
2. **Source of truth:** repository, branch, and exact files/commit.
3. **Allowed scope:** files/modules that may change.
4. **Forbidden changes:** architecture, product behavior, dependencies, and repositories that must not change.
5. **Acceptance checks:** observable pass/fail conditions.
6. **Evidence required:** commands, logs, screenshots, hashes, runtime versions, or test output.
7. **Return format:** changed files, commit SHA, test results, known limitations, and any follow-up blocker.

No agent may report completion using phrases such as “done”, “working”, or “build passed” without the corresponding evidence.

## 5. Current gates and known blockers

- Domain source has substantial Workspace/Project, artifact, research, media, Job, Gallery, publication-handoff, and MCP foundations.
- Many test definitions have been authored but **not executed**.
- Worker lease primitives and an explicit expired-lease recovery operation exist, but there is no production worker process, automatic scheduler-triggered recovery, multi-process claim lock, or verified Cybara execution adapter.
- CS MCP read-only server exists in source, but Cybara launch, discovery, and real tool invocation are **NOT VERIFIED**.
- Provider-backed inference and cost/quota enforcement are **NOT VERIFIED**.
- Actual production/rendering, editing, QC, export/bundling, and publishing are **NOT VERIFIED or NOT IMPLEMENTED** as recorded in subsystem documentation.
- Android project is currently a runtime diagnostic project, not the finished Content Studio UI.
- Debian/PRoot/Cybara compatibility and target-device resource use are **NOT VERIFIED**.
- APK build is deferred until Stages 1–4 satisfy their exit conditions.

## 6. Change control

- Do not reopen settled platform selection without a concrete failed acceptance test or material new evidence.
- Do not add a second agent runtime in parallel.
- Do not add paid services or paid inference fallback.
- ChatGPT must not trigger or retry GitHub Actions. This is not a project-wide prohibition and does not automatically restrict Codex/Kilo or another assigned agent. Any use by another agent must remain within its assignment and the owner's authorization.
- Do not expand scope while a release-critical blocker remains.
- If an instruction conflicts with the owner’s latest explicit decision, stop and record the conflict before changing code.
- Update `docs/STATUS.md` only with source-backed implementation status and execution evidence. Keep planned, implemented, tested, and device-verified states separate.

### Social Account ↔ Publication concurrency acceptance
- Run `tests/test_workspace_accounts.py::WorkspaceSocialAccountTests::test_concurrent_publication_and_platform_change_preserve_identity` and `test_concurrent_publication_and_account_unlink_are_serialized` with the multiprocessing tests.
- The concurrent outcome must be serializable: either Publication commits against the original account platform and the platform change is rejected, or the platform change commits first and Publication against the old platform is rejected. Both must never succeed.
- Verify account unlink is rejected while any Publication record in that Project references the account, including when a Publication mutation races with unlink.
- Preserve lock order: Workspace `.social-accounts-update.lock` before Content-record `.lock`. No reverse acquisition path may be introduced.


### Reference ↔ Research ↔ Workspace Knowledge acceptance
- Run the new `tests/test_references.py::ReferencePersistenceTests::test_cannot_unlink_reference_used_by_research` test and the full suite.
- Run `tests/test_references.py::ReferencePersistenceTests::test_concurrent_research_source_removal_and_reference_unlink_are_serialized`; only the serializable outcomes are valid: unlink is blocked before Research releases the source, or unlink succeeds after source removal.
- Verify lock order is Workspace `.reference-knowledge-update.lock` before Project `.research-update.lock`; all Research create/update, Project Reference link/unlink, Workspace Reference update, and Workspace Knowledge create/update paths must follow the shared contract.
- Verify a Reference cannot be unlinked while cited by Project Research, and can be unlinked after Research no longer cites it.
- Source snapshot implementation is now present: Research and Knowledge retain point-in-time source snapshots, and Knowledge pins its originating Research assessment. Acceptance still requires executing the focused tests/full suite and verifying large-context behavior and target Debian filesystem/locking semantics. SHA-256 is an integrity digest, not a publisher signature.
- These tests and target Debian `flock` behavior are not yet verified.


### Evidence snapshot acceptance
- Run focused Research and Workspace Knowledge snapshot tests, then the full test suite.
- Verify a Reference edit does not alter a previously captured Research or Knowledge source snapshot.
- Verify Research/Knowledge source snapshots change only when the caller explicitly supplies a replacement source-ID list.
- Verify Knowledge pins the exact originating Research assessment/verdict and remains unchanged if that Research record is later revised.
- Verify later Research verdict changes do not retroactively invalidate or rewrite an already curated Knowledge record; validation must use its pinned provenance snapshot.
- Verify agent context flags legacy records with missing snapshots and corrupted snapshots with invalid digests; it must not present either as fully pinned evidence.
- Test context-size limits with large Reference analysis snapshots. The context builder must fail clearly rather than silently omit required evidence.
- SHA-256 is an integrity digest, not a publisher signature or trusted timestamp. Do not claim authenticity or legal chain-of-custody guarantees.
- All implementation tests remain unexecuted; Android/Debian runtime behavior is unverified.


Stage 1 Research validation must use [docs/RESEARCH_PIPELINE_AUDIT.md](RESEARCH_PIPELINE_AUDIT.md) as the acceptance contract. Verify that the existing Research CRUD path does not claim discovery/fetch/extraction/quality assessment/claim-level evidence verification; confirm the `research_semantics` warning reaches the Agent; and keep Research marked incomplete until source acquisition, immutable source-content capture, claim-to-evidence mapping, source-quality assessment, conflict handling, and reviewable verification are implemented and tested. A `supported` verdict with only a Reference ID must never be treated as independently verified fact.


## 7. Mandatory cross-session continuity

- Read [docs/SESSION_STATE.md](SESSION_STATE.md) before starting any task. It is the canonical record of current work, decisions, ownership, evidence and next action.
- At the end of every session, append a dated handoff to that file. Include changed files/behavior, exact checks and results, commit SHA, unresolved items, and one concrete next action.
- If no code changed, state that plainly. Never manufacture progress to fill the log.
- Update the shared state immediately after a material decision or implementation milestone, not only at the end of a long project phase.
- When the state file conflicts with a newer explicit owner instruction in the active conversation, follow the newer instruction and update the state file to reconcile it.
- A new session must continue the recorded active task unless new evidence or an explicit owner decision changes priority. Do not restart discovery, re-plan settled decisions, or silently switch scope.


## 8. Execution ownership and platform routing — supersedes ambiguous handoffs

The repository connector and a real execution environment are different capabilities. A successful GitHub file read/write proves repository persistence only; it does not prove that code imports, tests pass, an APK builds, or the app runs. ChatGPT must not use a GitHub Actions run as a substitute for the execution route below. Other assigned agents are not covered by this ChatGPT-specific restriction.

| Work category | Responsible platform/agent | Required output |
|---|---|---|
| Product scope, architecture, acceptance criteria, technical review | ChatGPT | Decisions tied to source evidence; focused edits only where appropriate; no invented runtime/test claims |
| Core Python/domain/Research/Bridge implementation and tests | GitHub Codespaces terminal + Codex CLI | Exact commit, changed files, command lines, environment, test summary, exit codes, logs |
| Cybara gateway/provider/MCP runtime integration | Freebuff Android/runtime agent, executing the existing Cybara smoke contract inside Debian ARM64 | Full smoke logs, gateway/API/tool-call evidence, provider/model identity, lifecycle and resource measurements |
| Android native UI, embedded Debian integration, APK packaging | Freebuff Android implementation/build environment | Source commit, Gradle command/log/exit code, APK SHA-256, installation and target-device lifecycle evidence |
| Independent Gradle build fallback | Limrun Gradle sandbox, only after owner cost approval | Remote Gradle logs, exit code, APK/AAB artifact and checksum; this fallback does not require GitHub Actions |
| Product acceptance and publication approval | Owner | Explicit acceptance; final export/publication remains owner-controlled |

### Default execution environment

- Use a GitHub Codespace attached directly to `vinzhy80/CS-next` and the selected branch. Codespaces provides a real Linux VM/container terminal; it is not GitHub Actions. On a personal GitHub Free account, the published allowance is 120 core-hours and 15 GB-month storage. Stop the Codespace when idle. ChatGPT must not initiate prebuilds that invoke Actions; this does not prohibit other agents from doing so within their assignment.
- Use Codex CLI in that Codespace for agentic coding and shell-based verification. Codex is available on ChatGPT Free with usage limits; Codex Cloud is not included on Free. Do not describe Codex Cloud as the selected Free-plan route.
- First execution task is a proof of environment, not a feature: clone/open CS-next, report branch and commit, Python version, install the declared project dependencies, run one existing focused unit test, capture exact output and exit code, and make no source changes. If this fails, diagnose the environment before assigning feature work.
- After the proof passes, move the active test backlog into that same Codespace and execute the focused tests plus full suite in dependency order. Record failures as failures; do not skip them silently.
- APK work remains gated by Stages 1–4. Do not build the current diagnostic APK and do not treat it as the finished Content Studio. When APK work becomes eligible, Freebuff is the primary assignee; Limrun is a paid fallback, not an assumed free service.
- If the assigned platform cannot perform its task, record the exact blocker and choose another platform based on evidence. Do not silently return the work to ChatGPT or the owner.

### GitHub Actions failure classification

The prior repeated failures have not been diagnosed from a verified workflow log in this session. The cause is therefore **UNKNOWN**; do not attribute it to GitHub or the repository without evidence. Possible categories include workflow trigger/permissions, billing/quota, runner assignment/startup, network/dependency access, or a workflow command/configuration defect. The project can proceed without resolving this diagnosis. ChatGPT must not trigger or retry Actions. This statement does not forbid other assigned agents from using or diagnosing Actions.

### Platform selection constraints

- Replit remains rejected by the owner.
- Firebase Studio is not a new-workspace option and is scheduled to shut down; do not select it.
- Cloud IDE/build services with subscription or credit charges require explicit approval before use.
- Android on-device IDE/builders are not assumed compatible with this multi-module Gradle/PRoot project until a clean build proof exists.
