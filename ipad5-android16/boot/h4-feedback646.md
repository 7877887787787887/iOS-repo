# Tap response in the Android 16 tablet VM

The launcher now shows a pressed icon on touch down and animates its release
over 100 ms. The clock shows a pressed background. The tablet header shows
presses before the normal click callback and requests no custom transition
on launch. These changes leave the global animation scales at their defaults.
The AOSP [source patch](launcher3-j72t-feedback.patch) covers the icon changes.
The VM builder applies their equivalents to the pinned Launcher3 DEX and
compiles the tablet header separately. It rebuilds the ARM64 ODEX and VDEX.

## What the user sees

Times are milliseconds from the injected press to the first local pixel
change near it. The recorder samples a 23 by 23 grid at two-pixel spacing
in successive 384 by 512 previews. At least five green values must change
by more than six levels. All intervals in this table had consecutive
preview sequence numbers. The check measures visual response only.
The final column gives the separate time in seconds until the recorded
screen matched the expected app layout, in the same app order.

| Snapshot | Settings | Files | Clock | Screens in seconds |
| --- | ---: | ---: | ---: | --- |
| 642 A | 256.76 | 201.29 | 315.67 | 2.36 / 2.56 / 1.79 |
| 642 B | 212.57 | 206.99 | 301.30 | 3.02 / 2.68 / 2.02 |
| 642 D | 226.14 | 202.60 | 355.33 | 2.89 / 2.58 / 1.93 |
| 646 A | 81.43 | 56.23 | 56.20 | 2.56 / 2.33 / 1.84 |
| 646 B | 81.37 | 59.17 | 57.74 | 2.59 / 2.59 / 2.48 |
| 646 C | 75.20 | 68.39 | 65.24 | 2.09 / 2.54 / 2.24 |
| 646 D | 78.28 | 68.34 | 65.52 | 2.34 / 2.58 / 1.89 |

The comparison video aligns 642 A and 646 A on each injected press. The
blue ring is a guide added after measurement. The 60 fps exports hold each
sample until the next one, including the time spent waiting. There is no
motion interpolation. Matching the app screen does not prove every control
is ready. The VM has two vCPUs, 2 GiB RAM and virtual display and touch
devices on a Pi 5. Physical J72t timing, PowerVR and panel output remain open.

Verified exports in `outputs/ipad5-android16/VM-646` follow.

| Video | Frames | SHA-256 |
| --- | ---: | --- |
| J72t-Android16-VM-taps-60fps.mp4 | 720 | `8f46584eacdabfb4af9e922c3f0ecafa57fb19eda54d989e6eb1ae3e293bd9a8` |
| J72t-Android16-VM-646C-navigation-60fps.mp4 | 2381 | `c26ac7ef6ec2d2d0c83695418224c2130983039771e5f595ddbaf466a83ee6d5` |
| J72t-Android16-VM-646D-boot-and-apps-60fps.mp4 | 4097 | `93d33b4960a8917a74f2849ebf59bc5b0d9cf2af2f72944f1d830e751295412c` |

## Stability and boot

The [642 baseline](h4-history642.md) missed the drawer in C. Trial 643
changed virtual scanout and buffer handling with little app press benefit.
644 improved icon response but left the clock above 350 ms. The optional
quarter-duration settings in 645 left the clock at 346 ms. 646 keeps the
642 virtual driver and vendor. Every run started with a fresh snapshot.

646 A and B both needed a second drawer swipe. A lacked retained SystemUI
evidence and B exceeded the 30 s drawer deadline. For C and D the recorder
waited 950 ms after Home instead of 500 ms before starting the tour. This
extra 450 ms counts against the deadline. Both opened the drawer on their
first swipe. The tests do not establish that an earlier swipe always works.
C matched the drawer at 28.43 s but lacked a retained Permission Controller
bind event. The live observer now keeps that event before logs rotate.

D passed the combined checks. Enforcing boot was confirmed by 19.72 s,
Launcher focus by 27.51 s, Home at 27.65 s and the app drawer at 29.64 s.
SystemUI startup, CPU monitoring, Permission Controller, sensor registration,
18 APEX APK pairs and the graphics checks passed. All six tracked DRM error
counts were zero. Four later low-memory kills were recorded. The ten visual
checks found no black frames. The recorder missed zero previews in the
navigation sequence. Settings changed 59.85 and 57.46 times per second in
the two swipes, with maximum gaps of 18.37 and 31.03 ms. An occasional
long frame and slow cold launches remain visible.

## Reproduce with the private VM inputs

Use fresh output paths, the original H4 system tree, AOSP checkout and
the pinned dock bundle. The rebuild reproduced all three launcher files.

```sh
python3 -IB "$BOOT/h4-feedback.py" build "$H4_SYSTEM" "$AOSP" "$DOCK631" feedback
python3 -IB "$BOOT/h4-feedback.py" stage "$SYSTEM635" feedback system.img
python3 -IB "$BOOT/h4-feedback.py" rebind system.img "$GUEST642" guest.gz
```

In an isolated copy of the 642 fixture replace only the nested system
image and use the new guest ramdisk. Keep the six other virtual disks.
Check both filesystems and read back the embedded system before starting.
The hashes below identify this test, including the disk on its original
backing path.

| File | SHA-256 |
| --- | --- |
| system.img | `7b258fa182a3f3d69c0103f08eac995b80aaebdc070154137a5ca0ba7cd5d27b` |
| guest.gz | `515de5f160ec5ee03d780c34ad149ba105813478808ee733d8ae4702a649a5b2` |
| vendor.img | `7363002055f17719f7910730f9f2fa7e9aa66516dc7f9c82384eff8db28853d0` |
| disk1.qcow2 | `6893ef0185856a628a8f6953412787c1d9816792e54264cacc89670ea5567962` |

Use the 642 recorder setup and set `J72T_VM_SETTLE_HOME=1` for C and D.
Start these observers with the same QEMU launch timestamp in nanoseconds.
Keep the guest RAM file until the live observer finishes.

```sh
python3 -IBu audit-h4-history.py --observe-ns "$origin" --follow "$CAPTURE" >history.log &
probe=$!
J72T_VM_SETTLE_HOME=1 python3 -IB record-h4-keyguard.py "$origin" "$CAPTURE"
# After guest exit and socket cleanup
python3 -IB audit-h4-history.py --residency >residency.log
wait "$probe"
python3 -IB render-h4-tour.py "$CAPTURE" boot.mp4 --keyguard
python3 -IB compare-h4-taps.py ring642a-frames.zip echo646a-frames.zip --compare taps.mp4
```

The comparison accepts capture directories or ZIPs containing tour/tour.json
and its numbered RGB frames. Video export requires FFmpeg, Pillow and Noto
Sans. Private VM snapshots, frames, logs and media stay outside the repository.
