# Conversation-first product and agent architecture

Status: **DECISION — replaces the Project-first Android experience**

## Product definition

CS-next is an AI-powered Content Studio. It is not a project-management application with AI added to it. The primary user surface is a persistent conversation with an agent that can understand intent, work with supplied references, use research and production tools, and return inspectable deliverables.

The user must be able to open the app and send a message immediately. No Workspace creation, DNA form, Project creation, provider selection, social-account setup, or onboarding questionnaire may block the first conversation.

## Experience contract

1. **Home opens to Conversation.** Show the current conversation and a clear composer. A first-use state contains one concise invitation and example prompts, not setup cards or empty database instructions.
2. **Conversation is the durable unit of work.** Replace user-facing Project navigation, labels, creation flows, and stage navigation with Conversations. A conversation can contain many deliverables and workstreams; it must not be constrained to one content format or one output.
3. **Chat is the interface, not a decorative feature.** Messages, attachments, tool activity, research citations, approvals, generated artifacts, errors, and resumable jobs appear in the conversation timeline. The composer supports ordinary language and file/reference attachment.
4. **AI performs the work.** It should infer a reasonable next step from the user's message and supplied materials, explain only material assumptions, and invoke available capabilities. It must not turn every request into a manual form or ask for information already present in the conversation or attachments.
5. **Progressive disclosure.** Workspace identity/DNA, provider configuration, accounts, media libraries, and advanced controls live in secondary settings/library surfaces. Ask for a missing detail only when it is genuinely required to proceed.
6. **User control.** Show the action being taken, allow cancellation where safe, request approval for consequential or destructive actions, preserve revisions, and distinguish completed work from suggestions or blocked steps.
7. **Honest capability reporting.** A prompt, prepared context, metadata record, or queued job is not an AI result. Show provider/tool failures and partial results explicitly. Never fabricate research, file analysis, publishing, or successful execution.
8. **Visual direction.** Native-feeling Android, quiet neutral palette, restrained typography, compact navigation, strong reading hierarchy, direct manipulation of artifacts, and a thumb-reachable composer. No orange by default, no setup dashboard, no decorative stats, no giant rounded cards, and no generic AI landing-page layout.

## Capability-first boundary: internal capability is not a UI requirement

A module, agent, provider, tool, workflow, or service does not earn a frontend screen merely because it exists in the architecture. The UI is an interaction surface, not a one-to-one map of backend modules.

Default to internal, callable capabilities:
- Agent runtime, model/provider adapters, MCP servers and tools.
- Research/discovery, evidence evaluation, reference analysis.
- Concept/script/scene planning and creative intelligence.
- Media processing, editing/rendering, QC, job orchestration and publishing preparation.
- Context assembly, memory/retrieval, routing, retries and persistence infrastructure.

Expose a UI only when the user must meaningfully configure, inspect, approve, edit, compare, or act on something. Prefer invoking capabilities through natural-language conversation and presenting their outputs as contextual artifacts or concise activity events. A dedicated screen/editor is justified only by a distinct task that cannot be handled clearly in the conversation/artifact view.

Do not create separate frontend pages for every agent, tool, provider, research module, pipeline stage, or backend service. Do not add permanent navigation tabs simply to mirror internal architecture. Internal capabilities must remain modular and testable without having their own UI.

## Core domain model

- **Conversation**: durable thread, title, timestamps, status, selected context, and message ordering.
- **Message**: user/assistant/tool/system event; text plus typed content blocks; references to attachments, tool calls, citations, and artifacts.
- **Attachment**: immutable imported source with checksum, MIME/type metadata, provenance, and safe local path/URI handling.
- **Artifact**: versioned deliverable (concept, research synthesis, script, scene plan, article, carousel, audio plan, edit timeline, render, publishing package, etc.) linked to a conversation and optionally to a workspace.
- **Job**: resumable work execution with checkpoints, cancellation, retries, output references, and error state. Jobs are conversation-scoped; a Project ID must not be a prerequisite.
- **Workspace**: optional reusable context container for brand DNA, knowledge, reference collections, assets, and social accounts. It is context, not a mandatory first-run object.
- **Provider profile**: optional model connection/configuration. Target credentials storage is Android Keystore-backed encrypted local storage; the current adapter encrypts the API key with Android Keystore and stores only ciphertext in app-private preferences. Physical-device recovery and key invalidation still require validation. Keys never enter conversation history, logs, exports, or model-visible context.

Existing Project-scoped records must remain readable during migration. Do not delete or rewrite user data. Add nullable conversation links and a migration/association path; retain legacy Project IDs as provenance until safe conversion is demonstrated.

## Agent architecture decision

### Preferred direction: PydanticAI as the agent framework

Adopt **PydanticAI** as the primary Python agent framework, behind a CS-owned provider and tool interface. Reasons:
- Python-native and compatible with the existing Debian/Python engine.
- Typed inputs/outputs and validation suit structured creative artifacts and tool contracts.
- Supports provider-specific model integrations and MCP toolsets (local stdio and remote transports).
- Keeps the application in control of its system prompt, context assembly, tools, approval policy, persistence, and UI.
- Smaller conceptual surface than adopting a complete external agent platform as the product's runtime.

Official references:
- https://ai.pydantic.dev/
- https://ai.pydantic.dev/mcp/client/
- https://ai.pydantic.dev/models/overview/

### Provider portability

