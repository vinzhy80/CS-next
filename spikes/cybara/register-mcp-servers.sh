#!/usr/bin/env bash
set -Eeuo pipefail

# Register (or update), start, and verify the CS-next MCP servers in a running
# Cybara gateway:
#   - cs-next-project (engine.cs_mcp_server, 9 scoped cs.* tools)
#   - cs-next-extensions (engine.cybara_extensions_mcp, skill/MCP registry
#     search, local skill save, and optional install tools)
#
# Required:
#   CYBARA_API_KEY        Gateway bearer key (not a provider key)
#   CS_WORKSPACES_DIR     Absolute CS Workspace data directory (no whitespace)
#   CS_ALLOW_SCOPE        WORKSPACE_UUID:PROJECT_UUID allowlist for cs_mcp_server
#   CYBARA_GATEWAY_KEY_FILE  Absolute gateway key file readable by the MCP child
#
# Optional:
#   CYBARA_GATEWAY_URL      Loopback gateway URL (default http://127.0.0.1:4269)
#   CYBARA_TEST_PORT        Gateway port when CYBARA_GATEWAY_URL is not set
#   CYBARA_EXTENSION_INSTALL  1 (default) exposes agent install tools;
#                             0 exposes only read-only extension search/list tools
#   CS_MCP_PYTHON           Python command (default python3)
#
# The gateway must run with the CS-next `engine` package importable (for
# example from the repository root or a pip-installed package).

: "${CYBARA_API_KEY:?Set CYBARA_API_KEY to the Cybara gateway key}"
: "${CS_WORKSPACES_DIR:?Set CS_WORKSPACES_DIR to the absolute CS Workspace data directory}"
: "${CS_ALLOW_SCOPE:?Set CS_ALLOW_SCOPE to WORKSPACE_UUID:PROJECT_UUID}"
: "${CYBARA_GATEWAY_KEY_FILE:?Set CYBARA_GATEWAY_KEY_FILE to the absolute gateway key file}"

BASE="${CYBARA_GATEWAY_URL:-http://127.0.0.1:${CYBARA_TEST_PORT:-4269}}"
if [[ ! "$BASE" =~ ^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$ ]]; then
  echo "CYBARA_GATEWAY_URL must be a loopback http URL such as http://127.0.0.1:4269" >&2
  exit 2
fi

for tool in curl jq; do
  command -v "$tool" >/dev/null 2>&1 || { echo "$tool is required" >&2; exit 2; }
done

WORKSPACES_DIR="$CS_WORKSPACES_DIR"
KEY_FILE="$CYBARA_GATEWAY_KEY_FILE"
ALLOW_INSTALL="${CYBARA_EXTENSION_INSTALL:-1}"
PYTHON_BIN="${CS_MCP_PYTHON:-python3}"

