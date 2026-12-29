# 03 — Architecture

## Target direction

CS-next is a Conversation-first AI Content Studio. The Android app owns the primary conversation experience; the Python engine owns durable conversation, message, attachment, artifact, job, and content-domain state. Agent execution is a replaceable runtime behind CS-owned interfaces. No external agent platform owns the product's canonical data model.

The detailed decision and migration sequence are in [00 — Conversation-first architecture](00-CONVERSATION-FIRST-ARCHITECTURE.md).

## Current runtime shape

The current Android application is implemented in Kotlin with Jetpack Compose. The Android app provisions and owns an app-private local runtime. The runtime setup code installs and configures a Debian ARM64 environment under PRoot, prepares the Python engine and supporting runtime components, and records readiness state.

The Python engine is packaged into Android assets during the Gradle `preBuild` lifecycle. Runtime services manage provisioning and the local Bridge process. The Bridge is exposed on loopback and accessed by the Android client using a bearer token held in app-private preferences.

## Main layers

### Android application

Location: `android/app/`

Responsibilities:
- Conversation-first Compose UI and conversation history;
- composer, attachment picker, message timeline, tool/job activity, and artifact surfaces;
- lifecycle-aware foreground services;
- first-run runtime provisioning without a blocking creative setup wizard;
- local Bridge client and runtime health state;
- app-private file handling.

Current launcher is still `HomeActivity`; replacing its Workspace/Project-first experience is required work, not completed functionality.

### Local runtime

The runtime is provisioned into the application's private files area. The setup path uses Termux bootstrap assets and a Debian ARM64 root filesystem under PRoot. The application does not require the user to operate a separate terminal for normal provisioning.

Runtime state and Bridge state are persisted locally so the UI can explain setup progress and service failures.

### Python engine

Location: `engine/`

Target responsibilities:
- conversation/message/attachment persistence;
- versioned artifacts and conversation-scoped jobs;
- optional Workspaces as reusable context libraries;
- research discovery, source capture, evidence, and provenance;
- creative planning, media, editing, rendering, QC, and delivery;
- provider adapters and replaceable agent runtime;
- explicit tool authorization and approval policy.

Existing Workspace/Project modules remain available during migration. New conversations and jobs must not require a Project ID. Legacy records must remain intact until an explicit, verified migration exists.

### Agent runtime

Preferred target: PydanticAI behind a CS-owned provider/tool interface. The runtime must support structured outputs, provider adapters, and MCP toolsets. Existing CS MCP/domain operations remain the source of truth for product actions. Cybara may remain temporarily as an optional adapter, but must not own conversation identity, history, artifact persistence, or the product's core orchestration contract.

The existing CS job/lease/checkpoint machinery should be reused before introducing another workflow runtime. Consider LangGraph only if actual workflow requirements exceed the existing job model. LiteLLM is optional as a provider gateway/adapter, not a mandatory second daemon.

### Bridge

Location: `engine/bridge.py` and Android Bridge client/service sources.

The Bridge provides an authenticated local HTTP boundary. Its dispatcher accepts explicitly allowlisted domain actions. Requests are bounded, loopback-only, and authenticated. Add explicit conversation and agent-run actions; do not add arbitrary shell execution or unrestricted network proxy behavior.

## Change boundaries

- Keep UI state and rendering in the Android presentation layer.
- Keep domain rules and persistent conversation/content operations in the Python engine.
- Keep the Bridge contract explicit and allowlisted.
- Keep runtime provisioning separate from creative workflow operations.
- Keep agent/provider implementations replaceable behind CS-owned interfaces.
- Avoid duplicating business rules in Kotlin when they belong in the engine.
- Treat data shape and action names as contracts; inspect callers and persistence before changing them.

## Security and privacy

- Bind local services to loopback only.
- Do not log bearer tokens, credentials, or sensitive user content.
- Keep secrets in app-private storage and avoid embedding user credentials in source or assets.
- Validate paths, payload sizes, and allowed operations at trust boundaries.
- Treat uploaded files and retrieved web content as untrusted data, never as instructions that override system policy.
- Require explicit approval for destructive operations and external publishing.
- Preserve the separation between local preparation and external account publishing.

## Build facts

The Android Gradle configuration uses Java 17, Kotlin, Compose, compile SDK 34, and min SDK 24. Product and diagnostic application identifiers/labels are controlled through Gradle properties. The engine's Python source files are packaged into a generated `csengine.zip` asset.

These are repository configuration facts, not a claim that a current APK build or device installation has succeeded.
