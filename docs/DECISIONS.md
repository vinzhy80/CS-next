# CS-next — Product and Architecture Decisions

**Status:** Initial baseline. Revise only when implementation evidence or an explicit product decision warrants it.

## Product

1. CS-next is a general-purpose Content Studio, not a niche documentary tool.
2. A Workspace is the top-level creative environment. It owns DNA, projects, references, research, media, outputs, and connected accounts.
3. DNA describes identity, audience, voice, direction, visual language, and content standards. It informs creative decisions but does not globally restrict research, tools, engineering, or user overrides.
4. The production flow connects brief/idea, research, reference analysis, concept/script, scene and asset planning, production/editing, quality control, Gallery, export, and user-approved publishing. Users may enter at the appropriate step; this is not a rigid wizard.
5. Research, citations, and factual verification remain available throughout the workflow.
6. The agent is an internal capability of CS, not a separate product the user must operate. CS owns product experience, Workspace, DNA, content-domain data, and user-facing approval. A selected agent runtime may own execution, planning, memory, tool orchestration, and session management when it is demonstrably better; CS integrates it through a replaceable adapter. Do not duplicate mature runtime capabilities merely to preserve a custom architecture.

## Runtime and delivery

1. Primary target is an installable Android APK.
2. Android UI is native Kotlin/Jetpack Compose.
3. The APK carries and manages a private Debian-compatible ARM64 userspace/runtime in app-controlled storage. The exact bootstrap/runtime implementation remains subject to build and device evidence.
4. Local services bind to loopback only and require authenticated requests.
5. No Vercel, public server, laptop, ADB, separately installed Termux, or local LLM is a prerequisite for the core local workflow.
6. Target practical operation around 4 GB RAM; bound background work, concurrency, and temporary storage.
7. Web/PWA may be optional tooling or a secondary surface, never the required Android runtime.

## AI and providers

1. Prefer free/open tooling and user-configured BYOK.
2. No paid provider may be invoked without explicit user opt-in and clear cost disclosure. Never silently fall back to paid inference.
3. No required local LLM inference on the phone.
4. Keep provider adapters replaceable and expose real provider configuration, capability, quota, and error state.
5. Agent runtime/platform selection is **OPEN**. Evaluate ready-made agent platforms before defaulting to a framework. Cybara and Hermes Agent are parallel integration-spike candidates: Cybara through its Bun/Linux ARM64 gateway, Hermes through its Android/Bionic package and gateway. Pydantic AI remains a fallback for a thinner custom runtime, not the assumed default. Existing CS routing/orchestration is not privileged: retain, replace, or remove it based on measured capability and integration cost. No candidate is approved until Android ARM64, provider, Workspace-context, tool, approval, resource, and licensing checks have evidence.

## UX

Calm, compact, legible, native-feeling Android UI. Prioritize workspaces, projects, research, production, media, and editing over decorative statistics. Avoid orange by default, oversized cards, gradients, heavy shadows, subscription panels, clutter, and generic AI-chat/dashboard layouts. Use Indonesian labels in the user-facing app where appropriate.

## Migration

The old CS repository is evidence and a source of reusable components, not the new product's governing architecture by default. Port only components whose behavior, dependencies, ownership boundaries, and tests have been inspected. Do not copy old generated artifacts, stale instructions, secrets, or unrelated Web/Vercel assumptions.


## Android runtime packaging and target SDK

The app-private Debian/PRoot/Cybara executable strategy is coupled to Android's W^X policy. Android 10+ blocks direct execution of files in writable app home directories for apps targeting API 29+. For the current private sideloaded Android 13 target, a targetSdk 28 build is the first compatibility path to test because the legacy CS app uses it for this exact reason. This is not a general recommendation for public Play distribution. A modern-target build requires a different executable packaging/loader design. Do not change targetSdk independently of the runtime packaging architecture.
