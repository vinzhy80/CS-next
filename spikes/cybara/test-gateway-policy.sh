#!/usr/bin/env bash
set -Eeuo pipefail

# Disposable Linux gateway test for apply-gateway-policy.sh.
# Starts a temporary Cybara gateway, applies the policy twice (idempotence),
# verifies the returned config, restarts the gateway, and verifies persistence.
#
# Usage:
#   CYBARA_BIN=/abs/path/cybara CYBARA_RESOURCE_DIR=/path/to/resources \
#     bash spikes/cybara/test-gateway-policy.sh

BIN="${CYBARA_BIN:-}"
RESOURCES="${CYBARA_RESOURCE_DIR:-}"
PORT="${CYBARA_TEST_PORT:-4289}"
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

ROOT="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-policy-test.XXXXXX")"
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
  if [[ "${KEEP_CYBARA_POLICY_TEST_FILES:-0}" == "1" ]]; then
    echo "Policy test files retained at: $ROOT"
  else
    rm -rf "$ROOT"
  fi
}
trap cleanup EXIT

fail() {
  echo "FAIL: $*" >&2
  echo "--- gateway log ---" >&2
  tail -n 40 "$LOG" >&2 2>/dev/null || true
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

verify_policy() {
  curl --silent --show-error --fail \
    -H "Authorization: Bearer $CYBARA_API_KEY" \
    "$BASE/api/config" >"$ROOT/config.json" || fail "GET /api/config failed"
  jq -e '
    .tool_approval_mode == "ask"
    and .dangerous_tool_policy.enabled == true
    and .dangerous_tool_policy.mode == "block"
    and .web_tool_url_policy.enabled == true
    and (.web_tool_url_policy.fetch_allowlist | length == 0)
    and (.web_tool_url_policy.search_result_allowlist | length == 0)
    and .self_improving_skills_enabled == false
    and .wallet_agent_access_enabled == false
  ' "$ROOT/config.json" >/dev/null || fail "gateway config does not match the expected policy"
}

export CYBARA_GATEWAY_URL="$BASE"
start_gateway

bash "$POLICY_SCRIPT" || fail "first policy application failed"
verify_policy
echo "PASS: policy applied on disposable Linux gateway"

bash "$POLICY_SCRIPT" || fail "second policy application failed"
verify_policy
echo "PASS: policy application is idempotent"

stop_gateway
start_gateway
verify_policy
echo "PASS: policy persisted across gateway restart"
stop_gateway
