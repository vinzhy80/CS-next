# Agent Platform Evaluation — Initial Evidence

**Snapshot:** 20 December 2026  
**Decision:** No agent platform has been adopted yet. This is a candidate assessment, not a compatibility or performance test.

## Product requirement

CS-next needs an internal agent capability with a usable graphical interface during development, reusable skills/tools, research and browser capability, multi-step execution, provider flexibility (free models and BYOK), and a path to integration inside the Content Studio Android APK. The platform must not force a paid hosted service or require a second user-facing app.

## Candidate findings

### Cybara — strongest first integration candidate; NOT approved yet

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

1. Prototype Cybara first as a candidate **agent runtime**, not as a separate app and not as an assumed replacement for CS.
2. Compare Hermes on the same small, representative CS tasks.
3. Keep Pydantic AI as a fallback option for a thinner custom runtime if the ready-made platforms are too heavy or difficult to embed. It is a framework, not a ready-made general-purpose agent product.
4. Do not install Cybara, Hermes, Dify, Langflow, and Pydantic AI together.
5. Do not make the final selection until a real integration spike verifies: start/stop lifecycle, model/provider configuration, one CS-owned tool, Workspace/DNA context injection, structured results, approval flow, Android ARM64 startup, memory/storage, and no mandatory paid service.

## Non-decisions

- No platform is approved for production.
- No agent framework or runtime has been added as a dependency.
- No claim is made that any candidate runs inside the CS-next APK.
- Existing CS-next architecture is open to revision if evidence shows a better integration path.
