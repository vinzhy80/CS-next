#!/usr/bin/env bash
set -Eeuo pipefail

# Install a digest-pinned Debian 12 ARM64 OCI image into the app-private
# Termux-style prefix using the official Termux PRoot-Distro package.
# This is an internal setup helper; users do not install or operate a
# separate Termux/PRoot-Distro application.

PREFIX="${PREFIX:-${TERMUX_PREFIX:-}}"
[[ -n "$PREFIX" && -d "$PREFIX" ]] || {
  echo "PREFIX must point to the installed app-private Bionic prefix" >&2
  exit 2
}
PREFIX="$(cd "$PREFIX" && pwd)"
APT_GET="${APT_GET:-$PREFIX/bin/apt-get}"
PD_BIN="$PREFIX/bin/proot-distro"
PROOT_BIN="$PREFIX/bin/proot"
HOME_DIR="${CS_RUNTIME_HOME:-$(dirname "$PREFIX")/home}"
CONTAINER_NAME="cs-debian"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/$CONTAINER_NAME/rootfs"

# Debian bookworm image published 2026-12-18; the digest is the ARM64
# architecture-specific OCI manifest digest, not a mutable tag-only pull.
DEBIAN_IMAGE='debian:bookworm-20261218@sha256:d56727949fb4f9227aeabd3a517e10b93351c379e59a05211c9a5242ee02a482'

[[ -x "$APT_GET" ]] || { echo "apt-get not found in prefix: $APT_GET" >&2; exit 3; }
mkdir -p "$HOME_DIR" "$PREFIX/tmp/csnext-proot"

unset LD_PRELOAD
export PREFIX TERMUX_PREFIX="$PREFIX"
export TERMUX__PREFIX="$PREFIX"
export TERMUX__HOME="$HOME_DIR"
export TERMUX_APP__PACKAGE_NAME="${TERMUX_APP__PACKAGE_NAME:-com.contentstudio.app}"
export HOME="$HOME_DIR"
export PATH="$PREFIX/bin:$PATH"
export LD_LIBRARY_PATH="$PREFIX/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PROOT_LOADER="$PREFIX/libexec/proot/loader"
export PROOT_TMP_DIR="$PREFIX/tmp/csnext-proot"
export TMPDIR="$PROOT_TMP_DIR"
export PD_PROOT_BIN="$PROOT_BIN"

"$APT_GET" update
"$APT_GET" install -y --no-install-recommends proot-distro

[[ -x "$PROOT_BIN" ]] || { echo "PRoot host binary missing: $PROOT_BIN" >&2; exit 10; }
[[ -x "$PROOT_LOADER" ]] || { echo "PRoot guest loader missing: $PROOT_LOADER" >&2; exit 11; }
[[ -x "$PD_BIN" ]] || { echo "PRoot-Distro command missing: $PD_BIN" >&2; exit 12; }

if [[ ! -x "$ROOTFS/bin/bash" && ! -x "$ROOTFS/usr/bin/bash" ]]; then
  "$PD_BIN" install --name "$CONTAINER_NAME" --architecture aarch64 "$DEBIAN_IMAGE"
fi

[[ -d "$ROOTFS" ]] || { echo "Debian rootfs was not created: $ROOTFS" >&2; exit 20; }
[[ -x "$ROOTFS/bin/bash" || -x "$ROOTFS/usr/bin/bash" ]] || {
  echo "Debian rootfs is missing bash: $ROOTFS" >&2
  exit 21
}
[[ -x "$ROOTFS/usr/bin/env" ]] || { echo "Debian rootfs is missing /usr/bin/env" >&2; exit 22; }

printf 'PASS: digest-pinned Debian ARM64 rootfs is installed\n'
printf 'image=%s\nrootfs=%s\nproot=%s\n' "$DEBIAN_IMAGE" "$ROOTFS" "$PROOT_BIN"
printf 'next: PROOT_PREFIX=%s PROOT_BIN=%s DEBIAN_ROOTFS=%s bash run-debian-proot-probe.sh\n' \
  "$PREFIX" "$PROOT_BIN" "$ROOTFS"
