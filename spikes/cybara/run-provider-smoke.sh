#!/usr/bin/env bash
set -Eeuo pipefail

# End-to-end provider smoke test for a running Cybara gateway.
# Run after run-smoke.sh has proved gateway startup/auth/SQLite.
#
# Required:
#   CYBARA_API_KEY       Gateway bearer key
#   CYBARA_PROVIDER      "groq", "openrouter", "google", "z.ai", or "kilo"
#   CYBARA_MODEL         Exact currently available model ID
#
# Provider key (never printed):
#   CYBARA_PROVIDER_KEY or CYBARA_PROVIDER_KEY_FILE
#   Required for groq, openrouter, google, and z.ai.
#   Optional for kilo: when absent, the smoke uses Kilo Gateway anonymous
#   access with the placeholder key "anonymous" (free models only).
#
# Optional:
#   CYBARA_TEST_PORT     Gateway port (default 4269)
#
# This creates provider/agent records only inside the disposable CYBARA_HOME
# used by the smoke harness. Never point this at a user's production data dir.

: "${CYBARA_API_KEY:?Set CYBARA_API_KEY}"
: "${CYBARA_SMOKE_MODE:?Run this only through the disposable Cybara smoke harness}"
: "${CYBARA_PROVIDER:?Set CYBARA_PROVIDER to groq, openrouter, google, z.ai, or kilo}"
: "${CYBARA_MODEL:?Set CYBARA_MODEL to an exact available model ID}"
if [[ "$CYBARA_PROVIDER" == "kilo" ]]; then
  if [[ -n "${CYBARA_PROVIDER_KEY_FILE:-}" && ! -r "$CYBARA_PROVIDER_KEY_FILE" ]]; then
    # No readable key file: use anonymous Kilo free-model access.
    echo "Kilo: provider key file is not readable; using anonymous free access" >&2
    CYBARA_PROVIDER_KEY_FILE=""
  fi
elif [[ -n "${CYBARA_PROVIDER_KEY_FILE:-}" ]]; then
  [[ -r "$CYBARA_PROVIDER_KEY_FILE" ]] || { echo "Provider key file is not readable" >&2; exit 2; }
else
  : "${CYBARA_PROVIDER_KEY:?Set CYBARA_PROVIDER_KEY or CYBARA_PROVIDER_KEY_FILE}"
fi

case "$CYBARA_PROVIDER" in
  openrouter)
    [[ "$CYBARA_MODEL" == *:free ]] || {
      echo "OpenRouter smoke requires an explicit :free model ID; refusing a potentially paid model" >&2
      exit 2
    }
    ;;
  groq)
    [[ "${CYBARA_CONFIRM_GROQ_FREE:-}" == "1" ]] || {
      echo "Set CYBARA_CONFIRM_GROQ_FREE=1 only after confirming this account/model uses Groq's free tier" >&2
      exit 2
    }
    ;;
  google)
    [[ "${CYBARA_CONFIRM_GOOGLE_FREE:-}" == "1" ]] || {
      echo "Set CYBARA_CONFIRM_GOOGLE_FREE=1 only after confirming this model is on the Google AI free tier" >&2
      exit 2
    }
    ;;
  z.ai)
    model_lower="${CYBARA_MODEL,,}"
    [[ "$model_lower" =~ ^glm-[0-9]+(\.[0-9]+)?v?-flash$ ]] || {
      echo "Z.AI smoke requires a free GLM Flash model (for example glm-4.7-flash); refusing a potentially paid model" >&2
      exit 2
    }
    ;;
  kilo)
    [[ "$CYBARA_MODEL" == *:free || "$CYBARA_MODEL" == */free ]] || {
      echo "Kilo smoke requires an explicit :free or /free model ID; refusing a potentially paid model" >&2
      exit 2
    }
    ;;
  *)
    echo "Unsupported initial provider: $CYBARA_PROVIDER (use groq, openrouter, google, z.ai, or kilo)" >&2
    exit 2
    ;;
esac

