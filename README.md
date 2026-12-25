# CS-next

CS-next is the next-generation Content Studio: an Android-first, general-purpose content research and production workspace.

> **Current status pointer (25 Dec 2026):** This README describes the repository at a high level. It is not the live implementation ledger. Product requirements are in `docs/PRODUCT_GOAL.md` and `docs/PRODUCT_SPECIFICATION.md`; current open work and evidence are in `docs/WORK_INVENTORY.md` and `docs/STATUS.md`. The repository contains both diagnostic-runtime and product-app Android build paths. A successful diagnostic APK/runtime check is not product acceptance; isolated render operations are not a complete editing system.

## Product direction

- One Content Studio application. Agent capabilities are internal services, not a separate product users must operate.
- Each Workspace owns its DNA, reusable reference/knowledge/media libraries, connected accounts, and Gallery index. Projects own their briefs, working Research, plans, deliverables, and approvals.
- Research and source verification remain available throughout the creative workflow.
- The user controls final review, export, and publishing approval.
- Prefer free access and BYOK. No silent paid inference or infrastructure.
- No required local LLM inference on Android.
- Primary delivery target: installable Android APK with a private embedded Debian-compatible ARM64 userspace/runtime.
- UI: compact, calm, native-feeling Android; neutral visual language, no orange by default.

Follow the [Canonical Product Specification](docs/PRODUCT_SPECIFICATION.md) for approved product behavior and acceptance criteria. Follow [CS-next Execution Guidance](docs/EXECUTION_CONTROL.md) for practical contributor guidance. Work on independent product areas may proceed in parallel; development APKs and relevant checks are not held behind release-only criteria. See [Cybara Integration Contract](docs/CYBARA_INTEGRATION.md) for the scoped, read-only MCP boundary. See [Flexible Content Model](docs/FLEXIBLE_CONTENT_MODEL.md) for the rules governing Workspace DNA, niche/style/story flexibility, extensible content types, deliverables, and workflow behavior. Built-in types and workflow examples are starting points, not limits.

## Runtime shape

Android (Kotlin/Compose) manages the app lifecycle and private embedded runtime. A loopback-only authenticated Bridge connects the native UI to the Python content engine. Workspace data and media remain in app-controlled local storage. Internet is used only for configured remote AI, research, and online media.

This describes the target architecture, not a claim that every feature is implemented or verified.

## Current local Workspace slice

The first engine slice is stdlib-only and can be exercised without an AI provider or database:

```bash
python -m engine.workspace_cli create --name "Studio Utama" --description "Konten utama" --dna '{"audience":"creator","tone":"direct"}'
python -m engine.workspace_cli list
python -m engine.workspace_cli get <workspace-uuid>
python -m engine.workspace_cli update-dna <workspace-uuid> --dna '{"audience":"creator","tone":"documentary"}'
python -m engine.workspace_cli create-project <workspace-uuid> --title "Video Pertama" --brief "Cerita dan tujuan konten"
python -m engine.workspace_cli list-projects <workspace-uuid>
python -m engine.workspace_cli update-project <workspace-uuid> <project-uuid> --status research
python -m engine.workspace_cli get-project <workspace-uuid> <project-uuid>
python -m engine.workspace_cli create-reference <workspace-uuid> <project-uuid> --title "Official report" --url "https://example.org/report" --type article --tags '["primary","research"]'
python -m engine.workspace_cli list-references <workspace-uuid> <project-uuid>
python -m engine.workspace_cli create-research <workspace-uuid> <project-uuid> --claim "The claim to verify" --references '["<reference-uuid>"]' --verdict supported --assessment "The cited source supports this claim."
python -m engine.workspace_cli list-research <workspace-uuid> <project-uuid>
python -m engine.workspace_cli create-plan <workspace-uuid> <project-uuid> --concept '{"angle":"A fresh angle","hook":"An unexpected opening","duration_seconds":45}' --script '[{"label":"Hook","text":"Opening narration"}]' --scenes '[{"title":"Opening","narration":"Opening narration","visual_direction":"Archival montage","duration_seconds":5,"reference_ids":["<reference-uuid>"],"research_ids":["<research-uuid>"]}]'
python -m engine.workspace_cli get-plan <workspace-uuid> <project-uuid>
python -m engine.workspace_cli update-plan <workspace-uuid> <project-uuid> --script '[{"label":"Hook","text":"Revised narration"}]'
python -m unittest discover -s tests -v
```

