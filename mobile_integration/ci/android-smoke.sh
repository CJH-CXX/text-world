#!/usr/bin/env bash
# CI only: clean, ephemeral test key. Never reads project release secrets or uses cloud models.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD; : "${ANDROID_HOME:?Set ANDROID_HOME}"; : "${RUNNER_TEMP:=$PWD/ci-temp}"
SDKMANAGER="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"; AVMAN="$ANDROID_HOME/cmdline-tools/latest/bin/avdmanager"
"$SDKMANAGER" 'platforms;android-35' 'build-tools;35.0.0' 'platform-tools' 'emulator' 'system-images;android-30;default;x86_64'
export BUILD_TOOLS="$ANDROID_HOME/build-tools/35.0.0" ANDROID_JAR="$ANDROID_HOME/platforms/android-35/android.jar"
export ECJ_JAR="$RUNNER_TEMP/textworld-ecj.jar"; curl --fail --location --retry 4 --retry-delay 5 --retry-max-time 120 --connect-timeout 15 --max-time 60 --proto '=https' https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.39.0/ecj-3.39.0.jar -o "$ECJ_JAR"
printf '%s  %s\n' 01f5a92ac19bb2b3bf85e295a68f2c73c264369109158b566ce9b490af982948 "$ECJ_JAR" | sha256sum -c -
export TW_QA_ONLY=1; export TW_KEYSTORE="$RUNNER_TEMP/smoke-only.p12"; TW_KS_PASS="$(openssl rand -hex 24)"; export TW_KS_PASS
trap 'unset TW_KS_PASS; test ! -f "$TW_KEYSTORE" || shred -u "$TW_KEYSTORE"' EXIT
keytool -genkeypair -alias unsigned-demo -keystore "$TW_KEYSTORE" -storetype PKCS12 -storepass:env TW_KS_PASS -keypass:env TW_KS_PASS -keyalg RSA -keysize 2048 -validity 1 -dname "CN=Ephemeral Android CI"
python scripts/fetch_runtime.py
# Optional result code diagnostics are strictly a transient QA build difference:
# the signed production source/APK is not altered. No document URI/text/key log.
if [[ "${TW_URI_CONTROL_ONLY:-0}" == 1 ]];then
 cp app/src/com/lumen/textworld/MainActivity.java "$RUNNER_TEMP/tw-mainactivity-before-qa.java"
 cp app/src/com/lumen/textworld/PythonBridge.java "$RUNNER_TEMP/tw-pythonbridge-before-qa.java"
 cp assets/mobile.py "$RUNNER_TEMP/tw-mobile-before-qa.py"

 python -B - <<'QA_RESULT_LOG'
from pathlib import Path
p=Path("app/src/com/lumen/textworld/MainActivity.java")
s=p.read_text()
needle="super.onActivityResult(request,result,data);"
assert s.count(needle)==1
s=s.replace(needle,needle+'android.util.Log.i("TWQAActivityResult","request="+request+" result="+result+" hasData="+(data!=null&&data.getData()!=null));',1)
p.write_text(s)
# QA-only reveal the actual Python exception class, errno and terminal function
# at commit, never path, prompt, file data, API key or raw traceback.
p=Path("assets/mobile.py");s=p.read_text()
needle=" except Exception as e:\n  # Do not serialize HTTP requests,"
needle=needle.replace("\\n","\n")
assert s.count(needle)==1
s=s.replace(needle, """ except Exception as e:
  import sys
  if sys.platform=='android' or os.environ.get('ANDROID_ROOT')=='/system':
   try:
    kind=json.loads(raw).get('op')
    if kind in ('backup_import','portable_confirm'):
     import traceback
     allowed={'backup_import','portable_confirm'}
     frame=traceback.extract_tb(e.__traceback__)[-1]
     errno=getattr(e,'errno',None)
     return j({'ok':False,'message':f'QA_IMPORT_DIAGNOSTIC op={kind} error={type(e).__name__} errno={errno} function={frame.name} line={frame.lineno}'})
   except Exception:pass
  # Do not serialize HTTP requests,""",1)
