#!/usr/bin/env bash
# Extract and test the pinned Mesa mapping functions with NDK constants.
set -euo pipefail
[[ $# == 3 ]] || { echo 'Expected MESA25_SOURCE NDK_SYSROOT VULKAN_HEADERS' >&2; exit 2; }
mesa=$(realpath -e "$1")
ndk=$(realpath -e "$2")
vulkan=$(realpath -e "$3")
here=$(dirname "$(realpath -e "$0")")
[[ $(git -C "$mesa" rev-parse HEAD) == 1ab807486dbc8cd2a1bb6c10d2ebebc5e545faca ]]
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/src/imagination/vulkan" "$tmp/src/vulkan/runtime"
cp "$mesa/src/imagination/vulkan/"{pvr_device.c,pvr_private.h,pvr_image.c} "$tmp/src/imagination/vulkan/"
cp "$mesa/src/vulkan/runtime/vk_android.c" "$tmp/src/vulkan/runtime/"
patch -s -d "$tmp" -p1 < "$here/pvr-ahb-import-experimental.patch"
python3 - "$mesa" "$ndk" "$tmp" <<'PY'
from pathlib import Path
import re
import sys
mesa, ndk, tmp = map(Path, sys.argv[1:])
source = (tmp / 'src/vulkan/runtime/vk_android.c').read_text()
header = (ndk / 'usr/include/android/hardware_buffer.h').read_text()
graphics = (mesa.parent.parent / 'system/core/libsystem/include/system/graphics-base-v1.0.h').read_text()
if not re.search(r'^\s*HAL_PIXEL_FORMAT_BGRA_8888\s*=\s*5\s*,', graphics, re.M):
    raise SystemExit('Unexpected Android BGRA format constant')
chunks = []
for start in ('VkFormat\nvk_ahb_format_to_image_format(',
              'uint32_t\nvk_image_format_to_ahb_format(',
              'uint64_t\nvk_image_usage_to_ahb_usage('):
    if source.count(start) != 1:
        raise SystemExit('Unexpected Mesa mapping source')
    pos = source.index(start)
    chunks.append(source[pos:source.index('\n}\n', pos) + 3])
text = '\n'.join(chunks)
constants = sorted(set(re.findall(r'AHARDWAREBUFFER_(?:FORMAT|USAGE)_[A-Z0-9_]+', text)) |
                   {'AHARDWAREBUFFER_FORMAT_BLOB'})
lines = []
for name in constants:
    values = re.findall(r'^\s*' + name + r'\s*=\s*([^,\n]+),', header, re.M)
    if name == 'AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM' and not values:
        stub = (mesa / 'include/android_stub/vndk/hardware_buffer.h').read_text()
        values = re.findall(r'^\s*' + name + r'\s*=\s*([^,\n]+),', stub, re.M)
    if len(values) != 1 or not re.fullmatch(r'[0-9xXa-fA-FUL<>| ()]+', values[0]):
        raise SystemExit('Unexpected NDK constant ' + name)
    lines.append('#define ' + name + ' (' + values[0] + ')\n')
(tmp / 'ahb-constants.inc').write_text(''.join(lines))
(tmp / 'mesa-ahb-mapping.inc').write_text(text)
PY
cc -std=gnu11 -Wall -Wextra -Werror -DANDROID_API_LEVEL=35 \
    -I"$tmp" -I"$vulkan" "$here/test-mesa-ahb-mapping.c" -o "$tmp/test"
"$tmp/test"
echo 'PASS pinned Mesa format and usage mapping checks'
