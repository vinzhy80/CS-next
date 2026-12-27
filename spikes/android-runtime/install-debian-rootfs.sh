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
APT_CONFIG="${APT_CONFIG:-$PREFIX/etc/apt/apt.conf}"
PD_BIN="$PREFIX/bin/proot-distro"
PROOT_BIN="$PREFIX/bin/proot"
PROOT_LOADER="$PREFIX/libexec/proot/loader"
PD_PYTHON="$PREFIX/bin/python3"
HOME_DIR="${CS_RUNTIME_HOME:-$(dirname "$PREFIX")/home}"
CONTAINER_NAME="cs-debian"
ROOTFS="$PREFIX/var/lib/proot-distro/containers/$CONTAINER_NAME/rootfs"
source "$(dirname "$0")/run-with-termux-prefix.sh"

# The Termux bootstrap ships no relocated apt.conf; point apt at the
# app-private config when present so apt-get works without a Termux app.
if [[ -z "${APT_CONFIG:-}" && -r "$PREFIX/etc/apt/apt.conf" ]]; then
  export APT_CONFIG="$PREFIX/etc/apt/apt.conf"
fi
if [[ -z "${APT_CONFIG:-}" || ! -r "$APT_CONFIG" ]]; then
  echo "APT config not found or not readable: ${APT_CONFIG:-$PREFIX/etc/apt/apt.conf}" >&2
  exit 4
fi

# Digest-pinned Debian 12 Bookworm ARM64 image. PRoot-Distro v5 accepts
# Docker/OCI image references, including architecture-specific digest refs.
DEBIAN_IMAGE='debian:bookworm-20261218@sha256:d56727949fb4f9227aeabd3a517e10b93351c379e59a05211c9a5242ee02a482'

[[ -x "$APT_GET" ]] || { echo "apt-get not found in prefix: $APT_GET" >&2; exit 3; }
[[ -f "$APT_CONFIG" ]] || { echo "APT_CONFIG not found: $APT_CONFIG" >&2; exit 4; }
[[ -x "$PROOT_BIN" ]] || { echo "PRoot host binary missing: $PROOT_BIN" >&2; exit 10; }
[[ -x "$PROOT_LOADER" ]] || { echo "PRoot guest loader missing: $PROOT_LOADER" >&2; exit 11; }
mkdir -p "$HOME_DIR" "$PREFIX/tmp/csnext-proot"

unset LD_PRELOAD
export PREFIX TERMUX_PREFIX="$PREFIX"
export APT_CONFIG
export DEBIAN_FRONTEND=noninteractive
# Termux Python looks for its CA bundle under the compiled Termux prefix,
# which does not exist on Android. Point OpenSSL at the relocated bundle.
export SSL_CERT_FILE="${SSL_CERT_FILE:-$PREFIX/etc/tls/cert.pem}"
[[ -r "$SSL_CERT_FILE" ]] || { echo "CA bundle not readable: $SSL_CERT_FILE" >&2; exit 14; }
# Proot-Distro selects the Termux layout only when it detects Termux/Android.
export TERMUX_VERSION="${TERMUX_VERSION:-0.118.0}"
export TERMUX__PREFIX="$PREFIX"
export TERMUX__HOME="$HOME_DIR"
export TERMUX_APP__PACKAGE_NAME="${TERMUX_APP__PACKAGE_NAME:-com.contentstudio.app}"
export HOME="$HOME_DIR"
export PATH="$PREFIX/bin:$PATH"
export LD_LIBRARY_PATH="$PREFIX/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PROOT_LOADER
export PROOT_TMP_DIR="$PREFIX/tmp/csnext-proot"
export TMPDIR="$PROOT_TMP_DIR"

# Proot-Distro launches proot with a guest-only environment, so the host
# proot process loses LD_LIBRARY_PATH and PROOT_LOADER. The Termux-built
# proot has compiled paths under /data/data/com.termux/files/usr, which do
# not exist on Android. A /system/bin/sh wrapper adds the relocated paths.
PROOT_WRAPPER="$PROOT_TMP_DIR/proot-wrapper"
cat > "$PROOT_WRAPPER" <<EOF
#!/system/bin/sh
export LD_LIBRARY_PATH="$PREFIX/lib"
export PROOT_LOADER="$PROOT_LOADER"
export PROOT_TMP_DIR="$PROOT_TMP_DIR"
exec "$PROOT_BIN" "\$@"
EOF
chmod 700 "$PROOT_WRAPPER"
export PD_PROOT_BIN="$PROOT_WRAPPER"