p.write_text(s)
p=Path("app/src/com/lumen/textworld/PythonBridge.java");s=p.read_text()
needle='if(!r.optBoolean("ok"))throw new IOException(r.optString("message","结算失败"));'
assert s.count(needle)==1
s=s.replace(needle,'if(!r.optBoolean("ok")){String m=r.optString("message","结算失败");if(m.startsWith("QA_IMPORT_DIAGNOSTIC "))android.util.Log.i("TWQAImportIO",m);throw new IOException(m);}',1)
p.write_text(s)
QA_RESULT_LOG
fi
bash build.sh
if [[ "${TW_URI_CONTROL_ONLY:-0}" == 1 ]];then
 cp "$RUNNER_TEMP/tw-mainactivity-before-qa.java" app/src/com/lumen/textworld/MainActivity.java
 cp "$RUNNER_TEMP/tw-pythonbridge-before-qa.java" app/src/com/lumen/textworld/PythonBridge.java
 cp "$RUNNER_TEMP/tw-mobile-before-qa.py" assets/mobile.py
fi
python -B scripts/verify_apk.py
python -B scripts/public_manifest.py --verify-only
python -B tests/test_release_recovery.py
# The CI-signed APK is a real Android artifact but must not pass the production channel gate.
python -B - <<'QA_RELEASE_GATE'
import sys
from pathlib import Path
sys.path.insert(0, 'scripts')
from release_identity import BASE, VERSION, VERSION_NAME
from release_recovery import verify_apk, RecoveryError
try:
    verify_apk(Path('dist') / (BASE + '_arm64.apk'), {'versionCode': VERSION, 'versionName': VERSION_NAME})
except RecoveryError as exc:
    assert str(exc) == 'Signer cannot update the production installation.', str(exc)
    print('PASS: real QA APK refused by public production certificate gate.')
else:
    raise AssertionError('A temporary QA APK passed the production gate.')
QA_RELEASE_GATE
CANDIDATE="dist/$(python -B scripts/release_identity.py).apk"
test -s "$CANDIDATE"
# Even if someone forgets the QA environment flag, the production gate must
# reject a perfectly valid test signature. Do not emit a release manifest.
if TW_QA_ONLY=0 python -B scripts/public_manifest.py --verify-only > "$RUNNER_TEMP/tw-signature-test.txt" 2>&1; then
 echo "QA signer incorrectly accepted as a production update";exit 1
fi
grep -F "Signer cannot update the production" "$RUNNER_TEMP/tw-signature-test.txt" | tail -1
test ! -e dist/public/releases-next/latest.json
python -B tests/test_runtime_upgrade_contract.py
python -B tests/test_v2_coauthor.py
python -B tests/test_v2_daily.py
DECODER="$RUNNER_TEMP/tw-decoder-qa";mkdir -p "$DECODER"
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$ANDROID_JAR:built/class" -d "$DECODER" tests/GameBackupInputTest.java
java -cp "$DECODER:built/class:$ANDROID_JAR" com.lumen.textworld.GameBackupInputTest
JSON_JAR="$RUNNER_TEMP/textworld-json-test.jar"
curl --fail --location --retry 4 --retry-delay 5 --retry-max-time 120 --connect-timeout 15 --max-time 60 --proto '=https' https://repo.maven.apache.org/maven2/org/json/json/20240303/json-20240303.jar -o "$JSON_JAR"
printf '%s  %s\n' 3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed "$JSON_JAR" | sha256sum -c -
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$JSON_JAR:built/class:$ANDROID_JAR" -d "$DECODER" tests/UpdateChannelTest.java tests/UpdateDownloadProgressTest.java
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.UpdateChannelTest
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.UpdateDownloadProgressTest
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -classpath built/class -d "$DECODER" tests/ThemePaletteTest.java
java -cp "$DECODER:built/class" com.lumen.textworld.ThemePaletteTest
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$JSON_JAR:built/class:$ANDROID_JAR" -d "$DECODER" tests/WorldDetailCardTest.java tests/CardHistoryTest.java tests/ReadingPolicyTest.java tests/RewriteReceiptTest.java tests/ImportProtocolTest.java
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.WorldDetailCardTest tests/actual_m9_cards.json
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.CardHistoryTest tests/actual_m9_cards.json
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.ReadingPolicyTest tests/actual_m9_cards.json
# New V2 Java presentation guards are independently exercised against real M9 fixtures.
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$JSON_JAR:built/class:$ANDROID_JAR" -d "$DECODER" tests/SceneMenuTest.java tests/ArchiveSectionsTest.java
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.SceneMenuTest
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.ArchiveSectionsTest tests/actual_m9_cards.json
python -B tests/test_reading_ui_contract.py
python -B tests/test_v2_device_contract.py

java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.RewriteReceiptTest
python -B tests/make_bridge_fixtures.py "$PWD/.." "$DECODER/import-fixture.json"
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.ImportProtocolTest "$DECODER/import-fixture.json"


