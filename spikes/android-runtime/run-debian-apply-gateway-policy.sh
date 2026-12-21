#!/usr/bin/env bash
set -Eeuo pipefail

# Apply the CS-next baseline security policy to the Cybara gateway running
# inside the app-private Debian ARM64 guest. Android's native settings UI or
# the foreground runtime service calls this wrapper after the gateway is
# healthy.
#
# Required environment:
#   PROOT_BIN       Host-side executable PRoot binary
#   DEBIAN_ROOTFS   App-private Debian ARM64 rootfs directory
#   CS_DATA_DIR     App-private scratch directory mounted at /mnt/csdata
#   CYBARA_API_KEY  Cybara gateway bearer key
#
# Optional environment:
#   PROOT_PREFIX         App-private Bionic prefix with the PRoot loader
#   CYBARA_GATEWAY_URL   Loopback gateway URL (default http://127.0.0.1:4269)
#   CYBARA_TEST_PORT     Gateway port when CYBARA_GATEWAY_URL is not set

PROOT_BIN="${PROOT_BIN:-}"
PROOT_PREFIX="${PROOT_PREFIX:-}"
DEBIAN_ROOTFS="${DEBIAN_ROOTFS:-}"
CS_DATA_DIR="${CS_DATA_DIR:-}"
CYBARA_API_KEY="${CYBARA_API_KEY:-}"

for name in PROOT_BIN DEBIAN_ROOTFS CS_DATA_DIR CYBARA_API_KEY; do
  value="${!name}"
  [[ -n "$value" ]] || { echo "$name is required" >&2; exit 2; }
done
[[ -x "$PROOT_BIN" ]] || { echo "PROOT_BIN is not executable: $PROOT_BIN" >&2; exit 2; }
[[ -d "$DEBIAN_ROOTFS" ]] || { echo "Debian rootfs is missing: $DEBIAN_ROOTFS" >&2; exit 2; }
[[ -d "$CS_DATA_DIR" ]] || { echo "CS_DATA_DIR is missing: $CS_DATA_DIR" >&2; exit 2; }
[[ -x "$DEBIAN_ROOTFS/usr/bin/curl" ]] || { echo "Debian rootfs must contain curl" >&2; exit 2; }
[[ -x "$DEBIAN_ROOTFS/usr/bin/jq" ]] || { echo "Debian rootfs must contain jq" >&2; exit 2; }
[[ -x "$DEBIAN_ROOTFS/usr/bin/env" ]] || { echo "Debian rootfs must contain /usr/bin/env" >&2; exit 2; }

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
POLICY_SOURCE="${CYBARA_POLICY_SCRIPT:-$SCRIPT_DIR/../cybara/apply-gateway-policy.sh}"
if [[ ! -s "$POLICY_SOURCE" && -s "$SCRIPT_DIR/apply-gateway-policy.sh" ]]; then
  # Android APK assets place the shared Cybara scripts beside this wrapper.
  POLICY_SOURCE="$SCRIPT_DIR/apply-gateway-policy.sh"
fi
[[ -s "$POLICY_SOURCE" ]] || { echo "Gateway policy script not found: $POLICY_SOURCE" >&2; exit 2; }
cp "$POLICY_SOURCE" "$CS_DATA_DIR/apply-gateway-policy.sh"
chmod 700 "$CS_DATA_DIR/apply-gateway-policy.sh"

PROOT_BIN="$(cd "$(dirname "$PROOT_BIN")" && pwd)/$(basename "$PROOT_BIN")"
DEBIAN_ROOTFS="$(cd "$DEBIAN_ROOTFS" && pwd)"
CS_DATA_DIR="$(cd "$CS_DATA_DIR" && pwd)"
GATEWAY_URL="${CYBARA_GATEWAY_URL:-http://127.0.0.1:${CYBARA_TEST_PORT:-4269}}"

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
  --bind="$CS_DATA_DIR:/mnt/csdata" \
  /usr/bin/env -i \
    HOME=/root \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    CYBARA_GATEWAY_URL="$GATEWAY_URL" \
    CYBARA_API_KEY="$CYBARA_API_KEY" \
    "$GUEST_BASH" /mnt/csdata/apply-gateway-policy.sh
