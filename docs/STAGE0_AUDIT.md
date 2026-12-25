# CS-next Stage 0 — Initial Readiness Audit

> **Historical audit notice (25 Dec 2026):** This Stage 0 audit records the 20 December snapshot. Its “not ready for APK build” conclusion and in-progress checklist are not active gates. Product UI source, diagnostic runtime proof, Research capabilities, exports, and bounded render operations have advanced since this audit. They do not imply full product acceptance. Use EXECUTION_CONTROL.md, WORK_INVENTORY.md, STATUS.md, and PRODUCT_SPECIFICATION.md for current work and evidence.

**Date:** 20 December 2026  
**Repository:** `vinzhy80/CS-next`  
**Branch:** `main`  
**Audit type:** source/documentation inspection through the connected GitHub repository. This is not an executed test, runtime, or device audit.

## Executive result

**Stage 0: IN PROGRESS. CS-next is not ready for APK build.**

The repository contains substantial domain foundations and a read-only MCP server, but it does not yet contain a verified, user-operable Content Studio workflow. The main gap is not another data model: it is the missing execution path connecting a human request, Cybara, CS tools, real production/editing capabilities, verified media outputs, and the Android UI.

No test suite, Cybara runtime, provider request, Android runtime, or APK build was executed during this audit.

## Evidence vocabulary

- **SOURCE PRESENT:** implementation or interface exists in the repository.
- **SOURCE GAP:** required behavior is absent or incomplete in inspected source/docs.
- **NOT VERIFIED:** execution evidence is unavailable.
- **CONFLICT:** repository instructions disagree and need one authoritative resolution.

## Findings by perspective

### 1. Ordinary human user

| Area | Finding | Status / consequence |
|---|---|---|
| First-use experience | The Android app is described as a runtime diagnostic, not a finished Content Studio UI. No complete Workspace-to-output interface is evidenced. | SOURCE GAP — ordinary users cannot operate the product end-to-end. |
| Workspace and DNA | Workspace DNA and Project creative overrides are persisted as JSON. The inspected update operations replace the supplied object rather than providing a documented merge/patch operation. | SOURCE PRESENT with UX/data-preservation risk — a partial editor submission could remove fields it did not include. |
| Research | Project Research records claims, assessments, and reference IDs. The inspected engine is a persistence/validation layer, not a live source discovery, extraction, or fact-verification service. | SOURCE GAP — research execution needs a real source adapter and evidence workflow. |
| Media import | Bridge import requires a file staged under the dedicated import directory. Android Storage Access Framework/content-URI staging is documented as not implemented. | SOURCE GAP — user-selected Android media cannot yet enter through a finished native flow. |
| Production/editing | Job and Asset records can track imported outputs, but do not generate, edit, transcode, preview, or export media. | SOURCE GAP — no real content production path. |
| Gallery | Gallery is a read-only metadata index; it is not a playback, editing, or export surface. | SOURCE PRESENT, product UI and media experience absent. |
| Publishing | Manual handoff validates metadata and attached media references. It does not create a ZIP/binary bundle, upload, or schedule a post. | SOURCE PRESENT, manual delivery still requires external human handling. |
| Approval/progress | Job statuses and handoff flags exist in the domain layer. No complete human-facing approval/progress UI is evidenced. | SOURCE GAP. |

### 2. Agent and machine

| Area | Finding | Status / consequence |
|---|---|---|
| Agent runtime | Cybara is the selected platform, but its gateway has not been launched in the intended Debian runtime through the CS integration. | NOT VERIFIED. |
| CS MCP | Five read-only tools exist: context, research, references, artifacts, and Gallery. No mutation, Job creation, production, approval, or publishing tools are exposed. | SOURCE PRESENT but insufficient for a full agent workflow. |
| MCP scope | Each MCP process uses an explicit Workspace/Project allowlist. Project switching requires restarting/reconfiguring the scoped process. | SOURCE PRESENT; lifecycle adapter is missing. |
| Job execution | Job persistence and worker lease operations exist. No production worker process or Cybara-to-Job execution adapter is evidenced. | SOURCE GAP. |
| Lease recovery | Expired leases are rejected by heartbeat/finish, but automatic expiry recovery/requeue and crash reconciliation are not implemented. Job locking is process-local. | SOURCE GAP; single Bridge process assumption must be enforced. |
| Provider/model | Provider settings, provider-backed CS inference, quota enforcement, and no-paid-fallback behavior are not implemented/verified in the CS integration. | SOURCE GAP / NOT VERIFIED. |
| Tool execution proof | A model response must not be confused with a real CS tool call. The current MCP server has a subprocess test definition, but no Cybara discovery/call evidence. | NOT VERIFIED. |

### 3. Developer and Android device

