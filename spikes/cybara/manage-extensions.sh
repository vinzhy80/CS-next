#!/usr/bin/env bash
set -Eeuo pipefail

# Operator CLI for adding Cybara MCP servers and skills to a running loopback
# gateway. AI agents use the cs-next-extensions MCP tools for the same registry
# search/install operations; this script is the explicit operator path.
#
# Usage:
#   CYBARA_API_KEY=... bash spikes/cybara/manage-extensions.sh list
#   CYBARA_API_KEY=... bash spikes/cybara/manage-extensions.sh search-skills "content plan"
#   CYBARA_API_KEY=... bash spikes/cybara/manage-extensions.sh search-mcp "youtube transcript"
#   CYBARA_API_KEY=... bash spikes/cybara/manage-extensions.sh create-skill "Content Brief Helper" /path/SKILL.md "Optional description"
#   CYBARA_API_KEY=... bash spikes/cybara/manage-extensions.sh install-skill <slug> [registry]
#   CYBARA_TRUSTED_ACTION=1 CYBARA_API_KEY=... bash spikes/cybara/manage-extensions.sh install-mcp <id>
#   CYBARA_TRUSTED_ACTION=1 CYBARA_API_KEY=... bash spikes/cybara/manage-extensions.sh install-mcp --package <package>
#
# Optional environment:
#   CYBARA_GATEWAY_URL   Loopback gateway URL (default http://127.0.0.1:4269)
#   CYBARA_TEST_PORT     Gateway port when CYBARA_GATEWAY_URL is not set
#   CYBARA_ALLOW_SUSPICIOUS=1  Allow installing a skill flagged suspicious (not default)

: "${CYBARA_API_KEY:?Set CYBARA_API_KEY to the Cybara gateway key}"

BASE="${CYBARA_GATEWAY_URL:-http://127.0.0.1:${CYBARA_TEST_PORT:-4269}}"
if [[ ! "$BASE" =~ ^http://(127\.0\.0\.1|localhost|\[::1\]):[0-9]{1,5}$ ]]; then
  echo "CYBARA_GATEWAY_URL must be a loopback http URL such as http://127.0.0.1:4269" >&2
  exit 2
fi
for tool in curl jq; do
  command -v "$tool" >/dev/null 2>&1 || { echo "$tool is required" >&2; exit 2; }
done

AUTH=(-H "Authorization: Bearer $CYBARA_API_KEY")
JSON=(-H "Content-Type: application/json")
TMP="$(mktemp -d "${TMPDIR:-/tmp}/csnext-cybara-extensions.XXXXXX")"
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
  echo "FAIL: $1 returned HTTP $REQUEST_STATUS" >&2
  jq -c '{error: (.error // .message // "request failed")}' "$2" >&2 2>/dev/null || true
  exit 1
}

require_success() {
  local output="$1" label="$2"
  jq -e '.success == true' "$output" >/dev/null || {
    echo "FAIL: $label did not succeed" >&2
    jq -c '{error: (.error // .message // "request failed")}' "$output" >&2 2>/dev/null || true
    exit 1
  }
}

validate_slug() {
  [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$ ]] || { echo "Invalid skill slug: $1" >&2; exit 2; }
}

validate_registry() {
  [[ "$1" == "clawhub" || "$1" == "skills.sh" || "$1" == "github" ]] || {
    echo "Registry must be clawhub, skills.sh, or github" >&2; exit 2;
  }
}

validate_mcp_identifier() {
  [[ "$1" =~ ^[A-Za-z0-9@][A-Za-z0-9._/@:+-]{0,199}$ ]] || { echo "Invalid MCP registry id/package: $1" >&2; exit 2; }
}

COMMAND="${1:-}"
[[ -n "$COMMAND" ]] || { echo "Usage: manage-extensions.sh <list|search-skills|search-mcp|create-skill|install-skill|install-mcp> ..." >&2; exit 2; }
shift

