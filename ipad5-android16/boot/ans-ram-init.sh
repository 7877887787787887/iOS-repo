#!/bin/sh
# Offline J72t sender rehearsal. No block mounts, module loading or reboot.
set -eu
export PATH=/bin
bb=/bin/busybox
tag=J72RAM
hold() {
    echo "$tag HOLD $1"
    while :; do "$bb" sleep 300; done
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
for flag in "$dt/soc/pcie@610000000/apple,ans-kexec-handoff" \
            "$dt/soc/iommu@601008000/apple,ans-dart-handoff"; do
    test -f "$flag" && test ! -s "$flag" || hold flags
done
for mod in nvme nvme_core apple_aop apple_vxd powervr; do
    test ! -d "/sys/module/$mod" || hold modules
done
state=/sys/kernel/kexec/loaded
test "$("$bb" cat "$state")" = 0 || hold occupied
cd /receiver
"$bb" sha256sum -c SHA256SUMS || hold integrity
echo "$tag VERIFIED"
load-android 3<Image 4<initrd || hold load
test "$("$bb" cat "$state")" = 1 || hold missing
echo "$tag LOADED"
unload || hold unload
test "$("$bb" cat "$state")" = 0 || hold retained
echo "$tag RELEASED"
hold complete
