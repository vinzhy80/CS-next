#!/usr/bin/env bash
set -Eeuo pipefail

# Apply the CS-next baseline security policy to an existing Cybara gateway.
# Idempotent: safe to run on every gateway start or settings change.
#
# Policy:
#   - tool_approval_mode: ask
#   - dangerous_tool_policy: enabled, mode block
#   - web_tool_url_policy: enabled, empty fetch/search allowlists (web tools deny by default)
#   - self_improving_skills_enabled: true (agent may save local reusable SKILL.md
#     procedures; executable/dangerous tools stay blocked)
#   - wallet_agent_access_enabled: false (no wallet created, agent wallet access off)
#
# Required:
#   CYBARA_API_KEY       Gateway bearer key (not a provider key)
#
# Optional:
#   CYBARA_GATEWAY_URL   Loopback gateway URL (default http://127.0.0.1:4269)
#   CYBARA_TEST_PORT     Port used when CYBARA_GATEWAY_URL is not set

: "${CYBARA_API_KEY:?Set CYBARA_API_KEY to the Cybara gateway key}"

BASE="${CYBARA_GATEWAY_URL:-http://127.0.0.1:${CYBARA_TEST_PORT:-4269}}"
if [[ ! "$BASE" =~ ^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$ ]]; then
  echo "CYBARA_GATEWAY_URL must be a loopback http URL such as http://127.0.0.1:4269" >&2
  exit 2
fi

for tool in curl jq; do
  command -v "$tool" >/dev/null 2>&1 || { echo "$tool is required" >&2; exit 2; }
done

TMP="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-policy.XXXXXX")"
cleanup() {
  find "$TMP" -type f -exec sh -c 'for f do : > "$f"; done' sh {} + 2>/dev/null || true
  rm -rf "$TMP"
}
trap cleanup EXIT

AUTH=(-H "Authorization: Bearer $CYBARA_API_KEY")
JSON=(-H "Content-Type: application/json")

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

cat >"$TMP/policy.json" <<'JSON'
{
  "tool_approval_mode": "ask",
  "dangerous_tool_policy": {"enabled": true, "mode": "block"},
  "web_tool_url_policy": {"enabled": true, "fetch_allowlist": [], "search_result_allowlist": []},
  "self_improving_skills_enabled": true,
  "wallet_agent_access_enabled": false
}
JSON

request PUT /api/config "$TMP/policy.json" "$TMP/config-put.json"
if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then
  echo "FAIL: PUT /api/config returned HTTP $REQUEST_STATUS" >&2
  jq -c '{error: (.error // .message // "request failed")}' "$TMP/config-put.json" >&2 2>/dev/null || true
  exit 1
fi

# Use the dedicated wallet endpoint as well. In the pinned Linux CLI build the
# wallet module itself is unavailable (missing secp256k1.wasm), and the config
# key above already keeps agent wallet access false. Treat only that specific
# failure as non-fatal; any other wallet API error must fail the run.
printf '{"enabled":false}' >"$TMP/wallet.json"
request PUT /api/wallet/agent-access "$TMP/wallet.json" "$TMP/wallet-put.json"
if [[ "$REQUEST_STATUS" =~ ^2 ]]; then
  WALLET_STATE="disabled via /api/wallet/agent-access"
elif [[ "$REQUEST_STATUS" == "500" ]] && jq -e '.message? // .error? // "" | tostring | test("Wallet module unavailable")' "$TMP/wallet-put.json" >/dev/null 2>&1; then
  WALLET_STATE="wallet module unavailable in this build; wallet_agent_access_enabled=false"
else
  echo "FAIL: PUT /api/wallet/agent-access returned HTTP $REQUEST_STATUS" >&2
  jq -c '{error: (.error // .message // "request failed")}' "$TMP/wallet-put.json" >&2 2>/dev/null || true
  exit 1
fi

request GET /api/config "" "$TMP/config.json"
if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then
  echo "FAIL: GET /api/config returned HTTP $REQUEST_STATUS" >&2
  exit 1
fi

jq -e '
  .tool_approval_mode == "ask"
  and .dangerous_tool_policy.enabled == true
  and .dangerous_tool_policy.mode == "block"
  and .web_tool_url_policy.enabled == true
  and (.web_tool_url_policy.fetch_allowlist | length == 0)
  and (.web_tool_url_policy.search_result_allowlist | length == 0)
  and .self_improving_skills_enabled == true
  and .wallet_agent_access_enabled == false
' "$TMP/config.json" >/dev/null || {
  echo "FAIL: gateway config does not match the policy after update" >&2
  jq -c '{tool_approval_mode,dangerous_tool_policy,web_tool_url_policy,self_improving_skills_enabled,wallet_agent_access_enabled}' "$TMP/config.json" >&2 || true
  exit 1
}

echo "PASS: Cybara gateway security policy applied"
echo "tool_approval_mode=ask"
echo "dangerous_tool_policy=enabled:block"
echo "web_tool_url_policy=enabled:empty-allowlists"
echo "self_improving_skills_enabled=true"
echo "wallet=$WALLET_STATE"
