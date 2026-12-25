#!/bin/bash
set -euo pipefail
tools=$(cd "$(dirname "$0")" && pwd)
umask 077
workspace=${J72T_WORK:?Set J72T_WORK to the Android workspace}
aosp="$workspace/aosp"
device="$aosp/device/apple/j72t-port"
export_dir=$1
overlay_script=$2
cd "$workspace"
exec 9> .build.lock
flock -n 9
exec > >(tee "$workspace/j72t-build.log") 2>&1
printf 'Waiting for Android source sync at %s\n' "$(date -Is)"
exec 8> .sync.lock
flock 8
printf 'Checking source and starting the J72t build at %s\n' "$(date -Is)"
test -d "$aosp/frameworks/base/services"
test -f "$aosp/build/soong/soong_ui.bash"
test "$(git -C "$aosp/.repo/manifests" rev-parse HEAD)" =     2e764235335a27ee8cc8efc16baef4c0f6a5b3fe
sed 's/\r$//' "$overlay_script" > "$device/scripts/build-j72t-vendor.sh"
bash -n "$device/scripts/build-j72t-vendor.sh"
export J72T_BUILD_JOBS="${J72T_BUILD_JOBS:-4}"
export OUT_DIR=out-j72t
export J72S_FIRST_STAGE_OUTPUT_DIR="$workspace/first-stage"
bash "$device/scripts/build-j72t-vendor.sh" --ui "$aosp" "$workspace/kernel"     "$workspace/inputs/firmware" "$workspace/inputs/vulkan"
output="$aosp/$OUT_DIR/target/product/j72t-port"
bash "$tools/verify-image-memory-profile.sh" "$output/vendor.img"
mkdir -p "$export_dir"
for image in system.img vendor.img; do
    test -s "$output/$image"
    cp "$output/$image" "$export_dir/$image.partial"
    cmp "$output/$image" "$export_dir/$image.partial"
    mv -T "$export_dir/$image.partial" "$export_dir/$image"
done
(cd "$export_dir" && sha256sum system.img vendor.img > SHA256SUMS)
printf 'Verified J72t images exported at %s\n' "$(date -Is)"