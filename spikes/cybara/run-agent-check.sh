#!/usr/bin/env bash
set -Eeuo pipefail

# Verify the persistent Cybara gateway from inside the Debian ARM64 guest:
#   1. the saved CS-next provider/agent answers one provider-backed chat turn;
#   2. real scoped CS MCP tool calls (cs.list_research) and
#      cs.get_context return scoped Workspace/Project data.
#
# This script never creates or deletes persistent provider/agent/MCP records
# and never prints the gateway key or a provider key.
#
# Required:
#   CYBARA_API_KEY     Cybara gateway bearer key
#   CYBARA_AGENT_NAME  Registered agent display name (for example
#                      "CS-next kilo agent")
#   CS_ALLOW_SCOPE     WORKSPACE_UUID:PROJECT_UUID allowlist
#
# Optional:
#   CYBARA_GATEWAY_URL  Loopback gateway URL (default http://127.0.0.1:4269)
#   CYBARA_TEST_PORT    Gateway port when CYBARA_GATEWAY_URL is not set

: "${CYBARA_API_KEY:?Set CYBARA_API_KEY to the Cybara gateway key}"
: "${CYBARA_AGENT_NAME:?Set CYBARA_AGENT_NAME to the registered agent name}"
: "${CS_ALLOW_SCOPE:?Set CS_ALLOW_SCOPE to WORKSPACE_UUID:PROJECT_UUID}"

BASE="${CYBARA_GATEWAY_URL:-http://127.0.0.1:${CYBARA_TEST_PORT:-4269}}"
if [[ ! "$BASE" =~ ^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$ ]]; then
  echo "CYBARA_GATEWAY_URL must be a loopback http URL such as http://127.0.0.1:4269" >&2
  exit 2
fi
if [[ ! "$CS_ALLOW_SCOPE" =~ ^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$ ]]; then
  echo "CS_ALLOW_SCOPE must be WORKSPACE_UUID:PROJECT_UUID" >&2
  exit 2
fi
for tool in curl jq; do
  command -v "$tool" >/dev/null 2>&1 || { echo "$tool is required" >&2; exit 2; }
done

WS="${CS_ALLOW_SCOPE%%:*}"
PR="${CS_ALLOW_SCOPE#*:}"
AUTH=(-H "Authorization: Bearer $CYBARA_API_KEY")
JSON=(-H "Content-Type: application/json")

TMP="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-agent-check.XXXXXX")"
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

# 1. Provider-backed chat through the persistent registered agent.
request GET /api/agents "" "$TMP/agents.json"
if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http GET /api/agents "$TMP/agents.json"; fi
AGENT_ID="$(jq -r --arg name "$CYBARA_AGENT_NAME" \
  '(if type == "array" then . else (.agents // .) end)[]? | select(.name == $name) | .id' \
  "$TMP/agents.json" | head -n 1)"
if [[ -z "$AGENT_ID" || "$AGENT_ID" == "null" ]]; then
  echo "FAIL: agent '$CYBARA_AGENT_NAME' is not registered; tap 'Save provider to Cybara' first" >&2
  exit 1
fi
echo "PASS: registered Cybara agent found"
echo "agent_id=$AGENT_ID"

CHAT_MARKER="CSNEXT_ANDROID_AGENT_OK"
jq -n --arg agentId "$AGENT_ID" --arg message "Reply with exactly: $CHAT_MARKER" \
  '{agentId:$agentId,message:$message}' >"$TMP/chat.json"
request POST /api/chat "$TMP/chat.json" "$TMP/chat-response.json"
if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http POST /api/chat "$TMP/chat-response.json"; fi
if ! jq -e --arg marker "$CHAT_MARKER" '.. | strings | select(contains($marker))' \
  "$TMP/chat-response.json" >/dev/null; then
  echo "FAIL: provider-backed chat did not return the expected marker" >&2
  jq -c '{error,message,agent}' "$TMP/chat-response.json" >&2 2>/dev/null || true
  exit 1
fi
SESSION_ID="$(jq -r '.sessionId // empty' "$TMP/chat-response.json")"
if [[ -z "$SESSION_ID" || "$SESSION_ID" == "null" ]]; then
  echo "FAIL: provider-backed chat did not return a session ID" >&2
  exit 1
