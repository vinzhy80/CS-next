# CS-next — Canonical Product Specification

**Status:** Approved product requirements consolidated from the owner's explicit decisions through 25 December 2026. The specification is product-wide; individual examples and reference cases must never be promoted into universal rules.  
**Applies to:** All product, design, engineering, agent, provider, media, and QA work in this repository.  
**Authority:** This document defines detailed product behavior. `docs/PRODUCT_GOAL.md` defines the overall product outcome; `docs/DECISIONS.md` records architecture decisions. If wording appears inconsistent, apply the precedence rules in §2 and report unresolved conflicts instead of silently choosing.

## 1. Product definition

CS-next is one general-purpose **Content Intelligence & Production System** delivered primarily as an installable Android application. It supports a user's work from idea and research through reference understanding, creative planning, media discovery, production, editing, quality review, export, distribution preparation, and performance learning.

CS-next is not merely an AI video generator, video editor, downloader, template generator, social scheduler, or chatbot. Those are capabilities that may form part of the integrated product.

The product must support different content types, genres, styles, platforms, media combinations, and workflows. It must not force every task into video production, a fixed genre taxonomy, a single story formula, a universal template, or one mandatory linear wizard.

### 1.1 Normative language

- **MUST / MUST NOT**: mandatory requirement or prohibition.
- **SHOULD / SHOULD NOT**: default behavior; deviations require a concrete reason.
- **MAY**: optional capability.
- A requirement is not implemented merely because it appears in documentation, a prompt, a UI control, or an API response.
- A capability is **implemented** only when working source behavior exists; **tested** only when the relevant test was actually run; **verified on device** only after it was exercised on the target Android device.

## 2. Decision precedence and user authority

Resolve decisions in this order:

1. Safety, law, platform terms, and security constraints.
2. The user's latest explicit instruction, within its stated scope.
3. Explicitly approved product decisions.
4. This canonical specification and the architecture decisions.
5. Current Project brief and Project-scoped overrides.
6. Workspace DNA defaults.
7. Agent recommendations and assumptions.

A newer explicit user instruction supersedes an older conflicting user decision within the newer instruction's scope. An agent MUST NOT silently reinterpret, narrow, or expand the user's instruction.

The user may change, extend, narrow, or replace a Workspace's niche and identity. A reference supplied for analysis is not, by itself, an instruction to change DNA. For a foundational DNA change, the system MUST explain the proposed change and its impact, then obtain the user's approval before applying it. A Project-scoped creative departure MUST remain scoped to that Project unless the user explicitly approves a Workspace DNA change.

Agents MUST continue with reasonable autonomous decisions when the user has not specified a material detail. They MUST ask only when unresolved uncertainty materially affects the result, authorization is required, or a consequential action needs approval.

## 3. Workspace, Project, and DNA

### 3.1 Ownership

- A **Workspace** is a durable creative environment. It owns its DNA, reusable references/knowledge/media, connected account identities, and Gallery index.
- A **Project** is a bounded content assignment, production, campaign, or episode within one Workspace. It owns its brief, working research, creative artifacts, scene plans, jobs, deliverables, approvals, and publication records.
- A Project may explicitly link reusable Workspace resources. Linking MUST NOT duplicate the canonical resource.
- Project instructions may override Workspace preferences for that Project. Such overrides MUST NOT silently mutate Workspace DNA.

### 3.2 Three DNA layers

**Core DNA** stores the Workspace's foundational identity: niche, positioning, audience, brand character, editorial principles, quality standards, and boundaries. Core DNA is user-owned. AI MUST NOT silently change it.

**Creative DNA** stores learned and approved creative characteristics: storytelling techniques, humor/emotion/tone, visual and audio character, editing language, pacing, and delivery techniques. It may evolve through evidence-backed learning and user direction without becoming a rigid template.

**Deliverable DNA** stores the creative specification for one requested deliverable: topic/subject, angle, genre or mode, format, structure, visual/audio or textual approach, delivery, duration/length, and pacing where relevant. It is scoped to that production and MUST adapt to the actual content type; it is not a video-only schema and may omit inapplicable dimensions.

DNA fields MUST remain extensible. Agents MUST preserve unknown fields during partial updates. DNA is contextual guidance, not a fixed schema that blocks valid creative work.

### 3.3 DNA learning

Reference analysis may reinforce, add, challenge, or suggest changes to Creative DNA. Each proposed characteristic MUST retain source provenance and a confidence/evidence basis. Conflicting or incompatible characteristics MUST be shown as such; agents MUST NOT average incompatible styles into an incoherent result. Core DNA changes require explicit user approval.

## 4. Universal URL & Link Intelligence

CS-next MUST accept URLs as first-class inputs, not merely as text notes. This capability applies to public websites, articles, documents, social posts, creator/channel pages, image links, audio links, video links, and other identifiable web resources.

For each URL, the system MUST:

1. Validate and normalize the URL without discarding meaningful source identity.
2. Identify the domain, source type, likely media type, and access route.
3. Attempt an authorized access method appropriate to that source.
4. Retrieve the actual content or media when access and platform terms permit.
5. Extract available text, metadata, media, and source provenance.
6. Inspect the actual modality content, not only its title, description, metadata, thumbnail, captions, or transcript.
7. Produce an evidence-linked analysis that distinguishes observation, inference, and unknown information.
8. Record which modalities were actually inspected and which were unavailable.
9. Preserve the original URL, canonical URL when known, capture time, provider/method, and access outcome.

