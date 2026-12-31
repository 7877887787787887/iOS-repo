#!/usr/bin/env bash
# Incrementally rebuild the reviewed USB service kernel in a fresh private copy.
set -euo pipefail
umask 077
dual=0
sched=0
hid=0
if [[ ${1:-} == --vm-input ]]; then dual=1; sched=1; hid=1; shift; fi
if [[ ${1:-} == --vm-scheduling ]]; then dual=1; sched=1; shift; fi
if [[ ${1:-} == --vm-dual ]]; then dual=1; shift; fi
[[ $# == 3 ]] || { echo "Expected WORKSPACE ORIGINAL_SERVICE_BUILD NEW_OUTPUT" >&2; exit 2; }
here=$(dirname "$(realpath "$0")")
base=$(realpath -e "$1")
old=$(realpath -e "$2")
out=$(realpath -m "$3")
src="$base/native-e136b3f/candidate/src"
h4="$src/drivers/gpu/drm/adbe/adbe_h4.c"
[[ $(cat "$src/../REVISION") == e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df ]]
sha256sum -c - <<HASH
2fb4a96bacc9cf4ebb5ee32ec25c0d9c37caaf1bbc4c771b97aff53200ac4320  $h4
d4dafb93a307f92a9413ce3c633ec2620ea1c3e0e1b1e813bf01cb827fbee591  $old/reboot.c
31b979ed507b18bca5ca74060eb8d648a7b503fd2bb31537349bf77da6eee466  $old/udc.c
56fe84b9a4ca033e34a39199370fa30d13e4000eff8249c6bf45a47457df292e  $old/build/.config
35847d97b19a2fee814bc235866ef98973171db753a11687e7743c6b55b99de2  $old/build/arch/arm64/boot/Image.gz
HASH
mkdir -m700 "$out"
cp -a --reflink=auto "$old/build" "$out/"
python3 -B - "$h4" "$out/adbe_h4.c" <<'PY'
from pathlib import Path
import sys
src, target = map(Path, sys.argv[1:])
text = src.read_text()
old = "static const u32 h4_formats[] = {\n\tDRM_FORMAT_XRGB8888,\n};"
if text.count(old) != 1 or text.count("h4_formats, ARRAY_SIZE(h4_formats),") != 1:
    raise ValueError("Unexpected H4 format declaration")
# The H4 code adopts the opaque boot plane. XRGB and ARGB have the same
# little-endian B,G,R byte positions. Leave the hardware pixel mode alone.
text = text.replace(old, old + """

static const u32 j72t_formats[] = {
    DRM_FORMAT_XRGB8888,
    DRM_FORMAT_ARGB8888, /* Alpha ignored on this one opaque primary. */
};""")
text = text.replace("h4_formats, ARRAY_SIZE(h4_formats),",
                    "formats, count,")
func = text.rindex("struct drm_device *drm = &h4->drm;", 0, text.index("formats, count,"))
i = text.index("int ret;",func) + len("int ret;")
text = text[:i] + """
    const u32 *formats = h4_formats;
    unsigned int count = ARRAY_SIZE(h4_formats);

    if (of_machine_is_compatible("apple,j72t") &&
        of_machine_is_compatible("apple,s8003")) {
        formats = j72t_formats;
        count = ARRAY_SIZE(j72t_formats);
    }
""" + text[i:]
target.write_text(text)
PY
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
export PATH="$base/aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:/usr/bin:/usr/sbin:/bin"
export KBUILD_BUILD_TIMESTAMP="Sun Dec 27 00:00:00 UTC 2026" KBUILD_BUILD_USER=j72t KBUILD_BUILD_HOST=private
export KBUILD_BUILD_VERSION=1 LC_ALL=C
reboot="$old/reboot.c"
if ((dual)); then
    echo "39709ab15f7744105e8bda16986e1445afe6f46a84b31089c515e7b2474425c6  $src/arch/arm64/kernel/smp_spin_table.c" | sha256sum -c -
    python3 -B - "$reboot" "$out/reboot.c" <<'DUAL'
from pathlib import Path
import sys
src, dest = map(Path, sys.argv[1:])
s = src.read_text()
for old, new in [('!strcmp(arg, "420")', '!strcmp(arg, "420-dual")'),
                 ('num_possible_cpus() != 1)', 'num_possible_cpus() != 2 ||\n        num_online_cpus() != 2)'),
                 ('J72t timed trial enabled', 'J72t dual timed trial enabled')]:
    if s.count(old) != 1:
        raise ValueError("Unexpected service timer")
    s = s.replace(old, new)
dest.write_text(s)
DUAL
    reboot="$out/reboot.c"
fi
if ((sched)); then
    python3 -IB "$here/prepare-h4-wakeup.py" "$src/drivers/base/power/wakeup_stats.c" "$out/wakeup_stats.c" \
        "$src/kernel/power/suspend.c" "$out/suspend.c"
    python3 -IB "$here/prepare-h4-scheduling.py" "$src/kernel/cgroup/cgroup-v1.c" "$out/cgroup-v1.c"
fi
if ((hid)); then
    python3 -IB "$here/prepare-h4-hid.py" "$src/drivers/hid/hid-core.c" "$out/hid-core.c"
fi
export old out src h4 reboot sched hid
unshare -Ur -m bash -se <<'BUILD'
set -eo pipefail
mount --make-rprivate /
mount -t tmpfs tmpfs /opt
mkdir /opt/j72t
mount --bind "$old/fw/firmware" /opt/j72t
mount --bind "$reboot" "$src/kernel/reboot.c"
mount --bind "$old/udc.c" "$src/drivers/usb/gadget/udc/core.c"
mount --bind "$out/adbe_h4.c" "$h4"
if ((sched)); then
    mount --bind "$out/cgroup-v1.c" "$src/kernel/cgroup/cgroup-v1.c"
    mount --bind "$out/suspend.c" "$src/kernel/power/suspend.c"
    mount --bind "$out/wakeup_stats.c" "$src/drivers/base/power/wakeup_stats.c"
fi
if ((hid)); then mount --bind "$out/hid-core.c" "$src/drivers/hid/hid-core.c"; fi
make -C "$src" O="$out/build" -j"$(nproc)" Image.gz
BUILD
cd "$out/build"
cmp "$old/build/.config" .config
cmp <(sort "$old/build/vmlinux.symvers") <(sort vmlinux.symvers)
grep ' j72t_formats$' System.map
grep ' j72t_renew_store$' System.map
grep ' j72t_usb_state_show$' System.map
python3 -B "$here/verify-builtin-firmware.py" "$old/fw/firmware" "$out/build"
if ((dual)); then
    for symbol in j72t_timer smp_spin_table_cpu_die smp_spin_table_cpu_kill; do
        grep " $symbol$" System.map
    done
    grep -aFq 'J72t dual timed trial enabled for 420 seconds' arch/arm64/boot/Image
    grep -aFq '420-dual' arch/arm64/boot/Image
fi
if ((sched)); then
    grep -aqF 'J72VM sched ' arch/arm64/boot/Image
    grep -aqF 'J72VM wake ' arch/arm64/boot/Image
    grep -aqF 'J72VM sleep ' arch/arm64/boot/Image
fi
if ((hid)); then grep -aqF 'J72VM HID read=' arch/arm64/boot/Image; fi
sha256sum arch/arm64/boot/Image.gz
