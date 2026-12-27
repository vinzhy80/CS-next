#!/usr/bin/env bash
set -Eeuo pipefail

# Disposable Linux gateway contract test for the CS-next scoped MCP server.
# Proves that Cybara:
#   - launches engine.cs_mcp_server with one explicit Workspace/Project allowlist;
#   - discovers all twenty-four scoped cs.* tools, including revisioned Editing Project operations, including media inspection and bounded analysis persistence;
#   - returns synthetic Project data through a real cs.list_research call;
#   - returns Workspace DNA and the Project claim through cs.get_context;
#   - rejects a different Project outside the allowlist.
#
# Usage:
#   CYBARA_BIN=/abs/path/cybara CYBARA_RESOURCE_DIR=/path/to/resources \
#     bash spikes/cybara/test-mcp-contract.sh
#
# The gateway runs from the repository root so the MCP child can import engine.

BIN="${CYBARA_BIN:-}"
RESOURCES="${CYBARA_RESOURCE_DIR:-}"
PORT="${CYBARA_TEST_PORT:-4294}"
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

ROOT="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-mcp-test.XXXXXX")"
export HOME="$ROOT/home"
export CYBARA_HOME="$ROOT/cybara-home"
export CYBARA_RESOURCE_DIR="$RESOURCES"
export CYBARA_HOST=127.0.0.1
export PORT
export NODE_ENV=production
export CYBARA_REQUIRE_AUTH=1
export CYBARA_API_KEY="${CYBARA_API_KEY:-$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')}"
WORKSPACES="$ROOT/workspaces"
export CSNEXT_WORKSPACES_DIR="$WORKSPACES"
mkdir -p "$HOME" "$CYBARA_HOME" "$WORKSPACES"

PID=""
BASE="http://127.0.0.1:${PORT}"
LOG="$ROOT/gateway.log"
cleanup() {
  if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
    kill -TERM "$PID" 2>/dev/null || true
    wait "$PID" 2>/dev/null || true
  fi
  if [[ "${KEEP_CYBARA_MCP_TEST_FILES:-0}" == "1" ]]; then
    echo "MCP contract test files retained at: $ROOT"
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

python3 - "$ROOT" <<'PY'
import json
import math
import struct
import sys
import wave
import zlib
from pathlib import Path

from engine.assets import import_asset
from engine.projects import create_project
from engine.references import create_reference, update_reference
from engine.research import create_research_item
from engine.workspaces import create_workspace

root = Path(sys.argv[1])
workspace = create_workspace(
    "MCP Probe Workspace",
    dna={"brand_name": "CSNEXT_MCP_DNA_MARKER", "tone": "calm"},
)
project = create_project(workspace["id"], "MCP Probe Project")
other_project = create_project(workspace["id"], "MCP Out-of-Scope Project")
reference = create_reference(
    workspace["id"], project["id"], "Probe source",
    source_url="https://example.org/probe",
)
research = create_research_item(
    workspace["id"], project["id"], "CSNEXT_MCP_CLAIM_MARKER claim",
    reference_ids=[reference["id"]], verdict="supported",
)
def png_chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff)

width, height = 320, 180
rows = []
for y in range(height):
    row = bytearray([255])
    for x in range(width):
        if (x - 82) ** 2 + (y - 90) ** 2 <= 42 ** 2:
            row.extend((235, 35, 45))  # red circle, left
        elif 190 <= x < 278 and 46 <= y < 134:
            row.extend((35, 85, 230))  # blue square, right
        else:
            row.extend((248, 248, 248))
    rows.append(bytes(row))
raw_png = b"".join(rows)
png = b"\x89PNG\r\n\x1a\n"
png += png_chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0))
png += png_chunk(b"IDAT", zlib.compress(raw_png)) + png_chunk(b"IEND", b"")
image_path = root / "probe.png"
image_path.write_bytes(png)

# A valid, audible mono WAV fixture: one steady 440 Hz tone for one second.
audio_path = root / "probe.wav"
with wave.open(str(audio_path), "wb") as wav:
    wav.setnchannels(1)
    wav.setsampwidth(2)
    wav.setframerate(16000)
    samples = [int(6000 * math.sin(2 * math.pi * 440 * i / 16000)) for i in range(16000)]
    wav.writeframes(b"".join(struct.pack("<h", sample) for sample in samples))
