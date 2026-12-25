#!/usr/bin/env bash
# Run with Clang r547379 on the private QEMU tree only. Never package for an iPad.
set -euo pipefail
umask 077
[[ $# == 2 ]] || { echo "usage: $0 KERNEL_SOURCE PRIVATE_VM_BUILD" >&2; exit 2; }
src=$(realpath -e "$1")
out=$(realpath -e "$2")
[[ $src != "$out" && -f $out/.config && $out != *" "* ]]
file=$src/drivers/gpu/drm/virtio/virtgpu_kms.c
echo "35f9209d3153cee3ab1a1909515db9d392d3383ef1905de99f1bd5abaaa5e2de  $out/.config" | sha256sum -c -
echo "33f7544c9e932b1b7b24451d64f11217dc4f01aa1a69772b47ef63356301c956  $file" | sha256sum -c -
# The MMIO transport calls virtio_device_restore after suspend. The reset
# discards the 2D host resources. Reuse the driver's existing object list.
# Keep the VirGL suspend path and the original hibernation guard unchanged.
python3 - "$file" "$out" <<'PY'
from pathlib import Path
import json, sys
src, out = map(Path, sys.argv[1:])
data = src.read_text()
for match, prefix in [
    ("case PM_HIBERNATION_PREPARE:", """case PM_SUSPEND_PREPARE:
		if (!vgdev->has_virgl_3d) {
			vgdev->hibernated = true;
			dev_info(&vgdev->vdev->dev, "J72t VM preserving VirtIO 2D resources\\n");
		}
		break;
	"""),
    ("case PM_POST_HIBERNATION:", "case PM_POST_SUSPEND:\n\t"),
]:
    if data.count(match) != 1:
        raise SystemExit("Unexpected VirtIO PM notifier")
    data = data.replace(match, prefix + match)
copy = out / "j72t-vm-kms.c"
copy.write_text(data)
overlay = {"version": 0, "roots": [
    {"type": "file", "name": str(src), "external-contents": str(copy)}]}
(out / "j72t-vm.json").write_text(json.dumps(overlay))
PY
make -C "$src" ARCH=arm64 LLVM=1 O="$out" -j"${JOBS:-6}" \
    "CFLAGS_virtgpu_kms.o=-ivfsoverlay $out/j72t-vm.json" Image
image=$out/arch/arm64/boot/Image
grep -aFq 'J72t VM preserving VirtIO 2D resources' "$image"
"$src/scripts/extract-ikconfig" "$image" | cmp - "$out/.config"
echo "35f9209d3153cee3ab1a1909515db9d392d3383ef1905de99f1bd5abaaa5e2de  $out/.config" | sha256sum -c -
sha256sum "$image"
