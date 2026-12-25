#!/usr/bin/env bash
# Disposable QEMU storage fixture. Never use this initrd on the tablet.
set -euo pipefail
umask 077
[[ $# == 6 || $# == 7 ]] || { echo "usage: $0 Image paired-initrd system.img vendor.img new-workdir vm-surfaceflinger [libandroid_servers.so]" >&2; exit 2; }
engine=$(realpath "$6")
services=()
if [[ $# == 7 ]]; then
    library=$(realpath -e "$7")
    services+=("$library")
fi
here=$(realpath "$(dirname "$0")")
kernel=$(realpath "$1")
product=$(realpath "$(dirname "$0")/../j72t-ui-product")
initrd=$(realpath "$2")
system=$(realpath "$3")
vendor=$(realpath "$4")
mkdir -m700 "$5"
cd "$5"
mkdir stage
cd stage
gzip -dc "$initrd" | cpio --quiet -idm --no-absolute-filenames
test -x init
test -d debug_ramdisk && test -d second_stage_resources
cmp fstab.j72t "$product/fstab.j72t"
mkdir -p backing/j72t-android-paired
cp --reflink=auto "$system" backing/j72t-android-paired/system.img
cp --reflink=auto "$vendor" backing/j72t-android-paired/vendor.img
# Pin both external files independently. This fixture uses the seeder-adjusted test system.
(cd backing/j72t-android-paired; sha256sum -c - <<'HASH'
7f9a55db5cbb79161a214e838f017563b03ceeba8fe8aeecf6ebafe5b67cce4f  system.img
d91efc793f3c301b54b7153c2cb744092a8783fe48d1076f1c43211ebfcdfae9  vendor.img
HASH
)
bash "$here/stage-vm-surfaceflinger.sh" "$engine" "${services[@]}"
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
sed -n '/^cd \/backing$/,$p' j72t-preinit | sed -e '/sha256sum -c \/images.sha256/d' -e 's|umount /dev|umount -l /dev|' >> vm-init
grep -qx 'cd j72t-android-paired' vm-init
grep -qx 'exec /init' vm-init
chmod 755 vm-init
find . -print0 | cpio --null -o -H newc --owner=0:0 >../android.cpio
cd ..
machine=virt,gic-version=3
devices=(-cpu max -accel tcg,thread=multi,tb-size=512 -m 6144 -smp 4
    -nodefaults -display none -nic none -kernel "$kernel"
    -global virtio-mmio.force-legacy=false -device virtio-gpu-device,xres=1536,yres=2048
    -device virtio-keyboard-device -device virtio-tablet-device)
# Only the emulator's generated power key needs this property. Without it
# the guest can enter suspend-to-idle with no source for a wake interrupt.
qemu-system-aarch64 -machine "$machine,dumpdtb=guest.dtb" "${devices[@]}"
test "$(fdtget -t u guest.dtb /gpio-keys/poweroff linux,code)" = 116
fdtput guest.dtb /gpio-keys/poweroff wakeup-source
fdtget -p guest.dtb /gpio-keys/poweroff | grep -Fx wakeup-source
exec qemu-system-aarch64 -machine "$machine" "${devices[@]}" -dtb guest.dtb -initrd android.cpio \
    -append "arm64.nomops nokaslr rdinit=/vm-init androidboot.hardware=j72t androidboot.fstab_suffix=j72t printk.devkmsg=on panic=0" \
    -monitor unix:android.sock,server=on,wait=off -no-reboot -no-shutdown -daemonize -pidfile android.pid
