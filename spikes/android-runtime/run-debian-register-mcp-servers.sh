#!/usr/bin/env bash
set -Eeuo pipefail

# Register the CS-next read-only MCP server and the CS-next extensions MCP
# server in the Cybara gateway inside the app-private Debian ARM64 guest.
# Run after the guest gateway is healthy and the baseline policy is applied.
#
# Required environment:
#   PROOT_BIN        Host-side executable PRoot binary
#   DEBIAN_ROOTFS    App-private Debian ARM64 rootfs directory
#   CS_DATA_DIR      App-private data directory bound at /mnt/csdata
#   CYBARA_API_KEY   Cybara gateway bearer key
#   CS_ALLOW_SCOPE   WORKSPACE_UUID:PROJECT_UUID allowlist for cs_mcp_server
#
# Optional environment:
#   PROOT_PREFIX             App-private Bionic prefix with the PRoot loader
#   CYBARA_GATEWAY_URL       Loopback gateway URL (default http://127.0.0.1:4269)
#   CYBARA_TEST_PORT         Gateway port when CYBARA_GATEWAY_URL is not set
#   CYBARA_EXTENSION_INSTALL 1 (default) exposes agent skill save and install
#                            tools; 0 exposes only read-only extension tools
#   CS_ENGINE_DIR            Host directory containing engine/cs_mcp_server.py;
#                            bound at /opt/csnext and put on PYTHONPATH
#
# The gateway wrapper writes /root/.cybara/gateway_key (mode 600) in the guest
# so the extensions MCP child can call the loopback gateway without receiving
# the key as an argument. The guest must provide /usr/bin/python3, curl, jq,
# and the CS-next engine Python module (for example via CS_ENGINE_DIR).

PROOT_BIN="${PROOT_BIN:-}"
PROOT_PREFIX="${PROOT_PREFIX:-}"
DEBIAN_ROOTFS="${DEBIAN_ROOTFS:-}"
CS_DATA_DIR="${CS_DATA_DIR:-}"
CYBARA_API_KEY="${CYBARA_API_KEY:-}"
CS_ALLOW_SCOPE="${CS_ALLOW_SCOPE:-}"
CS_ENGINE_DIR="${CS_ENGINE_DIR:-}"
ALLOW_INSTALL="${CYBARA_EXTENSION_INSTALL:-1}"

for name in PROOT_BIN DEBIAN_ROOTFS CS_DATA_DIR CYBARA_API_KEY CS_ALLOW_SCOPE; do
  value="${!name}"
  [[ -n "$value" ]] || { echo "$name is required" >&2; exit 2; }
done
[[ -x "$PROOT_BIN" ]] || { echo "PROOT_BIN is not executable: $PROOT_BIN" >&2; exit 2; }
[[ -d "$DEBIAN_ROOTFS" ]] || { echo "Debian rootfs is missing: $DEBIAN_ROOTFS" >&2; exit 2; }
[[ -d "$CS_DATA_DIR" && ! -L "$CS_DATA_DIR" ]] || { echo "CS_DATA_DIR is missing or is a symlink: $CS_DATA_DIR" >&2; exit 2; }
if [[ ! "$CS_ALLOW_SCOPE" =~ ^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$ ]]; then
  echo "CS_ALLOW_SCOPE must be WORKSPACE_UUID:PROJECT_UUID" >&2
  exit 2
fi
[[ "$ALLOW_INSTALL" == "0" || "$ALLOW_INSTALL" == "1" ]] || {
  echo "CYBARA_EXTENSION_INSTALL must be 0 or 1" >&2
  exit 2
}
[[ -x "$DEBIAN_ROOTFS/usr/bin/python3" ]] || { echo "Debian guest Python 3 is missing" >&2; exit 2; }
[[ -x "$DEBIAN_ROOTFS/usr/bin/env" ]] || { echo "Debian rootfs must contain /usr/bin/env" >&2; exit 2; }
[[ -x "$DEBIAN_ROOTFS/usr/bin/curl" ]] || { echo "Debian rootfs must contain curl" >&2; exit 2; }
[[ -x "$DEBIAN_ROOTFS/usr/bin/jq" ]] || { echo "Debian rootfs must contain jq" >&2; exit 2; }
if [[ -n "$CS_ENGINE_DIR" ]]; then
  [[ -d "$CS_ENGINE_DIR" && ! -L "$CS_ENGINE_DIR" ]] || { echo "CS_ENGINE_DIR must be a non-symlink directory" >&2; exit 2; }
  [[ -f "$CS_ENGINE_DIR/engine/cs_mcp_server.py" ]] || { echo "CS_ENGINE_DIR must contain engine/cs_mcp_server.py" >&2; exit 2; }
  CS_ENGINE_DIR="$(cd "$CS_ENGINE_DIR" && pwd)"
