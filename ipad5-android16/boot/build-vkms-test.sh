#!/usr/bin/env bash
# External virtual display for QEMU only. Leave the native kernel and vendor untouched.
set -euo pipefail
umask 077
base=$(realpath "${1:?Android workspace containing aosp and native-e136b3f}")
saved=$(realpath "${2:?saved development kernel directory}")
dest=$(realpath -m "${3:?new directory for vkms.ko}")
panel_metadata=0
panel_timing=0
fault=
timing_args=()
if [[ $# == 4 && ( $4 == --j72t-h4-reject-check || $4 == --j72t-h4-reject-prepare ) ]]; then
    fault=${4##*-}
    set -- "$1" "$2" "$3" --j72t-h4-panel-timing
fi
if [[ $# == 4 && $4 == --j72t-h4-prefetch ]]; then
    timing_args=(--prefetch)
    set -- "$1" "$2" "$3" --j72t-h4-panel-timing
fi
if [[ $# == 4 && $4 == --j72t-h4-panel-timing ]]; then
    panel_timing=1
    set -- "$1" "$2" "$3" --j72t-h4-panel
fi
if [[ $# == 4 && $4 == --j72t-h4-panel ]]; then
    panel_metadata=1
    set -- "$1" "$2" "$3" --j72t-h4
fi
[[ $# == 3 || ( $# == 4 && ( $4 == --j72t || $4 == --j72t-preview || $4 == --j72t-xrgb || $4 == --j72t-h4 || $4 == --j72t-interactive ) ) ]]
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
if [[ -n $fault ]]; then
    # The test-only discriminator depends on prepare_signaling in this tree.
    (cd "$src/drivers/gpu/drm"; sha256sum -c - <<'CHECK'
ab391b227e093bcf0925bc6bd66c9820d77b9f5d9d87ef3ec77363dfeaa89b34  drm_atomic_uapi.c
4abb67fee0fb38b68790c343dd22507625dafbc9e8b72c3a1d33577843befc42  vkms/vkms_plane.c
CHECK
    )
fi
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
if [[ ${4:-} == --j72t-preview || ${4:-} == --j72t-xrgb || ${4:-} == --j72t-h4 || ${4:-} == --j72t-interactive ]]; then
    cp "$(dirname "$(realpath "$0")")/vkms-preview.inc" "$out/vkms/"
    if [[ $4 == --j72t-xrgb || $4 == --j72t-h4 ]]; then
        # Mirror adbe_h4.c and the J72t's single XR24 plane. Limit this to
        # the QEMU-only preview driver. GEM storage remains virtual.
        python3 - "$out/vkms" "$4" <<'XRGB'
from pathlib import Path
import sys
root = Path(sys.argv[1])
def change(name, old, new):
    p = root / name
    text = p.read_text()
    if text.count(old) != 1:
        raise SystemExit("Unexpected VKMS source " + name)
    p.write_text(text.replace(old, new))

for option in ("cursor", "writeback"):
    change("vkms_drv.c", f"static bool enable_{option} = true;", f"static bool enable_{option};")
# The native composer and allocator select their ADBE path by DRM name.
change("vkms_drv.c", ".name\t\t\t= DRIVER_NAME,", '.name = "adbe",')
plane = (root / "vkms_plane.c").read_text()
first = plane.index("static const u32 vkms_formats[] = {")
last = plane.index("};", first)
change("vkms_plane.c", plane[first:last],
       "static const u32 vkms_formats[] = {\n\tDRM_FORMAT_XRGB8888,\n" +
       ("\tDRM_FORMAT_ARGB8888,\n" if sys.argv[2] == "--j72t-h4" else ""))
change("vkms_connector.c",
       "mode = drm_cvt_mode(connector->dev, 1536, 2048, 60, false, false, false);",
       """static const struct drm_display_mode panel = {
        DRM_MODE_INIT(60, 1536, 2048, DRM_MODE_RES_MM(1536, 96ul), DRM_MODE_RES_MM(2048, 96ul))
    };
    mode = drm_mode_duplicate(connector->dev, &panel);""")
XRGB
    fi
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
if (( panel_metadata )); then
    python3 -IB "$(dirname "$(realpath "$0")")/vkms-panel.py" "$out/vkms/vkms_connector.c"
fi
if (( panel_timing )); then
    python3 -IB "$(dirname "$(realpath "$0")")/vkms-timing.py" "$out/vkms" "${timing_args[@]}"
fi
if [[ -n $fault ]]; then
    cp "$(dirname "$(realpath "$0")")/vkms-reject.h" "$out/vkms/"
    sed -i -e "/^#include \"vkms_drv.h\"/a #define J72VM_REJECT_${fault^^} 1\n#include \"vkms-reject.h\"" \
        -e '/^static int vkms_plane_atomic_check(/,/^}/s/true, true);/false, false);/' \
        -e '/^static int vkms_plane_atomic_check(/,/^}/s/^\treturn 0;$/\treturn j72vm_check(new_plane_state, crtc_state);/' \
        -e '/^static int vkms_prepare_fb(/,/^}/s/^\tshadow_plane_state =/\tif (j72vm_reject_prepare(fb))\n\t\treturn -ENOMEM;\n\n\tshadow_plane_state =/' \
        "$out/vkms/vkms_plane.c"
    grep -q 'return j72vm_check(' "$out/vkms/vkms_plane.c"
    grep -q 'if (j72vm_reject_prepare(' "$out/vkms/vkms_plane.c"
fi
make -s -C "$src" O="$out" M="$out/vkms" CONFIG_DRM_VKMS=m -j6 modules
mkdir "$dest"
install -m 600 "$out/vkms/vkms.ko" "$dest/vkms.ko"
sha256sum "$dest/vkms.ko"
