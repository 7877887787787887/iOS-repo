#!/bin/bash
# Build a disposable system-path Android probe; no iPad installation.
set -euo pipefail
[[ $# == 3 || ( $# == 5 && $4 == --vm-mapper ) ]] || {
    echo 'Usage: build-pvr-sphal-icd-probe.sh AOSP NDK_SYSROOT NEW_OUTPUT [--vm-mapper NATIVEWINDOW_SO]' >&2; exit 64;
}
a=$(realpath -e "$1"); sys=$(realpath -e "$2"); out=$3
[[ ! -e $out && ! -L $out ]] || { echo 'Expected new output' >&2; exit 1; }
mkdir "$out"; out=$(realpath -e "$out")
here=$(cd "$(dirname "$0")" && pwd)
cc="$a/prebuilts/clang/host/linux-x86/clang-r547379/bin/clang"
extra=()
if [[ $# == 5 ]]; then
    native=$(realpath -e "$5")
    [[ $(sha256sum "$native" | cut -d' ' -f1) == 06b0e06b48236182777673c759daea9735b873941af3c55d8b0fcdff865c74df ]] || {
        echo 'Unexpected nativewindow library' >&2; exit 1;
    }
    extra=(-DJ72T_VM_MAPPER_HOOK -I"$a/frameworks/native/libs/nativewindow/include"
           -I"$a/frameworks/native/libs/nativebase/include" -I"$a/frameworks/native/libs/arect/include" "$native")
fi
"$cc" --target=aarch64-linux-android35 --sysroot="$sys" -fPIE -pie -fuse-ld=lld \
    -Wall -Wextra -Werror -I"$a/hardware/libhardware/include" \
    -I"$a/frameworks/native/vulkan/include" -I"$a/system/core/libcutils/include" \
    -I"$a/system/core/libsystem/include" -Wl,-z,max-page-size=16384,-z,now,-z,relro \
    "$here/pvr-sphal-icd-probe.c" "${extra[@]}" -llog -ldl -o "$out/probe"
sha256sum "$out/probe"
