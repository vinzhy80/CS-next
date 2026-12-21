#!/usr/bin/env bash
set -Eeuo pipefail

# Run the Cybara gateway smoke test inside a Debian ARM64 rootfs via PRoot.
# The host PRoot binary is expected to be an Android/Bionic executable from
# CS's app-private runtime; this script does not require the Termux app.
#
# Required environment:
#   PROOT_BIN       Host-side executable PRoot binary
#   DEBIAN_ROOTFS   App-private Debian ARM64 rootfs directory
#   CYBARA_PACKAGE App-private directory containing the Linux ARM64 sidecar
#                   and its resource tree (binary named `cybara`)
#   CS_DATA_DIR     App-private scratch directory for the mounted test script

PROOT_BIN="${PROOT_BIN:-}"
PROOT_PREFIX="${PROOT_PREFIX:-}"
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
DEBIAN_ROOTFS="${DEBIAN_ROOTFS:-}"
CYBARA_PACKAGE="${CYBARA_PACKAGE:-}"
CS_DATA_DIR="${CS_DATA_DIR:-}"

for pair in \
  "PROOT_BIN:$PROOT_BIN" \
  "DEBIAN_ROOTFS:$DEBIAN_ROOTFS" \
  "CYBARA_PACKAGE:$CYBARA_PACKAGE" \
  "CS_DATA_DIR:$CS_DATA_DIR"; do
  name="${pair%%:*}"
  value="${pair#*:}"
  if [[ -z "$value" ]]; then
    echo "$name is required" >&2
    exit 2
  fi
done

[[ -x "$PROOT_BIN" ]] || { echo "PROOT_BIN is not executable: $PROOT_BIN" >&2; exit 2; }
[[ -d "$DEBIAN_ROOTFS" ]] || { echo "Debian rootfs is missing: $DEBIAN_ROOTFS" >&2; exit 2; }
[[ -x "$CYBARA_PACKAGE/cybara" ]] || { echo "Cybara sidecar is missing or not executable: $CYBARA_PACKAGE/cybara" >&2; exit 2; }
mkdir -p "$CS_DATA_DIR" "$DEBIAN_ROOTFS/mnt/csdata" "$DEBIAN_ROOTFS/opt/cybara"

BASH_IN_GUEST="$DEBIAN_ROOTFS/bin/bash"
GUEST_BASH=/bin/bash
if [[ ! -x "$BASH_IN_GUEST" ]]; then
  BASH_IN_GUEST="$DEBIAN_ROOTFS/usr/bin/bash"
  GUEST_BASH=/usr/bin/bash
fi
[[ -x "$BASH_IN_GUEST" ]] || { echo "Debian rootfs must contain bash" >&2; exit 2; }
[[ -x "$DEBIAN_ROOTFS/usr/bin/curl" ]] || { echo "Debian rootfs must contain curl" >&2; exit 2; }
[[ -x "$DEBIAN_ROOTFS/usr/bin/env" ]] || { echo "Debian rootfs must contain /usr/bin/env" >&2; exit 2; }
for utility in seq od tr mktemp sleep; do
  [[ -x "$DEBIAN_ROOTFS/usr/bin/$utility" || -x "$DEBIAN_ROOTFS/bin/$utility" ]] || {
    echo "Debian rootfs must contain core utility: $utility" >&2
    exit 2
  }
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SMOKE_SOURCE="$SCRIPT_DIR/../cybara/run-smoke.sh"
if [[ ! -s "$SMOKE_SOURCE" && -s "$SCRIPT_DIR/run-smoke.sh" ]]; then
  # Android APK assets place the shared Cybara scripts beside this wrapper.
  SMOKE_SOURCE="$SCRIPT_DIR/run-smoke.sh"
fi
[[ -s "$SMOKE_SOURCE" ]] || { echo "Cybara smoke script not found: $SMOKE_SOURCE" >&2; exit 2; }
cp "$SMOKE_SOURCE" "$CS_DATA_DIR/run-smoke.sh"
PROVIDER_SMOKE_SOURCE="$SCRIPT_DIR/../cybara/run-provider-smoke.sh"
if [[ ! -s "$PROVIDER_SMOKE_SOURCE" && -s "$SCRIPT_DIR/run-provider-smoke.sh" ]]; then
  PROVIDER_SMOKE_SOURCE="$SCRIPT_DIR/run-provider-smoke.sh"
fi
[[ -s "$PROVIDER_SMOKE_SOURCE" ]] || { echo "Cybara provider smoke script not found: $PROVIDER_SMOKE_SOURCE" >&2; exit 2; }
cp "$PROVIDER_SMOKE_SOURCE" "$CS_DATA_DIR/run-provider-smoke.sh"
chmod 700 "$CS_DATA_DIR/run-smoke.sh" "$CS_DATA_DIR/run-provider-smoke.sh"

PROOT_BIN="$(cd "$(dirname "$PROOT_BIN")" && pwd)/$(basename "$PROOT_BIN")"
DEBIAN_ROOTFS="$(cd "$DEBIAN_ROOTFS" && pwd)"
CYBARA_PACKAGE="$(cd "$CYBARA_PACKAGE" && pwd)"
CS_DATA_DIR="$(cd "$CS_DATA_DIR" && pwd)"

# Keep PRoot in the foreground. Android's foreground service must own and
# supervise this process; do not use Cybara's daemon/detach mode here.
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
  --bind="$CYBARA_PACKAGE:/opt/cybara" \
  --bind="$CS_DATA_DIR:/mnt/csdata" \
  /usr/bin/env -i \
    HOME=/root \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    NODE_ENV=production \
    CYBARA_BIN=/opt/cybara/cybara \
    CYBARA_RESOURCE_DIR=/opt/cybara \
    CYBARA_TEST_PORT="${CYBARA_TEST_PORT:-4269}" \
    CYBARA_PROVIDER="${CYBARA_PROVIDER:-}" \
    CYBARA_PROVIDER_KEY_FILE=/mnt/csdata/provider-key \
    CYBARA_SMOKE_MODE=1 \
    CYBARA_DELETE_PROVIDER_KEY_FILE=1 \
    CYBARA_CONFIRM_GROQ_FREE="${CYBARA_CONFIRM_GROQ_FREE:-}" \
    CYBARA_CONFIRM_GOOGLE_FREE="${CYBARA_CONFIRM_GOOGLE_FREE:-}" \
    CYBARA_MODEL="${CYBARA_MODEL:-}" \
    KEEP_CYBARA_SMOKE_FILES=1 \
    "$GUEST_BASH" /mnt/csdata/run-smoke.sh
