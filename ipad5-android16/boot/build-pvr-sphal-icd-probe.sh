#!/bin/bash
# Build a disposable system-path Android probe; no iPad installation.
set -euo pipefail
[[ $# == 3 ]] || { echo 'Usage: build-pvr-sphal-icd-probe.sh AOSP NDK_SYSROOT NEW_OUTPUT' >&2; exit 64; }
a=$(realpath -e "$1"); sys=$(realpath -e "$2"); out=$3
[[ ! -e $out && ! -L $out ]] || { echo 'Expected new output' >&2; exit 1; }
mkdir "$out"; out=$(realpath -e "$out")
here=$(cd "$(dirname "$0")" && pwd)
cc="$a/prebuilts/clang/host/linux-x86/clang-r547379/bin/clang"
"$cc" --target=aarch64-linux-android35 --sysroot="$sys" -fPIE -pie -fuse-ld=lld \
    -Wall -Wextra -Werror -I"$a/hardware/libhardware/include" \
    -I"$a/frameworks/native/vulkan/include" -I"$a/system/core/libcutils/include" \
    -I"$a/system/core/libsystem/include" -Wl,-z,max-page-size=16384,-z,now,-z,relro \
    "$here/pvr-sphal-icd-probe.c" -llog -ldl -o "$out/probe"
sha256sum "$out/probe"
