#!/usr/bin/env bash
# No APK generation or signing: a type check against the real Android SDK.
set -euo pipefail
cd "$(dirname "$0")"
: "${ANDROID_JAR:?Set path to Android SDK android.jar}"
: "${ECJ_JAR:?Set path to Eclipse Java compiler ecj.jar}"
OUT=$(mktemp -d)
java -jar "$ECJ_JAR" -source 1.8 -target 1.8 -encoding UTF-8 -classpath "$ANDROID_JAR" -d "$OUT" ../../app/src/com/lumen/textworld/DeviceKeyStore.java DeviceKeyStoreInstrumentation.java
echo "Compiled DeviceKeyStore + synthetic instrumentation classes (not executed)."
