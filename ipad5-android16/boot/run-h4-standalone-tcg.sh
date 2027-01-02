#!/usr/bin/env bash
# Run the standalone 715 pair under translation for functional debugging only.
set -euo pipefail
umask 077
[[ $# == 2 || ( $# == 3 && $3 == --check ) ]] || { echo "Usage: $0 independent715 trial713 [--check]" >&2; exit 2; }
[[ ${J72T_VM_INIT_LOG:-0} =~ ^[01]$ ]] || exit 2
src=$(dirname "$(realpath -e "$0")")
pair=$(realpath -e "$1")
trial=$(realpath -e "$2")
[[ -f "$pair/disk1" && $(stat -c%s "$pair/disk1") == 128849018880 ]]
(cd "$trial"; printf '%s\n' '7325b5681056368d4bbca65af459992f832ad65a77fd30cc8516c45f9393c0b1  linux' '508ba1bf8f7ca710411518d7ed0c91b3ac5d36da885c87419eff00000033919c  required-args.txt'|sha256sum -c -)
(cd "$pair";echo "c4bc9144660e0020c110ce5501776fb19f6544787a2641798e496d85a9361491  root-args"|sha256sum -c -;echo '70a7351f70fa93ca14fa991577b65d7302ed041e48a9a863cb1fbb10fbd2ca97  guest.gz'|sha256sum -c -)
python3 -IB - "$src" "$pair" <<'PY'
from pathlib import Path
import runpy,sys
api = runpy.run_path(str(Path(sys.argv[1])/"build-h4-standalone.py"))
api["inspect_disk"](Path(sys.argv[2])/"disk1")
PY
work=$(mktemp -d /dev/shm/j72t-staged-XXXXXXXX)
echo "$work"
cd "$work"
gzip -dc "$trial/linux" > Image
echo '2500add55a5435b21d9aa7e7836fc10707ed200087bc2f1e296360a28016cc5f  Image'|sha256sum -c -
line=$(cat "$trial/required-args.txt")
if [[ ${J72T_VM_INIT_LOG:-0} == 1 ]]; then
    # Same opt-in as test-staged-nvme.sh. Translation can outlast the
    # original printk ring before Android reports boot completion.
    line+=" log_buf_len=512K printk.devkmsg=on"
fi
printf '%s %s\n' "$(cat "$pair/root-args")" "${line/ j72t.usbtrace=1/}" > args
ln -s "$pair/guest.gz" guest.gz
ln -s "$pair/disk1" disk1
for n in {2..7}; do truncate -s 8M "disk$n"; done
machine=virt,gic-version=3
cpu=(-smp 2 -m 2048 -nodefaults -display none -nic none -cpu neoverse-n1 -accel tcg,thread=multi,tb-size=512)
qemu-system-aarch64 -machine "$machine",dumpdtb=virt.dtb "${cpu[@]}"
fdtput -t s virt.dtb / compatible apple,j72t apple,s8003 apple,arm-platform linux,dummy-virt
node=/reserved-memory/nvme-hmb@0
fdtput -p -t x virt.dtb "$node" reg 8 7ee00000 0 1200000
fdtput virt.dtb "$node" no-map
fdtput -t i virt.dtb /reserved-memory '#address-cells' 2
fdtput -t i virt.dtb /reserved-memory '#size-cells' 2
fdtput virt.dtb /reserved-memory ranges
node=/reserved-memory/j72t-preview@90000000
fdtput -p -t x virt.dtb "$node" reg 0 90000000 0 100000
fdtput virt.dtb "$node" no-map
for feature in touch power lights pcm; do fdtput virt.dtb / "j72t-vm-$feature"; done
# The lights module refuses registration without display cycling.
# The policy value describes the guest fixture, not the host clock.
fdtput -t i virt.dtb / j72t-vm-policy-khz 2500000
fdtput virt.dtb / j72t-vm-display-cycle
fdtput -t s virt.dtb /gpio-keys/poweroff label "VM Display Cycle"
fdtput -t i virt.dtb /gpio-keys/poweroff debounce-interval 0
fdtput virt.dtb /gpio-keys/poweroff wakeup-source
[[ $(fdtget -t s virt.dtb / compatible) == "apple,j72t apple,s8003 apple,arm-platform linux,dummy-virt" ]]
[[ $(fdtget -t i virt.dtb / j72t-vm-policy-khz) == 2500000 ]]
[[ $(fdtget -t x virt.dtb /reserved-memory/j72t-preview@90000000 reg) == "0 90000000 0 100000" ]]
for feature in touch power lights pcm display-cycle; do
    fdtget virt.dtb / "j72t-vm-$feature" >/dev/null
done
if [[ ${3:-} == --check ]]; then
    echo "PASS standalone 715 images, kernel, boot arguments and virtual device tree"
    exit 0
fi
touch adbe-preview input-enabled touch-enabled preview-enabled
disks=(-device nvme,id=ctrl,serial=trial)
for n in {1..7}; do
    disks+=(-drive file=disk$n,if=none,id=d$n,format=raw,snapshot=on -device nvme-ns,drive=d$n,bus=ctrl,nsid=$n)
done
disks+=(-device usb-ehci,id=j72usb -device usb-kbd,bus=j72usb.0,id=j72kbd -device usb-tablet,bus=j72usb.0,id=j72tablet)
echo "Functional TCG test only. No KVM timing."
exec timeout -k 4 450 qemu-system-aarch64 -machine "$machine",memory-backend=ram \
    -object memory-backend-file,id=ram,size=2048M,mem-path=ram,share=on "${cpu[@]}" \
    -no-reboot -qmp unix:state.sock,server=on,wait=off -kernel Image -dtb virt.dtb \
    -initrd guest.gz -append "$(cat args)" "${disks[@]}"
