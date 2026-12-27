#!/usr/bin/env bash
# Disposable ARM64 guest only. No block devices, host shares or networking.
set -euo pipefail
umask 077
[[ $# == 4 || $# == 5 ]] || { echo "Expected FULL_BUILD HELPER BUSYBOX CLANG_BIN [ANS_PAIR]" >&2; exit 2; }
build=$(realpath -e "$1")
here=$(dirname "$(realpath "$0")")
python3 -B "$here/check-ans-kernel.py" "$build"
helper=$(realpath -e "$2")
busybox=$(realpath -e "$3")
clang=$(realpath -e "$4")
pair=
if [[ $# == 5 ]]; then pair=$(realpath -e "$5"); fi
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
source "$here/prepare-ans-guest.sh"
args=(-cpu max -smp 2 -m 768 -nodefaults -display none -nic none -no-reboot)
qemu-system-aarch64 -machine virt,gic-version=3,dumpdtb=virt.dtb "${args[@]}"
test "$(fdtget virt.dtb / compatible)" = linux,dummy-virt
fdtput -t s virt.dtb / compatible linux,dummy-virt apple,j72t apple,s8003
modes=(refused ordinary)
if [[ -n $pair ]]; then modes+=(receiver); fi
for mode in "${modes[@]}"; do
    start="arm64.nomops nokaslr nr_cpus=2 panic=1 rdinit=/init"
    prefix=
    if [[ $mode == refused ]]; then prefix='j72t.ans=receive-v1 '; fi
    printf '%sroot=/dev/test rootwait rw nr_cpus=2 arm64.nomops nokaslr panic=1\n' "$prefix" >first/orchard/cmdline
    if [[ $mode == receiver ]]; then
        # The VM lacks the Apple PCIe host. The real receiver must load,
        # then the outgoing kernel must refuse before device shutdown.
        (cd "$pair"
         echo 'b7de3332bdb3fa6653307ee0b810be3cbd7f9ac215fb77cbdf2c37af0cc01708  SHA256SUMS' | sha256sum -c -
         sha256sum -c SHA256SUMS)
        cmp first/orchard/Image "$pair/Image"
        mv first/orchard/initrd first/orchard/fallback.initrd
        mv first/orchard/cmdline first/orchard/fallback.args
        "$clang/clang" --target=aarch64-linux-gnu -nostdlib -static -fuse-ld=lld \
            -Wl,-z,max-page-size=65536 -x assembler -o first/bin/unload - <<'ASM'
.global _start
_start:
    mov x0, #-1
    mov x1, #-1
    mov x2, #0
    mov x3, #0
    mov x4, #1 // KEXEC_FILE_UNLOAD
    mov x8, #294
    svc #0
    neg x0, x0
    mov x8, #93
    svc #0
ASM
        cp "$pair/initrd" first/orchard/initrd
        cp "$pair/receiver.args" first/orchard/cmdline
        grep -q '^j72t.ans=receive-v1 rdinit=/j72t-preinit ' first/orchard/cmdline
        tr '\n' '\0' <first/orchard/cmdline >cmd.bin
        source "$here/compile-vm-loader.sh"
        start="j72t-vm-switch $start"
    fi
    (cd first && find . | cpio -o -H newc --owner=0:0 | gzip -1 >../guest.gz)
    : >ram
    truncate -s 768M ram
    timeout -k 3 90 qemu-system-aarch64 -machine virt,gic-version=3,memory-backend=ram \
        -object memory-backend-file,id=ram,size=768M,mem-path=ram,share=on \
        "${args[@]}" -kernel first/orchard/Image -initrd guest.gz -dtb virt.dtb \
        -append "$start" &
    guest=$!
    result=0
    python3 - "$mode" "$build/include/config/kernel.release" "$guest" <<'PY' || result=$?
from pathlib import Path
import mmap, re, sys, time
release = Path(sys.argv[2]).read_bytes().strip()
with open("ram", "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as ram:
    second = b"SECOND-" + release + b"-KEXEC"
    refused = b"REFUSAL-19-" + release + b"-ALIVE"
    required, forbidden = (second, refused) if sys.argv[1] == "ordinary" else (refused, second)
    markers = [b"MODULES-" + release + b"-LOADED", required]
    if sys.argv[1] == "receiver":
        forbidden = b"Run /j72t-preinit as init process"
        markers.extend([b"UNLOADED-" + release + b"-ANDROID", second])
    if sys.argv[1] == "ordinary":
        markers.extend([b"WRITABLE-" + release + b"-ROOT", b"BUSY-" + release + b"-RETAINED",
                        b"RELEASED-" + release + b"-BOTH"])
    seen = set()
    deadline = time.monotonic() + 96
    while True:
        alive = Path("/proc", sys.argv[3]).exists()
        if ram.find(forbidden) >= 0:
            raise SystemExit("Unexpected guest event " + forbidden.decode())
        for marker in markers:
            if marker not in seen and ram.find(marker) >= 0:
                seen.add(marker)
                print("PASS", marker.decode(), flush=True)
        if not alive or time.monotonic() >= deadline:
            break
        time.sleep(0.1)
    if sys.argv[1] == "receiver" and ram.find(b"Run /j72t-preinit as init process") >= 0:
        raise SystemExit("Unexpected Android execution on unsupported hardware")
    for marker in markers:
        if marker not in seen:
            for m in re.finditer(rb"(?:J72VM> |WRITABLE-7|RELEASED-7|insmod:|REFUSAL-[0-9]|Kernel panic - not syncing: Attempted|Orchard load failed:|mount: /|pivot_root: |switch_root: |/pivot: |/release: |/init: )[ -~]{1,120}", ram):
                print(m.group().decode())
            raise SystemExit("Unexpected guest evidence for " + marker.decode())
PY
    wait "$guest"
    [[ $result == 0 ]] || exit "$result"
done
