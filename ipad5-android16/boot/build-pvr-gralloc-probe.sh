#!/bin/bash
# Build an isolated Android guest probe. These prepared trees are build inputs,
# not device software to install. The probe is never linked into the driver.
set -euo pipefail
[[ $# == 4 || ( $# == 5 && $5 == --mapper5 ) || ( $# == 6 && $5 == --mapper5 && $6 == --provider ) || ( $# == 7 && $5 == --mapper5 && $6 == --provider && ( $7 == --no-service || $7 == --cache-stress || $7 == --cache-loss || $7 == --real-restart || $7 == --hung-allocator ) ) ]] || { echo "Usage: $0 AOSP PREPARED_MINIGBM MESA_PRIVATE_ROOT OUTPUT_DIR [--mapper5 [--provider [--no-service|--cache-stress|--cache-loss|--real-restart|--hung-allocator]]]" >&2; exit 64; }
a=$(realpath "$1")
d=$(realpath "$2")
p=$(realpath "$3")
mkdir -p "$4"
out=$(realpath "$4")
b=$(cd "$(dirname "$0")" && pwd)
cp "$b/adbe-buffers.cpp" "$out/probe.cpp"
patch -s "$out/probe.cpp" < "$b/pvr-gralloc-metadata-probe.patch"
mapper_flags=()
if [[ ${5:-} == --mapper5 ]]; then
    patch -s "$out/probe.cpp" < "$b/pvr-mapper5-metadata-probe.patch"
    if [[ ${6:-} == --provider ]]; then
        patch -s "$out/probe.cpp" < "$b/pvr-provider-probe.patch"
        case "${7:-}" in
            --no-service) patch -s "$out/probe.cpp" < "$b/pvr-declared-unavailable-probe.patch" ;;
            --cache-stress) patch -s "$out/probe.cpp" < "$b/pvr-cache-stress-probe.patch" ;;
            --cache-loss) patch -s "$out/probe.cpp" < "$b/pvr-cache-loss-probe.patch" ;;
            --real-restart) patch -s "$out/probe.cpp" < "$b/pvr-real-restart-probe.patch" ;;
            --hung-allocator) patch -s "$out/probe.cpp" < "$b/pvr-hung-allocator-probe.patch" ;;
        esac
    fi
    mapper_flags=(-Ihardware/interfaces/graphics/mapper/stable-c/include)
fi
opaque=--adbe-local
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

"$cc" "${cxx[@]}" "${flags[@]}" "${mapper_flags[@]}" -I"$p/mesa-ahb-prototype/src" -I"$p/mesa-ahb-prototype/include" -I"$p/mesa-ahb-build/src" -I"$b" -mno-outline-atomics -Wall -Werror -c "$out/probe.cpp" -o "$out/probe.o"
"$cc" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64,--gc-sections  "$d/probe-crt.o" "$out/probe.o" "$d/libminigbm_gralloc.so"  -Wl,--start-group "$p/mesa-ahb-build/src/util/u_gralloc/lib_mesa_u_gralloc.a" "$p/mesa-ahb-build/src/util/libmesa_util.a" -Wl,--end-group  "$p/mesa-ahb-build/src/android_stub/libhardware.so" "$d/lib/"{libcutils,liblog,libc++,libc,libm,libdl}.so  "$tc/lib/clang/20/lib/linux/libclang_rt.builtins-aarch64-android.a" -o "$out/probe"
