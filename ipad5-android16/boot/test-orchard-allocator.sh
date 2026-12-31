#!/usr/bin/env bash
# Isolate the packaged Android allocator on the J72t under Omarchy. No Binder access.
set -euo pipefail
variant=original
case ${1:-} in
    --renderengine) variant=renderengine; shift ;;
    --linear-vendor) variant=linear-vendor; shift ;;
    --linear-xrgb) variant=linear-xrgb; shift ;;
    --linear-fb) variant=linear-fb; shift ;;
    --linear-bgra) variant=linear-bgra; shift ;;
    --linear-padded) variant=linear-padded; shift ;;
    --linear-scanout) variant=linear-scanout; shift ;;
    --linear-image) variant=linear; shift ;;
    --shared) variant=shared; shift ;;
    --gralloc-ipc) variant=ipc; shift ;;
    --adbe-buffers) variant=adbe; shift ;;
    --gralloc-roundtrip) variant=roundtrip; shift ;;
    --packaged-size) variant=packaged; shift ;;
    --allocator-size) variant=allocation; shift ;;
    --panel-size) variant=panel; shift ;;
    --pvr-bo) variant=pvrbo; shift ;;
    --export) variant=export; shift ;;
    --loader) variant=loader; shift ;;
    --shader) variant=shader; shift ;;
    --sync) variant=sync; shift ;;
    --offscreen) variant=offscreen; shift ;;
    --vulkan) variant=vulkan; shift ;;
    --fixed-composer) variant=fixed; shift ;;
esac
[[ $# == 1 ]] || { echo "Usage: $0 [--fixed-composer|--linear-image|--linear-vendor|--linear-xrgb|--linear-fb|--linear-bgra|--linear-padded|--linear-scanout|--renderengine|--vulkan|--offscreen|--sync|--shader|--loader|--shared|--export|--pvr-bo|--panel-size|--allocator-size|--packaged-size|--gralloc-roundtrip|--gralloc-ipc|--adbe-buffers] TRUSTED_INIT_PROBE" >&2; exit 2; }
probe=$(realpath -e "$1")
candidate=
if [[ ${J72T_TEST_VENDOR:-} == staged-tablet321 ]]; then
    [[ $variant == adbe ]]
    candidate=staged-tablet321
elif [[ ${J72T_TEST_VENDOR:-} == staged-adbe ]]; then
    [[ $variant == roundtrip || $variant == ipc || $variant == adbe ]]
    candidate=staged-adbe
elif [[ $variant == adbe ]]; then
    echo "Use staged-adbe or staged-tablet321 images for this test" >&2
    exit 2
elif [[ ${J72T_TEST_VENDOR:-} == staged-xrgb ]]; then
    [[ $variant == linear-vendor ]]
    candidate=staged-xrgb
elif [[ ${J72T_TEST_VENDOR:-} == staged-pvr ]]; then
    [[ $variant != linear-vendor ]]
    [[ $variant == packaged || $variant == roundtrip || $variant == ipc || $variant == loader || $variant == renderengine || $variant == linear* ]]
    candidate=staged-pvr
elif [[ $variant == linear* && $variant != linear-vendor ]]; then
    echo "Linear image test requires J72T_TEST_VENDOR=staged-pvr" >&2
    exit 2
elif [[ $variant == linear-vendor || $variant == packaged || $variant == roundtrip || $variant == ipc ]]; then
    candidate=$(realpath -e "${J72T_TEST_VENDOR:?supply a temporary copy of the experimental vendor image}")
    [[ -f $candidate && $(stat -c %s "$candidate") == 100663296 ]]
    [[ $(findmnt -n -o FSTYPE -T "$candidate") == tmpfs ]]
fi
sudo -n unshare --mount --propagation private --net --ipc --pid --fork --kill-child bash -se -- "$probe" "$variant" "$candidate" <<'TEST'
set -euo pipefail
umask 077
ulimit -c 0
test "$(findmnt -n -o FSTYPE -T /tmp)" = tmpfs
case "$2" in
    original) vendor=1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d ;;
    fixed|linear-vendor|linear-xrgb|linear-fb|linear-bgra|linear-padded|linear-scanout|linear|renderengine|vulkan|offscreen|sync|shader|loader|shared|export|pvrbo|panel|allocation|packaged|roundtrip|ipc|adbe) vendor=98d32674324b52833557a7c9eb48f31edde54a80555ca445e74f4362b4d24ab3 ;;
    *) exit 2 ;;
