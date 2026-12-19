#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ASSETS="$ROOT/android/app/src/main/assets"
VERSION="bootstrap-2026.02.12-r1+apt.android-7"
EXPECTED="ea2aeba8819e517db711f8c32369e89e7c52cee73e07930ff91185e1ab93f4f3"
DEST="$ASSETS/bootstrap-aarch64.zip"
TMP="$DEST.tmp.$$"
mkdir -p "$ASSETS"
trap 'rm -f "$TMP"' EXIT
if [[ -f "$DEST" ]] && echo "$EXPECTED  $DEST" | sha256sum -c --status; then
  echo "Verified cached ARM64 bootstrap: $DEST"
  exit 0
fi
rm -f "$DEST"
URL="https://github.com/termux/termux-packages/releases/download/$VERSION/bootstrap-aarch64.zip"
curl -fL --retry 3 --retry-delay 2 "$URL" -o "$TMP"
echo "$EXPECTED  $TMP" | sha256sum -c -
mv "$TMP" "$DEST"
echo "Verified bootstrap installed: $DEST"
