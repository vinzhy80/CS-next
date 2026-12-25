#!/usr/bin/env bash
set -Eeuo pipefail

# Disposable Linux gateway contract test for Cybara MCP/skill extensibility:
#   - baseline policy enables agent skill_save while keeping dangerous tools blocked
#   - cs-next-project and cs-next-extensions MCP servers register and run
#   - the extension MCP tools are discovered and expose live registry search
#   - the agent can save its own local skill and an operator-created skill is visible
#   - extension install calls are audited; invalid installs fail truthfully
#   - one live registry skill install succeeds and is visible and audited
#   - one live registry MCP install succeeds and is registered and audited
#
# Usage:
#   CYBARA_BIN=/abs/path/cybara CYBARA_RESOURCE_DIR=/path/to/resources \
#     bash spikes/cybara/test-extensions-contract.sh
#
# The gateway runs from the repository root so the MCP children can import engine.

BIN="${CYBARA_BIN:-}"
RESOURCES="${CYBARA_RESOURCE_DIR:-}"
PORT="${CYBARA_TEST_PORT:-4300}"
if [[ -z "$BIN" || ! -x "$BIN" ]]; then
  echo "CYBARA_BIN must point to an executable Cybara sidecar" >&2
  exit 2
fi
if [[ -z "$RESOURCES" ]]; then
  RESOURCES="$(cd "$(dirname "$BIN")" && pwd)"
fi
if [[ ! -d "$RESOURCES" ]]; then
  echo "CYBARA_RESOURCE_DIR does not exist: $RESOURCES" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$REPO_ROOT"

for tool in curl jq python3; do
  command -v "$tool" >/dev/null 2>&1 || { echo "$tool is required" >&2; exit 2; }
done

ROOT="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-ext-test.XXXXXX")"
export HOME="$ROOT/home"
export CYBARA_HOME="$ROOT/home/.cybara"
export CYBARA_RESOURCE_DIR="$RESOURCES"
export CYBARA_HOST=127.0.0.1
export PORT
export NODE_ENV=production
export CYBARA_REQUIRE_AUTH=1
export CYBARA_API_KEY="${CYBARA_API_KEY:-$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')}"
WORKSPACES="$ROOT/workspaces"
export CSNEXT_WORKSPACES_DIR="$WORKSPACES"
mkdir -p "$HOME" "$CYBARA_HOME" "$WORKSPACES"
KEY_FILE="$ROOT/gateway_key"
(umask 077; printf '%s' "$CYBARA_API_KEY" >"$KEY_FILE")
chmod 600 "$KEY_FILE"

PID=""
BASE="http://127.0.0.1:${PORT}"
LOG="$ROOT/gateway.log"
cleanup() {
  if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
    kill -TERM "$PID" 2>/dev/null || true
    wait "$PID" 2>/dev/null || true
  fi
  if [[ "${KEEP_CYBARA_EXT_TEST_FILES:-0}" == "1" ]]; then
    echo "Extension contract test files retained at: $ROOT"
  else
    rm -rf "$ROOT"
  fi
}
trap cleanup EXIT

fail() {
  echo "FAIL: $*" >&2
  echo "--- gateway log ---" >&2
  tail -n 80 "$LOG" >&2 2>/dev/null || true
  exit 1
}

start_gateway() {
  "$BIN" >>"$LOG" 2>&1 &
  PID=$!
  for _ in $(seq 1 60); do
    if ! kill -0 "$PID" 2>/dev/null; then
      fail "gateway exited before becoming healthy"
    fi
    if curl --silent --show-error --fail \
      -H "Authorization: Bearer $CYBARA_API_KEY" \
      "$BASE/api/health" >/dev/null 2>&1; then
      return 0
    fi
    sleep 0.5
  done
  fail "gateway did not become healthy within 30 seconds"
}

stop_gateway() {
  kill -TERM "$PID" 2>/dev/null || fail "could not send SIGTERM to gateway"
  for _ in $(seq 1 40); do
    if ! kill -0 "$PID" 2>/dev/null; then
      wait "$PID" || true
      PID=""
      return 0
    fi
    sleep 0.25
  done
  kill -KILL "$PID" 2>/dev/null || true
  wait "$PID" 2>/dev/null || true
  PID=""
  fail "gateway did not stop after SIGTERM"
}

