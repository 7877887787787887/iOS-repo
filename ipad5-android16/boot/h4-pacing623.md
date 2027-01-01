# Android 16 J72t VM trial 623

Keep the [622 launcher and default scheduling](h4-motion622.md). All six
cold VM runs reached a focused Home within 21 seconds. The 8 ms offset
did not consistently shorten the interval between display submissions.
Disabling GL backpressure made one downward scroll slower.

## What the video shows

The two 623 recordings use the second 8 ms run. The full recording
lasts 57.03 seconds and the navigation cut lasts 36.62 seconds. Both play
at wall-clock speed with touch markers. The tour opens the drawer,
scrolls both ways in Settings, opens Files and Clock, and returns Home.
The encoder repeats captured frames on a 60 Hz timeline. During the two
swipes the screen changed about 20 times per second. Six preview samples
were missed across the tour. The guest submission history is separate
from the preview sampler.

The original launcher check failed on this recording. The logd text
header straddled two nonadjacent 16 KiB guest pages. In the saved
memory, Android event 30009 at sequence 12478 and the display message
at 12490 both recorded 1693 ms for QuickstepLauncher. The corrected
checker passed on that same memory. It requires a unique match for
the header and binary event, the same user, component, duration,
process and thread, and a consistent sequence and timestamp relative
to the next record. The second control used this checker from the start.

## Cold runs on Pi 5 KVM

Each guest used two ARM64 vCPUs, 2 GiB RAM, the same 1536 × 2048 virtual
display, timed VKMS driver and software rendering. Home and focus are
seconds from QEMU launch. Boot completion and enforcing SELinux were
checked before accepting focus. The swipe columns list down / up.
Intervals are medians from DRM submissions, in milliseconds.

| Variant | Home | Focus | Visible changes/s | Missed samples | Submission interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Control 1 | 19.27 | 20.33 | 18.67 / 20.59 | 1 / 0 | 49.51 / 49.58 |
| Control 2 | 19.57 | 20.59 | 18.04 / 19.91 | 2 / 1 | 49.96 / 48.86 |
| Late duration 30 ms | 19.56 | 20.63 | 20.05 / 20.60 | 0 / 0 | 49.94 / 49.59 |
| GL backpressure off | 18.78 | 19.80 | 15.16 / 20.04 | 0 / 1 | 66.42 / 49.03 |
| Offset 8 ms, run 1 | 19.70 | 20.73 | 20.77 / 21.25 | 0 / 0 | 49.60 / 48.71 |
| Offset 8 ms, run 2 | 19.38 | 20.40 | 19.74 / 20.04 | 1 / 0 | 49.37 / 50.20 |

The interval from a flip to the next submission remained about 33 ms
on the controls and both offset runs. A useful next measurement is the
time spent drawing the next app frame and waiting for composition
during that interval. The short swipes and missed samples limit
comparisons of visible changes.

The navigation audits found no black samples. SystemUI stayed up and
the launcher regained focus. Retained logs showed zero to three low
priority background kills per run. One separate package check missed
a split DeviceLockController record on the backpressure run. A manual
reconstruction matched the 18 expected skip results, but the automatic
package check for that run remains inconclusive.

The buffer checks used real Android hardware buffers with simulated
PowerVR memory registration and CPU YUV readback. Physical acceleration,
iPad touch, panel output and physical boot time remain unverified.

## Reproduce the VM variants

Start with the trial 622 system and guest, the unchanged trial 621
vendor image and the timed module from build-vkms-test.sh. Use a new
output directory on Linux and keep the original files.

    bash build-vkms-test.sh "$BASE" "$SAVED" "$NEW_DIRECTORY" --j72t-h4-panel-timing
    export J72T_VM_PANEL_TIMING=1
    unset J72T_VM_PREFETCH
    python3 -IB h4-vm-pacing.py instrument "$GUEST622" "$TIMED_MODULE" timed.gz
    for profile in control duration pace phase; do
        python3 -IB h4-vm-pacing.py build "$profile" "$VENDOR621" timed.gz "$profile"
    done

A second build regenerated the pinned timed guest and all four vendor
hashes, image manifests and guest ramdisks. Each directory contains a
vendor image, guest ramdisk and checksum manifest for the 622 system.
Use them together in a disposable VM. Record with record-h4-boot-tour.py
and retain the guest RAM until checks finish.

    python3 -IB h4-vm-pacing.py check "$PROFILE" "$WORK/ram"
    python3 -IB verify-pvr-full-vm.py --pvr-bridge "$WORK/ram"
    python3 -IB audit-h4-tour.py "$CAPTURE/tour" --clock-canvas --require-clear
    python3 -IB render-h4-tour.py "$CAPTURE" boot.mp4 --boot
    python3 -IB render-h4-tour.py "$CAPTURE/tour" tour.mp4 --guided
    bash test-h4-host.sh

The property check requires intact Bionic trees for the selected
settings and both graphics services. Multiple copies must agree byte
for byte. Property presence alone cannot prove how SurfaceFlinger
scheduled a particular frame. No physical boot files were changed.
