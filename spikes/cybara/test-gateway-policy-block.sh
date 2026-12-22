#!/usr/bin/env bash
set -Eeuo pipefail

# Disposable Linux gateway test for a real dangerous-tool policy block event.
# Starts a temporary Cybara gateway, applies the CS-next baseline policy, then:
#   - confirms GET /api/tools/dangerous reports policy enabled:block;
#   - calls POST /api/tools/execute for the dangerous "exec" tool;
#   - requires HTTP 400 with "Dangerous tool 'exec' blocked by policy";
#   - confirms the command had no side effect (marker file was not created);
#   - confirms the gateway system log recorded the blocked request.
#
# Usage:
#   CYBARA_BIN=/abs/path/cybara CYBARA_RESOURCE_DIR=/path/to/resources \
#     bash spikes/cybara/test-gateway-policy-block.sh

BIN="${CYBARA_BIN:-}"
RESOURCES="${CYBARA_RESOURCE_DIR:-}"
PORT="${CYBARA_TEST_PORT:-4295}"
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
POLICY_SCRIPT="$SCRIPT_DIR/apply-gateway-policy.sh"
[[ -s "$POLICY_SCRIPT" ]] || { echo "Missing $POLICY_SCRIPT" >&2; exit 2; }

ROOT="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-block-test.XXXXXX")"
export HOME="$ROOT/home"
export CYBARA_HOME="$ROOT/cybara-home"
export CYBARA_RESOURCE_DIR="$RESOURCES"
export CYBARA_HOST=127.0.0.1
export PORT
export NODE_ENV=production
export CYBARA_REQUIRE_AUTH=1
export CYBARA_API_KEY="${CYBARA_API_KEY:-$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')}"
mkdir -p "$HOME" "$CYBARA_HOME"

PID=""
BASE="http://127.0.0.1:${PORT}"
LOG="$ROOT/gateway.log"
cleanup() {
  if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
    kill -TERM "$PID" 2>/dev/null || true
    wait "$PID" 2>/dev/null || true
  fi
  if [[ "${KEEP_CYBARA_POLICY_BLOCK_TEST_FILES:-0}" == "1" ]]; then
    echo "Policy block test files retained at: $ROOT"
  else
    rm -rf "$ROOT"
  fi
}
trap cleanup EXIT

fail() {
  echo "FAIL: $*" >&2
  echo "--- gateway log ---" >&2
  tail -n 60 "$LOG" >&2 2>/dev/null || true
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

start_gateway

curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/tools/dangerous" >"$ROOT/dangerous-before.json" \
  || fail "GET /api/tools/dangerous before policy failed"
echo "before_policy=$(jq -c '.policy' "$ROOT/dangerous-before.json")"

bash "$POLICY_SCRIPT" || fail "policy application failed"

curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/tools/dangerous" >"$ROOT/dangerous-after.json" \
  || fail "GET /api/tools/dangerous after policy failed"
jq -e '.policy.enabled == true and .policy.mode == "block"' "$ROOT/dangerous-after.json" >/dev/null \
  || fail "dangerous tool policy is not enabled:block after apply"
jq -e '.tools | index("exec") != null' "$ROOT/dangerous-after.json" >/dev/null \
  || fail "exec is not listed as a dangerous tool"
echo "PASS: GET /api/tools/dangerous reports policy enabled:block and exec is dangerous"
echo "after_policy=$(jq -c '.policy' "$ROOT/dangerous-after.json")"

MARKER="$ROOT/blocked-command-marker"
jq -n --arg cmd "touch $MARKER" --arg wd "$ROOT" \
  '{name:"exec",args:{command:$cmd,workdir:$wd}}' >"$ROOT/exec-request.json"
HTTP_CODE="$(curl --silent --show-error -o "$ROOT/exec-response.json" -w '%{http_code}' \
  -X POST "${AUTH[@]}" "${JSON[@]}" \
  --data-binary @"$ROOT/exec-request.json" "$BASE/api/tools/execute")" \
  || fail "POST /api/tools/execute transport failed"
echo "execute_http_status=$HTTP_CODE"
echo "execute_response=$(jq -c . "$ROOT/exec-response.json")"
[[ "$HTTP_CODE" == "400" ]] || fail "expected HTTP 400 for blocked exec, got $HTTP_CODE"
jq -e '.code == "VALIDATION_ERROR"' "$ROOT/exec-response.json" >/dev/null \
  || fail "blocked exec response did not have VALIDATION_ERROR code"
jq -e '.message | contains("Dangerous tool \u0027exec\u0027 blocked by policy")' "$ROOT/exec-response.json" >/dev/null \
  || fail "blocked exec response did not contain the policy block message"
[[ ! -e "$MARKER" ]] || fail "blocked exec command created its side-effect marker"
echo "PASS: dangerous tool exec was blocked with no side effect"

curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/logs/system?limit=30" >"$ROOT/logs.json" \
  || fail "GET /api/logs/system failed"
jq -e '[.[] | select(.level == "warn" and (.message | contains("POST /api/tools/execute 400")) and (.message | contains("blocked by policy")))] | length >= 1' \
  "$ROOT/logs.json" >/dev/null || fail "system log did not record the blocked tool request"
echo "PASS: gateway system log recorded the blocked tool request"
jq -r '[.[] | select(.level == "warn" and (.message | contains("blocked by policy")))] | .[0].message' "$ROOT/logs.json"

stop_gateway
echo "PASS: dangerous-tool policy block event verified on disposable Linux gateway"