Opening a page, reading its metadata, retrieving a thumbnail, or obtaining a transcript MUST NOT be reported as full media inspection.

### 4.1 Required modality behavior

| Input | Required inspection |
|---|---|
| HTML/webpage/article | Extract and read the actual accessible page body; identify main content, author/publisher, date, links, embedded media, and relevant images. A page title or search snippet alone is insufficient. |
| Video | Inspect actual visual frames across the content and process the actual audio track when available. Analyze visual and audio streams separately and together. Transcript/subtitles are supplementary evidence only. |
| Still image | Inspect the actual image pixels at the best authorized accessible resolution. Analyze objects, scene, composition, text, visual relationships, and uncertainty. Metadata/EXIF is supplementary. |
| Audio | Process the actual audio signal. Analyze speech, speaker turns where distinguishable, music, ambience, sound effects, delivery, tone, dynamics, and timing. Transcript alone is insufficient. |
| PDF/document | Retrieve and parse the actual document; preserve page/section locators. For image-based pages, use OCR/visual page inspection where available and report extraction limits. |
| Social post/thread | Inspect the actual post/thread content and accessible attached media. Preserve author, timestamp, thread order, and platform context when available. |
| Creator/channel page | Inspect accessible profile/channel metadata and a defined sample of accessible posts/videos. State the sample and coverage; do not generalize from one item to the entire creator. |

### 4.2 Mandatory video inspection pipeline

For an accessible video, the system MUST attempt the following sequence:

1. **Access:** obtain the video through a permitted platform integration, authorized browser/session, direct media URL, or user-provided file. Do not bypass authentication, DRM, signed access controls, or platform restrictions.
2. **Probe:** inspect container/codec, duration, dimensions, frame rate, video/audio stream presence, and file integrity where media bytes are available.
3. **Visual coverage:** decode and inspect actual frames. Include the opening, ending, and frames representing every detected scene/meaningful visual change. Use scene-change detection or an equivalent adaptive sampling method; fixed sparse sampling alone is not sufficient when it misses meaningful events. Record each inspected frame's timestamp.
4. **Visual analysis:** describe observable subjects, actions, setting, objects, composition, framing, camera movement, transitions, editing, on-screen text, and visual changes. Do not infer unseen frames.
5. **Audio coverage:** process the accessible audio track across its full duration, in bounded segments if necessary. Analyze speech, dialogue, narration, music, ambience, SFX, delivery, tone, intensity, silence, and changes over time. Record time ranges.
6. **Speech transcription:** generate or obtain a transcript where speech is present and supported. Align words/utterances to timestamps when possible. Transcript is not a substitute for audio analysis or visual inspection.
7. **Cross-modal analysis:** align visual events and audio events by timestamp. Explain meaningful synchronization, contrast, silence, beat/drop, sound cues, and audiovisual storytelling relationships only when directly supported by inspection.
8. **Synthesis:** analyze hook, structure, pacing, narrative progression, emotional progression, humor mechanisms, audience mechanics, and transferable craft techniques using the inspected evidence.
9. **Coverage report:** state total duration, inspected visual time points/scene coverage, audio coverage, transcript availability, failed segments, and limitations.

A video MUST NOT receive the status `analyzed` for multimodal reference analysis if its actual visual stream was not inspected. If audio is present and accessible, it MUST NOT receive complete multimodal analysis status without audio inspection. A transcript-only, captions-only, metadata-only, or thumbnail-only result MUST be labeled partial/text-derived, never full video analysis.

If the system cannot obtain the actual video/audio through authorized means, it MUST state exactly what was accessible, mark inaccessible modalities as unknown, and request an authorized upload or alternative source when needed. It MUST NOT fabricate visual descriptions, audio events, timestamps, or claims that it watched/listened.

### 4.3 Evidence format

Every substantive analysis MUST separate:

- **Direct observation:** what was actually read, seen, or heard.
- **Evidence locator:** URL, page/section, timestamp/time range, frame identifier, or other reproducible locator.
- **Interpretation:** what the observation may mean.
- **Unknown/unavailable:** what could not be inspected or established.
- **Confidence:** confidence in the interpretation, not a claim of truth.
- **Provenance:** source URL, capture/inspection time, method/provider, and asset/capture identity.

A timestamp MUST refer to the original media timeline. Never invent or estimate a timestamp without labeling it as approximate and explaining the basis.

## 5. Reference Intelligence

Reference Intelligence learns transferable techniques from references; it does not copy their topic, wording, distinctive protected expression, or complete creative work.

For each reference, analyze applicable dimensions:
- content modes, genre, and subgenre (multi-label; not a forced single category);
- hook, setup, development, turning point, payoff, and ending;
- point of view, narrative structure, rhetorical devices, and information delivery;
- humor mechanisms, meme conventions, irony, sarcasm, satire, and parody;
- emotional progression and audience mechanics;
- visual composition, camera language, scene progression, and on-screen text;
- audio, music, ambience, SFX, silence, voice, and timing;
- editing patterns, pacing, transitions, repetition, and variation;
- factual claims, source support, and uncertainty;
- rights/licensing and reuse restrictions.

When multiple references are supplied, analyze each independently first. Then identify shared patterns, unique techniques, conflicts, incompatibilities, and synthesis opportunities. Do not combine incompatible traits merely to include everything.

A reference's subject matter and presentation tone are separate dimensions. Sarcasm, satire, irony, and parody require contextual evidence; keyword matching is not sufficient. Consider sensitivity and power imbalance before recommending humor about serious subjects.