# Actual synthetic V030 bridge fixtures; pure-Java strict receipt/UI contracts.
PYTHONPATH="assets:..:../lite_engine" python -B tests/make_v4_fixtures.py .. "$DECODER/v031-gift.json"
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$JSON_JAR:built/class:$ANDROID_JAR" -d "$DECODER" tests/GiftProtocolTest.java
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.GiftProtocolTest "$DECODER/v031-gift.json"
python -B tests/verify_v031_gift_device_assets.py "$ROOT/.."
PYTHONPATH="assets:..:../lite_engine" python -B tests/make_goal_fixtures.py .. "$DECODER/v032-goal.json"
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$JSON_JAR:built/class:$ANDROID_JAR" -d "$DECODER" tests/PracticeGoalProtocolTest.java
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.PracticeGoalProtocolTest "$DECODER/v032-goal.json"
python -B tests/test_practice_goal_ui_contract.py
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$JSON_JAR:built/class:$ANDROID_JAR" -d "$DECODER" tests/NativeIntentProtocolTest.java
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.NativeIntentProtocolTest
python -B tests/test_native_intent_ui_contract.py
# Run the bounded native stage and partial-commit tests from the exact APK runtime.
NATIVE_STAGE_GAME="$(mktemp -d "$RUNNER_TEMP/tw-native-stage-game.XXXXXX")"
unzip -q built/assets/game.zip -d "$NATIVE_STAGE_GAME"
TW_TEST_PACKAGE_ROOT="$NATIVE_STAGE_GAME" python -B tests/test_native_stage_flow.py
# The same serialized saves are then opened by the installed Android runtime.
TW_CHRONICLE_QA="$(mktemp -d "$RUNNER_TEMP/tw-v2-chronicle.XXXXXX")"
export TW_CHRONICLE_QA
TW_TEST_PACKAGE_ROOT="$NATIVE_STAGE_GAME" python -B tests/test_native_longplay.py --assets "$TW_CHRONICLE_QA" | tee evidence/v2-chronicle-longplay.txt
TW_TEST_PACKAGE_ROOT="$NATIVE_STAGE_GAME" python -B tests/test_native_recall.py --assets "$TW_CHRONICLE_QA" | tee evidence/v2-chronicle-reunion.txt
TW_TEST_PACKAGE_ROOT="$NATIVE_STAGE_GAME" python -B tests/test_native_decisions.py --assets "$TW_CHRONICLE_QA" | tee evidence/v2-chronicle-decisions.txt
TW_TEST_PACKAGE_ROOT="$NATIVE_STAGE_GAME" python -B tests/test_native_live_protocol.py --assets "$TW_CHRONICLE_QA" | tee evidence/v2-live-protocol.txt
PYTHONPATH="assets:..:../lite_engine" python -B tests/make_advisor_rule_fixtures.py .. "$DECODER/v033-advisor.json"
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$JSON_JAR:built/class:$ANDROID_JAR" -d "$DECODER" tests/AdvisorRuleProtocolTest.java
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.AdvisorRuleProtocolTest "$DECODER/v033-advisor.json"
python -B tests/test_advisor_rule_ui_contract.py
PYTHONPATH="assets:..:../lite_engine" python -B tests/make_disciple_fixtures.py .. "$DECODER/v5-disciple.json"
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$JSON_JAR:built/class:$ANDROID_JAR" -d "$DECODER" tests/DiscipleProtocolTest.java
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.DiscipleProtocolTest "$DECODER/v5-disciple.json"
python -B tests/test_disciple_ui_contract.py
PYTHONPATH="assets:..:../lite_engine" python -B tests/make_org_fixtures.py .. "$DECODER/v034-org.json"
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$JSON_JAR:built/class:$ANDROID_JAR" -d "$DECODER" tests/OrganizationMigrationProtocolTest.java
java -cp "$DECODER:$JSON_JAR:built/class:$ANDROID_JAR" com.lumen.textworld.OrganizationMigrationProtocolTest "$DECODER/v034-org.json"
python -B tests/test_org_ui_contract.py




PYTHONPATH="assets:..:../lite_engine" python -B tests/v030_reader_review/make_runtime_receipts.py .. "$DECODER/v030-read.json"
mkdir -p "$DECODER/reader-contract"
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$JSON_JAR" -d "$DECODER/reader-contract" tests/v030_reader_review/stub/MainActivity.java app/src/com/lumen/textworld/RewriteTarget.java app/src/com/lumen/textworld/WritingProfile.java app/src/com/lumen/textworld/RewriteReceipt.java tests/v030_reader_review/ReaderContractsTest.java
java -cp "$DECODER/reader-contract:$JSON_JAR" com.lumen.textworld.ReaderContractsTest "$DECODER/v030-read.json"
python -B tests/v030_reader_review/test_ui_scope.py

