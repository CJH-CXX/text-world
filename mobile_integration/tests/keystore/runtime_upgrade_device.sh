#!/usr/bin/env bash
# Actual historical code10 and code17 -> current same disposable signature upgrade. Never
# run on a real user's device or install a production signing package.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${BUILD_TOOLS:?}" "${ANDROID_JAR:?}" "${ECJ_JAR:?}" "${TW_KEYSTORE:?}" "${TW_KS_PASS:?}" "${ADB:?}" "${ANDROID_SERIAL:?}"
[[ "${TW_QA_ONLY:-0}" == 1 && "$ANDROID_SERIAL" == emulator-* ]] || exit 1
A=("$ADB" -P "${ANDROID_ADB_SERVER_PORT:-5037}" -s "$ANDROID_SERIAL")
[[ "$("${A[@]}" shell getprop ro.kernel.qemu|tr -d '\r')" == 1 ]] || exit 1
OLD="$1";NEW="$2";[[ -f "$OLD" && -f "$NEW" ]]||exit 1
ORIGIN="$3"
[[ "$ORIGIN" == 10 || "$ORIGIN" == 17 ]] || exit 1
python -B - "$OLD" "$NEW" <<'PY_SIGNERS'
from pathlib import Path
import sys
sys.path.insert(0,'scripts')
from release_identity import check_signer,verify
_,qa_cert=verify(Path(sys.argv[2]),qa=True,arm=False)
if check_signer(Path(sys.argv[1]))!=qa_cert:
    raise SystemExit('Refuse mismatched test signers.')
PY_SIGNERS
D=$(mktemp -d);trap 'rm -rf "$D"' EXIT
mkdir -p "$D/class" "$D/dex"
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$ANDROID_JAR:built/class" -d "$D/class" tests/keystore/RuntimeUpgradeInstrumentation.java
mapfile -t classes < <(find "$D/class" -name '*.class')
"$BUILD_TOOLS/d8" --min-api 29 --lib "$ANDROID_JAR" --classpath built/class --output "$D/dex" "${classes[@]}"
"$BUILD_TOOLS/aapt2" link -I "$ANDROID_JAR" --manifest tests/keystore/RuntimeUpgradeManifest.xml --min-sdk-version 29 --target-sdk-version 34 -o "$D/test.apk"
(cd "$D/dex"&&zip -q "$D/test.apk" classes.dex)
"$BUILD_TOOLS/zipalign" -f 4 "$D/test.apk" "$D/aligned.apk"
"$BUILD_TOOLS/apksigner" sign --ks "$TW_KEYSTORE" --ks-pass env:TW_KS_PASS --out "$D/signed.apk" "$D/aligned.apk"
"$BUILD_TOOLS/apksigner" verify "$D/signed.apk"
mkdir -p evidence
"${A[@]}" install "$OLD"
"${A[@]}" install -r "$D/signed.apk"
target=com.lumen.textworld.next.runtimeupgradetest/com.lumen.textworld.RuntimeUpgradeInstrumentation
run_upgrade_phase(){
 local phase="$1" report="evidence/runtime-upgrade-$ORIGIN-$1.txt"
 "${A[@]}" shell am instrument -w -r -e disposable_emulator true -e phase "$phase" -e origin "$ORIGIN" "$target" | tee "$report"
 grep -q 'INSTRUMENTATION_CODE: -1' "$report"
 grep -q "actual_${phase}.*=PASS" "$report"
}
run_upgrade_phase before
# PackageManager replacement with data retained. No downgrade flag.
"${A[@]}" install -r "$NEW"
run_upgrade_phase after
if [[ "$ORIGIN" == 17 ]]; then
 "${A[@]}" shell am force-stop com.lumen.textworld.next
 run_upgrade_phase reopen
fi
echo "PASS: code$ORIGIN -> V2; actual same-QA-signer Android replacement, ledger, vault and preferences."