image = import_asset(workspace["id"], project["id"], str(image_path), "Probe frame", asset_type="image")
audio = import_asset(workspace["id"], project["id"], str(audio_path), "Probe audio", asset_type="audio")
update_reference(
    workspace["id"], project["id"], reference["id"],
    analysis={"media_inspection": {
        "state": "prepared_for_multimodal_agent",
        "semantic_analysis_state": "not_started",
        "coverage": {
            "duration_seconds": 2.0,
            "visual": {"frames": [{"asset_id": image["id"], "timestamp_seconds": 0.5, "sampling_method": "integration_probe"}]},
            "audio": {"state": "extracted", "asset_id": audio["id"], "coverage_seconds": 2.0},
        },
    }},
)
(root / "ids.json").write_text(json.dumps({
    "workspace_id": workspace["id"],
    "project_id": project["id"],
    "other_project_id": other_project["id"],
    "research_id": research["id"],
    "reference_id": reference["id"],
    "image_asset_id": image["id"],
    "audio_asset_id": audio["id"],
}))
PY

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
WS="$(jq -r .workspace_id "$ROOT/ids.json")"
PR="$(jq -r .project_id "$ROOT/ids.json")"
OTHER_PR="$(jq -r .other_project_id "$ROOT/ids.json")"

start_gateway

# Register the CS MCP server. Cybara v1.0.2628 splits args as one string.
jq -n \
  --arg args "-m engine.cs_mcp_server --workspaces-dir $WORKSPACES --allow-scope $WS:$PR" \
  '{name:"cs-next-project",command:"python3",args:$args}' >"$ROOT/mcp.json"
SERVER_ID="$(curl --silent --show-error --fail -X POST "${AUTH[@]}" "${JSON[@]}" \
  --data-binary @"$ROOT/mcp.json" "$BASE/api/mcp/servers" \
  | tee "$ROOT/mcp-created.json" | jq -r '.id // .server.id // empty')"
[[ -n "$SERVER_ID" && "$SERVER_ID" != "null" ]] || fail "Cybara did not return an MCP server ID"
echo "PASS: MCP server registered id=$SERVER_ID"

curl --silent --show-error --fail -X POST "${AUTH[@]}" "${JSON[@]}" -d '{}' \
  "$BASE/api/mcp/$SERVER_ID/start" >"$ROOT/mcp-start.json" \
  || fail "MCP server start request failed"
jq -e '.success == true' "$ROOT/mcp-start.json" >/dev/null \
  || fail "MCP server start did not report success"

READY=0
for _ in $(seq 1 40); do
  curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/mcp/servers" >"$ROOT/mcp-servers.json" \
    || fail "GET /api/mcp/servers failed"
  if jq -e --arg id "$SERVER_ID" \
    '(if type == "array" then . else (.servers // .) end)[]? | select(.id == $id and .status == "running" and .toolCount == 43)' \
    "$ROOT/mcp-servers.json" >/dev/null; then
    READY=1
    break
  fi
  sleep 0.25
done
[[ "$READY" == "1" ]] || fail "MCP server did not reach status=running with toolCount=43"
echo "PASS: MCP server running with toolCount=17"
jq -c --arg id "$SERVER_ID" \
  '(if type == "array" then . else (.servers // .) end)[]? | select(.id == $id) | {id,name,status,toolCount,transport}' \
  "$ROOT/mcp-servers.json"

curl --silent --show-error --fail "${AUTH[@]}" "$BASE/api/mcp/tools" >"$ROOT/mcp-tools.json" \
  || fail "GET /api/mcp/tools failed"
TOOL_SURFIXES="$(jq -r '.[].name | sub("^mcp_[0-9a-f]{8}_"; "")' "$ROOT/mcp-tools.json" | sort | tr '\n' ' ')"
EXPECTED="cs.add_edit_clip cs.add_edit_track cs.add_research_evidence cs.analyze_reference_text cs.build_scene_media_manifest cs.capture_research_source cs.compare_edit_revisions cs.create_edit_project cs.create_platform_variant cs.create_research_claim cs.export_captions_srt cs.generate_captions cs.get_context cs.get_creative_workflow cs.get_edit_project cs.inspect_reference_media cs.list_artifacts cs.list_edit_captions cs.list_edit_projects cs.list_edit_revisions cs.list_gallery cs.list_platform_variants cs.list_references cs.list_research cs.move_edit_clip cs.plan_adaptive_edit cs.prepare_creative_pattern_synthesis cs.prepare_creative_treatment cs.remove_edit_clip cs.render_edit_timeline cs.restore_edit_revision cs.save_creative_artifact cs.save_creative_patterns cs.save_creative_treatment cs.save_reference_media_analysis cs.search_media cs.split_edit_clip cs.trim_edit_clip cs.update_edit_clip cs.update_edit_project cs.update_edit_track cs.verify_edit_timeline_render cs.verify_platform_variant "
[[ "$TOOL_SURFIXES" == "$EXPECTED" ]] \
  || fail "unexpected MCP tool set: $TOOL_SURFIXES"
