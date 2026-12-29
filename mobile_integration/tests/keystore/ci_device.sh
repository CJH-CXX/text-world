#!/usr/bin/env bash
# Disposable emulator only. Tests app-private Keystore and a same-test-signature
# reinstall; not evidence that differently signed production packages can upgrade.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${BUILD_TOOLS:?}" "${ANDROID_JAR:?}" "${ECJ_JAR:?}" "${TW_KEYSTORE:?}" "${TW_KS_PASS:?}"
[[ "${TW_QA_ONLY:-0}" == 1 ]] || { echo 'Disposable QA emulator required';exit 1; }
D=$(mktemp -d); mkdir -p "$D/class" "$D/dex"
J=("tests/keystore/V2ChronicleInstrumentation.java" "tests/keystore/V034OrganizationInstrumentation.java" "tests/keystore/V033DiscipleInstrumentation.java" "tests/keystore/V033AdvisorRuleInstrumentation.java" "tests/keystore/V032PracticeGoalInstrumentation.java" "tests/keystore/V030SummonInstrumentation.java" "tests/keystore/QaDocumentsUiActionInstrumentation.java" "tests/keystore/QaActivityResultInstrumentation.java" "tests/keystore/DeviceKeyStoreInstrumentation.java" "tests/keystore/StreamBridgeInstrumentation.java" "tests/keystore/CreationLoadingInstrumentation.java")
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
mkdir -p "$D/instrument-assets"
if [[ -z "${TW_CHRONICLE_QA:-}" ]];then
 TW_CHRONICLE_QA="$D/chronicle"
 mkdir -p "$TW_CHRONICLE_QA" "$D/native-game"
 unzip -q built/assets/game.zip -d "$D/native-game"
 TW_TEST_PACKAGE_ROOT="$D/native-game" python -B tests/test_native_longplay.py --assets "$TW_CHRONICLE_QA"
 TW_TEST_PACKAGE_ROOT="$D/native-game" python -B tests/test_native_recall.py --assets "$TW_CHRONICLE_QA"
 TW_TEST_PACKAGE_ROOT="$D/native-game" python -B tests/test_native_decisions.py --assets "$TW_CHRONICLE_QA"
 TW_TEST_PACKAGE_ROOT="$D/native-game" python -B tests/test_native_live_protocol.py --assets "$TW_CHRONICLE_QA"
fi
cp "$TW_CHRONICLE_QA"/qa-v2-{campus,cultivation,reunion,decisions,dialogue,initiative,pause}.json "$D/instrument-assets/"
PYTHONPATH="tests:assets:..:../lite_engine" python -B - "$D/instrument-assets/qa-actor-spawn.json" <<'QASPAWN'
import json,sys
from pathlib import Path
from test_v030_mobile_spawn import source
Path(sys.argv[1]).write_text(json.dumps(source(),ensure_ascii=False),'utf-8')
QASPAWN
python -B tests/make_v032_goal_device_assets.py .. "$D/instrument-assets"
python -B tests/make_v033_advisor_device_asset.py .. "$D/instrument-assets"
python -B tests/make_v033_disciple_device_assets.py .. "$D/instrument-assets"
python -B tests/make_v034_org_device_assets.py .. "$D/instrument-assets"
"$BUILD_TOOLS/aapt2" link -I "$ANDROID_JAR" -A "$D/instrument-assets" --manifest tests/keystore/AndroidManifest.xml --min-sdk-version 29 --target-sdk-version 34 -o "$D/test.apk"
(cd "$D/dex" && zip -q "$D/test.apk" classes.dex)
"$BUILD_TOOLS/zipalign" -f 4 "$D/test.apk" "$D/aligned.apk"
"$BUILD_TOOLS/apksigner" sign --ks "$TW_KEYSTORE" --ks-pass env:TW_KS_PASS --out "$D/test-signed.apk" "$D/aligned.apk"
"$BUILD_TOOLS/apksigner" verify "$D/test-signed.apk"
# Use a genuine separately installed app/package UID rather than hosting
# fixture Activity/DocumentProvider inside the instrumentation package.
mkdir -p "$D/fixture-class" "$D/fixture-dex"
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$ANDROID_JAR" -d "$D/fixture-class" tests/keystore/QaDocumentsProvider.java tests/keystore/QaFixturePickerActivity.java
mapfile -t fixture_classes < <(find "$D/fixture-class" -name '*.class')
"$BUILD_TOOLS/d8" --min-api 29 --lib "$ANDROID_JAR" --output "$D/fixture-dex" "${fixture_classes[@]}"
"$BUILD_TOOLS/aapt2" link -I "$ANDROID_JAR" -A "$D/assets" --manifest tests/keystore/QaFixtureManifest.xml --min-sdk-version 29 --target-sdk-version 34 -o "$D/fixture.apk"
(cd "$D/fixture-dex" && zip -q "$D/fixture.apk" classes.dex)
"$BUILD_TOOLS/zipalign" -f 4 "$D/fixture.apk" "$D/fixture-aligned.apk"
"$BUILD_TOOLS/apksigner" sign --ks "$TW_KEYSTORE" --ks-pass env:TW_KS_PASS --out "$D/fixture-signed.apk" "$D/fixture-aligned.apk"
"$BUILD_TOOLS/apksigner" verify "$D/fixture-signed.apk"

