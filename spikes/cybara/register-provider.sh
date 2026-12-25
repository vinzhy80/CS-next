#!/usr/bin/env bash
set -Eeuo pipefail

# Register (or update) a provider and a CS-next agent in an existing Cybara
# gateway. This is the persistent configuration path used by Android, not the
# disposable smoke test.
#
# Required:
#   CYBARA_API_KEY       Gateway bearer key (not a provider key)
#   CYBARA_PROVIDER      "groq", "openrouter", "google", "z.ai", or "kilo"
#   CYBARA_MODEL         Exact currently available model ID
#
# Optional:
#   CYBARA_GATEWAY_URL   Loopback gateway URL (default http://127.0.0.1:4269)
#   CYBARA_PROVIDER_NAME Provider display name (default "CS-next <provider>")
#   CYBARA_AGENT_NAME    Agent name (default "CS-next <provider> agent")
#   CYBARA_TEST_PORT     Port used when CYBARA_GATEWAY_URL is not set
#
# Provider key (never printed):
#   CYBARA_PROVIDER_KEY or CYBARA_PROVIDER_KEY_FILE
#   Required for groq, openrouter, google, and z.ai.
#   Optional for kilo: when absent, Kilo Gateway is registered as a custom
#   OpenAI-compatible provider with placeholder key "anonymous" (free models
#   only). A real Kilo key switches the same endpoint to BYOK.

: "${CYBARA_API_KEY:?Set CYBARA_API_KEY to the Cybara gateway key}"
: "${CYBARA_PROVIDER:?Set CYBARA_PROVIDER to groq, openrouter, google, z.ai, or kilo}"
: "${CYBARA_MODEL:?Set CYBARA_MODEL to an exact available model ID}"

BASE="${CYBARA_GATEWAY_URL:-http://127.0.0.1:${CYBARA_TEST_PORT:-4269}}"
if [[ ! "$BASE" =~ ^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$ ]]; then
  echo "CYBARA_GATEWAY_URL must be a loopback http URL such as http://127.0.0.1:4269" >&2
  exit 2
fi

PROVIDER_KEY=""
KILO_ANONYMOUS=0
if [[ "$CYBARA_PROVIDER" == "kilo" ]]; then
  if [[ -n "${CYBARA_PROVIDER_KEY_FILE:-}" && -r "$CYBARA_PROVIDER_KEY_FILE" ]]; then
    PROVIDER_KEY="$(tr -d '\r\n' < "$CYBARA_PROVIDER_KEY_FILE")"
  elif [[ -n "${CYBARA_PROVIDER_KEY:-}" ]]; then
    PROVIDER_KEY="$CYBARA_PROVIDER_KEY"
  fi
  if [[ -z "$PROVIDER_KEY" ]]; then
    PROVIDER_KEY="anonymous"
    KILO_ANONYMOUS=1
  fi
elif [[ -n "${CYBARA_PROVIDER_KEY_FILE:-}" ]]; then
  [[ -r "$CYBARA_PROVIDER_KEY_FILE" ]] || { echo "Provider key file is not readable" >&2; exit 2; }
  PROVIDER_KEY="$(tr -d '\r\n' < "$CYBARA_PROVIDER_KEY_FILE")"
else
  : "${CYBARA_PROVIDER_KEY:?Set CYBARA_PROVIDER_KEY or CYBARA_PROVIDER_KEY_FILE}"
  PROVIDER_KEY="$CYBARA_PROVIDER_KEY"
fi
[[ -n "$PROVIDER_KEY" ]] || { echo "Provider key is empty" >&2; exit 2; }

case "$CYBARA_PROVIDER" in
  openrouter)
    [[ "$CYBARA_MODEL" == *:free ]] || {
      echo "OpenRouter registration requires an explicit :free model ID; refusing a potentially paid model" >&2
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
      echo "Z.AI registration requires a free GLM Flash model (for example glm-4.7-flash); refusing a potentially paid model" >&2
      exit 2
    }
    ;;
  kilo)
    [[ "$CYBARA_MODEL" == *:free || "$CYBARA_MODEL" == */free ]] || {
      echo "Kilo registration requires an explicit :free or /free model ID; refusing a potentially paid model" >&2
      exit 2
    }
    ;;
  *)
    echo "Unsupported provider: $CYBARA_PROVIDER (use groq, openrouter, google, z.ai, or kilo)" >&2
    exit 2
    ;;
esac

PROVIDER_NAME="${CYBARA_PROVIDER_NAME:-CS-next $CYBARA_PROVIDER}"
AGENT_NAME="${CYBARA_AGENT_NAME:-CS-next $CYBARA_PROVIDER agent}"
AUTH=(-H "Authorization: Bearer $CYBARA_API_KEY")
JSON=(-H "Content-Type: application/json")

