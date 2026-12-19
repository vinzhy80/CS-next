# CS-next — Product and Architecture Decisions

**Status:** Initial baseline. Revise only when implementation evidence or an explicit product decision warrants it.

## Product

1. CS-next is a general-purpose Content Studio, not a niche documentary tool.
2. A Workspace is the top-level creative environment. It owns DNA, projects, references, research, media, outputs, and connected accounts.
3. DNA describes identity, audience, voice, direction, visual language, and content standards. It informs creative decisions but does not globally restrict research, tools, engineering, or user overrides.
4. The production flow connects brief/idea, research, reference analysis, concept/script, scene and asset planning, production/editing, quality control, Gallery, export, and user-approved publishing. Users may enter at the appropriate step; this is not a rigid wizard.
5. Research, citations, and factual verification remain available throughout the workflow.
6. The agent is an internal capability of CS. CS owns the UI, Workspace, DNA, context, memory, orchestration, and user experience.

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
5. Agent framework selection is **OPEN**. Evaluate against existing CS orchestration and router before adopting anything. Pydantic AI is a candidate for a focused prototype, not an approved dependency. Avoid installing multiple overlapping frameworks.

## UX

Calm, compact, legible, native-feeling Android UI. Prioritize workspaces, projects, research, production, media, and editing over decorative statistics. Avoid orange by default, oversized cards, gradients, heavy shadows, subscription panels, clutter, and generic AI-chat/dashboard layouts. Use Indonesian labels in the user-facing app where appropriate.

## Migration

The old CS repository is evidence and a source of reusable components, not the new product's governing architecture by default. Port only components whose behavior, dependencies, ownership boundaries, and tests have been inspected. Do not copy old generated artifacts, stale instructions, secrets, or unrelated Web/Vercel assumptions.
