# J72t Android 16 panel trial 633

The offline device archive is `j72t-panel-complete633.zip` in the private
`outputs/ipad5-android16/VM-633` directory. It contains the hardware
system and vendor images, Apple kernel, J72t device tree, rebound initrd,
boot arguments, checksums and host-only notice. The iPad was unavailable.
No physical boot, panel output, touch interaction or recovery is claimed.

## Display and startup changes

The bundled Apple H4 driver's atomic check validates plane geometry,
stride, aligned start offset, visible byte range and object size. Memory
mapping and page table allocation happen later in `h4_plane_prepare_fb`
on the real commit. A successful test cannot guarantee those operations.
Trial 633 builds on the [keyboard compositor](h4-keyboard632.md)
and tests the direct plan through DRM atomic TEST_ONLY before accepting
device composition. A failed test drops the proposed plan and allows the
existing BGRA client path for that frame. The real present retains the
tested plan. A failure during that later commit may lose a frame and
disables the direct path until display reinitialization. Allocation and
import can still fail on the iPad. The original physical failure remains
unexplained.

The device builder starts from [the preopt device archive](h4-preopt620.md).
It replaces the three Quickstep files with the [dock bundle](h4-home631.md),
updates the hardware composer, and enables Android's deferred LMKD monitors.
This setting postpones userspace pressure monitoring until boot completion.
The system will need its monitor startup verified on the iPad. The property
keeps the device's original 0600 inode and SELinux context. Neither VM disk
is an input. The hardware archive retains the original allocator, sensor HAL,
module set, firmware, kernel, board DTB and USB tracing. Its recovery
arguments still request a 420-second return. Early hangs can defeat recovery.

## VM checks

Two ARM64 vCPUs, 2 GiB RAM, virtual 1536 by 2048 display, synthetic touch.
Times are seconds since QEMU launch. The virtual display exercises the same
composer binary with a different kernel and image pair. Android still uses
ANGLE and SwiftShader. This establishes no physical PowerVR acceleration.

| Run | Home rendered | Boot completion and enforcing SELinux observed | Launcher focus |
| --- | ---: | ---: | ---: |
| Cold tour | 18.66 | 19.00 | 19.85 |
| Keyboard | 18.86 | 19.19 | 20.09 |
| Navigation | 18.51 | 18.82 | 19.98 |

The navigation run matched all 22 targets, with a median time of 487.5 ms
from input to the sampled target and a slowest match of 1225.2 ms returning
from search. All 23 PNGs including the initial Home frame passed integrity
checks. The app drawer matched at 20.47 s. SystemUI stayed in the same
process and Launcher regained focus. The retained logs showed three
background kills, no protected process kill and zero errors across the
six DRM counters. The full host run passed 519 tests across 34 Python
suites plus the native checks.

The cold tour reached the drawer at 22.00 s, returned from Settings, Files
and Clock, and retained SystemUI. Six Settings swipes measured 59.93, 55.82,
58.14, 59.80, 59.87 and 59.74 changes per second. No preview frames were
lost. Three intervals exceeded 25 ms. Each coincided with a late Settings
post and a gap in the requested presentation times. No isolated gap in
the display flips was observed. Timing alone cannot attribute the misses
to one component.

The keyboard acknowledged both show requests, accepted deletion and
retyping, opened Clock in 970.9 ms from the search result and returned
to Home. The direct path handled 76 stationary keyboard frames and 23
slides. Stationary composition took a median of 16.532 ms and a maximum
of 21.871 ms. The 60 fps recording holds the previous image between
sampled updates.

The first post-run package audit missed the final DeviceLockController
result across noncontiguous guest pages. The corrected reader requires
the matching ODEX and skip from one ART thread, the exact package path,
a unique tail and three following system-server messages with ordered
sequence numbers and timestamps. It recovered all 18 skipped results from
the same stopped guest. Ambiguous and corrupt samples were rejected.

## Package verification

* Device ZIP SHA-256 `28cbbd7fbff91f1a9170588f2837c62aa76a70489b2cc0a8ff7828c0f7aa58a8`
* System SHA-256 `38fa239fbd5fa8cb57b881029152d312aa35ebb7889423294c76ba89ef89614a`
* Vendor SHA-256 `0ed6a8711edd26593160e38528747c4934f4af22658db71f01e5612491d70038`
* Shared composer SHA-256 `f2a76f4ebe66beeffb6b35d8028383c49533c8307aa38d85f85bd39dbad9fcfb`

Both composer builds matched. Device archive verification covered all
nine files, two filesystems, 21 firmware files, 41 reachable modules,
118 APK signatures, 38 APEX payloads, 11,854 ELF dependency references,
16 KiB alignment and the bundled Wi-Fi and audio configuration. The link
audit classified 16 missing targets as runtime or optional. The offline
SELinux check confirmed basic GPU device access for the allocator,
composer and SurfaceFlinger. Live labels and individual ioctl filters
remain untested.

Ten launch profiles had unique entries. All 90 substitutions failed.
A disposable FAT test verified rollback at each of four writes and
post-publication validation, collision rejection and retention of a
synthetic Omarchy default. Simulated preflight used a mocked SSH endpoint.
Keep trial 620 as a control. The real J72t preflight has to pass before
any physical trial.

## Reproduction

Use private output paths and the paired AOSP checkout, original build
inputs, verified trial 620 device archive and extracted trial 631 Quickstep
bundle. The panel archive is a temporary Orchard trial, not a restore
image for iPadOS.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$OUT/hwc" --panel
python3 -IB "$BOOT/export-h4-panel.py" build "$DEVICE620" "$DOCK" \
    "$OUT/hwc/composer" "$OUT/j72t-panel-complete633.zip"
python3 -IB "$BOOT/export-h4-panel.py" verify "$OUT/j72t-panel-complete633.zip"
python3 -IB "$BOOT/audit-h4-package.py" --panel-diagnostic \
    "$OUT/j72t-panel-complete633.zip" "$AOSP/prebuilts"
bash "$BOOT/test-h4-host.sh"
```

Use the panel directory containing `pair` and `trial` after extraction.
For the offline preflight, run from a private directory with the pinned
Orchard boot reader. The hardware preflight uses the same profile in
`test-h4-live.py` and only performs a read-only simulation.

```sh
python3 -IB "$BOOT/test-tablet321-preflight.py" --panel-diagnostic \
    "$TABLET321" "$LAUNCH104" "$PANEL"
```

For the isolated VM, select `taskbar panel` in `h4-vm-pacing.py` with the
trial 631 VM inputs. Follow the trial 632 cold tour and keyboard checks.
The accepted geometry is unchanged, so use the same keyboard layout audit.
Do not substitute the VM images in the device package.
