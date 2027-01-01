#!/bin/bash
# Build a VM-only Android app to exercise ordinary app HardwareBuffer allocation.
set -euo pipefail
umask 077
[[ $# == 2 || ( $# == 4 && $3 == --native ) ]] || {
    echo 'Usage: build-h4-app-buffer-probe.sh AOSP NEW_OUTPUT [--native TABLET321_SYSTEM_IMAGE]' >&2; exit 64;
}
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
if [[ $# == 4 ]]; then
    system=$(realpath -e "$4")
    [[ -f "$system" && ! -L $4 ]] || { echo 'Expected regular system image' >&2; exit 1; }
    [[ $(sha256sum "$system" | cut -d' ' -f1) == 7158b7019d01b9c8684a20b19664f1162bb77652cc158324b492270d4560a774 ]] || {
        echo 'Unexpected tablet321 system image' >&2; exit 1;
    }
    mkdir -p "$out/lib/arm64-v8a" "$out/native-libs"
    for lib in libnativewindow libEGL libGLESv2; do
        debugfs -R "dump /system/lib64/$lib.so $out/native-libs/$lib.so" "$system" 2>>"$out/debugfs.log"
        test -s "$out/native-libs/$lib.so"
    done
    debugfs -R "dump /system/apex/com.android.runtime.apex $out/runtime.apex" "$system" 2>>"$out/debugfs.log"
    python3 - "$out" <<'PY'
from pathlib import Path
import sys, zipfile
root = Path(sys.argv[1])
with zipfile.ZipFile(root / 'runtime.apex') as archive:
    archive.extract('apex_payload.img', root)
PY
    for lib in libc libdl; do
        debugfs -R "dump /lib64/bionic/$lib.so $out/native-libs/$lib.so" "$out/apex_payload.img" 2>>"$out/debugfs.log"
        test -s "$out/native-libs/$lib.so"
    done
    tc="$a/prebuilts/clang/host/linux-x86/clang-r547379"
    "$tc/bin/clang" -target aarch64-linux-android36 -fPIC -O2 -Wall -Wextra -Werror \
        -DANDROID -D__BIONIC_NO_PAGE_SIZE_MACRO -D_FILE_OFFSET_BITS=64 \
        -nostdlibinc -isystem "$a/bionic/libc/include" -isystem "$a/bionic/libc/kernel/uapi/asm-arm64" \
        -isystem "$a/bionic/libc/kernel/uapi" -isystem "$a/bionic/libc/kernel/android/uapi" \
        -isystem "$a/frameworks/native/libs/nativewindow/include" \
        -isystem "$a/frameworks/native/libs/nativebase/include" -isystem "$a/frameworks/native/libs/arect/include" \
        -isystem "$a/system/core/libsystem/include" -isystem "$a/system/core/libcutils/include" \
        -isystem "$a/frameworks/native/opengl/include" -isystem "$a/libnativehelper/include_jni" \
        -c "$here/J72AppAhbEglProbe.c" -o "$out/native.o"
    "$tc/bin/clang" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -shared \
        -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined \
        "$out/native.o" "$out/native-libs/"{libnativewindow,libEGL,libGLESv2,libdl,libc}.so \
        -o "$out/lib/arm64-v8a/libj72tahb.so"
    (cd "$out" && zip -q -X base.apk classes.dex && zip -q -X -0 base.apk lib/arm64-v8a/libj72tahb.so)
else
    (cd "$out" && zip -q -X base.apk classes.dex)
fi
"$tools/bin/zipalign" -f -P 16 4 "$out/base.apk" "$out/aligned.apk"
"$jdk/java" -jar "$tools/lib/apksigner.jar" sign --key "$key.pk8" --cert "$key.x509.pem" \
    --out "$out/J72AppHardwareBufferProbe.apk" "$out/aligned.apk"
"$jdk/java" -jar "$tools/lib/apksigner.jar" verify "$out/J72AppHardwareBufferProbe.apk"
"$tools/bin/zipalign" -c -P 16 4 "$out/J72AppHardwareBufferProbe.apk"
sha256sum "$out/J72AppHardwareBufferProbe.apk"
