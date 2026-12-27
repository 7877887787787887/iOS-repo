#!/usr/bin/env bash
# External virtual display for QEMU only. Leave the native kernel and vendor untouched.
set -euo pipefail
umask 077
base=$(realpath "${1:?Android workspace containing aosp and native-e136b3f}")
saved=$(realpath "${2:?saved development kernel directory}")
dest=$(realpath -m "${3:?new directory for vkms.ko}")
[[ $# == 3 || ( $# == 4 && ( $4 == --j72t || $4 == --j72t-preview || $4 == --j72t-interactive ) ) ]]
[[ ! -e $dest && ! -L $dest ]]
src="$base/native-e136b3f/candidate/src"
[[ $(cat "$base/native-e136b3f/candidate/REVISION") == e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df ]]
(cd "$saved"; sha256sum -c - <<'CHECK'
1e8f4b4cbad4610b71424bab4c47eac4edcd675f6efc13afd0e4d74474a6f96a  .config
d0ed122661f5c054abbb401f6845254ccda0bbdfbc9c24660c3fc59757faf387  Module.symvers
e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8  Image.gz
CHECK
)
export LOCALVERSION=-j72t-android-dev16k ARCH=arm64 LLVM=1
export PATH="$base/aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:$PATH"
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
cp "$saved/.config" "$out/"
make -s -C "$src" O="$out" -j6 olddefconfig modules_prepare
cmp "$saved/.config" "$out/.config"
cp "$saved/Module.symvers" "$out/"
cp -a "$src/drivers/gpu/drm/vkms" "$out/vkms"
if [[ ${4:-} == --j72t* ]]; then
    # Expose only the tablet panel mode. A command-line mode alone leaves
    # the standard landscape preferred mode visible to Android's composer.
    python3 - "$out/vkms" <<'PATCH'
from pathlib import Path
import sys
root = Path(sys.argv[1])
p = root / "vkms_connector.c"
s = p.read_text()
i = s.index("\tint count;", s.index("static int vkms_conn_get_modes("))
j = s.index("\n}", i)
if "drm_set_preferred_mode(connector, XRES_DEF, YRES_DEF);" not in s[i:j]:
    raise SystemExit("Unexpected connector")
p.write_text(s[:i] + """	struct drm_display_mode *mode;

	mode = drm_cvt_mode(connector->dev, 1536, 2048, 60, false, false, false);
	if (!mode)
		return 0;
	mode->type = DRM_MODE_TYPE_DRIVER | DRM_MODE_TYPE_PREFERRED;
	drm_mode_probed_add(connector, mode);
	return 1;""" + s[j:])
p = root / "vkms_crtc.c"
s = p.read_text()
marker = "	if (crtc->state->event) {"
if s.count(marker) != 1:
    raise SystemExit("Unexpected flush")
p.write_text(s.replace(marker, r"""	if (crtc->state->active && drm_atomic_crtc_needs_modeset(crtc->state))
		drm_info(crtc->dev, "J72VM active %dx%d by %s\n",
			 crtc->state->mode.hdisplay, crtc->state->mode.vdisplay,
			 current->comm);

""" + marker))
PATCH
fi
if [[ ${4:-} == --j72t-preview || ${4:-} == --j72t-interactive ]]; then
    cp "$(dirname "$(realpath "$0")")/vkms-preview.inc" "$out/vkms/"
    if [[ $4 == --j72t-interactive ]]; then
        # Quarter the software-rendered pixel count. Keep 384x512 samples.
        sed -i 's/drm_cvt_mode(connector->dev, 1536, 2048,/drm_cvt_mode(connector->dev, 768, 1024,/' "$out/vkms/vkms_connector.c"
        sed -i -e 's/^#define J72VM_W 1536$/#define J72VM_W 768/' \
            -e 's/^#define J72VM_H 2048$/#define J72VM_H 1024/' \
            -e 's/^#define J72VM_STEP 4$/#define J72VM_STEP 2/' "$out/vkms/vkms-preview.inc"
        grep -q 'drm_cvt_mode(connector->dev, 768, 1024,' "$out/vkms/vkms_connector.c"
        grep -q '^#define J72VM_STEP 2$' "$out/vkms/vkms-preview.inc"
    fi
    python3 - "$out/vkms" <<'PATCH'
from pathlib import Path
import sys
root = Path(sys.argv[1])
def insert(file, token, extra):
    p = root / file
    s = p.read_text()
    if s.count(token) != 1:
        raise SystemExit("Unexpected VKMS source for " + token)
    p.write_text(s.replace(token, token + "\n" + extra))

insert("vkms_drv.h", "struct vkms_device {", "\tstruct j72vm_preview *preview;")
insert("vkms_drv.c", '#include "vkms_drv.h"', '#include "vkms-preview.inc"')
insert("vkms_drv.c", "vkms_device->faux_dev = fdev;",
       "\tret = j72vm_init(vkms_device);\n\tif (ret)\n\t\tgoto out_devres;")
insert("vkms_drv.c", "drm_atomic_helper_commit_modeset_enables(dev, old_state);",
       "\tj72vm_sample(old_state);")
PATCH
fi
make -s -C "$src" O="$out" M="$out/vkms" CONFIG_DRM_VKMS=m -j6 modules
mkdir "$dest"
install -m 600 "$out/vkms/vkms.ko" "$dest/vkms.ko"
sha256sum "$dest/vkms.ko"
