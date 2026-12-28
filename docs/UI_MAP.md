# CS-next — UI/UX Reference Map

**Status:** Binding design and implementation map for the Android product UI.
**Applies to:** Product screens, navigation, interaction, visual styling, UX copy, and UI acceptance.
**Primary target:** Android phone, narrow viewport first. This document maps the references to CS-next; it is not permission to copy another product's identity or replace Content Studio capabilities.

## 1. Reference set and what to learn

### A. OpenCode Android Next / OpenCode Mobile Next

Reference project: https://github.com/Eslamasabry/opencode-mobile-next

Study the actual Android interaction patterns and current screenshots in that project, not only its marketing description. Its product model is different from CS-next: it is an agent-running and agent-steering client. CS-next must not inherit coding-agent concepts, terminal-first workflows, server setup screens, or its product identity.

Transferable UX principles:
- **Home as an activity surface.** Show what is happening, what needs attention, and where the user can resume. Avoid a static welcome page or dashboard full of decorative metrics.
- **Conversation as a working surface.** Chat is where a user gives direction, sees the agent's work, reviews questions, and continues a task. Keep the composer reachable and the conversation readable.
- **Progress is legible.** Expose meaningful stages, current action, completion, waiting, and failure. Keep tool/work steps visible without turning every internal log into the main interface.
- **Approvals are close to the work.** Put review/approval actions in the relevant activity or result context. Do not make users hunt through technical settings.
- **Controls are contextual.** Show actions when they apply to the current Workspace, Project, reference, asset, or output. Avoid a screen permanently crowded with every possible control.
- **Persistent work context.** Reopening a session should return the user to the work and its useful state. Navigation must not silently discard the active Workspace/Project.
- **Mobile-native behavior.** Respect system back, keyboard/IME, safe areas, scrolling, touch targets, font scaling, and short-screen constraints.
- **Consistent component language.** Reuse type, spacing, surface, border, control, status, and motion rules. Do not make each activity look like a separate app.

The upstream OpenCode Android project documents a native Android UI, restrained flat surfaces, hairline borders, compact shapes, and minimal motion. Treat those as interaction and craft references, not a rigid visual skin. CS-next may use its own distinct visual character.

### B. Google Stitch reference supplied for Content Studio

Reference context: the user's Google Stitch design for Content Studio (24 December 2026). The original shared design is the primary visual evidence; do not replace it with generic Stitch examples or assume a public article reproduces the user's exact screens.

Preserve the explicit Content Studio structure and information:
- The flow from **Reference → Studio** remains clear and direct.
- Show the active **Workspace**, **Project**, and **Reference ID** wherever reference analysis is being worked on.
- Distinguish **media preparation** from **AI analysis completion**. A prepared video is not an analyzed video.
- Show the number of visual frames actually extracted/available.
- Show audio extraction status separately; never imply audio was analyzed just because a file exists.
- Make the relationship between source/reference, analysis, and Studio work visible.
- Keep all user-facing copy in Indonesian.

Use the Stitch work as the product-specific guide for how Content Studio information is composed and prioritized. Do not mechanically reproduce every card or assume a static generated mockup is production behavior.

## 2. Product identity and experience

CS-next is a general-purpose Content Studio, not an AI coding client, generic chatbot, or technical runtime console.

The app should feel like one continuous creative workspace:
1. Home helps the user resume work and see activity.
2. Explore helps the user find or switch Workspace and Project, and reach Workspace DNA and reusable resources.
3. A Project is the working context for research, concepts, production, editing, review, and delivery.
4. Copilot opens the contextual AI working conversation for the active Project.
5. Inbox consolidates activity, jobs, approvals, questions, and failures that need attention.

The four primary destinations remain **Home, Inbox, Explore, Copilot**. Do not add permanent top-level tabs for every product capability. Research, Reference, Studio, Library, editing, QC, exports, and publishing are contextual destinations or sections within the active Workspace/Project.

The product is goal-directed and adaptive, not a rigid wizard. Users may enter at a relevant stage, skip irrelevant stages, repeat research, branch to editing, or return to previous work.

