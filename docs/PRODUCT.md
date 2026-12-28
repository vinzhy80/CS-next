# CS-next product definition

## 1. Product promise

CS-next is one general-purpose Content Intelligence and Production Studio, delivered primarily as an installable Android application. It helps a person create better content from an idea, a brief, or a reference through research, creative development, production, editing, quality review, and delivery.

The product should feel like a creative workspace, not a developer console. AI agents, model providers, runtime services, MCP, and the Debian environment are internal capabilities. Ordinary users should not need to understand or operate them.

## 2. Product principles

1. **First value before configuration.** A new user can start a content task before configuring an AI provider or completing optional setup.
2. **Outcome before workflow.** Understand what the user wants to make and choose the smallest useful workflow.
3. **Flexible creativity.** Support different genres, tones, styles, platforms, media combinations, and deliverable types without forcing one formula.
4. **Research with provenance.** Factual and reference-derived decisions remain traceable to accessible sources and their inspection limits.
5. **User-owned context.** Workspace DNA and approved knowledge belong to the user. Learning creates reviewable suggestions, not silent rewrites.
6. **Progressive complexity.** Show essential choices first. Reveal advanced controls when needed, not all at once.
7. **Honest capability.** Clearly distinguish supported, unavailable, partial, and unverified behavior.
8. **User approval.** The user retains control over consequential changes, final exports, and publishing.
9. **Cost transparency.** Never silently incur paid provider or infrastructure costs.

## 3. Workspace and Project

### Workspace

A Workspace is a durable creative environment. It owns:
- Core DNA: identity, positioning, audience, purpose, voice, editorial principles, standards, boundaries, and exclusions.
- Creative DNA: approved creative characteristics such as storytelling, humor, emotional range, visual language, audio character, pacing, and editing approach.
- Reusable references, knowledge, and media resources.
- Connected publishing/account identities and their permissions.
- A Gallery/index of outputs and reusable materials.

DNA is flexible, extensible context. It must not become a rigid form or block a valid task. Unknown fields must survive partial updates. Core DNA changes require explicit user approval.

### Project

A Project is one bounded content assignment, production, campaign, episode, or deliverable set inside a Workspace. It owns:
- The user's brief, objective, audience/context, constraints, and Project-specific overrides.
- Working research, captured sources, evidence, and claims.
- Concepts, treatments, scripts where relevant, plans, and production artifacts.
- Jobs, editing revisions, deliverables, quality results, approvals, and publication handoff.

Project instructions may override Workspace preferences for that Project only. They must not silently change Workspace DNA. A Project can link Workspace resources without duplicating their canonical records.

## 4. Supported creative outcomes

The system must support at least these deliverable families, with extensible schemas:
- Video and short/long audiovisual content.
- Audio, voice, podcast, and sound-led content.
- Still images, graphics, thumbnails, and visual assets.
- Animation and motion graphics.
- Carousels and multi-panel social content.
- Articles, documents, reports, and long-form writing.
- Social posts, captions, campaign copy, and platform-specific text.
- Mixed and custom deliverables.

These are not mandatory menu categories or a closed taxonomy. The user's goal and actual requirements determine the output model. A non-video task must not be forced into scenes or a video timeline.

## 5. Core capability domains

- Workspace and Project lifecycle, isolation, persistence, revisions, recovery, and approvals.
- Brief understanding, idea development, creative direction, and adaptive workflow planning.
- URL/reference intelligence for accessible pages, documents, creators, posts, images, audio, and video.
- Research discovery, source capture, claim verification, evidence quality, provenance, and uncertainty.
- Transferable creative-pattern analysis: hook, setup/payoff, narrative, pacing, visual grammar, editing, rhetoric, humor, emotion, and delivery, without copying a reference's subject.
- Media discovery, import, rights/attribution review, provenance, and attachment to relevant creative artifacts.
- Production and non-destructive editing appropriate to the deliverable.
- Quality review, export, archive integrity, share/open, and manual publishing handoff.
- Multiple connected accounts per Workspace, performance snapshots, comparable trends, and evidence-ranked recommendations when supported data exists.
- Provider/runtime configuration and capability reporting, kept out of the primary creative journey.

A UI control, prompt, schema, endpoint, or mocked response is not proof that a capability works. See [Acceptance](ACCEPTANCE.md).

## 6. Reference and evidence integrity

For each source, preserve the original URL or identifier, canonical URL when known, source identity, capture time, access method/outcome, available modalities, and provenance.

Inspect actual accessible content. A title, search snippet, thumbnail, transcript, or metadata does not prove full audiovisual inspection. For video, image, and audio, record what was actually processed and what was unavailable. Claims must link to supporting or contradicting evidence with locators when available. Separate observation, inference, hypothesis, and unknown information.

Respect copyright, licenses, platform terms, access restrictions, and privacy. Do not bypass login, DRM, paywalls, or other access controls.

## 7. Accounts and distribution

Support multiple account identities without arbitrary small product limits. Manual publishing handoff is the baseline: prepare approved output, metadata, and platform variants, then let the user publish. Automated publishing and analytics require an explicitly approved, authorized, supported integration. Never imply an upload or schedule occurred when only a handoff was prepared.

## 8. Product boundaries

- Android APK is the primary delivery target.
- No mandatory on-device LLM inference.
- Prefer reliable free/keyless capabilities where available, then optional BYOK or other explicitly configured access.
- No silent paid inference, subscriptions, or infrastructure.
- Provider, agent, and runtime technologies remain replaceable.
- Technical diagnostics must be separate from the normal product experience.
- Preserve sound backend capabilities; replace outdated or obstructive UI foundations without treating old screens as sacred.