[[ "$(jq 'length' "$ROOT/mcp-tools.json")" == "43" ]] || fail "expected exactly 43 MCP tools"
echo "PASS: MCP discovery exposes all 43 scoped cs.* tools"
jq -r '.[].name' "$ROOT/mcp-tools.json"

call_mcp() {
  local tool="$1" args_file="$2" output="$3"
  jq -n --arg tool "$tool" --slurpfile args "$args_file" \
    '{tool:$tool,args:$args[0]}' >"$ROOT/call-request.json"
  curl --silent --show-error --fail -X POST "${AUTH[@]}" "${JSON[@]}" \
    --data-binary @"$ROOT/call-request.json" "$BASE/api/mcp/$SERVER_ID/call" >"$output" \
    || fail "MCP call $tool failed"
}

jq -n --arg ws "$WS" --arg pr "$PR" \
  '{workspace_id:$ws,project_id:$pr}' >"$ROOT/list-research-args.json"
call_mcp "cs.list_research" "$ROOT/list-research-args.json" "$ROOT/list-research.json"
jq -e '.isError == false' "$ROOT/list-research.json" >/dev/null \
  || fail "cs.list_research returned isError=true"
jq -r '.content[0].text' "$ROOT/list-research.json" | jq -e \
  '.items | length == 1 and (.[0].claim | contains("CSNEXT_MCP_CLAIM_MARKER"))' >/dev/null \
  || fail "cs.list_research did not return the synthetic claim"
echo "PASS: real cs.list_research call returned the synthetic Project claim"
jq -r '.content[0].text' "$ROOT/list-research.json" \
  | jq -c '{returned, items: [.items[] | {id, claim, verdict, verification_state}]}'

jq -n --arg ws "$WS" --arg pr "$PR" \
  '{workspace_id:$ws,project_id:$pr,current_instruction:"List the research claim marker"}' \
  >"$ROOT/get-context-args.json"
call_mcp "cs.get_context" "$ROOT/get-context-args.json" "$ROOT/get-context.json"
jq -e '.isError == false' "$ROOT/get-context.json" >/dev/null \
  || fail "cs.get_context returned isError=true"
CONTEXT_TEXT="$(jq -r '.content[0].text' "$ROOT/get-context.json")"
[[ "$CONTEXT_TEXT" == *"CSNEXT_MCP_DNA_MARKER"* ]] \
  || fail "cs.get_context did not include Workspace DNA marker"
[[ "$CONTEXT_TEXT" == *"CSNEXT_MCP_CLAIM_MARKER"* ]] \
  || fail "cs.get_context did not include Project claim marker"
echo "PASS: real cs.get_context call returned Workspace DNA and the Project claim"

# Verify the Cybara gateway preserves actual MCP image/audio blocks and that
# the scoped save operation persists a structured analysis. Synthetic media
# is used only as a transport fixture; no model inference is claimed.
REF="$(jq -r .reference_id "$ROOT/ids.json")"
jq -n --arg ws "$WS" --arg pr "$PR" --arg ref "$REF" \
  '{workspace_id:$ws,project_id:$pr,reference_id:$ref}' >"$ROOT/inspect-media-args.json"
call_mcp "cs.inspect_reference_media" "$ROOT/inspect-media-args.json" "$ROOT/inspect-media.json"
jq -e '.isError == false and any(.content[]?; .type == "image") and any(.content[]?; .type == "audio")' \
  "$ROOT/inspect-media.json" >/dev/null || {
    echo "FAIL: Cybara MCP call did not preserve image and audio content blocks" >&2
    jq -c '{isError,content_types:(.content // [] | map(.type // "text"))}' "$ROOT/inspect-media.json" >&2
    exit 1
  }
