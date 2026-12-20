#!/usr/bin/env bash
set -Eeuo pipefail

# Fetch the pinned Cybara Linux ARM64 CLI/gateway into an app-private package
# directory. The release artifact is a standalone Linux ARM64 executable;
# it is intended to run inside the Debian ARM64 guest, not Android/Bionic.
#
# Cybara v1.0.2628 release asset:
# https://github.com/metaspartan/cybara/releases/tag/v1.0.2628
# SHA-256 is taken from the GitHub Release asset metadata.

VERSION="${CYBARA_VERSION:-1.0.2628}"
EXPECTED_SHA256="${CYBARA_SHA256:-d3db648a9abb19c6a1d19e81b70163daefc46974fec5d0bbfd138e5939a1eede}"
DEST_DIR="${CYBARA_PACKAGE_DIR:-}"
if [[ -z "$DEST_DIR" ]]; then
  echo "CYBARA_PACKAGE_DIR must point to the app-private Cybara package directory" >&2
  exit 2
fi
mkdir -p "$DEST_DIR"
DEST_DIR="$(cd "$DEST_DIR" && pwd)"
BIN="$DEST_DIR/cybara"
URL="https://github.com/metaspartan/cybara/releases/download/v${VERSION}/cybara-v${VERSION}-linux-arm64-cli"
TMP="$DEST_DIR/.cybara.download.$$"

cleanup() { rm -f "$TMP"; }
trap cleanup EXIT

if [[ -x "$BIN" ]] && printf '%s  %s\n' "$EXPECTED_SHA256" "$BIN" | sha256sum -c - >/dev/null 2>&1; then
  echo "PASS: pinned Cybara binary already present and checksum verified"
  "$BIN" --version
  exit 0
fi

DF_LINE="$(df -Pk "$DEST_DIR" | tail -n 1)"
set -- $DF_LINE
AVAILABLE_KB="${4:-}"
REQUIRED_KB=420000
if [[ -z "$AVAILABLE_KB" || "$AVAILABLE_KB" -lt "$REQUIRED_KB" ]]; then
  echo "Insufficient free storage: need at least ${REQUIRED_KB} KiB in $DEST_DIR" >&2
  exit 3
fi

curl --fail --location --retry 3 --connect-timeout 20 "$URL" -o "$TMP"
printf '%s  %s\n' "$EXPECTED_SHA256" "$TMP" | sha256sum -c -
chmod 700 "$TMP"
mv -f "$TMP" "$BIN"
"$BIN" --version
printf 'PASS: Cybara Linux ARM64 binary downloaded and checksum verified\n'
printf 'version=%s\npath=%s\nsha256=%s\n' "$VERSION" "$BIN" "$EXPECTED_SHA256"
