# Cybara Feature Selection for CS-next

> **Current interpretation (25 Dec 2026):** Cybara remains selected; this file is a feature-scope record, not a new platform-selection decision. The diagnostic gateway/provider/MCP path has since been proven on the target Android device (.agent4). Adopted features are not automatically product-complete: each remains bounded by the current source inventory and its own acceptance evidence.

**Date:** 2026-12-21
**Source checked:** Cybara v1.0.2628 docs already fetched for the smoke test:
`/tmp/cybara/api.md` (API reference) and `/tmp/cybara/configuration.md` (runtime config, provider, approval, wallet, hooks).
**Rule:** only the features below are adopted. A listed "Adopted" feature still needs live evidence before it is reported as working in CS-next.

## Product fit

CS-next is a Content Studio. Its users work with Workspace/DNA, Project briefs, Research with evidence and human review, Concept/Script/Scene Plan, media, Content records, and human-approved publication handoff. Cybara owns agent execution and model inference only. CS-next owns canonical Workspace/Project/Content data and approvals.

Therefore:

- Adopt features that help agent execution, cost control, and operator approval.
- Do not adopt features that create a second product UI, a second scheduler, a second memory store for canonical data, or any financial action.
- Keep wallet, messaging channels, browser control, code execution, and terminal disabled on Android.

## Selection

| Cybara feature | Decision | Why | CS-next boundary / next step |
|---|---|---|---|
| Providers + model discovery (`/api/providers`, `/api/providers/:id/models`) | **Adopted (in use)** | Kilo, Groq, OpenRouter, Google, Z.AI free access; model catalog checked before registration. | Registration script already uses it. Never store provider keys in CS data. |
| Session Plan + todo tool | **Adopted (in use)** | Persisted plan and tool call proven on Kilo anonymous smoke. | Map a CS Job to one Cybara session. |
| MCP servers (CS MCP tools + extension manager) | **Adopted (in use)** | CS MCP discovery/read-only `cs.*` tool calls and the `cs-next-extensions` MCP server are proven on Linux x86_64. The extension server lets the agent list/search skills and MCP registries, save local skills, and (when the operator enables it) install skills/MCP servers. | Keep CS domain tools read-only. Registry installs are operator-gated with `--allow-install`, require an audited tool call, use `trustedAction=true` only for MCP installs, and keep the gateway key in a mode-600 file. |
| Tool approval (`tool_approval_mode: ask`, `/api/tools/approvals`) | **Adopted (policy)** | Matches CS-next rule: user approves export, publish, and writes. | Apply `ask` mode to the persistent Android gateway; CS UI must show pending approvals. |
| Dangerous tool policy (`dangerous_tool_policy`) and web URL policy (`web_tool_url_policy`) | **Adopted (policy)** | Blocks exec, git, wallet, browser, computer_use, execute_code by default; limits web fetches. | Set block mode and allowlist on Android. Research uses CS `source_capture` with its own SSRF guard. |
| Agent roles / Bots role presets (`/api/bots/roles`: researcher, writer, planner, social, ...) | **Adopted (next)** | Matches Content Studio roles without building a second UI. | Create bots programmatically per role; show them inside CS screens, not in a Cybara chat UI. |
| Router config (`/api/router/config`): weighted, round-robin, lowest cost, priority | **Adopted (limited)** | Useful for free-tier limits and cost control across providers. | No silent paid fallback. Only explicitly configured free/approved models may be routes. |
| Provider plan monitoring (`/api/provider-plans/*`) | **Adopted (limited)** | Shows token/spend use against plan limits. | Read-only display in operator view; do not auto-upgrade to a paid plan. |
| Metrics (`/api/metrics/*`) | **Adopted (limited)** | Token, provider, model, tool usage for cost and debugging. | Read-only operator display; no analytics upload. |
| Group Rooms (round_robin, mention_only, parallel, moderated) and MoA router setting | **Later** | Strong fit for multi-agent review (researcher + writer + fact-checker + planner). | Enable only after single-agent path works on the Android device. Bound `max_rounds`. |
| Subagents (`/api/subagents/*`) | **Later** | Parallel research and drafting. | Bound count and timeout; no broad tool access for subagents. |
| Memory (`/api/memory`, workspace indexer, local embeddings) | **Limited** | Agent scratch memory is useful. Workspace canonical records already live in CS-next. | Do not copy Workspace/DNA/Project data into Cybara memory as a second source of truth. Keep lexical indexer; local embedding model is optional and RAM-heavy on phone, so skip by default. |
| Skills (`/api/skills/*`, `self_improving_skills_enabled`) | **Adopted (limited, owner decision 2026-12-22)** | Reusable procedures (for example "build content brief from script"). The agent can recommend needed skills/MCP servers from registry search and save/install them itself when `cs-next-extensions` is started with `--allow-install`. | Local skills stay under Cybara's app-private home. Installs are audited in `extension-audit.jsonl` (mode 600). `extensions.save_skill` writes valid YAML frontmatter because the pinned Cybara `skill_save` tool writes invalid SKILL.md for plain markdown. Registry installs add third-party code; the operator can turn the install tools off with `CYBARA_EXTENSION_INSTALL=0`. |
| Filesystem checkpoints (`/api/checkpoints`) | **No** | CS-next owns content files and approvals; Cybara does not need to mutate the CS data tree. | Keep Cybara workspace separate from canonical CS data. |
| Tasks / cron (`/api/tasks/*`) | **No** | CS-next already has Jobs, leases, and a bounded worker. Two schedulers would conflict. | Keep CS worker as the only scheduler. |
| Terminal (`/api/terminal/ws`, `--enable-terminal`) | **No** | Not needed for content workflows; high risk. | Do not enable on Android. |
| Browser control and live preview (`/api/browser/*`) | **No** | Research capture already has a bounded HTTP adapter with SSRF protection. | Keep disabled on Android. |
| `execute_code` and code sandbox (`sandbox_runtime`) | **No** | No product need; sandbox providers (podman/docker/remote) are not available on the phone. | Keep disabled. |
| Computer use (`computer_use`) | **No** | Desktop driver is not part of the Android runtime. | Keep disabled. |
| Channels (`/api/channels/*`: Telegram, Discord, Slack, WhatsApp, Signal, ...) | **No** | CS app is the user interface. Messaging bots expand attack surface and are outside product scope. | Add none. |
| Speech TTS/STT (`/api/speech/*`) | **Later** | Could help script narration or voiceover. | Defer. Cloud TTS/STT may cost money and local Kokoro adds RAM load on the phone. |
| LSP (`/api/lsp/*`) | **No** | For code editing, not content production. | Do not install. |
| Shell hooks and transform hooks | **No** | Powerful but adds config surface not needed for the first device release. | Use Cybara built-in approval and URL policy instead. |
| Wallet and crypto (`/api/wallet/*`, BIP39, swaps, x402) | **Never** | Out of scope for a Content Studio. Financial risk. | Disable agent wallet access and create no wallet. |
| Provider account pools and per-account key rotation | **Later** | May help with free-tier rate limits on multiple free accounts. | Only if the user supplies multiple free accounts; never rotate into paid keys. |
| Anthropic prompt caching | **No** | Anthropic is paid and not an approved provider. | Do not configure. |