# Required actual historical upgrade: fetch the exact published V027
# source by immutable commit and SHA, compile it with this runner's same
# temporary QA sign key and pinned SDK/runtime (never a production key).
OLD_BUILD="$RUNNER_TEMP/tw-v027-actual-upgrade"
mkdir -p "$OLD_BUILD"
curl --fail --location --proto '=https' 'https://raw.githubusercontent.com/CJH-CXX/text-world/8d53ec58447e88c6cf3618ec31bca3b333304637/releases-next/TextWorld_M9_0.2.7_src.zip' -o "$OLD_BUILD/verified-old.zip"
printf '%s  %s\n' d6770b62a69338efb6313f56b1d2e1140dcd8d9b51c9957375ea5a45271bee9e "$OLD_BUILD/verified-old.zip" | sha256sum -c -
unzip -q "$OLD_BUILD/verified-old.zip" -d "$OLD_BUILD/source"
ln -s "$ROOT/cache" "$OLD_BUILD/source/mobile_integration/cache"
(cd "$OLD_BUILD/source/mobile_integration" && bash build.sh)
OLD_APK="$OLD_BUILD/source/mobile_integration/dist/TextWorld_M9_0.2.7.apk"
"$BUILD_TOOLS/aapt2" dump badging "$OLD_APK"|grep 'versionCode=.10.'

# Build the most recent public version independently, with the same temporary
# QA key. Keep the V027 check above: V034 exercises a different runtime layout.
STABLE_BUILD="$RUNNER_TEMP/tw-v034-actual-upgrade"
mkdir -p "$STABLE_BUILD"
curl --fail --location --proto '=https' --retry 3 --connect-timeout 15 --max-time 120 \
 'https://raw.githubusercontent.com/CJH-CXX/text-world/00bb6c9b1a873c02ac9d7097a483da16b47a47d1/releases-next/TextWorld_M9_0.3.4_src.zip' \
 -o "$STABLE_BUILD/stable.zip"
printf '%s  %s\n' 4febb7a0f759915bb025166e3493eb8cbe6998ebf4aece48938d5d2a2d483b18 "$STABLE_BUILD/stable.zip" | sha256sum -c -
unzip -q "$STABLE_BUILD/stable.zip" -d "$STABLE_BUILD/source"
ln -s "$ROOT/cache" "$STABLE_BUILD/source/mobile_integration/cache"
(cd "$STABLE_BUILD/source/mobile_integration" && bash build.sh)
STABLE_APK="$STABLE_BUILD/source/mobile_integration/dist/TextWorld_M9_0.3.4.apk"
"$BUILD_TOOLS/aapt2" dump badging "$STABLE_APK" | grep "name='com.lumen.textworld.next' versionCode='17' versionName='0.3.4-m9'"
python -B tests/v2_upgrade_replay.py "$STABLE_APK" "$CANDIDATE" | tee evidence/runtime-upgrade-replay.txt

if ! test -r /dev/kvm || ! test -w /dev/kvm;then sudo setfacl -m "u:$(id -un):rw" /dev/kvm;fi
test -r /dev/kvm && test -w /dev/kvm || { echo 'KVM unavailable: not a passing test';exit 1; }
export ANDROID_AVD_HOME="$RUNNER_TEMP/tw-avd"; mkdir -p "$ANDROID_AVD_HOME"
printf 'no\n'|"$AVMAN" create avd --force --name tw-smoke --package 'system-images;android-30;default;x86_64'
printf '\nhw.lcd.width=480\nhw.lcd.height=800\nhw.lcd.density=160\nhw.keyboard=yes\n' >>"$ANDROID_AVD_HOME/tw-smoke.avd/config.ini"
export ADB="$ANDROID_HOME/platform-tools/adb" ANDROID_SERIAL=emulator-5554 ANDROID_ADB_SERVER_PORT=5037
"$ADB" start-server
"$ANDROID_HOME/emulator/emulator" -avd tw-smoke -no-snapshot -no-window -no-audio -no-boot-anim -accel on -gpu swiftshader_indirect -cores 2 -memory 2048 > "$RUNNER_TEMP/tw-emulator.log" 2>&1 &
E=$!; trap 'kill "$E" 2>/dev/null||true; unset TW_KS_PASS; test ! -f "$TW_KEYSTORE" || shred -u "$TW_KEYSTORE"' EXIT
timeout 180 "$ADB" -s "$ANDROID_SERIAL" wait-for-device
for i in {1..120};do [[ $("$ADB" shell getprop sys.boot_completed |tr -d '\r') == 1 ]]&&break;sleep 2;done
"$ADB" shell getprop sys.boot_completed|grep 1
# Only this newly created, initially empty test AVD may be recycled. Never
# clear, uninstall or downgrade between the before/after halves of an upgrade.
require_emulator(){
 [[ "$TW_QA_ONLY" == 1 && "$ANDROID_SERIAL" == emulator-5554 &&
    "$("$ADB" shell getprop ro.kernel.qemu | tr -d '\r')" == 1 &&
    "$("$ADB" emu avd name | sed -n '1p' | tr -d '\r')" == tw-smoke ]] ||
    { echo 'Expected the isolated tw-smoke AVD';return 1; }
}
require_emulator
installed=$("$ADB" shell pm list packages | tr -d '\r')
grep -Fxq 'package:android' <<<"$installed"
if grep -Fxq 'package:com.lumen.textworld.next' <<<"$installed";then
 echo 'Refuse existing installation';exit 1
