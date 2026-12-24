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
)
