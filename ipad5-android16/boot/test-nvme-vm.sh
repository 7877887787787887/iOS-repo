#!/usr/bin/env bash
# Desktop-only J72t first-stage test. Never pass a host device to QEMU.
set -euo pipefail
umask 077
duration=125
if [[ ${1:-} == --extended ]]; then duration=360; shift; fi
display=none
skip_animation=0
cpus=1
tablet=0
home_apk=
compat=0
framework_args=()
if [[ ${1:-} == --probe-home-framework || ${1:-} == --probe-home-performance ||
      ${1:-} == --probe-home-edge || ${1:-} == --probe-home-display || ${1:-} == --probe-home-roles ||
      ${1:-} == --probe-home-users || ${1:-} == --probe-home-window || ${1:-} == --probe-home-blur ]]; then
    [[ $# == 7 ]] || { echo "Usage: $1 BUILD_DIR APK WORK TIMER VM_SYSTEM VM_VENDOR" >&2; exit 2; }
    framework_args=("$(realpath "$2")")
    case $1 in
        --probe-home-performance) framework_args+=(--performance) ;;
        --probe-home-edge) framework_args+=(--performance --edge) ;;
        --probe-home-display) framework_args+=(--performance --edge --display) ;;
        --probe-home-roles) framework_args+=(--performance --edge --display --roles) ;;
        --probe-home-users) framework_args+=(--performance --edge --display --roles --users) ;;
        --probe-home-window) framework_args+=(--performance --edge --display --roles --users --window) ;;
        --probe-home-blur) framework_args+=(--performance --edge --display --roles --users --window --blur) ;;
    esac
    shift 2
    set -- --probe-home-compat "$@"