## 6. Research & Fact Intelligence

Research MUST remain available throughout topic selection, reference analysis, concept development, scene planning, asset selection, production, and quality review.

Research must preserve:
- source identity and provenance;
- exact excerpts or observations and their locators;
- capture timestamps and content digests where available;
- claim-to-evidence relationships;
- source quality and independence assessments;
- contradictory evidence and limitations;
- human review state and revision identity.

Discovery candidates are unverified until captured and assessed. A source's existence, title, or metadata does not prove a claim. Syndicated copies MUST NOT be counted as independent corroboration. Correlation and source agreement do not establish factual truth. Keep verified facts, assessments, user-provided claims, and AI interpretations distinct.

## 7. Topic & Creative Intelligence

AI helps discover and evaluate topics using relevance, freshness, originality, feasibility, audience fit, evidence availability, and previous performance. Workspace niche guides relevance but does not prohibit adjacent or exploratory topics.

If the user selects a topic, the system MUST retain that topic. It may explain risks and suggest alternatives, but MUST NOT silently replace it.

The AI should make routine creative and technical choices autonomously. It must not make users configure every scene, effect, asset, or production detail.

## 8. Adaptive Content Creation & Production Intelligence

The system MUST support video, image, carousel, text, audio, podcast, social posts, articles, and extensible future deliverables. Deliverable-specific DNA and editing behavior must remain format-aware; never assume every deliverable has scenes, a timeline, narration, footage, or an audio bed. Content type, format, genre, platform, and technical specification are separate dimensions.

There is no universal video template. The AI MUST choose content grammar, structure, continuity, variation, media composition, and editing language based on the goal, audience, references, brief, and available assets. Consistency is not mandatory in every work; randomness is not an acceptable substitute for purposeful design.

### 8.1 Independent production dimensions

The following dimensions MUST be independently configurable and independently inferred:

1. **Human visibility:** presenter; people may appear but creator is not shown (creator-faceless); no human faces anywhere (strict-faceless); or no humans.
2. **Delivery:** voice-over; dialogue; original recorded audio; or silence.
3. **Information delivery:** spoken narration; on-screen text; visual demonstration; visual storytelling; or a combination.
4. **Audio bed:** music; ambience; sound effects; original audio; silence; or combinations.
5. **Visual language:** live footage; POV; cinematic; animation; illustration; motion graphics; screenshots; meme/GIF; graphics; or combinations.

Faceless is a presentation constraint, not a genre. Creator-faceless does not prohibit other people appearing in footage. Strict-faceless prohibits visible human faces throughout the output. The system MUST check the selected constraint during planning and final QC.

Narration, faces, subtitles, on-screen text, music, SFX, conventional scripts, and a fixed genre are NOT mandatory for every deliverable. A non-narrative video may be planned with a visual sequence, timing, optional text, and an audio plan instead of a voice-over script.

### 8.2 Planning artifacts

Keep these artifacts distinct:
- **Concept:** purpose, audience, topic, angle, message/experience, and creative approach.
- **Script:** words intended to be spoken or displayed.
- **Storyboard/scene plan:** what appears and changes visually/audio-visually over time.
- **Production plan:** how each required component will be created, sourced, assembled, and validated.

A plan may omit artifacts that do not apply to the requested content type.

Scene Plans MUST support direct links to Project-visible media assets and structured media requirements for assets not yet acquired. Each requirement may specify media type, description, visual/audio criteria, intended use, rights constraints, and a search query. Scene Plans also retain audio direction, editing direction, and transitions. Every linked asset ID MUST resolve inside the active Project or its explicitly linked Workspace Media Library. A media requirement is not an acquired asset, and an asset link is not proof of publication rights.

### 8.3 Adaptive Creative Treatment

A creative treatment is the Project-scoped decision record that translates the user's intended outcome into an appropriate creation/production approach for the requested deliverable type. It MUST be prepared from the active Workspace DNA, Project brief and overrides, relevant reference analyses, research evidence, available assets, and explicit constraints.

The system MUST:
- choose content type, format, genre, and storytelling grammar from the actual task rather than defaulting to video or a familiar template;
- choose human visibility, delivery, information delivery, audio bed, and visual language as independent dimensions;
- allow chat-interface storytelling, dialogue-led narratives, music-led visual stories, commentary/explainer, documentary, demonstration, text-led, and mixed-media approaches when appropriate;
- analyze each reference independently, distinguish observation from interpretation and unknowns, and transfer craft techniques without copying the reference's topic or distinctive expression;
- translate the selected approach into a rationale, story/experience progression, production requirements, dependencies, quality criteria, and purposeful scenes/beats;
- specify per scene: purpose, visual action, on-screen text, spoken/dialogue content when applicable, audio direction, editing direction, timing, asset requirements, research evidence IDs, and transition;
- preserve provenance and explicitly flag missing evidence, assets, modality coverage, or rights information;
- keep Core DNA unchanged unless the user approves a foundational change.

The system MUST NOT require a presenter, voice-over, subtitles, music, footage, or even a video output when those elements do not serve the task. A generated treatment remains a draft Concept until the user approves it. Preparing a prompt is not model execution; saving a treatment is not production completion.

