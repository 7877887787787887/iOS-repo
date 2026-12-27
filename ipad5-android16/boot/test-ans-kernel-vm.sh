#!/usr/bin/env bash
# Disposable ARM64 guest only. No block devices, host shares or networking.
set -euo pipefail
umask 077
[[ $# == 4 ]] || { echo "Expected FULL_BUILD HELPER BUSYBOX CLANG_BIN" >&2; exit 2; }
build=$(realpath -e "$1")
here=$(dirname "$(realpath "$0")")
python3 -B "$here/check-ans-kernel.py" "$build"
helper=$(realpath -e "$2")
busybox=$(realpath -e "$3")
clang=$(realpath -e "$4")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
source "$here/prepare-ans-guest.sh"
args=(-cpu max -smp 2 -m 768 -nodefaults -display none -nic none -no-reboot)
qemu-system-aarch64 -machine virt,gic-version=3,dumpdtb=virt.dtb "${args[@]}"
test "$(fdtget virt.dtb / compatible)" = linux,dummy-virt
fdtput -t s virt.dtb / compatible linux,dummy-virt apple,j72t apple,s8003
for mode in refused ordinary; do
    prefix=
    if [[ $mode == refused ]]; then prefix='j72t.ans=receive-v1 '; fi
    printf '%sroot=/dev/test rootwait rw nr_cpus=2 arm64.nomops nokaslr panic=1\n' "$prefix" >first/orchard/cmdline
    (cd first && find . | cpio -o -H newc --owner=0:0 | gzip -1 >../guest.gz)
    : >ram
    timeout -k 3 90 qemu-system-aarch64 -machine virt,gic-version=3,memory-backend=ram \
        -object memory-backend-file,id=ram,size=768M,mem-path=ram,share=on \
        "${args[@]}" -kernel first/orchard/Image -initrd guest.gz -dtb virt.dtb \
        -append "arm64.nomops nokaslr nr_cpus=2 panic=1 rdinit=/init"
    python3 - "$mode" "$build/include/config/kernel.release" <<'PY'
from pathlib import Path
import mmap, re, sys
release = Path(sys.argv[2]).read_bytes().strip()
with open("ram", "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as ram:
    second = b"SECOND-" + release + b"-KEXEC"
    refused = b"REFUSAL-19-" + release + b"-ALIVE"
    required, forbidden = (refused, second) if sys.argv[1] == "refused" else (second, refused)
    markers = [b"MODULES-" + release + b"-LOADED", required]
    if sys.argv[1] == "ordinary":
        markers.extend([b"WRITABLE-" + release + b"-ROOT", b"BUSY-" + release + b"-RETAINED",
                        b"RELEASED-" + release + b"-BOTH"])
    for marker in markers:
        if ram.find(marker) < 0 or ram.find(forbidden) >= 0:
            for m in re.finditer(rb"(?:J72VM> |WRITABLE-7|RELEASED-7|insmod:|REFUSAL-[0-9]|Kernel panic - not syncing: Attempted|Orchard load failed:|mount: /|pivot_root: |switch_root: |/pivot: |/release: |/init: )[ -~]{1,120}", ram):
                print(m.group().decode())
            raise SystemExit("Unexpected guest evidence for " + marker.decode())
        print("PASS", marker.decode())
PY
done
