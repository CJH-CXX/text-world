#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"; BT="${BUILD_TOOLS:-$PWD/../toolchain/sdk/android-15}"; A="${ANDROID_JAR:-$PWD/../toolchain/sdk/android-35/android.jar}"
ECJ="${ECJ_JAR:-$PWD/../toolchain/ecj.jar}"; NDK="${ANDROID_NDK_HOME:-$PWD/cache/android-ndk-r28c}"
C="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin";B="$PWD/built"
mkdir -p "$B/class" "$B/dex" "$B/native" dist evidence
python scripts/package_runtime.py
for row in 'arm arm64-v8a aarch64-linux-android' 'x86 x86_64 x86_64-linux-android'; do
 read -r d abi target <<<"$row";pref="$PWD/cache/$d/prefix"
 "$C/${target}29-clang" -fPIC -shared -O2 -Wl,-z,max-page-size=16384,-z,now,-z,relro -I"$pref/include/python3.14" native/bridge.c -L"$pref/lib" -lpython3.14 -o "$B/native/lib/$abi/libtwbridge.so"
done
"$BT/aapt2" compile --dir app/res -o "$B/res.zip"
"$BT/aapt2" link -o "$B/base.apk" -I "$A" --manifest app/AndroidManifest.xml "$B/res.zip" --min-sdk-version 29 --target-sdk-version 34
java -jar "$ECJ" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$A" -d "$B/class" $(find app/src -name '*.java')
"$BT/d8" --min-api 29 --lib "$A" --output "$B/dex" $(find "$B/class" -name '*.class')
cp "$B/base.apk" "$B/unsigned.apk"
(cd "$B/dex" && zip -q "$B/unsigned.apk" classes.dex)
(cd "$B" && zip -q "$B/unsigned.apk" assets/arm64-v8a.zip assets/x86_64.zip assets/game.zip assets/stdlib.zip)
(cd "$B/native" && zip -qr -9 "$B/unsigned.apk" lib)
"$BT/zipalign" -f -P 16 4 "$B/unsigned.apk" "$B/aligned.apk"
: "${TW_KEYSTORE:?Provide your own signing keystore in TW_KEYSTORE}"; KS="$TW_KEYSTORE"; : "${TW_KS_PASS:?Must supply TW_KS_PASS (do not include in source bundles)}"
"$BT/apksigner" sign --ks "$KS" --ks-pass env:TW_KS_PASS --out "$ROOT/dist/TextWorld_M9_0.2.2.apk" "$B/aligned.apk"
"$BT/apksigner" verify --verbose --print-certs "$ROOT/dist/TextWorld_M9_0.2.2.apk" > "$ROOT/evidence/signature.txt"
"$BT/aapt2" dump badging "$ROOT/dist/TextWorld_M9_0.2.2.apk" > "$ROOT/evidence/manifest.txt"
sha256sum "$ROOT/dist/TextWorld_M9_0.2.2.apk"

# Produce a separate smaller arm64 install for handsets while retaining universal for emulator QA.
cp "$B/unsigned.apk" "$B/arm.apk"
zip -qd "$B/arm.apk" 'lib/x86_64/*' assets/x86_64.zip
"$BT/zipalign" -f -P 16 4 "$B/arm.apk" "$B/arm-aligned.apk"
"$BT/apksigner" sign --ks "$KS" --ks-pass env:TW_KS_PASS --out "$ROOT/dist/TextWorld_M9_0.2.2_arm64.apk" "$B/arm-aligned.apk"
"$BT/apksigner" verify --verbose --print-certs "$ROOT/dist/TextWorld_M9_0.2.2_arm64.apk" > "$ROOT/evidence/arm64-signature.txt"
if [[ "${TW_QA_ONLY:-0}" == 1 ]]; then
 printf 'QA only; signed by a temporary test key, not for distribution or in-place upgrade.\n' > dist/QA_ONLY.txt
 echo 'QA only; no update manifest generated'
else
 python scripts/public_manifest.py
fi