case "$COMMAND" in
  list)
    request GET /api/mcp/servers "" "$TMP/servers.json"
    [[ "$REQUEST_STATUS" =~ ^2 ]] || fail_http "GET /api/mcp/servers" "$TMP/servers.json"
    request GET /api/skills/status "" "$TMP/skills.json"
    [[ "$REQUEST_STATUS" =~ ^2 ]] || fail_http "GET /api/skills/status" "$TMP/skills.json"
    jq -n --slurpfile servers "$TMP/servers.json" --slurpfile skills "$TMP/skills.json" '{
      mcp_servers: [($servers[0] | if type == "array" then . else (.servers // .) end)[] | {id, name, status, toolCount, transport}],
      skills: {summary: $skills[0].summary, items: [($skills[0].skills // [])[] | {name, source, eligible, disabled}]}
    }'
    ;;
  search-skills)
    QUERY="${1:-}"
    [[ -n "$QUERY" ]] || { echo "Usage: manage-extensions.sh search-skills <query>" >&2; exit 2; }
    curl --silent --show-error --fail -G "${AUTH[@]}" \
      --data-urlencode "q=$QUERY" --data-urlencode "limit=10" \
      "$BASE/api/skills/registry/search" >"$TMP/results.json" || {
      echo "FAIL: skill registry search failed" >&2; exit 1;
    }
    jq '{registries, skills: [(.skills // [])[:20][] | {slug, name, description: ((.description // "")[:500]), registry}]}' "$TMP/results.json"
    ;;
  search-mcp)
    QUERY="${1:-}"
    [[ -n "$QUERY" ]] || { echo "Usage: manage-extensions.sh search-mcp <query>" >&2; exit 2; }
    curl --silent --show-error --fail -G "${AUTH[@]}" \
      --data-urlencode "q=$QUERY" \
      "$BASE/api/mcp/registry/search" >"$TMP/results.json" || {
      echo "FAIL: MCP registry search failed" >&2; exit 1;
    }
    jq '[(if type == "array" then . else (.servers // .results // []) end)[:20][] | {id, name, description: ((.description // "")[:500]), registry, package, installType}]' "$TMP/results.json"
    ;;
  create-skill)
    NAME="${1:-}"
    CONTENT_FILE="${2:-}"
    DESCRIPTION="${3:-}"
    [[ -n "$NAME" && -n "$CONTENT_FILE" ]] || {
      echo "Usage: manage-extensions.sh create-skill <name> <content-file> [description]" >&2; exit 2;
    }
    [[ -f "$CONTENT_FILE" && -s "$CONTENT_FILE" ]] || { echo "Skill content file is missing or empty" >&2; exit 2; }
    SIZE="$(wc -c < "$CONTENT_FILE")"
    ((SIZE <= 65536)) || { echo "Skill content exceeds 64 KiB" >&2; exit 2; }
    python3 - "$NAME" "$DESCRIPTION" "$CONTENT_FILE" "$TMP/skill.json" <<'PY'
import json
import re
import sys
from pathlib import Path

name = " ".join(sys.argv[1].split())
description = " ".join(sys.argv[2].split())
content = Path(sys.argv[3]).read_text(encoding="utf-8").strip()
out = Path(sys.argv[4])
if not name or len(name) > 80:
    raise SystemExit("Skill name must be 1 to 80 characters")
if not description or len(description) > 500:
    raise SystemExit("Skill description must be one line of 1 to 500 characters")
if not content or len(content) > 60000:
    raise SystemExit("Skill content must be 1 to 60000 characters")
slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60].rstrip("-")
if not slug:
    raise SystemExit("Skill name must contain letters or numbers")
if not content.startswith("---"):
    content = (
        "---\n"
        f"name: {slug}\n"
        f"description: {json.dumps(description, ensure_ascii=False)}\n"
        "---\n\n"
        f"# {name}\n\n{content}\n"
    )
out.write_text(json.dumps({"name": name, "description": description, "content": content}), encoding="utf-8")
PY
    request POST /api/skills "$TMP/skill.json" "$TMP/created.json"
    [[ "$REQUEST_STATUS" =~ ^2 ]] || fail_http "POST /api/skills" "$TMP/created.json"
    jq -c '{name, description, location, category, enabled}' "$TMP/created.json"
    echo "PASS: local skill saved"
    ;;
  install-skill)
    SLUG="${1:-}"
    REGISTRY="${2:-}"
    [[ -n "$SLUG" ]] || { echo "Usage: manage-extensions.sh install-skill <slug> [registry]" >&2; exit 2; }
    validate_slug "$SLUG"
    [[ -z "$REGISTRY" ]] || validate_registry "$REGISTRY"
    ALLOW_SUSPICIOUS=false
    if [[ "${CYBARA_ALLOW_SUSPICIOUS:-}" == "1" ]]; then ALLOW_SUSPICIOUS=true; fi
    jq -n --arg slug "$SLUG" --arg registry "$REGISTRY" \
      --argjson allow "$ALLOW_SUSPICIOUS" \
      '{slug:$slug}
       + (if $registry != "" then {registry:$registry} else {} end)
       + (if $allow == true then {allowSuspicious:true} else {} end)' >"$TMP/install.json"
    request POST /api/skills/install "$TMP/install.json" "$TMP/result.json"
    [[ "$REQUEST_STATUS" =~ ^2 ]] || fail_http "POST /api/skills/install" "$TMP/result.json"
    require_success "$TMP/result.json" "Skill install"
    echo "PASS: skill installed"
    jq -c '{success, name, slug, registry, error}' "$TMP/result.json"
    ;;
  install-mcp)
    if [[ "${1:-}" == "--package" ]]; then
      [[ -n "${2:-}" ]] || { echo "Usage: manage-extensions.sh install-mcp --package <package>" >&2; exit 2; }
      validate_mcp_identifier "$2"
      jq -n --arg package "$2" '{package:$package,trustedAction:true}' >"$TMP/install.json"
      LABEL="package=$2"
    else
      ID="${1:-}"
      [[ -n "$ID" ]] || { echo "Usage: manage-extensions.sh install-mcp <id> | install-mcp --package <package>" >&2; exit 2; }
      validate_mcp_identifier "$ID"
      jq -n --arg id "$ID" '{id:$id,trustedAction:true}' >"$TMP/install.json"
      LABEL="id=$ID"
    fi
    [[ "${CYBARA_TRUSTED_ACTION:-}" == "1" ]] || {
      echo "MCP installs add executable third-party code. Re-run with CYBARA_TRUSTED_ACTION=1 after reviewing the registry entry." >&2
      exit 2
    }
    request POST /api/mcp/registry/install "$TMP/install.json" "$TMP/result.json"
    [[ "$REQUEST_STATUS" =~ ^2 ]] || fail_http "POST /api/mcp/registry/install" "$TMP/result.json"
    require_success "$TMP/result.json" "MCP install ($LABEL)"
    echo "PASS: MCP server installed ($LABEL)"
    jq -c '{success, id, name, error}' "$TMP/result.json"
    SERVER_ID="$(jq -r '.id // .serverId // .server.id // empty' "$TMP/result.json")"
    SERVER_NAME="$(jq -r '.name // .serverName // .server.name // empty' "$TMP/result.json")"
    request GET /api/mcp/servers "" "$TMP/servers.json"
    [[ "$REQUEST_STATUS" =~ ^2 ]] || fail_http "GET /api/mcp/servers" "$TMP/servers.json"
    INSTALLED_STATUS="$(jq -r --arg id "$SERVER_ID" --arg name "$SERVER_NAME" \
      '(if type == "array" then . else (.servers // .) end)[]?
       | select((($id != "") and (.id == $id)) or (($name != "") and (.name == $name)))
       | .status' "$TMP/servers.json" | head -n 1)"
    if [[ -z "$INSTALLED_STATUS" || "$INSTALLED_STATUS" == "null" ]]; then
      echo "FAIL: installed MCP server is missing from GET /api/mcp/servers" >&2
      exit 1
    fi
    if [[ "$INSTALLED_STATUS" != "running" ]]; then
      echo "FAIL: installed MCP server did not start (status=$INSTALLED_STATUS)" >&2
      echo "Recovery: inspect the server command in GET /api/mcp/servers. A registry entry using 'bunx --bun' may fail under Bun; repair the command (for example use 'npx') or remove the server, then re-run." >&2
      exit 1
    fi
    echo "PASS: installed MCP server is running"
    ;;
  *)
    echo "Unknown command: $COMMAND" >&2
    exit 2
    ;;
esac
