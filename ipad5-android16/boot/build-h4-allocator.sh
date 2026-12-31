#!/usr/bin/env bash
# Sourced only by the pinned --adbe-formats branch of build-pvr-vendor.sh.
set -euo pipefail
cd "$a"
ad=$d
g=$d/gen
src=$d/src
export PATH="$PWD/prebuilts/build-tools/linux-x86/bin:$PATH"
dump "$pair/vendor.img" /bin/hw/android.hardware.graphics.allocator-service.minigbm "$d/orig"
echo "61469b590e25199d26125632cdb1152dcbadd759512062ca5299b5943e28cd3e  $d/orig" | sha256sum -c
for lib in android.hardware.graphics.allocator-V2-ndk android.hardware.graphics.mapper@4.0 libbase libhidlbase libminigbm_gralloc4_utils; do
    dump "$pair/vendor.img" "/lib64/$lib.so" "$d/$lib.so"
done
dump "$pair/system.img" /system/lib64/libbinder_ndk.so "$d/libbinder_ndk.so"
(cd "$src"; git apply --no-index "$b/h4-allocator-formats.patch")
for i in android.hidl.manager@1.0 android.hidl.base@1.0 android.hardware.graphics.common@1.0 android.hardware.graphics.common@1.1 android.hardware.graphics.common@1.2 android.hardware.graphics.mapper@4.0;do
 hidl-gen -o "$g" -Lc++-headers -randroid.hardware:hardware/interfaces -randroid.hidl:system/libhidl/transport "$i"
done
common=hardware/interfaces/common/aidl/aidl_api/android.hardware.common/2
gfx=hardware/interfaces/graphics/common/aidl/aidl_api/android.hardware.graphics.common/6
alloc=hardware/interfaces/graphics/allocator/aidl/aidl_api/android.hardware.graphics.allocator/2
for file in "$common"/android/hardware/common/NativeHandle.aidl "$gfx"/android/hardware/graphics/common/{BlendMode,ChromaSiting,Compression,Cta861_3,Interlaced,Rect,Smpte2086,StandardMetadataType,XyColor,BufferUsage,Dataspace,ExtendableType,PixelFormat,PlaneLayout,PlaneLayoutComponent,PlaneLayoutComponentType}.aidl "$alloc"/android/hardware/graphics/allocator/*.aidl;do
 version=2
 if [[ $file == "$gfx/"* ]];then version=6;fi
 aidl --lang=ndk --structured --stability vintf --version="$version" -I"$common" -I"$gfx" -I"$alloc" -h "$g" -o "$g" "$file"
done
extra=("-ffile-prefix-map=$src=external/minigbm" -mno-outline-atomics -fPIE -I"$src"
    -isystem hardware/interfaces/common/support/include
    -isystem system/libhidl/base/include
    -isystem system/libhidl/transport/include
    -isystem frameworks/native/libs/gralloc/types/include
    -isystem frameworks/native/libs/binder/include
    -isystem frameworks/native/libs/binder/include_rpc_unstable
    -isystem system/core/libutils/binder/include
    -isystem frameworks/native/libs/binder/ndk/include_platform
    -isystem system/libfmq/base
    -isystem system/libfmq/include)
for f in "$src"/cros_gralloc/aidl/{Allocator,Main}.cpp hardware/interfaces/common/support/NativeHandle.cpp; do
 "$cc" "${cxx[@]}" "${flags[@]}" "${extra[@]}" -c "$f" -o "$d/$(basename "$f" .cpp).o"
done
cc=$tc/bin/clang
"$cc" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie \
    -Wl,-z,max-page-size=16384,-z,now,-z,relro,-z,separate-code,--gc-sections,--build-id=sha1,--no-undefined,--dynamic-linker=/system/bin/linker64 \
    "$ad/probe-crt.o" "$d"/{Allocator,Main,NativeHandle}.o \
    "$tc/lib/clang/20/lib/linux/libclang_rt.builtins-aarch64-android.a" -Wl,--exclude-libs,ALL \
    "$ad"/lib/{libcutils,libdmabufheap,libdrm,libnativewindow,libsync}.so \
    "$d"/{android.hardware.graphics.allocator-V2-ndk,android.hardware.graphics.mapper@4.0,libbase,libbinder_ndk}.so \
    "$ad/lib/libgralloctypes.so" "$d/libhidlbase.so" "$ad/lib/liblog.so" "$ad/libminigbm_gralloc.so" \
    "$d/libminigbm_gralloc4_utils.so" "$ad"/lib/{libc++,libc,libm,libdl}.so "$ad/end.o" -o "$d/allocator"
"$tc/bin/llvm-strip" --strip-all "$d/allocator"
cd "$d"
for f in orig allocator; do
    readelf -dW "$f" | awk '/NEEDED/{print $NF}' >"$f.needed"
    readelf --dyn-syms -W "$f" | awk '$7=="UND" && $8 {print $8}' | sort -u >"$f.imports"
done
cmp orig.needed allocator.needed
# Optional format probes call the same converter as the Gralloc4 utility.
comm -13 orig.imports allocator.imports >added
echo _Z27cros_gralloc_convert_formati | cmp - added
readelf --dyn-syms -W libminigbm_gralloc.so | awk '$7!="UND"{print $8}' >gbm.exports
grep -Fxq _Z27cros_gralloc_convert_formati gbm.exports
readelf -Wl allocator | awk '$1=="LOAD" {n++;if ($NF!="0x4000") exit 1} END{if(n<3) exit 1}'
sha256sum allocator | tee -a SHA256SUMS