| Area | Finding | Status / consequence |
|---|---|---|
| Automated tests | Eighteen test modules are present. The single test named workflow end-to-end explicitly excludes Cybara, AI generation, media rendering, and social publishing; it exercises the domain-record workflow only. The repository test suite has not been executed in a usable checkout. | NOT VERIFIED. |
| Android runtime | Debian/PRoot/Cybara scripts and a diagnostic Android project exist. No target-device runtime result is recorded. | NOT VERIFIED. |
| Runtime supervisor | Android foreground service ownership, readiness gating, crash/restart recovery, and secure token handoff to the native UI are not evidenced as a complete product integration. | SOURCE GAP / NOT VERIFIED. |
| Resource budget | Cybara Linux ARM64 artifact is about 204 MB; actual RAM, storage, startup, thermal, battery, and lifecycle measurements on the target phone are absent. | NOT VERIFIED. |
| Security boundary | PRoot is not a VM or security boundary. Debian processes share the Android app UID. Broad shell/filesystem/browser/computer-use access must remain disabled unless separately constrained and justified. | ARCHITECTURAL CONSTRAINT. |
| Delivery mode | The current targetSdk 28 approach is a private sideload diagnostic compatibility path, not a public distribution solution. A modern-target executable strategy is unresolved. | OPEN DESIGN CONSTRAINT. |

## Cross-cutting risks and required treatment

### R1 — No executable end-to-end vertical slice
**Priority: Critical.** Domain records, MCP read access, and worker leases do not create a working agent. Implement one narrow workflow first and prove every transition with actual outputs.

Required sequence:
1. User creates/selects Workspace and Project.
2. CS assembles DNA, brief, research, and references.
3. Cybara receives bounded context and invokes an actual CS tool.
4. CS persists a real artifact/Job transition.
5. Production worker creates or obtains a real media file.
6. CS imports and checksum-verifies the file.
7. Editing/QC produces inspectable output and evidence.
8. Human reviews and prepares a manual publication handoff.

Do not mark this complete using mocked tool calls or synthetic Job status alone.

### R2 — Workspace DNA and Project override update contract
**Priority: High — partial-update data-loss path addressed in source; concurrency semantics remain open.** The legacy update operations still replace the complete JSON object for explicit replacement and compatibility. New `workspace.patch_dna` and `project.patch_overrides` operations use JSON Merge Patch semantics: nested objects merge, `null` removes a key, arrays/scalars replace, and unmentioned/custom fields survive. Tests cover nested preservation, explicit deletion, invalid input, size limits, and Bridge round-trip; they are authored but not executed. Concurrent edits still use read-modify-write without a cross-process revision/compare-and-swap guard and require a later decision.

### R3 — Research is currently a record layer, not a research engine
**Priority: High.** Add source discovery/fetch/extraction adapters, provenance, timestamping, claim-to-source mapping, and evidence assessment. Treat web content as untrusted input. Keep model-generated claims separate from verified source evidence.

### R4 — Static MCP access is not an execution adapter
**Priority: High.** Design a narrow Cybara integration adapter that manages scoped MCP child lifecycle, creates/inspects Jobs, maps tool calls to explicit CS operations, and returns structured results. Do not expose generic Bridge dispatch or shell access. Any future write tool needs authorization, approval, idempotency, and audit semantics.

### R5 — Android import and process lifecycle are product blockers
**Priority: High.** Implement SAF URI staging, file-size/type validation, cancellation, cleanup, and secure Bridge transfer. The Android service must supervise PRoot and Cybara, detect readiness, and recover from process death without duplicating or corrupting Jobs.

### R6 — Output pipeline does not exist yet
**Priority: Critical.** Production, editing, QC, and export need real engines/adapters and observable evidence. A stored media asset is not proof of rendering; a QC status is not proof unless its checks and results are recorded.

### R7 — Build and test evidence missing
**Priority: Critical.** Run the full Python suite in a real coding environment and capture exact command, revision, environment, exit code, and test summary. Then test Cybara and Android in the intended environment.

## Documentation conflicts found and corrected

- Removed the stale “Benchmark in parallel” Hermes row; Cybara remains the sole selected runtime.
- At the time of this audit, README deferred the diagnostic APK workflow and BUILD_HANDOFF excluded Actions from the current work. The owner later clarified that Actions are allowed when appropriate; the APK readiness gate still applies, and the current diagnostic workflow produces only a short-lived test artifact.
- STATUS now points to EXECUTION_CONTROL as the authoritative work order; older next-step notes are historical.

## Additional source finding and correction

- Found and corrected a worker-lease bypass: legacy Job transitions and verified-output completion could previously mutate a worker-claimed Job without the lease token. The legacy transition now rejects claimed Jobs; verified output completion validates worker identity and a live lease when the Job is claimed. Tests were added, but execution remains NOT VERIFIED.
- Clarified that the Workspace owns reusable libraries and account identities while Projects own working Research, artifacts, Jobs, deliverables, publication records, and approvals. Corrected the stale top-level summaries in AGENTS.md, DECISIONS.md, and FOUNDATION_AUDIT.md to match the current domain ownership model.

## Stage 0 exit checklist

- [x] Identify current repository and branch authority.
- [x] Establish one work-order document and platform ownership.
- [x] Correct the discovered Hermes / APK / GitHub Actions instruction conflicts.
- [x] Record source-level gaps from human, agent, and developer/device perspectives.
- [ ] Inspect every core module and its tests for boundary/contract mismatches.
- [x] Address partial Workspace DNA / Project override update data-loss risk with explicit merge-patch operations; test definitions added, execution pending.
- [ ] Reconcile module interfaces and resolve any remaining contradictory requirements.
- [ ] Produce a bounded Stage 1 test-execution handoff for the coding environment.

