#!/usr/bin/env bash
# Desktop-only J72t first-stage test. Never pass a host device to QEMU.
set -euo pipefail
umask 077
b=$(cd "$(dirname "$0")" && pwd)
work=$(realpath "${1:?candidate workspace}")
timer=$(realpath "${2:?development timer kernel}")
src=$work/candidate/src
out=$work/candidate/build
e=$work/export
base=$(dirname "$work")
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
export PATH="$base/aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:$PATH"
for file in "$timer" "$work/ramdisk-v3/initrd" "$e"/{system,vendor}.img; do
    test -f "$file" && test ! -L "$file" || exit 1
done
sha256sum -c - <<SUMS
e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8  $timer
911e36c5ca35cb6f5a64cd49de3c3c93b0402137d958af0a236e29ec74bff760  $work/ramdisk-v3/initrd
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
ln "$e"/{vendor,system}.img fs/j72t-android/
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
install -m755 "$b/j72t-preinit" extra/j72t-preinit
cat >extra/test-init <<'EOF'
#!/bin/sh
set -eu
bb=/bin/busybox
$bb mount -t devtmpfs devtmpfs /dev
exec >/dev/kmsg 2>&1
$bb umount -l /dev
$bb insmod /pci-host-generic.ko
exec /bin/sh /j72t-preinit
EOF
chmod 755 extra/test-init
cp "$work/ramdisk-v3/initrd" test.gz
(cd extra; find . | cpio -o -H newc --owner=0:0 | gzip -1 >>../test.gz)
args=(-device nvme,id=ctrl,serial=trial)
for n in {1..7}; do args+=(-drive file=disk$n,if=none,id=d$n,format=raw,snapshot=on -device nvme-ns,drive=d$n,bus=ctrl,nsid=$n); done
status=0
timeout -k 3 80 qemu-system-aarch64 -machine virt,gic-version=3,memory-backend=ram -object memory-backend-file,id=ram,size=2048M,mem-path="$memory",share=on -cpu max -smp 1 -m 2048 -nodefaults -display none -nic none -no-reboot -kernel Image -dtb virt.dtb -initrd test.gz -append 'arm64.nomops nokaslr rdinit=/test-init nr_cpus=1 androidboot.hardware=j72t androidboot.fstab_suffix=j72t printk.devkmsg=on panic=1' "${args[@]}" >vm.log 2>&1 || status=$?
if [[ $status != 0 && $status != 124 ]]; then cat vm.log; exit "$status"; fi
python3 - "$memory" <<'PY'
import mmap, re, sys
with open(sys.argv[1], "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as ram:
    start = ram.find(b'Booting Linux on physical CPU 0x0')
    if start < 0:
        raise SystemExit("Missing kernel log")
    log = ram[start:start+131064]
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
PY
