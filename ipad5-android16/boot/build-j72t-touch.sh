#!/usr/bin/env bash
# Build an offline J72t-only touch timing candidate for the pinned Android kernel.
set -euo pipefail
umask 077
[[ $# == 4 ]] || { echo "Usage: $0 CANDIDATE SAVED_BUILD AOSP NEW_OUTPUT" >&2; exit 2; }
candidate=$(realpath -e "$1")
old=$(realpath -e "$2")
clang=$(realpath -e "$3/prebuilts/clang/host/linux-x86/clang-r547379/bin")
[[ $(cat "$candidate/REVISION") == e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df ]]
src=$candidate/src
(cd "$old"; sha256sum -c - <<'HASH'
1e8f4b4cbad4610b71424bab4c47eac4edcd675f6efc13afd0e4d74474a6f96a  .config
d0ed122661f5c054abbb401f6845254ccda0bbdfbc9c24660c3fc59757faf387  Module.symvers
HASH
)
mkdir -- "$4"
d=$(realpath -e "$4")
mkdir "$d/build" "$d/module"
export PATH="$clang:/usr/bin:/usr/sbin:/bin"
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
cp "$old/.config" "$old/Module.symvers" "$d/build/"
make -s -C "$src" -j6 O="$d/build" modules_prepare
cmp "$old/.config" "$d/build/.config"
here=$(dirname "$(realpath "$0")")
touchsrc=$src/drivers/input/touchscreen
(cd "$touchsrc" && sha256sum -c - <<'HASH'
c6fe1127c985cbc26ee0c073d20f124b8702d07138df743bcadee816c8cb16f4  apple_z2.c
7927d59efcd443535bdf327cf4d796e563737815e37c6223bc39145e23d6808c  apple_z2_j72.h
799376135e2e7703b58ba13fb13658d9aa8d197f22353c9f3aed5eaab63006f5  apple_z2_d21.h
f0d247675c1a5e91bed5ae85c60a1d2b34c106117e3a13adf9c192203ca074fe  apple_z2_n61.h
HASH
)
cp "$touchsrc"/apple_z2{.c,_j72.h,_d21.h,_n61.h} "$d/module/"
cp "$here/j72t-z2-rate.inc" "$d/module/"
python3 - "$d/module/apple_z2.c" <<'PATCH'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
s = s.replace('#include "apple_z2_j72.h"', '''#include "apple_z2_j72.h"
#include "j72t-z2-rate.inc"

static bool j72t_responsive = true;
module_param_named(j72t_responsive, j72t_responsive, bool, 0644);
MODULE_PARM_DESC(j72t_responsive, "Use bounded J72t polling delays");''')
s = s.replace("bool j72_contacts_active;", "bool j72_contacts_active;\n\tbool j72t_board;")
a = s.index("static void apple_z2_j72_work(struct work_struct *work)\n{")
b = s.index("static int apple_z2_j72_finish_boot(", a)
worker, boot = s[a:b], s[b:]
delay = "schedule_delayed_work(&z2->j72_work, msecs_to_jiffies(25));"
if worker.count(delay) != 1 or boot.count(delay) != 1:
    raise SystemExit("Unknown J72 work scheduling")
worker = worker.replace(delay, '''schedule_delayed_work(&z2->j72_work,
		msecs_to_jiffies(j72t_poll_ms(READ_ONCE(j72t_responsive),
			z2->j72t_board, z2->j72_contacts_active,
			z2->j72_layout_drops || z2->j72_bad_frames)));''')
# Keep the first sample and controller start timings unchanged.
boot = boot.replace(delay, '''z2->j72t_board = of_device_is_compatible(of_root, "apple,j72t") &&
				 of_device_is_compatible(of_root, "apple,s8003");
		''' + delay, 1)
p.write_text(s[:a] + worker + boot)
PATCH
echo 'obj-m := apple_z2.o' > "$d/module/Makefile"
make -s -C "$src" -j6 O="$d/build" M="$d/module" modules
ko=$d/module/apple_z2.ko
modinfo -F vermagic "$ko" | grep -F '7.3.0-rc1-j72t-android-dev16k '
modinfo -F parm "$ko" | grep '^j72t_responsive:'
python3 - "$here/../kernel/check-module-versions.py" "$ko" "$old/Module.symvers" <<'ABI'
from pathlib import Path
import sys, runpy
check = runpy.run_path(sys.argv[1])
symbols = check["imports"](Path(sys.argv[2]).read_bytes())
exports = {row.split()[1]: int(row.split()[0], 16)
           for row in Path(sys.argv[3]).read_text().splitlines()}
if not symbols or any(exports.get(k) != v for k, v in symbols.items()):
    raise SystemExit("J72t touchscreen module version mismatch")
print("PASS versioned Android touchscreen imports", len(symbols))
ABI
sha256sum "$ko"