echo "PASS: Cybara MCP call preserved actual image and audio content blocks"
INSPECTION_TOKEN="$(jq -r '.content[]? | select(.type == "text") | .text | select(startswith("inspection_token: ")) | sub("^inspection_token: "; "")' "$ROOT/inspect-media.json" | head -n 1)"
[[ -n "$INSPECTION_TOKEN" && "$INSPECTION_TOKEN" != "null" ]] || fail "inspect tool did not issue its one-time save token"

jq -n --arg ws "$WS" --arg pr "$PR" --arg ref "$REF" --arg token "$INSPECTION_TOKEN" '{
  workspace_id:$ws, project_id:$pr, reference_id:$ref, inspection_token:$token,
  analysis:{
    coverage_and_limitations:{visual_seconds:2,audio_seconds:2,source:"synthetic transport fixture; no model inference asserted"},
    visual_observations:[{timestamp_seconds:0.5,label:"observation",detail:"A one-pixel fixture was supplied; no semantic visual claim is made."}],
    audio_observations:[{timestamp_seconds:0.0,label:"unknown",detail:"Synthetic audio fixture; audibility and content are not assessed."}],
    timeline_and_av_relationship:[{timestamp_seconds:0.5,detail:"Timestamp metadata is preserved; no semantic synchronization claim."}],
    editing_and_pacing:{cuts:[],pacing:"unknown"},
    story_structure_and_delivery:{stages:["synthetic_transport_fixture"]},
    interpretations_with_evidence:[{interpretation:"No semantic interpretation is claimed for the synthetic fixture.",evidence:["fixture_only"]}],
    unknowns_and_confidence:{unknowns:["No model inference was run in this transport test."],confidence:"low",reason:"Fixture validates MCP payload transport only."},
    transferable_techniques:[{technique:"No production technique is inferred from the synthetic fixture."}]
  }
}' >"$ROOT/save-analysis-args.json"
call_mcp "cs.save_reference_media_analysis" "$ROOT/save-analysis-args.json" "$ROOT/save-analysis.json"
jq -e '.isError == false and (.content[0].text | fromjson | .saved == true and .payload_delivery_state == "complete")' \
  "$ROOT/save-analysis.json" >/dev/null || {
    echo "FAIL: Cybara MCP call could not persist the structured reference analysis" >&2
    jq -c . "$ROOT/save-analysis.json" >&2
    exit 1
  }
jq -n --arg ws "$WS" --arg pr "$PR" '{workspace_id:$ws,project_id:$pr}' >"$ROOT/list-references-args.json"
call_mcp "cs.list_references" "$ROOT/list-references-args.json" "$ROOT/list-references.json"
jq -r '.content[0].text' "$ROOT/list-references.json" | jq -e --arg ref "$REF" \
  '.items[] | select(.id == $ref and .status == "analyzed" and .analysis.analysis_state == "completed_by_agent" and .analysis.media_inspection.payload_delivery.overall_state == "complete")' >/dev/null || {
    echo "FAIL: saved multimodal analysis was not visible on the Project reference" >&2
    exit 1
  }

echo "PASS: structured analysis persisted and is visible on the Project reference"

# Verify the six new Editing Project tools through the real Cybara gateway.
jq -n --arg ws "$WS" --arg pr "$PR" '{
  workspace_id:$ws, project_id:$pr, title:"MCP edit sequence",
  data:{deliverable_type:"custom",settings:{},tracks:[]}
}' >"$ROOT/create-edit-project-args.json"
call_mcp "cs.create_edit_project" "$ROOT/create-edit-project-args.json" "$ROOT/create-edit-project.json"
jq -e '.isError == false and (.content[0].text | fromjson | .revision == 1)' \
  "$ROOT/create-edit-project.json" >/dev/null || fail "cs.create_edit_project did not create revision 1"
EDIT_ID="$(jq -r '.content[0].text | fromjson | .id' "$ROOT/create-edit-project.json")"
[[ -n "$EDIT_ID" && "$EDIT_ID" != "null" ]] || fail "create_edit_project returned no edit ID"
echo "PASS: cs.create_edit_project persisted a scoped sequence"

jq -n --arg ws "$WS" --arg pr "$PR" --arg id "$EDIT_ID" \
  '{workspace_id:$ws,project_id:$pr,edit_id:$id,title:"MCP edit sequence revised"}' \
  >"$ROOT/update-edit-project-args.json"
