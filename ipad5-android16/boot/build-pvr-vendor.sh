#!/usr/bin/env bash
# Build the J72t Android 16 PowerVR allocator without a retained Soong output.
set -euo pipefail
umask 077
[[ $# == 3 || $# == 4 ]] || exit 2
opaque=${4:-}
map_mode=
case "$opaque" in
    --vm-map-trace|--vm-map-hold|--vm-map-home|--vm-map-home-hold)
        [[ ${J72T_PRIME_DIAGNOSTIC:-0} == 3 ]] || exit 2
        map_mode=${opaque#--vm-map-}
        set -- "$1" "$2" "$3" --adbe-yuv-cpu
        opaque=$4
        ;;
esac
case "$opaque" in
    --adbe-yv12|--adbe-formats|--adbe-fp16|--adbe-layers|--adbe-yuv-cpu) opaque=--adbe-local ;;
    --opaque-scanout|--adbe-local) ;;
    *) [[ $# == 3 ]] || exit 2 ;;
esac
prime_diagnostic=${J72T_PRIME_DIAGNOSTIC:-0}
[[ $prime_diagnostic == 0 || $prime_diagnostic == 1 || $prime_diagnostic == 2 || $prime_diagnostic == 3 ]] || exit 2
[[ $prime_diagnostic == 0 || $opaque == --adbe-local ]] || {
    echo 'PRIME diagnostic requires a separate --adbe-local build' >&2; exit 2;
}
export LC_ALL=C
b=$(dirname "$(realpath "$0")")
a=$(realpath -e "${1:?AOSP checkout}")
pair=$(realpath -e "${2:?fixed Android image pair}")
d=$(realpath -m "${3:?new private output directory}")
mkdir "$d"
mkdir "$d"/{lib,src,gen,obj}
cd "$a"
(cd "$pair"; sha256sum -c - <<'SUMS'
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
98d32674324b52833557a7c9eb48f31edde54a80555ca445e74f4362b4d24ab3  vendor.img
SUMS
)
dump(){
    debugfs -R "dump $2 \"$3\"" "$1" 2>>"$d/debugfs.log"
    test -s "$3"
}
dump "$pair/vendor.img" /lib64/libminigbm_gralloc.so "$d/orig.so"
for f in libcutils libdmabufheap libdrm libgralloctypes libc++; do
    dump "$pair/vendor.img" "/lib64/$f.so" "$d/lib/$f.so"
done
for f in liblog libnativewindow libsync; do
    dump "$pair/system.img" "/system/lib64/$f.so" "$d/lib/$f.so"
done
dump "$pair/system.img" /system/apex/com.android.runtime.apex "$d/runtime.apex"
python3 -c 'import zipfile,sys;zipfile.ZipFile(sys.argv[1]+"/runtime.apex").extract("apex_payload.img",sys.argv[1])' "$d"
for f in libc libm libdl; do
    dump "$d/apex_payload.img" "/lib64/bionic/$f.so" "$d/lib/$f.so"
done
git -C external/minigbm archive 10d2dbeec1d248e7a040ecab225a075caa34b2bf |tar -xC "$d/src"
(
    cd "$d/src"
    for i in minigbm-adbe minigbm-adbe-bgra; do
        git apply --no-index "$a/device/apple/j72t-port/android-stage/$i.patch"
    done
    for i in layers master; do
        git apply --no-index "$b/../j72t-ui-product/android-stage/minigbm-adbe-$i.patch"
    done
    if [[ $prime_diagnostic != 0 ]]; then
        git apply --no-index "$b/minigbm-prime-errno.patch"
    fi
    if [[ $prime_diagnostic == 2 || $prime_diagnostic == 3 ]]; then
        git apply --no-index "$b/minigbm-prime-device-info.patch"
    fi
    if [[ $prime_diagnostic == 3 ]]; then
        git apply --no-index "$b/minigbm-dumb-device-info.patch"
    fi
    # Some cold boots leave the ADBE display DART in direct scanout mode.
    # Such sessions cannot import scattered PowerVR objects as framebuffers.
    if [[ $opaque != --adbe-local ]]; then
        bash "$b/../j72t-ui-product/scripts/stage-pvr-allocator.sh" "$PWD" 1 j72t_ui
    else
        if [[ $4 != --adbe-local ]]; then
            git apply --no-index "$b/h4-adbe-yv12.patch"
        fi
        if [[ $4 == --adbe-fp16 || $4 == --adbe-layers || $4 == --adbe-yuv-cpu ]]; then
            git apply --no-index "$b/h4-adbe-fp16.patch"
        fi
        if [[ $4 == --adbe-layers || $4 == --adbe-yuv-cpu ]]; then
            git apply --no-index "$b/h4-adbe-rgb10.patch"
        fi
        if [[ $4 == --adbe-yuv-cpu ]]; then
            git apply --no-index "$b/h4-adbe-flex-yuv.patch"
        fi
        # Keep the default allocator behavior, including compression. Do not
        # read a vendor debug property from every app that maps a buffer.
        test "$(grep -Fc 'minigbm_debug = drv_get_os_option(MINIGBM_DEBUG);' drv.c)" = 1
        sed -i 's/minigbm_debug = drv_get_os_option(MINIGBM_DEBUG);/minigbm_debug = NULL;/' drv.c
        if [[ -n $map_mode ]]; then
            sha256sum -c - <<'SUMS'
dd252899676ed89f044ad47ea6fa0eff1a4ad138de8ab30fed1c4494f10b6acc  drv.c
ff73206a03047b238088648560761f6869d96899972d7321fbfd6920389c1a55  drv_priv.h
d06605a6ad5670cea6466d89863276e46ded8c9cdca628b250939a4227e5e0b7  dumb_driver.c
SUMS
            cp "$b/h4-canvas-map.inc" .
            git apply --no-index "$b/h4-canvas-map.patch"
        fi
    fi
)
aidl=hardware/interfaces/graphics/common/aidl/aidl_api/android.hardware.graphics.common/6
prebuilts/build-tools/linux-x86/bin/aidl --lang=ndk --structured --stability vintf --version=6 -I"$aidl" -h "$d/gen" -o "$d/gen" "$aidl"/android/hardware/graphics/common/{BlendMode,Cta861_3,Dataspace,Smpte2086,XyColor}.aidl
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
if [[ $map_mode == hold || $map_mode == home-hold ]]; then flags+=(-DJ72_VM_HOLD_MAP=1); fi
if [[ $map_mode == home || $map_mode == home-hold ]]; then flags+=(-DJ72_VM_HOME_MAP=1); fi
cxx=(-std=gnu++20 -fvisibility-inlines-hidden
    -isystem system/libbase/include -Wno-invalid-offsetof
    -isystem system/memory/libion/kernel-headers -fno-exceptions -fno-rtti -nostdinc++
    -isystem "$tc/android_libc++/platform/aarch64/include/c++/v1"
    -isystem "$tc/include/c++/v1")
build_ipc() {
    local f
    for f in libbinder_ndk libbinder_rpc_unstable; do
        dump "$pair/system.img" "/system/lib64/$f.so" "$d/lib/$f.so"
    done
    "$cc" "${cxx[@]}" "${flags[@]}" -mno-outline-atomics "$@" -Iframeworks/native/libs/binder/include_rpc_unstable \
        -Wall -Werror -c "$b/gralloc-ipc.cpp" -o "$d/ipc.o"
    "$cc" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie \
        -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64 \
        "$d"/{probe-crt.o,ipc.o,libminigbm_gralloc.so,lib/libbinder_ndk.so,lib/libbinder_rpc_unstable.so,lib/libcutils.so,lib/libc++.so,lib/libc.so} -o "$d/gralloc-ipc"
    sha256sum "$d/gralloc-ipc"
}
for f in "$d"/src/{amdgpu,backend_mock,drv,drv_array_helpers,drv_helpers,dumb_driver,i915,mediatek,msm,rockchip,vc4,virtgpu,virtgpu_cross_domain,virtgpu_virgl,xe}.c; do
    "$cc" -std=gnu23 "${flags[@]}" -c "$f" -o "$d/obj/$(basename "$f" .c).o"
done
for f in "$d"/src/cros_gralloc/cros_gralloc_{driver,buffer,helpers}.cc; do
    "$cc" "${cxx[@]}" "${flags[@]}" -c "$f" -o "$d/obj/$(basename "$f" .cc).o"
done
crt=bionic/libc/arch-common/bionic
"$cc" "${flags[@]}" -fno-stack-protector -c "$crt/crtbegin_so.c" -o "$d/begin.o"
"$cc" "${flags[@]}" -Ibionic/libc -c "$crt/crtend_so.S" -o "$d/end.o"
readelf --dyn-syms -W "$d/orig.so" | awk 'BEGIN{print "{ global:"} $7!="UND" && ($5=="GLOBAL" || $5=="WEAK"){print $8 ";"} END{print "local: *; };"}' > "$d/exports.map"
"$cc" -Wl,--version-script="$d/exports.map" \
    -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -shared \
    -Wl,-soname,libminigbm_gralloc.so,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--gc-sections,--build-id=sha1 \
    -o "$d/libminigbm_gralloc.so" "$d/begin.o" "$d"/obj/*.o \
    "$tc/lib/clang/20/lib/linux/libclang_rt.builtins-aarch64-android.a" \
    -Wl,--exclude-libs,ALL,-z,separate-code \
    "$d"/lib/{libcutils,libdmabufheap,libdrm,libgralloctypes,liblog,libnativewindow,libsync,libc++,libc,libm,libdl}.so "$d/end.o"
"$tc/bin/llvm-strip" --strip-all "$d/libminigbm_gralloc.so"
cd "$d"
so=libminigbm_gralloc.so
for f in orig.so "$so"; do
    readelf --dyn-syms -W "$f" | awk '$7!="UND" && ($5=="GLOBAL" || $5=="WEAK") {print $8,$4,$5,($4=="OBJECT"?$3:"")}' | LC_ALL=C sort > "$f.abi"
    readelf -dW "$f" | awk '/NEEDED|SONAME/{print $2,$NF}' > "$f.deps"
done
cmp orig.so.deps "$so.deps"
cmp orig.so.abi "$so.abi"
readelf -Wl "$so" | awk '$1=="LOAD" {n++;if ($NF!="0x4000") exit 1} END{if(n<3) exit 1}'
if [[ $opaque == --adbe-local ]]; then
    grep -q 'drv_dumb_bo_create' src/dumb_driver.c
    readelf -Ws "$so" >"$so.symbols"
    grep -q 'drmDropMaster' "$so.symbols"
    if grep -aqF 'vendor.minigbm.debug' "$so"; then exit 1; fi
    cd "$a"
    "$cc" "${flags[@]}" -fno-stack-protector -c "$crt/crtbegin.c" -o "$d/probe-crt.o"
    "$cc" "${cxx[@]}" "${flags[@]}" -mno-outline-atomics -Wall -Werror -c "$b/adbe-buffers.cpp" -o "$d/adbe.o"
    "$cc" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie \
        -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64 \
        "$d"/{probe-crt.o,adbe.o,libminigbm_gralloc.so,lib/libcutils.so,lib/libc++.so,lib/libc.so} -o "$d/adbe-buffers"
    cd "$d"
    sha256sum "$so" adbe-buffers |tee SHA256SUMS
    if [[ $4 == --adbe-local ]]; then
        (cd "$a"; build_ipc -DJ72_ADBE_PADDED)
        echo "ca2bddf528e77f6c47d43089b3a4cb115d5eaa7256d2e457b8edec5e5069c057  gralloc-ipc" |sha256sum -c -
        sha256sum gralloc-ipc >> SHA256SUMS
        (
            cd "$a"
            "$cc" "${cxx[@]}" "${flags[@]}" -mno-outline-atomics -Wall -Werror -c "$b/ipc-flip.cpp" -o "$d/flip.o"
            "$cc" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie \
                -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64 \
                "$d"/{probe-crt.o,flip.o,libminigbm_gralloc.so,lib/libcutils.so,lib/libc++.so,lib/libc.so} -o "$d/ipc-flip"
        )
        echo "b38f7313758a463d875bc925b0433429aa4f7d999148670aafa6b76aa77b88b2  ipc-flip" |sha256sum -c -
        sha256sum ipc-flip >> SHA256SUMS
    fi
    if [[ $4 == --adbe-formats ]]; then
        source "$b/build-h4-allocator.sh"
    elif [[ $4 == --adbe-fp16 || $4 == --adbe-layers || $4 == --adbe-yuv-cpu ]]; then
        # Exercise the same patched combinations and layouts on the build host.
        drm="$a/external/libdrm"
        host_flags=()
        if [[ -n $map_mode ]]; then host_flags+=(-D_GNU_SOURCE); fi
        if [[ $map_mode == hold || $map_mode == home-hold ]]; then host_flags+=(-DJ72_VM_HOLD_MAP=1); fi
        if [[ $map_mode == home || $map_mode == home-hold ]]; then host_flags+=(-DJ72_VM_HOME_MAP=1); fi
        cc -std=gnu11 -O2 "${host_flags[@]}" -ffunction-sections -fdata-sections -Wl,--gc-sections \
            -I"$d/src" -I"$drm" -I"$drm/include/drm" "$b/test-h4-fp16.c" \
            "$d"/src/{drv,drv_array_helpers,drv_helpers}.c -o "$d/test-h4-fp16"
        "$d/test-h4-fp16" "$4"
        if [[ -n $map_mode ]]; then
            cc -std=gnu11 -O2 -ffunction-sections -fdata-sections -Wl,--gc-sections \
                -Wall -Werror "${host_flags[@]}" -I"$d/src" -I"$drm" -I"$drm/include/drm" \
                "$b/test-h4-canvas-map.c" "$d"/src/{drv_helpers,drv_array_helpers}.c -o "$d/test-map"
            "$d/test-map"
        fi
    fi
    echo 'PASS J72t direct ADBE allocator, matching dependencies and exported ABI'
    exit 0
fi
cp --reflink=auto "$pair/vendor.img" vendor.img
printf 'u:object_r:same_process_hal_file:s0\0' >label
# Preserve the pinned source inode time and restore its original SELinux label.
debugfs -w -f - vendor.img <<'CMDS'
set_current_time @1798137056
rm /lib64/libminigbm_gralloc.so
write libminigbm_gralloc.so /lib64/libminigbm_gralloc.so
sif /lib64/libminigbm_gralloc.so mode 0100644
sif /lib64/libminigbm_gralloc.so uid 0
sif /lib64/libminigbm_gralloc.so gid 0
ea_set -f label /lib64/libminigbm_gralloc.so security.selinux
CMDS
debugfs -R 'stat /lib64/libminigbm_gralloc.so' vendor.img >metadata
grep -E 'Type: regular +Mode: +0644' metadata
grep -q 'mtime: 0x6b2d64e0:' metadata
grep -E 'User: +0 +Group: +0' metadata
debugfs -R 'ea_get -f recovered.label /lib64/libminigbm_gralloc.so security.selinux' vendor.img
cmp label recovered.label
dump vendor.img /lib64/libminigbm_gralloc.so recovered.so
cmp "$so" recovered.so
e2fsck -fn vendor.img
sha256sum "$so" vendor.img |tee SHA256SUMS
cd "$a"
"$cc" "${flags[@]}" -fno-stack-protector -c bionic/libc/arch-common/bionic/crtbegin.c -o "$d/probe-crt.o"
"$cc" "${cxx[@]}" "${flags[@]}" -mno-outline-atomics -c "$b/gralloc-roundtrip.cpp" -o "$d/probe.o"
"$cc" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie \
    -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64 \
    "$d"/{probe-crt.o,probe.o,libminigbm_gralloc.so,lib/libcutils.so,lib/libc++.so,lib/libc.so} -o "$d/gralloc-roundtrip"
sha256sum "$d/gralloc-roundtrip"
if [[ $opaque == --opaque-scanout ]]; then
    (cd "$d"; sha256sum -c - <<'SUMS'
b08b039adb67ec17082dc88ae8640cdb11ac550eb67e8cf55c7fd07880af7a31  vendor.img
0c50872d79cde53217ab7d2f3bf4b7e727d0a54b232e06ee69838a1281ec71b0  libminigbm_gralloc.so
c75dfbd5b8a3a3b6d98f61b3e7326127b8038e0fd4bd7ac8ef51060f79c260fc  gralloc-roundtrip
SUMS
)
else
(cd "$d"; sha256sum -c - <<'SUMS'
5584243cb3a261ca2e71c10063d1681e9a9adf1c645f4507d2d05697a2e3238a  vendor.img
45cd687d1794ad4f5b971558883d5b805526952606b4ae26bb843f981e734dba  libminigbm_gralloc.so
c75dfbd5b8a3a3b6d98f61b3e7326127b8038e0fd4bd7ac8ef51060f79c260fc  gralloc-roundtrip
SUMS
)
fi
build_ipc
echo "74cf386e9fc240b7685203333c26ebe13e43731595d9c0d1e4e51c3204f03544  $d/gralloc-ipc" |sha256sum -c -
