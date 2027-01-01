# J72t Android 16 VM display driver, trial 630

The recorded cold boot reached Home at 18.43 s, confirmed boot completion
and enforcing SELinux by 18.75 s, and showed Launcher3 input focus at
19.57 s. The first app drawer appeared at 21.71 s. Six measured Settings
swipes averaged 59.90 visible changes per second on the 60 Hz virtual
display. The run used a Raspberry Pi 5 KVM guest with two ARM64 vCPUs,
2 GiB of RAM, software rendering, a virtual 1536 by 2048 display and
synthetic tablet input. Physical iPad performance remains unmeasured.

## Driver

The opt-in transitions build extends the trial 629 Home composer. It
handles an additional full-screen premultiplied app surface over black,
an app overlay on either side of the status bar with both taskbar heights,
and two more wallpaper layouts. It preserves the existing format, crop,
fence and stride checks and client fallback. The default composer and
physical boot images are unchanged.

All 758 HWC presentations matched virtual DRM submissions in order.
748 used direct composition. Of the 10 remaining client frames, one
fullscreen frame took 151.07 ms and nine other frames had a median of
69.20 ms. Slow transitions still occur. The table measures validation
start to presentation start and excludes the final flip.

| Additional direct path observed | Frames | Median time |
| --- | ---: | ---: |
| Premultiplied app and expanded taskbar | 52 | 3.11 ms |
| Overlay above status, compact taskbar | 3 | 6.65 ms |
| Overlay below status, expanded taskbar | 6 | 7.08 ms |
| Wallpaper and second foreground | 2 | 17.38 ms |
| Wallpaper and status without taskbar | 1 | 15.67 ms |

Two independent composer builds had identical bytes. The vendor image
and ramdisk reproduced their pinned hashes. On ARM64, four wallpaper
panels differed from the floating point reference by at most 2 out of
255 per color channel. Six additional full panels passed bytewise checks
for both bar heights and overlay orders with guard bytes intact.

## Recorded navigation

These times run from synthetic input to the first matching preview.
The comparison uses one recorded cold boot from each build. It does
not estimate physical latency or worst-case performance.

| Target | 629 scenec | 630 flowa |
| --- | ---: | ---: |
| App drawer | 467 ms | 423 ms |
| Settings | 1718 ms | 877 ms |
| Files | 1388 ms | 892 ms |
| Clock | 1277 ms | 572 ms |
| Home from Settings | 1396 ms | 1372 ms |
| Home from Files | 1260 ms | 1282 ms |
| Home from Clock | 1271 ms | 1245 ms |

The six motion intervals had 34, 30, 34, 30, 34 and 30 changed frames.
Rates were 59.82, 59.89, 59.99, 59.81, 60.01 and 59.85 changes per
second. The largest observed change interval was 20.75 ms. No requested
presentation or flip gap exceeded 25 ms during the six swipes. One
preview sample was skipped outside those windows.

The 12 s H.264 scrolling cut has 720 frames. All 192 measured motion
frames decoded closer to their own reference than to adjacent samples.
The 71.42 s cold boot recording has 4285 frames. Both files use a fixed
60 fps timeline. Static views repeat and the boot video labels the
initial wait before the first guest frame. Neither video estimates
intermediate motion. The recorded run passed the same-SystemUI, final
focus, buffer, YUV, pitch, 18 precompiled APEX package and retained
error checks. The virtual PowerVR bridge tests use a simulated device
backend and cannot validate the physical GPU or panel.

## Additional boots

The first 22-action test matched every target with a median of 743 ms.
The wrapper failed because the ActivityTaskManager display text split
across two nonadjacent guest pages. Checking the stopped guest with the
updated reader confirmed a 1352 ms Launcher3 display event. Recovery
requires a unique join matching the independent binary event, component,
duration, process, thread, sequence and nearby timestamps. Six early
package records were unavailable at the end of this long run. The
complete package check passed separately on the cold tour and keyboard
boots.

The repeat run passed all 22 actions with a 752 ms median. Home appeared
at 18.54 s, boot completion was confirmed by 18.88 s, focus at 20.02 s
and the drawer at 20.60 s. The first post-run inspection missed the
mapper message at sequence 14896 because its payload spanned two pages.
The reader now requires a unique continuation followed immediately by
the matching app import with the same UID, PID and thread. The import
was at sequence 14897. On the same stopped guest all eight checks then
passed, including the 21 import test records and all 18 package pairs.
All six retained DRM error counts were zero. Two later background kills
were retained and no protected kill was seen.

The first keyboard trial timed out after Android replaced the original
show request. The second encountered a split binary service start tag.
The observer now checks the user request, WindowManager cancellation,
replacement request and acknowledgment from the original app process.
Recovery of a split start requires the matching text service start,
thread, UID, PID, subsequent event and bind. The third trial acknowledged
the keyboard at 22.71 s, searched for Clock, deleted and cleared text,
confirmed keyboard dismissal, reopened it, retyped the full query,
launched Clock in 1537 ms from the result and returned to focused Home.
The guest reported four later background kills in retained logs and no
protected process kill. Memory pressure remains a concern.

## Reproduction

Use the private trial 628 hold inputs with the shift scheduling profile.
The composer harness requires an ARM64 host and the matching include
files together. Use a new snapshot-backed guest for each observer and
run the RAM audits only once that guest has stopped. The recorded tour
uses the monotonic launch timestamp from its VM wrapper.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$PWD/hwc" --transitions
python3 -IB "$BOOT/h4-vm-pacing.py" taskbar transitions \
    "$HOLD/vendor.img" "$HOLD/guest.gz" "$PWD/hwc/composer" "$PWD/display"
bash "$BOOT/test-h4-direct.sh" "$PWD/hwc/src/hwc2_device/h4-direct.inc"

export J72T_VM_NATIVE_SCAN=1 J72T_VM_PANEL_TIMING=1 J72T_VM_REPEAT_SCROLL=1
export J72T_VM_FRAME_TIMELINE=1 J72T_VM_CANVAS_SNAPSHOT=1 J72T_VM_HOME_COMPOSER=1
python3 -IB "$BOOT/record-h4-boot-tour.py" "$origin" "$CAPTURE"
# After QEMU exits
python3 -IB "$BOOT/verify-h4-cold-tour.py" "$WORK/ram" "$CAPTURE" \
    --profile shift --canvas-map hold --home-composer --transitions >cold.json 2>checks.log
python3 -IB "$BOOT/render-h4-swipes.py" "$CAPTURE/tour" swipes.mp4 --require-all --home-composer
python3 -IB "$BOOT/render-h4-tour.py" "$CAPTURE" boot.mp4 --boot
bash "$BOOT/test-h4-host.sh"
```

All 511 host tests across 34 suites passed. The private videos and
evidence archives are in `outputs/ipad5-android16/VM-630`.
