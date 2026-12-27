#!/bin/sh
# Offline J72t sender rehearsal. No block mounts, module loading or reboot.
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
"$bb" mount -t devtmpfs devtmpfs /dev
"$bb" mount -t proc proc /proc
"$bb" mount -t sysfs sysfs /sys
exec >/dev/kmsg 2>&1
for arg in $("$bb" cat /proc/cmdline); do
    case "$arg" in j72ram.id=*) tag="J72RAM-${arg#*=}" ;; esac
done
test "$$" = 1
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
for mod in nvme nvme_core apple_aop apple_vxd powervr; do
    test ! -d "/sys/module/$mod" || hold modules
done
state=/sys/kernel/kexec/loaded
test "$("$bb" cat "$state")" = 0 || hold occupied
cd /receiver
"$bb" sha256sum -c SHA256SUMS || hold integrity
echo "$tag VERIFIED"
ram_usb verified
load-android 3<Image 4<initrd || hold load
test "$("$bb" cat "$state")" = 1 || hold missing
echo "$tag LOADED"
ram_usb loaded
unload || hold unload
test "$("$bb" cat "$state")" = 0 || hold retained
echo "$tag RELEASED"
ram_usb released
hold complete