esac
if [[ $3 == staged-xrgb ]]; then
    vendor=b08b039adb67ec17082dc88ae8640cdb11ac550eb67e8cf55c7fd07880af7a31
elif [[ $3 == staged-pvr ]]; then
    vendor=5584243cb3a261ca2e71c10063d1681e9a9adf1c645f4507d2d05697a2e3238a
fi
system_pin=5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae
if [[ $3 == staged-tablet321 ]]; then
    system_pin=7158b7019d01b9c8684a20b19664f1162bb77652cc158324b492270d4560a774
    vendor=2e13bba179650c3f809623f92626dacf99a08cb11f9061a05b541cde79e2d1ae
    cd "/j72t-android-stage-${system_pin:0:8}-${vendor:0:8}"
elif [[ $3 == staged-adbe ]]; then
    system_pin=ef78dcf8b103b7d1103d892acce0c7a4e282a580db9ecb6eb2df3b2dbb8eb969
    vendor=8aefed483b76bc23e75d1df80025a9ee9fb39cc7c013a138c6b5a1ce38debbad
    cd "/j72t-android-stage-${system_pin:0:8}"
else
    cd "/j72t-android-stage-5a8935f7-${vendor:0:8}"
fi
test "$(stat -c '%u:%a' .)" = 0:700
test "$(tr '\0' '\n' </proc/device-tree/compatible|head -2)" = $'apple,j72t\napple,s8003'
for image in system.img vendor.img; do
 [[ -f $image && ! -L $image && $(stat -c '%u:%a' "$image") == 0:400 ]]
done
[[ $(basename "$(readlink -f /sys/class/drm/card1/device/driver)") == apple-adbe ]]
[[ $(basename "$(readlink -f /sys/class/drm/renderD128/device/driver)") == powervr ]]
sha256sum -c - <<SUMS
$system_pin  system.img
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
candidate_pin=5584243cb3a261ca2e71c10063d1681e9a9adf1c645f4507d2d05697a2e3238a
allocator_pin=45cd687d1794ad4f5b971558883d5b805526952606b4ae26bb843f981e734dba
if [[ $2 == linear-vendor ]]; then
    candidate_pin=b08b039adb67ec17082dc88ae8640cdb11ac550eb67e8cf55c7fd07880af7a31
    allocator_pin=0c50872d79cde53217ab7d2f3bf4b7e727d0a54b232e06ee69838a1281ec71b0
fi
attach system.img "$root"
if [[ $3 == staged-adbe || $3 == staged-tablet321 ]]; then
    allocator_pin=56d08ffbb9427607b9da0586e6e608f5cda6abe6ea918780d2f1fd54d9e555cd
    attach vendor.img "$root/vendor"
elif [[ $3 == staged-pvr || $3 == staged-xrgb ]]; then
    attach vendor.img "$root/vendor"
elif [[ $2 == linear-vendor || $2 == packaged || $2 == roundtrip || $2 == ipc ]]; then
    # Copy into root-owned scratch before verification to prevent later changes.
    head -c 100663296 "$3" > "$dir/vendor.img"
    chmod 0400 "$dir/vendor.img"
    echo "$candidate_pin  $dir/vendor.img" |sha256sum -c -
    attach "$dir/vendor.img" "$root/vendor"
else
    attach vendor.img "$root/vendor"
fi
if [[ -n $3 ]]; then
    echo "$allocator_pin  $root/vendor/lib64/libminigbm_gralloc.so" |sha256sum -c -
fi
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
if [[ $2 == adbe ]]; then
    actual=$(sha256sum "$root/data/allocator-init")
    actual=${actual%% *}
    case "$actual" in
        26abcd64cc0ea85de27e02074857ab805e4e11450d63541ee04dd0bee62536ff|3bc6b57954f5134f436d0ab3cb4f08bada94d388818b80fc344bf4ded18b890d) pin=$actual ;;
        *) echo "Unrecognized ADBE probe" >&2; exit 1 ;;
    esac
