#!/bin/bash
# Build a VM-only Android app to exercise ordinary app HardwareBuffer allocation.
set -euo pipefail
umask 077
[[ $# == 2 ]] || { echo 'Usage: build-h4-app-buffer-probe.sh AOSP NEW_OUTPUT' >&2; exit 64; }
a=$(realpath -e "$1")
[[ ! -e $2 && ! -L $2 ]] || { echo 'Expected new output directory' >&2; exit 1; }
mkdir "$2"
out=$(realpath -e "$2")
here=$(cd "$(dirname "$0")" && pwd)
jdk="$a/prebuilts/jdk/jdk21/linux-x86/bin"
sdk="$a/prebuilts/sdk/36/public/android.jar"
tools="$a/prebuilts/sdk/tools/linux"
key="$a/build/make/target/product/security/testkey"
mkdir "$out/classes"
"$jdk/javac" -Xlint:-options -g:none -source 8 -target 8 -bootclasspath "$sdk:$tools/bin/core-lambda-stubs.jar" \
    -d "$out/classes" "$here/J72AppHardwareBufferProbe.java"
"$jdk/java" -cp "$a/prebuilts/r8/r8.jar" com.android.tools.r8.D8 --release --min-api 36 \
    --lib "$sdk" --output "$out" "$out/classes/org/j72t/vmhardwareprobe/J72AppHardwareBufferProbe.class"
"$tools/bin/aapt2" link -I "$sdk" --manifest "$here/J72AppHardwareBufferProbe.xml" \
    --min-sdk-version 36 --target-sdk-version 36 -o "$out/base.apk"
(cd "$out" && zip -q -X base.apk classes.dex)
"$tools/bin/zipalign" -f 4 "$out/base.apk" "$out/aligned.apk"
"$jdk/java" -jar "$tools/lib/apksigner.jar" sign --key "$key.pk8" --cert "$key.x509.pem" \
    --out "$out/J72AppHardwareBufferProbe.apk" "$out/aligned.apk"
"$jdk/java" -jar "$tools/lib/apksigner.jar" verify "$out/J72AppHardwareBufferProbe.apk"
sha256sum "$out/J72AppHardwareBufferProbe.apk"
