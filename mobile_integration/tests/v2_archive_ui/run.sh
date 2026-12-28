#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export TW_SOURCE="$(cd ../../.. && pwd)"
: "${ANDROID_JAR:?Android 35 android.jar}" "${BUILD_TOOLS:?Android build-tools 35 dir}" "${ROBO_DEPS:?JUnit/Robolectric 4.14.1 runtime jar dir}" "${ROBO_PLATFORMS:?Robolectric offline Android platforms dir}"
for path in "$ANDROID_JAR" "$BUILD_TOOLS" "$ROBO_DEPS" "$ROBO_PLATFORMS";do test -e "$path";done
job=$(mktemp -d)
trap 'rm -rf "$job"' EXIT
classes="$job/classes"
app="$TW_SOURCE/mobile_integration/app"
"$BUILD_TOOLS/aapt2" compile --dir "$app"/res -o "$job/resources.zip"
"$BUILD_TOOLS/aapt2" link -o "$job/resources.apk" -I "$ANDROID_JAR" --manifest "$app"/AndroidManifest.xml "$job/resources.zip" --min-sdk-version 29 --target-sdk-version 34
mkdir -p "$classes"/com/android/tools
cat > "$classes"/com/android/tools/test_config.properties <<EOF
android_merged_manifest=$app/AndroidManifest.xml
android_merged_resources=$app/res
android_resource_apk=$job/resources.apk
android_custom_package=com.lumen.textworld.next
EOF
# Replace only the JNI boundary in a transient test build, never production source.
python -B - "$app/src/com/lumen/textworld/PythonBridge.java" "$job/PythonBridge.java" <<'PY'
from pathlib import Path
import sys
code=Path(sys.argv[1]).read_text()
start=code.index('  init(c);args.put("root",')
end=code.index('  JSONObject r=new JSONObject(new String(output,',start)
Path(sys.argv[2]).write_text(code[:start]+'  byte[] output=PanelTransport.call(args,session);\n'+code[end:])
PY
mapfile -d '' sources < <(find "$app"/src -name '*.java' ! -name 'PythonBridge.java' -print0)
java -Djava.io.tmpdir="$job" -m jdk.compiler/com.sun.tools.javac.Main -proc:none -encoding UTF-8 -cp "$(printf '%s:' "$ROBO_DEPS"/*.jar)" -d "$classes" "${sources[@]}" PanelTransport.java ArchiveUiTest.java "$job/PythonBridge.java"
java -Xmx1600m -Duser.home="$job" -Djava.io.tmpdir="$job" -Djava.awt.headless=true -Drobolectric.offline=true -Drobolectric.dependency.dir="$ROBO_PLATFORMS" -Drobolectric.usePreinstrumentedJars=false -cp "$classes:$ROBO_DEPS/*" org.junit.runner.JUnitCore com.lumen.textworld.ArchiveUiTest
