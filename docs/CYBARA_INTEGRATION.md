# Cybara ↔ CS-next Integration Contract

**Status:** Source implementation added; runtime integration NOT VERIFIED.

## Ownership boundary

- Cybara owns model execution, sessions, orchestration, tool scheduling, and its approval/runtime policies.
- CS-next owns Workspace DNA, Project data, research evidence, creative artifacts, media metadata, and the product workflow.
- `engine.cs_mcp_server` is the narrow bridge between them. It exposes read-only Project-scoped CS data through MCP stdio. It is not a second agent runtime.
- The existing authenticated CS Bridge remains the native-app API. Do not expose its bearer token to Cybara or an LLM.

## MCP tools currently exposed

| Tool | Function |
|---|---|
| `cs.get_context` | Bounded Workspace DNA, Project brief, research, references, artifacts, jobs, and safe media/content context |
| `cs.list_research` | Project research claims and evidence assessments |
| `cs.list_references` | Project-visible references, including explicitly linked Workspace references |
| `cs.list_artifacts` | Canonical Concepts, Scripts, and Scene Plans |
| `cs.list_gallery` | Gallery metadata for Content and Media; no binary file or managed path |

All exposed tools are read-only. List tools cap each response at 30 records and return a `truncated` indicator. No create/update/delete, file write, shell, upload, publish, provider credential, or arbitrary Bridge dispatch tool is exposed.

## Scope enforcement

The MCP process refuses to start without at least one explicit `--allow-scope WORKSPACE_UUID:PROJECT_UUID` argument. Every tool call must supply a Workspace/Project pair in that allowlist. The server then revalidates that the Project belongs to the Workspace before reading data. This is enforced in code, not merely requested in the model prompt.

For a single active Project, register one scope. When the user switches Projects, the app/runtime integration must update the MCP server configuration or restart the scoped MCP process with the new allowlist. Do not give one agent an unrestricted Workspace ID enumerator.

## Install and register in Cybara

Install CS-next into the same Debian guest Python environment used by the app runtime so the `engine` package and Workspace data directory are available to the MCP child process:

```bash
python3 -m pip install --no-deps /path/to/CS-next

python3 -m engine.cs_mcp_server \
  --workspaces-dir /app-private/cs-data/workspaces \
  --allow-scope WORKSPACE_UUID:PROJECT_UUID
```

The last command is a stdio server and will wait for JSON-RPC input; it is not a daemon or HTTP service. Cybara launches it as a child process. Register it through Cybara `POST /api/mcp/servers`, then start it with `POST /api/mcp/{id}/start`. The Cybara v1.0.2628 route treats `args` as one string, not a JSON array (an array is dropped and the server starts with no arguments); send it as a single space-separated string:

```json
{
  "name": "cs-next-project-readonly",
  "command": "python3",
  "args": "-m engine.cs_mcp_server --workspaces-dir /app-private/cs-data/workspaces --allow-scope WORKSPACE_UUID:PROJECT_UUID"
}
```

Then inspect `GET /api/mcp/servers` and `GET /api/mcp/tools`. Confirm that only the five `cs.*` tools appear for this server. Do not register a broad filesystem MCP server as a substitute for these domain tools. A single tool can be called through `POST /api/mcp/{id}/call` with `{"tool": "cs.list_research", "args": {...}}`.

**Runtime configuration:** The MCP child accepts `--workspaces-dir` so Cybara does not need undocumented per-server environment injection. Pass the absolute app-private Workspace data directory as an ordinary argument in the registered `args` list. The server rejects relative, missing, and symlink directory paths, then sets `CSNEXT_WORKSPACES_DIR` inside its own process before any CS data operation. The directory path is configuration, not a credential; do not pass a bearer token or other secret in command-line arguments. The gateway still needs a Python environment where the installed CS-next package is importable. The Cybara registration contract remains only `name`, `command`, and `args`.

## Approval and execution

This initial CS MCP surface is read-only and does not need write approvals. Future write tools must be added individually with explicit schemas, Workspace/Project ownership checks, idempotency, audit records, and human approval where they alter canonical content, media, accounts, or publication state. Never expose generic `bridge.dispatch` as an MCP tool.

Cybara inference is a separate action from reading CS data. Do not send a chat request until an eligible provider/model is configured, the user has opted into that provider, and cost/quota status is known. No paid fallback is allowed.