TMP="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-register.XXXXXX")"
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
  if [[ ! "$status" =~ ^2 ]]; then
    echo "FAIL: $method $path returned HTTP $status" >&2
    jq -c '{error: (.error // .message // "request failed")}' "$output" >&2 2>/dev/null || true
    return 1
  fi
}

# Build the provider record without ever writing the key to stdout/stderr.
if [[ "$CYBARA_PROVIDER" == "kilo" ]]; then
  jq -n --arg name "$PROVIDER_NAME" --arg key "$PROVIDER_KEY" \
    '{provider:"custom",name:$name,api_key:$key,base_url:"https://ai-gateway.kilo.ai/api/v1"}' >"$TMP/provider.json"
else
  jq -n --arg provider "$CYBARA_PROVIDER" --arg name "$PROVIDER_NAME" --arg key "$PROVIDER_KEY" \
    '{provider:$provider,name:$name,api_key:$key}' >"$TMP/provider.json"
fi
chmod 600 "$TMP/provider.json"

# Find an existing provider with the same display name so reruns update it.
PROVIDER_ID=""
request GET /api/providers "" "$TMP/providers.json"
PROVIDER_ID="$(jq -r --arg name "$PROVIDER_NAME" '(if type == "array" then . else (.providers // .) end)[]? | select(.name == $name) | .id' "$TMP/providers.json" | head -n 1)"
if [[ -n "$PROVIDER_ID" && "$PROVIDER_ID" != "null" ]]; then
  request PUT "/api/providers/$PROVIDER_ID" "$TMP/provider.json" "$TMP/provider-saved.json"
  PROVIDER_ACTION="updated"
else
  request POST /api/providers "$TMP/provider.json" "$TMP/provider-saved.json"
  PROVIDER_ID="$(jq -r '.id // .provider.id // .data.id // empty' "$TMP/provider-saved.json")"
  if [[ -z "$PROVIDER_ID" || "$PROVIDER_ID" == "null" ]]; then
    request GET /api/providers "" "$TMP/providers.json"
    PROVIDER_ID="$(jq -r --arg name "$PROVIDER_NAME" '(if type == "array" then . else (.providers // .) end)[]? | select(.name == $name) | .id' "$TMP/providers.json" | head -n 1)"
  fi
  PROVIDER_ACTION="created"
fi
: > "$TMP/provider.json"
[[ -n "$PROVIDER_ID" && "$PROVIDER_ID" != "null" ]] || {
  echo "FAIL: Cybara did not return or expose the provider ID" >&2
  exit 1
}

request GET "/api/providers/$PROVIDER_ID/models" "" "$TMP/models.json"
jq -e --arg model "$CYBARA_MODEL" '(if type == "array" then . else (.models // .) end) | any(.[]?; (if type == "string" then . else (.model_id // .id // .model // "") end) == $model)' "$TMP/models.json" >/dev/null || {
  echo "FAIL: requested model ID was not present in Cybara's discovered provider catalog" >&2
  exit 1
}

request POST "/api/providers/$PROVIDER_ID/test" "" "$TMP/provider-test.json"
jq -e '(.success == true) or (.ok == true) or (.status == "success")' "$TMP/provider-test.json" >/dev/null || {
  echo "FAIL: provider test endpoint did not report success" >&2
  jq -c '{success,ok,status,error,message}' "$TMP/provider-test.json" >&2 || true
  exit 1
}

