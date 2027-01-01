#!/usr/bin/env bash
# Exercise the actual patched allocator with a simulated winsys. No GPU access.
set -euo pipefail
[[ $# == 1 ]] || { echo 'Expected pinned Mesa 25 source checkout' >&2; exit 2; }
src=$(realpath -e "$1")
here=$(dirname "$(realpath -e "$0")")
[[ $(git -C "$src" rev-parse HEAD) == 1ab807486dbc8cd2a1bb6c10d2ebebc5e545faca ]]
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/src/imagination/vulkan" "$tmp/src/vulkan/runtime"
cp "$src/src/vulkan/runtime/vk_android.c" "$tmp/src/vulkan/runtime/vk_android.c"
for file in pvr_device.c pvr_private.h pvr_image.c; do
    cp "$src/src/imagination/vulkan/$file" "$tmp/src/imagination/vulkan/$file"
done
patch -s -d "$tmp" -p1 < "$here/pvr-ahb-import-experimental.patch"
python3 - "$tmp" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1])
source = (root / 'src/imagination/vulkan/pvr_device.c').read_text()
start = source.index('static void free_memory(')
end = source.index('VkResult pvr_GetMemoryFdKHR(', start)
(root / 'pvr-ahb-functions.inc').write_text(source[start:end])
source = (root / 'src/imagination/vulkan/pvr_image.c').read_text()
start = source.index('VkResult pvr_BindImageMemory2(')
end = source.index('void pvr_get_image_subresource_layout(', start)
(root / 'pvr-image-bind.inc').write_text(source[start:end])
source = (root / 'src/vulkan/runtime/vk_android.c').read_text()
start = source.index('VkResult\nvk_common_GetAndroidHardwareBufferPropertiesANDROID(')
end = source.index('\n}\n', start) + 3
(root / 'pvr-ahb-properties.inc').write_text(source[start:end])
PY
cc -std=gnu11 -Wall -Wextra -Werror -Wno-unused-parameter \
    -fsanitize=address,undefined -fno-omit-frame-pointer -I"$tmp" \
    "$here/test-pvr-ahb-prototype.c" -o "$tmp/test"
"$tmp/test"
cc -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$tmp" -I"$src/../vulkan-headers/include" "$here/test-pvr-ahb-properties.c" -o "$tmp/properties"
"$tmp/properties"
echo 'PASS AHB ownership, properties and failure paths with a simulated winsys'
echo 'PASS image backing bounds, row pitch and provider fallback reject undersized buffers'
echo 'PASS mismatched plane fd rejected on direct and fallback metadata paths'