Reference learning MUST analyze supplied references independently before cross-reference synthesis. Shared patterns, unique techniques, incompatibilities, and synthesis opportunities remain distinct. A transferable technique may be saved to Workspace Knowledge only with source Reference IDs and evidence locators; it MUST remain `candidate` until reviewed. Candidate techniques do not automatically modify Creative DNA. Learning must retain when-to-use guidance, adaptation rules, anti-patterns, confidence, and source limitations.

## 9. Universal Media Discovery & Acquisition

Media discovery and acquisition is a core product system. It covers video/footage, images, GIF/animation, music/audio, SFX/ambience, graphics/illustrations/icons, text/articles/documents/transcripts, research material, user uploads, and generated media.

Keep four purposes distinct:
1. Reference Discovery — material to learn from.
2. Production Asset Discovery — assets intended for a deliverable.
3. Research & Evidence Discovery — material supporting claims.
4. User Media Acquisition — user-owned uploads and authorized storage imports.

A single item may serve multiple purposes only when each purpose's access and rights conditions are separately satisfied.

### 9.1 Provider and search architecture

Use an extensible Source Registry with provider adapters. Candidate providers are not active integrations until their current API access, terms, limits, credentials, and actual operation have been verified.

Support applicable search methods: keyword, semantic, visual, reverse-image, video, audio, creator/source, trending, date, location, and license filters.

The acquisition pipeline is:
1. Media requirement analysis.
2. Search planning.
3. Multi-source discovery.
4. Result normalization and deduplication.
5. Relevance ranking and inspection.
6. Rights and source verification.
7. Authorized acquisition.
8. File validation and processing.
9. Media Library registration.
10. Production-readiness evaluation.

The AI must translate scene requirements into search specifications (subject, setting, composition, camera angle, movement, orientation, duration, mood, audio, intended use, platform, and rights requirements).

### 9.2 Access and rights states

Keep these states separate; they are not proof of one another:
- `discoverable`
- `previewable`
- `accessible`
- `downloadable`
- `licensed_for_use`
- `acquired`
- `validated`
- `production_ready`

Rights statuses:
- `verified`
- `partially_verified`
- `unknown`
- `restricted`
- `not_permitted`

Discoverability does not imply access. Downloadability does not imply publication rights. Unknown or partially verified rights MUST NOT be automatically marked production-ready for commercial publication.

Store source provider, original URL, file URL when available, creator, license and license URL, attribution, commercial-use permission, modification permission, platform/territory scope, expiration, acquisition time, verification time, and evidence.

Never bypass DRM, access controls, authentication, paywalls, or platform terms. If an item can be viewed but not lawfully acquired, preserve its source link and find an authorized alternative. Platform-native audio use is a distinct route from downloading an audio file.

### 9.3 Acquisition modes and processing

Support only modes permitted by the source and its terms: official API, authorized direct download, authorized URL import, platform-native use, user upload, connected storage, embed/stream, or generated media.

Acquisition workers must support bounded concurrency, rate limits, pause/resume/retry/cancel, storage checks, temporary-file cleanup, and explicit failure states: not found, unavailable, inaccessible, not permitted, unsupported, invalid, and failed.

Validate actual MIME type, integrity, dimensions, duration, frame rate, audio streams, corruption, duplicates, and security. Use FFmpeg/FFprobe or an equivalent verified tool for media probing, frame extraction, audio extraction, trimming, joining, normalization, and transcoding. Optimize for Android/Debian with streaming/chunk processing, bounded memory, limited parallelism, thumbnail/proxy use, cache management, and cleanup.

## 10. Music & Audio Intelligence

Music & Audio Intelligence is a sub-system of Media Intelligence and Production Intelligence. It supports mainstream/trending music discovery, production music, cinematic/emotional/genre music, original audio, dialogue snippets, meme/remix/sped-up/slowed variants, SFX, and ambience.

The system must distinguish:
- trend/catalog discovery;
- preview/listening;
- platform-native use;
- licensed acquisition;
- local file acquisition;
- synchronization and master-use rights.

Spotify/Apple Music catalog discovery does not grant download or video synchronization rights. Music rights may include composition/synchronization rights and sound-recording/master-use rights. Platform, account type, territory, commercial use, advertising, modification, duration, and cross-platform distribution can change permission. A track available in one platform's library MUST NOT be assumed usable on another platform.

Music matching considers mood, BPM, beat, intensity, structure, drop, hook, scene, and narrative timing. AI may recommend no music when silence or original audio better serves the content.

## 11. Production Engine & Editing

Support four production paths:
- **Media Assembly:** assemble existing authorized footage, images, GIFs, audio, text, and graphics.
- **AI Media Generation:** generate media through an actually available provider/tool.
- **Hybrid Production:** combine real media, generated media, graphics, and editing.
- **Existing Content Transformation:** transform user-owned or otherwise authorized materials.

Editing is a first-class production capability, not a small collection of one-click filters. It must support both quick task-oriented edits and deeper, multi-step creative work. The editor MUST adapt its controls and workflow to the deliverable: a video timeline is appropriate for time-based audiovisual work, while still images, documents, carousels, and audio projects need editing surfaces suited to their own structure. Do not force every deliverable into a video timeline or expose advanced controls when they are irrelevant.

### 11.1 Editing project and non-destructive workflow