**Stage 0 is not complete.** The unchecked items require additional source inspection. Running the Python test suite belongs to Stage 1, not Stage 0. APK build remains blocked by the readiness gate in [EXECUTION_CONTROL.md](EXECUTION_CONTROL.md).


### Artifact restore guard correction — 20 December 2026
Source review found that `restore_artifact_version` checked `artifact_type` against status names instead of checking the record's `status`. The downstream update guard already prevented persistence, so this did not permit an archived/rejected Artifact to be modified, but it produced the wrong guard path. Corrected the check to use `current["status"]` and added a regression test for archived restore rejection. Test authored, not executed.

### Cross-domain contract review notes
- Script Content pins a retained Script version; history pruning retains versions referenced by Content and Scene Plans. The retention implementation was inspected; automated execution is still pending.
- Publication records marked `published` require a timestamp and URL or external post ID, but their verification field is `user_reported`, not platform-verified. This distinction must remain visible in UI and Agent claims.
- Manual publication handoff verifies attached media checksums and provides authenticated download references, but it does not create a packaged export, upload, schedule, or prove publication.
- Expired worker leases still have no automatic recovery/requeue path. Job serialization remains process-local, so multi-process claim safety is not established.

### Job lease recovery and media import follow-up — 20 December 2026
- Added an explicit expired-lease recovery operation. It invalidates the old bearer token, requeues within the attempt cap, or marks the Job failed after the final attempt. Live leases and manually-running Jobs without lease metadata cannot be recovered through this operation.
- Recovery is an operator/adapter-triggered primitive, not a scheduler or crash-recovery service. A worker may have completed an external side effect before dying; retries therefore still require idempotency keys or reconciliation in the future production adapter.
- Hardened media import and stored-file checksum verification to use `O_NOFOLLOW` file descriptors with `fstat` regular-file and size checks. This addresses source and stored-file path check/reopen races. App-level SAF URI import and staging lifecycle remain open.
- Confirmed publication `published` status is a user-reported record requiring timestamp and post reference; it is not platform verification.
- Test definitions were added, but none were executed. Multi-process Job locking, automatic recovery, production worker, SAF, and publication API integration remain open.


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

### Reference ↔ Research ↔ Workspace Knowledge consistency — 20 December 2026
- Workspace Reference Library updates now serialize under Workspace `.reference-knowledge-update.lock`.
- Research create/update operations acquire that Workspace lock before the Project `.research-update.lock`; Project Reference link/unlink uses the same lock order. This prevents a Research source validation from racing a Project unlink.
- A Project Reference cannot be unlinked while any Research record in that Project still cites it. The user/agent must first revise the Research source list; unlink then succeeds.
- Workspace Knowledge create/update shares the Workspace lock, so provenance validation and source-list edits cannot overlap Reference updates or Research mutations.
- No Reference delete operation exists in the inspected source. At the time of this earlier audit finding, Research and Knowledge stored source IDs without snapshots. This limitation is superseded by the later “Immutable evidence snapshots” section below: new records now capture source content, while legacy records remain explicitly unpinned.
- Added a deterministic regression test for unlink protection and release after Research source removal in `tests/test_references.py`. The test and the full suite are authored but not executed.
- Locking is cooperative advisory `flock`; target Debian behavior and multiprocessing races remain unverified.


### Immutable evidence snapshots — source implementation added, runtime unverified
- Added `engine/evidence.py` to capture the exact source fields used by a Research or Workspace Knowledge record, with capture time, source scope, and SHA-256 content digest.
- New Research records persist `reference_snapshots`. Existing snapshots are preserved when claim/assessment/verdict/limitations change; snapshots refresh only when an explicit `reference_ids` list is submitted.
- New Workspace Knowledge records persist `source_snapshots`. Knowledge created from Research also stores `provenance_snapshot` containing the originating claim, assessment, verdict, limitations, source IDs, and the Research source snapshots at curation time.
- Later Reference edits and Research edits do not rewrite those captured copies. Explicit source-list replacement refreshes the corresponding Reference snapshots. Knowledge acceptance/metadata validation uses its pinned originating Research snapshot, so later Research verdict changes do not retroactively rewrite or invalidate the curated Knowledge decision.
- Agent context exposes the snapshots, validates their SHA-256 digests, and flags missing/invalid snapshot IDs. Knowledge provenance snapshot validity is also exposed.
- SHA-256 here is an integrity checksum, not a publisher signature, trusted timestamp, or proof of authenticity. Existing pre-feature Research/Knowledge records without snapshots remain explicitly unpinned; they are not backfilled using current source content.
- Added tests for source-edit isolation, explicit refresh, digest mismatch detection, and preservation of Knowledge's originating Research snapshot. Tests have not been executed.
- Remaining verification: run focused tests and full suite; inspect context-size behavior with large snapshots; confirm Debian filesystem/locking behavior. No APK or runtime test performed.
