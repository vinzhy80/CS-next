# CS-next product acceptance criteria

This document defines product behavior from three independent perspectives. A release is not ready because only one perspective passes.

## 1. Human user acceptance

Test with a person who has not read the repository or learned its technical architecture.

### First-use path
- The person can identify what Content Studio does and start a Workspace without knowing what an API, provider, model, agent, CLI, Debian, or runtime is.
- Workspace identity and DNA can be created and edited using ordinary language and understandable controls. Advanced fields remain optional.
- The person can start a Project from a plain-language brief without being forced through irrelevant workflow stages.
- The application makes the next useful action clear without hiding navigation or forcing a rigid wizard.
- The person can stop, return later, and find the same Workspace, Project, drafts, references, and assets.
- The person can keep reusable sources, media, and curated Knowledge in the Workspace, then explicitly link selected items to multiple Projects without duplicate copies.
- The person can open one Workspace Gallery and see Project deliverables and linked media while understanding that a stored asset is not necessarily a rendered final export.

### Create-and-review path
- The person can request research or creative work in plain language.
- Research evidence is distinguishable from generated interpretation. Sources, uncertainty, and unsupported claims are visible.
- The person can edit, reject, regenerate, or continue from partial results.
- The person can tell whether an operation is queued, running, waiting for input, completed, or failed.
- The person can inspect the actual output, not only a success message.
- Export and publishing approval remain explicit user decisions.

### Usability and trust
- No technical setup is required for ordinary creation after initial installation and optional provider setup.
- Provider setup explains what a provider/model is, whether it is free or quota-limited, and what may incur a charge.
- No paid model or service is selected without clear user consent.
- Errors explain what happened and offer a practical recovery action.
- No destructive operation silently removes user work.

**Acceptance evidence:** observed task completion by a first-time user, recorded task failures, and confirmation that the user can identify output state and cost implications.

## 2. Machine/system acceptance

- The agent receives the correct active Workspace DNA, Project brief, current user instruction, and relevant history.
- Explicit current user instructions can override DNA preferences; DNA must not suppress research or factual verification.
- Research records preserve source links, claims, verdicts, limitations, and provenance.
- Curated Workspace Knowledge remains distinct from working Project Research, requires explicit source references, and is injected into agent context only when linked to the active Project.
- Workspace media files have one canonical owner; Project links are scope-checked, and Content cannot reference an unlinked asset.
- Gallery is a derived index over canonical deliverables and assets, not a second file store or a claim that rendering/export occurred.
- Tool calls are actually executed and their results are checked before the agent reports completion.
- The system distinguishes generated content, externally sourced evidence, user-supplied material, and edited derivatives.
- Long-running work exposes progress and supports cancellation or safe interruption.
- A failed provider request does not silently switch to a paid provider/model.
- A model response is not treated as proof that media was rendered, an export was written, or a post was published.
- Data survives process restart and interrupted operations do not corrupt prior successful outputs.
- Workspace and Project boundaries are enforced for every read/write and agent context assembly.

**Acceptance evidence:** integration tests with a real configured provider, tool-execution assertions, provenance checks, restart/recovery tests, and negative tests for cross-Workspace access and paid fallback.

## 3. Device/runtime acceptance

- A clean installation provisions the app-private runtime without requiring the user to operate a shell.
- ARM64 binaries execute inside the intended Debian-compatible userspace on the target Android version.
- Runtime startup, readiness, stop, crash detection, and restart are controlled by the Android app lifecycle.
- The native app communicates only with the loopback Bridge using an app-private token.
- The Bridge refuses unauthenticated requests, non-loopback binding, oversized payloads, and unknown operations.
- Files selected through Android's document picker are imported through a controlled content-URI flow; the Bridge must not accept arbitrary host filesystem paths from a UI request.
- Storage, memory, CPU, battery, network loss, low-storage behavior, force-stop, and reboot are measured on target hardware.
- User data and provider credentials remain in app-private storage and are not written to logs or APK assets.

**Acceptance evidence:** clean-install and upgrade tests, Android device test logs, resource measurements, security tests, and persistence/recovery tests.

## 4. End-to-end release scenarios

A release candidate must pass all applicable scenarios as a continuous workflow, not merely as isolated module tests.

1. Create Workspace → create Project → save brief → close app → reopen → verify persistence.
2. Add references → create research claims → inspect evidence and uncertainty → verify source IDs remain linked to the same Project.
3. Create one Workspace reference, media asset, and accepted Knowledge finding → link each to two Projects → verify canonical IDs/files are reused, unlink one Project, and verify the other Project and Workspace library remain intact.
4. Open Gallery → filter by Project/type/search → open the canonical Content or media record → verify the index does not expose full Content bodies or imply that a final render/export exists.
5. Ask the agent for a concept → verify Workspace DNA and Project brief are included → verify no unsupported claim is presented as fact.
6. Generate a deliverable → revise it → save versions/provenance → reopen and inspect the actual artifact.
7. Import a file through Android's document picker → verify managed copy and checksum → attach it to a deliverable.
8. Run a provider-backed tool workflow → verify the selected provider/model, real tool execution, no paid fallback, and recoverable error handling.
9. Export a deliverable → verify the file exists, opens, and matches the requested format.
10. Prepare publication variants → user reviews and approves → publishing is performed only through an explicitly configured supported integration; otherwise prepare a manual handoff with platform copy, selected account, and verified media references. Do not claim the handoff is a downloadable ZIP or that anything was uploaded.
11. Force-stop or interrupt an active task → reopen → verify completed work is intact and interrupted work has a truthful recoverable state.

## 5. Current implementation boundary

The Python domain engine and cross-module persistence test cover only part of the data workflow. The authenticated loopback Bridge is an initial app-integration layer for existing domain operations. Neither proves that the Android UI, Debian runtime, Cybara agent, provider inference, media processing, export, or publishing path is complete.

Do not mark any scenario PASS until it has actually run in the environment named by its evidence. Use NOT VERIFIED when execution evidence is absent.