fi
if [[ ${1:-} == --probe-home || ${1:-} == --probe-home-compat ]]; then
    if [[ $1 == --probe-home-compat ]]; then compat=1; fi
    [[ $# == 6 ]] || { echo "Usage: --probe-home APK WORK TIMER VM_SYSTEM VM_VENDOR" >&2; exit 2; }
    home_apk=$(realpath "$2")
    [[ -f $home_apk ]] || exit 2
    echo "1bb1ad1cdfeeadd6d267b4e61b16e56adc1524b83caca74f71566a06f79c6c73  $home_apk" | sha256sum -c -
    shift 2
    set -- --virtio-tablet "$@"
fi
cpu_args=(-cpu max)
system_pin=ca1bb8e04a178e67cac789bc23d33adb0d2cfe9d101ec13eef1c2f6a2b40ec7f
if [[ ${1:-} == --vkms ]]; then
    display=vkms
    shift
elif [[ ${1:-} == --virtio ]]; then
    display=virtio
    if [[ $duration == 360 ]]; then duration=480; fi
    shift
elif [[ ${1:-} == --virtio-smp || ${1:-} == --virtio-aot || ${1:-} == --virtio-tablet ]]; then
    # Only the synthetic QEMU board provides PSCI here. The physical
    # spin-table and its recovery command line are unchanged.
    display=virtio
    skip_animation=1
    cpus=4
    cpu_args=(-cpu max,sve=off -accel tcg,thread=multi,tb-size=512)
    duration=600
    if [[ $1 == --virtio-aot ]]; then
        system_pin=541cb818823a5c419df2347f2ce168e317dbb0b1664b7ca445cebfb1102d61cb
    elif [[ $1 == --virtio-tablet ]]; then
        tablet=1
        system_pin=1918dd36aaefca22bd4c1305b5fdb45a2749aec02d1b1c1a321be7d73213af94
    fi
    shift
elif [[ ${1:-} == --virtio-static ]]; then
    display=virtio
    skip_animation=1
    duration=780
    shift
fi
b=$(cd "$(dirname "$0")" && pwd)
work=$(realpath "${1:?candidate workspace}")
timer=$(realpath "${2:?development timer kernel}")
paired=
[[ $# -le 4 ]] || exit 2
reference=
check_composer=0
if [[ $# -ge 3 ]]; then
    paired=$(realpath "$3")
    [[ -f $paired && ${paired##*/} == system.img ]] || exit 2
    echo "$system_pin  $paired" | sha256sum -c -
fi
if [[ $# == 4 ]]; then
    reference=$(realpath "$4")
    [[ -f $reference && ${reference##*/} == vendor.img ]] || exit 2
    pin=8f7e7fc82543989e90bf8b1c3e17b498dd9bda9134dd2a6d73cd7e06de5676ff
    if [[ -f ${reference%/*}/VM-ONLY.txt ]]; then
        [[ $display != none ]] || exit 2
        check_composer=1
        pin=8074166ec9d00d29901ca3a686ed9c3b2c232a614039962205166c3eb18e73aa
        if [[ $display == virtio ]]; then
            pin=33087fa4b4f00e248a38c9c9c0a6557be9cf01b8e423ef69a60d64ff595226bb
            if [[ $skip_animation == 1 ]]; then
                pin=d8115f9c66dc4010a268be1a7516d5005fdc74de0e65fa0210cb3c90d3a19459
                if [[ $tablet == 1 ]]; then
                    pin=d45990f2208d12a1163da4760fbaa877887e41a77ec541a61419d7ac0766e02a
                fi
            fi
        fi
    fi
    echo "$pin  $reference" | sha256sum -c -
fi
if [[ $display == virtio && $check_composer != 1 ]]; then
    echo "VirtIO requires paired system and VM-only vendor images" >&2
    exit 2
fi
if [[ $skip_animation == 1 ]]; then
    debugfs -R 'cat /build.prop' "$reference" | grep -Fx debug.sf.nobootanimation=1
fi
src=$work/candidate/src
out=$work/candidate/build
e=$work/export
base=$(dirname "$work")
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
export PATH="$base/aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:$PATH"
for file in "$timer" "$work/ramdisk-v4/initrd" "$e"/{system,vendor}.img; do
    test -f "$file" && test ! -L "$file" || exit 1
done
sha256sum -c - <<SUMS
e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8  $timer
8ab1dfbf704e6d3489b6535e8e335e5bb2a6b74ac6ffd402c961b66520409533  $work/ramdisk-v4/initrd
b00be207923112ef891210ee88986092c7e94b3241b5084bdebfc3b30b925aac  $e/system.img
e2f7e9b6103d11d489d94bb997e3f0954edea4d3cea939b1433c85ad96b2ffa7  $e/vendor.img
SUMS
scratch=$work
if [[ $cpus == 4 ]]; then
    scratch=/dev/shm
    [[ $(df -B1 --output=avail "$scratch" | tail -1) -ge 4294967296 ]] || {
        echo "Need 4 GiB free in /dev/shm for guest RAM and synthetic NVMe" >&2
        exit 1
    }
fi
tmp=$(mktemp -d "$scratch/nvme-vm-XXXXXXXX")
echo "$tmp"
cd "$tmp"
memory=$(mktemp /dev/shm/j72-ram-XXXXXXXX)
trap 'rm -f -- "$memory" "$tmp"/disk{1..7} "$tmp"/fs/j72t-android/{system,vendor}.img' EXIT
mkdir -p pci
ln -sf "$src/drivers/pci/controller/pci-host-generic.c" pci/pci-host-generic.c
printf 'obj-m := pci-host-generic.o\nccflags-y := -I%s/drivers/pci/controller\n' "$src" > pci/Makefile
make -s -C "$src" O="$out" M="$PWD/pci" modules
modinfo pci/pci-host-generic.ko | head
mkdir -p fs/j72t-android extra
if [[ $display == vkms ]]; then
    cp -a "$src/drivers/gpu/drm/vkms" vkms
    make -s -C "$src" O="$out" M="$PWD/vkms" CONFIG_DRM_VKMS=m -j8 modules
    cp vkms/vkms.ko extra/vkms.ko
elif [[ $display == virtio ]]; then
    # The anchor is normally built in. Add the original GPL metadata
    # to the private module copy only.
    mkdir -p vio
    cp -a "$src/drivers/virtio" vio/core
    cp -a "$src/drivers/gpu/drm/virtio" vio/gpu
    printf '\n#include <linux/module.h>\nMODULE_LICENSE("GPL");\nMODULE_DESCRIPTION("Guest VirtIO memory access callbacks");\n' >> vio/core/virtio_anchor.c
    printf 'obj-m += core/ gpu/\nsubdir-ccflags-y += -DCONFIG_DRM_VIRTIO_GPU_KMS=1 -DCONFIG_VIRTIO_ANCHOR=1 -DCONFIG_VIRTIO_MODULE=1 -DCONFIG_VIRTIO_DMA_SHARED_BUFFER_MODULE=1 -DCONFIG_VIRTIO_PCI_LIB_MODULE=1\n' > vio/Makefile
    make -s -C "$src" O="$out" M="$PWD/vio" CONFIG_VIRTIO_ANCHOR=m CONFIG_VIRTIO=m CONFIG_VIRTIO_PCI=m CONFIG_VIRTIO_PCI_LIB=m CONFIG_VIRTIO_INPUT=m CONFIG_VIRTIO_DMA_SHARED_BUFFER=m CONFIG_DRM_VIRTIO_GPU=m -j8 modules
    cp vio/*/*.ko extra/
fi
for image in "${reference:-$e/vendor.img}" "${paired:-$e/system.img}"; do
    if [[ -z $home_apk && $(stat -c %d "$image") == $(stat -c %d "$tmp") ]]; then
        ln "$image" fs/j72t-android/
    else
        cp "$image" fs/j72t-android/
        cmp "$image" "fs/j72t-android/${image##*/}"
    fi
done
if [[ -n $home_apk ]]; then
    # Add exactly one independently verified package to the private RAM copy.
    # Keep both launchers, the original framework and all platform checks.
    probe=fs/j72t-android/system.img
    [[ $(stat -c %h "$probe") == 1 && ! "$probe" -ef "$paired" ]]
    echo "$system_pin  $probe" | sha256sum -c -
    cp "$home_apk" home.apk
    echo '1bb1ad1cdfeeadd6d267b4e61b16e56adc1524b83caca74f71566a06f79c6c73  home.apk' | sha256sum -c -
    aosp=$base/aosp
    "$aosp/prebuilts/jdk/jdk21/linux-x86/bin/java" -Xmx256m -jar \
        "$aosp/prebuilts/sdk/tools/linux/lib/apksigner.jar" verify --print-certs home.apk > signer.txt
    grep -Fx 'Signer #1 certificate SHA-256 digest: 34df0e7a9f1cf1892e45c056b4973cd81ccf148a4050d11aea4ac5a65f900a42' signer.txt
    e2fsck -fn "$probe"
    truncate -s +96M "$probe"
    resize2fs -f "$probe"
    printf 'u:object_r:system_file:s0\0' > home.label
    debugfs -w -f - "$probe" <<'CMDS'
mkdir /system/app/TabletHome
sif /system/app/TabletHome mode 040755
ea_set -f home.label /system/app/TabletHome security.selinux
write home.apk /system/app/TabletHome/TabletHome.apk
sif /system/app/TabletHome/TabletHome.apk mode 0100644
ea_set -f home.label /system/app/TabletHome/TabletHome.apk security.selinux
CMDS
    for entry in /system/app/TabletHome{,/TabletHome.apk}; do
        debugfs -R "ea_get -f /dev/stdout $entry security.selinux" "$probe" | cmp - home.label
    done
    debugfs -R 'cat /system/app/TabletHome/TabletHome.apk' "$probe" | cmp - home.apk
    if [[ $compat == 1 ]]; then
        python3 -B "$b/home-compat/stage.py" "$aosp" "$probe" "${framework_args[@]}"
        debugfs -R 'cat /system/app/TabletHome/TabletHome.apk' "$probe" | cmp - home.apk
    fi
    e2fsck -fn "$probe"
    rm -f home.apk
    echo 'VM-only Home probe. Check logs and frames separately for application compatibility.'
fi
if [[ -n $paired ]]; then
    (cd fs/j72t-android && sha256sum system.img vendor.img) > extra/images.sha256
    chmod 400 extra/images.sha256
fi
truncate -s 120G disk1
sgdisk -n 1:2048:4095 -n 2:4096:8191 -n 3:94799872:249999359 -c 3:omarchy-a disk1
python3 - <<'PY'
import uuid,hashlib
u=uuid.uuid4()
open("uuid","w").write(str(u))
open("extra/omarchy.uuid.sha256","w").write(hashlib.sha256(u.bytes).hexdigest()+"\n")
PY
mkfs.ext4 -q -F -b 4096 -d fs -U "$(cat uuid)" -E offset=$((94799872*512)) disk1 524288
for n in {2..7}; do truncate -s 8M disk$n; done
du -h disk1; sgdisk -p disk1 | tail -4
cp pci/pci-host-generic.ko extra/
gzip -dc "$timer" >Image
qemu-system-aarch64 -machine virt,gic-version=3,dumpdtb=virt.dtb "${cpu_args[@]}" -smp "$cpus" -m 2048 -nodefaults -display none -nic none
fdtput -t s virt.dtb / compatible apple,j72t apple,s8003 linux,dummy-virt
node=/reserved-memory/nvme-hmb@0
fdtput -p -t x virt.dtb "$node" reg 0 c0000000 0 1200000
fdtput virt.dtb "$node" no-map
if [[ $cpus == 4 ]]; then touch extra/qemu-benchmark; fi
cat >extra/test-init <<'EOF'
#!/bin/sh
set -eu
bb=/bin/busybox
$bb mount -t devtmpfs devtmpfs /dev
exec >/dev/kmsg 2>&1
$bb umount -l /dev
$bb insmod /pci-host-generic.ko
if [ -f /vkms.ko ]; then
    $bb insmod /vkms.ko create_default_dev=1
elif [ -f /virtio-gpu.ko ]; then
    for m in virtio_anchor virtio_ring virtio virtio_dma_buf virtio_pci_modern_dev virtio_pci virtio_input virtio-gpu; do
        $bb insmod /$m.ko
    done
fi
if [ -f /qemu-benchmark ]; then
    # QEMU virt has no supported system wake event on this host. Keep
    # user space running even if Android blanks the virtual screen.
    $bb mount -t sysfs sysfs /sys
    echo j72t-qemu > /sys/power/wake_lock
    $bb umount /sys
fi
exec /bin/sh /j72t-preinit
EOF
chmod 755 extra/test-init
cp "$work/ramdisk-v4/initrd" test.gz
(cd extra; find . | cpio -o -H newc --owner=0:0 | gzip -1 >>../test.gz)
args=(-device nvme,id=ctrl,serial=trial)
for n in {1..7}; do args+=(-drive file=disk$n,if=none,id=d$n,format=raw,snapshot=on -device nvme-ns,drive=d$n,bus=ctrl,nsid=$n); done
if [[ $display == virtio ]]; then
    args=(-qmp unix:control.sock,server=on,wait=off
          -device virtio-gpu-pci,xres=1024,yres=768
          -device virtio-tablet-pci -device virtio-keyboard-pci "${args[@]}")
fi
status=0
if [[ $duration != 125 ]]; then
    # Capture startup messages before logd rotates its in-memory chunks.
    (
        for ((i=0; i<duration; i++)); do
            [[ -e $memory && ! -e guest-ended ]] || break
            if (( i >= 75 && (i-75)%15 == 0 )); then
                python3 "$b/read-vm-logd.py" "$memory" >> logd.samples || exit 1
            fi
            sleep 1
        done
    ) &
    monitor=$!
fi
timeout -k 3 "$duration" qemu-system-aarch64 -machine virt,gic-version=3,memory-backend=ram -object memory-backend-file,id=ram,size=2048M,mem-path="$memory",share=on "${cpu_args[@]}" -smp "$cpus" -m 2048 -nodefaults -display none -nic none -no-reboot -kernel Image -dtb virt.dtb -initrd test.gz -append "arm64.nomops nokaslr log_buf_len=2M rdinit=/test-init nr_cpus=$cpus androidboot.hardware=j72t androidboot.fstab_suffix=j72t printk.devkmsg=on panic=1" "${args[@]}" >vm.log 2>&1 || status=$?
if [[ $duration != 125 ]]; then
    touch guest-ended
    wait "$monitor"
fi
if [[ $status != 0 && $status != 124 ]]; then cat vm.log; exit "$status"; fi
if [[ $duration != 125 ]]; then
    python3 "$b/read-vm-logd.py" "$memory" >> logd.samples
    LC_ALL=C sort -u logd.samples | sort -n > observed-logd.txt
    echo "Recovered $(wc -l < observed-logd.txt) selected log records. Coverage is partial."
fi
python3 - "$memory" "$display" "$check_composer" "$duration" "$skip_animation" "$cpus" <<'PY'
import mmap, re, sys
with open(sys.argv[1], "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as ram:
    # The early static log can survive relocation. Select the live copy.
    cursor = 0
    while True:
        start = ram.find(b'Booting Linux on physical CPU 0x0', cursor)
        if start < 0:
            raise SystemExit("Missing kernel log with startup records")
        log = ram[start:start+(2 << 20)-8]
        if b'Omarchy partition identity matched' in log and b'init first stage started!' in log:
            break
        cursor = start + 1
    with open("observed.log","wb") as out:
        out.write(b"\n".join(re.findall(rb"[ -~]{6,}", log)))
    for mark in (b'Omarchy partition identity matched', b'system.img: OK', b'vendor.img: OK',
                 b'init first stage started!', b'Loading SELinux policy', b'init second stage started!'):
        if mark not in log:
            raise SystemExit("Missing evidence for " + mark.decode())
        print("PASS", mark.decode())
    for index, mode in enumerate((b'ro without journal', b'ro without journal', b'r/w', b'r/w')):
        if not re.search(rb'EXT4-fs \(loop%d\): mounted filesystem [0-9a-f-]+ ' % index + mode, log):
            raise SystemExit("Unexpected loop mount " + str(index))
    print("PASS loop mount modes. Later Android services unverified.")
    if sys.argv[2] == "vkms" and b"Initialized vkms" not in log:
        raise SystemExit("Virtual display driver did not initialize")
    if sys.argv[2] == "virtio":
        if b"KMS disabled" in log:
            raise SystemExit("VirtIO display mode setting disabled")
        for mark in (b"Initialized virtio_gpu", b"QEMU Virtio Tablet", b"QEMU Virtio Keyboard"):
            if mark not in log:
                raise SystemExit("Missing " + mark.decode())
    if sys.argv[6] == "4":
        if b"SMP: Total of 4 processors activated" not in log or b"PM: suspend entry" in log:
            raise SystemExit("Expected four active vCPUs and no VM system suspend")
    stable = True
    for service in (b"vendor.graphics.allocator", b"vendor.hwcomposer-3", b"surfaceflinger", b"zygote"):
        pattern = re.escape(service)
        starts = re.findall(rb"started service '" + pattern + rb"' has pid (\d+)", log)
        stops = re.findall(rb"Service '" + pattern + rb"' \(pid (\d+)\) (?:exited|received signal)", log)
        print(service.decode(), "starts", len(starts), "observed exits", len(stops))
        stable &= len(starts) == 1 and not stops
        if service == b"vendor.hwcomposer-3":
            composer_ok = len(starts) == 1 and not stops
    print("Service counts cover the observation window only, not UI readiness.")
    if sys.argv[3] == "1":
        if not composer_ok:
            raise SystemExit("VM composer must start once with no observed exits")
        print("PASS VM composer stayed up during observation")
    if sys.argv[4] != "125":
        if not stable:
            raise SystemExit("Missing stable services")
        if sys.argv[5] == "1":
            if b"started service 'bootanim' has pid" in log:
                raise SystemExit("Unexpected boot animation in static trial")
        elif not re.search(rb"Service 'bootanim' \(pid \d+\) exited with status 0 ", log):
            raise SystemExit("Missing clean boot animation exit")
        if b"processing action (sys.boot_completed=1)" not in log:
            raise SystemExit("No init action confirming sys.boot_completed=1")
        print("PASS Android boot completion. Visible home screen unverified.")
PY
if [[ -n $home_apk ]]; then
    check_args=()
    if [[ $compat == 1 ]]; then check_args+=(--compat); fi
    if [[ ${framework_args[1]:-} == --performance ]]; then check_args+=(--performance); fi
    if [[ ${framework_args[2]:-} == --edge ]]; then check_args+=(--edge); fi
    if [[ ${framework_args[4]:-} == --roles ]]; then check_args+=(--roles); fi
    python3 "$b/check-home-launch.py" observed-logd.txt "${check_args[@]}"
fi