Set `CSNEXT_WORKSPACES_DIR` to choose a persistent local storage directory. Otherwise, data is stored under `~/.cs-next/workspaces`. Workspace records use independent UUID directories and atomic JSON writes. Projects are stored under their owning Workspace, have independent UUIDs, and begin in the `draft` status. References are canonical Workspace records explicitly linked to Projects; legacy Project-local references remain readable. Project Research stores working claims and evidence assessments against references visible to that Project. Curated reusable findings live in the Workspace Knowledge Library and are explicitly linked back to Projects. Each Project can also hold one editable planning document containing its concept, script sections, and scene plan. Scene-level source links are validated against References and Research records in that same Project. Project content records cover articles, blog posts, newsletters, videos (short/long), audio/podcasts, social posts/threads, carousels, stories, images, thumbnails, infographics, and captions. Each content record can carry platform-specific variants, media asset IDs, workflow status, and publication history for multiple platform/account targets. Publication tracking is metadata only; it does not upload or schedule posts. The Workspace Media Library stores reusable files once and shares them with Projects through explicit links. The Workspace Gallery is a read-only index over Project Content and linked media. It exposes Script lineage, platform-variant completeness, and publication state without returning full content bodies. It is not a renderer or export system.


## Local app Bridge (initial integration layer)

The Python Bridge exposes the existing Workspace/Project/Reference/Research/Planning/Media metadata/Content/Publication-record operations to a native app over authenticated loopback HTTP.

Start it inside the app-private runtime:

```bash
export CSNEXT_BRIDGE_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
csnext-bridge
```

The service binds only to `127.0.0.1:8765`. The Android host and Debian PRoot guest share the device loopback network; the future Android runtime manager must generate the token, pass it through a private process environment, and deliver it to the native client through app-private IPC/secure storage. Do not hardcode the token or put it in an APK resource.

Requests use `POST /v1/execute`, `Authorization: Bearer <token>`, and a JSON body:

```json
{"action":"workspace.create","input":{"name":"Studio Utama","dna":{"tone":"direct"}}}
```

Actions are explicitly allowlisted in `engine/bridge.py`; unknown actions are rejected. Request bodies are limited to 256 KiB. The internal `agent.context` action assembles Workspace DNA, Project brief, linked references, Project Research, linked Workspace Knowledge, planning, and safe media/content metadata into a bounded context for the selected agent. It keeps the current user instruction separate, ranks up to 30 records per category using lightweight lexical relevance, and omits private media filesystem paths. Example request:

```json
{"action":"agent.context","input":{"workspace_id":"<workspace-id>","project_id":"<project-id>","current_instruction":"Buat konsep video 45 detik dengan sudut pandang yang belum klise."}}
```

Workspace library operations are also available through the same Bridge: `workspace_reference.*` and `project.reference.link/unlink`; `workspace_media.*` and `project.media.link/unlink`; `workspace_knowledge.*` and `project.knowledge.list/link/unlink`; `workspace_account.*` and `project.account.list/link/unlink`; and `gallery.list`. Omitting `project_id` from `gallery.list` returns Workspace-wide results; supplying it scopes the view to one Project. `publication_status` filters Content by publication state. Workspace Knowledge is a curated, source-linked finding, separate from the Project Research ledger. It enters an agent context only after an explicit Project link. The Gallery is a read-only index of canonical Content and media records, not a renderer or export package.

This context builder is not yet connected to Cybara chat/tool execution. The Bridge does not expose shell execution, arbitrary filesystem browsing, raw provider credentials, or actual publishing. Its Workspace media import action accepts only a file staged inside the dedicated `CSNEXT_IMPORT_DIR` directory; it rejects paths outside that root. The Debian launcher mounts an app-private staging directory at `/mnt/csimport`. The native Android shell (`StudioActivity`) now includes a document picker that copies a user-selected content URI into the app-private staging directory and calls `workspace_media.import` with the guest `/mnt/csimport` path; the flow passed in an x86_64 API 28 emulator with a test-only Python runtime shim, not yet on an ARM64 device with the real PRoot guest.

The authenticated `GET /v1/media/download?workspace_id=...&project_id=...&asset_id=...` endpoint streams a Project-visible media asset only after checking its managed path, file size, and SHA-256. It supports Project-owned media and Workspace Library media explicitly linked to the Project. Downloads currently do not support HTTP Range/resume. `job.complete_with_outputs` can then associate a running Project Job with one or more already-imported, checksum-verified Project-visible assets; the Gallery media record shows the producing Job provenance. This is a metadata handoff only: it does not execute production or create media files.

