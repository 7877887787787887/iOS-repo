#!/usr/bin/env bash
# Private J72t cold trial only. Never upload the output or its embedded firmware.
set -euo pipefail
umask 077
service=0
if [[ ${1:-} == --service ]]; then service=1; shift; fi
[[ $# == 6 ]] || { echo "Expected CANDIDATE SAVED_BUILD AOSP SINGLE_CPU_REBOOT_C VENDOR_IMG NEW_OUTPUT" >&2; exit 2; }
src=$(realpath -e "$1")/src
saved=$(realpath -e "$2")
aosp=$(realpath -e "$3")
reboot=$(realpath -e "$4")
vendor=$(realpath -e "$5")
out=$(realpath -m "$6")
here=$(dirname "$(realpath "$0")")
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
export PATH="$aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:/usr/bin:/usr/sbin:/bin"
export KBUILD_BUILD_TIMESTAMP="Sun Dec 27 00:00:00 UTC 2026" KBUILD_BUILD_USER=j72t KBUILD_BUILD_HOST=private
export KBUILD_BUILD_VERSION=1 LC_ALL=C
[[ $(cat "$src/../REVISION") == e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df ]]
sha256sum -c - <<HASH
89cc837bfe61a690ea84920c9ca489a462dc28d97191d31212208f9365f2461d  $src/kernel/reboot.c
3528dd8bbedcd361f7ab2ed372c05f71dfabaecddc767ae285aba4951123770f  $reboot
39709ab15f7744105e8bda16986e1445afe6f46a84b31089c515e7b2474425c6  $src/arch/arm64/kernel/smp_spin_table.c
1e8f4b4cbad4610b71424bab4c47eac4edcd675f6efc13afd0e4d74474a6f96a  $saved/.config
d0ed122661f5c054abbb401f6845254ccda0bbdfbc9c24660c3fc59757faf387  $saved/Module.symvers
a0e2080690a287486a0efb79f28e3ee866bbde60261c9b7f11df506b8059318a  $vendor
HASH
mkdir -m700 "$out"
mkdir "$out/fw" "$out/build"
cp "$reboot" "$out/reboot.c"
debugfs -R "rdump /firmware $out/fw" "$vendor"
fw="$out/fw/firmware"
names=$(python3 -B "$here/verify-builtin-firmware.py" "$fw")
cp "$saved/.config" "$out/build/.config"
"$src/scripts/config" --file "$out/build/.config" --set-str EXTRA_FIRMWARE "$names" --set-str EXTRA_FIRMWARE_DIR /opt/j72t
if ((service)); then
    sha256sum -c - <<HASH
17d0d78f3de3d3dbf28d7136496a1a92c5e3744791b3221269b58c0aecd91041  $src/drivers/usb/gadget/udc/core.c
6b1f4681f75ca6bc30ba8ab81f618073a222b4a45eb698020535d5c64c8a4716  $here/j72t-android-usb.inc
cb48e150fa7902170427f516601ef81e074fd3f87fddd16d8d73ea04e16d2ecc  $here/j72t-return.inc
1fa9c574a99330abdf28889e1dff263ffeaeb644dc41c0cd5363255f6a47fe58  $here/j72t-service-return.inc
HASH
    python3 -B - "$out/reboot.c" "$here" <<'PYTHON'
import sys
from pathlib import Path
p, here = map(Path, sys.argv[1:])
s = p.read_bytes()
old = (here / "j72t-return.inc").read_bytes()
if not s.endswith(old):
    raise SystemExit("Wrong timer input")
p.write_bytes(s[:-len(old)] + (here / "j72t-service-return.inc").read_bytes())
PYTHON
    cat "$src/drivers/usb/gadget/udc/core.c" "$here/j72t-android-usb.inc" > "$out/udc.c"
fi
export src out fw service
unshare -Ur -m bash -se <<'BUILD'
set -eo pipefail
mount --make-rprivate /
mount -t tmpfs tmpfs /opt
mkdir /opt/j72t
mount --bind "$fw" /opt/j72t
mount --bind "$out/reboot.c" "$src/kernel/reboot.c"
if ((service)); then
    mount --bind "$out/udc.c" "$src/drivers/usb/gadget/udc/core.c"
fi
make -C "$src" O="$out/build" olddefconfig
make -C "$src" O="$out/build" -j"$(nproc)" Image.gz
BUILD
cd "$out/build"
cmp <(grep -v '^CONFIG_EXTRA_FIRMWARE' "$saved/.config") <(grep -v '^CONFIG_EXTRA_FIRMWARE' .config)
grep -Fxq "CONFIG_EXTRA_FIRMWARE=\"$names\"" .config
grep -Fxq 'CONFIG_EXTRA_FIRMWARE_DIR="/opt/j72t"' .config
grep -Fxq "7.3.0-rc1$LOCALVERSION" include/config/kernel.release
awk '$3=="vmlinux"' "$saved/Module.symvers" | sort | cmp - <(sort vmlinux.symvers)
for symbol in j72t_timer smp_spin_table_cpu_die smp_spin_table_cpu_kill; do
    grep " $symbol$" System.map
done
python3 -B "$here/verify-builtin-firmware.py" "$fw" "$out/build"
if ((service)); then
    grep ' j72t_renew_store$' System.map
    grep ' j72t_usb_state_show$' System.map
    grep -aFq 'J72t timed trial enabled for 420 seconds' arch/arm64/boot/Image
fi
sha256sum arch/arm64/boot/Image.gz
