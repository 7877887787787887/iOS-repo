#!/usr/bin/env bash
# Build a private ARM64 HWC3 candidate using the H4 allocator build's headers and CRT.
set -euo pipefail
umask 077
export LC_ALL=C
launch_rows=0
if [[ $# == 5 && $5 == --launch-rows ]]; then
    launch_rows=1
    set -- "$1" "$2" "$3" "$4" --scroll-tiles
fi
scroll_tiles=0
if [[ $# == 5 && $5 == --scroll-tiles ]]; then
    scroll_tiles=1
    set -- "$1" "$2" "$3" "$4" --still-rows
fi
still_rows=0
if [[ $# == 5 && $5 == --still-rows ]]; then
    still_rows=1
    set -- "$1" "$2" "$3" "$4" --copy-release
fi
copy_release=0
if [[ $# == 5 && $5 == --copy-release ]]; then
    copy_release=1
    set -- "$1" "$2" "$3" "$4" --bar-blend
fi
bar_blend=0
if [[ $# == 5 && $5 == --bar-blend ]]; then
    bar_blend=1
    set -- "$1" "$2" "$3" "$4" --restore
fi
restore=0
if [[ $# == 5 && $5 == --restore ]]; then
    restore=1
    set -- "$1" "$2" "$3" "$4" --opaque
fi
flat_fade=0
if [[ $# == 5 && $5 == --flat-fade ]]; then
    flat_fade=1
    set -- "$1" "$2" "$3" "$4" --opaque
fi
parallel_fade=0
if [[ $# == 5 && $5 == --parallel-fade ]]; then
    parallel_fade=1
    set -- "$1" "$2" "$3" "$4" --opaque
fi
opaque=0
if [[ $# == 5 && $5 == --opaque ]]; then
    opaque=1
    set -- "$1" "$2" "$3" "$4" --rows
fi
rows=0
if [[ $# == 5 && $5 == --rows ]]; then
    rows=1
    set -- "$1" "$2" "$3" "$4" --lift
fi
tiles=0
if [[ $# == 5 && $5 == --tiles ]]; then
    tiles=1
    set -- "$1" "$2" "$3" "$4" --lift
fi
lift=0
if [[ $# == 5 && $5 == --lift ]]; then
    lift=1
    set -- "$1" "$2" "$3" "$4" --shade
fi
shade=0
if [[ $# == 5 && $5 == --shade ]]; then
    shade=1
    set -- "$1" "$2" "$3" "$4" --bands
fi
bands=0
if [[ $# == 5 && $5 == --bands ]]; then
    bands=1
    set -- "$1" "$2" "$3" "$4" --solid
fi
solid=0
if [[ $# == 5 && $5 == --solid ]]; then
    solid=1
    set -- "$1" "$2" "$3" "$4" --scale
fi
scale=0
if [[ $# == 5 && $5 == --scale ]]; then
    scale=1
    set -- "$1" "$2" "$3" "$4" --launch
fi
launch=0
if [[ $# == 5 && $5 == --launch ]]; then
    launch=1
    set -- "$1" "$2" "$3" "$4" --revalidate
fi
scanlines=0
if [[ $# == 5 && $5 == --scanlines ]]; then
    scanlines=1
    set -- "$1" "$2" "$3" "$4" --revalidate
fi
revalidate=0
if [[ $# == 5 && $5 == --revalidate ]]; then
    revalidate=1
    set -- "$1" "$2" "$3" "$4" --panel
fi
[[ $# == 4 || ($# == 5 && $5 =~ ^--(frame-timing|layer-timing|direct|cached|bars|home|transitions|keyboard|panel)$) ]] || {
    echo "Usage: $0 AOSP FIXED_PAIR ALLOCATOR_BUILD NEW_OUTPUT [--frame-timing|--layer-timing|--direct|--cached|--bars|--home|--transitions|--keyboard|--panel|--revalidate|--scanlines|--launch|--scale|--solid|--bands|--shade|--lift|--tiles|--rows|--opaque|--parallel-fade|--flat-fade|--restore|--bar-blend|--copy-release|--still-rows|--scroll-tiles|--launch-rows]" >&2
    exit 2
}
b=$(dirname "$(realpath -e "$0")")
a=$(realpath -e "$1")
pair=$(realpath -e "$2")
ad=$(realpath -e "$3")
d=$(realpath -m "$4")
# These names become unquoted tokens in generated Ninja rules.
[[ $d =~ ^/[a-zA-Z0-9_./-]+$ && $ad =~ ^/[a-zA-Z0-9_./-]+$ ]] || exit 2
mkdir "$d"
mkdir "$d"/{src,gen,obj,lib}
src=$d/src
v=$d/lib
(cd "$ad"; sha256sum -c - <<'SUMS'
08c0c1e9f33018327b3757307eab69faff583d5cbac37f5c553a1cffb556e0a5  allocator
8956add0cc9501e0ae265c58bcbfe87a2ce16d3b7e8e66c1163bfab0911add22  probe-crt.o
8703453e41637538b26a57ce0461f0ad5f2abfbcdf9303166b82b47131a3d4be  end.o
SUMS
)
(cd "$pair"; echo '98d32674324b52833557a7c9eb48f31edde54a80555ca445e74f4362b4d24ab3  vendor.img' | sha256sum -c -)
for l in libui libutils libhardware android.hardware.graphics.composer3-V4-ndk; do
    debugfs -R "dump /lib64/$l.so $v/$l.so" "$pair/vendor.img" 2>>"$d/debugfs.log"
    test -s "$v/$l.so"
done
debugfs -R "dump /bin/hw/android.hardware.composer.hwc3-service.drm $d/orig" "$pair/vendor.img" 2>>"$d/debugfs.log"
(cd "$d"; echo "fddd5330d3deec37c995763a817a72cf88ef152635600c4a88273549e40884a8  orig" | sha256sum -c -)
cd "$a"
test "$(git -C external/libdisplay-info rev-parse HEAD)" = 448cdcc9101f219db23dca37d54c509e2942977a
git -C external/libdisplay-info diff --quiet HEAD --
git -C external/drm_hwcomposer archive 002126e4cbf3e57c5375bf4106cde90a6977eeb0|tar -xC "$src"
for p in "$PWD"/device/apple/j72t-port/android-stage/drm-hwc-adbe-client-{backend,target}.patch "$b"/../j72t-ui-product/android-stage/drm-hwc-headless-edid.patch;do (cd "$src";git apply --no-index "$p");done
if [[ $# == 5 ]]; then
    (cd "$src"; git apply --no-index "$b/h4-composer-timing.patch")
    if [[ $5 != --frame-timing ]]; then
        (cd "$src"; git apply --no-index "$b/h4-composer-layers.patch")
    fi
    if [[ $5 =~ ^--(direct|cached|bars|home|transitions|keyboard|panel)$ ]]; then
        (cd "$src"; git apply --no-index "$b/h4-composer-direct.patch")
        cp "$b/h4-direct.inc" "$src/hwc2_device/"
        if [[ $5 != --direct ]]; then
            (cd "$src"; git apply --no-index "$b/h4-composer-cache.patch")
        fi
        if [[ $5 == --bars || $5 == --home || $5 == --transitions || $5 == --keyboard || $5 == --panel ]]; then
            (cd "$src"; git apply --no-index "$b/h4-composer-bars.patch")
        fi
        if [[ $5 == --home || $5 == --transitions || $5 == --keyboard || $5 == --panel ]]; then
            cp "$b/h4-wallpaper.inc" "$src/hwc2_device/"
            (cd "$src"; git apply --no-index "$b/h4-composer-home.patch")
        fi
        if [[ $5 == --transitions || $5 == --keyboard || $5 == --panel ]]; then
            (cd "$src"; git apply --no-index "$b/h4-composer-transitions.patch")
        fi
        if [[ $5 == --keyboard || $5 == --panel ]]; then
            (cd "$src"; git apply --no-index "$b/h4-composer-keyboard.patch")
        fi
        if [[ $5 == --panel ]]; then
            cp "$b/h4-panel-check.h" "$src/hwc2_device/"
            (cd "$src"; git apply --no-index "$b/h4-composer-panel.patch")
            if (( revalidate )); then
                (cd "$src"; git apply --no-index "$b/h4-composer-revalidate.patch")
                if (( launch )); then
                    (cd "$src"; git apply --no-index "$b/h4-composer-launch.patch")
                    if (( scale )); then
                        cp "$b/h4-scale.inc" "$src/hwc2_device/"
                        (cd "$src"; git apply --no-index "$b/h4-composer-scale.patch")
                        if (( solid )); then
                            (cd "$src"; git apply --no-index "$b/h4-composer-solid.patch")
                            if (( bands )); then
                                cp "$b/h4-bands.inc" "$src/hwc2_device/"
                                (cd "$src"; git apply --no-index "$b/h4-composer-bands.patch")
                                if (( shade )); then
                                    (cd "$src"; git apply --no-index "$b/h4-composer-shade.patch")
                                    if (( lift )); then
                                        (cd "$src"; git apply --no-index "$b/h4-composer-lift.patch")
                                        if (( tiles )); then
                                            (cd "$src"; git apply --no-index "$b/h4-composer-tiles.patch")
                                        elif (( rows )); then
                                            (cd "$src"; git apply --no-index "$b/h4-composer-rows.patch")
                                            if (( opaque )); then
                                                (cd "$src"; git apply --no-index "$b/h4-composer-opaque.patch")
                                                if (( restore )); then
                                                    (cd "$src"; git apply --no-index "$b/h4-composer-restore.patch")
                                                elif (( parallel_fade )); then
                                                    (cd "$src"; git apply --no-index "$b/h4-composer-parallel-fade.patch")
                                                elif (( flat_fade )); then
                                                    (cd "$src"; git apply --no-index "$b/h4-composer-flat-fade.patch")
                                                fi
                                            fi
                                        fi
                                    fi
                                fi
                            fi
                        fi
                    fi
                fi
                if (( bar_blend )); then
                    # Keep the restore path and its wallpaper sampling. Only use
                    # the exact alpha fast paths for status and taskbar blocks.
                    (cd "$src"; git apply --no-index --include=hwc2_device/h4-direct.inc "$b/h4-composer-scanlines.patch")
                fi
                if (( copy_release )); then
                    cp "$b/h4-copy-release.h" "$src/hwc2_device/"
                    (cd "$src"; git apply --no-index "$b/h4-composer-copy-release.patch")
                fi
                if (( still_rows )); then
                    cp "$b/h4-still-rows.inc" "$src/hwc2_device/"
                    (cd "$src"; git apply --no-index "$b/h4-composer-still-rows.patch")
                fi
                if (( scroll_tiles )); then
                    cp "$b/h4-scroll-tiles.inc" "$src/hwc2_device/"
                    (cd "$src"; git apply --no-index "$b/h4-composer-scroll-tiles.patch")
                fi
                if (( launch_rows )); then
                    (cd "$src"; git apply --no-index "$b/h4-composer-launch-rows.patch")
                fi
                if (( scanlines )); then
                    (cd "$src"; git apply --no-index "$b/h4-composer-scanlines.patch")
                fi
            fi
        fi
    fi
else
    (cd "$src"; git apply --no-index "$b/h4-composer-queries.patch")
fi
common=hardware/interfaces/common/aidl/aidl_api/android.hardware.common/2
gfx=hardware/interfaces/graphics/common/aidl/aidl_api/android.hardware.graphics.common/6
hwc=hardware/interfaces/graphics/composer/aidl/aidl_api/android.hardware.graphics.composer3/4
drm=hardware/interfaces/drm/common/aidl/aidl_api/android.hardware.drm.common/1
for f in "$drm"/android/hardware/drm/*.aidl "$gfx"/android/hardware/graphics/common/*.aidl "$hwc"/android/hardware/graphics/composer3/*.aidl;do
 version=6
 if [[ $f == "$hwc"/* ]]; then version=4; elif [[ $f == "$drm"/* ]]; then version=1; fi
 prebuilts/build-tools/linux-x86/bin/aidl --lang=ndk --structured --stability vintf --version="$version" -I"$common" -I"$gfx" -I"$hwc" -I"$drm" -h "$d/gen" -o "$d/gen" "$f"
done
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
cxx=(-std=gnu++20 -fvisibility-inlines-hidden
    -isystem system/libbase/include -Wno-invalid-offsetof
    -isystem system/memory/libion/kernel-headers -fno-exceptions -fno-rtti -nostdinc++
    -isystem "$tc/android_libc++/platform/aarch64/include/c++/v1"
    -isystem "$tc/include/c++/v1")
extra=("-ffile-prefix-map=$src=external/drm_hwcomposer" -mno-outline-atomics -fPIE -I"$src"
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
flags+=(-I"$ad/gen" -Iexternal/libdisplay-info/include -DHAS_LIBDISPLAY_INFO -DHWC2_INCLUDE_STRINGIFICATION -DHWC2_USE_CPP11 -DUSE_IMAPPER4_METADATA_API -isystem frameworks/native/libs/ui/include -isystem frameworks/native/libs/ui/include_vndk -isystem frameworks/native/libs/ui/include_types -isystem external/libdrm/android -isystem frameworks/native/libs/math/include -isystem frameworks/native/libs/nativewindow/include-private -isystem frameworks/native/libs/graphicsenv/include -isystem system/core/libprocessgroup/include)
touch "$d/pnp.ids"
python3 external/libdisplay-info/tool/gen-search-table.py "$d/pnp.ids" "$d/pnp-id-table.c" pnp_id_table
{
 echo 'rule cxx'
 echo "  command = $cc ${cxx[*]} ${flags[*]} ${extra[*]} -MD -MF \$out.d -c \$in -o \$out"
 echo '  depfile = $out.d'
 echo 'rule c'
 echo "  command = $cc ${flags[*]} -std=gnu11 -fPIE -mno-outline-atomics -MD -MF \$out.d -c \$in -o \$out"
 echo '  depfile = $out.d'
 for f in $(sed -n '87,143s@^ *"\([^"]*\.cpp\)".*@\1@p' "$src/Android.bp") bufferinfo/legacy/BufferInfoLibdrm.cpp;do
  echo "build $d/obj/$(basename "$f").o: cxx $src/$f"
 done
 echo "build $d/obj/NativeHandle.cpp.o: cxx hardware/interfaces/common/support/NativeHandle.cpp"
 for f in external/libdisplay-info/{cta,cta-vic-table,cvt,displayid,dmt-table,edid,gtf,info,log,memory-stream}.c "$d/pnp-id-table.c";do
  echo "build $d/obj/$(basename "$f").o: c $f"
 done
 echo "builddir = $d"
} >"$d/driver.ninja"
prebuilts/build-tools/linux-x86/bin/ninja -f "$d/driver.ninja" -j6 >"$d/compile.log" 2>&1 || { tail -20 "$d/compile.log" >&2; exit 1; }
test "$(find "$d/obj" -maxdepth 1 -name '*.o' | wc -l)" -eq 47
"$tc/bin/clang" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie \
    -Wl,-z,max-page-size=16384,-z,now,-z,relro,-z,separate-code,--gc-sections,--build-id=sha1,--no-undefined,--dynamic-linker=/system/bin/linker64 \
    "$ad/probe-crt.o" "$d"/obj/*.o \
    "$tc/lib/clang/20/lib/linux/libclang_rt.builtins-aarch64-android.a" -Wl,--exclude-libs,ALL \
    "$ad"/lib/{libcutils,libdrm}.so "$v/libhardware.so" "$ad/libhidlbase.so" "$ad/lib/libsync.so" "$v"/{libui,android.hardware.graphics.composer3-V4-ndk}.so \
    "$ad"/{libbase,libbinder_ndk}.so "$ad/lib/liblog.so" "$v/libutils.so" "$ad"/lib/{libc++,libc,libm,libdl}.so "$ad/end.o" -o "$d/composer"
"$tc/bin/llvm-strip" --strip-all "$d/composer"
cd "$d"
for f in orig composer; do
    readelf -dW "$f" | awk '/NEEDED/{print $NF}' >"$f.needed"
    readelf -Wl "$f" | awk '$1=="LOAD" {n++;if ($NF!="0x4000") exit 1} END{if(n<3)exit 1}'
done
cmp orig.needed composer.needed
if (( launch_rows )); then
    echo "cc16ce63451c4c5719641b1f0d92de715b93bb0a7e1041e6cbdbfdf31299a8d8  composer" | sha256sum -c -
elif (( scroll_tiles )); then
    echo "58cadc4d677d0b22dc4ccf2c709f3e33d75fb92cac7777f45d7ae380dfd2edad  composer" | sha256sum -c -
elif (( still_rows )); then
    echo "4c91a95c1476b01f7672bd70aa3f3b162bdc683a355b242396abdbf82b30a4e5  composer" | sha256sum -c -
elif (( copy_release )); then
    echo "8b08fe633d52bd561024b7b63f55977e13f354c035f2ce6fd1b18d3e741327e7  composer" | sha256sum -c -
elif (( bar_blend )); then
    echo "88ada5867d4e3b57342d487d716186706f9528bc9a0ea57ad38f88578938f7d2  composer" | sha256sum -c -
elif (( restore )); then
    echo "b91e13ece81375a9d595f2e1cce46a301d18282eb30484316d877b8e4e6ef13d  composer" | sha256sum -c -
elif (( flat_fade )); then
    echo '75e0dcea331a474e3b13ac9b9fefd80ef51eba5aca784e0bde5ba7b034af7164  composer' | sha256sum -c -
elif (( parallel_fade )); then
    echo 'd5ec9da3e59c2b1cb68338c96c822360e9148933d9ec7863c1df05b6507ba82c  composer' | sha256sum -c -
elif (( opaque )); then
    echo '8d2837eae047c972f9121e87f8f0a39fce3a0d4d4ab1bf90df92d5fd03f10874  composer' | sha256sum -c -
elif (( rows )); then
    echo '372a55e059c8ec2c6feed181c439358d30511b1775e396ad3dcd0db64cd056f1  composer' | sha256sum -c -
elif (( tiles )); then
    echo 'ca3111eb8d58cc7854f138d91247de3463688004262c449628bf5f9810c82ebb  composer' | sha256sum -c -
elif (( lift )); then
    echo 'e0def58f344993978cbda96e6db97a4452ae93ceaa851f68067559cfc07068b9  composer' | sha256sum -c -
elif (( shade )); then
    echo '7566c917454b84239afc31665fc524bb927ea273742dab5101349558aa6ba615  composer' | sha256sum -c -
elif (( bands )); then
    echo 'fd3ace71549c723324ca46cb55a215a50c15456476f209a06c73dc5b4afe4558  composer' | sha256sum -c -
elif (( solid )); then
    echo '0f41c883f150534b7bebd3c9b0312bde02ccd9053a23910e1f1d1af95cacffb5  composer' | sha256sum -c -
elif (( scale )); then
    echo 'ba788f5a41b7061c64fe8ee2bc196660baed8f3770ba6c835856a387a917ff82  composer' | sha256sum -c -
elif (( launch )); then
    echo 'b749cfb5cce35a00de6178809fb7f77a9186f38020814805b1aed803ef07e86b  composer' | sha256sum -c -
elif (( scanlines )); then
    echo '3c201abc7009f63d7705b746ff0a5fe2b3f58773c51d097205619443eeab8129  composer' | sha256sum -c -
elif (( revalidate )); then
    echo '4a41211024d820647985171d1207c889027570268017aa205a201e952f0ab6be  composer' | sha256sum -c -
elif [[ ${5-} == --panel ]]; then
    echo 'f2a76f4ebe66beeffb6b35d8028383c49533c8307aa38d85f85bd39dbad9fcfb  composer' | sha256sum -c -
elif [[ ${5-} == --keyboard ]]; then
    echo 'ea40a4478583363fcf92c93d90ebc78926c8f94b1f74611d049cfe222e2767dc  composer' | sha256sum -c -
elif [[ ${5-} == --transitions ]]; then
    echo '88ba12789e264a44f1780a4ae3656fea65b7130075a469a2d1697c20f50c06a3  composer' | sha256sum -c -
elif [[ ${5-} == --home ]]; then
    echo '4f0b70a414ea68cee8721f525bc7e480998bef8d8d782f795aef799b82530157  composer' | sha256sum -c -
elif [[ ${5-} == --bars ]]; then
    echo '4cf7f68d99bf9cc3600b915d0201512b81b510b49960c51c945fd61784a7f148  composer' | sha256sum -c -
elif [[ ${5-} == --cached ]]; then
    echo '557adfb99c7cfe478db31f0b7025ed2fb233d7c34822a70194d5ade86e7788f5  composer' | sha256sum -c -
elif [[ ${5-} == --direct ]]; then
    echo '653294b22818084e18a0913ef6bcde499e53d1c0876ec460c5ed8c16ca550f95  composer' | sha256sum -c -
elif [[ ${5-} == --layer-timing ]]; then
    echo 'e4098b73a75ab020d40bddf99f54e6a590b67a356653b2b883da9fc151a9a032  composer' | sha256sum -c -
elif [[ ${5-} == --frame-timing ]]; then
    echo '100f0d031a063c80287a5f99133589b6695823fed476568ecd953a3d57b9e1c2  composer' | sha256sum -c -
else
    echo 'ce79a2c19b9588dfc0b8341dfdcc6f3453ec133746d6ab576972d35a388a5221  composer' | sha256sum -c -
fi
