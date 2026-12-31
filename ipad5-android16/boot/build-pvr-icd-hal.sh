#!/usr/bin/env bash
# Experimental bridge build only. This does not install or enable a HAL.
set -euo pipefail
umask 077
[[ $# == 4 ]] || { echo 'Expected AOSP NDK_SYSROOT ICD_DIRECTORY NEW_OUTPUT' >&2; exit 2; }
a=$(realpath -e "$1")
sys=$(realpath -e "$2")
icd=$(realpath -e "$3")
out=$(realpath -m "$4")
here=$(dirname "$(realpath -e "$0")")
[[ ! -e $out && ! -L $out && -f $icd/libvulkan_powervr_mesa.so ]]
mkdir "$out"
cc="$a/prebuilts/clang/host/linux-x86/clang-r547379/bin/clang"
flags=(--target=aarch64-linux-android35 --sysroot="$sys" -Wall -Wextra -Werror
       -I"$a/hardware/libhardware/include" -I"$a/frameworks/native/vulkan/include"
       -I"$a/system/core/libcutils/include" -I"$a/system/core/libsystem/include")
"$cc" "${flags[@]}" -fPIC -c "$here/pvr-icd-hal.c" -o "$out/bridge.o"
"$cc" --target=aarch64-linux-android35 --sysroot="$sys" -fuse-ld=lld -shared \
    -Wl,-z,max-page-size=16384,-z,relro,-z,now,-soname,vulkan.j72s.so,--no-undefined \
    -L"$icd" -Wl,--allow-shlib-undefined "$out/bridge.o" -lvulkan_powervr_mesa -o "$out/vulkan.j72s.so"
"$cc" "${flags[@]}" -fPIE -pie -fuse-ld=lld -Wl,-z,max-page-size=16384 \
    "$here/pvr-hal-smoke.c" -ldl -o "$out/pvr-hal-smoke"
readelf -h "$out/vulkan.j72s.so" | grep -q 'AArch64'
readelf -Ws "$out/vulkan.j72s.so" | grep -Eq '248 OBJECT +GLOBAL +DEFAULT +[0-9]+ HMI$'
readelf -lW "$out/vulkan.j72s.so" | awk '$1=="LOAD" {n++; if ($NF!="0x4000") exit 1} END {if (!n) exit 1}'
sha256sum "$out/vulkan.j72s.so" "$out/pvr-hal-smoke"
