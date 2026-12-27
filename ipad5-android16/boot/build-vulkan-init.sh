#!/usr/bin/env bash
# Cross-build a driver-only check against the exact Android 16 libraries.
set -euo pipefail
umask 077
extra=()
libs=()
pin=7c323cc9708329dda888a5cbc7cea4759925781e6a0261b4ca9e8233120ce3ee
if [[ ${1:-} == --linear-image || ${1:-} == --linear-vendor || ${1:-} == --linear-xrgb || ${1:-} == --linear-fb || ${1:-} == --linear-bgra || ${1:-} == --linear-padded || ${1:-} == --linear-scanout ]]; then
    target=$1
    shift
    extra=(-DTEST_OFFSCREEN -DTEST_SHADER -DTEST_SYNC -DTEST_LOADER -DTEST_SHARED -DTEST_PANEL_SIZE
        -DTEST_LINEAR_IMAGE -Iexternal/minigbm -Iexternal/libdrm/include/drm)
    pin=dd1e45eccc0d90229256010b229e52959b05d1485075fbbe3cba42bd79cd5187
    if [[ $target == --linear-vendor ]]; then
        extra+=(-DTEST_LINEAR_SCANOUT -DTEST_ADBE_FB -DJ72_PVR_OPAQUE_SCANOUT)
        pin=f92f9231ab73c51921838cc334054afac77481bf8f4e096263096c5b5cb189d4
    elif [[ $target == --linear-xrgb ]]; then
        extra+=(-DTEST_LINEAR_SCANOUT -DTEST_ALLOCATOR -DTEST_ADBE_FB -DJ72_PVR_OPAQUE_SCANOUT)
        pin=d8e931e4a4f45cfa14fa51696996f0d695be68beb917a78ff816cf757b31ff26
    elif [[ $target == --linear-fb ]]; then
        extra+=(-DTEST_LINEAR_SCANOUT -DTEST_PVR_BO -DTEST_ADBE_FB)
        pin=ee0ead4a401a72bd6de0040af89c420bf476624618d000d8c8675079ba5e4d47
    elif [[ $target == --linear-bgra ]]; then
        extra+=(-DTEST_LINEAR_SCANOUT -DTEST_PVR_BO)
        pin=5cf5153e8eb189e87f0cd042bd07c5b1c6ddd11d2145b49c076647b803cfc4b4
    elif [[ $target == --linear-padded ]]; then
        extra+=(-DTEST_LINEAR_SCANOUT -DTEST_PADDED_SCANOUT)
        pin=ada4c878c74c3b7eda04bdf161a279e6e858007e8011a8782356826447c2ff90
    elif [[ $target == --linear-scanout ]]; then
        extra+=(-DTEST_LINEAR_SCANOUT)
        pin=37b9f6706442edacd2c9ebcb0dad078b01034583e9d32344216279bff3d3a48c
    fi
elif [[ ${1:-} == --renderengine ]]; then
    shift
    extra=(-DTEST_LOADER -DTEST_SYNC -DTEST_RENDERENGINE)
    pin=7da8515c3400f4dc9e3a62828f73e9ffb3625fac050168a7b260e891b7a13a7f
elif [[ ${1:-} == --packaged-size ]]; then
    shift
    extra=(-DTEST_OFFSCREEN -DTEST_SHADER -DTEST_SYNC -DTEST_LOADER -DTEST_SHARED -DTEST_PANEL_SIZE
        -Iexternal/minigbm -Iexternal/libdrm/include/drm)
    pin=26ae8da3353261d6dcdf00007c4164ae65e97c3eadd610e3d379a26e45d0b92a
elif [[ ${1:-} == --allocator-size ]]; then
    shift
    extra=(-DTEST_OFFSCREEN -DTEST_SHADER -DTEST_SYNC -DTEST_LOADER -DTEST_SHARED -DTEST_ALLOCATOR -DTEST_PANEL_SIZE
        -Iexternal/minigbm -Iexternal/libdrm/include/drm)
    pin=421205bd6ce623ccbadeb82f3dd033394703798aafa7cc48e42536509691c662
elif [[ ${1:-} == --panel-size ]]; then
    shift
    extra=(-DTEST_OFFSCREEN -DTEST_SHADER -DTEST_SYNC -DTEST_LOADER -DTEST_SHARED -DTEST_PVR_BO -DTEST_PANEL_SIZE
        -Iexternal/minigbm -Iexternal/libdrm/include/drm)
    pin=2cde2218fc3f4726a047d95f8f3fa724f54a6a34cadd372648c6122e781ead5d
elif [[ ${1:-} == --pvr-bo ]]; then
    shift
    extra=(-DTEST_OFFSCREEN -DTEST_SHADER -DTEST_SYNC -DTEST_LOADER -DTEST_SHARED -DTEST_PVR_BO
        -Iexternal/minigbm -Iexternal/libdrm/include/drm)
    pin=5aad4605885fb2da0936b9866d3185ec551d78a87026c6f303ca0b3002285b26
elif [[ ${1:-} == --export ]]; then
    shift
    extra=(-DTEST_OFFSCREEN -DTEST_SHADER -DTEST_SYNC -DTEST_LOADER -DTEST_SHARED -DTEST_EXPORT
        -Iexternal/minigbm -Iexternal/libdrm/include/drm)
    pin=4e6510ca3662e4a5a1e17f1cc98abf18b5b27d51c44929ba065647bd802333ad