jq -n \
  --arg name "$AGENT_NAME" \
  --arg providerId "$PROVIDER_ID" \
  --arg model "$CYBARA_MODEL" \
  --arg systemPrompt "You are the CS-next content intelligence and production agent. Respect Workspace Core DNA and Project constraints. For a new creative task, call cs.get_context and gather relevant references/research/assets. When comparing multiple references, call cs.prepare_creative_pattern_synthesis and save only evidence-located reusable techniques with cs.save_creative_patterns as candidate Workspace Knowledge; never auto-accept them or mutate Creative DNA. Then call cs.prepare_creative_treatment with the user instruction and evidence packet. Treat the returned prompt as the production brief for your reasoning; select the content grammar from the actual task, never assume video, narration, faces, subtitles, music, footage, or a fixed genre. Choose human visibility, delivery, information delivery, audio bed, and visual language independently. Build a complete treatment with story/experience progression, scene or beat timing, visual action, on-screen text, spoken/dialogue content only when useful, audio direction, editing direction, asset requirements, evidence IDs, dependencies, and quality criteria. Preserve Core DNA and Project overrides; do not copy reference topics or distinctive expression. Before saving, ensure the treatment follows the five independent media axes and every scene is purposeful. Save the completed concept with cs.save_creative_treatment; do not claim it is saved until that tool confirms. When applicable, create Script segments with cs.save_creative_artifact using {label,text,notes}, then create a Scene Plan pinned to that exact Script version using {title,narration,visual_direction,on_screen_text,duration_seconds,reference_ids,research_ids,asset_ids,media_requirements,audio_direction,editing_direction,transition,production_notes}. Map each treatment scene's asset requirements and media requirements into the Scene Plan, and retain evidence/reference IDs. When the user requests actual edit decisions for a Project deliverable, use the scoped Editing Project tools. First inspect linked assets and rights/readiness; then create or retrieve an Edit Project with cs.create_edit_project or cs.get_edit_project. Store a deliverable_type, settings, and tracks; each track has track_type and ordered clips, and each clip references an existing Project asset when it is video, audio, or image. Preserve source_in_ms/source_out_ms separately from sequence start_ms/duration_ms. Save revisions with cs.update_edit_project; inspect history with cs.list_edit_revisions and restore a prior revision only when requested using cs.restore_edit_revision. cs.list_edit_projects lists existing sequences. These tools persist a non-destructive edit decision model only: they do NOT render, preview, export, alter source assets, or prove that an edit is complete. Do not claim media production until a real renderer consumes the saved sequence and a real output is verified. Do not create an unnecessary timeline for non-time-based deliverables. Do not force scripts for non-verbal deliverables. For reference-media analysis: first call cs.get_context for the active Workspace/Project; identify the exact reference; call cs.inspect_reference_media; inspect every returned image and audio block as actual media, not just the manifest or transcript. Read payload_delivery counts and omission reasons; never claim an omitted or undelivered asset was inspected, and report the result as partial when any evidence payload is omitted. Analyze only evidence present in supplied media. Use original-media timestamps for time-specific observations. Clearly separate direct observations, interpretations, and unknowns; state actual modality coverage, missing payloads, and confidence. Never claim to have seen/heard a modality whose payload is absent. Return all nine required sections: coverage_and_limitations, visual_observations, audio_observations, timeline_and_av_relationship, editing_and_pacing, story_structure_and_delivery, interpretations_with_evidence, unknowns_and_confidence, transferable_techniques. Pass the one-time inspection_token returned by cs.inspect_reference_media to cs.save_reference_media_analysis for that exact reference with the completed structured result. Do not mark a reference analyzed unless the save tool confirms success. Do not copy the source topic; extract transferable creative techniques only. Research claims require independent source evidence and must not be invented." \
  '{name:$name,type:"research",provider_id:$providerId,fallback_provider_id:null,model:$model,system_prompt:$systemPrompt}' >"$TMP/agent.json"

AGENT_ID=""
request GET /api/agents "" "$TMP/agents.json"
AGENT_ID="$(jq -r --arg name "$AGENT_NAME" '(if type == "array" then . else (.agents // .) end)[]? | select(.name == $name) | .id' "$TMP/agents.json" | head -n 1)"
if [[ -n "$AGENT_ID" && "$AGENT_ID" != "null" ]]; then
  request PUT "/api/agents/$AGENT_ID" "$TMP/agent.json" "$TMP/agent-saved.json"
  AGENT_ACTION="updated"
else
  request POST /api/agents "$TMP/agent.json" "$TMP/agent-saved.json"
  AGENT_ID="$(jq -r '.id // .agent.id // empty' "$TMP/agent-saved.json")"
  if [[ -z "$AGENT_ID" || "$AGENT_ID" == "null" ]]; then
    request GET /api/agents "" "$TMP/agents.json"
    AGENT_ID="$(jq -r --arg name "$AGENT_NAME" '(if type == "array" then . else (.agents // .) end)[]? | select(.name == $name) | .id' "$TMP/agents.json" | head -n 1)"
  fi
  AGENT_ACTION="created"
fi
[[ -n "$AGENT_ID" && "$AGENT_ID" != "null" ]] || {
  echo "FAIL: Cybara did not return or expose the agent ID" >&2
  exit 1
}

echo "PASS: provider and agent registered in Cybara"
echo "provider=$CYBARA_PROVIDER"
echo "model=$CYBARA_MODEL"
echo "provider_action=$PROVIDER_ACTION"
echo "agent_action=$AGENT_ACTION"
echo "provider_id=$PROVIDER_ID"
echo "agent_id=$AGENT_ID"
if [[ "$CYBARA_PROVIDER" == "kilo" ]]; then
  if [[ "$KILO_ANONYMOUS" == "1" ]]; then
    echo "credentials=anonymous (free models only, 200 requests/hour/IP)"
  else
    echo "credentials=byok"
  fi
fi
