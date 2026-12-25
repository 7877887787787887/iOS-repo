# J72t tablet home

This is an Android 16 Launcher3 tablet layout inspired by current Galaxy Tab
devices. It uses the existing AOSP applications and a new wallpaper and icon
set. Samsung Home, Galaxy Store, One UI binaries, DeX and Samsung account
services are absent.

## Layout

On a fresh profile the six-column tablet grid reserves the upper left for
the search widget. A live DeskClock widget occupies the upper right. Calendar
and Settings are above the dock. Contacts, WebView, Files, Gallery and Camera
occupy the five visible favorites next to the navigation area. WebView is
the bundled test shell. Its icon does not turn it into a full web browser.
Use Ctrl+A with a keyboard to open Launcher3's app list.

This build uses a tablet-specific search resource so the old extra-large
layout cannot win over the new pill. Only the 6 × 5 workspace is replaced.
Existing launcher databases, saved wallpapers and user choices survive.
The profile does not force a dark-mode preference. Files keeps its own app
icon and uses its declared customization policy for colors and radii.
No extra background service, network or account is required by the overlays.

## Rebuild

The device product in this repository includes the modules in both
`j72t_ui` and its derived desktop product. For the retained build use
Linux, Python 3.11+, e2fsprogs, the pinned raw system images and the
AOSP tree containing the JDK 21 prebuilt and out-j72t host tools.
Run from that AOSP root. Set PORT to the absolute path of ipad5-android16
and PRIVATE to a private Linux directory. Each output folder must be new.

```sh
python3 "$PORT/build-tools/build-tablet-home.py" native "$NATIVE_SYSTEM" "$PRIVATE/galaxy-host"
python3 "$PORT/build-tools/build-tablet-home.py" paired "$PAIRED_SYSTEM" "$PRIVATE/galaxy-vm"
python3 "$PORT/build-tools/build-tablet-vendor.py" "$STATIC_VM_VENDOR_DIR" "$PRIVATE/tabletvendor"
python3 "$PORT/build-tools/test-tablet-home.py" "$PRIVATE/galaxy-host/system.img" "$PRIVATE/galaxy-vm/system.img"
bash "$PORT/boot/test-nvme-vm.sh" --virtio-tablet "$CANDIDATE" "$TIMER_IMAGE" \
    "$PRIVATE/galaxy-vm/system.img" "$PRIVATE/tabletvendor/vendor.img"
```

The repacker checks the input digest, compiles and signs resource-only
packages with the development tree's test certificate, checks the Files
allowlist, and verifies the installed bytes, metadata and SELinux labels.
It runs a read-only filesystem check before and after installation.
The layout test checks widget and shortcut placement against the Android
manifests extracted from each image. Keep the source images and their
manifests intact. Do not reuse an old boot archive with new image digests.

The native profile retains the board's display path. For **host-only**
validation use `J72T_REBUILD_DISPLAY=1` with `build-reference-vendor.sh`
and the verified J72t module inputs. The reference security services use
software test credentials. Keep the HOST-ONLY marker with the image.
The VM profile uses its own static VirtIO vendor, a 160 dpi virtual panel,
and disabled task snapshots to avoid creating hardware bitmaps in the
software renderer inside System Server. Neither test pair is ready for
a real account, persistent data or installation on a device.

## Artwork

The built-in image generator created the original tablet wallpaper at
`Framework/res/drawable-nodpi/tablet_wave.png` using this prompt.

> Full-bleed wallpaper artwork for a contemporary premium tablet, square image. Minimalist airy macro of two oversized intersecting translucent frosted glass petals with smooth, tapered satin edges. Soft pearl blue, glacial aqua, luminous lavender and pale periwinkle. A single gentle arc of deeper cornflower blue cuts across the lower right. Large clean calm sky-blue area at upper left, quiet pale periwinkle at upper right suitable for dark clock text, clean pale lower band for dark icon labels. The main sculptural folds are centered in the middle third, and the composition works when cropped to landscape 4:3. Extremely refined, optimistic, simple, tactile, photoreal optical refraction. No letters, logos, UI, device frame, icon, buttons, stars, or watermark. Original wallpaper only.

The icons and search elements are Android XML resources. No Samsung artwork
or APK is included.
