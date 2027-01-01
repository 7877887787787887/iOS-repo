#!/bin/bash
# Experimental Android 16 mapper discovery provider. Inputs are read-only.
set -euo pipefail
[[ $# == 4 || $# == 5 ]] || { echo "Usage: $0 AOSP PREPARED_MINIGBM SYSTEM_IMG OUTPUT_DIR [OPTION]" >&2; exit 64; }
extra=()
case "${5:-}" in
    ''|--test-allocator|--test-property) ;;
    --cold-start) extra=(-DJ72_M5_COLD_START) ;;
    --vm-cold) extra=(-DJ72_M5_COLD_START -DJ72_M5_TIMING) ;;
    --vm-cold-control) extra=(-DJ72_M5_TIMING -DJ72_M5_DELAY) ;;
    --vm-cold-delay) extra=(-DJ72_M5_COLD_START -DJ72_M5_TIMING -DJ72_M5_DELAY) ;;
    --vm-warm-control) extra=(-DJ72_M5_COLD_START -DJ72_M5_TIMING -DJ72_M5_TRACE -DJ72_M5_WARM_DELAY_US=75000) ;;
    --warm-grace) extra=(-DJ72_M5_COLD_START -DJ72_M5_GRACE) ;;
    --vm-warm|--vm-warm-delay|--vm-warm-stall)
        extra=(-DJ72_M5_COLD_START -DJ72_M5_GRACE -DJ72_M5_TIMING -DJ72_M5_TRACE)
        if [[ $5 == --vm-warm-delay ]]; then extra+=(-DJ72_M5_WARM_DELAY_US=75000); fi
        if [[ $5 == --vm-warm-stall ]]; then extra+=(-DJ72_M5_WARM_DELAY_US=225000); fi ;;
    *) echo "Unknown mapper build option" >&2; exit 64 ;;
esac
a=$(realpath "$1"); d=$(realpath "$2"); system_img=$(realpath "$3")
mkdir -p "$4"; out=$(realpath "$4")
b=$(cd "$(dirname "$0")" && pwd)
expected=7158b7019d01b9c8684a20b19664f1162bb77652cc158324b492270d4560a774
[[ $(sha256sum "$system_img" | cut -d' ' -f1) == "$expected" ]] || { echo "Unexpected system image" >&2; exit 1; }
mkdir -p "$out/gen" "$out/lib"
debugfs -R "dump /system/lib64/android.hardware.graphics.allocator-V2-ndk.so $out/lib/android.hardware.graphics.allocator-V2-ndk.so" "$system_img" 2>/dev/null
cd "$a"
allocator=hardware/interfaces/graphics/allocator/aidl/aidl_api/android.hardware.graphics.allocator/2
common=hardware/interfaces/graphics/common/aidl/aidl_api/android.hardware.graphics.common/6
native=hardware/interfaces/common/aidl/aidl_api/android.hardware.common/2
aidl=prebuilts/build-tools/linux-x86/bin/aidl
"$aidl" --lang=ndk --structured --stability vintf --version=2 -I"$allocator" -I"$common" -I"$native" -h "$out/gen" -o "$out/gen" "$allocator"/android/hardware/graphics/allocator/{IAllocator,AllocationResult,BufferDescriptorInfo}.aidl
"$aidl" --lang=ndk --structured --stability vintf --version=6 -I"$common" -h "$out/gen" -o "$out/gen" "$common"/android/hardware/graphics/common/{BufferUsage,ExtendableType,PixelFormat}.aidl
"$aidl" --lang=ndk --structured --stability vintf --version=2 -I"$native" -h "$out/gen" -o "$out/gen" "$native"/android/hardware/common/NativeHandle.aidl
opaque=--adbe-local
source_file=pvr-mapper5-declared.cpp
soname=libj72t_mapper5.so
if [[ ${5:-} == --test-allocator ]]; then
    source_file=pvr-test-allocator.cpp
    soname=libj72t_test_allocator.so
elif [[ ${5:-} == --test-property ]]; then
    source_file=pvr-test-property.cpp
    soname=libj72t_test_property.so
fi
cd "$a"
aidl=hardware/interfaces/graphics/common/aidl/aidl_api/android.hardware.graphics.common/6
tc=prebuilts/clang/host/linux-x86/clang-r547379
cc=$tc/bin/clang
flags=(-target aarch64-linux-android36 -O2 -fPIC -ffunction-sections -fdata-sections -fstack-protector-strong -D_FORTIFY_SOURCE=2
    -DANDROID -D__ANDROID_VENDOR__ -D__ANDROID_VNDK__ -D__ANDROID_VENDOR_API__=202504
    -D__BIONIC_NO_PAGE_SIZE_MACRO -DANDROID_API_LEVEL=36 -D_FILE_OFFSET_BITS=64 -D_GNU_SOURCE=1 -DNDEBUG -DHAS_DMABUF_SYSTEM_HEAP -nostdlibinc
    -I"$d/gen" -I"$d/src" -Iexternal/libdrm/include/drm
    -isystem external/libdrm
    -isystem system/core/libcutils/include
    -isystem system/core/libsystem/include
    -isystem system/core/libutils/include
    -isystem system/logging/liblog/include
    -isystem system/core/libsync/include
    -isystem system/memory/libdmabufheap/include
    -isystem hardware/libhardware/include
    -isystem frameworks/native/libs/nativewindow/include
    -isystem frameworks/native/libs/nativebase/include
    -isystem frameworks/native/libs/arect/include
    -isystem frameworks/native/libs/binder/ndk/include_ndk
    -isystem frameworks/native/libs/binder/ndk/include_cpp
    -isystem frameworks/native/libs/binder/ndk/include_platform
    -isystem bionic/libc/include
    -isystem bionic/libc/kernel/uapi/asm-arm64
    -isystem bionic/libc/kernel/uapi
    -isystem bionic/libc/kernel/android/scsi
    -isystem bionic/libc/kernel/android/uapi)
if [[ $opaque == --opaque-scanout ]]; then flags+=(-DJ72_PVR_OPAQUE_SCANOUT); fi
cxx=(-std=gnu++20 -fvisibility-inlines-hidden
    -isystem system/libbase/include -Wno-invalid-offsetof
    -isystem system/memory/libion/kernel-headers -fno-exceptions -fno-rtti -nostdinc++
    -isystem "$tc/android_libc++/platform/aarch64/include/c++/v1"
    -isystem "$tc/include/c++/v1")

"$cc" "${cxx[@]}" "${flags[@]}" "${extra[@]}" -I"$out/gen" -Ihardware/interfaces/graphics/mapper/stable-c/include -I"$b" -Wall -Werror -c "$b/$source_file" -o "$out/provider.o"
deps=("$out/lib/android.hardware.graphics.allocator-V2-ndk.so" "$d/lib/libbinder_ndk.so")
if [[ ${5:-} == --vm-cold* || ${5:-} == --vm-warm* ]]; then
    echo "VM-only timing provider. Keep this out of physical images." >&2
    deps+=("$d/lib/liblog.so")
fi
if [[ ${5:-} == --test-property ]]; then deps=(); fi
"$cc" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -shared -Wl,-soname,"$soname",-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--gc-sections "$d/begin.o" "$out/provider.o" "${deps[@]}" "$d/lib/"{libc++,libc,libdl}.so "$tc/lib/clang/20/lib/linux/libclang_rt.builtins-aarch64-android.a" "$d/end.o" -o "$out/$soname"
