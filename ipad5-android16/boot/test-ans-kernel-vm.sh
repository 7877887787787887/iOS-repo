#!/usr/bin/env bash
# Disposable ARM64 guest only. No block devices, host shares or networking.
set -euo pipefail
umask 077
[[ $# == 4 ]] || { echo "Expected FULL_BUILD HELPER BUSYBOX CLANG_BIN" >&2; exit 2; }
build=$(realpath -e "$1")
here=$(dirname "$(realpath "$0")")
python3 -B "$here/check-ans-kernel.py" "$build"
helper=$(realpath -e "$2")
busybox=$(realpath -e "$3")
clang=$(realpath -e "$4")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
mkdir -p {first,second}/{bin,proc,dev,sys} first/orchard
install -m755 "$helper" first/orchard/return
install -m755 "$busybox" first/bin/busybox
sha256sum -c - <<'SUMS'
053fe24869189888f1128f33fa15f981339c0f2fd890c3016c4148f425dfa3a2  first/orchard/return
61781806ad3650b0b9d2b3fc6971e2bffdca967af1a95375abd0578bafff14fb  first/bin/busybox
SUMS
cp first/bin/busybox second/bin/
mkdir -p first/disk
truncate -s 32M first/guest.ext4
mkfs.ext4 -q -F -b 4096 first/guest.ext4
cp "$build/drivers/nvme/host/"{nvme-core,nvme}.ko first/
gzip -dc "$build/arch/arm64/boot/Image.gz" >first/orchard/Image
cmp first/orchard/Image "$build/arch/arm64/boot/Image"
for stage in first second; do
    ln -s busybox "$stage/bin/sh"
    cat >"$stage/init" <<'GUEST'
#!/bin/sh
set -eu
export PATH=/bin
bb=/bin/busybox
$bb mount -t devtmpfs devtmpfs /dev
$bb mount -t proc proc /proc
$bb mount -t sysfs sysfs /sys
exec >/dev/kmsg 2>&1
trap 'echo "J72VM> init exit $? at $LINENO"' EXIT
GUEST
    chmod 755 "$stage/init"
done
cat >>second/init <<'GUEST'
test -e /proc/device-tree/chosen/linux,booted-from-kexec
echo SECOND-$($bb uname -r)-KEXEC
$bb poweroff -f
$bb sleep 60
GUEST
(cd second && find . | cpio -o -H newc --owner=0:0 | gzip -1 >../first/orchard/initrd)
# Return the reboot syscall errno to PID 1 so it can prove that the first
# kernel remained operational after refusing an unsupported transfer.
"$clang/clang" --target=aarch64-linux-gnu -nostdlib -static -fuse-ld=lld \
    -Wl,-z,max-page-size=65536 -x assembler -o first/bin/check-refusal - <<'ASM'
.global _start
_start:
    ldr w0, =0xfee1dead
    ldr w1, =672274793
    ldr w2, =0x45584543
    mov x3, #0
    mov x8, #142
    svc #0
    neg x0, x0
    mov x8, #93
    svc #0
ASM
cat >>first/init <<'GUEST'
$bb insmod /nvme-core.ko
$bb insmod /nvme.ko
test -d /sys/module/nvme_core
test -d /sys/module/nvme
echo MODULES-$($bb uname -r)-LOADED
cd /orchard
./return load
test "$($bb cat /sys/kernel/kexec/loaded)" = 1
if $bb grep -q '^j72t.ans=' cmdline; then
    rc=0
    /bin/check-refusal || rc=$?
    echo REFUSAL-$rc-$($bb uname -r)-ALIVE
    $bb poweroff -f
    $bb sleep 60
else
    # Exercise release from an actual writable block-backed root. Both
    # block devices are disposable guest RAM and never host partitions.
    [ -e /proc/device-tree/compatible ]
    $bb tr '\000' '\n' </proc/device-tree/compatible | $bb grep -qx linux,dummy-virt
    [ ! -e /dev/nvme0n1 ]
    echo "J72VM> preparing disks"
    echo 33554432 >/sys/block/zram0/disksize
    [ "$($bb cat /sys/class/zram-control/hot_add)" = 1 ]
    echo 67108864 >/sys/block/zram1/disksize
    $bb cat /guest.ext4 >/dev/zram0
    $bb mkdosfs /dev/zram1
    echo "J72VM> mounting disks"
    $bb mount -t ext4 /dev/zram0 /disk
    $bb mkdir -p /disk/dev /disk/sys /disk/proc /disk/boot /disk/bin /disk/ram
    $bb mount -t vfat /dev/zram1 /disk/boot
    $bb cp /bin/busybox /disk/bin/
    $bb ln -s busybox /disk/bin/sh
    $bb cp /pivot /release ./return /disk/
    cd /
    echo "J72VM> switching root"
    for name in proc sys dev; do $bb mount -o move /$name /disk/$name; done
    exec "$bb" switch_root /disk /bin/sh /pivot
fi
GUEST
cat >first/pivot <<'GUEST'
set -eu
trap 'echo "J72VM> pivot exit $? at $LINENO"' EXIT
bb=/bin/busybox
$bb grep -q '^/dev/zram0 / ext4 rw' /proc/mounts
$bb grep -q '^/dev/zram1 /boot vfat rw' /proc/mounts
echo WRITABLE-$($bb uname -r)-ROOT
$bb mount -o remount,ro /boot
$bb umount /boot
$bb mount -t tmpfs -o size=12m,mode=0700 tmpfs /ram
$bb mkdir -p /ram/bin /ram/old /ram/sys /ram/dev /ram/proc /ram/orchard
$bb cp /bin/busybox /ram/bin/
$bb ln -s busybox /ram/bin/sh
$bb cp /release /return /ram/
$bb sync
$bb mount -o remount,ro /
for name in proc sys dev; do $bb mount -o move /$name /ram/$name; done
cd /ram
$bb pivot_root . old
exec /bin/sh /release
GUEST
cat >first/release <<'GUEST'
set -eu
trap 'echo "J72VM> release exit $? at $LINENO"' EXIT
bb=/bin/busybox
cd /
# Retain a deliberate old-root reference. A busy unmount must not
# count as a released disk, even though the current root is now tmpfs.
exec 8</old/pivot
if $bb umount /old 2>/dev/null; then exit 1; fi
$bb grep -q '^/dev/zram0 /old ext4 ro' /proc/mounts
echo BUSY-$($bb uname -r)-RETAINED
exec 8<&-
$bb umount /old
# Reset fails with EBUSY if an opener still holds either device.
for n in 0 1; do
    echo 1 >/sys/block/zram$n/reset
    [ "$($bb cat /sys/block/zram$n/disksize)" = 0 ]
done
echo RELEASED-$($bb uname -r)-BOTH
: >/orchard/armed
exec ./return return
GUEST
args=(-cpu max -smp 2 -m 768 -nodefaults -display none -nic none -no-reboot)
qemu-system-aarch64 -machine virt,gic-version=3,dumpdtb=virt.dtb "${args[@]}"
test "$(fdtget virt.dtb / compatible)" = linux,dummy-virt
fdtput -t s virt.dtb / compatible linux,dummy-virt apple,j72t apple,s8003
for mode in refused ordinary; do
    prefix=
    if [[ $mode == refused ]]; then prefix='j72t.ans=receive-v1 '; fi
    printf '%sroot=/dev/test rootwait rw nr_cpus=2 arm64.nomops nokaslr panic=1\n' "$prefix" >first/orchard/cmdline
    (cd first && find . | cpio -o -H newc --owner=0:0 | gzip -1 >../guest.gz)
    : >ram
    timeout -k 3 90 qemu-system-aarch64 -machine virt,gic-version=3,memory-backend=ram \
        -object memory-backend-file,id=ram,size=768M,mem-path=ram,share=on \
        "${args[@]}" -kernel first/orchard/Image -initrd guest.gz -dtb virt.dtb \
        -append "arm64.nomops nokaslr nr_cpus=2 panic=1 rdinit=/init"
    python3 - "$mode" "$build/include/config/kernel.release" <<'PY'
from pathlib import Path
import mmap, re, sys
release = Path(sys.argv[2]).read_bytes().strip()
with open("ram", "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as ram:
    second = b"SECOND-" + release + b"-KEXEC"
    refused = b"REFUSAL-19-" + release + b"-ALIVE"
    required, forbidden = (refused, second) if sys.argv[1] == "refused" else (second, refused)
    markers = [b"MODULES-" + release + b"-LOADED", required]
    if sys.argv[1] == "ordinary":
        markers.extend([b"WRITABLE-" + release + b"-ROOT", b"BUSY-" + release + b"-RETAINED",
                        b"RELEASED-" + release + b"-BOTH"])
    for marker in markers:
        if ram.find(marker) < 0 or ram.find(forbidden) >= 0:
            for m in re.finditer(rb"(?:J72VM> |WRITABLE-7|RELEASED-7|insmod:|REFUSAL-[0-9]|Kernel panic - not syncing: Attempted|Orchard load failed:|mount: /|pivot_root: |switch_root: |/pivot: |/release: |/init: )[ -~]{1,120}", ram):
                print(m.group().decode())
            raise SystemExit("Unexpected guest evidence for " + marker.decode())
        print("PASS", marker.decode())
PY
done