fi
echo "PASS: provider-backed Cybara chat returned the expected marker"
echo "session_id=$SESSION_ID"

# 2. Real scoped CS MCP tool call through the running gateway.
request GET /api/mcp/servers "" "$TMP/servers.json"
if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http GET /api/mcp/servers "$TMP/servers.json"; fi
SERVER_ID="$(jq -r \
  '(if type == "array" then . else (.servers // .) end)[]? | select(.name == "cs-next-project" and .status == "running") | .id' \
  "$TMP/servers.json" | head -n 1)"
if [[ -z "$SERVER_ID" || "$SERVER_ID" == "null" ]]; then
  echo "FAIL: cs-next-project MCP server is not running; tap 'Register CS MCP servers' first" >&2
  exit 1
fi

call_mcp() {
  local tool="$1" args_file="$2" output="$3"
  jq -n --arg tool "$tool" --slurpfile args "$args_file" \
    '{tool:$tool,args:$args[0]}' >"$TMP/call-request.json"
  request POST "/api/mcp/$SERVER_ID/call" "$TMP/call-request.json" "$output"
  if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http POST "/api/mcp/$SERVER_ID/call" "$output"; fi
}

jq -n --arg ws "$WS" --arg pr "$PR" \
  '{workspace_id:$ws,project_id:$pr}' >"$TMP/list-research-args.json"
call_mcp "cs.list_research" "$TMP/list-research-args.json" "$TMP/list-research.json"
if ! jq -e '.isError == false' "$TMP/list-research.json" >/dev/null; then
  echo "FAIL: cs.list_research returned isError=true" >&2
  jq -r '.content[0].text // .error // "unknown error"' "$TMP/list-research.json" >&2 || true
  exit 1
fi
jq -r '.content[0].text' "$TMP/list-research.json" \
  | jq -e '(.returned | type == "number") and (.items | type == "array")' >/dev/null || {
    echo "FAIL: cs.list_research response did not contain a bounded item list" >&2
    exit 1
  }
echo "PASS: real cs.list_research call returned scoped Project data"
jq -r '.content[0].text' "$TMP/list-research.json" \
  | jq -c '{returned, truncated}'

jq -n --arg ws "$WS" --arg pr "$PR" \
  '{workspace_id:$ws,project_id:$pr,current_instruction:"List the active Project context for this check"}' \
  >"$TMP/get-context-args.json"
call_mcp "cs.get_context" "$TMP/get-context-args.json" "$TMP/get-context.json"
if ! jq -e '.isError == false' "$TMP/get-context.json" >/dev/null; then
  echo "FAIL: cs.get_context returned isError=true" >&2
  jq -r '.content[0].text // .error // "unknown error"' "$TMP/get-context.json" >&2 || true
  exit 1
fi
CONTEXT_TEXT="$(jq -r '.content[0].text' "$TMP/get-context.json")"
if ! printf '%s' "$CONTEXT_TEXT" | jq -e 'type == "object"' >/dev/null; then
  echo "FAIL: cs.get_context did not return a JSON context object" >&2
  exit 1
fi
echo "PASS: real cs.get_context call returned a bounded Project context"
printf '%s' "$CONTEXT_TEXT" | jq -c '{keys: (keys | sort), context_bytes: length}'

