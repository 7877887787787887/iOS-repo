#!/usr/bin/env bash
# Disposable QEMU storage fixture. Never use this initrd on the tablet.
set -euo pipefail
umask 077
[[ $# == 6 || $# == 7 ]] || { echo "usage: $0 Image initrd system.img vm-vendor.img new-workdir vm-surfaceflinger [libandroid_servers.so]" >&2; exit 2; }
engine=$(realpath "$6")
services=()
if [[ $# == 7 ]]; then
    library=$(realpath -e "$7")
    services+=("$library")
fi
here=$(realpath "$(dirname "$0")")
if [[ ${J72T_VM_STAGE_ONLY:-0} != 1 ]]; then
    # A locally unpacked Ubuntu QEMU may find its shared libraries but
    # miss the display module. Some versions exit 0 for unknown -device help.
    qemu=$(realpath -e "$(command -v qemu-system-aarch64)")
    modules=$(dirname "$qemu")/../lib/x86_64-linux-gnu/qemu
    if [[ -z ${QEMU_MODULE_DIR:-} && -f $modules/hw-display-virtio-gpu.so ]]; then
        export QEMU_MODULE_DIR="$(realpath -e "$modules")"
    fi
    if ! "$qemu" -device virtio-gpu-device,help | grep -Fx 'virtio-gpu-device options:' >/dev/null; then
        echo 'Missing VirtIO GPU. Check QEMU_MODULE_DIR and the matching qemu-system-common package.' >&2
        exit 1
    fi
fi
kernel=$(realpath "$1")
profile=${J72T_VM_PROFILE:-baseline}
folder=j72t-android-paired
case "$profile" in
    baseline) ;;
    previews-off|startup-previews-off|home-trial)
        [[ $# == 6 ]] || { echo 'Use the precompiled system with its own PSI library' >&2; exit 2; }
        [[ -f ${OUT_DIR:-out-j72t}/target/product/j72t-port/system/framework/framework-res.apk ]] ||
            { echo 'Run previews-off in the J72t AOSP root' >&2; exit 2; }
        aosp=$PWD
        if [[ $profile != previews-off ]]; then
            folder=j72t-android
        fi
        ;;
    *) echo "Unrecognized VM profile: $profile" >&2; exit 2 ;;
esac
product=$(realpath "$(dirname "$0")/../j72t-ui-product")
initrd=$(realpath "$2")
system=$(realpath "$3")
vendor=$(realpath "$4")
mkdir -m700 "$5"
cd "$5"
mkdir stage
cd stage
if [[ $folder == j72t-android ]]; then
    echo "8f4b35c13cb29a4141ba1360796276a85b874d7ca87959f0c865ea4d600b3313  $kernel" | sha256sum -c -
    # Check the exact bound ramdisk before unpacking. Use this copy throughout.
    cp "$initrd" ../bound.initrd
    echo "4f1aede4a689167d633cd312ce1ee4fb2ee5059e92d3911f68e642487b794775  ../bound.initrd" | sha256sum -c -
    initrd=../bound.initrd
fi
if [[ -n ${J72T_VM_RESUME_IMAGE:-} ]]; then
    [[ $profile == home-trial ]]
    kernel=$(realpath -e "$J72T_VM_RESUME_IMAGE")
    grep -aFq 'J72t VM preserving VirtIO 2D resources' "$kernel"
    python3 - "$kernel" <<'PY'
import hashlib, sys, zlib
from pathlib import Path
data = Path(sys.argv[1]).read_bytes()
if data[56:60] != b"ARM\x64":
    raise SystemExit("Expected ARM64 VM Image")
start = data.index(b'IKCFG_ST\x1f\x8b') + 8
config = zlib.decompress(data[start:], 31)
if hashlib.sha256(config).hexdigest() != '35f9209d3153cee3ab1a1909515db9d392d3383ef1905de99f1bd5abaaa5e2de':
    raise SystemExit("Unexpected resume kernel configuration")
print("Local VM resume kernel", hashlib.sha256(data).hexdigest())
PY
fi
gzip -dc "$initrd" | cpio --quiet -idm --no-absolute-filenames
test -x init
test -d debug_ramdisk && test -d second_stage_resources
cmp fstab.j72t "$product/fstab.j72t"
if [[ $folder == j72t-android ]]; then
    cmp j72t-preinit "$here/j72t-preinit"
    cmp restore-volatile "$here/restore-volatile"
    rm -- ../bound.initrd omarchy.uuid.sha256 storage/nvme-core.ko storage/nvme.ko
    rmdir storage
fi
if [[ ${J72T_VM_FRESH_DATA:-0} == 1 ]]; then
    [[ $profile == home-trial && -d templates && ! -L templates ]]
    python3 -B "$here/pack-volatile.py" fresh-templates
    mv -T templates ../archived-templates
    mv -T fresh-templates templates
fi
pair=$PWD/backing/$folder
mkdir -p "$pair"
cp --reflink=auto "$system" "$pair/system.img"
cp --reflink=auto "$vendor" "$pair/vendor.img"
echo "d91efc793f3c301b54b7153c2cb744092a8783fe48d1076f1c43211ebfcdfae9  $pair/vendor.img" | sha256sum -c -
if [[ $profile != baseline ]]; then
    if [[ $folder == j72t-android ]]; then
        bash "$here/stage-vm-surfaceflinger.sh" "$engine" --startup
    else
        # This version already includes the VM SurfaceFlinger and precompiled apps.
        echo "1708fe15a5b45795ecb2ada3fcacf809a7668b86e93d27bf054e40630d431c08  $pair/system.img" | sha256sum -c -
        echo "9d703d3846e8ec4f541b119265ae4f1c42fa6c814ddea78bb2381e0286079765  $engine" | sha256sum -c -
        debugfs -R 'cat /system/bin/surfaceflinger' "$pair/system.img" | cmp - "$engine"
    fi
    overlay_dir=$(realpath ..)/vm-overlays
    (cd "$aosp"; bash "$here/build-vm-overlays.sh" "$pair/vendor.img" "$overlay_dir" "$profile")
    mv "$overlay_dir/vendor.img" "$pair/vendor.img"
    [[ ! -L SwiftShader.ini ]]
    printf '[Processor]\nThreadCount=1\n' > SwiftShader.ini
else
    bash "$here/stage-vm-surfaceflinger.sh" "$engine" "${services[@]}"
fi
[[ ! -L images.sha256 && ! -d images.sha256 ]]
manifest=$(mktemp ./vm-images-XXXXXXXX)
(cd "$pair"; sha256sum system.img vendor.img) > "$manifest"
chmod 0400 "$manifest"
mv -T "$manifest" images.sha256
bash "$here/make-vm-init.sh" "$folder"
chmod 755 vm-init
if [[ $folder == j72t-android ]]; then
    rm -- j72t-preinit
fi
printf '%s\n' "$profile" > ../vm-profile
if [[ ${J72T_VM_STAGE_ONLY:-0} == 1 ]]; then
    (cd "$pair"; sha256sum -c ../../images.sha256)
    echo "Verified VM staging directory at $PWD"
    exit 0
fi
find . -print0 | cpio --null -o -H newc --owner=0:0 >../android.cpio
cd ..
machine=virt,gic-version=3
args="arm64.nomops nokaslr rdinit=/vm-init androidboot.hardware=j72t androidboot.fstab_suffix=j72t printk.devkmsg=on panic=0"
if [[ $folder == j72t-android ]]; then
    # The archive profiles use the QEMU-only IDs from stage-vm-audio.py.
    args+=" androidboot.audio.tinyalsa.simulate_input=true androidboot.audio.tinyalsa.ignore_output=true"
fi
devices=(-cpu max -accel tcg,thread=multi,tb-size=512 -m 6144 -smp 4
    -nodefaults -display none -nic none -kernel "$kernel"
    -global virtio-mmio.force-legacy=false -device virtio-gpu-device,xres=1536,yres=2048
    -device virtio-keyboard-device -device virtio-tablet-device)
# Only the emulator's generated power key needs this property. Without it
# the guest can enter suspend-to-idle with no source for a wake interrupt.
"$qemu" -machine "$machine,dumpdtb=guest.dtb" "${devices[@]}"
test "$(fdtget -t u guest.dtb /gpio-keys/poweroff linux,code)" = 116
fdtput guest.dtb /gpio-keys/poweroff wakeup-source
fdtget -p guest.dtb /gpio-keys/poweroff | grep -Fx wakeup-source
monitors=(-monitor unix:android.sock,server=on,wait=off)
if [[ ${J72T_VM_QMP:-0} == 1 ]]; then
    [[ $profile == home-trial ]]
    monitors+=(-qmp unix:input.sock,server=on,wait=off)
fi
exec "$qemu" -machine "$machine" "${devices[@]}" -dtb guest.dtb -initrd android.cpio \
    -append "$args" "${monitors[@]}" -no-reboot -no-shutdown -daemonize -pidfile android.pid