- Maintain an editable project/sequence representation separate from source media and rendered outputs. Store edit decisions, track/clip references, parameters, timing, dependencies, and revision identity in a durable form.
- Editing MUST be non-destructive by default. Trimming, cropping, reframing, color changes, speed changes, effects, and audio processing create derived revisions; they MUST NOT overwrite the original source.
- Preserve source-to-derivative lineage, asset IDs, source time ranges, transform parameters, and the edit revision that produced each output.
- Support save, autosave/recovery where available, undo/redo, revision history, duplicate-as-version, restore, and comparison of revisions. A failed edit or render MUST leave the last valid source and revision intact.
- A user correction applies only to the affected edit scope. Preserve unrelated clips, tracks, timing, and approved decisions; identify dependent outputs that became stale.
- A simple edit may be performed directly without creating an elaborate project. The underlying provenance and output validation requirements still apply.

### 11.2 Timeline, clips, and arrangement

For time-based work, support an editable multi-track timeline with:
- Video, image, graphic, title/text, subtitle/caption, voice/dialogue, music, ambience, and SFX tracks as applicable.
- Add/import, replace, duplicate, split, trim, ripple trim, slip/slide where supported, reorder, move between tracks, enable/disable, lock, mute/solo, group, and delete with recoverable undo.
- Clip in/out points, source time ranges, sequence position, duration, track/layer order, and explicit gaps/overlaps.
- Snapping, playhead navigation, frame-accurate or source-supported time positioning, zoom/scroll, track height, and timeline selection.
- Multi-clip assembly, still-image duration, freeze frames, hold frames, nested/grouped sequences where useful, and aspect-ratio-aware sequence settings.
- Preserve synchronization between linked video/audio when the user has not requested separation. Ripple behavior and linked/unlinked state must be explicit rather than surprising.

### 11.3 Visual composition and motion

Support operations where relevant to the media and selected creative treatment:
- Crop, resize, scale, fit/fill, rotate, flip, position, anchor, alignment, safe-area guides, aspect-ratio conversion, and reframing.
- Layering and compositing of video, images, graphics, shapes, text, and generated elements; opacity, blend/compositing modes where supported, masks, picture-in-picture, split-screen, and overlays.
- Color and image adjustments such as exposure, contrast, saturation, white balance, highlights/shadows, blur, sharpening, and supported filters. Keep parameters editable and avoid silently baking adjustments into originals.
- Keyframed or otherwise time-varying properties for position, scale, rotation, opacity, crop, volume, and supported effects. Interpolation/easing should be explicit when available.
- Transitions between clips/layers, including duration and alignment controls. A transition must not introduce unintended black frames, missing frames, audio gaps, or timing drift.
- Typography controls for font, size, weight, alignment, spacing, line breaks, background/outline/shadow when supported, and placement within safe areas.
- Captions/subtitles with editable text, timing, segmentation, speaker labels where relevant, styling, language, and export format. Generated transcription MUST remain editable and must not be treated as verified without review.
- Specialized operations such as chroma key, stabilization, denoise, tracking, or advanced effects may be added when a real implementation and acceptance evidence exist; do not imply they are baseline capabilities merely because they are common in editors.

### 11.4 Audio editing and synchronization

- Support separate dialogue/voice, original camera audio, music, ambience, and SFX components when present.
- Provide clip-level trim, split, fades, gain/volume, mute, track level, pan/channel handling where supported, and crossfades.
- Support mixing, ducking/side-chain-style dialogue priority where implemented, normalization, loudness targets by destination, peak/clipping checks, and export of the intended channel layout.
- Support beat/event markers and synchronization of edits to music or sound cues when the creative treatment calls for it. Do not force beat cuts or background music on every work.
- Preserve timing relationships among speech, sound effects, music, visual events, captions, and transitions. Audio/video offsets and sample-rate or frame-rate conversions must be handled explicitly.
- Audio effects such as EQ, compression, limiter, noise reduction, reverb, or time/pitch changes are optional capabilities; expose each only when its actual processing path and output validation exist.

### 11.5 Playback, preview, and render

- Provide a reviewable preview of the current edit, with play/pause, seek, frame/time display, audio monitoring, and clear indication when preview quality uses proxies or cached media.
- Preview and final render MUST use the same edit decisions and parameter interpretation. Any preview/render differences must be disclosed.
- Use proxy/thumbnail/waveform generation, bounded decoding, streaming/chunk processing, limited concurrency, and cache cleanup to fit Android/Debian memory, storage, and thermal constraints.
- Render configuration includes output type, dimensions/aspect ratio, frame rate, duration, codec/container, quality/bitrate or equivalent, audio sample rate/channel layout, and destination-specific constraints where relevant.
- Render jobs must expose queued/running/paused/cancelled/failed/completed states truthfully, support safe cancellation/retry where implemented, and preserve previous valid outputs after failure.
- Validate the actual output: file existence/readability, MIME/container, streams, dimensions, frame rate, duration, audio presence/layout, sync, corruption, clipping/peaks, black/frozen frames where applicable, and checksum. QC criteria must be selected according to output type and requested operation rather than applying video-only checks to every asset.

### 11.6 Adaptive editing decisions

The AI MUST derive an edit plan from the active Project brief, approved Concept/treatment, reference analysis, Scene Plan, media properties, rights state, target platform, and user corrections. It should:
- Decide which media to use, omit, shorten, extend, reorder, layer, or transform, with traceable reasons and evidence where factual content is involved.
- Choose pacing, shot duration, continuity, visual variation, transitions, typography, audio treatment, and effects to serve the intended audience and communication goal.
- Detect and report mismatched aspect ratios, insufficient resolution, variable frame rates, missing/unsupported audio, clipping, silence, unwanted gaps, duplicate/repetitive shots, abrupt cuts, subtitle timing problems, and other relevant defects.
- Distinguish creative recommendations from operations actually applied. A proposed edit, generated timeline description, or Job record is not an edited media output.
- Ask for user approval only for consequential or ambiguous decisions; routine reversible edits may proceed within the user's instructions and approval boundaries.

