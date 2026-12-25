#!/usr/bin/env bash
# Cross-link the board service using the retained Android 16 ARM64 headers and libraries.
# Run from the AOSP root after building the vendor power AIDL dependency graph.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$here/j72t-ui-product/android-stage/power/service.cpp
lights=false
if [[ ${1:-} == --lights ]]; then
    lights=true
    src=$here/j72t-ui-product/android-hal/lights/service.cpp
    shift
fi
if [[ ${1:-} == --test ]]; then
    src=$here/test-j72t-power-service.cpp
    if $lights; then src=$here/test-j72t-lights-service.cpp; fi
    shift
fi
[[ $# == 1 ]] || { echo "usage: $0 [--lights] [--test] output" >&2; exit 2; }
out=$(realpath -m "$1")
test ! -e "$out"
bin=prebuilts/clang/host/linux-x86/clang-r547379
vendor=android_vendor_arm64_armv8-a
obj=${OUT_DIR:-out-j72t}/soong/.intermediates
binder=frameworks/native/libs/binder/ndk
iface=$obj/hardware/interfaces
so=$iface/power/aidl/default/android.hardware.power-service.example/$vendor/unstripped/android.hardware.power-service.example
test -s "$so.rsp"
# Reuse only library inputs. No AOSP example objects are linked.
mapfile -t deps < <(tr ' ' '\n' < "$so.rsp" | grep -E '\.(so|a)$')
for lib in android.hardware.power-V6-ndk.so libbinder_ndk.so libc++.so; do
    printf '%s\n' "${deps[@]##*/}" | grep -Fx "$lib" >/dev/null
done
if $lights; then
    deps=("$iface/light/aidl/android.hardware.light-V2-ndk/${vendor}_shared/android.hardware.light-V2-ndk.so"
          "${deps[@]}")
fi
"$bin/bin/clang++" -target aarch64-linux-android36 -std=gnu++20 -O2 -fPIE -pie -fno-exceptions -fno-rtti -fstack-protector-strong -nostdlibinc -nostdlib -nostdinc++ -fuse-ld=lld -D__BIONIC_NO_PAGE_SIZE_MACRO -D__ANDROID_VENDOR__ -D__ANDROID_VNDK__ -Wall -Wextra -Werror \
-isystem "$bin/android_libc++/platform/aarch64/include/c++/v1" -isystem "$bin/include/c++/v1" \
-isystem bionic/libc/include -isystem bionic/libc/kernel/uapi/asm-arm64 -isystem bionic/libc/kernel/uapi -isystem bionic/libc/kernel/android/scsi -isystem bionic/libc/kernel/android/uapi \
-isystem "$binder/include_ndk" -isystem "$binder/include_cpp" -isystem "$binder/include_platform" \
-isystem "$iface/light/aidl/android.hardware.light-V2-ndk-source/gen/include" \
-isystem "$iface/power/aidl/android.hardware.power-V6-ndk-source/gen/include" -isystem "$iface/common/aidl/android.hardware.common-V2-ndk-source/gen/include" -isystem "$iface/common/fmq/aidl/android.hardware.common.fmq-V1-ndk-source/gen/include" \
-Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64,--as-needed \
"$obj/bionic/libc/crtbegin_dynamic/$vendor/crtbegin_dynamic.o" "$src" "${deps[@]}" "$obj/bionic/libc/crtend_android/$vendor/crtend_android.o" -o "$out"
"$bin/bin/llvm-strip" --strip-unneeded "$out"
readelf -dW "$out"|grep NEEDED
sha256sum "$out"