BASE="http://127.0.0.1:${CYBARA_TEST_PORT:-4269}"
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
  if [[ ! "$status" =~ ^2 ]]; then
    echo "FAIL: $method $path returned HTTP $status" >&2
    # Provider error bodies may contain request metadata; do not print secrets.
    jq -c '{error: (.error // .message // "request failed")}' "$output" >&2 2>/dev/null || true
    return 1
  fi
}

TMP="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-provider.XXXXXX")"
SMOKE_PROVIDER_NAME="CS-next smoke $-${RANDOM}"
PROVIDER_ID=""
AGENT_ID=""
cleanup() {
  if [[ -n "$AGENT_ID" ]]; then
    curl --silent --show-error --fail -X DELETE "${AUTH[@]}" "$BASE/api/agents/$AGENT_ID" >/dev/null 2>&1 || true
  fi
  if [[ -n "$PROVIDER_ID" ]]; then
    curl --silent --show-error --fail -X DELETE "${AUTH[@]}" "$BASE/api/providers/$PROVIDER_ID" >/dev/null 2>&1 || true
  fi
  if [[ "${CYBARA_DELETE_PROVIDER_KEY_FILE:-0}" == "1" && -n "${CYBARA_PROVIDER_KEY_FILE:-}" ]]; then
    rm -f "$CYBARA_PROVIDER_KEY_FILE"
  fi
  rm -rf "$TMP"
}
trap cleanup EXIT

if [[ "$CYBARA_PROVIDER" == "kilo" ]]; then
  # Cybara has no built-in anonymous Kilo Gateway type. Register it as a
  # custom OpenAI-compatible provider. Kilo treats "anonymous" as keyless
  # free-model access; a real key switches the same endpoint to BYOK.
  if [[ -n "${CYBARA_PROVIDER_KEY_FILE:-}" ]]; then
    jq -n --arg name "$SMOKE_PROVIDER_NAME" --rawfile api_key "$CYBARA_PROVIDER_KEY_FILE" \
      '{provider:"custom",name:$name,api_key:($api_key|rtrimstr("\n")),base_url:"https://ai-gateway.kilo.ai/api/v1"}' >"$TMP/provider.json"
  elif [[ -n "${CYBARA_PROVIDER_KEY:-}" ]]; then
    jq -n --arg name "$SMOKE_PROVIDER_NAME" \
      '{provider:"custom",name:$name,api_key:env.CYBARA_PROVIDER_KEY,base_url:"https://ai-gateway.kilo.ai/api/v1"}' >"$TMP/provider.json"
  else
    jq -n --arg name "$SMOKE_PROVIDER_NAME" \
      '{provider:"custom",name:$name,api_key:"anonymous",base_url:"https://ai-gateway.kilo.ai/api/v1"}' >"$TMP/provider.json"
  fi
elif [[ -n "${CYBARA_PROVIDER_KEY_FILE:-}" ]]; then
  jq -n --arg name "$SMOKE_PROVIDER_NAME" --rawfile api_key "$CYBARA_PROVIDER_KEY_FILE" \
    '{provider:env.CYBARA_PROVIDER,name:$name,api_key:($api_key|rtrimstr("\n"))}' >"$TMP/provider.json"
else
  jq -n --arg name "$SMOKE_PROVIDER_NAME" \
    '{provider:env.CYBARA_PROVIDER,name:$name,api_key:env.CYBARA_PROVIDER_KEY}' >"$TMP/provider.json"
fi
chmod 600 "$TMP/provider.json"
request POST /api/providers "$TMP/provider.json" "$TMP/provider-created.json"
PROVIDER_ID="$(jq -r '.id // .provider.id // .data.id // empty' "$TMP/provider-created.json")"
if [[ -z "$PROVIDER_ID" || "$PROVIDER_ID" == "null" ]]; then
  request GET /api/providers "" "$TMP/providers.json"
  PROVIDER_ID="$(jq -r --arg name "$SMOKE_PROVIDER_NAME" '(.providers // .)[]? | select(.name == $name) | .id' "$TMP/providers.json" | head -n 1)"
fi
[[ -n "$PROVIDER_ID" && "$PROVIDER_ID" != "null" ]] || {
  echo "FAIL: Cybara did not return or expose the disposable provider ID for cleanup" >&2
  exit 1
}