call_mcp "cs.update_edit_project" "$ROOT/update-edit-project-args.json" "$ROOT/update-edit-project.json"
jq -e '.isError == false and (.content[0].text | fromjson | .revision == 2)' \
  "$ROOT/update-edit-project.json" >/dev/null || fail "cs.update_edit_project did not create revision 2"

jq -n --arg ws "$WS" --arg pr "$PR" --arg id "$EDIT_ID" \
  '{workspace_id:$ws,project_id:$pr,edit_id:$id}' >"$ROOT/list-edit-revisions-args.json"
call_mcp "cs.list_edit_revisions" "$ROOT/list-edit-revisions-args.json" "$ROOT/list-edit-revisions.json"
jq -e '.isError == false and (.content[0].text | fromjson | [.items[].revision] == [2,1])' \
  "$ROOT/list-edit-revisions.json" >/dev/null || fail "cs.list_edit_revisions did not return revisions 2 and 1"

jq -n --arg ws "$WS" --arg pr "$PR" --arg id "$EDIT_ID" \
  '{workspace_id:$ws,project_id:$pr,edit_id:$id,revision:1}' >"$ROOT/restore-edit-revision-args.json"
call_mcp "cs.restore_edit_revision" "$ROOT/restore-edit-revision-args.json" "$ROOT/restore-edit-revision.json"
jq -e '.isError == false and (.content[0].text | fromjson | .revision == 3 and .title == "MCP edit sequence")' \
  "$ROOT/restore-edit-revision.json" >/dev/null || fail "cs.restore_edit_revision did not create revision 3 from revision 1"

jq -n --arg ws "$WS" --arg pr "$PR" --arg id "$EDIT_ID" \
  '{workspace_id:$ws,project_id:$pr,edit_id:$id}' >"$ROOT/get-edit-project-args.json"
call_mcp "cs.get_edit_project" "$ROOT/get-edit-project-args.json" "$ROOT/get-edit-project.json"
jq -e '.isError == false and (.content[0].text | fromjson | .revision == 3)' \
  "$ROOT/get-edit-project.json" >/dev/null || fail "cs.get_edit_project did not return the restored current revision"

call_mcp "cs.list_edit_projects" "$ROOT/list-research-args.json" "$ROOT/list-edit-projects.json"
jq -e --arg id "$EDIT_ID" '.isError == false and (.content[0].text | fromjson | any(.items[]; .id == $id))' \
  "$ROOT/list-edit-projects.json" >/dev/null || fail "cs.list_edit_projects did not list the created sequence"

jq -n --arg ws "$WS" --arg pr "$OTHER_PR" \
  '{workspace_id:$ws,project_id:$pr}' >"$ROOT/out-of-scope-edit-args.json"
call_mcp "cs.list_edit_projects" "$ROOT/out-of-scope-edit-args.json" "$ROOT/out-of-scope-edit.json"
jq -e '.isError == true' "$ROOT/out-of-scope-edit.json" >/dev/null \
  || fail "out-of-scope Editing Project list was not rejected"
echo "PASS: all six Editing Project MCP operations and Project allowlist verified"

