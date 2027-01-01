# J72t trial 620 on Android 16

January 1, 2027. The Pi ran fresh isolated ARM64 KVM guests with two
virtual CPUs, 2 GiB RAM, a virtual 1536 × 2048 panel, synthetic USB touch
and disposable NVMe snapshots. The iPad was unavailable and remained
untouched. All timings below use the same host monotonic QEMU launch
marker. They include guest startup and observer latency.

## Startup and interaction

| Cold run | Home visible | Focus confirmed | Drawer | First keyboard | Second keyboard |
| --- | ---: | ---: | ---: | ---: | --- |
| Trial 619 comparison | 23.12 s | 24.15 s | 24.83 s | 27.89 s | Conflicting events |
| Earlier sensor startup alone | 22.06 s | 23.08 s | 24.39 s | 27.34 s | Conflicting events |
| Trial 620 first combined | 19.05 s | 20.08 s | 21.08 s | 23.86 s | Conflicting events |
| Trial 620 navigation | 19.84 s | 20.91 s | 21.93 s | — | — |
| Trial 620 full search | 19.31 s | 20.33 s | 21.44 s | 24.43 s | Confirmed |
| Trial 620 recorded tour | 19.28 s | 20.32 s | — | — | — |
| Trial 620 short search | 19.55 s | 20.59 s | 21.63 s | 24.54 s | Confirmed |
| Trial 620 repeat search | 19.48 s | 20.51 s | 21.48 s | 25.01 s | Confirmed |

All 22 navigation targets appeared. The median first change took 604.9 ms
and the median match took 1565.2 ms. The full and short search runs
typed Clock, deleted text, returned to the empty drawer, reopened the
keyboard, retyped and tapped the correct result. Tap to Clock took 3.15 s
and 3.29 s. The repeat took 3.46 s. All three returned to a focused Home with the same SystemUI.
The navigation and recorded runs confirmed the cached Health Connect
process froze normally and ExtServices completed its cleanup.

In the first combined boot the second keyboard appeared at 30.25 s, after
the first search and clear. Launcher PID 1329 logged the second request
at sequence 15650, cancellation during the controls change at 15657 and
onShown at 15662. System server logged a second finish with success at
15663. The original observer stopped. The comparison also showed
cancellation during an animation. The AOSP InsetsController has separate
paths for cancelling during onControlsChanged and reporting onShown from
notifyFinished. The exact ordering inside Launcher still needs diagnosis.
Optional J72T_VM_IME_DIAGNOSTIC=1 only continues a synthetic retype after
the visible keyboard and all four contradictory events. It keeps the
overall test failed if this happens. All three successful search runs completed without that diagnostic path.

## What changed

The J72s sensors service normally searches for four IIO devices for up
to five seconds before registering. On the reference boot it found zero
in the VM. Android tried to start the same already running service
twice. The new vendor RC starts the same process on early-fs after the
synchronous module load. The service retains its HAL class, binary,
discovery interval, account and SELinux domain. On the first combined
boot its registration preceded the system server lookup. Native sensor
startup went from 1759 ms to 9 ms and DeviceStateManagerService from
1606 ms to 3 ms. These phases overlap. The timing change moves the
window earlier. Recheck late-arriving accelerometer, gyro, pressure and
light devices on hardware before adoption.

The separate system change adds 18 ODEX/VDEX pairs under
`/system/framework/oat/arm64` for the code-bearing APKs inside APEXes.
The compiler uses the Android 16 verify filter with the original boot
class path, observed class loader order and ART's APEX path encoding.
It leaves all APEXes and Android's first-boot verification enabled. The
full-search run confirmed all 18 up-to-date decisions in artd and the
matching system-server skips with zero compiler time. The VM hardware
probe APK still needs its own first-boot work. UpdatePackagesIfNeeded
took 3458 ms on the reference and 448, 497 and 513 ms in three combined
runs. One additional short run retained 18 up-to-date decisions but the
DeviceLockController result split at a page boundary with a sequence
gap. Its independent package check remains inconclusive.

The repeat confirmed all 18 up-to-date decisions but lacked a complete
AdServices result. The full-search run is the source for the two-sided
package check.

## Graphics and recording

The navigation and tour originally lacked one graphics record each.
The original stopped RAM confirmed the split GPU-only readback at
sequence 14721 and a split mapper header between Pitch 15572 and Import
15574 respectively. The short search had a split Bind record followed
by a Mesa message at 15149. Rechecking each original run passed after
validating the adjacent bytes, writer and ordering. All six simulated
PowerVR bind and rollback pairs were present in each of those three runs.

