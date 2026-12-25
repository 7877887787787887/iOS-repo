#!/usr/bin/env bash
# Reuse the native J72t AOSP staging tree without modifying the previous build.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
dest=$(realpath -m "${1:?new private output directory}")
candidate=${J72T_KERNEL_CANDIDATE:?}
: "${J72T_KERNEL_BUILD:?}" "${J72T_VALIDATION_DIR:?}"
cd "${J72T_WORK:?}/aosp"
p=out-j72t/target/product/j72t-port
info=$p/obj/PACKAGING/vendor_intermediates
host=$PWD/out-j72t/host/linux-x86/bin
strip=$(awk '/^SOONG_LLVM_STRIP := / {print $3}' out-j72t/soong/make_vars-j72t_ui.mk)
grep -qx 'ro.product.vendor.name=j72t_ui' "$p/vendor/build.prop"
release=$(cat "$candidate/kernel/kernel-release.txt")
test "$release" = 7.3.0-rc1-j72t-android-dev16k
mkdir "$dest"
cp -a "$p/vendor" "$dest/vendor"
if [[ ${J72T_REBUILD_DISPLAY:-0} == 1 ]]; then
    grep -qx 'ro.hardware.vulkan=j72s' "$dest/vendor/build.prop"
    OUT_DIR=out-j72t python3 -B "$here/build-native-display.py" "$dest/display"
    composer=bin/hw/android.hardware.composer.hwc3-service.drm
    allocator=lib64/libminigbm_gralloc.so
    install -m 0755 "$dest/display/$composer" "$dest/vendor/$composer"
    install -m 0644 "$dest/display/$allocator" "$dest/vendor/$allocator"
fi
mods=$dest/vendor/lib/modules
test -d "$mods" && test ! -L "$mods" || exit 1
mv "$mods" "$dest/previous-modules"
dep=$dest/dep/lib/modules/$release
mkdir -p "$dep/vendor/lib/modules"
mkdir "$mods"
for driver in "$candidate"/vendor-modules/*.ko; do
    "$strip" --strip-debug -o "$mods/${driver##*/}" "$driver"
done
cp "$mods"/*.ko "$dep/vendor/lib/modules/"
cp "$J72T_KERNEL_BUILD"/modules.{builtin,builtin.modinfo} "$dep/"
touch "$dep/modules.order"
"$host/depmod" -b "$dest/dep" "$release"
sed 's|vendor/lib/modules/|/vendor/lib/modules/|g' "$dep/modules.dep" > "$mods/modules.dep"
cp "$dep"/modules.{alias,softdep} "$mods/"
cp "$dest/previous-modules/modules.load" "$mods/"
grep -v '^lib/modules/' "$info/file_list.txt" > "$dest/files"
find "$mods" -type f -printf 'lib/modules/%f\n' | sort >> "$dest/files"
PATH="$host:$PATH" "$host/build_image" --input-directory-filter-file "$dest/files" \
    "$dest/vendor" "$info/vendor_image_info.txt" "$dest/vendor.img" "$p/system"
e2fsck -fn "$dest/vendor.img"
if [[ ${J72T_REBUILD_DISPLAY:-0} == 1 ]]; then
    for rel in "$composer" "$allocator" lib64/hw/vulkan.j72s.so; do
        debugfs -R "cat /$rel" "$dest/vendor.img" | cmp - "$dest/vendor/$rel"
    done
    readelf --dyn-syms --wide "$dest/vendor/$allocator" > "$dest/display/gbm.symbols"
    for name in drmIsMaster drmDropMaster; do
        grep -Eq "UND +$name$" "$dest/display/gbm.symbols"
    done
fi
bash "$here/verify-vendor-drivers.sh" "$dest/vendor.img"
(cd "$dest" && sha256sum vendor.img | tee SHA256SUMS)
kernel=$candidate/kernel
PYTHONPATH="$PWD/device/apple/j72t-port/scripts" \
    python3 -B "$J72T_VALIDATION_DIR/package_j72s_first_stage.py" --prepare-internal \
    --kernel "$kernel" --init "$J72T_WORK/first-stage/init" \
    --early-storage "$kernel/j72t-internal-nvme-overlay.tar.gz" \
    --system "$p/system.img" --vendor "$dest/vendor.img" --output "$dest/first-stage-inputs"
