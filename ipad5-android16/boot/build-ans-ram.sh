#!/usr/bin/env bash
# Produce a host-only, RAM-only load/unload rehearsal. Never publish a boot entry.
set -euo pipefail
umask 077
[[ $# == 5 ]] || { echo "Expected FULL_BUILD ANS_PAIR BUSYBOX CLANG_BIN NEW_OUTPUT" >&2; exit 2; }
here=$(dirname "$(realpath "$0")")
build=$(realpath -e "$1")
pair=$(realpath -e "$2")
busybox=$(realpath -e "$3")
clang=$(realpath -e "$4")
out=$(realpath -m "$5")
[[ ! -e $out ]]
orchard=0
if [[ -f "$build/orchard-sender.sha256" ]]; then
    python3 -B "$here/check-orchard-sender.py" "$build"
    orchard=1
else
    python3 -B "$here/check-ans-kernel.py" "$build"
fi
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
mkdir -p first/{bin,dev,proc,sys,receiver} result
install -m755 "$busybox" first/bin/busybox
echo '61781806ad3650b0b9d2b3fc6971e2bffdca967af1a95375abd0578bafff14fb  first/bin/busybox' | sha256sum -c -
ln -s busybox first/bin/sh
for option in USB_DWC2 USB_GADGET USB_LIBCOMPOSITE USB_F_ACM USB_CONFIGFS_ACM PHY_APPLE_AUSB CONFIGFS_FS; do
    grep -qx "CONFIG_${option}=y" "$build/.config"
done
install -m600 "$here/ans-ram-status.sh" first/ram-status
install -m600 "$here/ans-release.sh" first/ans-release.sh
cp "$here/j72t-preinit" preinit
echo '31fd01c7852184b5534bac24e90b575fdf12f86d0d5d4a6fada664cc2b915162  preinit' | sha256sum -c -
sed -n '/^start_status() {/,/^clean_ext4() {/ { /^clean_ext4() {/!p; }' preinit >first/usb-functions
{
    echo 'set -eu'
    echo 'bb=/bin/busybox'
    sed -n '/^check_memory() {/,/^}$/p' preinit
    cat <<'CHECK'
check_memory "$1"
hmb="$1/reserved-memory/nvme-hmb@0"
test ! -e "$hmb/reusable"
link="$1/soc/pcie@610000000/apple,nvme-hmb"
test "$("$bb" wc -c < "$link")" -eq 4
ref=$("$bb" hexdump -v -e '1/1 "%02x"' "$link")
test "$ref" != 00000000
test "$ref" != ffffffff
test "$ref" = "$("$bb" hexdump -v -e '1/1 "%02x"' "$hmb/phandle")"
CHECK
} >first/memory-check
grep -qx 'stop_status() {' first/usb-functions
grep -qx 'check_memory() {' first/memory-check
install -m755 "$here/ans-ram-init.sh" first/init
if [[ $orchard == 1 ]]; then
    sed -i 's/7.3.0-rc1-j72t-android-dev16k/7.3.0-rc1-orchard-j72t-ans-16k/' first/init
    grep -Fq '7.3.0-rc1-orchard-j72t-ans-16k' first/init
fi
grep -q ' t j72t_ans_status_show$' "$build/System.map"
install -m600 "$here/ans-ram-storage.sh" first/storage-check
mkdir first/storage
cp "$build/drivers/nvme/host/"{nvme-core,nvme}.ko first/storage/
(
    cd first/storage
    sha256sum nvme-core.ko nvme.ko >SHA256SUMS
)
cp "$pair"/{Image,initrd,receiver.args,SHA256SUMS,HOST-ONLY.txt,s8003-j72t.dtb} first/receiver/
(
    cd first/receiver
    echo 'baa86a582d7556505b2c7ddf717bbbe94ff2a980d56daec123229e9c3a3ee2e2  SHA256SUMS' | sha256sum -c -
    sha256sum -c SHA256SUMS
    if [[ $orchard == 1 ]]; then
        cp "$build/arch/arm64/boot/Image" ../../result/Image
        python3 -B - "$here" "$build" <<'TREE'
from pathlib import Path
import runpy, sys
tool = runpy.run_path(str(Path(sys.argv[1]) / "prepare-ans-pair.py"))
tool["make_tree"](Path(sys.argv[2]), Path("../../result/s8003-j72t.dtb"))
TREE
        cmp s8003-j72t.dtb ../../result/s8003-j72t.dtb
        cp HOST-ONLY.txt ../../result/
    else
        cmp Image "$build/arch/arm64/boot/Image"
        cp Image HOST-ONLY.txt s8003-j72t.dtb ../../result/
    fi
)
tr '\n' '\0' <first/receiver/receiver.args >cmd.bin
source "$here/compile-vm-loader.sh"
source "$here/compile-ans-unload.sh"
(
    cd first
    find . -exec touch -h -d @0 {} +
    find . -print0 | LC_ALL=C sort -z | cpio --null --reproducible -o -H newc --owner=0:0 | gzip -n -1 >../result/initrd
)
cd result
printf '%s\n' 'rdinit=/init nr_cpus=2 console=tty0 loglevel=7 j72t.usbtrace=1' >sender.args
sha256sum HOST-ONLY.txt Image initrd s8003-j72t.dtb sender.args >SHA256SUMS
mkdir "$out"
cp ./* "$out/"
sha256sum initrd
