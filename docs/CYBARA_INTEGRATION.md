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

The last command is a stdio server and will wait for JSON-RPC input; it is not a daemon or HTTP service. Cybara launches it as a child process. Register it through Cybara `POST /api/mcp/servers` using the documented command/args contract:

```json
{
  "name": "cs-next-project-readonly",
  "command": "python3",
  "args": [
    "-m", "engine.cs_mcp_server",
    "--workspaces-dir", "/app-private/cs-data/workspaces",
    "--allow-scope", "WORKSPACE_UUID:PROJECT_UUID"
  ]
}
```

Then inspect `GET /api/mcp/servers` and `GET /api/mcp/tools`. Confirm that only the five `cs.*` tools appear for this server. Do not register a broad filesystem MCP server as a substitute for these domain tools.

**Runtime configuration:** The MCP child accepts `--workspaces-dir` so Cybara does not need undocumented per-server environment injection. Pass the absolute app-private Workspace data directory as an ordinary argument in the registered `args` list. The server rejects relative, missing, and symlink directory paths, then sets `CSNEXT_WORKSPACES_DIR` inside its own process before any CS data operation. The directory path is configuration, not a credential; do not pass a bearer token or other secret in command-line arguments. The gateway still needs a Python environment where the installed CS-next package is importable. The Cybara registration contract remains only `name`, `command`, and `args`.

## Approval and execution

This initial CS MCP surface is read-only and does not need write approvals. Future write tools must be added individually with explicit schemas, Workspace/Project ownership checks, idempotency, audit records, and human approval where they alter canonical content, media, accounts, or publication state. Never expose generic `bridge.dispatch` as an MCP tool.

Cybara inference is a separate action from reading CS data. Do not send a chat request until an eligible provider/model is configured, the user has opted into that provider, and cost/quota status is known. No paid fallback is allowed.

## Verification state

- Source added: stdio JSON-RPC initialize, ping, tools/list, tools/call, notification handling, parse-error responses, and bounded 2 MiB input frames. Notifications without IDs are consumed without a response; invalid null/boolean IDs are rejected.
- Initialization requires `params.protocolVersion`; the server currently advertises MCP `2024-11-05` for compatibility. It does not claim support for newer protocol revisions.
- Source added: five read-only tools and mandatory per-process Workspace/Project allowlist.
- Source hardened: each tool call rejects unknown argument keys, empty/oversized Workspace and Project IDs, invalid enum values, and invalid search/instruction lengths before reading project data. Tool schemas and server-side validation are both enforced.
- Source added: `csnext-mcp` package entry point and unit-test definitions for initialization, catalog, scope denial, context retrieval, absence of mutation tools, strict argument validation (including malformed filter types), explicit Workspace data-root configuration, unknown-method handling, and an end-to-end stdio subprocess round trip (initialize → tools/list → cs.get_context).
- NOT VERIFIED: Python tests have not been executed. Input framing and malformed-JSON behavior are source-level changes only until exercised in the target runtime.
- NOT VERIFIED: Cybara has not launched this MCP child process; registration, tool discovery, and real agent tool invocation have not been exercised.
- NOT VERIFIED: Android Debian/PRoot runtime, child Python import-path setup, provider chat, or 4 GB resource behavior.

## Upstream interface basis

- Cybara API reference: `POST /api/mcp/servers` accepts `name`, `command`, and `args`; `GET /api/mcp/tools` lists tools ([official API reference](https://github.com/metaspartan/cybara/blob/main/docs/api.md)).
- Cybara CLI reference documents external MCP server management and stdio JSON-RPC behavior ([official CLI reference](https://github.com/metaspartan/cybara/blob/main/docs/cli.md)).
- Cybara documents that external MCP servers are consumed by the gateway and their tools are exposed to agents.
- Cybara chat uses `POST /api/chat` with `message`, optional `sessionId`, and optional `agentId`; do not confuse the chat endpoint with MCP tool registration.