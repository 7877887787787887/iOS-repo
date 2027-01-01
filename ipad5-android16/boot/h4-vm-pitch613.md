# J72t VM cold boot and PowerVR row alignment

January 1, 2027. The Raspberry Pi ran a disposable ARM64 KVM guest with
two virtual CPUs, 2 GiB of RAM, a 1536 × 2048 virtual display and
ANGLE/SwiftShader. The iPad and the physical diagnostic archive were
untouched. The boot clock starts at the host's QEMU launch marker.

| Run | First Home sample | Launcher focus observed | Result |
| --- | ---: | ---: | --- |
| 612 recording | 23.10 s | 24.13 s | Settings, Files, Clock and return to Home |
| 613 unmodified pitch | 23.75 s | 24.79 s | Two expected import failures |
| 613 aligned pitch | 23.45 s | 24.48 s | All six imports passed |

The aligned run first sampled the display at 7.89 s. Android reached
boot-complete with enforcing SELinux. The drawer appeared at about
27.25 s, including a 1.7 s pause before the swipe. SystemUI survived the
tour and Launcher3 regained focus. No captured navigation frame was black.
Seven preview updates were missed during navigation. Settings showed
20.04 and 21.85 distinct changes per second over the two short scrolls.
The videos hold the last sampled frame between updates, including while
the observer checks focus. They play at real speed. The 60 Hz encoding
does not measure panel refresh or establish 60 FPS rendering.

ActivityManager stopped android.ext.services for a package change and
started the notification assistant again. A vendor memory-kill tracepoint
was unavailable. An older unidentified native fatal signal remains open.
No physical boot speed, touchscreen, graphics or recovery claim follows
from these results.

## Capture from a fresh test guest

Use the private H4 instrumented VM with ADBE preview, input, touch,
tablet layout, Clock and self-test enabled. Put the matching observer
scripts beside the guest. In the launch wrapper, replace the normal
navigation observer with the first command below. Run from the private
staged directory within five seconds of starting QEMU. Pass the existing
monotonic launch time in nanoseconds and an unused private output path.
Run the later commands after the guest exits. FFmpeg needs libass and libx264.

    python3 -B "$BOOT/record-h4-boot-tour.py" "$origin" "$NEW"
    python3 -IB "$BOOT/audit-h4-tour.py" --clock-canvas --require-clear "$NEW/tour"
    python3 -IB "$BOOT/render-h4-tour.py" --boot "$NEW" "$OUT/boot.mp4"
    python3 -IB "$BOOT/render-h4-tour.py" --guided "$NEW/tour" "$OUT/tour.mp4"

The observer recognizes the exact first-run taskbar tip before tapping
Done. A changed layout requires a new check. Blue marks show injected
input. The full 613 recording is 63.60 s and the tour is 39.12 s.
Both decoded without errors and matched their SHA-256 after copying.

## Image import experiment

The earlier test set the image pitch from the input buffer. This could
hide a mismatch in Mesa's image creation path. The new VM probe calls
pvr_CreateImage, pvr_AllocateMemory and pvr_DestroyImage with Android
hardware buffers allocated in an ordinary app. GPU memory registration
and destruction are simulated. The Android UI uses software rendering.

The J72t minigbm dumb-buffer path rounds widths to 64 pixels. The
experimental patch matches this physical row layout for eligible linear
single-layer 2D RGBA8 and BGRA8 Android hardware buffers. Logical size
stays unchanged. The importer still checks actual pitch and buffer bounds.

| Dimensions, both formats | Android bytes per row | Original Mesa | Patched Mesa |
| --- | ---: | ---: | ---: |
| 1536 × 48 | 6144 | 6144 | 6144 |
| 1233 × 48 | 5120 | 4932, rejected | 5120 |
| 1536 × 2048 | 6144 | 6144 | 6144 |

Each successful case also rejected a pitch four bytes too small before
GPU registration. The probe checked balanced imports and releases and
that the original file descriptor remained open. Separate EGL corner
checks, YUV CPU readback and the retained app property check passed.
This does not establish physical GPU import or display presentation.

Build both VM variants from the same prepared objects and install each
only in a separate disposable copy of the instrumented full605 VM fixture.
Use an unused output directory per build. Never put a VM hook on the iPad.
Use the control option on the control guest only. Run the verifiers on
the stopped guest before releasing its RAM file.

    python3 -B "$BOOT/build-pvr-ahb-bounds-icd.py" "$AOSP" "$PREPARED" "$BUILD" "$CONTROL" --vm-image-control
    python3 -B "$BOOT/build-pvr-ahb-bounds-icd.py" "$AOSP" "$PREPARED" "$BUILD" "$FIXED" --vm-adbe-pitch
    python3 -IB "$BOOT/verify-pvr-pitch-vm.py" --control "$CONTROL_VM/ram"
    python3 -IB "$BOOT/verify-pvr-pitch-vm.py" "$FIXED_VM/ram"
    python3 -IB "$BOOT/verify-app-buffer-vm.py" --layers-pixel "$FIXED_VM/ram"
    python3 -IB "$BOOT/verify-app-yuv-vm.py" --success "$FIXED_VM/ram"
    python3 -IB "$BOOT/verify-pvr-app-property-vm.py" "$FIXED_VM/ram"

The control was checked from its retained log records. The patched run
also passed verification directly from the guest RAM file. Both VM
libraries reproduced byte for byte. The build without test hooks passed
link and export checks only. It has not been deployed.

| Library | SHA-256 |
| --- | --- |
| Control | `e4ec92134637721d7b73bd9901311f5fc8eb8a6f0082adb3fc8ceddea2b2467c` |
| Patched VM | `09f022708cc5165c872ffba5f959d467012b0901aeab34450ac9b989880f18f5` |
| Experimental, no hooks | `643a19600da04c0c4e49e6b71d9c50f71483c7ccb2ecd9834786ccacd6076bc1` |