## 3. Navigation and screen map

    App launch
      ├─ Runtime preparing / reconnecting / failed (only when relevant)
      └─ Home
          ├─ Resume active Project ───────────────> Project workspace
          ├─ Recent activity / needs attention ──> Inbox item or relevant work
          └─ Start from an idea ─────────────────> Create/select Workspace + Project

    Bottom navigation
      ├─ Home
      │   ├─ Current Workspace + active Project
      │   ├─ Resume work / next useful action
      │   └─ Recent outputs and activity
      ├─ Inbox
      │   ├─ Jobs and progress
      │   ├─ Questions / approvals
      │   ├─ Failures and retry actions
      │   └─ Open the exact related Project/work item
      ├─ Explore
      │   ├─ Workspace list / switcher
      │   ├─ Workspace overview and DNA
      │   ├─ Project list / create Project
      │   ├─ Workspace references, knowledge, accounts, media
      │   └─ Project resources and Gallery
      └─ Copilot
          └─ Contextual Studio conversation for active Workspace + Project
              ├─ Prompt/composer and attachments
              ├─ Streaming response and work steps
              ├─ Questions and approvals
              ├─ Research/source citations
              └─ Generated plans, artifacts, and actions

Project workspace is a contextual hub, not a fifth permanent tab. It should expose a concise Project identity/header and task-relevant destinations:
- **Ringkasan:** brief, current state, next action, outputs.
- **Referensi & Riset:** source capture, media preparation, visual/audio analysis, evidence and claim verification.
- **Studio:** concept, planning, scripts/storyboards where applicable, production instructions, and agent collaboration.
- **Media & Library:** imported assets, reusable Workspace resources, generated assets, and Gallery.
- **Editing & QC:** actual timeline/render operations and quality review when relevant.
- **Hasil & Distribusi:** review, approval, export package, platform variants, and publishing handoff.

These are not mandatory sequential steps. Surface only sections/actions relevant to the Project's requested deliverable and current state.

## 4. Screen contracts

### Home — activity first

Purpose: orient the user and resume useful work in one or two taps.

Required hierarchy:
1. Compact identity/context header; active Workspace and Project must remain apparent.
2. One primary action based on actual state: continue current Project, review pending item, or start a new Project.
3. A short activity/resume list from real persisted data.
4. Secondary access to recent outputs and Workspace switching.

Do not lead with fake analytics, arbitrary percentages, empty KPI cards, a large generic greeting, or a static grid of feature shortcuts. Empty state should explain the next useful action without making the user fill a long setup form.

### Inbox — work queue, not decorative notifications

Purpose: show what changed and what requires attention.

Each row should carry the actual item identity, Workspace/Project context, concise state, and relevant timestamp or progress when available. Separate running, waiting-for-user, completed, and failed states. Provide direct actions such as open, approve/reject, answer, retry, or inspect result only when the underlying operation supports them. Empty state should be factual.

### Explore — discover and switch context

Purpose: browse durable creative environments and their contents.

Workspace list rows should show name and meaningful identity/description, with a clear active state. Workspace detail exposes DNA and reusable references/knowledge/media/accounts without turning DNA into a mandatory rigid form. Project list rows show title, concise brief/state, and recent activity. Creating a Workspace or Project should be an inline/lightweight flow with only necessary fields.

### Copilot — contextual AI work

Purpose: let the user direct work and understand what the agent is doing.

The conversation must be bound to the active Workspace and Project. Show this context in a compact header, not a repeated form. The transcript should distinguish user instructions, assistant response, work/progress steps, tool outcomes, citations, generated artifacts, questions, and approval requests. The composer remains accessible above the keyboard and supports relevant attachments. Stop/retry and error recovery must be explicit. Never display fabricated progress or claim an action succeeded without its actual result.

### Reference → Studio

Purpose: turn a supplied source into traceable, useful creative intelligence and then into new work.

Reference identity block:
- Workspace name/ID
- Project name/ID
- Reference title/source
- Reference ID

Media and analysis state must be separate:
- Not captured / capture in progress / media prepared / capture failed
- Video frame count and frame extraction status
- Audio track availability and extraction status
- AI visual analysis status
- AI audio analysis status
- Text/transcript analysis status where applicable
- Overall analysis readiness/completion

Show evidence and limitations. A transcript-only analysis must not be presented as visual understanding. Prepared media must not be labelled “analysis complete.” From a useful reference analysis, provide a clear action to continue into Studio while retaining source linkage and research provenance.

### Studio — creative workbench

Purpose: combine chat, structured artifacts, and task actions without turning the screen into a long technical form.

