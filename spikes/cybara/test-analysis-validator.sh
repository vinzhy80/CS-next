#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
FILTER="$SCRIPT_DIR/validate-reference-analysis.jq"
command -v jq >/dev/null 2>&1 || { echo "jq is required" >&2; exit 2; }

VALID='{
  "items":[{
    "id":"fixture-reference",
    "status":"analyzed",
    "analysis":{
      "analysis_state":"completed_by_agent",
      "sections":{
        "coverage_and_limitations":{"visual":"complete","audio":"complete"},
        "visual_observations":[{"timestamp_seconds":1.25,"observation":"A person enters the room."}],
        "audio_observations":[{"start_seconds":2.0,"end_seconds":2.8,"detail":"A spoken phrase is audible."}],
        "timeline_and_av_relationship":[{"frame_id":"frame-1","detail":"Speech overlaps the entrance."}],
        "editing_and_pacing":{"pacing":"steady"},
        "story_structure_and_delivery":{"stages":["setup","reveal"]},
        "interpretations_with_evidence":[{"interpretation":"The entrance functions as a reveal.","evidence":["frame-1","audio-2"]}],
        "unknowns_and_confidence":{"unknowns":[],"confidence":"medium"},
        "transferable_techniques":[{"technique":"Delay the reveal until the audio cue."}]
      }
    }
  }]
}'

if ! jq -e --arg ref fixture-reference -f "$FILTER" <<<"$VALID" >/dev/null; then
  echo "FAIL: valid evidence-linked analysis was rejected" >&2
  exit 1
fi

MISSING_VISUAL_LOCATOR="$(jq '.items[0].analysis.sections.visual_observations[0] |= del(.timestamp_seconds)' <<<"$VALID")"
if jq -e --arg ref fixture-reference -f "$FILTER" <<<"$MISSING_VISUAL_LOCATOR" >/dev/null; then
  echo "FAIL: visual observation without original-media locator was accepted" >&2
  exit 1
fi

MISSING_AUDIO_LOCATOR="$(jq '.items[0].analysis.sections.audio_observations[0] |= del(.start_seconds, .end_seconds)' <<<"$VALID")"
if jq -e --arg ref fixture-reference -f "$FILTER" <<<"$MISSING_AUDIO_LOCATOR" >/dev/null; then
  echo "FAIL: audio observation without original-media locator was accepted" >&2
  exit 1
fi

MALFORMED_TIMESTAMP="$(jq '.items[0].analysis.sections.visual_observations[0].timestamp_seconds = "not-a-time"' <<<"$VALID")"
if jq -e --arg ref fixture-reference -f "$FILTER" <<<"$MALFORMED_TIMESTAMP" >/dev/null; then
  echo "FAIL: malformed timestamp string was accepted as a media locator" >&2
  exit 1
fi

NEGATIVE_TIMESTAMP="$(jq '.items[0].analysis.sections.visual_observations[0].timestamp_seconds = -1' <<<"$VALID")"
if jq -e --arg ref fixture-reference -f "$FILTER" <<<"$NEGATIVE_TIMESTAMP" >/dev/null; then
  echo "FAIL: negative timestamp was accepted as a media locator" >&2
  exit 1
fi

OUT_OF_RANGE_TIMESTAMP="$(jq '.items[0].analysis.sections.visual_observations[0].timestamp_seconds = 601' <<<"$VALID")"
if jq -e --arg ref fixture-reference -f "$FILTER" <<<"$OUT_OF_RANGE_TIMESTAMP" >/dev/null; then
  echo "FAIL: timestamp beyond the supported 600-second media duration was accepted" >&2
  exit 1
fi

OUT_OF_RANGE_TIMECODE="$(jq '.items[0].analysis.sections.visual_observations[0].timestamp_seconds = null | .items[0].analysis.sections.visual_observations[0].timecode = "00:10:01"' <<<"$VALID")"
if jq -e --arg ref fixture-reference -f "$FILTER" <<<"$OUT_OF_RANGE_TIMECODE" >/dev/null; then
  echo "FAIL: timecode beyond the supported 600-second media duration was accepted" >&2
  exit 1
fi

EMPTY_LOCATOR_ID="$(jq '.items[0].analysis.sections.visual_observations[0] |= (del(.timestamp_seconds) + {frame_id:""})' <<<"$VALID")"
if jq -e --arg ref fixture-reference -f "$FILTER" <<<"$EMPTY_LOCATOR_ID" >/dev/null; then
  echo "FAIL: empty frame ID was accepted as a media locator" >&2
  exit 1
fi

MISSING_INTERPRETATION_EVIDENCE="$(jq '.items[0].analysis.sections.interpretations_with_evidence[0].evidence = []' <<<"$VALID")"
if jq -e --arg ref fixture-reference -f "$FILTER" <<<"$MISSING_INTERPRETATION_EVIDENCE" >/dev/null; then
  echo "FAIL: interpretation without supporting evidence was accepted" >&2
  exit 1
fi

echo "PASS: multimodal acceptance validator accepts grounded analysis and rejects missing visual/audio locators or interpretation evidence."