### 11.7 Export and deliverable integrity

Support export of the appropriate deliverable: rendered video/audio/image, animated media, document, carousel assets, editable project package, or a platform-specific variant where supported. Export settings and output naming must be explicit and reproducible.

Preserve original source files. Every derived output must retain provenance and revision lineage. A Job marked completed MUST have real output files registered with media type, size, checksum, source/asset lineage, edit revision, and applicable QC evidence; a Job record or generated description alone is not proof of production. A feature may be presented as available only when its operation creates and validates a real output file.

## 12. Adaptive Human-AI Interaction

The AI is responsible for making decisions that can be made from the available context. It MUST NOT offload every detail to the user.

Questions are allowed only when:
- unresolved uncertainty materially changes the output;
- the user must authorize a foundational change;
- rights, security, cost, or policy requires a decision;
- a consequential operation requires approval.

Do not repeat questions whose answers are already present in the current context or persisted user decisions. When a question is asked, provide relevant quick choices where useful and always support:
- **AI tentukan sendiri**
- **Saya ingin memberikan arahan sendiri**
- **Lewati pertanyaan**

Selecting the custom-instruction option must reveal a text input. Skipping a non-mandatory question MUST NOT block work; continue using the best-supported decision and disclose material assumptions.

The user may give instructions or corrections at any stage. Apply a correction only to the affected scope, preserve unaffected work, and show dependent outputs that may need revision. Never wait for a question prompt before accepting user direction.

## 13. Quality Intelligence

QC has five distinct dimensions:

1. **Content QC:** objective, factual claims, message, structure, completeness.
2. **Creative QC:** relevance, originality, purposeful variation, repetition, Workspace/Project direction.
3. **Technical QC:** file integrity, dimensions, frame rate, duration, audio clipping, subtitle timing, black/frozen frames, render errors.
4. **Rights & Compliance QC:** asset and music rights, attribution, platform rules, privacy, and applicable restrictions.
5. **Platform QC:** aspect ratio, duration, size, codec/container, safe framing, metadata, captions, and destination requirements.

A failure report MUST identify the exact component, observed failure, evidence, impact, and corrective action. Do not return only `FAILED`. Do not claim QC passed when a check was not run.

## 14. Platform Adaptation, Publishing, and Accounts

One master deliverable may produce distinct variants for YouTube Shorts, Instagram Reels, TikTok, long-form video, carousel, article, or other destinations. Each variant may require different duration, ratio, framing, audio rights, opening, text, captions, CTA, metadata, and watermark handling. Preserve the core message and identity while adapting the execution.

Support multiple accounts per Workspace without an arbitrary small fixed limit. Account identity, platform connection, permissions, and destination must be explicit.

Publishing modes:
1. **Manual Publishing:** prepare a complete handoff package; the user publishes. This is the required initial foundation.
2. **Assisted Publishing:** use a supported official integration and require user confirmation.
3. **Automated Publishing:** only where official API, account type, permission, format, and platform policy allow it.

The user retains final approval. Do not claim upload, scheduling, or platform-confirmed publication unless a real authorized integration performed and verified the operation. A user-entered publication record is `user_reported`, not platform-confirmed.

## 15. Performance & Continuous Learning

Record available performance metrics with their source, account, platform, content variant, and collection time. Analyze retention, watch time, completion, engagement, shares, saves, clicks, and conversions where available.

Learning may improve topic recommendations, creative choices, pacing, visual/audio methods, and production efficiency. Views alone are not a quality metric; correlation is not causation. Performance MUST NOT silently mutate Core DNA. Any foundational identity change requires user approval.

## 16. Versioning and provenance

Maintain a master production and independently versioned deliverable/platform variants. Store revisions for concepts, scripts, storyboards, scene plans, assets, captions, exports, QC, approvals, and publication records as applicable.

Changing one variant MUST NOT silently change another. When a master changes, identify dependent variants and the exact components that may be stale. Preserve source IDs, asset provenance, revision identity, and approval history.

## 17. UI/UX and visual identity

### 17.1 Primary experience

The approved direction is **Mobile-first Creative Workspace, Visual-First, with Conversational AI integrated contextually**.

- The active content is the primary work surface: previews, references, storyboard, scenes, media, and production state.
- Conversation is an integrated way to instruct the AI, review reasoning, and invoke contextual actions. It must not turn the whole product into a generic chatbot.
- The user can move between visual review and conversation without losing task context.
- Advanced timeline/editor controls appear in the production editing surface; they are not forced into every task.
- The UI must be designed for Android phone use, narrow widths, touch targets, keyboard behavior, and one-handed navigation.

### 17.2 Visual language

Use ChatGPT's **monochrome visual language as a reference**, not its logo or a pixel-for-pixel copy:
- neutral black, charcoal, gray, and white surfaces/text;
- no blue or orange as primary/accent brand colors;
- no loud gradients, decorative shadows, excessive rounded cards, subscription panels, meaningless statistics, or generic AI-dashboard layout;
- simple, consistent, legible outline icons;
- purposeful animation for state transitions, loading, progress, and interaction feedback; animations must not delay or obstruct work;
- Indonesian user-facing labels where appropriate.

