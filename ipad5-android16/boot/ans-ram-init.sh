#!/bin/sh
# Offline J72t sender rehearsal. No block mounts or reboot.
set -eu
export PATH=/bin
bb=/bin/busybox
tag=J72RAM
. /usb-functions
. /ram-status
matched=0
hold() {
    echo "$tag HOLD $1"
    trap - EXIT
    while :; do
        if [ "$matched" = 1 ]; then
            ram_start
            ram_usb "hold-$1"
        fi
        "$bb" sleep 3
    done
}
trap 'hold error' EXIT
test "$$" = 1
cd /
after_pivot=0
if [ "${1:-}" = --after-pivot ]; then
    # A final RAM PID 1 must already own proc, sysfs and devtmpfs.
    after_pivot=1
    test -d /old
    . /ans-release.sh
else
    "$bb" mount -t devtmpfs devtmpfs /dev
    "$bb" mount -t proc proc /proc
    "$bb" mount -t sysfs sysfs /sys
fi
exec >/dev/kmsg 2>&1
for arg in $("$bb" cat /proc/cmdline); do
    case "$arg" in j72ram.id=*) tag="J72RAM-${arg#*=}" ;; esac
done
test "$("$bb" uname -r)" = 7.3.0-rc1-j72t-android-dev16k
"$bb" grep -Eq '^[^ ]+ / (rootfs|tmpfs|ramfs) ' /proc/mounts || hold root
dt=/proc/device-tree
"$bb" tr '\000' '\n' <"$dt/compatible" > /compat
test "$("$bb" head -n 2 /compat)" = "apple,j72t
apple,s8003" || hold board
matched=1
ram_start
ram_usb checking
for flag in "$dt/soc/pcie@610000000/apple,ans-kexec-handoff" \
            "$dt/soc/iommu@601008000/apple,ans-dart-handoff"; do
    test -f "$flag" && test ! -s "$flag" || hold flags
done
# Use a separate ash process so a failed test in check_memory stops it
# even when PID 1 handles the child's exit status.
"$bb" sh /memory-check "$dt" || hold memory
ram_usb memory
for mod in apple_aop apple_vxd powervr; do
    test ! -d "/sys/module/$mod" || hold modules
done
state=/sys/kernel/kexec/loaded
test "$("$bb" cat "$state")" = 0 || hold occupied
cd /receiver
"$bb" sha256sum -c SHA256SUMS || hold integrity
status=/sys/kernel/kexec/j72t_ans_status
# The kernel requires the initial process. read must run in this shell.
IFS= read -r empty < "$status" || hold status
test "$empty" = -22 || hold occupied
if "$bb" cat "$status" >/dev/null 2>&1; then hold access; fi
(cd /storage && "$bb" sha256sum -c SHA256SUMS) || hold integrity
echo "$tag VERIFIED"
ram_usb verified
ram_usb storage
if [ "$after_pivot" = 1 ]; then
    cd /
    "$bb" sh /storage-check || hold topology
    # No lazy or forced unmount. Keep a busy root intact.
    release_old_mounts nvme0n1p3 nvme0n1p2 || hold mounts
    ram_usb unmounted
    cd /receiver
else
    test ! -d /sys/module/nvme && test ! -d /sys/module/nvme_core || hold modules
    "$bb" insmod /storage/nvme-core.ko || hold core
    "$bb" insmod /storage/nvme.ko || hold driver
fi
test -d /sys/module/nvme && test -d /sys/module/nvme_core || hold driver
echo "$tag DRIVERS"
load-android 3<Image 4<initrd || hold load
test "$("$bb" cat "$state")" = 1 || hold missing
echo "$tag LOADED"
ram_usb loaded
# Always unload, including when the snapshot is unavailable. Only retry
# missing devices during bounded asynchronous namespace discovery.
reason=status
attempt=0
while :; do
    if ! IFS= read -r result < "$status"; then reason=status; break; fi
    case "$result" in
        0)
            reason=topology
            if "$bb" sh /storage-check; then reason=sampled; fi
            break ;;
        -19)
            reason=absent
            if [ "$attempt" -ge 30 ]; then break; fi
            attempt=$((attempt + 1))
            "$bb" usleep 100000 || break
            ;;
        -16) reason=busy; break ;;
        *) reason=refused; break ;;
    esac
done
unload || hold unload
test "$("$bb" cat "$state")" = 0 || hold retained
echo "$tag RELEASED"
ram_usb released
IFS= read -r empty < "$status" || hold status
test "$empty" = -22 || hold retained
hold "$reason"
