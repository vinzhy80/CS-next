#!/usr/bin/env bash
set -Eeuo pipefail

# Register a provider (for example keyless Kilo Gateway) in the Cybara gateway
# running inside the app-private Debian ARM64 guest. Android's native settings
# UI or foreground runtime service calls this wrapper after the guest gateway
# is healthy.
#
# Required environment:
#   PROOT_BIN       Host-side executable PRoot binary
#   DEBIAN_ROOTFS   App-private Debian ARM64 rootfs directory
#   CS_DATA_DIR     App-private scratch directory mounted at /mnt/csdata
#   CYBARA_API_KEY  Cybara gateway bearer key
#   CYBARA_PROVIDER "groq", "openrouter", "google", "z.ai", or "kilo"
#   CYBARA_MODEL    Exact currently available model ID
#
# Optional environment:
#   PROOT_PREFIX              App-private Bionic prefix with the PRoot loader
#   CYBARA_GATEWAY_URL        Loopback gateway URL (default http://127.0.0.1:4269)
#   CYBARA_TEST_PORT          Gateway port when CYBARA_GATEWAY_URL is not set
#   CYBARA_PROVIDER_KEY       Provider key for keyed providers (not logged)
#   CYBARA_PROVIDER_KEY_FILE  Host file copied to /mnt/csdata/provider-key with
#                             mode 600. A stale CS_DATA_DIR/provider-key is
#                             removed on every run, so a keyless Kilo run never
#                             reuses an old BYOK key.
#   CYBARA_PROVIDER_NAME      Provider display name
#   CYBARA_AGENT_NAME         Agent name
#   CYBARA_CONFIRM_GROQ_FREE / CYBARA_CONFIRM_GOOGLE_FREE  Free-tier confirmations

PROOT_BIN="${PROOT_BIN:-}"
PROOT_PREFIX="${PROOT_PREFIX:-}"
DEBIAN_ROOTFS="${DEBIAN_ROOTFS:-}"
CS_DATA_DIR="${CS_DATA_DIR:-}"
CYBARA_API_KEY="${CYBARA_API_KEY:-}"
CYBARA_PROVIDER="${CYBARA_PROVIDER:-}"
CYBARA_MODEL="${CYBARA_MODEL:-}"

for name in PROOT_BIN DEBIAN_ROOTFS CS_DATA_DIR CYBARA_API_KEY CYBARA_PROVIDER CYBARA_MODEL; do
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
REGISTER_SOURCE="${CYBARA_REGISTER_SCRIPT:-$SCRIPT_DIR/../cybara/register-provider.sh}"
if [[ ! -s "$REGISTER_SOURCE" && -s "$SCRIPT_DIR/register-provider.sh" ]]; then
  # Android APK assets place the shared Cybara scripts beside this wrapper.
  REGISTER_SOURCE="$SCRIPT_DIR/register-provider.sh"
fi
[[ -s "$REGISTER_SOURCE" ]] || { echo "Provider registration script not found: $REGISTER_SOURCE" >&2; exit 2; }
cp "$REGISTER_SOURCE" "$CS_DATA_DIR/register-provider.sh"
chmod 700 "$CS_DATA_DIR/register-provider.sh"

# Remove any stale key so a previous BYOK run cannot leak into a keyless run.
rm -f "$CS_DATA_DIR/provider-key"
if [[ -n "${CYBARA_PROVIDER_KEY_FILE:-}" ]]; then
  [[ -r "$CYBARA_PROVIDER_KEY_FILE" ]] || { echo "CYBARA_PROVIDER_KEY_FILE is not readable" >&2; exit 2; }
  # Write inside the bound scratch directory; never pass the key on the command line.
  install -m 600 "$CYBARA_PROVIDER_KEY_FILE" "$CS_DATA_DIR/provider-key"
elif [[ -n "${CYBARA_PROVIDER_KEY:-}" ]]; then
  (umask 077; printf '%s' "$CYBARA_PROVIDER_KEY" > "$CS_DATA_DIR/provider-key")
fi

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
    CYBARA_PROVIDER="$CYBARA_PROVIDER" \
    CYBARA_MODEL="$CYBARA_MODEL" \
    CYBARA_PROVIDER_KEY_FILE=/mnt/csdata/provider-key \
    CYBARA_PROVIDER_NAME="${CYBARA_PROVIDER_NAME:-}" \
    CYBARA_AGENT_NAME="${CYBARA_AGENT_NAME:-}" \
    CYBARA_CONFIRM_GROQ_FREE="${CYBARA_CONFIRM_GROQ_FREE:-}" \
    CYBARA_CONFIRM_GOOGLE_FREE="${CYBARA_CONFIRM_GOOGLE_FREE:-}" \
    "$GUEST_BASH" /mnt/csdata/register-provider.sh