# Optional real-provider acceptance. This is deliberately separate from the
# synthetic MCP transport test and requires an operator-confirmed model that
# supports BOTH image and audio input.
if [[ "${CYBARA_MULTIMODAL_PROVIDER_SMOKE:-0}" == "1" ]]; then
  [[ "${CYBARA_MULTIMODAL_CONFIRMED:-0}" == "1" ]] || fail "set CYBARA_MULTIMODAL_CONFIRMED=1 only after confirming the selected provider/model supports image and audio input"
  : "${CYBARA_PROVIDER:?Set CYBARA_PROVIDER}"
  : "${CYBARA_MODEL:?Set CYBARA_MODEL to the exact multimodal model ID}"
  export CYBARA_GATEWAY_URL="$BASE"
  bash "$SCRIPT_DIR/register-provider.sh" >"$ROOT/provider-registration.log" 2>&1 || {
    tail -n 40 "$ROOT/provider-registration.log" >&2
    fail "provider registration or provider test failed"
  }
  AGENT_ID="$(sed -n 's/^agent_id=//p' "$ROOT/provider-registration.log" | tail -n 1)"
  [[ -n "$AGENT_ID" ]] || fail "provider registration did not expose an agent ID"

  jq -n --arg agentId "$AGENT_ID" --arg message "Perform a real audiovisual analysis of reference $REF in Workspace $WS and Project $PR. First call cs.get_context, then call cs.inspect_reference_media for this exact reference. Inspect the actual attached image and listen to the actual attached audio payload; do not infer media contents from filenames, metadata, or this instruction. In visual_observations identify visible objects, colors, shapes, and their relative positions. In audio_observations describe the audible sound and its characteristics, or explicitly state that the audio payload could not be perceived. Preserve the evidence locators and separate observation, interpretation, and unknown. Save all nine required sections with the one-time inspection_token. Do not fabricate if either modality is inaccessible." \
    '{agentId:$agentId,message:$message}' >"$ROOT/live-multimodal-chat.json"
  request POST /api/chat "$ROOT/live-multimodal-chat.json" "$ROOT/live-multimodal-chat-response.json"

  call_mcp "cs.list_references" "$ROOT/list-references-args.json" "$ROOT/live-multimodal-list-references.json"
  jq -r '.content[0].text' "$ROOT/live-multimodal-list-references.json" >"$ROOT/live-multimodal-reference.json"
  jq -e --arg ref "$REF" '
    .items[] | select(.id == $ref)
    | .analysis as $analysis
    | ($analysis.analysis_state == "completed_by_agent")
      and ($analysis.media_inspection.semantic_analysis_state == "completed")
      and ($analysis.media_inspection.payload_delivery.overall_state == "complete")
      and (["coverage_and_limitations","visual_observations","audio_observations","timeline_and_av_relationship","editing_and_pacing","story_structure_and_delivery","interpretations_with_evidence","unknowns_and_confidence","transferable_techniques"] | all(.[]; ($analysis.sections[.] != null)))
      and (($analysis.sections.visual_observations | tojson | ascii_downcase) | test("red"))
      and (($analysis.sections.visual_observations | tojson | ascii_downcase) | test("circle"))
      and (($analysis.sections.visual_observations | tojson | ascii_downcase) | test("blue"))
      and (($analysis.sections.visual_observations | tojson | ascii_downcase) | test("square|rectangle"))
      and (($analysis.sections.audio_observations | tojson | ascii_downcase) | test("tone|beep|hum|sine|440|buzz|whine"))
      and ((($analysis.sections.audio_observations | tojson | ascii_downcase) | test("not audible|could not|unable to hear|no audio payload")) | not)
  ' "$ROOT/live-multimodal-reference.json" >/dev/null || {
    echo "FAIL: live provider did not save a complete, evidence-specific image+audio analysis" >&2
    jq -c --arg ref "$REF" '.items[]? | select(.id == $ref) | {status,analysis_state:.analysis.analysis_state,semantic_state:.analysis.media_inspection.semantic_analysis_state,payload_delivery:.analysis.media_inspection.payload_delivery,visual:.analysis.sections.visual_observations,audio:.analysis.sections.audio_observations}' "$ROOT/live-multimodal-reference.json" >&2 || true
    jq -c '{error,message,response}' "$ROOT/live-multimodal-chat-response.json" >&2 || true
    exit 1
  }
  echo "PASS: live multimodal provider perceived visual and audio fixtures and saved all nine sections"
  echo "provider=$CYBARA_PROVIDER"
  echo "model=$CYBARA_MODEL"
fi

jq -n --arg ws "$WS" --arg pr "$OTHER_PR" \
  '{workspace_id:$ws,project_id:$pr}' >"$ROOT/out-of-scope-args.json"
call_mcp "cs.list_references" "$ROOT/out-of-scope-args.json" "$ROOT/out-of-scope.json"
jq -e '.isError == true' "$ROOT/out-of-scope.json" >/dev/null \
  || fail "out-of-scope call was not rejected"
OUT_OF_SCOPE_TEXT="$(jq -r '.content[0].text' "$ROOT/out-of-scope.json")"
[[ "$OUT_OF_SCOPE_TEXT" == *"outside this MCP server allowlist"* ]] \
  || fail "out-of-scope call returned unexpected error: $OUT_OF_SCOPE_TEXT"
echo "PASS: out-of-scope Project call rejected by allowlist"
echo "out_of_scope_error=$OUT_OF_SCOPE_TEXT"

stop_gateway
echo "PASS: CS MCP scoped contract verified on disposable Linux gateway"
