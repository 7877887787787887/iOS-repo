# J72t Android 16 VM display driver, trial 629

The final cold boot showed Home at 18.47 s, confirmed Android boot
completion and enforcing SELinux by 18.76 s, and confirmed launcher
focus by 19.60 s. The six Settings swipes averaged 59.62 visible
changes per second. One requested presentation missed a refresh.
The app drawer appeared in 467 ms from the simulated gesture.

These are private VM results. The Raspberry Pi 5 KVM guest has two
ARM64 vCPUs, 2 GiB RAM and a virtual 1536 by 2048 display at 60 Hz.
The VM uses CPU rendering. Physical PowerVR, touch, the iPad panel
and the 30-second physical boot goal still need separate tests.

## Driver changes

The opt-in bars build accepts a full opaque RGBA layer and an opaque
RGBX app with a 48-row status bar and either a 234-row or a 268-row
taskbar. Home additionally accepts a 2160 by 2400 premultiplied
wallpaper, a full-size premultiplied launcher and the two expanded
bars. The ARM64 implementation bilinearly samples the changing
wallpaper crop, blends at panel resolution and rereads the buffers
on each frame. It checks layer order, formats, dimensions, strides,
crop bounds, transforms, alpha and fences. Unsupported layouts
fall back to the ordinary client path. The physical image and the
default VM composer were unchanged.

Each value below is the median time from the start of HWC validation
until presentation begins, including any wait for software rendering.
It excludes the actual display flip. All 720 final presentations were
matched to DRM submissions in order. Direct presentation accounted
for 644 frames. The 76 client frames include one fullscreen fallback
and 75 other compositions with a median 49.21 ms before presentation.

| Layout | 628 holda | 629 barsa | 629 sceneb | 629 scenec | Final direct frames |
| --- | ---: | ---: | ---: | ---: | ---: |
| Compact taskbar | 4.22 ms | 4.34 ms | 4.06 ms | 4.26 ms | 326 |
| Expanded taskbar | 32.92 ms | 3.37 ms | 3.43 ms | 3.41 ms | 132 |
| Launcher over wallpaper | 73.36 ms | 73.49 ms | 13.30 ms | 13.10 ms | 87 |
| Opaque fullscreen | 0.15 ms | 2.85 ms | 2.87 ms | 2.89 ms | 99 |

Fullscreen timings were mixed in the baseline. Some client frames
already had a target ready and others took more than 28 ms. The new
path costs more than the baseline median for this particular layout.

## Cold boots and navigation

Times in seconds are from VM launch. App times in ms are from the
start of the gesture to the first matching screen. The three return
times are measured from Settings, Files and Clock respectively.

| Run | Home | Boot confirmed by | Focus | Drawer | Settings | Files | Clock | Returns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 628 holda | 19.51 | 19.79 | 20.53 | 812 | 2364 | 2359 | 1611 | 1668, 1481, 1497 |
| barsa | 18.44 | 18.72 | 19.54 | 1312 | 1850 | 2479 | 1564 | 1735, 1452, 1435 |
| sceneb | 18.77 | 19.10 | 19.95 | 446 | 1483 | 1392 | 1090 | 1408, 1268, 1245 |
| scenec | 18.47 | 18.76 | 19.60 | 467 | 1718 | 1388 | 1277 | 1396, 1260, 1271 |

The barsa and scenec runs passed the cold audit. Two other runs
provided diagnostic evidence.

* The first home build, scenea, failed the timing check. The old icon
  digest first appeared at 50.51 s. The new raster appeared at 18.26 s
  and persisted for 147 preview samples. Compared with the earlier
  rendered Home, the search field was identical and the app row
  differed by at most 3 levels per channel. The opt-in verifier now
  checks a separate exact digest for that row. No earlier time was
  substituted into the failed run.
* In sceneb the VM reached Home, navigated and returned with the same
  SystemUI process. The offline check found no Canvas timing records
  after Android logged a Settings freeze. Its six swipes ranged from
  51.87 to 59.89 visible changes per second. This run failed the
  Canvas audit.

In scenec the observer captured the timing history during the final
idle interval in Settings. That scan took 0.49 s. It matched 198
Canvas releases and found no incomplete pairs. Swipe rates were
59.86, 59.82, 59.89, 59.79, 58.46 and 59.92. Sequence 782 had a
33.33 ms request interval and a 33.21 ms flip interval. The app
posted 1.02 ms after the nominal wake time for the missed target.

The initial package check missed one Tethering result split across
16 KiB pages. The continuation reader now checks the exact artd
skip decision and its preceding up-to-date ODEX record on the same
daemon thread. It requires consecutive sequence numbers, ordered
timestamps within 200 ms and a unique continuation. Rechecking the
same stopped guest confirmed all 18 APEX APK decisions. The guest
reported zero retained errors in all six monitored DRM categories
and no later background kills in the retained pressure log.

## Reproduce

Use the [628 hold vendor and guest](h4-canvas628.md#reproduction),
the [625 VM setup](h4-cold625.md#repeat-the-test) and a new private
output directory. ALLOC is the pinned allocator build with headers
and CRT from [624](h4-composer624.md). Keep the original system
and use the new vendor and guest together.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$PWD/hwc" --home
python3 -IB "$BOOT/h4-vm-pacing.py" taskbar home \
    "$HOLD/vendor.img" "$HOLD/guest.gz" "$PWD/hwc/composer" "$PWD/display"
# Run on an ARM64 host with the matching .inc files together.
bash "$BOOT/test-h4-direct.sh" "$PWD/hwc/src/hwc2_device/h4-direct.inc"

export J72T_VM_NATIVE_SCAN=1 J72T_VM_PANEL_TIMING=1 J72T_VM_REPEAT_SCROLL=1
export J72T_VM_FRAME_TIMELINE=1 J72T_VM_CANVAS_SNAPSHOT=1 J72T_VM_HOME_COMPOSER=1
python3 -IB "$BOOT/record-h4-boot-tour.py" "$origin" "$CAPTURE"
# After QEMU exits
python3 -IB "$BOOT/verify-h4-cold-tour.py" "$WORK/ram" "$CAPTURE" \
    --profile shift --canvas-map hold --home-composer >cold.json 2>checks.log
python3 -IB "$BOOT/render-h4-swipes.py" "$CAPTURE/tour" swipes.mp4 --require-all --home-composer
python3 -IB "$BOOT/render-h4-tour.py" "$CAPTURE" boot.mp4 --boot
bash "$BOOT/test-h4-host.sh"
```

Both composers rebuilt byte for byte. Both vendor images and guest
ramdisks were reproduced by the checked-in builder. The ARM64 blend
test compared four full panels with a floating point reference.
The largest observed color difference was 2 out of 255. The tests
also exercised invalid crops, channel order, opacity and guard bytes.
The host suite passed 508 tests across 34 suites.

Private output is in `outputs/ipad5-android16/VM-629`. The 71.45 s
cold recording includes 708 preview samples. The 12 s scrolling cut
contains all 201 measured motion frames. Each decoded sample was
closer to its corresponding reference than its neighbors in that
swipe. Both files are H.264 at 60 FPS and repeat held frames between
updates. The frame rate of the file does not establish panel cadence.