## Verification state

- **PASS (Linux x86_64, not ARM64/Android) — gateway smoke:** ran the pinned Cybara v1.0.2628 Linux x64 CLI (SHA-256 `8567b7fbdcd5aa4930649e17397e521841917bd931f5c44cb0c1755f76234114`, matches the release checksum file) with `spikes/cybara/run-smoke.sh` in a disposable `CYBARA_HOME` on 2026-12-21. Authenticated `/api/health`, unauthenticated `/api/sessions` rejection (401), authenticated `/api/sessions`, `/api/sse/status` event stream, SQLite creation at `CYBARA_HOME/data/platform.db`, SIGTERM shutdown, restart, and SQLite persistence passed. `CYBARA_REQUIRE_AUTH=1` is required to disable the localhost browser-auth bypass. `/api/health` is public (200 without a key); auth rejection must be checked on a protected route such as `/api/sessions`. The smoke script was corrected for both findings.
- **PASS (Linux x86_64, not ARM64/Android) — persistent Kilo provider registration:** started the disposable pinned Cybara v1.0.2628 x64 gateway on 2026-12-21 and ran `spikes/cybara/register-provider.sh` with `CYBARA_PROVIDER=kilo CYBARA_MODEL=kilo-auto/free`. The first run created the `custom` provider `CS-next kilo` at `https://ai-gateway.kilo.ai/api/v1` with the `anonymous` placeholder and the agent `CS-next kilo agent`; the provider catalog check and provider test passed. A second run updated the same provider and agent IDs, so registration is idempotent. `GET /api/providers` and `GET /api/agents` showed the expected records. The PRoot Android wrapper and the Kotlin provider picker are NOT VERIFIED: they are source-only changes and no Kotlin/Gradle compiler was available.
- **PASS (Linux x86_64, not ARM64/Android) — Kilo Gateway anonymous provider-backed chat and tool call:** ran the pinned Cybara v1.0.2628 Linux x64 CLI with `CYBARA_PROVIDER=kilo CYBARA_MODEL=kilo-auto/free` on 2026-12-21. No user API key was used: the smoke registered `custom` provider `https://ai-gateway.kilo.ai/api/v1` with placeholder key `anonymous`, discovered the model catalog, passed provider test, returned the synthetic Workspace DNA marker, executed the built-in todo tool, and persisted the session plan. Gateway startup/auth/SSE/SQLite/restart also passed. Kilo free access is anonymous and limited to 200 requests/hour/IP; some routes log prompts. BYOK with a real Kilo key on the same endpoint was not executed.
- **PASS (Linux x86_64, not ARM64/Android) — CS MCP discovery and real tool call:** registered `engine.cs_mcp_server` through `POST /api/mcp/servers` (args as one string), started it with `POST /api/mcp/{id}/start`, and confirmed `GET /api/mcp/tools` listed only the five `cs.*` tools (`cs.get_context`, `cs.list_research`, `cs.list_references`, `cs.list_artifacts`, `cs.list_gallery`). `POST /api/mcp/{id}/call` for `cs.list_research` returned the synthetic claim, `cs.get_context` returned Workspace DNA and the claim, and an out-of-scope Workspace/Project call returned `isError: true` with the allowlist message.
- **PASS (Linux x86_64, not ARM64/Android) — baseline gateway security policy:** ran `spikes/cybara/test-gateway-policy.sh` against the disposable pinned Cybara v1.0.2628 x64 CLI on 2026-12-21. `spikes/cybara/apply-gateway-policy.sh` set `tool_approval_mode=ask`, `dangerous_tool_policy={enabled:true, mode:"block"}`, `web_tool_url_policy={enabled:true, fetch_allowlist:[], search_result_allowlist:[]}`, `self_improving_skills_enabled=false`, and `wallet_agent_access_enabled=false`. A second run left the same config (idempotent), and `GET /api/config` after a gateway restart still matched all values. `PUT /api/wallet/agent-access` returned HTTP 500 in the x64 CLI build because the wallet module cannot load `secp256k1.wasm`; the script treats only that error as "wallet module unavailable" and still requires the config key to be false. Wallet creation or access, tool approval enforcement, and dangerous-tool blocking during an actual agent tool call were not exercised.
- **NOT VERIFIED — keyed providers and Kilo BYOK:** no Google, Groq, OpenRouter, Z.AI, or Kilo API key was used. Live provider-backed chat and tool call are proven only through the keyless Kilo path above. Before any provider was configured, `POST /api/chat` with no agent returned HTTP 200 with "No agent available. Please create or select an agent first."; the production CS Workspace adapter is still not wired to Cybara.
- **NOT VERIFIED — ARM64 Debian/PRoot and Android device:** the smoke and MCP runs used the x86_64 CLI in the Freebuff Linux VM, not the Linux ARM64 artifact inside the app-private Debian userspace.
- Source added: stdio JSON-RPC initialize, ping, tools/list, tools/call, notification handling, parse-error responses, and bounded 2 MiB input frames. Notifications without IDs are consumed without a response; invalid null/boolean IDs are rejected.
- Initialization requires `params.protocolVersion`; the server currently advertises MCP `2024-11-05` for compatibility. It does not claim support for newer protocol revisions.
- Source added: five read-only tools and mandatory per-process Workspace/Project allowlist.
- Source hardened: each tool call rejects unknown argument keys, empty/oversized Workspace and Project IDs, invalid enum values, and invalid search/instruction lengths before reading project data. Tool schemas and server-side validation are both enforced.
- Source added: `csnext-mcp` package entry point and unit-test definitions for initialization, catalog, scope denial, context retrieval, absence of mutation tools, strict argument validation (including malformed filter types), explicit Workspace data-root configuration, unknown-method handling, and an end-to-end stdio subprocess round trip (initialize → tools/list → cs.get_context).
- NOT VERIFIED: Python tests have not been executed. Input framing and malformed-JSON behavior are source-level changes only until exercised in the target runtime.
- NOT VERIFIED: Cybara has not launched this MCP child process; registration, tool discovery, and real agent tool invocation have not been exercised.
- NOT VERIFIED: Android Debian/PRoot runtime, child Python import-path setup, provider chat from the Android guest, or 4 GB resource behavior.

