# Sourced only in disposable VM workspaces. Creates the shared writable
# ext4 and FAT guest, PID 1 pivot and guarded release sequence.
mkdir -p {first,second}/{bin,proc,dev,sys} first/orchard
install -m600 "$(dirname "${BASH_SOURCE[0]}")/ans-release.sh" first/ans-release.sh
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
if [ -x /bin/load-android ]; then
    $bb grep -qE '^j72t-vm-switch( |$)' /proc/cmdline
    [ ! -e /proc/device-tree/chosen/linux,booted-from-kexec ]
    /bin/load-android 3<Image 4<initrd
else
    ./return load
fi
test "$($bb cat /sys/kernel/kexec/loaded)" = 1
if $bb grep -q '^j72t.ans=' cmdline; then
    rc=0
    /bin/check-refusal || rc=$?
    echo REFUSAL-$rc-$($bb uname -r)-ALIVE
    if [ -x /bin/unload ]; then
        test "$rc" = 19
        $bb tr '\000' '\n' </proc/device-tree/compatible | $bb grep -qx linux,dummy-virt
        test ! -e /dev/nvme0n1
        test "$($bb cat /sys/kernel/kexec/loaded)" = 1
        /bin/unload
        test "$($bb cat /sys/kernel/kexec/loaded)" = 0
        echo UNLOADED-$($bb uname -r)-ANDROID
        if [ -f fallback.Image ]; then $bb mv fallback.Image Image; fi
        $bb mv fallback.initrd initrd
        $bb mv fallback.args cmdline
        ./return load
        test "$($bb cat /sys/kernel/kexec/loaded)" = 1
        $bb sleep 2
        : >/orchard/armed
        exec ./return return
    fi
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
    $bb cp /pivot /release /ans-release.sh ./return /disk/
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
$bb mount -t tmpfs -o size=12m,mode=0700 tmpfs /ram
$bb mkdir -p /ram/bin /ram/old /ram/sys /ram/dev /ram/proc /ram/orchard
$bb cp /bin/busybox /ram/bin/
$bb ln -s busybox /ram/bin/sh
$bb cp /release /return /ans-release.sh /ram/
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
. /ans-release.sh
exec 8</old/pivot
exec 9</old/boot
if release_old_mounts zram0 zram1 2>/dev/null; then exit 1; fi
$bb grep -q '^/dev/zram1 /old/boot vfat ro' /proc/mounts
echo BUSY-$($bb uname -r)-BOOT
exec 9<&-
if release_old_mounts zram0 zram1 2>/dev/null; then exit 1; fi
if $bb grep -q ' /old/boot ' /proc/mounts; then exit 1; fi
$bb grep -q '^/dev/zram0 /old ext4 ro' /proc/mounts
echo BUSY-$($bb uname -r)-RETAINED
exec 8<&-
release_old_mounts zram0 zram1
# Reset fails with EBUSY if an opener still holds either device.
for n in 0 1; do
    echo 1 >/sys/block/zram$n/reset
    [ "$($bb cat /sys/block/zram$n/disksize)" = 0 ]
done
echo RELEASED-$($bb uname -r)-BOTH
# Leave a window for the VM observer to capture the first kernel's log.
# The replacement kernel can reuse that memory immediately.
$bb sleep 2
: >/orchard/armed
exec ./return return
GUEST
