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
python3 -B "$here/check-ans-kernel.py" "$build"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
mkdir -p first/{bin,dev,proc,sys,receiver} result
install -m755 "$busybox" first/bin/busybox
echo '61781806ad3650b0b9d2b3fc6971e2bffdca967af1a95375abd0578bafff14fb  first/bin/busybox' | sha256sum -c -
ln -s busybox first/bin/sh
install -m755 "$here/ans-ram-init.sh" first/init
cp "$pair"/{Image,initrd,receiver.args,SHA256SUMS,HOST-ONLY.txt,s8003-j72t.dtb} first/receiver/
(
    cd first/receiver
    echo 'b7de3332bdb3fa6653307ee0b810be3cbd7f9ac215fb77cbdf2c37af0cc01708  SHA256SUMS' | sha256sum -c -
    sha256sum -c SHA256SUMS
    cmp Image "$build/arch/arm64/boot/Image"
    cp Image HOST-ONLY.txt s8003-j72t.dtb ../../result/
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
printf '%s\n' 'rdinit=/init nr_cpus=2 console=tty0 loglevel=7' >sender.args
sha256sum HOST-ONLY.txt Image initrd s8003-j72t.dtb sender.args >SHA256SUMS
mkdir "$out"
cp ./* "$out/"
sha256sum initrd
