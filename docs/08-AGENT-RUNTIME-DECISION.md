# 08 — Agent Runtime Decision

## Decision

**Keep Cybara as an optional Agent execution backend for the current implementation. Do not replace it yet. Do not make it a mandatory part of the core CS runtime.**

This is a provisional architecture decision based on the repository implementation and the upstream Cybara contract reviewed on 2026-12-29. Revisit it after the Android integration has build evidence and representative on-device measurements.

## What Cybara is — and is not

Cybara is an agent orchestration/runtime layer. It provides sessions, chat execution, tool policy, MCP integration, provider routing and related agent operations. It is **not an AI model** and does not itself guarantee free inference, provider access, or model quality.

CS-next remains responsible for:
- Workspace, Project, DNA, research, assets, editing, render, review and delivery data;
- domain validation and durable product state;
- the authenticated CS Bridge and scoped MCP operations;
- the Android product experience and approval decisions.

Cybara is only an execution adapter. It must not become the source of truth for CS content or business rules.

## Why it is retained for now

1. The pinned Linux ARM64 CLI exposes a local authenticated gateway with a documented chat/session API.
2. The upstream runtime supports persistent agent sessions, multiple providers, MCP servers and tool-policy controls. Those are capabilities CS would otherwise need to implement and maintain.
3. The current CS integration already has a Debian/PRoot launch path, checksum verification, provider registration scripts and scoped CS MCP server registration.
4. The component is downloaded on demand; it is not embedded into the base APK or required for manual Workspace/Project workflows.

Upstream references:
- https://github.com/metaspartan/cybara
- https://github.com/metaspartan/cybara/blob/main/docs/api.md
- https://github.com/metaspartan/cybara/blob/main/docs/agent-runtime.md
- Pinned release: https://github.com/metaspartan/cybara/releases/tag/v1.0.2628

## Known costs and risks

- The pinned Linux ARM64 executable is 204,262,392 bytes (about 195 MiB) and the current installer requires at least 420 MiB free before download/extraction. This is material on a phone and must remain optional.
- The gateway runs inside Debian/PRoot. CPU, RAM, thermal load, startup time and battery behavior have not been established on the target phone.
- A local gateway key only authenticates CS-next to Cybara; it is not a model credential and does not pay for inference.
- The current setup path supports Kilo's keyless gateway route and selected BYOK providers. Provider access, free-tier eligibility, quotas and model availability are external and can change. OAuth/CLI credential reuse is not yet exposed through the CS Android UI.
- Cybara is a large general-purpose agent platform. CS must expose only the tools and operations required for content work; unrelated terminal, wallet, channel, browser or automation capabilities must not be granted by default.
- The current Android chat integration is newly implemented and has not yet been build- or device-verified. It must remain marked partial until a real provider response and scoped CS operation are demonstrated.

## Required integration boundaries

1. Keep Cybara optional and install it only when the user opens/configures Agent functionality.
2. Keep the gateway bound to loopback and authenticated. Never expose the gateway to LAN or the public internet by default.
3. Register the CS MCP server with exactly one active WORKSPACE_UUID:PROJECT_UUID scope. Re-apply and verify that scope before every chat turn so a prior Project session cannot inherit another Project's scope.
4. Keep extension/install tools disabled by default. Do not grant broad shell, filesystem, wallet, publishing or unrelated automation permissions.
5. Do not write provider keys into logs, prompts, Git, APK assets or ordinary UI state. Provider credentials belong only in the runtime's protected configuration path.
6. Keep session IDs and chat transcripts separate per Workspace and Project. Do not treat a Cybara session as a CS artifact until a CS domain operation persists it.
7. Preserve a manual workflow when Cybara is absent, offline, unconfigured or out of quota.

## Replacement criteria

Replace Cybara only if evidence shows one or more of the following cannot be resolved:
- the ARM64 runtime is unstable or unusably slow on the target Android device;
- its binary/storage or memory cost is disproportionate to the actual CS features used;
- the provider/authentication path cannot support the user's practical free/low-cost requirements;
- the upstream API, license, security model or maintenance posture becomes unsuitable;
- a smaller runtime provides the required persistent sessions, MCP/tool execution, scoped permissions, cancellation/recovery and provider flexibility with materially lower device cost.

Any replacement must be compared against the same acceptance cases. A prompt-only wrapper or raw model API call is not an equivalent replacement for a persistent tool-using agent runtime.

## Alternative candidates reviewed

- **Goose + ACP providers:** worth benchmarking if reuse of existing CLI/subscription authentication becomes a priority. Its documentation describes ACP providers that can reuse subscriptions and pass MCP extensions through, but currently documents no session fork/resume for those ACP sessions. Android ARM64/PRoot suitability and resource cost are not established. References: https://goose-docs.ai/docs/guides/acp-providers and https://goose-docs.ai/docs/getting-started/providers/
- **Pydantic AI / Pydantic AI Harness:** useful if CS decides to own its own agent runtime and wants typed tools, provider adapters, structured output and selectable durable-execution engines. It is a Python framework/SDK, not a ready-made hosted agent runtime or a drop-in mobile chat service; CS would need to build and maintain sessions, orchestration, persistence, permissions, UI and operations. References: https://pydantic.dev/docs/ai/overview/ and https://pydantic.dev/docs/ai/production/
- **Raw provider API / prompt-only agent:** smaller, but not equivalent. It would leave session persistence, tool orchestration, MCP lifecycle, retry/recovery, approvals and provider routing to CS.

These candidates do not currently justify removing Cybara. Goose should be evaluated if subscription/ACP reuse is more important than full session continuity; Pydantic AI should be evaluated only as a deliberate move to a CS-owned runtime, not as a quick binary replacement.

## Portability requirement

Keep the product-facing Agent contract independent from Cybara-specific API shapes. The current implementation may use Cybara's local REST API, but CS domain operations, Workspace/Project scope, session ownership and UI state must remain behind a CS-owned adapter. Future adapters may use ACP, MCP, a CLI/OAuth runtime or another local/hosted agent without rewriting the content engine.

## Current status

- [x] Optional on-demand Cybara binary provisioning.
- [x] Authenticated loopback gateway client.
- [x] Project Agent chat surface and session ID persistence added.
- [x] CS MCP scope is checked/re-applied before each submitted turn.
- [ ] Build the current APK successfully.
- [ ] Verify real gateway health and a real provider response.
- [ ] Verify that MCP calls cannot cross Workspace/Project scope when switching sessions.
- [ ] Add streaming activity, cancellation, retry/recovery and structured result persistence.
- [ ] Measure install size, memory, startup time, battery and thermal behavior on the target Android phone.
- [x] Add a CS-owned Agent runtime client interface around the initial Cybara adapter.
- [ ] Implement at least one alternative adapter before considering a replacement.

## Change control

Do not remove Cybara or replace it based only on preference, version age, or a single failure. Record concrete measurements and acceptance failures first. Conversely, do not preserve Cybara for continuity if the replacement criteria are met.