Create a CS-owned `ModelProvider` adapter boundary. The agent and conversation store must not depend on Cybara-specific agent IDs, session IDs, or gateway routes.

Provider classes to support incrementally:
- Direct API providers through supported PydanticAI model adapters.
- OpenAI-compatible endpoints, including user-supplied gateways.
- Local-network or user-hosted inference endpoints (not a local LLM running on the phone).
- Explicit CLI/OAuth adapters only where a provider has a documented, supported non-interactive interface and secure credential flow.
- Optional LiteLLM adapter/gateway if it materially improves provider coverage or routing; do not require a second proxy process for the first working chat.

No automatic switch to a paid model. Free/paid status, quota, price, and fallback behavior must be explicit and visible. Provider connectivity is tested when configured, not during first launch.

LiteLLM reference: https://docs.litellm.ai/docs/

### Workflow orchestration

Keep the existing CS-owned job/lease/checkpoint model initially. It already represents durable work and can be extended to conversation scope. Use deterministic CS workflow steps for research, concept, planning, editing, QC, and delivery, with agent decisions only where language understanding or judgment is needed.

Do not adopt LangGraph by default in this pass. Re-evaluate it if real workflow complexity requires graph branching, durable interrupts, and resumable state that the existing job model cannot safely express. LangGraph is a credible later option, not an additional mandatory runtime dependency.

LangGraph reference: https://docs.langchain.com/oss/python/langgraph/overview

## Cybara decision

Cybara is **not the core agent architecture**. It may remain temporarily as an optional compatibility provider during migration, but:
- No user-facing experience may require Cybara setup before chat.
- CS must own conversation IDs, history, artifacts, tool authorization, and workflow state.
- Cybara-specific MCP registration and agent IDs must be behind an adapter and removable without changing the domain model.
- Do not delete the current Cybara integration until the replacement has passed real provider-backed chat, tool-call, persistence, restart, and failure-recovery acceptance checks.

## Current implementation snapshot

The current rebuild branch contains an initial, working Conversation-first path:
- Android composer can save local messages without provider setup and call the CS-owned provider adapter when configured.
- Provider/model selection is persisted; API keys are encrypted with Android Keystore and stored as ciphertext in app-private preferences.
- The standard-library adapter supports Groq, OpenRouter, Google's OpenAI-compatible endpoint, and Z.AI. It has bounded function tools for public source candidate search (Wikipedia/Crossref) and structured Conversation artifact creation.
- Agent turns create durable Conversation-scoped jobs with lifecycle status, checkpoints, result IDs, and explicit failures.
- Conversation-scoped artifacts support typed deliverables and version history; the launcher displays saved artifacts.
- The Android document picker uploads attachments through the authenticated local Bridge. Files are stored in private Conversation storage with SHA-256 and size validation. Text extraction is limited to TXT/Markdown/CSV/TSV/JSON/XML/HTML/subtitles/RTF/DOCX. PDF and image/audio/video content is not semantically inspected.
- Conversation history supports active search, rename, and archive. Optional Workspace DNA and linked legacy Project context are included in agent prompts when those records are associated.

This is not full acceptance. The current adapter is not PydanticAI. Streaming, UI cancellation/retry/resume, approval flows, background worker recovery, broad CS production tool coverage, full Project-stage migration, attachment reopen/download, PDF extraction, multimodal inspection, and physical-device validation remain outstanding. A provider key and network access are required for AI inference, but not to open the app or store local messages. Do not mark these remaining capabilities complete based on architecture documentation alone.

## Delivery sequence

1. Replace the Android launcher/Home experience with a conversation-first shell and persistent conversation list/composer. Move setup into Settings; preserve access to legacy records.
2. Add conversation/message/attachment persistence and Bridge APIs. Make conversation IDs the scope for new jobs and artifacts; preserve legacy project linkage.
3. Add PydanticAI runtime behind the provider adapter; connect existing CS MCP/domain tools with least-privilege scope and user approval for sensitive actions.
4. Connect actual reference upload/inspection, web research, structured analysis, artifact creation, and resumable workflow jobs to the chat.
5. Replace Project-specific stage screens with artifact/workflow views embedded in the conversation. Keep specialized editors for editing and QC, opened from relevant artifacts.
6. Add provider alternatives and optional routing after one reliable provider-backed end-to-end path exists.
7. Run focused checks while implementing; perform the full acceptance pass only after the rebuild is integrated, then build the APK.

## Acceptance criteria

- Fresh install opens directly into a usable conversation composer.
- User can send a normal-language request without first creating a Workspace or Project.
- Conversation survives app restart and can be resumed.
- User can attach a supported file/reference; the agent acknowledges the actual attachment and uses it in work, not merely its filename.
- Agent can call at least one real CS tool and return the actual result in the conversation.
- A tool failure/provider outage is visible and recoverable; no fake assistant success.
- New jobs and artifacts are linked to a conversation without requiring a Project ID.
- Legacy Project records remain intact and accessible during migration.
- Provider credentials are never exposed in UI logs, model context, or exported artifacts.
- Android UI is usable at 360dp width and the composer remains reachable with the keyboard open.

## Explicit non-goals

- Replacing Cybara with another large all-in-one agent product.
- Running a local LLM on the Android phone.
- Requiring a paid API key or a provider account to open the app.
- Requiring all Workspace metadata before first use.
- Deleting Project data as part of the UI migration.
- Claiming a full agent experience before provider-backed tool execution and persisted conversations work.
