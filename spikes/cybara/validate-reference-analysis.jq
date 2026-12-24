def valid_nonnegative_number: type == "number" and isfinite and . >= 0 and . <= 600;
def timecode_seconds:
  if type == "string" and test("^[0-9]{1,2}:[0-5][0-9]:[0-5][0-9](\\.[0-9]+)?$") then
    split(":") as $parts |
    ($parts[0] | tonumber) * 3600 + ($parts[1] | tonumber) * 60 + ($parts[2] | tonumber)
  else null end;
def valid_timecode: (timecode_seconds != null and timecode_seconds <= 600);

def has_original_locator:
  if type == "object" then
    (.timestamp_seconds | valid_nonnegative_number) or
    (.original_timestamp_seconds | valid_nonnegative_number) or
    (.timestamp | valid_nonnegative_number or valid_timecode) or
    (.timecode | valid_timecode) or
    ((.start_seconds | valid_nonnegative_number) and
     (.end_seconds | valid_nonnegative_number) and .end_seconds > .start_seconds) or
    ((.time_range | type) == "object" and
      ((.time_range.start_seconds // .time_range.start) | valid_nonnegative_number) and
      ((.time_range.end_seconds // .time_range.end) | valid_nonnegative_number) and
      (.time_range.end_seconds // .time_range.end) > (.time_range.start_seconds // .time_range.start)) or
    (. as $object | ["frame_id","image_id","asset_id","source_locator","locator"] |
      any(.[]; . as $key | ($object[$key] | type == "string" and length > 0))) or
    ((.frame | type) == "string" and (.frame | length > 0)) or
    ((.frame | valid_nonnegative_number)) or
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
)