fi
KEY_IN_ROOTFS="$DEBIAN_ROOTFS/root/.cybara/gateway_key"
[[ -f "$KEY_IN_ROOTFS" && ! -L "$KEY_IN_ROOTFS" && -r "$KEY_IN_ROOTFS" ]] || {
  echo "Gateway key file is missing in the guest; start the Cybara gateway first: /root/.cybara/gateway_key" >&2
  exit 2
}
KEY_MODE="$(stat -c '%a' "$KEY_IN_ROOTFS")"
[[ "$KEY_MODE" == "600" || "$KEY_MODE" == "400" ]] || {
  echo "Gateway key file must have mode 600 (found $KEY_MODE)" >&2
  exit 2
}

if [[ -n "$PROOT_PREFIX" ]]; then
  PROOT_PREFIX="$(cd "$PROOT_PREFIX" && pwd)"
  [[ -x "$PROOT_PREFIX/libexec/proot/loader" ]] || { echo "PRoot loader is missing" >&2; exit 12; }
  unset LD_PRELOAD
  export LD_LIBRARY_PATH="$PROOT_PREFIX/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  export PROOT_LOADER="$PROOT_PREFIX/libexec/proot/loader"
  export PROOT_TMP_DIR="${PROOT_TMP_DIR:-$PROOT_PREFIX/tmp/csnext-proot}"
  mkdir -p "$PROOT_TMP_DIR"
fi

BASH_IN_GUEST="$DEBIAN_ROOTFS/bin/bash"
GUEST_BASH=/bin/bash
if [[ ! -x "$BASH_IN_GUEST" ]]; then
  BASH_IN_GUEST="$DEBIAN_ROOTFS/usr/bin/bash"
  GUEST_BASH=/usr/bin/bash
fi
[[ -x "$BASH_IN_GUEST" ]] || { echo "Debian rootfs must contain bash" >&2; exit 2; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REGISTER_SOURCE="${CYBARA_REGISTER_MCP_SCRIPT:-$SCRIPT_DIR/../cybara/register-mcp-servers.sh}"
if [[ ! -s "$REGISTER_SOURCE" && -s "$SCRIPT_DIR/register-mcp-servers.sh" ]]; then
  # Android APK assets place the shared Cybara scripts beside this wrapper.
  REGISTER_SOURCE="$SCRIPT_DIR/register-mcp-servers.sh"
fi
[[ -s "$REGISTER_SOURCE" ]] || { echo "MCP server registration script not found: $REGISTER_SOURCE" >&2; exit 2; }
mkdir -p "$CS_DATA_DIR/workspaces" "$DEBIAN_ROOTFS/mnt/csdata" "$DEBIAN_ROOTFS/opt/csnext"
cp "$REGISTER_SOURCE" "$CS_DATA_DIR/register-mcp-servers.sh"
chmod 700 "$CS_DATA_DIR/register-mcp-servers.sh"

# A small guest Python launcher puts the optional CS engine bind on PYTHONPATH.
# Cybara passes only a restricted environment to MCP children, so this avoids
# relying on inherited PYTHONPATH.
cat >"$CS_DATA_DIR/cs-python3" <<'SH'
#!/bin/sh
if [ -d /opt/csnext ]; then
  PYTHONPATH="/opt/csnext${PYTHONPATH:+:$PYTHONPATH}"
  export PYTHONPATH
fi
exec /usr/bin/python3 "$@"
SH
chmod 700 "$CS_DATA_DIR/cs-python3"

PROOT_BIN="$(cd "$(dirname "$PROOT_BIN")" && pwd)/$(basename "$PROOT_BIN")"
DEBIAN_ROOTFS="$(cd "$DEBIAN_ROOTFS" && pwd)"
CS_DATA_DIR="$(cd "$CS_DATA_DIR" && pwd)"
GATEWAY_URL="${CYBARA_GATEWAY_URL:-http://127.0.0.1:${CYBARA_TEST_PORT:-4269}}"

PROOT_ARGS=(
  --kill-on-exit
  --link2symlink
  --change-id=0:0
  "--rootfs=$DEBIAN_ROOTFS"
  --cwd=/root
  --bind=/dev/null:/dev/null
  --bind=/dev/zero:/dev/zero
  --bind=/dev/urandom:/dev/urandom
  --bind=/proc
  "--bind=$CS_DATA_DIR:/mnt/csdata"
)
if [[ -n "$CS_ENGINE_DIR" ]]; then
  PROOT_ARGS+=("--bind=$CS_ENGINE_DIR:/opt/csnext")
fi

exec "$PROOT_BIN" "${PROOT_ARGS[@]}" \
  /usr/bin/env -i \
    HOME=/root \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    CYBARA_GATEWAY_URL="$GATEWAY_URL" \
    CYBARA_API_KEY="$CYBARA_API_KEY" \
    CYBARA_GATEWAY_KEY_FILE=/root/.cybara/gateway_key \
    CYBARA_EXTENSION_INSTALL="$ALLOW_INSTALL" \
    CS_WORKSPACES_DIR=/mnt/csdata/workspaces \
    CS_ALLOW_SCOPE="$CS_ALLOW_SCOPE" \
    CS_MCP_PYTHON=/mnt/csdata/cs-python3 \
    "$GUEST_BASH" /mnt/csdata/register-mcp-servers.sh