The repeat search exposed a separate, real VM probe failure. Ordinary
app PID 1953 recorded the 1233 × 48 RGBA import failure at sequence
15247 with equal AHB and image pitches of 5120 bytes. Stage 13 is the
allocation step. Vulkan returned VK_ERROR_INVALID_EXTERNAL_HANDLE
(-1000072003). The pair of bind tests for this image did not run. The
other five cases passed, including both full-size formats. The app
reported bridge stage 113 at sequence 15293. The verifier now reports
the failed case before checking the record count, and still fails this
run. All 455 host tests passed across 32 suites.

The interval from the preceding Mesa fallback message to the failure
was 100.51 ms. The logs cannot distinguish a mapper timeout from other
rejections. Trace the mapper query and each allocation rejection in a
separate probe build. Keep the existing pitch and handle validation.
The guest used ANGLE and SwiftShader for its UI. Real Apple panel
output and PowerVR rendering remain open.

The local H.264 recording `J72t-Android16-VM-620-boot.mp4` is 59.45 s
long with 12 chapters. The waiting card precedes the first preview at
7.79 s. The video uses 113 boot and 331 navigation samples, with five
missed navigation updates and zero sampled black navigation frames.
Both Settings swipes showed about 20 distinct changes per second. The
video holds repeated frames to preserve time. Its 60 Hz encoding cannot
establish 60 fps rendering. SHA-256 is
`fbe930c3a36553f2d282ecb2768b011c951d0b47350eb49fb0e46f23d0273d78`.

## Physical candidate and reproduction

| Item | SHA-256 or identifier |
| --- | --- |
| j72t-preopt-complete620.zip | `03124e97efaa58bd57dfabfea860652d4893e561e845a94ff21a97709a7c0681` |
| Device system | `8d94cb5db86c89b92377730154f05e7a6cda166158b946507c77ff1e55dfbd45` |
| Device vendor | `694312eb12dbeb4887de3e00bda6337f7bb48282b2e642ac213bc3b57d1fec9a` |
| Device boot entry | `dev-j72t-android-ac2ad69a` |
| Device staging directory | `j72t-android-stage-8d94cb5d-694312eb` |
| VM system | `7e43f644ad3ab362b8fb21ddcd0b60152c0c70e0c8436cac3cdf80e655c8c5fa` |
| VM vendor | `4ac22f5d852f4b865cbfcd54b5f648e8a8123a182c95bdb6f2024265e9de5b8c` |

The 728,782,079-byte device archive retains the [619 kernel, board and
recovery configuration](h4-startup619.md). The offline audit checked
both filesystems, 21 firmware files, 41 reachable modules, 118 APKs,
38 APEX packages and 11,854 dependency references. Sixteen optional or
runtime paths were absent. A disposable FAT32 image passed publication,
rollback, collision rejection and preservation of the synthetic Omarchy
default. All 72 cross-profile substitutions were rejected. Run the
current physical preflight before any staging. Never install the VM disks.

From the boot directory use a new private Linux output folder. Set
STARTUP to the verified trial 619 device ZIP, SYSTEM to its extracted
pair/system.img, and AOSP to the matching Android 16 source checkout.

    python3 -IB h4-apex-preopt.py "$SYSTEM" "$AOSP" "$OUT/preopt.zip"
    python3 -IB export-h4-preopt.py build "$STARTUP" "$OUT/preopt.zip" "$OUT/620.zip"
    python3 -IB export-h4-preopt.py verify "$OUT/620.zip"
    python3 -IB audit-h4-package.py --preopt-diagnostic "$OUT/620.zip" "$AOSP/prebuilts"
    bash test-h4-host.sh

A second build reproduced the preopt bundle and both image digests.
For VM testing use the [619 guest](h4-startup619.md) with the identical
36 preopt files and sensor RC trigger on separate disposable snapshots.
Refresh the guest image manifest, verify both filesystems and keep its
probe vendor separate. Use the same tour, search and navigation observers.
Run these additional checks against the stopped private VM.

    python3 -IB verify-preopt-vm.py "$RAM"
    python3 -IB verify-app-buffer-vm.py --pvr-import "$RAM"
    python3 -IB verify-pvr-pitch-vm.py --bind "$RAM"
    python3 -IB verify-app-yuv-vm.py --success "$RAM"
    python3 -IB read-vm-logd.py --check-exit "$RAM"
