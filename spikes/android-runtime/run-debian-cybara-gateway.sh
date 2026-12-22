#!/usr/bin/env bash
set -Eeuo pipefail

# Run the Cybara gateway persistently inside the app-private Debian ARM64
# rootfs via PRoot. The Android foreground service owns and supervises this
# process; it stays in the foreground and is not daemonized.
#
# Required environment:
#   PROOT_BIN       Host-side executable PRoot binary
#   DEBIAN_ROOTFS   App-private Debian ARM64 rootfs directory
#   CYBARA_PACKAGE  App-private directory containing the Linux ARM64 sidecar
#                   and its resource tree (binary named `cybara`)
#   CYBARA_API_KEY  Gateway bearer key (required: auth is always enabled)
#
# Optional environment:
#   PROOT_PREFIX         App-private Bionic prefix with the PRoot loader
#   CYBARA_GATEWAY_PORT  Loopback gateway port (default 4269)
#   CS_DATA_DIR          App-private CS data directory bound at /mnt/csdata
#                        for Workspace MCP access
#   CS_ENGINE_DIR        Host directory containing engine/cs_mcp_server.py;
#                        bound at /opt/csnext for MCP children

PROOT_BIN="${PROOT_BIN:-}"
PROOT_PREFIX="${PROOT_PREFIX:-}"
DEBIAN_ROOTFS="${DEBIAN_ROOTFS:-}"
CYBARA_PACKAGE="${CYBARA_PACKAGE:-}"
CYBARA_API_KEY="${CYBARA_API_KEY:-}"
GATEWAY_PORT="${CYBARA_GATEWAY_PORT:-4269}"
CS_DATA_DIR="${CS_DATA_DIR:-}"
CS_ENGINE_DIR="${CS_ENGINE_DIR:-}"

for name in PROOT_BIN DEBIAN_ROOTFS CYBARA_PACKAGE CYBARA_API_KEY; do
  value="${!name}"
  [[ -n "$value" ]] || { echo "$name is required" >&2; exit 2; }
done
[[ -x "$PROOT_BIN" ]] || { echo "PROOT_BIN is not executable: $PROOT_BIN" >&2; exit 2; }
[[ -d "$DEBIAN_ROOTFS" ]] || { echo "Debian rootfs is missing: $DEBIAN_ROOTFS" >&2; exit 2; }
[[ -x "$CYBARA_PACKAGE/cybara" ]] || { echo "Cybara sidecar is missing or not executable: $CYBARA_PACKAGE/cybara" >&2; exit 2; }
if [[ ! "$GATEWAY_PORT" =~ ^[0-9]{1,5}$ ]] || ((GATEWAY_PORT < 1024 || GATEWAY_PORT > 65535)); then
  echo "CYBARA_GATEWAY_PORT must be a loopback port between 1024 and 65535" >&2
  exit 2
fi

if [[ -n "$CS_DATA_DIR" ]]; then
  [[ -d "$CS_DATA_DIR" && ! -L "$CS_DATA_DIR" ]] || { echo "CS_DATA_DIR must be an existing, non-symlink directory" >&2; exit 2; }
  CS_DATA_DIR="$(cd "$CS_DATA_DIR" && pwd)"
fi
if [[ -n "$CS_ENGINE_DIR" ]]; then
  [[ -d "$CS_ENGINE_DIR" && ! -L "$CS_ENGINE_DIR" ]] || { echo "CS_ENGINE_DIR must be an existing, non-symlink directory" >&2; exit 2; }
  [[ -f "$CS_ENGINE_DIR/engine/cs_mcp_server.py" ]] || { echo "CS_ENGINE_DIR must contain engine/cs_mcp_server.py" >&2; exit 2; }
  CS_ENGINE_DIR="$(cd "$CS_ENGINE_DIR" && pwd)"
fi

if [[ -n "$PROOT_PREFIX" ]]; then
  PROOT_PREFIX="$(cd "$PROOT_PREFIX" && pwd)"
  [[ -x "$PROOT_PREFIX/libexec/proot/loader" ]] || {
    echo "PRoot loader missing under PROOT_PREFIX: $PROOT_PREFIX" >&2
    exit 12
  }
  unset LD_PRELOAD
  export LD_LIBRARY_PATH="$PROOT_PREFIX/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  export PROOT_LOADER="$PROOT_PREFIX/libexec/proot/loader"
  export PROOT_TMP_DIR="${PROOT_TMP_DIR:-$PROOT_PREFIX/tmp/csnext-proot}"
  mkdir -p "$PROOT_TMP_DIR"
fi

mkdir -p "$DEBIAN_ROOTFS/opt/cybara" "$DEBIAN_ROOTFS/opt/csnext" "$DEBIAN_ROOTFS/root/.cybara" "$DEBIAN_ROOTFS/mnt/csdata"
chmod 700 "$DEBIAN_ROOTFS/root/.cybara"

# Write the gateway key into the guest so loopback MCP children can read it
# from a mode-600 file. Never pass the key as an MCP argument or log it.
KEY_FILE="$DEBIAN_ROOTFS/root/.cybara/gateway_key"
rm -f "$KEY_FILE"
(umask 077; printf '%s' "$CYBARA_API_KEY" > "$KEY_FILE")
chmod 600 "$KEY_FILE"
if [[ -n "$CS_DATA_DIR" ]]; then
  mkdir -p "$CS_DATA_DIR"
fi

PROOT_BIN="$(cd "$(dirname "$PROOT_BIN")" && pwd)/$(basename "$PROOT_BIN")"
DEBIAN_ROOTFS="$(cd "$DEBIAN_ROOTFS" && pwd)"
CYBARA_PACKAGE="$(cd "$CYBARA_PACKAGE" && pwd)"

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
  "--bind=$CYBARA_PACKAGE:/opt/cybara"
)
if [[ -n "$CS_DATA_DIR" ]]; then
  PROOT_ARGS+=("--bind=$CS_DATA_DIR:/mnt/csdata")
fi
if [[ -n "$CS_ENGINE_DIR" ]]; then
  PROOT_ARGS+=("--bind=$CS_ENGINE_DIR:/opt/csnext")
fi

# Keep PRoot in the foreground. The Android foreground service restarts it if
# it exits unexpectedly.
exec "$PROOT_BIN" "${PROOT_ARGS[@]}" \
  /usr/bin/env -i \
    HOME=/root \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    NODE_ENV=production \
    CYBARA_HOST=127.0.0.1 \
    PORT="$GATEWAY_PORT" \
    CYBARA_HOME=/root/.cybara \
    CYBARA_RESOURCE_DIR=/opt/cybara \
    CYBARA_REQUIRE_AUTH=1 \
    CYBARA_API_KEY="$CYBARA_API_KEY" \
    /opt/cybara/cybara
