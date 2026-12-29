# 03 — Architecture

## Current runtime shape

The current Android application is implemented in Kotlin with Jetpack Compose. The Android app provisions and owns an app-private local runtime. The runtime setup code installs and configures a Debian ARM64 environment under PRoot, prepares the Python engine and supporting runtime components, and records readiness state.

The Python engine is packaged into Android assets during the Gradle `preBuild` lifecycle. Runtime services manage provisioning and the local Bridge process. The Bridge is exposed on loopback and accessed by the Android client using a bearer token held in app-private preferences.

## Main layers

### Android application

Location: `android/app/`

Responsibilities:
- application entry point and Compose UI;
- lifecycle-aware foreground services;
- first-run runtime provisioning;
- local Bridge client;
- runtime health and progress state;
- app-private file handling.

Current primary entry point: `android/app/src/main/java/app/csnext/diagnostic/HomeActivity.kt`.

### Local runtime

The core runtime is provisioned into the application's private files area. The setup path uses Termux bootstrap assets and a Debian ARM64 root filesystem under PRoot, then installs the Python engine. The application does not require the user to operate a separate terminal for normal provisioning. The Cybara ARM64 agent sidecar is optional: it is downloaded and checksum-verified only when the Project Agent setup starts the gateway, so core Workspace/Project operations do not depend on that extra download or provider configuration. The Android Project UI now includes an initial authenticated chat/setup path using Cybara's local REST API and a Project-scoped CS MCP registration. This is still partial: streaming activity, cancellation/recovery, structured output persistence, provider OAuth/CLI setup, real-provider verification and device performance evidence remain outstanding. See docs/08-AGENT-RUNTIME-DECISION.md.

Runtime state and Bridge state are persisted locally so the UI can explain setup progress and service failures.

### Python engine

Location: `engine/`

The engine is a domain layer, not the Android UI. The current source tree contains modules for:
- workspaces, DNA, projects, and account relationships;
- references, research discovery, source capture, and evidence;
- planning, creative intelligence, and agent context;
- jobs and worker coordination;
- media discovery, asset handling, media preparation, and captions;
- editing, rendering, render queues, and multimodal verification;
- artifacts, galleries, export packages, and publication packages;
- runtime/provider settings and MCP integration.

The presence of a module is evidence of source code, not proof that its behavior is complete or exposed in the app.

### Bridge

Location: `engine/bridge.py` and Android Bridge client/service sources.

The Bridge provides an authenticated local HTTP boundary. Its dispatcher accepts explicitly allowlisted domain actions. Requests are bounded, loopback-only, and authenticated. Do not add arbitrary shell execution or unrestricted network proxy behavior to this interface.

## Change boundaries

- Keep UI state and rendering in the Android presentation layer.
- Keep domain rules and persistent content operations in the Python engine.
- Keep the Bridge contract explicit and allowlisted.
- Keep runtime provisioning separate from creative workflow operations.
- Avoid duplicating business rules in Kotlin when they belong in the engine.
- Treat data shape and action names as contracts; inspect callers and persistence before changing them.

## Security and privacy

- Bind local services to loopback only.
- Do not log bearer tokens, credentials, or sensitive user content.
- Keep secrets in app-private storage and avoid embedding user credentials in source or assets.
- Validate paths, payload sizes, and allowed operations at trust boundaries.
- Do not follow redirects for authenticated local download requests unless a reviewed contract explicitly requires it.
- Preserve the separation between local preparation and external account publishing.

## Build facts

The Android Gradle configuration uses Java 17, Kotlin, Compose, compile SDK 34, and min SDK 24. Product and diagnostic application identifiers/labels are controlled through Gradle properties. The engine's Python source files are packaged into a generated `csengine.zip` asset.

These are repository configuration facts, not a claim that a current APK build or device installation has succeeded.
