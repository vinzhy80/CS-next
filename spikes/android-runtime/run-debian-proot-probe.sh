#!/usr/bin/env bash
set -Eeuo pipefail

# Minimal Android-host -> PRoot -> Debian ARM64 execution probe.
# This deliberately does not require Cybara. Run it before downloading or
# packaging the agent runtime so host exec policy and guest ELF execution can
# be isolated as separate failures.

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
for name in PROOT_BIN DEBIAN_ROOTFS; do
  value="${!name:-}"
  [[ -n "$value" ]] || { echo "$name is required" >&2; exit 2; }
done
[[ -x "$PROOT_BIN" ]] || { echo "PRoot is not executable from this app-private path: $PROOT_BIN" >&2; exit 10; }
[[ -d "$DEBIAN_ROOTFS" ]] || { echo "Debian rootfs not found: $DEBIAN_ROOTFS" >&2; exit 2; }
[[ -x "$DEBIAN_ROOTFS/bin/bash" || -x "$DEBIAN_ROOTFS/usr/bin/bash" ]] || {
  echo "Debian ARM64 bash is missing or not executable" >&2
  exit 11
}
[[ -x "$DEBIAN_ROOTFS/usr/bin/env" ]] || { echo "Debian /usr/bin/env is missing" >&2; exit 2; }

PROOT_BIN="$(cd "$(dirname "$PROOT_BIN")" && pwd)/$(basename "$PROOT_BIN")"
DEBIAN_ROOTFS="$(cd "$DEBIAN_ROOTFS" && pwd)"
GUEST_BASH=/bin/bash
[[ -x "$DEBIAN_ROOTFS/bin/bash" ]] || GUEST_BASH=/usr/bin/bash

echo "Host executable: $PROOT_BIN"
echo "Guest rootfs: $DEBIAN_ROOTFS"

# A failed launch here can mean app-data exec restrictions, missing Bionic
# dependencies, ptrace denial, rootfs architecture mismatch, or guest ELF
# interpreter/library problems. Keep the raw PRoot stderr visible.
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
  /usr/bin/env -i \
    HOME=/root \
    PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    "$GUEST_BASH" -eu -c '
      echo "guest_uname=$(uname -m)"
      echo "guest_glibc=$(getconf GNU_LIBC_VERSION)"
      test "$(uname -m)" = "aarch64"
      test -x /bin/bash || test -x /usr/bin/bash
      test -r /proc/self/status
      touch /tmp/csnext-proot-write-test
      rm /tmp/csnext-proot-write-test
      echo "PASS: Debian ARM64 shell, glibc, proc, and app-private rootfs write"
    '
