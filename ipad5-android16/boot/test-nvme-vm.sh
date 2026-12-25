#!/usr/bin/env bash
# Desktop-only J72t first-stage test. Never pass a host device to QEMU.
set -euo pipefail
umask 077
duration=125
if [[ ${1:-} == --extended ]]; then duration=360; shift; fi
vkms=0
if [[ ${1:-} == --vkms ]]; then vkms=1; shift; fi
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
    echo "ca1bb8e04a178e67cac789bc23d33adb0d2cfe9d101ec13eef1c2f6a2b40ec7f  $paired" | sha256sum -c -
fi
if [[ $# == 4 ]]; then
    reference=$(realpath "$4")
    [[ -f $reference && ${reference##*/} == vendor.img ]] || exit 2
    pin=8f7e7fc82543989e90bf8b1c3e17b498dd9bda9134dd2a6d73cd7e06de5676ff
    if [[ -f ${reference%/*}/VM-ONLY.txt ]]; then
        [[ $vkms == 1 ]] || exit 2
        check_composer=1
        pin=8074166ec9d00d29901ca3a686ed9c3b2c232a614039962205166c3eb18e73aa
    fi
    echo "$pin  $reference" | sha256sum -c -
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
tmp=$(mktemp -d "$work/nvme-vm-XXXXXXXX")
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
if [[ $vkms == 1 ]]; then
    cp -a "$src/drivers/gpu/drm/vkms" vkms
    make -s -C "$src" O="$out" M="$PWD/vkms" CONFIG_DRM_VKMS=m -j8 modules
    cp vkms/vkms.ko extra/vkms.ko
fi
ln "${reference:-$e/vendor.img}" "${paired:-$e/system.img}" fs/j72t-android/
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
qemu-system-aarch64 -machine virt,gic-version=3,dumpdtb=virt.dtb -cpu max -smp 1 -m 2048 -nodefaults -display none -nic none
fdtput -t s virt.dtb / compatible apple,j72t apple,s8003 linux,dummy-virt
node=/reserved-memory/nvme-hmb@0
fdtput -p -t x virt.dtb "$node" reg 0 c0000000 0 1200000
fdtput virt.dtb "$node" no-map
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
fi
exec /bin/sh /j72t-preinit
EOF
chmod 755 extra/test-init
cp "$work/ramdisk-v4/initrd" test.gz
(cd extra; find . | cpio -o -H newc --owner=0:0 | gzip -1 >>../test.gz)
args=(-device nvme,id=ctrl,serial=trial)
for n in {1..7}; do args+=(-drive file=disk$n,if=none,id=d$n,format=raw,snapshot=on -device nvme-ns,drive=d$n,bus=ctrl,nsid=$n); done
status=0
if [[ $duration == 360 ]]; then
    # Capture startup messages before logd rotates its in-memory chunks.
    (
        for ((i=0; i<360; i++)); do
            [[ -e $memory && ! -e guest-ended ]] || break
            if (( i >= 75 && (i-75)%15 == 0 )); then
                python3 "$b/read-vm-logd.py" "$memory" >> logd.samples || exit 1
            fi
            sleep 1
        done
    ) &
    monitor=$!
fi
timeout -k 3 "$duration" qemu-system-aarch64 -machine virt,gic-version=3,memory-backend=ram -object memory-backend-file,id=ram,size=2048M,mem-path="$memory",share=on -cpu max -smp 1 -m 2048 -nodefaults -display none -nic none -no-reboot -kernel Image -dtb virt.dtb -initrd test.gz -append 'arm64.nomops nokaslr log_buf_len=2M rdinit=/test-init nr_cpus=1 androidboot.hardware=j72t androidboot.fstab_suffix=j72t printk.devkmsg=on panic=1' "${args[@]}" >vm.log 2>&1 || status=$?
if [[ $duration == 360 ]]; then
    touch guest-ended
    wait "$monitor"
fi
if [[ $status != 0 && $status != 124 ]]; then cat vm.log; exit "$status"; fi
if [[ $duration == 360 ]]; then
    python3 "$b/read-vm-logd.py" "$memory" >> logd.samples
    LC_ALL=C sort -u logd.samples | sort -n > observed-logd.txt
    echo "Recovered $(wc -l < observed-logd.txt) selected log records. Coverage is partial."
fi
python3 - "$memory" "$vkms" "$check_composer" "$duration" <<'PY'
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
    if sys.argv[2] == "1" and b"Initialized vkms" not in log:
        raise SystemExit("Virtual display driver did not initialize")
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
    if sys.argv[4] == "360":
        if not stable or not re.search(rb"Service 'bootanim' \(pid \d+\) exited with status 0 ", log):
            raise SystemExit("Missing stable services or clean boot animation exit")
        if b"processing action (sys.boot_completed=1)" not in log:
            raise SystemExit("No init action confirming sys.boot_completed=1")
        print("PASS Android boot completion. Visible home screen unverified.")
PY