Approved Content can create a real local text export through Bridge action `export.create`. The export writes `content.md` plus `manifest.json` under the Project's app-private export directory, with the content SHA-256, media checksums, approval state, and provenance. It is an openable Markdown/export result, not an archive or rendered media file, and it does not publish or upload anything.

This is a source implementation, not yet a verified Android-to-runtime connection. [Product Acceptance](docs/PRODUCT_ACCEPTANCE.md) describes the eventual user and release outcomes; it is not a prerequisite for continuing development.


### Run the Python Bridge in Debian/PRoot

The rootfs installer now includes Debian `python3`, which is required by the CS domain engine. The foreground launcher below is intended to be owned by the future Android runtime supervisor:

```bash
PROOT_PREFIX="/app-private/usr" \
PROOT_BIN="/app-private/usr/bin/proot" \
DEBIAN_ROOTFS="/app-private/usr/var/lib/proot-distro/containers/cs-debian/rootfs" \
CS_ENGINE_DIR="/app-private/csnext-engine" \
CS_DATA_DIR="/app-private/cs-data" \
CSNEXT_BRIDGE_TOKEN="<app-generated-random-token-at-least-32-characters>" \
CS_IMPORT_DIR="/app-private/cs-data/import-staging" \
bash spikes/android-runtime/run-debian-bridge.sh
```

The engine directory must contain the `engine/` Python package. The launcher mounts the app-private import staging directory read/write at `/mnt/csimport`; the Bridge accepts imports only from this directory. The native Android shell (`StudioActivity`) uses the framework document picker to copy a user-selected URI into `filesDir/csdata/import-staging` before calling `workspace_media.import` with `/mnt/csimport/<file>`. `CsBridgeService` supervises this launcher as a foreground service, creates the app-owned token before start, reads it from private SharedPreferences, and passes it only through the process environment; `CsBridgeClient` checks authenticated `GET /v1/health` over loopback with `Proxy.NO_PROXY`. The shell and service were exercised in an x86_64 API 28 software emulator with a test-only Termux Python shim (evidence: `docs/evidence/step2-emulator-2026-12-22/`). A later .agent4 diagnostic run verified Debian ARM64/PRoot and Cybara provider/MCP execution on the target Android device; the complete product-app flow and product UI device acceptance remain unverified.

The authenticated `GET /v1/capabilities` endpoint lists the Bridge operations and explicitly marks product systems that are not implemented. `GET /v1/health` reports `bridge_ready`; it also reports `product_ready: false` while the complete Content Studio workflow is unfinished. Bridge availability must never be presented as overall product readiness.

## Content and publication records

Content is stored per Project, independent of its original Concept/Script/Scene planning record. Supported types include articles, blog posts, newsletters, short/long videos, audio/podcasts, social posts, threads, carousels, stories, images, thumbnails, infographics, captions, and other deliverables.

```bash
python -m engine.workspace_cli create-content <workspace-uuid> <project-uuid> --title "Launch film" --type video --body "Production brief and narration" --variants '[{"platform":"YouTube","format":"16:9","title":"Launch film","body":"Description"},{"platform":"TikTok","format":"9:16","caption":"Watch this"}]'
python -m engine.workspace_cli list-content <workspace-uuid> <project-uuid>
python -m engine.workspace_cli list-content <workspace-uuid> <project-uuid> --type social_post --status draft
python -m engine.workspace_cli get-content <workspace-uuid> <project-uuid> <content-uuid>
python -m engine.workspace_cli update-content <workspace-uuid> <project-uuid> <content-uuid> --status in_review
python -m engine.workspace_cli add-publication <workspace-uuid> <project-uuid> <content-uuid> --platform Instagram --account "Brand Main" --status scheduled --scheduled-at "2026-12-21T10:00:00+07:00"
python -m engine.workspace_cli update-publication <workspace-uuid> <project-uuid> <content-uuid> <publication-uuid> --status published --published-at "2026-12-21T10:02:00+07:00" --url "https://www.instagram.com/p/example/"
```

