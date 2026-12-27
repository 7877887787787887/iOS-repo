#!/usr/bin/env bash
# Read-only on-device inventory of the pinned development pair under Omarchy.
set -euo pipefail
[[ $EUID == 0 ]]
[[ $(tr '\0' '\n' </proc/device-tree/compatible | head -2) == $'apple,j72t\napple,s8003' ]]
[[ $(findmnt -n -o FSTYPE -T /run) == tmpfs ]]
[[ $# == 0 || ( $# == 1 && ( $1 == --combined || $1 == --fixed-composer ) ) ]]
exec unshare --mount --propagation private bash -se -- "$@" <<'CHECK'
set -euo pipefail
base=/j72t-android-stage-b00be207
if [[ ${1:-} == --combined ]]; then base=/j72t-android-stage-5a8935f7-1a98dccd; fi
if [[ ${1:-} == --fixed-composer ]]; then base=/j72t-android-stage-5a8935f7-98d32674; fi
[[ $(realpath -e "$base") == "$base" && $(stat -c '%u:%a' "$base") == 0:700 ]]
[[ $(findmnt -no SOURCE -T "$base") == "$(findmnt -no SOURCE /)" ]]
cd "$base"
for file in system.img vendor.img; do
    [[ -f $file && ! -L $file && $(stat -c '%u:%a' "$file") == 0:400 ]]
done
if [[ ${1:-} == --fixed-composer ]]; then
sha256sum -c - <<'SUMS'
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
98d32674324b52833557a7c9eb48f31edde54a80555ca445e74f4362b4d24ab3  vendor.img
SUMS
elif [[ ${1:-} == --combined ]]; then
sha256sum -c - <<'SUMS'
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d  vendor.img
SUMS
else
sha256sum -c - <<'SUMS'
b00be207923112ef891210ee88986092c7e94b3241b5084bdebfc3b30b925aac  system.img
e2f7e9b6103d11d489d94bb997e3f0954edea4d3cea939b1433c85ad96b2ffa7  vendor.img
SUMS
fi
work=$(mktemp -d /run/j72t-audit.XXXXXXXX)
loops=()
cleanup() {
    cd /
    for part in vendor system; do
        if mountpoint -q "$work/$part"; then umount "$work/$part"; fi
        if [[ -d $work/$part ]]; then rmdir "$work/$part"; fi
    done
    for dev in "${loops[@]}"; do losetup -d "$dev"; done
    rmdir "$work"
}
trap cleanup EXIT
for part in system vendor; do
    mkdir "$work/$part"
    dev=$(losetup --find --show --read-only "$part.img")
    loops+=("$dev")
    [[ $(blockdev --getro "$dev") == 1 ]]
    mount -t ext4 -o ro,noload,nosuid,nodev,noexec "$dev" "$work/$part"
    findmnt -no OPTIONS "$work/$part"
done
cd "$work"
[[ $(readlink system/init) == /system/bin/init ]]
for exe in init app_process64 surfaceflinger; do
    binary="system/system/bin/$exe"
    [[ -f $binary && ! -L $binary ]]
    LC_ALL=C readelf -h "$binary" | grep -q 'Machine:.*AArch64'
    echo "PASS ARM64 $exe"
done
grep -qx 'ro.product.vendor.device=j72t-port' vendor/build.prop
grep -qx 'ro.board.platform=s8003' vendor/build.prop
controller=20c100000.usbdev
[[ -d /sys/class/udc/$controller ]]
grep -Fq "setprop sys.usb.controller $controller" vendor/etc/init/init.j72s.usb.rc
grep -Fq 'property:ro.product.vendor.device=j72t-port' vendor/etc/init/init.j72s.modules.rc
for file in system/system/etc/selinux/plat_sepolicy.cil vendor/etc/selinux/vendor_sepolicy.cil \
    system/system/system_ext/priv-app/SystemUI/SystemUI.apk \
    system/system/system_ext/priv-app/Launcher3QuickStep/Launcher3QuickStep.apk \
    system/system/apex/com.android.adbd.capex system/system/apex/com.android.art.capex \
    system/system/apex/com.android.runtime.apex vendor/lib/modules/powervr.ko \
    vendor/bin/hw/android.hardware.graphics.allocator-service.minigbm; do
    [[ -s $file && ! -L $file ]] || { echo "Missing $file"; exit 1; }
done
echo "PASS J72t identity, USB controller and package inventory only"
if [[ ${1:-} == --fixed-composer ]]; then
    echo 'fddd5330d3deec37c995763a817a72cf88ef152635600c4a88273549e40884a8  vendor/bin/hw/android.hardware.composer.hwc3-service.drm' |sha256sum -c -
fi
if [[ ${1:-} == --combined || ${1:-} == --fixed-composer ]]; then
    for file in vendor/apex/com.android.hardware.{gatekeeper.nonsecure,keymint.rust_nonsecure}.apex \
        vendor/etc/fstab.j72t vendor/etc/init/init.j72t.fs.rc vendor/bin/hw/android.hardware.power-service.j72t; do
        [[ -s $file && ! -L $file ]] || { echo "Missing $file"; exit 1; }
    done
    echo "PASS software security packages, power service and J72t filesystem configuration present"
else
    echo "This development vendor lacks the two software security packages. Do not boot it as-is."
fi
CHECK