AUTH=(-H "Authorization: Bearer $CYBARA_API_KEY")
JSON=(-H "Content-Type: application/json")
export CYBARA_GATEWAY_URL="$BASE"

python3 - "$ROOT" <<'PY'
import json
import sys
from pathlib import Path

from engine.projects import create_project
from engine.references import create_reference
from engine.research import create_research_item
from engine.workspaces import create_workspace

root = Path(sys.argv[1])
workspace = create_workspace("Extension Probe Workspace", dna={"brand_name": "CSNEXT_EXT_DNA"})
project = create_project(workspace["id"], "Extension Probe Project")
reference = create_reference(workspace["id"], project["id"], "Probe source")
create_research_item(
    workspace["id"], project["id"], "CSNEXT_EXT_CLAIM_MARKER claim",
    reference_ids=[reference["id"]], verdict="supported",
)
(root / "ids.json").write_text(json.dumps({
    "workspace_id": workspace["id"],
    "project_id": project["id"],
}))
PY

start_gateway

# 1. Baseline policy enables agent skill_save and keeps the rest of the policy.
bash "$SCRIPT_DIR/apply-gateway-policy.sh" || fail "baseline policy application failed"
curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/config" >"$ROOT/config.json" \
  || fail "GET /api/config failed"
jq -e '.self_improving_skills_enabled == true and .tool_approval_mode == "ask" and .dangerous_tool_policy.enabled == true and .dangerous_tool_policy.mode == "block"' \
  "$ROOT/config.json" >/dev/null || fail "baseline policy config mismatch"
curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/tools" >"$ROOT/tools.json" \
  || fail "GET /api/tools failed"
jq -e '.[] | select(.name == "skill_save")' "$ROOT/tools.json" >/dev/null \
  || fail "skill_save is not enabled after policy apply"
echo "PASS: policy enables skill_save while dangerous tools remain blocked"

# 2. Register both CS MCP servers.
WS="$(jq -r .workspace_id "$ROOT/ids.json")"
PR="$(jq -r .project_id "$ROOT/ids.json")"
CS_ALLOW_SCOPE="$WS:$PR" \
CS_WORKSPACES_DIR="$WORKSPACES" \
CYBARA_GATEWAY_URL="$BASE" \
CYBARA_API_KEY="$CYBARA_API_KEY" \
CYBARA_GATEWAY_KEY_FILE="$KEY_FILE" \
CYBARA_EXTENSION_INSTALL=1 \
  bash "$SCRIPT_DIR/register-mcp-servers.sh" || fail "MCP server registration failed"
echo "PASS: CS MCP servers registered"

curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/mcp/servers" >"$ROOT/servers.json" \
  || fail "GET /api/mcp/servers failed"
jq -e '([.[] | select(.name == "cs-next-project" and .status == "running" and .toolCount == 17)] | length == 1) and ([.[] | select(.name == "cs-next-extensions" and .status == "running" and .toolCount == 6)] | length == 1)' \
  "$ROOT/servers.json" >/dev/null || fail "expected CS server with five tools and extensions server with six tools"
EXT_ID="$(jq -r '.[] | select(.name == "cs-next-extensions") | .id' "$ROOT/servers.json")"
CS_ID="$(jq -r '.[] | select(.name == "cs-next-project") | .id' "$ROOT/servers.json")"
echo "PASS: both MCP servers running (cs=$CS_ID extensions=$EXT_ID)"

curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/mcp/tools" >"$ROOT/mcp-tools.json" \
  || fail "GET /api/mcp/tools failed"