elif [[ ${1:-} == --shared ]]; then
    shift
    extra=(-DTEST_OFFSCREEN -DTEST_SHADER -DTEST_SYNC -DTEST_LOADER -DTEST_SHARED
        -Iexternal/minigbm -Iexternal/libdrm/include/drm)
    pin=5ed5b3f60127d4c5eb8ea9a1846658fbe0192270598951138d880f8f4a4cc431
elif [[ ${1:-} == --loader ]]; then
    shift
    extra=(-DTEST_OFFSCREEN -DTEST_SHADER -DTEST_SYNC -DTEST_LOADER)
    pin=add0351f65db340c592b25834f62a3583cf1b861a6920256590ec5f158555e61
elif [[ ${1:-} == --shader ]]; then
    shift
    extra=(-DTEST_OFFSCREEN -DTEST_SHADER)
    pin=cb1597c5695381dffaee0e7317e0fdf24a3bed25b93e7870a3db7bf713912a75
elif [[ ${1:-} == --sync ]]; then
    shift
    extra=(-DTEST_SYNC)
    pin=5a8f6b3810bf7519b3f55d87aad983dcfb6dc09619d95285f2af0bd5feca5e44
elif [[ ${1:-} == --offscreen ]]; then
    shift
    extra=(-DTEST_OFFSCREEN)
    pin=80b175776d7ee6f8c7743549e0f6fc7776a74b0a0dc2048078cdeb007e605264
fi
here=$(dirname "$(realpath "$0")")
aosp=$(realpath "${1:?AOSP checkout}")
pair=$(realpath "${2:?verified combined image directory}")
out=$(realpath -m "${3:?new output file}")
[[ ! -e $out && ! -L $out ]]
(cd "$pair"; sha256sum -c - <<'SUMS'
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
98d32674324b52833557a7c9eb48f31edde54a80555ca445e74f4362b4d24ab3  vendor.img
SUMS
)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
if [[ " ${extra[*]} " == *" -DTEST_SHADER "* ]]; then
    install -m700 "$aosp/prebuilts/android-emulator/linux-x86_64/lib64/vulkan/glslangValidator" glslang
    for stage in vert frag; do
        ./glslang -V --vn "code_$stage" -o "$stage.h" "$here/vulkan-grid.$stage"
    done
    extra+=("-I$tmp")
fi
debugfs -R 'dump /system/apex/com.android.runtime.apex runtime.apex' "$pair/system.img"
python3 - <<'PY'
import zipfile
with zipfile.ZipFile("runtime.apex") as z:
    z.extract("apex_payload.img")
PY
debugfs -R 'dump /lib64/bionic/libc.so libc.so' apex_payload.img
debugfs -R 'dump /lib64/bionic/libdl.so libdl.so' apex_payload.img
if [[ " ${extra[*]} " == *" -DTEST_SHARED "* ]]; then
    debugfs -R 'dump /lib64/libminigbm_gralloc.so minigbm.so' "$pair/vendor.img"
    libs+=("$tmp/minigbm.so")
fi
cd "$aosp"
if [[ " ${extra[*]} " == *" -DTEST_RENDERENGINE "* ]]; then
    echo '4dd237a6ac36a79413128226f2c249e50dc977dfbb6a466a89bfd231883cc4d4  frameworks/native/libs/renderengine/skia/VulkanInterface.cpp' |sha256sum -c -
fi
bin=prebuilts/clang/host/linux-x86/clang-r547379
crt=bionic/libc/arch-common/bionic
flags=(-target aarch64-linux-android36 -fPIE -O2 -nostdinc++ -nostdlibinc -D__BIONIC_NO_PAGE_SIZE_MACRO
    -isystem bionic/libc/include -isystem bionic/libc/kernel/uapi/asm-arm64
    -isystem bionic/libc/kernel/uapi -isystem bionic/libc/kernel/android/scsi -isystem bionic/libc/kernel/android/uapi)
if [[ " ${extra[*]} " == *" -DTEST_ALLOCATOR "* ]]; then
    stage="$here/../j72t-ui-product/android-stage"
    echo '82349b02b8c1b8221d65377ea92fe602d5d3c04574e4ce0b8227bbec38d953f7  external/minigbm/dumb_driver.c' | sha256sum -c -
    cp external/minigbm/dumb_driver.c "$tmp/"
    (cd "$tmp" && git apply --no-index "$stage/minigbm-adbe-pvr.patch")
    "$bin/bin/clang" "${flags[@]}" "${extra[@]}" -Wall -Werror -I"$stage" -Dbackend_adbe=backend_j72_trial \
        -ffunction-sections -fdata-sections -c "$tmp/dumb_driver.c" -o "$tmp/adbe.o"
    libs=("$tmp/adbe.o" -Wl,--gc-sections "${libs[@]}")
fi
"$bin/bin/clang" "${flags[@]}" -fno-stack-protector -c "$crt/crtbegin.c" -o "$tmp/crt.o"
"$bin/bin/clang" "${flags[@]}" "${extra[@]}" -Wall -Werror -Ihardware/libhardware/include -Isystem/core/libsystem/include -Isystem/core/libcutils/include -Iframeworks/native/vulkan/include -Iexternal/vulkan-headers/include -c "$here/vulkan-init.c" -o "$tmp/probe.o"
"$bin/bin/clang" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie \
    -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64 \
    "$tmp"/{crt.o,probe.o,libdl.so,libc.so} "${libs[@]}" -o "$tmp/probe"
readelf -d "$tmp/probe" |grep NEEDED
sha256sum "$tmp/probe"
echo "$pin  $tmp/probe" |sha256sum -c -
install -m 700 "$tmp/probe" "$out"
sha256sum "$out"
