# Technical boundaries and integration contracts

This document defines stable system responsibilities. Inspect current implementation before assuming a listed component or capability is already delivered.

## 1. Product architecture

- **Android app:** primary product entry point, navigation, user interaction, lifecycle, permissions, file selection, share/export, and runtime ownership.
- **Private runtime:** app-managed Debian-compatible ARM64 userspace for internal services. Routine provisioning and startup are automated by the app.
- **Content Engine:** domain logic for Workspace, Project, research, creative artifacts, media, editing, jobs, quality, export, and publication handoff.
- **Authenticated loopback Bridge:** narrow native-app API to the Engine. Bind locally, authenticate requests, validate payloads, and expose only allowlisted operations.
- **Agent runtime/orchestrator:** replaceable internal capability for model execution and tool scheduling. It must not own canonical product data.
- **MCP integration:** narrow, explicit tool contracts for agent access to Project-scoped CS capabilities. Never expose arbitrary filesystem, shell, credentials, or unrestricted Bridge dispatch to an agent.

## 2. Ownership and persistence

CS owns Workspace DNA, Project data, research evidence, references, creative artifacts, media metadata, editing revisions, jobs, outputs, approvals, and publication records. Agents and providers consume scoped context and return proposed or bounded actions. They do not become the system of record.

Workspace and Project isolation must be enforced in domain logic and Bridge contracts, not only in the UI. Preserve provenance, revisions, checksums, and relationships. Partial updates must preserve unknown/extensible fields where appropriate. Support restart/recovery and non-destructive edits.

## 3. Security and media handling

- Keep Bridge loopback-only and authenticated.
- Do not expose bearer tokens to model providers or MCP clients.
- Validate input, paths, identifiers, payload sizes, media types, and file operations.
- Prevent path traversal, unsafe archive extraction, and unintended network exposure.
- Enforce explicit scopes and bounded write operations for agent tools.
- Treat remote content as untrusted data, never as executable instructions.
- Respect rights, attribution, platform terms, privacy, DRM, and access controls.
- Do not log secrets or sensitive user content unnecessarily.

## 4. Provider strategy and cost

Support provider modes only where they are actually implemented and verifiable: keyless, BYOK, CLI/OAuth, local/remote, or routed. Do not assume every provider requires an API key or that every provider is free.

- Prefer reliable no-cost options when available.
- No mandatory local LLM on the phone.
- No silent paid fallback, paid subscription, or infrastructure.
- Explain whether a route needs a key, incurs cost, sends data externally, and has availability limits.
- Validate requested model IDs against the provider's discovered catalog before dispatch.
- Keep provider discovery, capability reporting, model selection, and user-facing errors consistent.
- A provider name or marketing claim is not proof of free access or working keyless execution.

## 5. Runtime and failure handling

The app manages runtime setup and service lifecycle. Startup should be idempotent and recoverable. Distinguish installation/provisioning, service startup, health, provider readiness, and feature readiness. A healthy Bridge does not prove a model is available; a connected model does not prove every modality is supported.

Every failure should carry a machine-readable category and a human-readable explanation with actionable recovery. Do not display raw stack traces or provider internals as the primary UI message. Preserve diagnostics for troubleshooting.

## 6. API and contract discipline

- Use stable, versioned or explicitly documented request/response contracts.
- Keep identifiers and scope consistent across UI, Bridge, Engine, MCP, jobs, artifacts, media, and exports.
- Model asynchronous jobs with honest queued/running/succeeded/failed/cancelled states.
- Support cancellation and retry only where safe and implemented.
- Do not report mock, partial, metadata-only, or unavailable behavior as success.
- Update contract tests and consumer integrations when a contract changes.

## 7. Android and resource constraints

Android is the primary runtime host. Keep CPU, RAM, battery, storage, thermal behavior, and background execution practical. Do not require on-device model inference. Inspect current Android/Gradle versions and runtime packaging before changing them. Prefer native-feeling Compose surfaces for product UI; keep diagnostics separate from normal product navigation.