EXPECTED_CS="cs.add_research_evidence cs.analyze_reference_text cs.capture_research_source cs.create_research_claim cs.get_context cs.inspect_reference_media cs.list_artifacts cs.list_gallery cs.list_references cs.list_research cs.prepare_creative_pattern_synthesis cs.prepare_creative_treatment cs.save_creative_artifact cs.save_creative_patterns cs.save_creative_treatment cs.save_reference_media_analysis cs.search_media "
EXPECTED_EXT="extensions.install_mcp extensions.install_skill extensions.list_installed extensions.save_skill extensions.search_mcp extensions.search_skills "
CS_TOOLS="$(jq -r --arg prefix "mcp_${CS_ID:0:8}_" '.[] | select(.name | startswith($prefix)) | .name | sub("^mcp_[0-9a-f]{8}_"; "")' "$ROOT/mcp-tools.json" | sort | tr '\n' ' ')"
EXT_TOOLS="$(jq -r --arg prefix "mcp_${EXT_ID:0:8}_" '.[] | select(.name | startswith($prefix)) | .name | sub("^mcp_[0-9a-f]{8}_"; "")' "$ROOT/mcp-tools.json" | sort | tr '\n' ' ')"
[[ "$CS_TOOLS" == "$EXPECTED_CS" ]] || fail "unexpected CS MCP tools: $CS_TOOLS"
[[ "$EXT_TOOLS" == "$EXPECTED_EXT" ]] || fail "unexpected extension MCP tools: $EXT_TOOLS"
echo "PASS: MCP discovery exposes CS read-only tools and extension management tools"
jq -r '.[] | .name' "$ROOT/mcp-tools.json"

call_extension() {
  local tool="$1" args_file="$2" output="$3"
  jq -n --arg tool "$tool" --slurpfile args "$args_file" '{tool:$tool,args:$args[0]}' >"$ROOT/ext-call.json"
  curl --silent --show-error --fail -X POST "${AUTH[@]}" "${JSON[@]}" \
    --data-binary @"$ROOT/ext-call.json" "$BASE/api/mcp/$EXT_ID/call" >"$output" \
    || fail "extension MCP call $tool failed"
}

# 3. Agent-facing extension tools work.
printf '{}' >"$ROOT/args-empty.json"
call_extension "extensions.list_installed" "$ROOT/args-empty.json" "$ROOT/list-installed.json"
jq -e '.isError == false' "$ROOT/list-installed.json" >/dev/null || fail "extensions.list_installed failed"
jq -r '.content[0].text' "$ROOT/list-installed.json" | jq -e '.install_enabled == true and (.mcp_servers | length) >= 2 and (.skills | length) >= 1' >/dev/null \
  || fail "extensions.list_installed payload mismatch"
echo "PASS: extensions.list_installed reports MCP servers and skills"

jq -n '{query:"content",limit:2}' >"$ROOT/args-search-skills.json"
call_extension "extensions.search_skills" "$ROOT/args-search-skills.json" "$ROOT/search-skills.json"
jq -e '.isError == false' "$ROOT/search-skills.json" >/dev/null || fail "extensions.search_skills failed"
jq -r '.content[0].text' "$ROOT/search-skills.json" | jq -e '(.skills | length) >= 1' >/dev/null \
  || fail "extensions.search_skills returned no results"
echo "PASS: extensions.search_skills returned live registry results"
jq -r '.content[0].text' "$ROOT/search-skills.json" | jq -c '{skills: [.skills[:2][] | {slug, registry, name}]}'

jq -n '{query:"youtube"}' >"$ROOT/args-search-mcp.json"
call_extension "extensions.search_mcp" "$ROOT/args-search-mcp.json" "$ROOT/search-mcp.json"
jq -e '.isError == false' "$ROOT/search-mcp.json" >/dev/null || fail "extensions.search_mcp failed"
jq -r '.content[0].text' "$ROOT/search-mcp.json" | jq -e '(.items | length) >= 1' >/dev/null \
  || fail "extensions.search_mcp returned no results"
echo "PASS: extensions.search_mcp returned live registry results"
jq -r '.content[0].text' "$ROOT/search-mcp.json" | jq -c '{items: [.items[:2][] | {id, registry, package}]}'

# 4. AI can save its own local skill (extensions.save_skill adds required frontmatter).
jq -n '{name:"CS Content Brief Helper",description:"Probe skill saved by the agent tool",content:"# CS Content Brief Helper\nSteps for a content brief."}' \
  >"$ROOT/args-save-skill.json"
call_extension "extensions.save_skill" "$ROOT/args-save-skill.json" "$ROOT/save-skill.json"
jq -e '.isError == false' "$ROOT/save-skill.json" >/dev/null || fail "extensions.save_skill failed"
curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/skills/status" >"$ROOT/skills-status.json" \
  || fail "GET /api/skills/status failed"
