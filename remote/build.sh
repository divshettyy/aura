#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
: "${ANDROID_HOME:?Set ANDROID_HOME}" "${SIGN_FILE:?Set SIGN_FILE}" "${SIGN_PASSWORD:?Set SIGN_PASSWORD}"
export PATH="$ANDROID_HOME/build-tools/34.0.0:$PATH"
jarpath="$ANDROID_HOME/platforms/android-35/android.jar"
out="$(mktemp -d)"
mkdir "$out/classes"
aapt2 compile --dir android/res -o "$out/res.zip"
aapt2 link -I "$jarpath" --manifest android/AndroidManifest.xml -o "$out/base.apk" "$out/res.zip"
javac -parameters --release 8 -encoding UTF-8 -classpath "$jarpath" -d "$out/classes" android/*.java
jar cf "$out/classes.jar" -C "$out/classes" .
d8 --min-api 28 --lib "$jarpath" --output "$out" "$out/classes.jar"
(cd "$out" && zip -q base.apk classes.dex)
zipalign -f 4 "$out/base.apk" "$out/aligned.apk"
apksigner sign --ks "$SIGN_FILE" --ks-pass env:SIGN_PASSWORD --out Aura-Remote.apk "$out/aligned.apk"
apksigner verify --verbose --print-certs Aura-Remote.apk
aapt2 dump badging Aura-Remote.apk | head -15
