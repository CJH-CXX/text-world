#!/usr/bin/env bash
# Disposable emulator only. Tests app-private Keystore and a same-test-signature
# reinstall; not evidence that differently signed production packages can upgrade.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${BUILD_TOOLS:?}" "${ANDROID_JAR:?}" "${ECJ_JAR:?}" "${TW_KEYSTORE:?}" "${TW_KS_PASS:?}"
[[ "${TW_QA_ONLY:-0}" == 1 ]] || { echo 'Disposable QA emulator required';exit 1; }
D=$(mktemp -d); mkdir -p "$D/class" "$D/dex"
J=("tests/keystore/QaDocumentsProvider.java" "tests/keystore/QaFixturePickerActivity.java" "tests/keystore/QaActivityResultInstrumentation.java" "tests/keystore/DeviceKeyStoreInstrumentation.java" "tests/keystore/StreamBridgeInstrumentation.java" "tests/keystore/CreationLoadingInstrumentation.java")
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$ANDROID_JAR:built/class" -d "$D/class" "${J[@]}"
mapfile -t classes < <(find "$D/class" -name '*.class')
"$BUILD_TOOLS/d8" --min-api 29 --lib "$ANDROID_JAR" --classpath built/class --output "$D/dex" "${classes[@]}"
mkdir -p "$D/assets"
gzip -cd tests/backup_v024_fixture.json.gz > "$D/assets/qa-native.json"
python -B - "$D/assets/qa-external.json" <<'QAFIX'
import json,sys
from pathlib import Path
x=json.loads(Path('../portable_engine/examples/synthetic_domain_config_world.json').read_text())
x['title']='V029合成导入验收'
x['history']=[
 {'chapter':1,'title':'原文例','kind':'original','text':'这是合成档案的原文句子。此段必须逐字保留。'},
 {'chapter':2,'title':'摘要例','kind':'summary_only','event':'这一条是合成历史摘要，不是原始章节。'},
 {'chapter':3,'title':'缺失例','kind':'missing'}]
Path(sys.argv[1]).write_text(json.dumps(x,ensure_ascii=False),'utf8')
QAFIX
"$BUILD_TOOLS/aapt2" link -I "$ANDROID_JAR" -A "$D/assets" --manifest tests/keystore/AndroidManifest.xml --min-sdk-version 29 --target-sdk-version 34 -o "$D/test.apk"
(cd "$D/dex" && zip -q "$D/test.apk" classes.dex)
"$BUILD_TOOLS/zipalign" -f 4 "$D/test.apk" "$D/aligned.apk"
"$BUILD_TOOLS/apksigner" sign --ks "$TW_KEYSTORE" --ks-pass env:TW_KS_PASS --out "$D/test-signed.apk" "$D/aligned.apk"
"$BUILD_TOOLS/apksigner" verify "$D/test-signed.apk"
if [[ "${1:-}" == --build-only ]]; then echo "Compiled and signed test harness; device test NOT executed.";exit 0;fi
: "${ADB:?}" "${ANDROID_SERIAL:?}"
[[ "$ANDROID_SERIAL" == emulator-* ]] || exit 1
A=("$ADB" -P "${ANDROID_ADB_SERVER_PORT:-5037}" -s "$ANDROID_SERIAL")
[[ "$("${A[@]}" shell getprop ro.kernel.qemu|tr -d '\r')" == 1 ]] || { echo 'Not a QA emulator';exit 1; }
"${A[@]}" install -r "$D/test-signed.apk"
runphase(){ local phase="$1"; local report="$D/$phase.txt"; "${A[@]}" shell am instrument -w -r -e disposable_emulator true -e phase "$phase" com.lumen.textworld.next.keystoretest/com.lumen.textworld.DeviceKeyStoreInstrumentation | tee "$report"; grep -q 'INSTRUMENTATION_CODE: -1' "$report"; }
runphase full
runphase before_upgrade
"${A[@]}" install -r dist/TextWorld_M9_0.2.9.apk
runphase after_upgrade
echo 'PASS: synthetic Android Keystore encryption, clear, rejection and same-QA-signature reinstall. No production credential.'

"${A[@]}" shell am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.keystoretest/com.lumen.textworld.StreamBridgeInstrumentation | tee "$D/bridge.txt"
grep -q "INSTRUMENTATION_CODE: -1" "$D/bridge.txt"

"${A[@]}" shell am force-stop com.lumen.textworld.next
"${A[@]}" shell am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.keystoretest/com.lumen.textworld.CreationLoadingInstrumentation | tee "$D/creation.txt"
grep -q "INSTRUMENTATION_CODE: -1" "$D/creation.txt"

# Separate actual result/grant acceptance even when a DocumentsUI UI path is
# not automatable. The test APK fixture Activity is not a production picker.
"${A[@]}" shell am force-stop com.lumen.textworld.next
"${A[@]}" shell am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.keystoretest/com.lumen.textworld.QaActivityResultInstrumentation | tee "$D/real-grant.txt"
grep -q "INSTRUMENTATION_CODE: -1" "$D/real-grant.txt"
