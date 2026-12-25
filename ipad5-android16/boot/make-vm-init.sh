#!/usr/bin/env bash
# Generate a guest entry point inside a fresh, private VM staging directory.
set -euo pipefail
[[ $# == 1 && ! -e vm-init && ! -L vm-init ]]
folder=$1
[[ $folder == j72t-android || $folder == j72t-android-paired ]]
cat >vm-init <<'END'
#!/bin/sh
set -eu
export PATH=/bin
bb=/bin/busybox
"$bb" mount -t devtmpfs devtmpfs /dev
"$bb" mount -t sysfs sysfs /sys
"$bb" mount -t proc proc /proc
exec >/dev/kmsg 2>&1
"$bb" mount -o bind /backing /backing
END
# The open diagnostic log descriptor holds /dev. Detach that mount lazily.
sed -n '/^cd \/backing$/,$p' j72t-preinit | sed 's|umount /dev|umount -l /dev|' >> vm-init
grep -Fxq '"$bb" sha256sum -c /images.sha256' vm-init
grep -Fxq "cd $folder" vm-init
grep -Fxq '"$bb" losetup -r /dev/loop0 system.img' vm-init
grep -Fxq '"$bb" losetup -r /dev/loop1 vendor.img' vm-init
grep -qx 'exec /init' vm-init
# Only the loop setup belongs in this guest.
if grep -Eq 'nvme|omarchy|orchard|insmod|kexec' vm-init; then
    echo "Unexpected hardware step in VM init" >&2
    exit 1
fi
