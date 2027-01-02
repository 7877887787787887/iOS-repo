# J72t Android 16 VM display trial 637

The opt-in scanlines build extends [634](h4-revalidate634.md) and retains
its validation and recovery behavior. Both cold tours reached a focused
Home in under 21 seconds. The new driver reduced median Home composition
time on this VM. Two swipes in the repeat missed refreshes. Keep the
physical candidate at [635](h4-revalidate635.md) until the remaining
display and timing issues are understood.

## Display work

The composer reuses horizontally resampled wallpaper rows when the next
output line needs the same source samples. The two lines take 12 KiB on
the stack and expire within the draw. A new draw always reads the source
again under the usual DMA-BUF synchronization. No frame is reused. The
status and taskbar paths test groups of 16 pixels. A fully opaque group
needs only a channel reorder. A zero group can use the app pixels.
Partly transparent or malformed nonzero groups still use saturating
premultiplied blending.

Two independent Android builds produced the same 319,240-byte ARM64
executable. The VM builder reproduced the guest and manifest from the
original dock inputs. The previous 634 service and the new service
produced byte-identical output for 30 full synthetic panels and all three
bar sizes. Separate tests covered clipping, keyboard motion, guard bytes,
single-pixel exceptions and malformed RGB. Against a floating-point
reference, four test panels were within two channel values out of 255.
Standalone large-crop timings depended on compiler and run. The median changed
from 13.59 to 14.28 ms with Clang and from 14.34 to 11.83 ms with GCC.

## Full VM measurements

Each Pi 5 ARM64 KVM boot used two virtual CPUs, 2 GiB of guest RAM,
a virtual 1536 × 2048 panel at 60 Hz, CPU rendering and synthetic touch.
Times are in seconds from VM launch. Confirmation requires
sys.boot_completed with SELinux enforcing. This fixture uses the VM dock
guest, software renderer and original allocator. The iPad was not used
for testing. Physical timing and PowerVR output remain unverified.

| Run | Home | Confirmed by | Focus | Drawer | Home compose median | Compact bar compose median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 634 reference | 18.65 | 18.94 | 19.80 | 21.99 | 13.699 ms | 4.304 ms |
| 637 A | 18.92 | 19.26 | 20.09 | 22.72 | 12.349 ms | 4.139 ms |
| 637 B | 18.48 | 18.79 | 19.61 | 21.82 | 12.614 ms | 4.374 ms |

HWC validation to present entry excludes the display flip. App startup
varied as well. Settings reported 859 and 785 ms to display, Files 569
and 447 ms. Both tours returned to focused Home with the same SystemUI.
All six monitored DRM error counters were zero. The retained logs
recorded three and zero later background kills, with no protected process
kill observed. RGBA and BGRA import and YUV readback checks cover a virtual
device. The PowerVR mapper uses a test hook and simulated memory registration.

| Run | Down | Up | Down 2 | Up 2 | Down 3 | Up 3 | Longest gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 637 A | 59.83 | 59.80 | 59.85 | 59.76 | 59.91 | 59.75 | 18.51 ms |
| 637 B | 56.42 | 59.77 | 59.82 | 59.78 | 59.93 | 53.81 | 39.37 ms |

Rates are visible changes per second during motion. Each tour missed one
preview outside the swipes. The two H.264 exports show A at wall-clock
speed. The 12 s cut includes all 195 measured motion samples. The 71.95 s
boot video includes the whole tour. Both decoded at 60 fps. Repeated
samples hold their previous frame on the video timeline.

The first down swipe in B posted 0.829 and 1.760 ms late relative to
predicted wakes. On the last up swipe, sequence 816 posted 17.688 ms
late. Matching the saved surface signal and post to its unique Canvas
unlock gives 29.906 ms locked, 13.195 ms thread CPU and 0.207 ms from
unlock to post. The 16.711 ms difference can include scheduling and
blocking. It does not identify the cause. The timing audit now reports
these quantities together per gap where they can be matched.

## Navigation

A separate cold run rendered Home at 18.73 s, confirmed enforcing boot
completion by 19.08 s and showed Launcher input focus at 20.14 s.
The drawer matched at 20.65 s and the first return to Home at 24.09 s.
All 22 target screens matched. Median target latency was 528.4 ms.
The slowest match was the return from search at 896.8 ms. SystemUI
retained its identity, Launcher regained focus and all six monitored
DRM error counters were zero. The navigation logs show one later
background kill and no protected process kill.

The original navigation test directory lacked h4-apex-preopt.py. Adding
the verifier dependencies allowed all post-run checks to run against
the same stopped guest. The two graphics probe identities, ExtServices
cleanup and Health Connect cached freeze were verified in all three
runs. The host passed 531 tests in 34 Python suites and the native checks.

## Package evidence

B initially failed the preopt audit after the VM exited. Only six
expected APEX results were still visible in uncompressed logs. On the
same stopped guest, the reader recovered the earlier first-boot stream
from four compressed 16 KiB pages. It checks record boundaries, sequence,
timing, process identities, the starting artd record and a unique
same-thread decision and skip across the resident page boundary.
A conflicting result fails the audit. Recovery uses libzstd.so.1 and
never writes out decompressed guest memory.

All 18 previously optimized APEX APKs skipped recompilation in both
runs. A different package, org.j72t.vmhardwareprobe, performed first-boot
verification with dex2oat in B. Android reported 219 ms wall time and
60 ms CPU. This is a VM test application. Removing the test would reduce
coverage. Precompiling it is a separate experiment.

## Reproduction

Use the 631 dock vendor and guest, and the original 634 composer source
directory as the reference. Build the services on the AOSP host. Run
the pixel checks on ARM64 with the generated include files. Run the
cold tour and navigation in a disposable guest as in trial 633.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$OUT/hwc" --scanlines
bash "$BOOT/test-h4-direct.sh" "$OUT/hwc/src/hwc2_device/h4-direct.inc"
bash "$BOOT/test-h4-scanlines.sh" "$REF/src/hwc2_device" "$OUT/hwc/src/hwc2_device"
python3 -IB "$BOOT/h4-vm-pacing.py" taskbar scanlines \
    "$DOCK/vendor.img" "$DOCK/guest.gz" "$OUT/hwc/composer" "$OUT/display"
python3 -IB "$BOOT/verify-h4-cold-tour.py" "$WORK/ram" "$CAPTURE" \
    --profile shift --canvas-map hold --home-composer --transitions --keyboard
python3 -IB "$BOOT/audit-graphics-services.py" --panel-probes "$WORK"
python3 -IB "$BOOT/render-h4-swipes.py" "$CAPTURE/tour" swipes.mp4 --require-all --home-composer
python3 -IB "$BOOT/render-h4-tour.py" "$CAPTURE" boot.mp4 --boot
bash "$BOOT/test-h4-host.sh"
```

Keep observe-staged.py alongside audit-graphics-services.py. Private
artifacts are stored under `outputs/ipad5-android16/VM-637`.
The hashes in h4-vm-pacing.py bind the service, vendor and ramdisk.
