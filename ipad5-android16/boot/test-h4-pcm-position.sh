#!/usr/bin/env bash
# Build on x86-64 Linux. Run the resulting test on an ARM64 Linux host.
set -euo pipefail
umask 077
boot=$(dirname "$(realpath -e "$0")")
aosp=$(realpath -e "$1")
out=$(realpath -m "$2")
[[ ! -e $out && ! -L $out ]]
bin="$aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin"
tmp=$(mktemp -d)
trap 'rm -f "$tmp"/{position.ld,position.o,position.elf,position.bin,test.o,test.ld,check,method.bin}; rmdir "$tmp"' EXIT
cd "$tmp"
python3 -IB - "$boot" "$aosp" <<'PY'
from pathlib import Path
import runpy, sys
boot, aosp = map(Path, sys.argv[1:])
runpy.run_path(str(boot / "build-h4-pcm-apex.py"))["position"](aosp, Path.cwd())
PY
"$bin/clang++" --target=aarch64-linux-gnu -O2 -fno-exceptions -fno-rtti -ffreestanding \
    -c "$boot/test-h4-pcm-position.cpp" -o test.o
cat >test.ld <<'LD'
SECTIONS {
    .rodata 0x3f0000 : { *(.rodata*) }
    .method 0x403ffc : { position.o(.text.entry) position.o(.text) }
    .alsa 0x40885c : { test.o(.alsa) }
    .text : { test.o(.text) }
}
LD
"$bin/ld.lld" -static -T test.ld position.o test.o -o check
"$bin/llvm-objcopy" -O binary -j .method check method.bin
cmp position.bin method.bin
install -m 700 check "$out"