jq -e '.skills[] | select(.name == "cs-content-brief-helper")' "$ROOT/skills-status.json" >/dev/null \
  || fail "agent-saved skill is not visible in skills/status"
echo "PASS: agent saved its own local skill via extensions.save_skill and it is visible"

# Built-in skill_save is enabled by policy, but the pinned Cybara build only
# writes a valid SKILL.md when the caller includes YAML frontmatter.
jq -n '{name:"skill_save",args:{name:"Skill Save Probe",description:"Probe built-in skill_save with frontmatter",content:"---\nname: skill-save-probe\ndescription: Probe built-in skill_save with frontmatter\n---\n# Skill Save Probe\nSteps."}}' \
  >"$ROOT/skill-save.json"
curl --silent --show-error --fail -X POST "${AUTH[@]}" "${JSON[@]}" \
  --data-binary @"$ROOT/skill-save.json" "$BASE/api/tools/execute" >"$ROOT/skill-save-result.json" \
  || fail "skill_save tool execute failed"
jq -e '.success == true' "$ROOT/skill-save-result.json" >/dev/null || fail "skill_save did not report success"
curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/skills/status" >"$ROOT/skills-status.json" \
  || fail "GET /api/skills/status failed after skill_save"
jq -e '.skills[] | select(.name == "skill-save-probe")' "$ROOT/skills-status.json" >/dev/null \
  || fail "built-in skill_save result is not visible in skills/status"
echo "PASS: built-in skill_save works when the content includes YAML frontmatter"

# 5. Install attempts are audited; an invalid install fails truthfully.
jq -n '{slug:"definitely-not-a-real-skill-csnext",registry:"clawhub"}' >"$ROOT/args-install-skill.json"
call_extension "extensions.install_skill" "$ROOT/args-install-skill.json" "$ROOT/install-skill.json"
jq -e '.isError == true' "$ROOT/install-skill.json" >/dev/null || fail "invalid skill install should fail"
[[ -s "$ROOT/extension-audit.jsonl" ]] || fail "extension audit log was not written"
jq -e -s '([.[] | select(.event == "install_attempt" and .tool == "extensions.install_skill")] | length >= 1) and ([.[] | select(.event == "install_result" and (.outcome | startswith("error:")))] | length >= 1)' \
  "$ROOT/extension-audit.jsonl" >/dev/null || fail "audit log missing attempt/result records"
if grep -q "$CYBARA_API_KEY" "$ROOT/extension-audit.jsonl"; then
  fail "audit log contains the gateway key"
fi
echo "PASS: extension install attempts are audited and failures are truthful"
jq -c '{error: (.content[0].text[:160])}' "$ROOT/install-skill.json"

# 6. A live registry skill install succeeds through the extension manager.
jq -n '{slug:"tavily",registry:"clawhub"}' >"$ROOT/args-install-live.json"
call_extension "extensions.install_skill" "$ROOT/args-install-live.json" "$ROOT/install-live.json"
jq -e '.isError == false' "$ROOT/install-live.json" >/dev/null || fail "live skill install returned isError=true"
jq -r '.content[0].text' "$ROOT/install-live.json" | jq -e '.success == true and .slug == "tavily" and .registry == "clawhub"' >/dev/null \
  || fail "live skill install did not report success"
curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/skills/status" >"$ROOT/skills-status.json" \
  || fail "GET /api/skills/status failed after live install"
jq -e '.skills[] | select(.name == "tavily" and .source == "local" and .eligible == true and .disabled == false)' \
  "$ROOT/skills-status.json" >/dev/null || fail "installed skill is not visible and eligible"
[[ "$(stat -c '%a' "$ROOT/extension-audit.jsonl")" == "600" ]] || fail "extension audit log mode is not 600"
jq -e -s '([.[] | select(.event == "install_attempt" and .tool == "extensions.install_skill" and .args.slug == "tavily" and .args.registry == "clawhub" and .outcome == "started")] | length == 1) and ([.[] | select(.event == "install_result" and .tool == "extensions.install_skill" and .args.slug == "tavily" and .args.registry == "clawhub" and .outcome == "success")] | length == 1)' \
  "$ROOT/extension-audit.jsonl" >/dev/null || fail "audit log missing successful live install attempt/result records"
if grep -q "$CYBARA_API_KEY" "$ROOT/extension-audit.jsonl"; then
  fail "audit log contains the gateway key after live install"