## CS-side runtime settings, loopback client, and bounded worker

- `engine/runtime_settings.py` stores Workspace-scoped provider/model selection records (`runtime-settings.json`, mode 0600) for `groq`, `openrouter`, `google` (Google AI), `z.ai` (Z.AI), and `kilo` (Kilo Gateway). It stores only provider, model, tier, label, notes, and explicit confirmation flags. Provider API keys are never accepted or persisted. A free setting requires `free_tier_confirmed: true`; an OpenRouter free model must end with `:free`; a Kilo free model must end with `:free` or `/free` (for example `kilo-auto/free`); a Z.AI free model must be a GLM Flash model (for example `glm-4.7-flash`). A paid model requires explicit `paid_use_approved: true`. There is no automatic provider/model fallback. Selecting a setting is exclusive; deleting the selected setting clears the selection.
- Bridge actions: `runtime_settings.list`, `runtime_settings.get`, `runtime_settings.create`, `runtime_settings.update`, `runtime_settings.delete`, `runtime_settings.select`. `provider_model_settings` is now listed under implemented capabilities; `cybara_agent_execution` remains under not implemented until the production CS adapter's live gateway run is verified.
- `engine/cybara_adapter.py` is a narrow HTTP client for a loopback-only Cybara gateway. It validates a loopback host, sends the bearer key only to that loopback URL, ignores environment proxies, refuses redirects, bounds response size, never logs the key, classifies HTTP 5xx and transport errors as retryable, and exposes only `health` and `chat`.
- `engine/worker.py` is a bounded single-Job worker for `cybara.chat` Jobs. It recovers expired worker leases, claims one queued Job at a time through the existing lease API, keeps the lease alive with heartbeats, runs the injected executor, and records success, retryable requeue within the attempt limit, or failure. The Cybara executor refuses to run until the Workspace has a selected provider/model setting and never falls back to another provider. CLI: `python3 -m engine.worker --workspace-id UUID --project-id UUID --once` with `CSNEXT_CYBARA_URL`, `CSNEXT_CYBARA_API_KEY`, and optional `CSNEXT_CYBARA_AGENT_ID` in the environment.
- Verification: focused tests passed on Linux x86_64 in the Freebuff VM; see the session entry in `docs/SESSION_STATE.md`. The worker/executor path was tested against fake executors and a local loopback HTTP test server, not against a live provider or Android device.
- Cybara is a self-hosted runtime with no bundled hosted model. Google AI (`google`), Groq, OpenRouter, and Z.AI (`z.ai`) require the user's own provider key. Kilo (`kilo`) supports keyless anonymous access to free models through Cybara's `custom` provider type at `https://ai-gateway.kilo.ai/api/v1` with API key `anonymous`, or BYOK with a real Kilo API key on the same endpoint. Provider credentials are configured in Cybara, not in CS-next settings.
- **Android provider registration path:** `spikes/cybara/register-provider.sh` registers or updates a provider and a CS-next agent in an existing Cybara gateway by stable name. Kilo uses `custom` at `https://ai-gateway.kilo.ai/api/v1`; without a readable key file or key it uses the `anonymous` placeholder and free models only. Free-model checks match the smoke script (OpenRouter `:free`, Kilo `:free` or `/free`, Z.AI GLM Flash, explicit Groq/Google free-tier flags). `spikes/android-runtime/run-debian-register-provider.sh` runs it inside the app-private Debian ARM64 guest via PRoot against the guest loopback gateway and passes any provider key only as a mode-600 file at `/mnt/csdata/provider-key`; it removes any stale key file before the run. The Android asset packaging (`android/app/build.gradle.kts`, `android/build-apk.sh`) now includes the shared `spikes/cybara` scripts beside the Android wrappers so the Android runtime can launch them without a host checkout.
- **Android provider picker wiring:** `android/app/src/main/java/app/csnext/diagnostic/MainActivity.kt` now extracts `run-debian-register-provider.sh` and `register-provider.sh` into app-private `runtime-scripts` and shows a provider form: provider selector (Kilo Gateway default, Groq, Google AI, OpenRouter, Z.AI), model ID, optional provider key, loopback Cybara gateway URL (`http://127.0.0.1:4269` default), gateway API key, and a free-tier confirmation checkbox for Groq / Google AI. The "Save provider to Cybara" button writes only the provider ID, model, and gateway URL to app-private preferences; it passes the provider key as a mode-600 temporary host file and deletes that file after the run. It requires a Cybara gateway that is healthy at the given loopback URL; the app can start and supervise that gateway with the foreground service below.
- **Android persistent gateway service (source only, NOT VERIFIED on device):** `spikes/android-runtime/run-debian-cybara-gateway.sh` runs `/opt/cybara/cybara` in the foreground inside the app-private Debian ARM64 guest through PRoot, bound to `127.0.0.1:<port>` with `CYBARA_REQUIRE_AUTH=1`, `CYBARA_HOME=/root/.cybara`, and the app-owned gateway API key. `CybaraGatewayService` is an Android foreground service that extracts the wrapper, starts it with the app-private PRoot/rootfs/Cybara package paths, writes output to `files/logs/cybara-gateway.log`, and restarts it after 3 seconds if it exits unexpectedly. `MainActivity.kt` generates and stores a random gateway API key in app-private `provider-settings` preferences, fills the gateway API key field from it, and adds "Start Cybara gateway" and "Stop Cybara gateway" buttons. No Kotlin compiler or Android device was available, so the service, manifest permissions, wrapper on an ARM64 rootfs, and lifecycle behavior are NOT VERIFIED.
- **Android gateway security policy path:** `spikes/cybara/apply-gateway-policy.sh` applies and verifies the baseline policy through the loopback API. `spikes/android-runtime/run-debian-apply-gateway-policy.sh` runs it inside the app-private Debian ARM64 guest via PRoot. `MainActivity.kt` extracts both scripts and adds an "Apply security policy to Cybara" button that uses the same gateway URL and gateway API key fields as the provider form. The guest wrapper and the Kotlin button are NOT VERIFIED on a device; only the host-side script was tested against the disposable Linux gateway.

## Upstream interface basis

- Cybara API reference: `POST /api/mcp/servers` accepts `name`, `command`, and `args`; `GET /api/mcp/tools` lists tools ([official API reference](https://github.com/metaspartan/cybara/blob/main/docs/api.md)).
- Cybara CLI reference documents external MCP server management and stdio JSON-RPC behavior ([official CLI reference](https://github.com/metaspartan/cybara/blob/main/docs/cli.md)).
- Cybara documents that external MCP servers are consumed by the gateway and their tools are exposed to agents.
- Cybara chat uses `POST /api/chat` with `message`, optional `sessionId`, and optional `agentId`; do not confuse the chat endpoint with MCP tool registration.