elif [[ $2 == ipc ]]; then
    if [[ $3 == staged-adbe ]]; then
        pin=ca2bddf528e77f6c47d43089b3a4cb115d5eaa7256d2e457b8edec5e5069c057
    else
        pin=74cf386e9fc240b7685203333c26ebe13e43731595d9c0d1e4e51c3204f03544
    fi
    lib=/apex/com.android.runtime/lib64/bionic:/system/lib64:/vendor/lib64
elif [[ $2 == roundtrip ]]; then
    pin=c75dfbd5b8a3a3b6d98f61b3e7326127b8038e0fd4bd7ac8ef51060f79c260fc
elif [[ $2 != original && $2 != fixed ]]; then
    pin=7c323cc9708329dda888a5cbc7cea4759925781e6a0261b4ca9e8233120ce3ee
    if [[ $2 == linear-vendor ]]; then
        pin=f92f9231ab73c51921838cc334054afac77481bf8f4e096263096c5b5cb189d4
    elif [[ $2 == linear-xrgb ]]; then
        pin=d8e931e4a4f45cfa14fa51696996f0d695be68beb917a78ff816cf757b31ff26
    elif [[ $2 == linear-fb ]]; then
        pin=ee0ead4a401a72bd6de0040af89c420bf476624618d000d8c8675079ba5e4d47
    elif [[ $2 == linear-bgra ]]; then
        pin=5cf5153e8eb189e87f0cd042bd07c5b1c6ddd11d2145b49c076647b803cfc4b4
    elif [[ $2 == linear-padded ]]; then
        pin=ada4c878c74c3b7eda04bdf161a279e6e858007e8011a8782356826447c2ff90
    elif [[ $2 == linear-scanout ]]; then
        pin=37b9f6706442edacd2c9ebcb0dad078b01034583e9d32344216279bff3d3a48c
    elif [[ $2 == linear ]]; then
        pin=dd1e45eccc0d90229256010b229e52959b05d1485075fbbe3cba42bd79cd5187
    elif [[ $2 == renderengine ]]; then
        pin=7da8515c3400f4dc9e3a62828f73e9ffb3625fac050168a7b260e891b7a13a7f
    elif [[ $2 == packaged ]]; then
        pin=26ae8da3353261d6dcdf00007c4164ae65e97c3eadd610e3d379a26e45d0b92a
    elif [[ $2 == allocation ]]; then
        pin=421205bd6ce623ccbadeb82f3dd033394703798aafa7cc48e42536509691c662
    elif [[ $2 == panel ]]; then
        pin=2cde2218fc3f4726a047d95f8f3fa724f54a6a34cadd372648c6122e781ead5d
    elif [[ $2 == pvrbo ]]; then
        pin=5aad4605885fb2da0936b9866d3185ec551d78a87026c6f303ca0b3002285b26
    elif [[ $2 == export ]]; then
        pin=4e6510ca3662e4a5a1e17f1cc98abf18b5b27d51c44929ba065647bd802333ad
    elif [[ $2 == shared ]]; then
        pin=5ed5b3f60127d4c5eb8ea9a1846658fbe0192270598951138d880f8f4a4cc431
    elif [[ $2 == loader ]]; then
        pin=add0351f65db340c592b25834f62a3583cf1b861a6920256590ec5f158555e61
    elif [[ $2 == shader ]]; then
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
if [[ $2 == linear* || $2 == renderengine || $2 == loader || $2 == shared || $2 == export || $2 == pvrbo || $2 == panel || $2 == allocation || $2 == packaged ]]; then
    # Bionic's read-only pre-split property area, scoped to the private
    # /dev tmpfs. Supply only the loader selector. No property daemon.
    lib=/apex/com.android.runtime/lib64/bionic:/system/lib64:/vendor/lib64:/vendor/lib64/hw
    for selector in missing staged; do
        python3 - "$root" "$selector" <<'PY'
import struct, sys
from pathlib import Path
root = Path(sys.argv[1])
key = b"ro.hardware.vulkan"
values = [s.split(b"=", 1)[1] for s in (root / "vendor/build.prop").read_bytes().splitlines()
          if s.startswith(key + b"=")]