if [[ "${1:-}" == --build-only ]]; then echo "Compiled and signed test harness; device test NOT executed.";exit 0;fi
: "${ADB:?}" "${ANDROID_SERIAL:?}"
[[ "$ANDROID_SERIAL" == emulator-* ]] || exit 1
A=("$ADB" -P "${ANDROID_ADB_SERVER_PORT:-5037}" -s "$ANDROID_SERIAL")
[[ "$("${A[@]}" shell getprop ro.kernel.qemu|tr -d '\r')" == 1 ]] || { echo 'Not a QA emulator';exit 1; }
"${A[@]}" install -r "$D/test-signed.apk"
"${A[@]}" install -r "$D/fixture-signed.apk"
mkdir -p evidence
"${A[@]}" shell am start -W -n com.lumen.textworld.qafixture/com.lumen.textworld.QaFixturePickerActivity -a com.lumen.textworld.qafixture.INIT
"${A[@]}" shell dumpsys package com.lumen.textworld.qafixture > evidence/qa-provider-companion-package.txt
"${A[@]}" shell cmd package resolve-activity --brief -n com.lumen.textworld.qafixture/com.lumen.textworld.QaFixturePickerActivity | tee evidence/qa-provider-companion-resolve.txt
"${A[@]}" shell dumpsys activity activities > evidence/qa-provider-companion-start.txt
grep -q "com.lumen.textworld.qafixture.documents" evidence/qa-provider-companion-package.txt
grep -q "stopped=false" evidence/qa-provider-companion-package.txt

runphase(){ local phase="$1"; local report="$D/$phase.txt"; "${A[@]}" shell am instrument -w -r -e disposable_emulator true -e phase "$phase" com.lumen.textworld.next.keystoretest/com.lumen.textworld.DeviceKeyStoreInstrumentation | tee "$report"; grep -q 'INSTRUMENTATION_CODE: -1' "$report"; }
V033_RC=0
if [[ "${TW_URI_CONTROL_ONLY:-0}" != 1 ]];then
runphase full
runphase before_upgrade
"${A[@]}" install -r "dist/$(python -B scripts/release_identity.py).apk"
runphase after_upgrade
echo 'PASS: synthetic Android Keystore encryption, clear, rejection and same-QA-signature reinstall. No production credential.'

"${A[@]}" shell am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.keystoretest/com.lumen.textworld.StreamBridgeInstrumentation | tee "$D/bridge.txt"
grep -q "INSTRUMENTATION_CODE: -1" "$D/bridge.txt"