Keep the active Project visible. Present the most relevant artifact or current work first; keep secondary configuration collapsed or contextual. Let the user move between brief, research, concept, plan, production, and review without losing context. AI output should be actionable and editable, not a wall of unstructured text. Preserve the distinction between draft, saved, generated, rendered, QC-checked, approved, and exported.

### Library / Media / Editing

Purpose: find and operate on real assets and outputs.

Use clear asset rows/thumbnails with type, title, source, ownership/scope, and state. Editing controls belong with the selected asset/timeline/track/clip. Avoid exposing every advanced parameter at once; reveal parameters after a relevant operation is selected. Show render progress and actual output state. Gallery is an index, not proof that a file was rendered or verified.

## 5. Visual language

The exact colors and typography should be derived from the user's supplied Stitch screens where those screens are available in the repository or current working context. Until tokens are captured, use this interim direction:

- Quiet, neutral, dark-first surfaces; no orange by default.
- Strong readable text hierarchy and deliberate whitespace; avoid both cramped forms and oversized empty cards.
- Flat or lightly differentiated surfaces with subtle separators; do not stack cards inside cards.
- Compact headers, clear section labels, restrained metadata, and one visually dominant action per screen.
- Use typography, alignment, spacing, and grouping to create character; do not rely on gradients, decorative icon colors, giant rounded containers, or excessive shadows.
- Keep color meaningful: neutral for structure, one restrained accent for primary action/selection, and semantic colors only for real status.
- Use native Android touch behavior and accessible target sizes. Controls must not become too small merely to achieve density.
- Motion is rare and purposeful: no entrance animations for ordinary content, no animation on direct typing/selection, and no ornamental movement.

This is not a command to make every screen monochrome, identical, or lifeless. The visual system should have personality through composition, rhythm, typography, and context-specific content while remaining coherent.

## 6. Current implementation findings (source updated on main, 28 Dec 2026)

The product UI is still being closed against this map. The 28 December update fixed the DNA AI failure path and made the four primary destinations behave differently. Android checks for this update are NOT VERIFIED in the local session (no JDK/Android SDK); see `SESSION_STATE.md` for the evidence boundary.

Observed in `ProductShellActivity.kt` (after the 28 Dec update):
- Home, Inbox, Explore, and Copilot now render distinct content.
- Explore is a separate discovery surface: Workspace switcher with active state, Workspace description, DNA summary with a shortcut to edit DNA, and Project list. Home keeps the Project start form, Project list, and DNA editor.
- Inbox loads jobs for the selected Workspace, or for all loaded Workspaces when none is selected. Status text is localized (`Menunggu`, `Berjalan`, `Selesai`, `Gagal`, `Dibatalkan`) and there is a refresh control. Direct project navigation from a job row is still missing.
- Copilot no longer resets the selected tab to Home. It keeps the active Workspace/Project context, opens Studio for the active Project, and shows a context panel on return. It is still a bridge to Studio rather than a full in-shell conversation surface.
- The header now shows the active Project under the Workspace name; status text turns red on failure strings.
- DNA AI drafting in the product shell now reuses an existing Cybara agent instead of re-registering a provider on every click. Provider registration runs only when no agent exists. Script failures now include the last output lines, and provider preferences are saved only after registration succeeds. The draft parser accepts top-level or wrapped JSON and strips code fences/prose.
- Home now shows a "Lanjutkan pekerjaan" resume card for the active Project with `Lanjutkan Project` and `Buka Studio` actions, and keeps the active Project id when returning from another tab. It still needs real recent-output, pending-approval, and next-action data from the Bridge.

Observed in the other source files:
- `ResearchActivity.kt` has a working reference/research path and correctly distinguishes prepared media from completed multimodal analysis in its status copy. Its layout remains form/card-heavy.
- `LibraryActivity.kt` contains substantial media, jobs, gallery, and editing functionality. Preserve these capabilities while redesigning presentation; do not replace them with a static mockup.
- `StudioActivity.kt` contains extensive existing Android view-based workflow behavior. The 28 Dec update also makes AI actions start the Cybara gateway and retry when it is not yet running, reports available agent names when the requested agent is missing, and accepts wrapped DNA JSON. The workflow screen is still a long stacked View list and needs progressive disclosure.
- The dark palette is applied across surfaces, but reusable visual tokens/components are not yet extracted.