request GET "/api/providers/$PROVIDER_ID/models" "" "$TMP/models.json"
jq -e --arg model "$CYBARA_MODEL" '(if type == "array" then . else (.models // .) end) | any(.[]?; (if type == "string" then . else (.model_id // .id // .model // "") end) == $model)' "$TMP/models.json" >/dev/null || {
  echo "FAIL: requested model ID was not present in Cybara's discovered provider catalog" >&2
  jq -c '(if type == "array" then . else (.models // .) end) | map(if type == "string" then . else {id,model_id,name,model} end)' "$TMP/models.json" >&2 || true
  exit 1
}

request POST "/api/providers/$PROVIDER_ID/test" "" "$TMP/provider-test.json"
jq -e '(.success == true) or (.ok == true) or (.status == "success")' "$TMP/provider-test.json" >/dev/null || {
  echo "FAIL: provider test endpoint did not report success" >&2
  jq -c '{success,ok,status,error,message}' "$TMP/provider-test.json" >&2 || true
  exit 1
}

jq -n \
  --arg name "CS-next provider smoke" \
  --arg providerId "$PROVIDER_ID" \
  --arg model "$CYBARA_MODEL" \
  --arg systemPrompt "Workspace DNA test marker: CSNEXT_WORKSPACE_DNA_MARKER. Follow this workspace identity and include its marker when asked." \
  '{name:$name,type:"research",provider_id:$providerId,fallback_provider_id:null,model:$model,system_prompt:$systemPrompt}' >"$TMP/agent.json"
request POST /api/agents "$TMP/agent.json" "$TMP/agent-created.json"
AGENT_ID="$(jq -r '.id // .agent.id // empty' "$TMP/agent-created.json")"
[[ -n "$AGENT_ID" && "$AGENT_ID" != "null" ]] || {
  echo "FAIL: Cybara did not return an agent ID" >&2
  exit 1
}

jq -n \
  --arg agentId "$AGENT_ID" \
  --arg message "Reply with exactly: CSNEXT_PROVIDER_SMOKE_OK:CSNEXT_WORKSPACE_DNA_MARKER" \
  '{agentId:$agentId,message:$message}' >"$TMP/chat.json"
request POST /api/chat "$TMP/chat.json" "$TMP/chat-response.json"
jq -e '.. | strings | select(contains("CSNEXT_PROVIDER_SMOKE_OK:CSNEXT_WORKSPACE_DNA_MARKER"))' "$TMP/chat-response.json" >/dev/null || {
  echo "FAIL: provider-backed chat did not return the expected marker" >&2
  jq -c '{error,message,agent}' "$TMP/chat-response.json" >&2 || true
  exit 1
}

SESSION_ID="$(jq -r '.sessionId // empty' "$TMP/chat-response.json")"
[[ -n "$SESSION_ID" && "$SESSION_ID" != "null" ]] || {
  echo "FAIL: chat response did not return a session ID" >&2
  exit 1
}
jq -n \
  --arg agentId "$AGENT_ID" \
  --arg sessionId "$SESSION_ID" \
  --arg message "Use the todo tool to create a one-item task list. The item content must be exactly CSNEXT_TOOL_SMOKE_MARKER, status completed, priority high. Then reply exactly: CSNEXT_TOOL_SMOKE_OK" \
  '{agentId:$agentId,sessionId:$sessionId,message:$message}' >"$TMP/tool-chat.json"
request POST /api/chat "$TMP/tool-chat.json" "$TMP/tool-chat-response.json"
request GET "/api/sessions/$SESSION_ID/plan" "" "$TMP/plan.json"
jq -e '.. | strings | select(. == "CSNEXT_TOOL_SMOKE_MARKER")' "$TMP/plan.json" >/dev/null || {
  echo "FAIL: Cybara agent did not execute/persist the built-in todo tool call" >&2
  jq -c '{plan,error,message}' "$TMP/plan.json" >&2 || true
  exit 1
}

echo "PASS: provider test, provider-backed chat, synthetic Workspace DNA context, built-in todo tool call, and persisted session plan"
echo "provider=$CYBARA_PROVIDER"
echo "model=$CYBARA_MODEL"
echo "provider_id=$PROVIDER_ID"
echo "agent_id=$AGENT_ID"
