#!/usr/bin/env bash
set -Eeuo pipefail

# Run the authenticated CS-next Python Bridge inside the app-private Debian
# ARM64 guest. Android's foreground runtime service must supervise this
# foreground process and stop/restart it with the app runtime lifecycle.

PROOT_BIN="${PROOT_BIN:-}"
PROOT_PREFIX="${PROOT_PREFIX:-}"
DEBIAN_ROOTFS="${DEBIAN_ROOTFS:-}"
CS_ENGINE_DIR="${CS_ENGINE_DIR:-}"
CS_DATA_DIR="${CS_DATA_DIR:-}"
CS_IMPORT_DIR="${CS_IMPORT_DIR:-}"
CSNEXT_BRIDGE_TOKEN="${CSNEXT_BRIDGE_TOKEN:-}"
PORT="${CSNEXT_BRIDGE_PORT:-8765}"

for name in PROOT_BIN DEBIAN_ROOTFS CS_ENGINE_DIR CS_DATA_DIR CSNEXT_BRIDGE_TOKEN; do
  value="${!name}"
  [[ -n "$value" ]] || { echo "$name is required" >&2; exit 2; }
done
[[ -x "$PROOT_BIN" ]] || { echo "PRoot binary is not executable" >&2; exit 2; }
[[ -d "$DEBIAN_ROOTFS" ]] || { echo "Debian rootfs is missing" >&2; exit 2; }
[[ -f "$CS_ENGINE_DIR/engine/bridge.py" ]] || { echo "CS_ENGINE_DIR must contain engine/bridge.py" >&2; exit 2; }
[[ -x "$DEBIAN_ROOTFS/usr/bin/python3" ]] || { echo "Debian guest Python 3 is missing; rerun install-debian-rootfs.sh" >&2; exit 2; }
[[ "${#CSNEXT_BRIDGE_TOKEN}" -ge 32 ]] || { echo "Bridge token must contain at least 32 characters" >&2; exit 2; }
[[ "$PORT" =~ ^[0-9]+$ ]] || { echo "Invalid Bridge port" >&2; exit 2; }
PORT_NUM=$((10#$PORT))
(( PORT_NUM >= 1024 && PORT_NUM <= 65535 )) || { echo "Invalid Bridge port" >&2; exit 2; }
PORT="$PORT_NUM"

if [[ -n "$PROOT_PREFIX" ]]; then
  PROOT_PREFIX="$(cd "$PROOT_PREFIX" && pwd)"
  [[ -x "$PROOT_PREFIX/libexec/proot/loader" ]] || { echo "PRoot loader is missing" >&2; exit 12; }
  unset LD_PRELOAD
  export LD_LIBRARY_PATH="$PROOT_PREFIX/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  export PROOT_LOADER="$PROOT_PREFIX/libexec/proot/loader"
  export PROOT_TMP_DIR="${PROOT_TMP_DIR:-$PROOT_PREFIX/tmp/csnext-proot}"
  mkdir -p "$PROOT_TMP_DIR"
fi

CS_IMPORT_DIR="${CS_IMPORT_DIR:-$CS_DATA_DIR/import-staging}"
mkdir -p "$CS_DATA_DIR" "$CS_IMPORT_DIR" "$DEBIAN_ROOTFS/opt/csnext" "$DEBIAN_ROOTFS/mnt/csdata" "$DEBIAN_ROOTFS/mnt/csimport"
PROOT_BIN="$(cd "$(dirname "$PROOT_BIN")" && pwd)/$(basename "$PROOT_BIN")"
DEBIAN_ROOTFS="$(cd "$DEBIAN_ROOTFS" && pwd)"
CS_ENGINE_DIR="$(cd "$CS_ENGINE_DIR" && pwd)"
CS_DATA_DIR="$(cd "$CS_DATA_DIR" && pwd)"
CS_IMPORT_DIR="$(cd "$CS_IMPORT_DIR" && pwd)"
[[ "$CS_IMPORT_DIR" != "$CS_DATA_DIR" ]] || { echo "CS_IMPORT_DIR must be a dedicated subdirectory" >&2; exit 2; }
case "$CS_IMPORT_DIR/" in
  "$CS_DATA_DIR/"*) ;;
  *) echo "CS_IMPORT_DIR must be inside CS_DATA_DIR" >&2; exit 2 ;;
esac

# The token is passed only in the guest process environment. Never echo it.
exec "$PROOT_BIN" \
  --kill-on-exit \
  --link2symlink \
  --change-id=0:0 \
  --rootfs="$DEBIAN_ROOTFS" \
  --cwd=/root \
  --bind=/dev/null:/dev/null \
  --bind=/dev/zero:/dev/zero \
  --bind=/dev/urandom:/dev/urandom \
  --bind=/proc \
  --bind="$CS_ENGINE_DIR:/opt/csnext" \
  --bind="$CS_DATA_DIR:/mnt/csdata" \
  --bind="$CS_IMPORT_DIR:/mnt/csimport" \
  /usr/bin/env -i \
    HOME=/root \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    PYTHONPATH=/opt/csnext \
    CSNEXT_WORKSPACES_DIR=/mnt/csdata/workspaces \
    CSNEXT_IMPORT_DIR=/mnt/csimport \
    CSNEXT_BRIDGE_TOKEN="$CSNEXT_BRIDGE_TOKEN" \
    CSNEXT_BRIDGE_HOST=127.0.0.1 \
    CSNEXT_BRIDGE_PORT="$PORT" \
    /usr/bin/python3 -m engine.bridge
