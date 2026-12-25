set -euo pipefail
workspace=${J72T_WORK:?Set J72T_WORK to the Android workspace}
scratch=$(mktemp -d "$workspace/.vendor-stage-check.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
aosp="$scratch/aosp"
device="$aosp/device/apple/j72t-port"
mkdir -p "$device" "$aosp/build"
cp -a "$workspace/aosp/device/apple/j72t-port/." "$device"
cp "$workspace/aosp/build/make/envsetup.sh" "$aosp/build/envsetup.sh"
for project in hardware/interfaces external/minigbm external/drm_hwcomposer; do
    mkdir -p "$aosp/$(dirname "$project")"
    git clone --quiet --shared "$workspace/aosp/$project" "$aosp/$project"
done
bash "$device/scripts/build-j72t-vendor.sh" --stage-only     "$aosp" "$workspace/kernel" "$workspace/inputs/firmware" "$workspace/inputs/vulkan"