#!/usr/bin/env bash
# Build a private copy of the matching kernel. Keep the source and baseline output intact.
set -euo pipefail
base=$(realpath "$1")
src=$base/kernel-android-source
old=$base/kernel-android-v2
here=$(cd "$(dirname "$0")" && pwd)
export PATH="$base/aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:/usr/bin:/usr/sbin:/bin"
export ARCH=arm64 LLVM=1
if [[ $# == 2 ]]; then
candidate=$(realpath "$2")
src=$candidate/src
old=$candidate/build
export LOCALVERSION=-j72t-android-dev16k
test "$(cat "$candidate/REVISION")" = e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df
test "$(cat "$old/include/config/kernel.release")" = "7.3.0-rc1$LOCALVERSION"
python3 -B "$here/prepare-orchard-drivers.py" --check-config "$old/.config"
(cd "$candidate"; sha256sum -c - <<'HASH'
89cc837bfe61a690ea84920c9ca489a462dc28d97191d31212208f9365f2461d  src/kernel/reboot.c
1e8f4b4cbad4610b71424bab4c47eac4edcd675f6efc13afd0e4d74474a6f96a  build/.config
e7a0a0c4d77849ea73e15e35b755aec563d57eaa8ba56d6138c898f351189358  build/arch/arm64/boot/dts/apple/s8003-j72t.dtb
HASH
)
elif [[ $# == 1 ]]; then
(cd "$old"; sha256sum -c - <<'HASH'
3aa14d6bc30f8627a5fc8f890da43190d78f88f41919adb7eaaff0abef01fd96  arch/arm64/boot/Image.gz
fd71826ff8046ac14305d9d23ec6cf8eabd4e8394f672068dab34f21ea7b03d5  .config
HASH
)
else
    exit 2
fi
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
