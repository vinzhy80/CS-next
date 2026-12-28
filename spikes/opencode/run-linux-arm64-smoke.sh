#!/usr/bin/env bash
set -Eeuo pipefail

# Experimental compatibility probe only. This does not replace Cybara and
# does not register OpenCode as a CS-next production provider.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

fail() { echo "FAIL: $*" >&2; exit 1; }
skip() { echo "SKIP: $*"; }

[[ "$(uname -s)" == "Linux" ]] || fail "OpenCode ARM64 probe requires Linux."
ARCH="$(uname -m)"
[[ "$ARCH" == "aarch64" || "$ARCH" == "arm64" ]] || fail "Expected Linux ARM64, got $ARCH."
command -v curl >/dev/null 2>&1 || fail "curl is required."
command -v python3 >/dev/null 2>&1 || fail "python3 is required."

if [[ -z "${OPENCODE_BIN:-}" ]]; then
  if ! command -v opencode >/dev/null 2>&1; then
    INSTALLER="$(mktemp)"
    trap 'rm -f "$INSTALLER"' EXIT
    curl --fail --silent --show-error --location https://opencode.ai/v2/install -o "$INSTALLER"
    bash "$INSTALLER" --no-modify-path
    export PATH="$HOME/.opencode/bin:$PATH"
  fi
  OPENCODE_BIN="$(command -v opencode)"
fi
[[ -x "$OPENCODE_BIN" ]] || fail "OpenCode binary is not executable: $OPENCODE_BIN"

VERSION="$("$OPENCODE_BIN" --version 2>&1)" || fail "OpenCode --version failed."
echo "PASS: Linux ARM64 OpenCode CLI starts: $VERSION"

CATALOG="$(mktemp)"
trap 'rm -f "${CATALOG:-}"' EXIT
curl --fail --silent --show-error --location \
  https://opencode.ai/inference/v1/models -o "$CATALOG"

FREE_MODEL_COUNT="$(python3 - "$CATALOG" <<'PY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as f:
    payload = json.load(f)
models = payload.get("data", [])
free = []
for model in models:
    price = (model.get("cost") or {}).get("text", {}).get("input", {}).get("price")
    if price in (0, 0.0, "0", "0.0"):
        free.append(model.get("id", ""))
print(len([model_id for model_id in free if model_id]))
PY
)" || fail "Could not parse OpenCode public model catalog."
(( FREE_MODEL_COUNT > 0 )) || fail "No zero-input-price models were present in the public catalog."
echo "PASS: public catalog advertises $FREE_MODEL_COUNT free model(s)."

MODEL_ID="${OPENCODE_FREE_MODEL_ID:-}"
if [[ -z "$MODEL_ID" ]]; then
  MODEL_ID="$(python3 - "$CATALOG" <<'PY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as f:
    payload = json.load(f)
for model in payload.get("data", []):
    price = (model.get("cost") or {}).get("text", {}).get("input", {}).get("price")
    model_id = model.get("id")
    if model_id and price in (0, 0.0, "0", "0.0"):
        print(model_id)
        break
PY
)"
fi

python3 - "$CATALOG" "$MODEL_ID" <<'PY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as f:
    models = json.load(f).get("data", [])
model_id = sys.argv[2]
for model in models:
    if model.get("id") == model_id:
        price = (model.get("cost") or {}).get("text", {}).get("input", {}).get("price")
        if price in (0, 0.0, "0", "0.0"):
            raise SystemExit(0)
        raise SystemExit("Selected model is not zero-input-price.")
raise SystemExit("Selected model is not in the current public catalog.")
PY

echo "Selected free model: $MODEL_ID"

# A real inference requires either a saved OpenCode Console OAuth account in
# this user's OpenCode data directory or OPENCODE_API_KEY. Do not mistake
# catalog visibility or CLI startup for a successful model response.
if [[ "${OPENCODE_RUN_LIVE:-0}" != "1" && -z "${OPENCODE_API_KEY:-}" ]]; then
  skip "live inference not run: connect an OpenCode Console account (OAuth) or provide OPENCODE_API_KEY, then rerun with OPENCODE_RUN_LIVE=1."
  exit 0
fi

OUTPUT="$(mktemp)"
WORK_DIR="$(mktemp -d)"
trap 'rm -f "$CATALOG" "$OUTPUT"; rm -rf "$WORK_DIR"' EXIT
cd "$WORK_DIR"
PROMPT="Reply with exactly this token and nothing else: CSNEXT_OPENCODE_LIVE_OK"
timeout "${OPENCODE_TIMEOUT_SECONDS:-180}" "$OPENCODE_BIN" run \
  --agent plan \
  --model "opencode/$MODEL_ID" \
  "$PROMPT" >"$OUTPUT" 2>&1 || {
    cat "$OUTPUT" >&2
    fail "OpenCode live inference failed for opencode/$MODEL_ID."
  }
grep -Fq "CSNEXT_OPENCODE_LIVE_OK" "$OUTPUT" || {
  cat "$OUTPUT" >&2
  fail "Live inference returned without the expected marker."
}
echo "PASS: live inference succeeded with zero-input-price model opencode/$MODEL_ID."
