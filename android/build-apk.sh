#!/bin/sh
# Gradle-less Android APK build for CS-next diagnostic (Kotlin sources)
# Usage: sh build-apk.sh
set -eu

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_DIR/app/src/main"

MIN_SDK=${MIN_SDK:-24}
TARGET_SDK=${TARGET_SDK:-28}
VERSION_CODE=${VERSION_CODE:-1}
VERSION_NAME=${VERSION_NAME:-0.1.0-diagnostic}
KEYSTORE=${KEYSTORE:-$HOME/.android/debug.keystore}
KS_ALIAS=${KS_ALIAS:-androiddebugkey}
KS_PASS=${KS_PASS:-android}
export KS_PASS

fail() { echo "build-apk: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || fail "$1 is not installed"; }

for tool in kotlinc javac jar aapt2 d8 apksigner keytool; do need "$tool"; done
[ -f AndroidManifest.xml ] || fail "AndroidManifest.xml not found in $(pwd)"

if [ -z "${ANDROID_JAR:-}" ]; then
    for candidate in \
        "$HOME/android-sdk/platforms/android-33/android.jar" \
        "$HOME/android-sdk/platforms/android-34/android.jar" \
        "${ANDROID_HOME:-}/platforms/android-34/android.jar" \
        "${ANDROID_SDK_ROOT:-}/platforms/android-34/android.jar" \
        "/opt/android-sdk/platforms/android-34/android.jar"; do
        if [ -n "$candidate" ] && [ -f "$candidate" ]; then
            ANDROID_JAR=$candidate
            break
        fi
    done
fi
[ -n "${ANDROID_JAR:-}" ] && [ -f "$ANDROID_JAR" ] || fail "android.jar not found; set ANDROID_JAR"

KOTLIN_STDLIB=${KOTLIN_STDLIB:-}
if [ -z "$KOTLIN_STDLIB" ]; then
    KOTLIN_BIN=$(command -v kotlinc)
    for candidate in "$(dirname "$KOTLIN_BIN")/../lib/kotlin-stdlib.jar" "$HOME/.sdkman/candidates/kotlin/current/lib/kotlin-stdlib.jar"; do
        if [ -f "$candidate" ]; then
            KOTLIN_STDLIB=$candidate
            break
        fi
    done
fi
[ -n "$KOTLIN_STDLIB" ] && [ -f "$KOTLIN_STDLIB" ] || fail "kotlin-stdlib.jar not found; set KOTLIN_STDLIB"

PACKAGE=$(sed -n 's/.*package="\([^"]*\)".*/\1/p' AndroidManifest.xml | head -n 1)
if [ -z "$PACKAGE" ]; then
    PACKAGE="app.csnext.diagnostic"
    sed -i 's|<manifest |<manifest package="app.csnext.diagnostic" |' AndroidManifest.xml
    echo "build-apk: injected package=$PACKAGE into AndroidManifest.xml"
fi

rm -rf ../../build
mkdir -p ../../build/classes ../../build/dex ../../build/gen ../../build/r

# 1. Compile Kotlin sources
echo "build-apk: compiling Kotlin..."
find java -name '*.kt' > ../../build/sources.txt
[ -s ../../build/sources.txt ] || fail "no .kt sources under java/"
bash -c "kotlinc -jvm-target 1.8 -cp '$ANDROID_JAR' -d ../../build/classes @../../build/sources.txt"

# 2. Compile resources with aapt2
LINK_INPUTS=""
if [ -d res ] && [ -n "$(ls -A res 2>/dev/null)" ]; then
    echo "build-apk: compiling resources..."
    aapt2 compile --dir res -o ../../build/res.zip
    LINK_INPUTS="../../build/res.zip"
fi

mkdir -p ../../build/assets
if [ -d assets ] && [ -n "$(ls -A assets 2>/dev/null)" ]; then
    cp -a assets/. ../../build/assets/
fi
if [ -d ../../../../spikes/android-runtime ] && [ -n "$(ls -A ../../../../spikes/android-runtime 2>/dev/null)" ]; then
    cp ../../../../spikes/android-runtime/* ../../build/assets/
    if [ -d ../../../../spikes/cybara ]; then
        cp ../../../../spikes/cybara/*.sh ../../build/assets/
    fi
fi
if [ -d ../../../../engine ]; then
    python3 -c '
import pathlib, zipfile
root = pathlib.Path("../../../../engine")
out = pathlib.Path("../../build/assets/csengine.zip")
with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for path in sorted(root.glob("*.py")):
        info = zipfile.ZipInfo(f"engine/{path.name}", (2020, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info, path.read_bytes())
'
fi
ASSET_ARGS=""
if [ -n "$(ls -A ../../build/assets 2>/dev/null)" ]; then
    ASSET_ARGS="-A ../../build/assets"
fi

# 3. Link resources into base APK
echo "build-apk: linking resources..."
aapt2 link -I "$ANDROID_JAR" --manifest AndroidManifest.xml $ASSET_ARGS \
    --java ../../build/gen --min-sdk-version "$MIN_SDK" --target-sdk-version "$TARGET_SDK" \
    --version-code "$VERSION_CODE" --version-name "$VERSION_NAME" \
    -o ../../build/base.apk $LINK_INPUTS

# 4. Convert Java/Kotlin classes to DEX with d8
echo "build-apk: compiling DEX..."
jar cf ../../build/classes.jar -C ../../build/classes .
d8 --min-api "$MIN_SDK" --lib "$ANDROID_JAR" --output ../../build/dex ../../build/classes.jar "$KOTLIN_STDLIB"

# 5. Add DEX entries to APK (keeps resources.arsc stored and aligned)
cp ../../build/base.apk ../../build/unsigned.apk
for dex in ../../build/dex/classes*.dex; do
    jar --update --file ../../build/unsigned.apk -C ../../build/dex "$(basename "$dex")"
done

# 6. Create keystore if missing
if [ ! -f "$KEYSTORE" ]; then
    [ "$KEYSTORE" = "$HOME/.android/debug.keystore" ] || fail "keystore $KEYSTORE does not exist"
    mkdir -p "$(dirname "$KEYSTORE")"
    keytool -genkeypair -keystore "$KEYSTORE" -storepass "$KS_PASS" -keypass "$KS_PASS" \
        -alias "$KS_ALIAS" -keyalg RSA -keysize 2048 -validity 10000 \
        -dname "CN=Android Debug,O=Android,C=US"
fi

# 7. Sign APK
OUT="../../build/$PACKAGE.apk"
apksigner sign --ks "$KEYSTORE" --ks-key-alias "$KS_ALIAS" \
    --ks-pass env:KS_PASS --key-pass env:KS_PASS --out "$OUT" ../../build/unsigned.apk
apksigner verify "$OUT"

echo "APK: $(dirname "$OUT")/$(basename "$OUT")"
echo "Package: $PACKAGE"