"${A[@]}" shell am force-stop com.lumen.textworld.next
"${A[@]}" shell am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.keystoretest/com.lumen.textworld.CreationLoadingInstrumentation | tee "$D/creation.txt"
grep -q "INSTRUMENTATION_CODE: -1" "$D/creation.txt"

# V030 genuine dynamic actor/receipt and read-only author rule settings.
"${A[@]}" shell am force-stop com.lumen.textworld.next
"${A[@]}" shell am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.keystoretest/com.lumen.textworld.V030SummonInstrumentation | tee "$D/summon.txt"
grep -q "INSTRUMENTATION_CODE: -1" "$D/summon.txt"
# Actual V032 stage authorization and genuine progressed/cancel-safe native cases.
"${A[@]}" shell am force-stop com.lumen.textworld.next
"${A[@]}" shell am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.keystoretest/com.lumen.textworld.V032PracticeGoalInstrumentation | tee "$D/goal-v032.txt"
cp "$D/goal-v032.txt" evidence/v032-goal-device.txt
grep -q 'INSTRUMENTATION_CODE: -1' "$D/goal-v032.txt"
for flag in preview_no_debit paid_resume_without_repeat science_actual_skill new_event_before_spend ordinary_no_fabricated_goal; do
  grep -q "$flag=true" "$D/goal-v032.txt" || { echo "Missing actual stage marker $flag";exit 1; }
done



# Independent actual UI/JNI groups preserve exact failure status and run others.
# Only the disposable chronicle test transmits PNGs. Keep the payload out of
# the public job log and reject truncated, reordered or missing screenshots.
v2_capture(){
 if [[ "$1" != V2ChronicleInstrumentation ]];then cat;return;fi
 python -u -B -c '
import base64,hashlib,sys
from pathlib import Path
shots={n:bytearray() for n in ("campus","cultivation","reunion","quiet","decisions","dialogue","initiative")}
prefix="INSTRUMENTATION_STATUS: tw_chronicle_png="
for line in sys.stdin:
    if not line.startswith(prefix):
        if line.strip()!="INSTRUMENTATION_STATUS_CODE: 2":sys.stdout.write(line)
        continue
    name,pos,part=line[len(prefix):].strip().split(":",2)
    if name not in shots or int(pos)!=len(shots[name]) or len(part)>16384 or int(pos)>8000000:
        raise ValueError("bad screenshot sequence")
    shots[name].extend(base64.b64decode(part,validate=True))
for name,png in shots.items():
    if not (png.startswith(b"\x89PNG\r\n\x1a\n") and png.endswith(b"IEND\xaeB\x60\x82")):
        raise ValueError("missing or incomplete screenshot "+name)
    path=Path("evidence")/("v2-chronicle-"+name+".png")
    path.write_bytes(png)
    print("CHRONICLE PNG",name,len(png),hashlib.sha256(png).hexdigest())
'
}
v033_run(){
 local klass="$1" name="$2";shift 2
 "${A[@]}" shell am force-stop com.lumen.textworld.next
 set +e
 "${A[@]}" shell am instrument -w -r -e disposable_emulator true "com.lumen.textworld.next.keystoretest/com.lumen.textworld.$klass" | v2_capture "$klass" | tee "$D/$name.txt"
 local rc=$?
 set -e
 cp "$D/$name.txt" "evidence/$name.txt"
 if [[ "$rc" != 0 ]] || ! grep -q 'INSTRUMENTATION_CODE: -1' "$D/$name.txt";then V033_RC=1;fi
 for flag in "$@";do
  if ! grep -q "$flag=true" "$D/$name.txt";then echo "Missing real device marker: $flag";V033_RC=1;fi
 done
}
v033_run V2ChronicleInstrumentation v2-chronicle-device cultivation_replay_and_icons campus_replay_and_icons reunion_replay_and_icons decisions_replay_and_icons dialogue_replay_and_icons initiative_replay_and_icons no_online_or_state_change
v033_run V033AdvisorRuleInstrumentation v033-advisor-rule-device incomplete_no_commit_original_preserved separate_segmentation_consent_no_send two_reviews_no_debit actual_rule_registered_without_execution actual_literal_gift_policy_no_auto_gift
v033_run V033DiscipleInstrumentation v033-disciple-device policy_explicit_and_no_auto_relation actual_pending_no_player_accept actual_invite_cancel_no_reward actual_independent_accept_native_restore finite_accepted_reward_once
v033_run V034OrganizationInstrumentation v034-organization-device administrative_preserved_pending historical_never_selectable explicit_preview_no_commit actual_named_mapping_no_reward owner_only_proposed uncertain_source_blocked
else echo "Focused real URI controls; previous Keystore/JNI/creation tests remain separate evidence.";fi
# Separate actual result/grant acceptance even when a DocumentsUI UI path is
# not automatable. The test APK fixture Activity is not a production picker.
"${A[@]}" shell am force-stop com.lumen.textworld.next
set +e
"${A[@]}" shell am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.keystoretest/com.lumen.textworld.QaActivityResultInstrumentation | tee "$D/real-grant.txt"
grant_rc=${PIPESTATUS[0]}
set -e
cp "$D/real-grant.txt" evidence/qa-provider-actual-result.txt
"${A[@]}" logcat -d -s TWQAActivityResult:I TWQAImportIO:I TWQAPick:I TWQADoc:I ActivityTaskManager:I AndroidRuntime:E '*:S' > evidence/qa-provider-actual-result-log.txt
"${A[@]}" shell dumpsys activity activities > evidence/qa-provider-actual-result-activity.txt