# 3. Optional real provider/model orchestration against a prepared reference.
if [[ -n "${CS_REFERENCE_ID:-}" ]]; then
  if [[ ! "$CS_REFERENCE_ID" =~ ^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$ ]]; then
    echo "CS_REFERENCE_ID must be a reference UUID" >&2
    exit 2
  fi
  MEDIA_MARKER="CSNEXT_REFERENCE_ANALYSIS_SAVED"
  MEDIA_MESSAGE="Use the active scope Workspace $WS and Project $PR. Analyze reference $CS_REFERENCE_ID using the full CS-next multimodal reference workflow. Call cs.get_context, then cs.inspect_reference_media and inspect the actual returned image/audio payloads, not only text metadata. Produce all nine required sections, distinguish observation/interpretation/unknown, preserve original timestamps, and state missing modality coverage honestly. Pass the one-time inspection_token returned by cs.inspect_reference_media to cs.save_reference_media_analysis for exactly this reference. After the save succeeds, reply with exactly $MEDIA_MARKER."
  jq -n --arg agentId "$AGENT_ID" --arg message "$MEDIA_MESSAGE" \
    '{agentId:$agentId,message:$message}' >"$TMP/media-chat.json"
  request POST /api/chat "$TMP/media-chat.json" "$TMP/media-chat-response.json"
  if [[ ! "$REQUEST_STATUS" =~ ^2 ]]; then fail_http POST /api/chat "$TMP/media-chat-response.json"; fi
  if ! jq -e --arg marker "$MEDIA_MARKER" '.. | strings | select(contains($marker))' \
    "$TMP/media-chat-response.json" >/dev/null; then
    echo "FAIL: agent did not confirm the multimodal reference save" >&2
    jq -c '{error,message}' "$TMP/media-chat-response.json" >&2 || true
    exit 1
  fi
  jq -n --arg ws "$WS" --arg pr "$PR" \
    '{workspace_id:$ws,project_id:$pr}' >"$TMP/list-references-args.json"
  call_mcp "cs.list_references" "$TMP/list-references-args.json" "$TMP/list-references.json"
  if ! jq -r '.content[0].text' "$TMP/list-references.json" | jq -e --arg ref "$CS_REFERENCE_ID" '
    def has_original_locator:
      if type == "object" then
        (has("timestamp_seconds") or has("original_timestamp_seconds") or has("timestamp") or
         has("start_seconds") or has("end_seconds") or has("time_range") or has("timecode") or
         has("frame_id") or has("frame") or has("image_id") or has("asset_id") or
         has("source_locator") or has("locator")) or
        any(to_entries[]; .value | has_original_locator)
      elif type == "array" then any(.[]; has_original_locator)
      else false end;
    def claims_have_locators:
      if type == "object" then
        (if any([.observation,.detail,.event,.claim,.interpretation,.description][]; type == "string" and length > 0)
         then has_original_locator else true end) and
        all(to_entries[]; .value | if type == "object" or type == "array" then claims_have_locators else true end)
      elif type == "array" then all(.[]; claims_have_locators)
      else true end;
    def interpretations_have_evidence:
      if type == "object" then
        (if any([.interpretation,.claim][]; type == "string" and length > 0)
         then ((.evidence? // []) | if type == "array" then length > 0
              elif type == "object" then length > 0
              elif type == "string" then length > 0 else false end)
         else true end) and
        all(to_entries[]; .value | if type == "object" or type == "array" then interpretations_have_evidence else true end)
      elif type == "array" then all(.[]; interpretations_have_evidence)
      else true end;
    .items[] | select(
      .id == $ref and .status == "analyzed" and
      .analysis.analysis_state == "completed_by_agent" and
      (.analysis.sections | type == "object") and
      (.analysis.sections.coverage_and_limitations != null) and
      (.analysis.sections.visual_observations != null) and
      (.analysis.sections.audio_observations != null) and
      (.analysis.sections.timeline_and_av_relationship != null) and
      (.analysis.sections.editing_and_pacing != null) and
      (.analysis.sections.story_structure_and_delivery != null) and
      (.analysis.sections.interpretations_with_evidence != null) and
      (.analysis.sections.unknowns_and_confidence != null) and
      (.analysis.sections.transferable_techniques != null) and
      (.analysis.sections.visual_observations | claims_have_locators) and
      (.analysis.sections.audio_observations | claims_have_locators) and
      (.analysis.sections.timeline_and_av_relationship | claims_have_locators) and
      (.analysis.sections.interpretations_with_evidence | interpretations_have_evidence)
    )' >/dev/null; then
    echo "FAIL: reference analysis is incomplete or contains observations without original-media locators / interpretations without evidence" >&2
    exit 1
  fi
  echo "PASS: provider agent completed the inspect → analyze → save workflow for $CS_REFERENCE_ID"
else
  echo "SKIP: live multimodal semantic analysis was not run; set CS_REFERENCE_ID to a prepared reference UUID."
fi

echo "PASS: persistent Cybara gateway transport verified (provider-backed chat + scoped CS MCP calls). This does not establish semantic visual/audio understanding."
