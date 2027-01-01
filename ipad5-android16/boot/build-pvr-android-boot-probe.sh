#!/bin/bash
# Build the VM-only Android-init integration probe.
set -euo pipefail
[[ $# == 3 || ( $# == 4 && $4 == --sphal ) ]] || { echo "Usage: $0 AOSP PREPARED_MINIGBM OUTPUT_DIR [--sphal]" >&2; exit 64; }
a=$(realpath "$1"); d=$(realpath "$2")
mkdir -p "$3"; out=$(realpath "$3")
b=$(cd "$(dirname "$0")" && pwd)
opaque=--adbe-local
cd "$a"
aidl=hardware/interfaces/graphics/common/aidl/aidl_api/android.hardware.graphics.common/6
tc=prebuilts/clang/host/linux-x86/clang-r547379
cc=$tc/bin/clang
flags=(-target aarch64-linux-android36 -O2 -fPIC -ffunction-sections -fdata-sections -fstack-protector-strong -D_FORTIFY_SOURCE=2
    -DANDROID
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
prime_probe=${J72T_PRIME_PROBE:-0}
[[ $prime_probe == 0 || $prime_probe == 1 ]] || { echo 'Invalid PRIME probe setting' >&2; exit 2; }
[[ ${4:-} != --sphal || $prime_probe == 0 ]] || { echo 'Separate PRIME and SPHAL probes' >&2; exit 2; }
if [[ $prime_probe == 1 ]]; then flags+=(-DJ72T_PRIME_PROBE); fi
dumb_probe=${J72T_DUMB_PROBE:-0}
[[ $dumb_probe == 0 || $dumb_probe == 1 ]] || { echo 'Invalid dumb probe setting' >&2; exit 2; }
[[ $dumb_probe == 0 || $prime_probe == 1 ]] || { echo 'Dumb probe requires PRIME probe' >&2; exit 2; }
if [[ $dumb_probe == 1 ]]; then flags+=(-DJ72T_DUMB_PROBE); fi
if [[ ${4:-} != --sphal ]]; then flags+=(-D__ANDROID_VENDOR__ -D__ANDROID_VNDK__ -D__ANDROID_VENDOR_API__=202504); fi
if [[ $opaque == --opaque-scanout ]]; then flags+=(-DJ72_PVR_OPAQUE_SCANOUT); fi
cxx=(-std=gnu++20 -fvisibility-inlines-hidden
    -isystem system/libbase/include -Wno-invalid-offsetof
    -isystem system/memory/libion/kernel-headers -fno-exceptions -fno-rtti -nostdinc++
    -isystem "$tc/android_libc++/platform/aarch64/include/c++/v1"
    -isystem "$tc/include/c++/v1")

if [[ ${4:-} == --sphal ]]; then
    source_file=pvr-sphal-boot-probe.cpp
    graphics_lib="$d/lib/libnativewindow.so"
else
    source_file=pvr-android-boot-probe.cpp
    graphics_lib="$d/libminigbm_gralloc.so"
fi
"$cc" "${cxx[@]}" "${flags[@]}" -I"$b" -mno-outline-atomics -Wall -Werror -c "$b/$source_file" -o "$out/probe.o"
"$cc" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64 "$d/probe-crt.o" "$out/probe.o" "$graphics_lib" "$d/lib/"{libcutils,liblog,libc++,libc,libdl}.so -o "$out/probe"
if [[ ${4:-} == --sphal ]]; then
    readelf -d "$out/probe" > "$out/dependencies.txt"
    grep -Fq '[libnativewindow.so]' "$out/dependencies.txt"
    if grep -Fq '[libminigbm_gralloc.so]' "$out/dependencies.txt"; then
        echo 'SPHAL system probe must not depend directly on the vendor allocator' >&2
        exit 1
    fi
fi
