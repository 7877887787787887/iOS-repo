#!/usr/bin/env bash
# Isolate the packaged Android allocator on the J72t under Omarchy. No Binder access.
set -euo pipefail
variant=original
case ${1:-} in
    --shader) variant=shader; shift ;;
    --sync) variant=sync; shift ;;
    --offscreen) variant=offscreen; shift ;;
    --vulkan) variant=vulkan; shift ;;
    --fixed-composer) variant=fixed; shift ;;
esac
[[ $# == 1 ]] || { echo "Usage: $0 [--fixed-composer|--vulkan|--offscreen|--sync|--shader] TRUSTED_INIT_PROBE" >&2; exit 2; }
probe=$(realpath -e "$1")
sudo -n unshare --mount --propagation private --net --ipc --pid --fork --kill-child bash -se -- "$probe" "$variant" <<'TEST'
set -euo pipefail
umask 077
ulimit -c 0
test "$(findmnt -n -o FSTYPE -T /tmp)" = tmpfs
case "$2" in
    original) vendor=1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d ;;
    fixed|vulkan|offscreen|sync|shader) vendor=98d32674324b52833557a7c9eb48f31edde54a80555ca445e74f4362b4d24ab3 ;;
    *) exit 2 ;;
esac
cd "/j72t-android-stage-5a8935f7-${vendor:0:8}"
test "$(stat -c '%u:%a' .)" = 0:700
test "$(tr '\0' '\n' </proc/device-tree/compatible|head -2)" = $'apple,j72t\napple,s8003'
for image in system.img vendor.img; do
 [[ -f $image && ! -L $image && $(stat -c '%u:%a' "$image") == 0:400 ]]
done
[[ $(basename "$(readlink -f /sys/class/drm/card1/device/driver)") == apple-adbe ]]
[[ $(basename "$(readlink -f /sys/class/drm/renderD128/device/driver)") == powervr ]]
sha256sum -c - <<SUMS
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
$vendor  vendor.img
SUMS
dir=$(mktemp -d /tmp/j72t-real.XXXXXXXX)
root=$dir/root
mkdir "$root"
devs=()
cleanup(){
 cd /
 if mountpoint -q "$root";then umount -R "$root";fi
 for ((i=${#devs[@]}-1;i>=0;i--));do losetup -d "${devs[i]}";done
 if [[ "$dir" =~ ^/tmp/j72t-real\.[a-zA-Z0-9]{8}$ ]];then rm -rf --one-file-system "$dir";fi
}
trap cleanup EXIT
attach(){
 local dev
 dev=$(losetup --read-only --find --show "$1")
 devs+=("$dev")
 test "$(blockdev --getro "$dev")" = 1
 mount -t ext4 -o ro,noload,nodev,nosuid "$dev" "$2"
 findmnt -n -o SOURCE,FSTYPE,OPTIONS "$2"
}
attach system.img "$root"
attach vendor.img "$root/vendor"
mount -t tmpfs -o size=2m,nodev,nosuid tmpfs "$root/apex"
mount -t proc -o nosuid,nodev,noexec,ro proc "$root/proc"
mount -t tmpfs -o size=1m,nosuid,noexec tmpfs "$root/dev"
for node in null zero random urandom;do touch "$root/dev/$node";mount --bind "/dev/$node" "$root/dev/$node";done
src=$root/system/apex/com.android.runtime.apex
apex=com.android.runtime
 python3 - "$src" "$dir/runtime.img" <<'PY'
import sys,zipfile,shutil,io
z=zipfile.ZipFile(sys.argv[1])
if "original_apex" in z.namelist():z=zipfile.ZipFile(io.BytesIO(z.read("original_apex")))
with  z.open("apex_payload.img") as src,open(sys.argv[2],"xb") as dest:shutil.copyfileobj(src,dest)
PY
 mkdir "$root/apex/$apex"
 attach "$dir/runtime.img" "$root/apex/$apex"
lib=/apex/com.android.runtime/lib64/bionic:/vendor/lib64:/system/lib64
# Use only the pinned driver probe. No service startup, abort control, or Binder node.
mount -t tmpfs -o size=1m,nodev,nosuid tmpfs "$root/data"
chmod 755 "$root/data" "$root/dev" "$root/apex"
test -f "$1"
test "$(stat -c %s "$1")" -lt 1048576
install -m 0555 "$1" "$root/data/allocator-init"
pin=697884b56951755b9fb5ff7047b43392a1d979369a3f926b2e79a0130624e78c
if [[ $2 == vulkan || $2 == offscreen || $2 == sync || $2 == shader ]]; then
    pin=7c323cc9708329dda888a5cbc7cea4759925781e6a0261b4ca9e8233120ce3ee
    if [[ $2 == shader ]]; then
        pin=cb1597c5695381dffaee0e7317e0fdf24a3bed25b93e7870a3db7bf713912a75
    elif [[ $2 == sync ]]; then
        pin=5a8f6b3810bf7519b3f55d87aad983dcfb6dc09619d95285f2af0bd5feca5e44
    elif [[ $2 == offscreen ]]; then
        pin=80b175776d7ee6f8c7743549e0f6fc7776a74b0a0dc2048078cdeb007e605264
    fi
    # Reproduce the existing opt-in in this disposable process only.
    grep -Fxq '    export PVR_I_WANT_A_BROKEN_VULKAN_DRIVER 1' "$root/vendor/etc/init/init.j72s.modules.rc"
    export PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=1
    mount -t sysfs -o ro,nodev,nosuid,noexec sysfs "$root/sys"
fi
echo "$pin  $root/data/allocator-init" |sha256sum -c -
mkdir -m 755 "$root/dev/dri"
for name in card1 renderD128; do
    test -c "/dev/dri/$name"
    touch "$root/dev/dri/$name"
    mount --bind "/dev/dri/$name" "$root/dev/dri/$name"
done
groups=$(stat -c %g /dev/dri/card1),$(stat -c %g /dev/dri/renderD128)
LD_LIBRARY_PATH="$lib" timeout -k 1 5 setpriv --no-new-privs chroot \
    --userspec=65534:65534 --groups="$groups" "$root" /system/bin/linker64 /data/allocator-init >"$dir/result"
if [[ $2 == vulkan || $2 == offscreen || $2 == sync || $2 == shader ]]; then
    grep -F 'Android Vulkan device PowerVR' "$dir/result"
    if [[ $2 == shader ]]; then
        grep -Fx 'PASS vertex and fragment shaders clipped grid 4096 pixels' "$dir/result"
    elif [[ $2 == sync ]]; then
        grep -Fx 'PASS Android Vulkan sync fd export import and queue wait' "$dir/result"
    elif [[ $2 == offscreen ]]; then
        grep -Fx 'PASS offscreen RGBA 4096 pixels' "$dir/result"
    fi
else
    grep -Fx DRIVER_INITIALIZED "$dir/result"
fi
TEST
