#!/usr/bin/env bash
# Standalone build or genuine QA emulator test, never target a user's handset.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
QA="$(cd "$HERE/../.." && pwd)"
: "${V031_ROOT:?path to integrated V031 root, containing mobile_integration/}" "${ANDROID_JAR:?}" "${ECJ_JAR:?}" "${BUILD_TOOLS:?}"
V031_ROOT="$(cd "$V031_ROOT" && pwd)"
if [[ "${TW_QA_ONLY:-0}" != 1 ]];then echo 'Disposable QA only';exit 1;fi
D="$(mktemp -d)";mkdir -p "$D/app-class" "$D/class" "$D/dex" "$D/assets"
# Use actual V031 app classes when CI already compiled them; otherwise typecheck
# the real production sources, without modifying anything in that tree.
if [[ -d "$V031_ROOT/mobile_integration/built/class" ]];then
  APP_CLASS="$V031_ROOT/mobile_integration/built/class"
else
  mapfile -t appsrc < <(find "$V031_ROOT/mobile_integration/app/src" -name '*.java' |sort)
  java -jar "$ECJ_JAR" -1.8 -proc:none -nowarn -encoding UTF-8 -cp "$ANDROID_JAR" -d "$D/app-class" "${appsrc[@]}"
  APP_CLASS="$D/app-class"
fi
python -B "$QA/tests/make_v031_gift_device_assets.py" "$V031_ROOT" "$D/assets"
java -jar "$ECJ_JAR" -1.8 -proc:none -nowarn -encoding UTF-8 -cp "$ANDROID_JAR:$APP_CLASS" -d "$D/class" "$HERE/V031GiftInstrumentation.java"
mapfile -t classes < <(find "$D/class" -name '*.class'|sort)
"$BUILD_TOOLS/d8" --min-api 29 --lib "$ANDROID_JAR" --classpath "$APP_CLASS" --output "$D/dex" "${classes[@]}"
"$BUILD_TOOLS/aapt2" link -I "$ANDROID_JAR" -A "$D/assets" --manifest "$HERE/V031GiftManifest.xml" --min-sdk-version 29 --target-sdk-version 34 -o "$D/test.apk"
(cd "$D/dex" && zip -q "$D/test.apk" classes.dex)
"$BUILD_TOOLS/zipalign" -f 4 "$D/test.apk" "$D/aligned.apk"
if [[ "${1:-}" == --build-only ]];then
    echo "Compiled actual app/QA Java, D8, synthetic assets, resource APK: $D/aligned.apk"
    echo 'ANDROID DEVICE TEST NOT EXECUTED'
    exit 0
fi
: "${ADB:?}" "${ANDROID_SERIAL:?}" "${TW_KEYSTORE:?same ephemeral QA signature as installed app}" "${TW_KS_PASS:?}"
[[ "$ANDROID_SERIAL" == emulator-* ]] || { echo 'Must identify disposable emulator';exit 1; }
A=("$ADB" -P "${ANDROID_ADB_SERVER_PORT:-5037}" -s "$ANDROID_SERIAL")
[[ "$("${A[@]}" shell getprop ro.kernel.qemu|tr -d '\r')" == 1 ]] || { echo 'Not a QA emulator';exit 1; }
# Never reinstall or clear production package. Target must already exist with
# the same disposable CI signature as this instrumentation and code version.
"${A[@]}" shell pm path com.lumen.textworld.next | grep -q '^package:'
"$BUILD_TOOLS/apksigner" sign --ks "$TW_KEYSTORE" --ks-pass env:TW_KS_PASS --out "$D/signed.apk" "$D/aligned.apk"
"$BUILD_TOOLS/apksigner" verify "$D/signed.apk"
"${A[@]}" install -r "$D/signed.apk"
"${A[@]}" shell am force-stop com.lumen.textworld.next
report="${TW_GIFT_QA_REPORT:-$D/device.txt}"
"${A[@]}" shell am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.giftqatest/com.lumen.textworld.V031GiftInstrumentation | tee "$report"
grep -q 'INSTRUMENTATION_CODE: -1' "$report"
for flag in policy_without_auto_settlement pending_actual_lock actual_cancel_restores old_chapter_and_world_unchanged actual_independent_reply_native_restore actual_finite_return_only;do
    grep -q "$flag=true" "$report" || { echo "Missing real device marker: $flag";exit 1; }
done
echo "Real V031 device gift QA PASS: $report"
