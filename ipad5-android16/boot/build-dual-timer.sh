#!/usr/bin/env bash
# A separate two-CPU recovery candidate for the disposable NVMe VM.
set -euo pipefail
umask 077
[[ $# == 4 ]] || { echo "Expected CANDIDATE SAVED_BUILD AOSP NEW_OUTPUT" >&2; exit 2; }
src=$(realpath -e "$1")/src
saved=$(realpath -e "$2")
aosp=$(realpath -e "$3")
out=$(realpath -m "$4")
here=$(dirname "$(realpath "$0")")
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
export PATH="$aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:/usr/bin:/usr/sbin:/bin"
[[ $(cat "$src/../REVISION") == e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df ]]
sha256sum -c - <<HASH
89cc837bfe61a690ea84920c9ca489a462dc28d97191d31212208f9365f2461d  $src/kernel/reboot.c
39709ab15f7744105e8bda16986e1445afe6f46a84b31089c515e7b2474425c6  $src/arch/arm64/kernel/smp_spin_table.c
1e8f4b4cbad4610b71424bab4c47eac4edcd675f6efc13afd0e4d74474a6f96a  $saved/.config
d0ed122661f5c054abbb401f6845254ccda0bbdfbc9c24660c3fc59757faf387  $saved/Module.symvers
HASH
mkdir "$out"
cp "$saved/.config" "$out/.config"
python3 - "$src/kernel/reboot.c" "$here/j72t-return.inc" "$out/reboot.c" <<'PY'
import hashlib, sys
from pathlib import Path
source, timer, dest = map(Path, sys.argv[1:])
text = source.read_text().replace('#include <linux/uaccess.h>',
    '#include <linux/uaccess.h>\nstatic bool j72t_trial __ro_after_init;')
text = text.replace('mutex_lock(&system_transition_mutex);\n\tswitch (cmd) {', """mutex_lock(&system_transition_mutex);
    if (j72t_trial && READ_ONCE(kexec_image) &&
        (cmd == LINUX_REBOOT_CMD_RESTART || cmd == LINUX_REBOOT_CMD_RESTART2))
        cmd = LINUX_REBOOT_CMD_KEXEC;
    switch (cmd) {""")
text += '\n' + timer.read_text()
if hashlib.sha256(text.encode()).hexdigest() != '3528dd8bbedcd361f7ab2ed372c05f71dfabaecddc767ae285aba4951123770f':
    raise SystemExit("Unrecognized single-core recovery source")
text = text.replace('!strcmp(arg, "300")', '!strcmp(arg, "300-dual")')
text = text.replace('num_possible_cpus() != 1)', 'num_possible_cpus() != 2 ||\n        num_online_cpus() != 2)')
text = text.replace('J72t timed trial enabled', 'J72t dual timed trial enabled')
dest.write_text(text)
PY
export src out
unshare -Ur -m bash -se <<'BUILD'
mount --make-rprivate /
mount --bind "$out/reboot.c" "$src/kernel/reboot.c"
make -C "$src" O="$out" olddefconfig
make -C "$src" O="$out" -j12 Image.gz
BUILD
cmp "$out/.config" "$saved/.config"
cmp "$out/include/generated/utsrelease.h" "$saved/include/generated/utsrelease.h"
awk '$3=="vmlinux"' "$saved/Module.symvers" | sort | cmp - <(sort "$out/vmlinux.symvers")
for symbol in j72t_timer smp_spin_table_cpu_die smp_spin_table_cpu_kill; do
    grep " $symbol$" "$out/System.map"
done
sha256sum "$out/arch/arm64/boot/Image.gz"