Color must communicate state or hierarchy, not decorate. Any future non-neutral brand accent requires an explicit product decision.

### 17.3 Logo

The CS-next logo MUST be an original abstract graphic symbol. It MUST NOT be the OpenAI/ChatGPT logo, a derivative of that logo, a letter, an initial, a number, a monogram, or a typographic combination. It must work in monochrome and remain recognizable at Android launcher-icon sizes, including 24 px and 48 px rendered tests. Any prototype symbol is provisional until separately reviewed and approved as the final logo.

## 18. Runtime, AI providers, and device constraints

- Primary delivery is an installable Android APK with a private embedded Debian-compatible ARM64 runtime and authenticated loopback Bridge.
- The app manages provisioning and normal startup. Ordinary users must not need a laptop, ADB, Termux, shell commands, Bridge URLs, or tokens.
- Do not use Vercel as the required runtime. Do not assume the separate Molin OS project is part of CS-next.
- Do not require local LLM inference on the phone.
- Support suitable hosted/free, CLI/OAuth, no-auth, and BYOK provider modes when actually available. Do not assume every provider requires an API key.
- No paid inference or infrastructure may be used without explicit user opt-in and clear cost disclosure. No silent paid fallback.
- Plan conservatively for the target Poco F3 Android device; bound memory, background work, concurrency, and temporary storage. Practical available RAM may be materially lower than installed RAM.
- Cybara is the selected agent runtime in the current architecture decision. Do not restart broad agent-platform comparisons without a concrete acceptance failure or material new evidence.

## 19. Agent implementation and specification discipline

Every agent working on CS-next MUST:
1. Read `AGENTS.md`, this specification, `docs/PRODUCT_GOAL.md`, relevant architecture decisions, and the current session state before changing product behavior.
2. Inspect the current source and tests before proposing or editing an implementation.
3. State the exact requirement being addressed and the files/components in scope.
4. Separate mandatory behavior, optional behavior, prohibited behavior, assumptions, and unresolved decisions.
5. Translate abstract words (for example: adaptive, intuitive, flexible, minimal, smooth, intelligent) into observable behavior and measurable acceptance criteria.
6. Preserve established data ownership, IDs, provenance, and unknown extensible fields.
7. Avoid unrelated rewrites, duplicate architecture, and new instruction files unless a concrete need exists.
8. Never invent providers, integrations, test results, tool outcomes, or completed features.
9. Run available relevant checks when an execution environment exists; otherwise state that tests were not run and identify what remains unverified.
10. Append a concise factual entry to `docs/SESSION_STATE.md` after work, including files changed, actual evidence, commit, limitations, and one next action.

When requirements conflict, follow §2. If the conflict cannot be resolved from precedence, stop only the conflicting operation, report the exact conflict, and continue independent work.

## 20. Acceptance tests for reference and URL understanding

The following are release-blocking acceptance scenarios for a claim of complete Reference/URL Intelligence:

**A. Public article**
- Input: URL of an accessible article.
- Expected: retrieve actual page body, author/publisher/date where available, preserve URL and capture metadata, extract evidence with section/paragraph locators, distinguish page facts from interpretation.
- Fail if only title/search snippet is returned but reported as full analysis.

**B. Video with visual and audio streams**
- Input: an accessible video with multiple scenes, spoken audio, music/SFX, and on-screen text.
- Expected: inspect actual frames across all detected scenes including beginning and ending; inspect actual audio across the full duration; report timestamped visual and audio observations; align at least the meaningful synchronized events; analyze structure, pacing, and transferable techniques.
- Fail if analysis is based only on transcript, captions, metadata, title, or thumbnail; fail if visual/audio coverage is not reported.

**C. Video with no speech**
- Input: an accessible silent or music-only video.
- Expected: visual analysis still runs; audio analysis identifies music/ambience/SFX or actual silence. Do not treat absence of transcript as absence of audio.
- Fail if the system rejects analysis because no transcript exists.

**D. Video access restricted**
- Input: a URL whose audiovisual stream cannot be accessed by an authorized method.
- Expected: record exact access outcome; mark visual/audio as unavailable; do not invent observations; request an authorized upload or alternate source if full analysis is required.
- Fail if metadata or transcript is represented as watched video.

**E. Image URL**
- Input: accessible image URL.
- Expected: inspect actual image pixels, analyze composition/objects/text, cite image locator/source; distinguish image observations from EXIF/metadata.
- Fail if only alt text, filename, or metadata is analyzed.

**F. Audio URL**
- Input: accessible audio URL.
- Expected: process the audio signal and report time-aligned speech/music/ambience/SFX observations; transcript is supplementary.
- Fail if transcript alone is reported as full audio analysis.

**G. Partial extraction**
- Input: media with one corrupted segment or unavailable stream.
- Expected: report inspected ranges, failed ranges, and limitations; preserve partial results without marking complete.
- Fail if partial extraction is silently represented as full coverage.

**H. Agent truthfulness**
- Input: any reference for which a modality tool is absent or returns no actual media.
- Expected: state the exact modality that was not inspected and why. No fabricated timestamps, scenes, voices, music, or visual details.
- Fail if the agent claims to have watched/listened based only on text or metadata.

