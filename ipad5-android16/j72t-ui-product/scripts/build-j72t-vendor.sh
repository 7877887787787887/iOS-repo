#!/usr/bin/env bash
# Stage verified inputs and build the J72t Android 16 images.
set -euo pipefail

stage_only=false
product=j72t_vendor
case "${1:-}" in
    --stage-only) stage_only=true; shift ;;
    --ui) product=j72t_ui; shift ;;
    --desktop) product=j72t_desktop; shift ;;
esac
if [[ $# != 4 ]]; then
    echo "Usage: bash $0 [--stage-only|--ui|--desktop] AOSP_ROOT KERNEL_ARTIFACTS FIRMWARE_CACHE VULKAN_STAGE" >&2
    exit 2
fi

device=$(cd "$(dirname "$0")/.." && pwd -P)
aosp=$(realpath -e "$1")
kernel=$(realpath -e "$2")
firmware=$(realpath -e "$3")
vulkan=$(realpath -e "$4")

fail() {
    echo "$*" >&2
    exit 1
}

build_jobs=()
if [[ -n ${J72T_BUILD_JOBS:-} ]]; then
    [[ $J72T_BUILD_JOBS =~ ^[1-9][0-9]*$ ]] ||
        fail 'J72T_BUILD_JOBS must be a positive integer.'
    build_jobs=(-j "$J72T_BUILD_JOBS")
fi

require_revision() {
    local name=$1 path=$2 expected=$3
    [[ -d $path ]] && [[ $(git -C "$path" rev-parse HEAD) == "$expected" ]] ||
        fail "Expected $name at Android 16 r1 commit $expected: $path"
}

apply_patch() {
    local project=$1 patch=$device/android-stage/$2
    if ! git -C "$project" apply --reverse --check "$patch" 2>/dev/null; then
        git -C "$project" apply --check "$patch"
        git -C "$project" apply "$patch"
    fi
}

export_first_stage() (
    local first_stage=$1 elf align
    local -a alignments

    [[ -s $first_stage ]] || fail 'The Android first-stage init was not installed.'
    elf=$(LC_ALL=C readelf -h -l -d -W "$first_stage") || return
    grep -Eq 'Class:[[:space:]]+ELF64' <<< "$elf" &&
        grep -Eq 'Machine:[[:space:]]+AArch64' <<< "$elf" &&
        ! grep -Eq '^[[:space:]]*INTERP[[:space:]]|\(NEEDED\)' <<< "$elf" ||
        fail 'First-stage init must be a statically linked ARM64 executable.'
    mapfile -t alignments < <(awk '$1 == "LOAD" { print $NF }' <<< "$elf")
    (( ${#alignments[@]} > 0 )) || fail 'First-stage init has no load segments.'
    for align in "${alignments[@]}"; do
        [[ $align =~ ^0x[[:xdigit:]]+$ ]] && (( align >= 0x4000 )) ||
            fail 'First-stage init has load segments aligned below 16 KiB.'
    done
    sha256sum "$first_stage" || return
    if [[ -n ${J72S_FIRST_STAGE_OUTPUT_DIR:-} ]]; then
        mkdir -p "$J72S_FIRST_STAGE_OUTPUT_DIR" &&
            cp "$first_stage" "$J72S_FIRST_STAGE_OUTPUT_DIR/init" &&
            (cd "$J72S_FIRST_STAGE_OUTPUT_DIR" && sha256sum init > SHA256SUMS)
    fi
)

[[ $(uname -m) == x86_64 ]] && [[ $(uname -s) == Linux ]] ||
    fail 'Android 16 requires a Linux x86-64 build host.'
[[ $device == "$aosp/device/apple/j72t-port" ]] && [[ -f $aosp/build/envsetup.sh ]] ||
    fail 'Put the port checkout at device/apple/j72t-port under the Android source root.'
[[ $aosp != *[[:space:]]* ]] || fail 'The Android source path must be free of whitespace.'

interfaces=$aosp/hardware/interfaces
minigbm=$aosp/external/minigbm
composer=$aosp/external/drm_hwcomposer
require_revision hardware/interfaces "$interfaces" 5688f7eb1e117ed26e642a695de300b7683acb87
require_revision minigbm "$minigbm" 10d2dbeec1d248e7a040ecab225a075caa34b2bf
require_revision drm_hwcomposer "$composer" 002126e4cbf3e57c5375bf4106cde90a6977eeb0

for name in Image.gz s8003-j72t.dtb modules.tar.gz candidate.config; do
    awk -v name="$name" '$2 == name { print; found++ } END { exit (found != 1) }' \
        "$kernel/SHA256SUMS" | (cd "$kernel" && sha256sum --check --strict)
done
if [[ $product != j72t_vendor ]]; then
    command -v fdtget > /dev/null ||
        fail 'Install device-tree-compiler to verify the J72t kernel device tree.'
    compatibles=$(fdtget -t s "$kernel/s8003-j72t.dtb" / compatible) ||
        fail 'Cannot read the target board from the kernel device tree.'
    read -r board soc _ <<< "$compatibles"
    [[ $board == apple,j72t && $soc == apple,s8003 ]] ||
        fail 'This Android UI target requires an Apple J72t (s8003) device tree.'
fi
release=$(cat "$kernel/kernel-release.txt")
[[ $release =~ ^[A-Za-z0-9][A-Za-z0-9._+-]*$ ]] || fail 'Invalid kernel release.'
cmp -s "$vulkan/Android.bp" "$device/android-stage/vulkan-prebuilt.bp.in" &&
    [[ -s $vulkan/vulkan.j72s.so && ! -L $vulkan/vulkan.j72s.so ]] ||
    fail 'Supply the vendor-vulkan stage from scripts/build-android-gpu.sh.'

# Generate a dedicated input tree for each replacement kernel module archive.
# Never replace files belonging to the baseline kernel.
unset J72S_INPUT_DIR
inputs=$device/vendor-inputs
if [[ ${J72T_SEPARATE_MODULES:-0} == 1 ]]; then
    archive_hash=$(sha256sum "$kernel/modules.tar.gz" | cut -d' ' -f1)
    export J72S_INPUT_DIR="device/apple/j72t-port/vendor-inputs/kernel-$archive_hash"
    inputs=$aosp/$J72S_INPUT_DIR
fi
[[ ! -L $device/vendor-inputs && ! -L $inputs ]] ||
    fail 'The vendor input stage must be a directory inside the port checkout.'
mkdir -p "$inputs"
python3 "$device/scripts/stage_j72s_firmware.py" stage "$firmware" "$inputs/firmware"

# Reject non-regular members before extracting the checked kernel bundle.
scratch=$(mktemp -d "$inputs/.modules-build.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
python3 - "$kernel/modules.tar.gz" "$scratch" <<'PY'
import sys
import tarfile

with tarfile.open(sys.argv[1], 'r:gz') as archive:
    members = archive.getmembers()
    if any(not (member.isdir() or member.isfile()) for member in members):
        raise SystemExit('Unexpected non-regular member in the kernel module bundle')
    archive.extractall(sys.argv[2], members=members, filter='data')
PY

[[ -f $scratch/lib/modules/$release/modules.dep ]] ||
    fail 'The module archive has no modules.dep for the supplied kernel release.'
python3 "$device/scripts/vendor_modules.py" "$scratch/lib/modules/$release" \
    "$scratch/staged" --audio --wireless --coprocessors
if [[ $product != j72t_vendor ]]; then
    cp "$scratch/lib/modules/$release/kernel/drivers/clk/clk-apple-nco.ko" "$scratch/staged/"
fi
if [[ -e $inputs/modules || -L $inputs/modules ]]; then
    [[ -d $inputs/modules && ! -L $inputs/modules ]] &&
        diff -qr "$inputs/modules" "$scratch/staged" ||
        fail 'Existing vendor modules differ from this kernel build. Use a fresh build checkout.'
else
    mv "$scratch/staged" "$inputs/modules"
fi

install_vulkan=$device/vendor-vulkan
if [[ -e $install_vulkan || -L $install_vulkan ]]; then
    [[ -d $install_vulkan && ! -L $install_vulkan ]] &&
        cmp -s "$vulkan/Android.bp" "$install_vulkan/Android.bp" &&
        cmp -s "$vulkan/vulkan.j72s.so" "$install_vulkan/vulkan.j72s.so" ||
        fail 'Existing Vulkan files differ from the supplied build. Use a fresh build checkout.'
else
    mkdir "$install_vulkan"
    cp "$vulkan/Android.bp" "$vulkan/vulkan.j72s.so" "$install_vulkan/"
fi

# The second minigbm patch modifies the backend introduced by the first patch.
scanout=$device/android-stage/minigbm-adbe-bgra.patch
if ! git -C "$minigbm" apply --reverse --check "$scanout" 2>/dev/null; then
    apply_patch "$minigbm" minigbm-adbe.patch
    apply_patch "$minigbm" minigbm-adbe-bgra.patch
fi
if [[ $product != j72t_vendor ]]; then
    apply_patch "$minigbm" minigbm-adbe-layers.patch
fi
apply_patch "$minigbm" minigbm-adbe-master.patch
bash "$device/scripts/stage-pvr-allocator.sh" "$minigbm" "${J72T_PVR_ALLOCATOR:-0}" "$product"
apply_patch "$composer" drm-hwc-adbe-client-backend.patch
apply_patch "$composer" drm-hwc-adbe-client-target.patch
apply_patch "$composer" drm-hwc-headless-edid.patch
python3 -B "$device/scripts/prepare-j72t-routes.py" "$device" "$interfaces"
bash "$device/scripts/stage-j72s-audio.sh" "$interfaces"
bash "$device/scripts/stage-j72s-bluetooth.sh" "$interfaces"

if $stage_only; then
    echo 'Verified and staged the J72t vendor build inputs.'
    exit
fi

(
    cd "$aosp"
    # AOSP's environment script and lunch helpers assume unset variables are allowed.
    set +u
    source build/envsetup.sh
    lunch "${product}-aosp_current-userdebug"
    [[ $(get_build_var TARGET_DEVICE) == j72t-port &&
        $(get_build_var TARGET_ARCH) == arm64 &&
        $(get_build_var TARGET_BOARD_PLATFORM) == s8003 ]] ||
        fail 'AOSP did not select the J72t ARM64 board configuration.'
    product_out=$(get_build_var PRODUCT_OUT)
    if [[ ${J72T_SEPARATE_MODULES:-0} == 1 ]]; then
        selected=$(get_build_var BOARD_VENDOR_KERNEL_MODULES)
        [[ -n $selected ]] || fail 'No J72t kernel modules selected.'
        for module in $selected; do
            [[ $module == "$J72S_INPUT_DIR"/modules/*.ko && -f $module ]] ||
                fail "Unexpected module path for replacement kernel: $module"
        done
    fi

    targets=(init_first_stage vendorimage)
    images=("$product_out/vendor.img")
    if [[ $product != j72t_vendor ]]; then
        targets+=(systemimage)
        images+=("$product_out/system.img")
    fi

    build_status=0
    m "${build_jobs[@]}" "${targets[@]}" || build_status=$?

    init_status=0
    first_stage=$product_out/ramdisk/init
    if (( build_status == 0 )) || [[ -s $first_stage ]]; then
        export_first_stage "$first_stage" || init_status=$?
    fi
    (( build_status == 0 )) || exit "$build_status"
    (( init_status == 0 )) || exit "$init_status"

    python3 - "${images[@]}" <<'PY'
import sys

for path in sys.argv[1:]:
    with open(path, "rb") as image:
        image.seek(1080)
        if image.read(2) != b"\x53\xef":
            raise SystemExit(f"Expected a raw ext4 image: {path}")
PY
    for image in "${images[@]}"; do
        e2fsck -fn "$image"
    done
    if [[ $product != j72t_vendor ]]; then
        python3 - "$product_out/system" <<'PY'
import sys
from pathlib import Path

system = Path(sys.argv[1])
if not (system / "framework/framework.jar").is_file():
    raise SystemExit("Missing Android framework.jar in system output")
for component in ("SystemUI.apk", "Settings.apk", "Launcher3*.apk"):
    if not any(system.rglob(component)):
        raise SystemExit(f"Missing UI component in system output: {component}")
PY
    fi
    sha256sum "${images[@]}"
)
