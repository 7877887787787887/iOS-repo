#!/usr/bin/env bash
# Build the J72t display backend outside the active Android output directory.
set -euo pipefail
aosp=$(realpath -e "${1:-${J72T_WORK:?Set J72T_WORK}/aosp}")
src="$aosp/external/minigbm"
stage="$aosp/device/apple/j72t-port/android-stage"
product=$(cd "$(dirname "$0")/j72t-ui-product" && pwd -P)
libdrm="$aosp/external/libdrm"
clang="$aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin/clang"
expected=10d2dbeec1d248e7a040ecab225a075caa34b2bf
[[ $(git -C "$src" rev-parse HEAD) == "$expected" ]]
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/minigbm"
git -C "$src" archive "$expected" | tar -x -C "$tmp/minigbm"
cd "$tmp/minigbm"
for patch in minigbm-adbe minigbm-adbe-bgra; do
    git apply "$stage/$patch.patch"
done
host_test() {
    nice -n 18 cc -std=gnu11 -D_GNU_SOURCE= -D_FILE_OFFSET_BITS=64 -I. \
        -I"$libdrm" -I"$libdrm/include/drm" ./*.c "$stage/adbe_layers_test.c" \
        -l:libdrm.so.2 -lpthread -ldl -o "$tmp/layers"
}
host_test
if "$tmp/layers" 2>"$tmp/before"; then
    echo "Could not reproduce the original unsupported layer formats" >&2
    exit 1
fi
cat "$tmp/before"
grep -qx '6 layer checks failed' "$tmp/before"
git apply "$stage/minigbm-adbe-layers.patch"
git apply --reverse --check "$stage/minigbm-adbe-layers.patch"
git apply --reverse --check "$stage/minigbm-adbe-bgra.patch"
host_test
"$tmp/layers"
# Exercise the local backend before switching to experimental PVR allocations.
nice -n 18 cc -std=gnu11 -D_GNU_SOURCE= -D_FILE_OFFSET_BITS=64 -I. \
    -I"$libdrm" -I"$libdrm/include/drm" -I"$stage" -fsanitize=undefined \
    -fno-sanitize-recover=all ./*.c "$product/../boot/test-adbe-layout.c" \
    -l:libdrm.so.2 -lpthread -ldl -o "$tmp/layout"
"$tmp/layout"
bash "$product/scripts/stage-pvr-allocator.sh" "$PWD" 0 j72t_ui
for mode in j72t_ui j72t_desktop; do
    bash "$product/scripts/stage-pvr-allocator.sh" "$PWD" 1 "$mode"
done
if bash "$product/scripts/stage-pvr-allocator.sh" "$PWD" 0 j72t_ui; then
    echo "Experimental allocator silently reused in stock build" >&2
    exit 1
fi
git apply --reverse --check "$stage/minigbm-adbe-layers.patch"
host_test
"$tmp/layers"
cd "$aosp"
for arch in arm64 arm; do
    case "$arch" in
        arm64) target=aarch64-linux-android36; machine=AArch64 ;;
        arm) target=armv7a-linux-androideabi36; machine=ARM ;;
    esac
    nice -n 18 "$clang" -target "$target" -std=gnu23 -O2 -fPIC -Wall -Wextra -Werror \
        -DANDROID -D__ANDROID_VENDOR__ -D__ANDROID_VNDK__ -D__ANDROID_VENDOR_API__=202504 \
        -D__BIONIC_NO_PAGE_SIZE_MACRO -DANDROID_API_LEVEL=36 -D_FILE_OFFSET_BITS=64 \
        -D_GNU_SOURCE=1 -DNDEBUG -nostdlibinc -Iexternal/libdrm/include/drm \
        -isystem external/libdrm -isystem bionic/libc/include \
        -isystem "bionic/libc/kernel/uapi/asm-$arch" -isystem bionic/libc/kernel/uapi \
        -isystem bionic/libc/kernel/android/scsi -isystem bionic/libc/kernel/android/uapi \
        -c "$tmp/minigbm/dumb_driver.c" -o "$tmp/$arch.o"
    readelf -h "$tmp/$arch.o" | grep -E "Machine: +$machine$"
    readelf -sW "$tmp/$arch.o" | grep -E 'OBJECT +GLOBAL +DEFAULT +[0-9]+ backend_adbe$'
done
echo "Android 16 allocator backend compiled for both ABIs. Physical display untested."
