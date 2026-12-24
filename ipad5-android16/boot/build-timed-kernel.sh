#!/usr/bin/env bash
# Build a private copy of the matching kernel. Keep the source and baseline output intact.
set -euo pipefail
base=$(realpath "$1")
src=$base/kernel-android-source
old=$base/kernel-android-v2
here=$(cd "$(dirname "$0")" && pwd)
export PATH="$base/aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:/usr/bin:/usr/sbin:/bin"
export ARCH=arm64 LLVM=1
(cd "$old"; sha256sum -c - <<'HASH'
3aa14d6bc30f8627a5fc8f890da43190d78f88f41919adb7eaaff0abef01fd96  arch/arm64/boot/Image.gz
fd71826ff8046ac14305d9d23ec6cf8eabd4e8394f672068dab34f21ea7b03d5  .config
HASH
)
work=$(mktemp -d "$base/return-kernel-XXXXXXXX")
echo "$work"
cp -a --reflink=auto "$old" "$work/build"
python3 - "$src/kernel/reboot.c" "$here/j72t-return.inc" "$work/reboot.c" <<'PY'
from pathlib import Path
import sys
original, timer, dest = map(Path, sys.argv[1:])
source = original.read_text()
anchor = '#include <linux/uaccess.h>'
switch = 'mutex_lock(&system_transition_mutex);\n\tswitch (cmd) {'
if source.count(anchor) != 1 or source.count(switch) != 1:
    raise SystemExit("Unexpected reboot implementation")
source = source.replace(anchor, anchor+'\nstatic bool j72t_trial __ro_after_init;')
source += '\n' + timer.read_text()
dest.write_text(source.replace(switch, """mutex_lock(&system_transition_mutex);
    if (j72t_trial && READ_ONCE(kexec_image) &&
        (cmd == LINUX_REBOOT_CMD_RESTART || cmd == LINUX_REBOOT_CMD_RESTART2))
        cmd = LINUX_REBOOT_CMD_KEXEC;
    switch (cmd) {"""))
PY
export work src old
unshare -Ur -m bash -se <<'BUILD'
mount --make-rprivate /
mount --bind "$work/reboot.c" "$src/kernel/reboot.c"
mount --bind "$work/build" "$old"
make -C "$src" -j10 O="$old" Image.gz
BUILD
cmp "$old/.config" "$work/build/.config"
cmp "$old/include/generated/utsrelease.h" "$work/build/include/generated/utsrelease.h"
awk '$3=="vmlinux"' "$old/Module.symvers" | sort | cmp - <(sort "$work/build/vmlinux.symvers")
grep ' j72t_timer$' "$work/build/System.map"
sha256sum "$work/build/arch/arm64/boot/Image.gz"