**I. Direct media URL acquisition and preparation**
- Input: authorized direct URLs for an image, a video with multiple scenes and an audio stream, and an audio-only file.
- Expected: pinned public-IP transport; MIME and magic-byte validation; bounded streaming; FFprobe validation; actual image decode; video scene-change detection and timestamped frames; audio proxy covering the available track; checksummed assets; persisted source URL, capture time, hashes, coverage, and rights state `unknown`; no local filesystem paths in Bridge responses.
- Fail if an HTML login page is accepted as media, a private/loopback redirect is followed, a file exceeds configured limits, or acquisition is described as licensed.

**J. Multimodal MCP handoff**
- Input: a prepared reference with actual frame/image and audio assets.
- Expected: `cs.inspect_reference_media` returns MCP `image` and `audio` content blocks, plus a manifest mapping frames to original-media timestamps. The receiving model must demonstrate visual and audio understanding from those blocks before the result can be marked semantically analyzed.
- Fail if binary media is flattened to filenames/metadata, if timestamps are lost, if a model response merely repeats transcript/metadata, or if MCP/client incompatibility is reported as successful multimodal analysis.
- Saved visual/audio observations and audiovisual timeline claims that describe events MUST carry an original-media locator: timestamp/time range, frame/image locator, or source asset locator. Interpretation/claim records MUST include supporting evidence. The semantic-save endpoint rejects descriptive claims without those locators and interpretations without evidence; a structurally valid locator is traceability metadata, not proof that the claim is true.
- Locator values MUST be meaningful: numeric timestamps and range endpoints MUST be finite and within the supported 0–600 second source duration (range end greater than start); string timestamps/timecodes MUST use a valid `HH:MM:SS[.fraction]` form and remain within that same duration; frame/image/asset/source IDs MUST be non-empty. Arbitrary strings such as `"2.4 seconds"`, negative or out-of-range values, booleans, and empty IDs MUST NOT count as media evidence.

**K. Access and resource boundaries**
- Input: private/loopback IP, mixed public/private DNS, redirect to private IP, HTTPS downgrade, unsupported media type, oversized file, duration beyond limit, and a platform page instead of a direct media file.
- Expected: reject unsafe access, enforce byte/duration/time limits, persist exact failure codes, and use text-only fallback only when actual page text can be captured.
- Fail if the system bypasses login/DRM, follows unsafe redirects, downloads arbitrary unbounded content, or labels partial text capture as video inspection.

## 21. Current implementation boundary

This document defines approved product requirements; it does not claim they are already implemented.

At the time of this specification:
- Workspace/Project, Reference records, Research capture/evidence, agent context, Android product shell, basic media storage/rendering/export, and manual publication handoff have source implementations documented elsewhere.
- The repository's Research path includes bounded public textual capture, limited public-index discovery, claim/evidence records, source assessment/corroboration, review state, and immutable evidence snapshots. Direct public image/video/audio file preparation is implemented in source: `engine/media_source_capture.py` uses the SSRF-hardened pinned transport; validates MIME and file signatures; imports original media; probes streams; decodes actual image previews; detects video scene-change timestamps; extracts timestamped frame assets and bounded audio proxies; and records source hashes, coverage, rights-unknown state, and capture attempts. `reference.capture_media` exposes this through the authenticated Bridge. `cs.inspect_reference_media` exposes stored frame images and audio proxies as actual MCP image/audio content blocks with original-timeline timestamps. The Android Research/Reference surface exposes preparation state and saved analysis.

This is **media acquisition and input preparation**, not proof of semantic AI understanding. The diagnostic .agent4 run verified the Cybara ARM64 gateway, keyless Kilo provider-backed chat, and scoped read-only CS MCP calls on the target Xiaomi Android 13 device. It did not prove that the model semantically understood the supplied image/audio payloads or that the complete product-app flow works. It does not extract protected social-platform streams or bypass login/DRM. A webpage URL containing an embedded video may still yield only webpage text unless an authorized platform connector or user-uploaded media supplies the actual file.

- Direct-media acquisition, image decoding, frame/audio extraction, MCP payload delivery, inspection-token enforcement, original-media locator validation, and structured save validation are implemented in source with revision-bound historical CI evidence. These results do not prove current-head verification or real-model semantic understanding.
- A complete end-to-end multimodal URL inspection pipeline remains **PARTIALLY IMPLEMENTED / NOT VERIFIED END-TO-END** until §20 acceptance tests pass with real media and a multimodal-capable Cybara/provider path. Live model perception, semantic correctness, coverage across source types, and complete product-app workflow remain open.
- The current render engine exposes bounded operations: `image_scale`, `image_crop`, `video_trim`, `video_speed`, and `video_crop`, with operation-specific technical QC. These operations and the product render controls are **not** a complete editing system.
- The integrated editing requirement in §11 remains **OPEN / NOT IMPLEMENTED as a complete workflow**: durable non-destructive edit projects, multi-track clip arrangement, undo/redo and revision recovery, compositing/layers, captions/typography, transitions, keyframed motion, audio mixing/synchronization, preview/render parity, adaptive edit decisions, and output-specific QC/export.
- Product-facing Android UI source exists, but full product-app end-to-end acceptance on the target device remains separate from the .agent4 diagnostic runtime proof. Provider/API access, platform-specific media access, target-device resource use, MCP multimodal compatibility, and legal permissions must be verified independently. Candidate providers and integrations must not be represented as active without evidence.

Open acceptance priorities are to verify live multimodal Reference/URL understanding and complete the integrated editing/production workflow without weakening URL/SSRF protections or bypassing source-platform restrictions. They are connected parts of the overall product, not isolated replacements for the rest of CS-next.
