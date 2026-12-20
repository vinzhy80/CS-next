"""Assemble a bounded, Workspace-scoped context for agent execution.

This module prepares context only. It does not call a model or claim that
research, tool execution, or content generation has occurred.
"""
from __future__ import annotations

import json
from typing import Any

from engine.assets import list_assets
from engine.content import list_contents
from engine.planning import get_plan
from engine.projects import get_project
from engine.references import list_references
from engine.research import list_research_items
from engine.workspaces import WorkspaceError, get_workspace

MAX_CONTEXT_CHARS = 48_000


def build_agent_context(
    workspace_id: str,
    project_id: str,
    *,
    current_instruction: str,
    max_chars: int = MAX_CONTEXT_CHARS,
) -> dict[str, Any]:
    """Build agent context from one Workspace and one of its Projects."""
    if not isinstance(current_instruction, str) or not current_instruction.strip():
        raise WorkspaceError("Instruksi pengguna wajib diisi")
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 2_000 <= max_chars <= MAX_CONTEXT_CHARS:
        raise WorkspaceError(f"Batas konteks harus 2000–{MAX_CONTEXT_CHARS} karakter")

    workspace = get_workspace(workspace_id)
    project = get_project(workspace_id, project_id)
    references = list_references(workspace_id, project_id)
    research = list_research_items(workspace_id, project_id)
    assets = list_assets(workspace_id, project_id)
    contents = list_contents(workspace_id, project_id)
    try:
        planning = get_plan(workspace_id, project_id)
    except WorkspaceError:
        planning = None

    # Keep full user-defined DNA fields. The schema is intentionally extensible.
    context: dict[str, Any] = {
        "workspace": {
            "id": workspace["id"],
            "name": workspace["name"],
            "description": workspace.get("description", ""),
            "dna": workspace.get("dna", {}),
        },
        "project": {
            "id": project["id"],
            "title": project["title"],
            "brief": project.get("brief", ""),
            "status": project.get("status", "draft"),
        },
        "references": references,
        "research": research,
        "planning": planning,
        "media_assets": assets,
        "content_deliverables": contents,
    }

    rules = (
        "You are the production agent inside Content Studio. Work only within the active "
        "Workspace and Project context supplied below. Treat Workspace DNA as creative "
        "identity and preference, not as a restriction on research or tools. The user's "
        "current instruction takes precedence over conflicting DNA preferences. Do not "
        "invent sources, facts, tool results, media files, exports, or publication outcomes. "
        "Distinguish sourced evidence, user-provided material, and generated interpretation. "
        "When evidence is insufficient, say so. Use available tools for actions that require "
        "real execution, inspect their results, and report only what actually succeeded. "
        "Preserve the user's existing work and do not cross Workspace or Project boundaries."
    )
    encoded = json.dumps(context, ensure_ascii=False, separators=(",", ":"))
    prompt = rules + "\n\nACTIVE WORKSPACE CONTEXT (JSON):\n" + encoded
    if len(prompt) > max_chars:
        raise WorkspaceError(
            "Konteks Workspace/Project terlalu besar untuk batas saat ini; ringkas atau pilih materi yang relevan sebelum menjalankan agent"
        )

    return {
        "workspace_id": workspace_id,
        "project_id": project_id,
        "system_prompt": prompt,
        "user_message": current_instruction.strip(),
        "context_characters": len(prompt),
        "context": context,
    }