fi
bash tests/keystore/runtime_upgrade_device.sh "$OLD_APK" "$CANDIDATE" 10
# Recycle the two synthetic packages only after finishing the V027 test.
require_emulator
"$ADB" uninstall com.lumen.textworld.next.runtimeupgradetest | tr -d '\r' | grep -x Success
"$ADB" uninstall com.lumen.textworld.next | tr -d '\r' | grep -x Success
bash tests/keystore/runtime_upgrade_device.sh "$STABLE_APK" "$CANDIDATE" 17
require_emulator
# Separate fresh QA install for remaining independent core/URI groups.
"$ADB" shell am force-stop com.lumen.textworld.next
"$ADB" shell pm clear com.lumen.textworld.next | grep -q Success
"$ADB" install -r "$CANDIDATE"
# These are independent real-device groups. Run both even when a UI locator
# or an instrumentation assertion fails; preserve failure status, never mask it.
QA_RESULT=0
if ! bash tests/keystore/ci_device.sh;then echo 'Android instrumentation group FAILED';QA_RESULT=1;fi
# V031 separately signed test-only APK with genuine production JNI + visible
# author settings, gift escrow, cancel, independently settled response and return.
if ! V031_ROOT="$ROOT/.." TW_GIFT_QA_REPORT="$ROOT/evidence/v031-gift-device.txt" bash tests/keystore/run_v031_gift_device.sh;then
 echo 'V031 true device gift/configuration group FAILED';QA_RESULT=1
fi

if [[ "${TW_URI_CONTROL_ONLY:-0}" == 1 ]];then exit "$QA_RESULT";fi
# Creation instrumentation deliberately creates a real synthetic save.
# Reset only the disposable QA install between independent acceptance groups.
reset_qa(){
 [[ "${TW_QA_ONLY:-0}" == 1 && "$ANDROID_SERIAL" == emulator-* && "$("$ADB" shell getprop ro.kernel.qemu|tr -d '\r')" == 1 ]] || { echo 'Refuse data reset outside disposable QA emulator';return 1; }
 "$ADB" shell am force-stop com.lumen.textworld.next
 "$ADB" shell pm clear com.lumen.textworld.next | grep -q Success
 "$ADB" shell input keyevent 82
 "$ADB" shell am start -W -n com.lumen.textworld.next/com.lumen.textworld.MainActivity
}
if [[ "${TW_SAF_ONLY:-0}" != 1 ]];then
if reset_qa;then
 if ! python -B tests/v028_device_flow.py;then echo 'Android reader UI group FAILED';QA_RESULT=1;fi
else QA_RESULT=1;fi
if reset_qa;then
 if ! python -B tests/v027_shelf_device_flow.py;then echo 'Synthetic permanent-delete device group FAILED';QA_RESULT=1;fi
else QA_RESULT=1;fi
else echo "Focused SAF verification: other actual device groups already ran separately";fi
if reset_qa;then
 if ! python -B tests/v029_native_transfer_device_flow.py;then echo 'Android actual native SAF transfer group FAILED';QA_RESULT=1;fi
else QA_RESULT=1;fi
if reset_qa;then
 if ! python -B tests/v029_portable_device_flow.py;then echo 'Android external portable/domain device group FAILED';QA_RESULT=1;fi
else QA_RESULT=1;fi
# Mandatory ci_device verifies actual companion and both exact Downloads file
# grants plus SEND/VIEW; obsolete duplicate root-only probes are not acceptance.
echo 'Real grant/Downloads/Send and View controls executed in mandatory instrumentation group.'
exit "$QA_RESULT"