Publication records can track multiple accounts and platforms for one content item. `publication.prepare` creates a read-only manual handoff with the chosen platform variant, linked active account, and checksum-verified media references. It does not include media binaries in a ZIP, perform uploads, schedule posts, or call platform APIs; the user reviews and posts manually. Media asset IDs are validated against the Project-visible Media Library: legacy Project-local assets plus Workspace assets explicitly linked to that Project. The existing CLI import-asset command remains a Project-local compatibility import. New reusable Workspace media is stored once in the Workspace Media Library and shared through Project links.


Media Library commands:

```bash
python -m engine.workspace_cli import-asset <workspace-uuid> <project-uuid> --source "/path/to/footage.mp4" --title "Main footage" --type video
python -m engine.workspace_cli list-assets <workspace-uuid> <project-uuid>
python -m engine.workspace_cli list-assets <workspace-uuid> <project-uuid> --type image
python -m engine.workspace_cli get-asset <workspace-uuid> <project-uuid> <asset-uuid> --verify-file
```

The CLI command copies the selected file into legacy Project-managed storage; it does not modify the original. New shared media imports use the authenticated Bridge action workspace_media.import and are restricted to the app-private CSNEXT_IMPORT_DIR staging directory. File integrity can be checked against the stored SHA-256 checksum. Android document-picker staging that copies content URIs into the managed staging directory is implemented and emulator-tested with a test-only runtime shim. Previews, transcoding, and streaming playback are not implemented yet.

## Migration

