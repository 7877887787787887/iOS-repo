#!/usr/bin/env bash
# Read-only on-device inventory of the pinned development pair under Omarchy.
set -euo pipefail
[[ $EUID == 0 ]]
[[ $(tr '\0' '\n' </proc/device-tree/compatible | head -2) == $'apple,j72t\napple,s8003' ]]
[[ $(findmnt -n -o FSTYPE -T /run) == tmpfs ]]
[[ $# == 0 || ( $# == 1 && ( $1 == --combined || $1 == --fixed-composer || $1 == --pvr-recovery || $1 == --opaque-scanout || $1 == --responsive || $1 == --firmware || $1 == --service || $1 == --adbe ) ) ]]
exec unshare --mount --propagation private bash -se -- "$@" <<'CHECK'
set -euo pipefail
base=/j72t-android-stage-b00be207
if [[ ${1:-} == --combined ]]; then base=/j72t-android-stage-5a8935f7-1a98dccd; fi
if [[ ${1:-} == --fixed-composer ]]; then base=/j72t-android-stage-5a8935f7-98d32674; fi
if [[ ${1:-} == --opaque-scanout ]]; then base=/j72t-android-stage-5a8935f7-b08b039a; fi
if [[ ${1:-} == --pvr-recovery ]]; then base=/j72t-android-stage-5a8935f7-5584243c; fi
if [[ ${1:-} == --responsive ]]; then base=/j72t-android-stage-3c384513; fi
if [[ ${1:-} == --firmware ]]; then base=/j72t-android-stage-205e0e30; fi
if [[ ${1:-} == --service ]]; then base=/j72t-android-stage-d2c6a2bc; fi
if [[ ${1:-} == --adbe ]]; then base=/j72t-android-stage-ef78dcf8; fi
[[ $(realpath -e "$base") == "$base" && $(stat -c '%u:%a' "$base") == 0:700 ]]
[[ $(findmnt -no SOURCE -T "$base") == "$(findmnt -no SOURCE /)" ]]
cd "$base"
for file in system.img vendor.img; do
    [[ -f $file && ! -L $file && $(stat -c '%u:%a' "$file") == 0:400 ]]
done
if [[ ${1:-} == --adbe ]]; then
sha256sum -c - <<'SUMS'
ef78dcf8b103b7d1103d892acce0c7a4e282a580db9ecb6eb2df3b2dbb8eb969  system.img
8aefed483b76bc23e75d1df80025a9ee9fb39cc7c013a138c6b5a1ce38debbad  vendor.img
SUMS
elif [[ ${1:-} == --service ]]; then
sha256sum -c - <<'SUMS'
d2c6a2bc9985e4d3f4a0b2466d770f1236802e9baef790b6d30eb75ed837f9de  system.img
c7f9a3e98417bf7db94bfbea390226de6f242ca01b8ae7a6dd730c1a9cd233cc  vendor.img
SUMS
elif [[ ${1:-} == --firmware ]]; then
sha256sum -c - <<'SUMS'
205e0e30e0a8f43e5ce04c7c9191dd363ce0d734131c5ce2bcb40618500eaa98  system.img
a0e2080690a287486a0efb79f28e3ee866bbde60261c9b7f11df506b8059318a  vendor.img
SUMS
elif [[ ${1:-} == --responsive ]]; then
sha256sum -c - <<'SUMS'
3c384513b00500424c0ac21b5a2a78e03db0d2c05bf8a76b0ddb0ae1e13a1076  system.img
bfa87c5c9b349a42725480148fbb64a24789a71bb5cd5c2db5998e54938b7a45  vendor.img
SUMS
elif [[ ${1:-} == --opaque-scanout ]]; then
sha256sum -c - <<'SUMS'
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
b08b039adb67ec17082dc88ae8640cdb11ac550eb67e8cf55c7fd07880af7a31  vendor.img
SUMS
elif [[ ${1:-} == --pvr-recovery ]]; then
sha256sum -c - <<'SUMS'
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
5584243cb3a261ca2e71c10063d1681e9a9adf1c645f4507d2d05697a2e3238a  vendor.img
SUMS
elif [[ ${1:-} == --fixed-composer ]]; then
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
if [[ ${1:-} == --firmware || ${1:-} == --service || ${1:-} == --adbe ]]; then
    policy=c738d3c03c274ba2d0c6588143657bca50176506324d0725048f225d1600fe44
    if [[ $1 == --service || $1 == --adbe ]]; then policy=eabf50183ca4932ff491ff3a29deb022a8d056b145cfd0a75d64e12fcf8aef3e; fi
    echo "$policy  vendor/etc/selinux/precompiled_sepolicy" | sha256sum -c -
    grep -Fq 'module_load firmware_load' system/system/etc/selinux/plat_sepolicy.cil
    grep -Fq 'vendor_j72t_firmware_file (system (firmware_load))' vendor/etc/selinux/vendor_sepolicy.cil
    cmp vendor/etc/selinux/precompiled_sepolicy.plat_sepolicy_and_mapping.sha256 system/system/etc/selinux/plat_sepolicy_and_mapping.sha256
    echo 'PASS J72t firmware policy, precompiled policy and platform mapping'
fi
if [[ ${1:-} == --responsive || ${1:-} == --firmware || ${1:-} == --service || ${1:-} == --adbe ]]; then
    echo '4334d52f166ea1cda67f742d1cf88b0902a859bb1b93e191224fef3565c73f60  vendor/lib/modules/apple_z2.ko' |sha256sum -c -
    grep -Fxq 'persist.wm.debug.predictive_back=0' system/system/product/etc/build.prop
    grep -aFq 'j72t_responsive' vendor/lib/modules/apple_z2.ko
    echo 'PASS responsive Z2 driver and regular Back setting in staged images'
fi
echo "PASS J72t identity, USB controller and package inventory only"
if [[ ${1:-} == --opaque-scanout || ${1:-} == --responsive || ${1:-} == --firmware || ${1:-} == --service || ${1:-} == --adbe ]]; then
    if [[ $1 == --adbe ]]; then
        echo '56d08ffbb9427607b9da0586e6e608f5cda6abe6ea918780d2f1fd54d9e555cd  vendor/lib64/libminigbm_gralloc.so' | sha256sum -c -
        echo '9d703d3846e8ec4f541b119265ae4f1c42fa6c814ddea78bb2381e0286079765  system/system/bin/surfaceflinger' | sha256sum -c -
        [[ $(stat -c '%u:%g:%a' system/system/bin/surfaceflinger) == 0:2000:755 ]]
        echo 'PASS J72t local ADBE allocator and BGRA SurfaceFlinger'
    else
        echo '0c50872d79cde53217ab7d2f3bf4b7e727d0a54b232e06ee69838a1281ec71b0  vendor/lib64/libminigbm_gralloc.so' | sha256sum -c -
    fi
    grep -aFq 'drmDropMaster' vendor/lib64/libminigbm_gralloc.so
    [[ ! -e vendor/etc/init/j72vm-clock.rc && ! -e vendor/usr/idc/J72t_VM_Touchscreen.idc ]]
    if [[ $1 == --service || $1 == --adbe ]]; then
        echo '6a29cffd058ebfdf16245a0d73d66eba12cafe0652b70f64ed70d88420e4f580  vendor/lib64/hw/vulkan.pastel.so' |sha256sum -c -
        grep -Fxq 'debug.renderengine.backend=skiaglthreaded' system/system/build.prop
        grep -Fxq 'debug.hwui.renderer=skiagl' system/system/build.prop
        grep -Fxq 'service.sf.prime_shader_cache=0' system/system/build.prop
        grep -Fxq 'ro.hardware.egl=angle' vendor/build.prop
        grep -Fxq 'ro.hardware.vulkan=pastel' vendor/build.prop
        [[ -s vendor/etc/permissions/android.hardware.bluetooth.xml ]]
        if grep -Fq liberasersw.so vendor/etc/audio_effects_config.xml; then exit 1; fi
        echo "PASS iPad XRGB allocator, software renderer and physical input profile"
    else
        [[ ! -e vendor/lib64/hw/vulkan.pastel.so ]]
        echo "PASS native XRGB allocator. No VM Vulkan or timing service."
    fi
elif [[ ${1:-} == --pvr-recovery ]]; then
    echo '45cd687d1794ad4f5b971558883d5b805526952606b4ae26bb843f981e734dba  vendor/lib64/libminigbm_gralloc.so' |sha256sum -c -
fi
if [[ ${1:-} == --fixed-composer || ${1:-} == --pvr-recovery || ${1:-} == --opaque-scanout || ${1:-} == --responsive || ${1:-} == --firmware || ${1:-} == --service || ${1:-} == --adbe ]]; then
    echo 'fddd5330d3deec37c995763a817a72cf88ef152635600c4a88273549e40884a8  vendor/bin/hw/android.hardware.composer.hwc3-service.drm' |sha256sum -c -
    trap 'echo "Hardware comparison stopped at line $LINENO" >&2' ERR
    [[ $(getconf PAGESIZE) == 16384 && $(uname -m) == aarch64 ]]
    [[ $(cat /sys/devices/system/cpu/possible) == 0-1 ]]
    dtbs=(/boot/*/*/s8003-j72t.dtb)
    matched=0
    for dtb in "${dtbs[@]}"; do
        [[ -f $dtb ]] || continue
        if [[ $(sha256sum "$dtb" | cut -d' ' -f1) == e7a0a0c4d77849ea73e15e35b755aec563d57eaa8ba56d6138c898f351189358 ]]; then
            matched=1
        fi
    done
    [[ $matched == 1 ]]
    hmb=/proc/device-tree/reserved-memory/nvme-hmb@0
    [[ -e $hmb/no-map && $(od -An -v -tx1 "$hmb/reg" | tr -d ' \n') == 000000087ee000000000000001200000 ]]
    [[ $(findmnt -no SOURCE /) =~ ^/dev/nvme0n[1-7]p3$ ]]
    echo "PASS Orchard DTB, live 18 MiB HMB, NVMe root and 16 KiB pages. Trial limits two CPUs to one."

    driver() {
        local name=$1 file=vendor/lib/modules/$1.ko
        [[ -d /sys/module/${name//-/_} && -s $file && ! -L $file ]]
        grep -Fxq "$name.ko" vendor/lib/modules/modules.load
        [[ $(modinfo -F vermagic "$file") == 7.3.0-rc1-j72t-android-dev16k\ * ]]
    }
    driver apple_z2
    touch_count=0
    for input in /sys/class/input/event*/device; do
        [[ $(basename "$(readlink -f "$input/device/driver/module")") == apple_z2 ]] || continue
        name=$(cat "$input/name")
        idc=vendor/usr/idc/${name//[^A-Za-z0-9_-]/_}.idc
        # Android PropertyMap treats carriage returns as whitespace.
        grep -Eq '^touch\.deviceType[[:space:]]*=[[:space:]]*touchScreen[[:space:]]*$' "$idc"
        grep -Eq '^touch\.orientationAware[[:space:]]*=[[:space:]]*1[[:space:]]*$' "$idc"
        ((++touch_count))
    done
    [[ $touch_count == 1 ]]
    driver powervr
    [[ $(basename "$(readlink -f /sys/class/drm/renderD128/device/driver)") == powervr ]]
    [[ $(basename "$(readlink -f /sys/class/drm/card1/device/driver)") == apple-adbe ]]
    grep -Fxq 1536x2048 /sys/class/drm/card1-eDP-1/modes
    grep -Fxq connected /sys/class/drm/card1-eDP-1/status
    if [[ $1 != --service && $1 != --adbe ]]; then grep -Fxq 'ro.hardware.vulkan=j72s' vendor/build.prop; fi
    [[ -s vendor/lib64/hw/vulkan.j72s.so ]]
    light=$(realpath /sys/class/backlight/20e200080.backlight)
    grep -aFq "${light%/*}" vendor/bin/hw/android.hardware.light-service.j72s
    echo "PASS touch IDC, panel, backlight, ADBE and PowerVR mapping"

    driver brcmfmac
    for fw in brcm/brcmfmac4355-pcie.apple,fearb.bin \
        apple/{aop-ipad6f-ext.bin,aop-ipad6f.bin,gfx-s8003.bin,j72t-fwstart.z2fw,s8000-smartio.bin,vxd-deva.bin}; do
        cmp "/usr/lib/firmware/$fw" "vendor/firmware/$fw"
    done
    echo "PASS seven firmware files match installed Omarchy byte for byte"
    driver snd-soc-cs42l81
    grep -Fq cs42l81 /proc/asound/pcm
    driver tsl2583
    for sensor in accel gyro pressure; do
        driver "apple_aop_$sensor"
        grep -Fxq "apple-aop-$sensor" /sys/bus/iio/devices/iio:device*/name
        grep -aFq "apple-aop-$sensor" vendor/bin/hw/android.hardware.sensors-service.j72s
    done
    [[ -r /sys/class/power_supply/battery/capacity && -r /sys/class/power_supply/lightning/online ]]
    echo "PASS Wi-Fi firmware, speaker codec, sensor drivers and power nodes. Inventory only."
fi
if [[ ${1:-} == --combined || ${1:-} == --fixed-composer || ${1:-} == --pvr-recovery || ${1:-} == --opaque-scanout || ${1:-} == --responsive || ${1:-} == --firmware || ${1:-} == --service || ${1:-} == --adbe ]]; then
    for file in vendor/apex/com.android.hardware.{gatekeeper.nonsecure,keymint.rust_nonsecure}.apex \
        vendor/etc/fstab.j72t vendor/etc/init/init.j72t.fs.rc vendor/bin/hw/android.hardware.power-service.j72t; do
        [[ -s $file && ! -L $file ]] || { echo "Missing $file"; exit 1; }
    done
    echo "PASS software security packages, power service and J72t filesystem configuration present"
else
    echo "This development vendor lacks the two software security packages. Do not boot it as-is."
fi
CHECK
