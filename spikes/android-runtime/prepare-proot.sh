#!/usr/bin/env bash
set -Eeuo pipefail

# Install the Android/Bionic PRoot host package into CS's private Termux-style
# prefix, then prove its executable and guest loader resolve from that prefix.
# Run only after the pinned ARM64 bootstrap has been installed and apt sources
# plus the Termux signing keyring are healthy.

PREFIX="${PREFIX:-${TERMUX_PREFIX:-}}"
[[ -n "$PREFIX" && -d "$PREFIX" ]] || {
  echo "PREFIX must point to the installed app-private Bionic prefix" >&2
  exit 2
}
PREFIX="$(cd "$PREFIX" && pwd)"
APT_GET="${APT_GET:-$PREFIX/bin/apt-get}"
APT_CONFIG="${APT_CONFIG:-$PREFIX/etc/apt/apt.conf}"
PROOT_BIN="$PREFIX/bin/proot"
PROOT_LOADER="$PREFIX/libexec/proot/loader"
HOST_TMP="${PROOT_TMP_DIR:-${TMPDIR:-$PREFIX/tmp}/csnext-proot}"
source "$(dirname "$0")/run-with-termux-prefix.sh"

# The Termux bootstrap ships no relocated apt.conf; apt's compiled-in
# config/Etc paths point at the standard Termux prefix, which is absent on
# this device. Point apt at the relocated app-private config so apt-get
# works inside CS's private prefix without a Termux app installed.
if [[ -z "${APT_CONFIG:-}" && -r "$PREFIX/etc/apt/apt.conf" ]]; then
  export APT_CONFIG="$PREFIX/etc/apt/apt.conf"
fi
if [[ -z "${APT_CONFIG:-}" || ! -r "$APT_CONFIG" ]]; then
  echo "APT config not found or not readable: ${APT_CONFIG:-$PREFIX/etc/apt/apt.conf}" >&2
  exit 4
fi

[[ -x "$APT_GET" ]] || { echo "apt-get not found in prefix: $APT_GET" >&2; exit 3; }
[[ -f "$APT_CONFIG" ]] || { echo "APT_CONFIG not found: $APT_CONFIG" >&2; exit 4; }
mkdir -p "$HOST_TMP"

# Termux's exec-preload rewrites execve paths for its own prefix. PRoot must
# supervise Debian's glibc executables without that Termux-specific hook.
unset LD_PRELOAD
export PREFIX TERMUX_PREFIX="$PREFIX"
export APT_CONFIG
export DEBIAN_FRONTEND=noninteractive
export PATH="$PREFIX/bin:$PATH"
export LD_LIBRARY_PATH="$PREFIX/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export TMPDIR="$HOST_TMP"
export PROOT_TMP_DIR="$HOST_TMP"
export PROOT_LOADER

# Diagnostic: dpkg resolves its helper programs through PATH. Print the
# effective value and the helper files before the first package install so a
# device log shows whether the helpers are missing, not executable, or
# outside PATH.
echo "DIAG PATH=$PATH"
echo "DIAG PREFIX=$PREFIX"
echo "DIAG APT_CONFIG=$APT_CONFIG"
for helper in sh rm tar diff dpkg-deb dpkg-split start-stop-daemon; do
  if resolved="$(command -v "$helper" 2>/dev/null)"; then
    if [[ -x "$resolved" ]]; then
      echo "DIAG helper $helper -> $resolved (executable)"
    else
      echo "DIAG helper $helper -> $resolved (NOT executable)"
    fi
  else
    echo "DIAG helper $helper -> NOT FOUND in PATH"
  fi
done
ls -l "$PREFIX/bin/sh" "$PREFIX/bin/rm" "$PREFIX/bin/tar" "$PREFIX/bin/diff" \
  "$PREFIX/bin/dpkg-deb" "$PREFIX/bin/dpkg-split" \
  "$PREFIX/bin/start-stop-daemon" 2>&1 || true
"$PREFIX/bin/dpkg" --version 2>&1 | head -n 2 || true
"$PREFIX/bin/apt-config" dump DPkg::Path 2>&1 || true

"$APT_GET" update
"$APT_GET" install -y --no-install-recommends proot

if [[ ! -x "$PROOT_BIN" ]]; then
  echo "PRoot package did not install $PROOT_BIN" >&2
  ls -ld "$(dirname "$PREFIX")/apt-root/data/data/com.termux/files/usr" 2>&1 || true
  ls -l "$PROOT_BIN" "$PREFIX/data/data/com.termux/files/usr/bin/proot" 2>&1 || true
  exit 10
fi
[[ -x "$PROOT_LOADER" ]] || { echo "PRoot guest loader missing: $PROOT_LOADER" >&2; exit 11; }

"$PROOT_BIN" --help >/dev/null
run_with_termux_prefix "$APT_GET" update

PROOT_VERSION="$("$PROOT_BIN" --version 2>&1 | head -n 1)"
PACKAGE_VERSION="$(run_with_termux_prefix "$PREFIX/bin/dpkg-query" -W -f='${Version}' proot)"
[[ -n "$PACKAGE_VERSION" ]] || { echo "Cannot read the installed PRoot package version" >&2; exit 13; }
printf 'PASS: PRoot host executable and loader are usable\n'
printf 'prefix=%s\nproot=%s\npackage_version=%s\nloader=%s\n' \
  "$PREFIX" "$PROOT_BIN" "$PACKAGE_VERSION" "$PROOT_LOADER"
[[ -n "$PROOT_VERSION" ]] && printf 'version_output=%s\n' "$PROOT_VERSION"
printf 'runtime_env: unset LD_PRELOAD; LD_LIBRARY_PATH=%s; PROOT_LOADER=%s; PROOT_TMP_DIR=%s\n' \
  "$LD_LIBRARY_PATH" "$PROOT_LOADER" "$PROOT_TMP_DIR"
