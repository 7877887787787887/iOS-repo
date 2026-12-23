#!/usr/bin/env bash
# Cross-link an isolated copy using Android 16 J72t build artifacts.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$here/j72t-ui-product/android-stage/graphics
cd "${J72T_WORK:?Set J72T_WORK}/aosp"
bin=prebuilts/clang/host/linux-x86/clang-r547379/bin
bionic=out-j72t/soong/.intermediates/bionic/libc
libs=out-j72t/target/product/j72t-port/system/lib64
abi=android_arm64_armv8-a
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
out=$tmp/j72t-display-probe
nice -n 18 cc -std=c17 -Wall -Wextra -Werror -O2 -fsanitize=address,undefined \
    "$here/test-display-pixels.c" -o "$tmp/pixels"
"$tmp/pixels"
nice -n 18 "$bin/clang" -target aarch64-linux-android36 -std=c17 -Wall -Wextra -Werror \
    -O2 -fPIE -pie -nostdlibinc -nostdlib -fuse-ld=lld -D__BIONIC_NO_PAGE_SIZE_MACRO \
    -Iframeworks/native/libs/nativewindow/include -Iframeworks/native/libs/arect/include \
    -Iexternal/vulkan-headers/include -isystem bionic/libc/include \
    -isystem bionic/libc/kernel/uapi/asm-arm64 -isystem bionic/libc/kernel/uapi \
    -isystem bionic/libc/kernel/android/scsi -isystem bionic/libc/kernel/android/uapi \
    -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64 \
    "$bionic/crtbegin_dynamic/$abi/crtbegin_dynamic.o" "$src/display_probe.c" \
    "$libs/libnativewindow.so" "$libs/libvulkan.so" "$bionic/libc/${abi}_shared/libc.so" \
    "$bionic/crtend_android/$abi/crtend_android.o" -o "$out"
python3 -B - "$here/check-j72t-ui.py" "$out" <<'PY'
from pathlib import Path
import runpy,sys,subprocess,re
exe = Path(sys.argv[2])
runpy.run_path(sys.argv[1])['check_elf'](exe.read_bytes(), str(exe))
details = subprocess.check_output(['readelf','-Wld',exe],text=True)
assert 'Requesting program interpreter: /system/bin/linker64' in details
assert set(re.findall(r'Shared library: \[(.*?)\]', details)) == {'libc.so','libnativewindow.so','libvulkan.so'}
print('ARM64 ELF, Android interpreter, three system library dependencies and 16 KiB LOAD alignment passed.')
PY
mkdir -p "$here/android-probes"
cp "$out" "$here/android-probes/"
cd "$here/android-probes"
sha256sum j72t-display-probe > display-probe.sha256
sha256sum -c display-probe.sha256