## Baseline Android gateway policy

When the Android foreground service and provider picker are connected, the persistent gateway should start with:

- `tool_approval_mode`: `ask`
- `dangerous_tool_policy`: enabled, mode `block`
- `web_tool_url_policy`: enabled with an explicit small allowlist if web tools are ever needed; otherwise web tools stay off
- `self_improving_skills_enabled`: `true` (owner decision 2026-12-22: the agent may save local reusable procedures; dangerous tools remain blocked and installs remain audited)
- No wallet created; agent wallet access off
- No channels, no terminal, no browser, no `computer_use`, no `execute_code`

Applied by `spikes/cybara/apply-gateway-policy.sh` (invoked on Android through `spikes/android-runtime/run-debian-apply-gateway-policy.sh` and the "Apply security policy to Cybara" button). The script sets `tool_approval_mode`, `dangerous_tool_policy`, `web_tool_url_policy`, `self_improving_skills_enabled=true`, and `wallet_agent_access_enabled=false` through `PUT /api/config`, then also calls `PUT /api/wallet/agent-access` with `{"enabled":false}` and verifies the result with `GET /api/config`. Tested on the disposable Linux x86_64 gateway with `spikes/cybara/test-gateway-policy.sh` and 2026-12-22 with `spikes/cybara/test-extensions-contract.sh`: first apply, idempotent re-apply, persistence across gateway restart, and `skill_save` visibility passed. In the pinned Linux CLI build the wallet endpoint returns HTTP 500 because `secp256k1.wasm` is not bundled; the script records that as "wallet module unavailable" and still requires `wallet_agent_access_enabled=false`. Wallet behavior on the ARM64 Debian/Android build is NOT VERIFIED.