The previous implementation is in [vinzhy80/CS](https://github.com/vinzhy80/CS). Its backup is [vinzhy80/HH](https://github.com/vinzhy80/HH). Neither repository is modified by this project. Components are being reviewed and ported individually; historical plans and generated artifacts are not copied by default.

See:
- [Android diagnostic build handoff](BUILD_HANDOFF.md)
- [Project decisions](docs/DECISIONS.md)
- [Migration map](docs/MIGRATION_MAP.md)
- [Current status](docs/STATUS.md)
- [Agent platform evaluation](docs/AGENT_PLATFORM_EVALUATION.md)
- [Android runtime spike evidence](docs/ANDROID_RUNTIME_SPIKE.md)
- [Cybara Linux ARM64 download + checksum verifier](spikes/cybara/download-linux-arm64.sh)
- [Cybara gateway smoke harness](spikes/cybara/run-smoke.sh)
- [Cybara provider-backed chat smoke](spikes/cybara/run-provider-smoke.sh)
- [Debian PRoot runtime smoke wrapper](spikes/android-runtime/run-debian-cybara-smoke.sh)
- [Debian PRoot persistent gateway wrapper](spikes/android-runtime/run-debian-cybara-gateway.sh)
- [Cybara gateway security policy script](spikes/cybara/apply-gateway-policy.sh)
- [Cybara gateway security policy disposable test](spikes/cybara/test-gateway-policy.sh)
- [Standalone Debian PRoot execution probe](spikes/android-runtime/run-debian-proot-probe.sh)
- [Prepare and verify the Bionic PRoot host package](spikes/android-runtime/prepare-proot.sh)
- [Install the digest-pinned Debian ARM64 rootfs](spikes/android-runtime/install-debian-rootfs.sh)

## Selected agent runtime: Cybara

Cybara is the selected agent platform for CS-next. The pinned Linux ARM64 CLI/gateway artifact is fetched and checksum-verified inside the Debian guest (not executed directly by Android/Bionic). The current pinned release is v1.0.2628; the binary is approximately 204 MB, so runtime storage must be budgeted before download.

The smoke sequence, after the app-private Bionic prefix and Debian ARM64 rootfs are provisioned:

```bash
CYBARA_PACKAGE_DIR="/app-private/cybara" bash spikes/cybara/download-linux-arm64.sh

PROOT_PREFIX="/app-private/usr" \
PROOT_BIN="/app-private/usr/bin/proot" \
DEBIAN_ROOTFS="/app-private/usr/var/lib/proot-distro/containers/cs-debian/rootfs" \
CYBARA_PACKAGE="/app-private/cybara" \
CS_DATA_DIR="/app-private/cs-data" \
bash spikes/android-runtime/run-debian-cybara-smoke.sh
```

To include a real provider-backed request, set a valid provider key and a currently available model explicitly:

```bash
printf '%s' "$OPENROUTER_API_KEY" >"/app-private/cs-data/provider-key"
chmod 600 "/app-private/cs-data/provider-key"
CYBARA_PROVIDER="openrouter" \
CYBARA_MODEL="provider/model:free" \
PROOT_PREFIX="..." PROOT_BIN="..." DEBIAN_ROOTFS="..." \
CYBARA_PACKAGE="..." CS_DATA_DIR="..." \
bash spikes/android-runtime/run-debian-cybara-smoke.sh
```

To try the keyless Kilo Gateway path (free models, no account or key):

```bash
CYBARA_PROVIDER="kilo" \
CYBARA_MODEL="kilo-auto/free" \
PROOT_PREFIX="..." PROOT_BIN="..." DEBIAN_ROOTFS="..." \
CYBARA_PACKAGE="..." CS_DATA_DIR="..." \
bash spikes/android-runtime/run-debian-cybara-smoke.sh
```

To register a provider and a CS-next agent persistently in an already running gateway (the Android runtime path), use `spikes/cybara/register-provider.sh` on the host or `spikes/android-runtime/run-debian-register-provider.sh` inside the Debian guest. For Kilo, pass `CYBARA_PROVIDER=kilo` and a free model such as `kilo-auto/free`; no provider key is needed for anonymous free access, and a real key switches the same endpoint to BYOK. Reruns update the existing provider and agent by name.

To run the persistent gateway inside the Debian guest (foreground process supervised by the Android foreground service), use `spikes/android-runtime/run-debian-cybara-gateway.sh` with `PROOT_BIN`, `DEBIAN_ROOTFS`, `CYBARA_PACKAGE`, and `CYBARA_API_KEY`. It binds to `127.0.0.1:${CYBARA_GATEWAY_PORT:-4269}` with auth required. After the gateway is healthy, apply the baseline security policy with `spikes/cybara/apply-gateway-policy.sh` (host) or `spikes/android-runtime/run-debian-apply-gateway-policy.sh` (Debian guest): approval `ask`, dangerous tools `block`, empty web allowlists, self-improving skills off, and agent wallet access off. The disposable host check is `CYBARA_BIN=/abs/cybara CYBARA_RESOURCE_DIR=/abs/resources bash spikes/cybara/test-gateway-policy.sh`.

The provider test uses disposable Cybara state created by the smoke harness and checks a synthetic Workspace DNA marker in the model response, a built-in todo tool call, and persisted session state. It does not silently select paid models; for OpenRouter, supply a model ID ending in `:free`. For Groq, set `CYBARA_CONFIRM_GROQ_FREE=1` only after confirming the account/model is covered by the current free tier. For Google AI (`CYBARA_PROVIDER=google`), set `CYBARA_CONFIRM_GOOGLE_FREE=1` only after confirming the selected model is on the free tier. For Z.AI (`CYBARA_PROVIDER=z.ai`), the smoke script accepts only a GLM Flash model such as `glm-4.7-flash`. For Kilo (`CYBARA_PROVIDER=kilo`), the model must end in `:free` or `/free`; when no provider key is present, the script registers Kilo Gateway as a custom OpenAI-compatible provider at `https://ai-gateway.kilo.ai/api/v1` with the placeholder key `anonymous`. A real Kilo API key in `provider-key` switches the same endpoint to BYOK. Kilo free access is anonymous and limited to 200 requests per hour per IP; some routes log prompts, so do not send private data. Free-tier eligibility and current quota must be confirmed from the provider account before running. The provider key is read from the app-private file `CS_DATA_DIR/provider-key`; do not place it in committed files, APK resources, or command-line arguments.

## Evidence

Use **PASS**, **FAIL**, **NOT VERIFIED**, and **SKIPPED** only for checks that actually ran or were deliberately not run. A source file, mock, or successful compile does not prove a complete user workflow.

 
## Android runtime diagnostic

A native diagnostic build variant lives in `android/`, separate from the product-app build variant and normal user experience. It exercises the app-private bootstrap → Bionic PRoot → Debian ARM64 path and selected agent-runtime checks. Product UI source is maintained in the product variant; diagnostic success is not product acceptance.

An Android diagnostic APK workflow is available for development and device investigation. Build test APKs whenever they help inspect progress; release acceptance is separate and must not block ongoing implementation. The bootstrap download and first on-device Debian provisioning require network access and can consume substantial storage and data.

This diagnostic APK uses targetSdk 28 only for private sideload testing of app-private executable files. It is not the final distribution configuration. A successful APK build alone does not prove runtime compatibility; the final gate is a successful probe on the target Android device.