if values != [b"j72s"]:
    raise SystemExit("Unexpected Vulkan property")
value = values[0] if sys.argv[2] == "staged" else b"missing_probe"
area = bytearray(128 * 1024)
base = 128
parent, pos = 0, 112
for token in key.split(b"."):
    struct.pack_into("<I", area, base + parent + 16, pos)
    struct.pack_into("<I", area, base + pos, len(token))
    start = base + pos + 20
    area[start:start+len(token)] = token
    parent, pos = pos, (pos + 20 + len(token) + 4) & ~3
struct.pack_into("<I", area, base + parent + 4, pos)
struct.pack_into("<I92s", area, base + pos, len(value) << 24, value)
area[base + pos + 96:base + pos + 96 + len(key)] = key
struct.pack_into("<4I", area, 0, (pos + 96 + len(key) + 4) & ~3, 1, 0x504f5250, 0xfc6ed0ab)
path = root / "dev/__properties__"
with path.open("xb") as out:
    out.write(area)
path.chmod(0o444)
PY
        LD_LIBRARY_PATH="$lib" timeout -k 1 10 setpriv --no-new-privs chroot --userspec=65534:65534 --groups="$groups" "$root" /system/bin/linker64 /data/allocator-init >"$dir/result"
        if [[ $selector == missing ]]; then
            grep -Fx 'PASS missing driver refused' "$dir/result"
        else
            grep -Fx 'PASS Android loader selected staged PowerVR HAL' "$dir/result"
            if [[ $2 == renderengine ]]; then
                grep -Fx 'PASS RenderEngine unprotected Vulkan device and queue' "$dir/result"
            elif [[ $2 == linear* || $2 == panel || $2 == allocation || $2 == packaged ]]; then
                grep -Fx 'PASS full grid 1536x2048 3145728 pixels' "$dir/result"
            else
                grep -Fx 'PASS vertex and fragment shaders clipped grid 4096 pixels' "$dir/result"
            fi
            grep -Fx 'PASS Android Vulkan sync fd export import and queue wait' "$dir/result"
            if [[ $2 == linear-vendor || $2 == linear-fb || $2 == linear-xrgb ]]; then
                grep -Fx 'PASS ADBE registered and released PowerVR framebuffer' "$dir/result"
            fi
            if [[ $2 == linear* ]]; then
                grep -Fx 'PASS rendered directly into minigbm linear Vulkan image' "$dir/result"
            fi
            if [[ $2 == linear* || $2 == shared || $2 == export || $2 == pvrbo || $2 == panel || $2 == allocation || $2 == packaged ]]; then
                grep -Fx 'PASS Android minigbm ADBE DMA-BUF Vulkan readback' "$dir/result"
            fi
        fi
        rm -- "$root/dev/__properties__"
    done
    exit 0
fi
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
elif [[ $2 == adbe ]]; then
    # A successful XR24 control alone must never pass the native-format gate.
    grep -Fx 'ADBE native AR24 rejected 3/3 EINVAL' "$dir/result" || :
    grep -Fx 'ADBE native AR24 registered 3/3' "$dir/result"
    grep -Fx 'PASS ADBE RGBA imports 128x128 1233x48 1233x128 released' "$dir/result"
    grep -Fx 'PASS SystemUI 1536x48 import and three simultaneous ADBE 1536x2048 framebuffers released' "$dir/result"
elif [[ $2 == ipc ]]; then
    if [[ $3 == staged-adbe ]]; then
        grep -Fx 'PASS portrait retained through 8 replacements and final release' "$dir/result"
        grep -Fx 'PASS Binder RPC 1536x48 128x128 1233x48 1233x128 RGBA row guards' "$dir/result"
    fi
    grep -Fx 'PASS two-process Android Binder RPC RGBA BGRA 3145728 pixels each' "$dir/result"
elif [[ $2 == roundtrip ]]; then
    grep -Fx 'PASS gralloc RGBA and BGRA metadata clone release reimport 3145728 pixels each' "$dir/result"
else
    grep -Fx DRIVER_INITIALIZED "$dir/result"
fi
TEST