[[ "$WORKSPACES_DIR" = /* && -d "$WORKSPACES_DIR" && ! -L "$WORKSPACES_DIR" ]] || {
  echo "CS_WORKSPACES_DIR must be an existing, non-symlink absolute directory" >&2
  exit 2
}
[[ "$WORKSPACES_DIR" != *[[:space:]]* ]] || {
  echo "CS_WORKSPACES_DIR must not contain whitespace (Cybara MCP args are one string)" >&2
  exit 2
}
if [[ ! "$CS_ALLOW_SCOPE" =~ ^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$ ]]; then
  echo "CS_ALLOW_SCOPE must be WORKSPACE_UUID:PROJECT_UUID" >&2
  exit 2
fi
[[ "$KEY_FILE" = /* && -f "$KEY_FILE" && ! -L "$KEY_FILE" && -r "$KEY_FILE" ]] || {
  echo "CYBARA_GATEWAY_KEY_FILE must be an existing, non-symlink, readable absolute file" >&2
  exit 2
}
[[ "$KEY_FILE" != *[[:space:]]* ]] || {
  echo "CYBARA_GATEWAY_KEY_FILE must not contain whitespace" >&2
  exit 2
}
[[ "$ALLOW_INSTALL" == "0" || "$ALLOW_INSTALL" == "1" ]] || {
  echo "CYBARA_EXTENSION_INSTALL must be 0 or 1" >&2
  exit 2
}
[[ "$PYTHON_BIN" != *$'\n'* ]] || { echo "CS_MCP_PYTHON must be one command line" >&2; exit 2; }

AUTH=(-H "Authorization: Bearer $CYBARA_API_KEY")
JSON=(-H "Content-Type: application/json")
TMP="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-mcp-register.XXXXXX")"
cleanup() {
  find "$TMP" -type f -exec sh -c 'for f do : > "$f"; done' sh {} + 2>/dev/null || true
  rm -rf "$TMP"
}
trap cleanup EXIT

request() {
  local method="$1" path="$2" body_file="${3:-}" output="$4"
  local args=(-sS -X "$method" "${AUTH[@]}" "${JSON[@]}" -o "$output" -w '%{http_code}')
  [[ -z "$body_file" ]] || args+=(--data-binary "@$body_file")
  local status
  status="$(curl "${args[@]}" "$BASE$path")" || {
    echo "FAIL: request transport error: $method $path" >&2
    return 1
  }
  REQUEST_STATUS="$status"
}

fail_http() {
  local method="$1" path="$2" output="$3"
  echo "FAIL: $method $path returned HTTP $REQUEST_STATUS" >&2
  jq -c '{error: (.error // .message // "request failed")}' "$output" >&2 2>/dev/null || true
  exit 1
}

upsert_server() {
  local name="$1" command="$2" args="$3" expected_tools="$4"
  local payload="$TMP/server.json" list="$TMP/servers.json" created="$TMP/created.json" start="$TMP/start.json"
  jq -n --arg name "$name" --arg command "$command" --arg args "$args" \
    '{name:$name,command:$command,args:$args,enabled:true}' >"$payload"

  request GET /api/mcp/servers "" "$list"
  if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http GET /api/mcp/servers "$list"; fi
  local id
  id="$(jq -r --arg name "$name" '(if type == "array" then . else (.servers // .) end)[]? | select(.name == $name or ($name == "cs-next-project" and .name == "cs-next-project-readonly")) | .id' "$list" | head -n 1)"

  if [[ -n "$id" && "$id" != "null" ]]; then
    request PUT "/api/mcp/$id" "$payload" "$created"
    if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http PUT "/api/mcp/$id" "$created"; fi
    jq -e '.success == true' "$created" >/dev/null || { echo "FAIL: update returned success=false for $name" >&2; exit 1; }
    request POST "/api/mcp/$id/restart" "" "$start"
    if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http POST "/api/mcp/$id/restart" "$start"; fi
    jq -e '.success == true' "$start" >/dev/null || { echo "FAIL: restart failed for $name" >&2; jq -c . "$start" >&2; exit 1; }
    SERVER_ACTION="updated"
  else
    request POST /api/mcp/servers "$payload" "$created"
    if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http POST /api/mcp/servers "$created"; fi
    id="$(jq -r '.id // .server.id // empty' "$created")"
    [[ -n "$id" && "$id" != "null" ]] || { echo "FAIL: Cybara did not return an MCP server ID for $name" >&2; exit 1; }
    request POST "/api/mcp/$id/start" "" "$start"
    if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http POST "/api/mcp/$id/start" "$start"; fi
    jq -e '.success == true' "$start" >/dev/null || { echo "FAIL: start failed for $name" >&2; jq -c . "$start" >&2; exit 1; }
    SERVER_ACTION="created"
  fi

  local ready=0
  for _ in $(seq 1 40); do
    request GET /api/mcp/servers "" "$list"
    if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http GET /api/mcp/servers "$list"; fi
    if jq -e --arg id "$id" --argjson expected "$expected_tools" \
      '(if type == "array" then . else (.servers // .) end)[]? | select(.id == $id and .status == "running" and .toolCount == $expected)' \
      "$list" >/dev/null; then
      ready=1
      break
    fi
    sleep 0.25
  done
  if [[ "$ready" != "1" ]]; then
    echo "FAIL: MCP server $name did not reach status=running with toolCount=$expected_tools" >&2
    jq -c --arg id "$id" '(if type == "array" then . else (.servers // .) end)[]? | select(.id == $id)' "$list" >&2 || true
    exit 1
  fi
  jq -c --arg id "$id" \
    '(if type == "array" then . else (.servers // .) end)[]? | select(.id == $id) | {id,name,status,toolCount,transport}' \
    "$list"
  LAST_SERVER_ID="$id"
  LAST_SERVER_ACTION="$SERVER_ACTION"
}

CS_ARGS="-m engine.cs_mcp_server --workspaces-dir $WORKSPACES_DIR --allow-scope $CS_ALLOW_SCOPE"
EXT_ARGS="-m engine.cybara_extensions_mcp --gateway-url $BASE --gateway-key-file $KEY_FILE"
if [[ "$ALLOW_INSTALL" == "1" ]]; then
  EXT_ARGS+=" --allow-install"
  EXT_TOOLS=6
else
  EXT_TOOLS=3
fi

echo "Registering cs-next-project…"
upsert_server "cs-next-project" "$PYTHON_BIN" "$CS_ARGS" 9
echo "PASS: cs-next-project $LAST_SERVER_ACTION id=$LAST_SERVER_ID"
echo "Registering cs-next-extensions…"
upsert_server "cs-next-extensions" "$PYTHON_BIN" "$EXT_ARGS" "$EXT_TOOLS"
echo "PASS: cs-next-extensions $LAST_SERVER_ACTION id=$LAST_SERVER_ID"

request GET /api/mcp/tools "" "$TMP/tools.json"
if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http GET /api/mcp/tools "$TMP/tools.json"; fi
echo "MCP tools:"
jq -r '.[].name' "$TMP/tools.json"
echo "PASS: CS MCP servers registered and running"
echo "extension_install=$([[ "$ALLOW_INSTALL" == "1" ]] && echo enabled || echo disabled)"
