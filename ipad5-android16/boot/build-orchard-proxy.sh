#!/usr/bin/env bash
# Offline native ARM64 build of the standalone Orchard USB proxy, without
# kernel, autoboot configuration or transport to the tablet.
set -euo pipefail
umask 077
[[ $# == 2 && $(uname -m) == aarch64 ]]
source_dir=$(realpath -e "$1")
rev=b36a3d698ea77b4e14a8ebe89549eed8716e3705
[[ $(git -C "$source_dir" rev-parse HEAD) == "$rev" ]]
mkdir -m700 "$2"
cd "$2"
mkdir src
git -C "$source_dir" archive "$rev" | tar -x -C src
export CARGO_NET_OFFLINE=true M1N1_VERSION_TAG="j72t-${rev:0:8}"
make -C src -j4 CHAINLOADING=1 EXTRA_CFLAGS=-g0 build/m1n1.bin >build.log 2>&1 ||
    { tail -20 build.log >&2; exit 1; }
grep -Fx '#define CHAINLOADING' src/build/build_cfg.h
grep -Fx "#define BUILD_TAG \"$M1N1_VERSION_TAG\"" src/build/build_tag.h
readelf -h src/build/m1n1-raw.elf | grep -E 'Machine: +AArch64'
nm src/build/m1n1-raw.elf >symbols
for sym in uartproxy_run usb_iodev_init kboot_boot apcie_nvme_init bootmgr_start; do
    grep -E " T $sym$" symbols
done
strings src/build/m1n1.bin | grep -Fx 'Running proxy...'
install -m600 src/build/m1n1.bin m1n1.bin
printf '%s\n' "$rev" >revision
sha256sum revision m1n1.bin >SHA256SUMS
sha256sum -c SHA256SUMS
