#!/usr/bin/env bash
set -Eeuo pipefail

# Smoke-test a Cybara Linux ARM64 sidecar in a Debian-compatible userspace.
# Usage: CYBARA_BIN=/absolute/path/to/cybara CYBARA_RESOURCE_DIR=/path/to/resources bash run-smoke.sh

BIN="${CYBARA_BIN:-}"
RESOURCES="${CYBARA_RESOURCE_DIR:-}"
PORT="${CYBARA_TEST_PORT:-4269}"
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

ROOT="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-smoke.XXXXXX")"
export HOME="$ROOT/home"
export CYBARA_HOME="$ROOT/cybara-home"
export CYBARA_RESOURCE_DIR="$RESOURCES"
export CYBARA_HOST=127.0.0.1
export PORT
export NODE_ENV=production
# Upstream enables a localhost browser auth bypass by default; the smoke test
# must prove that unauthenticated API requests are rejected.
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
  if [[ "${CYBARA_DELETE_PROVIDER_KEY_FILE:-0}" == "1" && -n "${CYBARA_PROVIDER_KEY_FILE:-}" ]]; then
    rm -f "$CYBARA_PROVIDER_KEY_FILE"
  fi
  if [[ "${KEEP_CYBARA_SMOKE_FILES:-0}" == "1" ]]; then
    echo "Smoke files retained at: $ROOT"
  else
    rm -rf "$ROOT"
  fi
}
trap cleanup EXIT

fail() {
  echo "FAIL: $*" >&2
  echo "--- gateway log ---" >&2
  cat "$LOG" >&2 2>/dev/null || true
  exit 1
}

start_gateway() {
  "$BIN" >"$LOG" 2>&1 &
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
      STATUS=0
      wait "$PID" || STATUS=$?
      if [[ "$STATUS" != "0" && "$STATUS" != "143" ]]; then
        fail "gateway exited with status $STATUS after SIGTERM"
      fi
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

start_gateway

if [[ -n "${CYBARA_PROVIDER:-}" || -n "${CYBARA_PROVIDER_KEY:-}" || -n "${CYBARA_MODEL:-}" ]]; then
  : "${CYBARA_PROVIDER:?Set CYBARA_PROVIDER}"
  : "${CYBARA_MODEL:?Set CYBARA_MODEL}"
  if [[ "$CYBARA_PROVIDER" != "kilo" && -z "${CYBARA_PROVIDER_KEY_FILE:-}" ]]; then
    : "${CYBARA_PROVIDER_KEY:?Set CYBARA_PROVIDER_KEY or CYBARA_PROVIDER_KEY_FILE}"
  fi
  PROVIDER_SMOKE="$(dirname "${BASH_SOURCE[0]}")/run-provider-smoke.sh"
  [[ -s "$PROVIDER_SMOKE" ]] || fail "provider smoke script is missing"
  export CYBARA_SMOKE_MODE=1
  export CYBARA_DELETE_PROVIDER_KEY_FILE=1
  bash "$PROVIDER_SMOKE" || fail "provider-backed chat smoke failed"
fi

# /api/health is public in Cybara; prove auth rejection on a protected route.
UNAUTH_CODE="$(curl --silent --show-error -o "$ROOT/unauth.txt" -w '%{http_code}' "$BASE/api/sessions")"
if [[ "$UNAUTH_CODE" != "401" ]]; then
  fail "unauthenticated sessions request returned HTTP $UNAUTH_CODE instead of 401"
fi

curl --silent --show-error --fail \
  -H "Authorization: Bearer $CYBARA_API_KEY" \
  "$BASE/api/sessions" >"$ROOT/sessions.json" || fail "authenticated sessions request failed"

SSE_STATUS=0
curl --silent --show-error --no-buffer --max-time 3 \
  -H "Authorization: Bearer $CYBARA_API_KEY" \
  "$BASE/api/sse/status" >"$ROOT/sse.txt" || SSE_STATUS=$?
[[ "$SSE_STATUS" == "0" || "$SSE_STATUS" == "28" ]] || fail "authenticated SSE endpoint failed (curl status $SSE_STATUS)"
grep -Eq '^(data:|event:)' "$ROOT/sse.txt" || fail "SSE endpoint returned no event stream data"

DB="$CYBARA_HOME/data/platform.db"
[[ -s "$DB" ]] || fail "expected SQLite database was not created at $DB"

echo "PASS: authenticated loopback health, auth rejection, sessions API, SSE, and SQLite creation"
stop_gateway
start_gateway
curl --silent --show-error --fail \
  -H "Authorization: Bearer $CYBARA_API_KEY" \
  "$BASE/api/health" >/dev/null || fail "gateway did not recover after restart"
[[ -s "$DB" ]] || fail "SQLite database did not persist across restart"
echo "PASS: gateway restart and SQLite persistence"
stop_gateway