fi
echo "PASS: live registry skill install succeeded, is visible, and is audited"
jq -r '.content[0].text' "$ROOT/install-live.json" | jq -c .
jq -e -s '[.[] | select(.args.slug == "tavily") | {event, tool, args, outcome}]' "$ROOT/extension-audit.jsonl"

# 7. A live registry MCP install succeeds through the extension manager.
jq -n '{package:"@modelcontextprotocol/server-filesystem"}' >"$ROOT/args-install-mcp-live.json"
call_extension "extensions.install_mcp" "$ROOT/args-install-mcp-live.json" "$ROOT/install-mcp-live.json"
jq -e '.isError == false' "$ROOT/install-mcp-live.json" >/dev/null || fail "live MCP install returned isError=true"
jq -r '.content[0].text' "$ROOT/install-mcp-live.json" \
  | jq -e '.success == true and (.server_id | test("^[0-9a-f-]{36}$"))' >/dev/null \
  || fail "live MCP install did not report success with a server ID"
SERVER_ID="$(jq -r '.content[0].text' "$ROOT/install-mcp-live.json" | jq -r '.server_id')"
curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/mcp/servers" >"$ROOT/servers.json" \
  || fail "GET /api/mcp/servers failed after live MCP install"
jq -e --arg id "$SERVER_ID" '.[] | select(.id == $id and .name == "Filesystem" and .transport == "stdio")' \
  "$ROOT/servers.json" >/dev/null || fail "installed MCP server is not registered"
jq -e -s '([.[] | select(.event == "install_attempt" and .tool == "extensions.install_mcp" and .args.id == null and .args.package == "@modelcontextprotocol/server-filesystem" and .outcome == "started")] | length == 1) and ([.[] | select(.event == "install_result" and .tool == "extensions.install_mcp" and .args.id == null and .args.package == "@modelcontextprotocol/server-filesystem" and .outcome == "success")] | length == 1)' \
  "$ROOT/extension-audit.jsonl" >/dev/null || fail "audit log missing successful live MCP install attempt/result records"
if grep -q "$CYBARA_API_KEY" "$ROOT/extension-audit.jsonl"; then
  fail "audit log contains the gateway key after live MCP install"
fi
echo "PASS: live registry MCP install succeeded, is registered, and is audited"
jq -r '.content[0].text' "$ROOT/install-mcp-live.json" | jq -c .
jq -e -s '[.[] | select(.tool == "extensions.install_mcp") | {event, tool, args, outcome}]' "$ROOT/extension-audit.jsonl"

# 8. Operator CLI can create a local content skill.
cat >"$ROOT/content-skill.md" <<'MD'
---
name: cs-content-brief
description: Build a CS-next content brief from Workspace DNA and Project brief.
---

# CS Content Brief

1. Read the Workspace DNA and Project brief.
2. List research claims with evidence status.
3. Draft the brief with open questions.
MD
CYBARA_GATEWAY_URL="$BASE" CYBARA_API_KEY="$CYBARA_API_KEY" \
  bash "$SCRIPT_DIR/manage-extensions.sh" create-skill "CS Content Brief" "$ROOT/content-skill.md" "Content workflow helper" \
  >"$ROOT/create-skill-result.json" || fail "manage-extensions.sh create-skill failed"
jq -e '.name == "CS Content Brief" or .name == "cs-content-brief"' <(head -n 1 "$ROOT/create-skill-result.json") >/dev/null \
  || fail "create-skill output mismatch"
curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/skills/status" >"$ROOT/skills-status.json" \
  || fail "GET /api/skills/status failed after create-skill"
jq -e '.skills[] | select(.name == "cs-content-brief")' "$ROOT/skills-status.json" >/dev/null \
  || fail "operator-created local skill is not visible"
echo "PASS: operator can add a local content skill and it is visible"
CYBARA_GATEWAY_URL="$BASE" CYBARA_API_KEY="$CYBARA_API_KEY" \
  bash "$SCRIPT_DIR/manage-extensions.sh" list >/dev/null || fail "manage-extensions.sh list failed"
echo "PASS: manage-extensions.sh list works"

stop_gateway
echo "PASS: Cybara MCP/skill extensibility contract verified on disposable Linux gateway"
