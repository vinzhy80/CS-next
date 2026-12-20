# Migration Map — legacy CS to CS-next

Source repository: [vinzhy80/CS](https://github.com/vinzhy80/CS)  
Backup repository: [vinzhy80/HH](https://github.com/vinzhy80/HH)  
Target: this repository, `vinzhy80/CS-next`

No legacy source files have been copied from CS/HH into CS-next yet. CS-next now contains newly authored Workspace and Project domain modules; this map records legacy-component inspection, not completed migration.

| Component | Evidence seen in CS | Initial disposition | Open work |
|---|---|---|---|
| Android Compose app | `android/app/build.gradle.kts`, `MainActivity.kt`, manifest and runtime classes exist | KEEP as candidate; inspect UI and runtime before port | Enumerate screens, navigation, themes, lifecycle, permissions and build dependencies |
| Embedded Linux bootstrap | Termux ARM64 bootstrap, integrity checks and extraction path are documented | REFACTOR candidate | Inspect scripts, checksums, licensing, ABI assumptions, Android 13 behavior and first-boot installation |
| Local Node Bridge | `studio-bridge.js`, auth helper, media path and render-job modules exist; binds to 127.0.0.1 | KEEP/REFACTOR candidate | Enumerate routes, auth coverage, path boundaries, process lifecycle and API contract |
| Python engine | `studio_cli.py`, `llm_hub.py`, workspace, context, media and render modules exist | KEEP/REFACTOR by module | Map real CLI behavior, dependencies, data contracts and tests |
| Provider registry | `engine/provider_registry.json` is described as shared provider source of truth | KEEP candidate | Reconcile registry, router, usage ledger, Android settings and actual model capabilities |
| Agent orchestration | Existing LLM Hub, task router, bounded tool loop and context imports are present | REUSE before adding framework | Trace tool execution, approvals, state, retries, streaming, context and failure handling |
| Media acquisition | Fetcher references Openverse, Wikimedia, Internet Archive and optional sources | REFACTOR by adapter | Verify source availability, licensing/provenance, download integrity and Android storage |
| Editing/rendering | Bridge render-job store and FFmpeg/FFprobe path exist | KEEP/REFACTOR candidate | Verify job durability, cancellation, FFprobe checks, playback and restart recovery |
| Web/PWA/Vercel | Present in legacy repo but not the Android runtime target | OPTIONAL / NOT PORTED | Retain only if a concrete secondary use is justified |
| Historical docs, generated APKs, logs, stale branches | Multiple historical records and generated artifacts exist | DO NOT COPY by default | Extract only current facts or regression evidence when needed |

## First-pass findings

- Legacy `CS` already contains substantial native Android, local-runtime, Bridge, Python-engine, provider, media and test source. A full rewrite would discard useful work.
- The legacy repository's product documents are more current than its historical audit inventory. The 13 December inventory explicitly labels itself partial and contains superseded Web/PWA-first assumptions.
- The 19 December state snapshot says APK build, physical Android ARM64 behavior, and full user-flow acceptance are NOT VERIFIED.
- Provider registry version 2 includes Gemini, Groq, Cerebras, OpenRouter, Kilo public gateway, AI Horde, optional local Ollama, and custom OpenAI-compatible endpoint. These entries are configuration declarations, not proof of current availability or guaranteed free quota.
- The old Android build uses compile SDK 34, min SDK 24, target SDK 28, Java/Kotlin 17, ARM64 by default, and Compose. The target SDK and bootstrap behavior need an explicit compatibility/security review; do not change them blindly.
- The old local runtime document says Termux ARM64 userspace is extracted under app-private storage, with Node/Python/FFmpeg packages installed on first run. Therefore "embedded Linux" does not currently mean a full offline Debian rootfs or a separate kernel/VM.

## Porting rule

For each component, record: exact source path and revision, behavior, dependencies, data ownership, security boundaries, tests actually run, and a KEEP / REFACTOR / REPLACE / NOT IMPLEMENTED decision. Port only after this inspection. Preserve old repositories unchanged.