run_with_termux_prefix "$APT_GET" update
run_with_termux_prefix "$APT_GET" install -y --no-install-recommends proot-distro

[[ -x "$PD_BIN" ]] || { echo "PRoot-Distro command missing: $PD_BIN" >&2; exit 12; }
[[ -x "$PD_PYTHON" ]] || { echo "PRoot-Distro Python interpreter missing: $PD_PYTHON" >&2; exit 13; }

if [[ ! -x "$ROOTFS/bin/bash" && ! -x "$ROOTFS/usr/bin/bash" ]]; then
  # The packaged launcher has a Termux shebang; use the relocated interpreter and stdlib.
  PYTHONHOME="$PREFIX" "$PD_PYTHON" "$PD_BIN" install \
    --name "$CONTAINER_NAME" --architecture aarch64 "$DEBIAN_IMAGE"
fi

[[ -d "$ROOTFS" ]] || { echo "Debian rootfs was not created: $ROOTFS" >&2; exit 20; }
[[ -x "$ROOTFS/bin/bash" || -x "$ROOTFS/usr/bin/bash" ]] || {
  echo "Debian rootfs is missing bash: $ROOTFS" >&2
  exit 21
}
[[ -x "$ROOTFS/usr/bin/env" ]] || { echo "Debian rootfs is missing /usr/bin/env" >&2; exit 22; }
[[ -x "$ROOTFS/usr/bin/apt-get" ]] || { echo "Debian rootfs is missing apt-get" >&2; exit 23; }

# The minimal official Debian image does not guarantee curl or all tools
# needed by the subsequent Cybara smoke harness. Install them inside the
# guest using PRoot-Distro's supported login path, not host package paths.
# The PRoot wrapper exports the Termux LD_LIBRARY_PATH for the host proot
# process. Use isolated login so that prefix is not bound into the guest and
# the guest's glibc dynamic linker cannot pick up the Bionic libraries.
if [[ ! -x "$ROOTFS/usr/bin/curl" || ! -x "$ROOTFS/usr/bin/seq" || ! -x "$ROOTFS/usr/bin/od" || ! -x "$ROOTFS/usr/bin/jq" || ! -x "$ROOTFS/usr/bin/python3" || ! -x "$ROOTFS/usr/bin/ffmpeg" || ! -x "$ROOTFS/usr/bin/ffprobe" || ! -d "$ROOTFS/usr/share/fonts/truetype/dejavu" ]]; then
  PYTHONHOME="$PREFIX" "$PD_PYTHON" "$PD_BIN" login --isolated "$CONTAINER_NAME" -- \
    /usr/bin/env DEBIAN_FRONTEND=noninteractive /usr/bin/apt-get update
  PYTHONHOME="$PREFIX" "$PD_PYTHON" "$PD_BIN" login --isolated "$CONTAINER_NAME" -- \
    /usr/bin/env DEBIAN_FRONTEND=noninteractive /usr/bin/apt-get install -y --no-install-recommends \
      ca-certificates curl coreutils procps jq grep python3 ffmpeg fonts-dejavu-core
fi

for utility in bash curl env grep jq seq od tr mktemp sleep python3 ffmpeg ffprobe; do
  [[ -x "$ROOTFS/usr/bin/$utility" || -x "$ROOTFS/bin/$utility" ]] || {
    echo "Debian rootfs is missing required utility: $utility" >&2
    exit 24
  }
done

printf 'PASS: digest-pinned Debian ARM64 rootfs and smoke prerequisites are installed\n'
printf 'image=%s\nrootfs=%s\nproot=%s\n' "$DEBIAN_IMAGE" "$ROOTFS" "$PROOT_BIN"
printf 'next: PROOT_PREFIX=%s PROOT_BIN=%s DEBIAN_ROOTFS=%s bash run-debian-proot-probe.sh\n' \
  "$PREFIX" "$PROOT_BIN" "$ROOTFS"
