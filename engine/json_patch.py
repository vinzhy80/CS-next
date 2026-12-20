"""Safe JSON Merge Patch helper for user-owned extensible metadata."""
from __future__ import annotations

import copy
import json
from typing import Any


def merge_json_object(target: dict[str, Any], patch: Any, field: str) -> dict[str, Any]:
    """Apply RFC 7396 object merge semantics without mutating the input.

    Object members merge recursively; null removes a member; arrays and scalar
    values replace the previous value. The top-level patch must be an object.
    """
    if not isinstance(patch, dict):
        raise ValueError(f"{field} patch harus berupa objek JSON")
    try:
        json.dumps(patch, ensure_ascii=False, allow_nan=False)
        result = copy.deepcopy(target)
        for key, value in patch.items():
            if value is None:
                result.pop(key, None)
            elif isinstance(value, dict):
                previous = result.get(key)
                result[key] = merge_json_object(
                    previous if isinstance(previous, dict) else {}, value, field
                )
            else:
                result[key] = copy.deepcopy(value)
        encoded = json.dumps(result, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError(f"{field} harus berisi JSON yang valid") from exc
    if len(encoded.encode("utf-8")) > 32_000:
        raise ValueError(f"{field} maksimal 32 KB")
    return result