SAF_RC=$V033_RC
if [[ "$grant_rc" != 0 ]] || ! grep -q "INSTRUMENTATION_CODE: -1" "$D/real-grant.txt";then SAF_RC=1;fi
actual_picker(){
 local source="$1" filename="$2" kind="$3" title="$4" rev="$5"
 local sha report="$D/doc-$kind.txt"
 sha=$(sha256sum "$source"|awk '{print $1}')
 "${A[@]}" shell mkdir -p /sdcard/Download
 "${A[@]}" push "$source" "/sdcard/Download/$filename"
 "${A[@]}" shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d "file:///sdcard/Download/$filename"
 "${A[@]}" shell am force-stop com.lumen.textworld.next
 set +e
 "${A[@]}" shell am instrument -w -r -e disposable_emulator true -e fixture_filename "$filename" -e fixture_kind "$kind" -e fixture_sha256 "$sha" -e expected_title "$title" -e expected_revision "$rev" com.lumen.textworld.next.keystoretest/com.lumen.textworld.QaDocumentsUiActionInstrumentation | tee "$report"
 local code=${PIPESTATUS[0]}
 set -e
 cp "$report" "evidence/qa-provider-accessibility-$kind.txt"
 "${A[@]}" logcat -d -s TWQAActivityResult:I TWQAImportIO:I TWQAPick:I TWQADoc:I ActivityTaskManager:I AndroidRuntime:E '*:S' >"evidence/qa-provider-accessibility-$kind-log.txt"
 if [[ "$code" != 0 ]] || ! grep -q "INSTRUMENTATION_CODE: -1" "$report";then return 1;fi
 grep -q "item_actual_read_grant_verified=true" "$report" || return 1
 return 0
}
if ! actual_picker "$D/assets/qa-native.json" textworld-qa-native-accessibility.twbackup.json native '旧系统存档' 4;then SAF_RC=1;fi
if ! actual_picker "$D/assets/qa-external.json" textworld-qa-external-accessibility.json external 'V029合成导入验收' 2;then SAF_RC=1;fi
exit "$SAF_RC"

