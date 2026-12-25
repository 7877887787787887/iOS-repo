set -euo pipefail
cd ${J72T_WORK:?Set J72T_WORK to the Android workspace}
w=${J72T_WORK:?Set J72T_WORK to the Android workspace}
device="$w/aosp/device/apple/j72t-port"
for path in hardware/interfaces external/minigbm external/drm_hwcomposer; do
    git -C "aosp/$path" rev-parse --short HEAD
done
scratch=$(mktemp -d "$w/.check-modules.XXXXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
tar -xzf "$w/kernel/modules.tar.gz" -C "$scratch"
release=$(cat "$w/kernel/kernel-release.txt")
python3 "$device/scripts/vendor_modules.py" "$scratch/lib/modules/$release" "$scratch/staged"     --audio --wireless --coprocessors
printf 'Kernel release: %s\n' "$release"
printf 'Staged module count: '
find "$scratch/staged" -type f -name '*.ko' | wc -l