## 7. Corrected implementation plan

Ordered by user-visible impact. Do not implement these as disconnected cosmetic passes; keep working Bridge actions and persistence.

1. **DNA AI reliability (done in source, Android check NOT VERIFIED).** Reuse an existing agent; register only when no agent exists; include real script error detail; save provider prefs only on success; robust JSON parsing; clear Indonesian status with error/info colors.
2. **Primary navigation separation (done in source, Android check NOT VERIFIED).** Home, Explore, Inbox, and Copilot have distinct content and keep Workspace/Project context when moving between them.
3. **Inbox as an attention queue (partial).** Add direct open action per job and group rows by state (waiting/running/failed/completed) once the Bridge exposes a safe navigation target.
4. **Home activity-first (next).** Use real jobs, recent outputs, and pending work to show one resume action, then the Project entry form below it. Keep the current empty state.
5. **Studio workbench (next).** Split the long StudioActivity form into collapsible sections in order: current status/next action, DNA/brief, research, workflow artifacts, media/editing, QC/export/publishing, advanced AI settings. Keep advanced provider/MCP controls collapsed by default.
6. **Reference → Studio (next).** Put reference identity, media-preparation state, frame/audio counts, and separate AI analysis states at the top with a clear continue-to-Studio action.
7. **Shared tokens/components.** Extract colors, spacing, cards, section headers, status lines, and buttons so Studio, Research, Library, Jobs, and dialogs match ProductShell.
8. **Interaction and accessibility pass.** Verify loading/empty/error/retry states, keyboard behavior, system back, narrow widths, and larger font sizes in Robolectric/JVM tests and CI.

Do not remove functionality to simplify the surface. Do not claim UI behavior from this document alone; record test/build evidence separately in `STATUS.md`, `WORK_INVENTORY.md`, and `SESSION_STATE.md`.

## 8. Acceptance criteria for UI work

- [ ] The four primary destinations have distinct, understandable purposes.
- [ ] Home answers “what is happening and what should I do next?” using real data.
- [ ] Explore supports Workspace and Project discovery/switching, and exposes DNA/resources.
- [ ] Inbox exposes real job/activity/approval/failure states and relevant actions.
- [ ] Copilot opens in the active Workspace/Project context and keeps the user oriented.
- [ ] Reference identity and Reference → Studio linkage remain visible and persistent.
- [ ] Media preparation is never confused with AI analysis completion.
- [ ] Actual frame/audio extraction counts and states are shown only when returned by the system.
- [ ] Existing Studio, Research, Library, editing, QC, export, and publication capabilities remain reachable and functional.
- [ ] No fake data, fake progress, decorative KPI cards, or dead controls.
- [ ] Indonesian copy is clear, concise, and consistent.
- [ ] Layout works at narrow Android widths, with keyboard open, system back, scrolling, and larger font sizes.
- [ ] Loading, empty, error, retry, waiting, and completed states are distinguishable.
- [ ] Visual hierarchy is deliberate; no default orange, generic chatbot clone, excessive nested cards, or overfilled forms.
- [ ] UI claims are backed by source behavior and relevant software checks; APK build evidence is reported separately.

## 9. Reference and evidence links

- OpenCode Mobile Next project: https://github.com/Eslamasabry/opencode-mobile-next
- OpenCode Android native project / interaction and design guidance: https://github.com/anomalyco/opencode-android
- Google Stitch product-specific design: supplied by the owner in the 24 December 2026 CS-next discussion; use the original shared screen(s) as primary visual evidence.
- CS-next product goal: docs/PRODUCT_GOAL.md
- Canonical product requirements: docs/PRODUCT_SPECIFICATION.md
- Current active execution assignment: docs/ACTIVE_BATCH.md
- Android product shell: android/app/src/main/java/app/csnext/diagnostic/ProductShellActivity.kt
- Studio: android/app/src/main/java/app/csnext/diagnostic/StudioActivity.kt
- Research: android/app/src/main/java/app/csnext/diagnostic/ResearchActivity.kt
- Library: android/app/src/main/java/app/csnext/diagnostic/LibraryActivity.kt

---
**Agent rule:** Before editing UI, read this map and inspect the current source. The map defines intent and acceptance; the source defines what currently works. Improve the real product, not just its colors or mock screens.
