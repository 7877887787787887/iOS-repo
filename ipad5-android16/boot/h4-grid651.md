# Android 16 launch response and drawer stability in the J72t VM

The target is immediate feedback and smooth motion while opening apps.
The comparison uses the [648 F baseline](h4-launch648.md) on the same
Raspberry Pi 5 ARM64 KVM setup. The guest has two virtual CPUs, 2 GiB
of RAM, a 1536 by 2048 virtual panel, synthetic input and enforcing
SELinux. Fresh snapshots use the default swipe screen. All waits,
including 1.4 seconds after the prompt and 950 ms after Home, count
toward the boot deadline.

## What changed

* **649** adds a bounded bilinear scaler to the VM software composer.
  It accepts the centered 75 to 100 percent launch animation with a
  full source crop. It applies premultiplied opacity and masks partial
  vector lanes. Unrecognized layouts keep the client fallback.
* **650** checks both input rows for a uniform color under the buffer
  fence. It skips the hidden background only for fully opaque groups.
  It can blend the underlying app and foreground splash at identical
  bounds during a six-layer transition. The raised 234-row taskbar
  ends at row 2014. The bottom 34 rows retain the app pixels.
* **651** uses the 650 driver. The system LatinIME setup shortcut
  previously appeared on boot and then disappeared while a finger
  was down. The grid shifted one column, opening WebView instead of
  Settings in 650 B. The [manifest change](latinime-j72t-grid.patch)
  starts that single shortcut disabled, matching the system app default
  in LatinIME's `Settings.readShowSetupWizardIcon`. The keyboard service,
  preference handler and setup activity code remain in the package.
  The builder checks the AOSP test signer, alignment, decoded XML diff,
  unmodified package entries, SELinux label and final hashes.
* The audit joins DRM submissions to unique composer presentation
  intervals. It requires a direct scaled launch in each app and still
  requires the 648 fade and initial drawer paths. For 651 the test
  requires the Settings tile in the grid without the transient icon.

## Measurements

The video shows real elapsed time at 60 fps using 384 by 512 panel
previews. It holds each captured frame until the next sample. The
blue touch marker and timing labels are added after measurement.
The first change is a local pixel change from the [646 test](h4-feedback646.md).
The screen time is the first raw frame matching the expected app layout.
Neither establishes when every control responds. A gap between previews
can include a static image, scheduling or a missing preview.

| App | 648 F first change | 651 A first change | 648 F screen | 651 A screen | 651 A longest preview gap to screen |
| --- | ---: | ---: | ---: | ---: | ---: |
| Settings | 81.3 ms | 81.5 ms | 2.138 s | 1.603 s | 119 ms |
| Files | 56 ms | 62 ms | 1.780 s | 1.221 s | 62 ms |
| Clock | 53 ms | 59 ms | 1.412 s | 1.065 s | 59 ms |

651 A passed the combined audit. Enforcing boot was confirmed at
19.72 s, focus at 27.48 s, Home at 27.55 s and the drawer at 29.22 s.
Settings scrolled at 59.59 and 59.58 distinct changes per second with
maximum gaps of 18.17 and 18.20 ms. The ten checks found no black
previews. One navigation preview was missed outside the three tap
to screen intervals. The 648 F comparison missed one Files preview.

All 227 sampled app submissions in the three 2.8 s launch windows were
direct, including three paired frames in Files and five raised taskbar
frames in total. Fourteen validation to present-start intervals exceeded
16.67 ms. The worst was 23.47 ms. The earlier 649 B Files transition
had a client interval of 207.7 ms. These are composer measurements,
separate from touch latency and display scanout. The six monitored DRM
error counters stayed at zero. The live checks covered SystemUI,
Permission Controller, sensor registration, 18 precompiled APEX APKs
and ExtServices. There were six later background kills.

## Earlier trials

649 A missed the drawer deadline. 649 B passed the combined checks,
then a separate scaled-frame audit confirmed all three launches.
650 A missed the deadline and had duplicate partial timing data.
650 B and C failed the Settings check while the drawer icons shifted.
These failures remain excluded from passing results. The ARM64
reference tests covered fades, raised bars, clipped pixels, a one-pixel
color variation, six-layer composition and buffer guards. The nine
scaled cases had at most three levels of error per channel. The host
test suite passed 555 tests in 36 suites plus native checks.

## Repeated cold starts

| 651 run | Home | Drawer | Settings | Files | Clock | Combined result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A | 27.55 | 29.22 | 1.603 | 1.221 | 1.065 | Pass |
| B | 29.25 | 30.94 | 1.485 | 1.232 | 1.079 | Drawer late |
| C | 27.96 | 29.64 | 1.606 | 1.027 | 1.141 | Pass |

All times are seconds, measured from QEMU launch for Home and drawer
and from the corresponding injected press for each app. The correct
Settings target at (118, 168) was observed on all three runs and
all three reached their matching app screens. B and C missed zero
navigation previews. B had one upward swipe gap of 32.06 ms. C
scrolled at 59.93 and 59.89 distinct changes per second with maximum
gaps of 17.82 and 17.46 ms. None of the nine launch intervals missed
a preview before the matching app screen. Median times from press
to local change were 79 ms for Settings, 56 ms for Files and 59 ms
for Clock. The six swipes and nine launches are a small sample.
First feedback still needs work, especially in the drawer.

Across these three runs 41 of 700 sampled launch submissions took
more than one 60 Hz frame budget between validation and presentation
start. This timing covers just one part of the pipeline. The VM still
uses software composition. Real PowerVR, touchscreen, panel latency,
cold boot, hardware handoff and recovery on the cellular iPad remain
unverified. No physical boot files were changed.

## Rebuild the private test images

Start from the pinned 646 system image, disk and guest, the 642 vendor
and the 647 SystemUI splash overlay from [648](h4-launch648.md). Use
new output paths and the same build tools. The driver, vendor, APK,
system image, guest, VM disk and packed changes were each reproduced byte for byte.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" driver --solid
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-direct --solid splash/vm-vendor.img driver/composer vendor.img
python3 -IB "$tool" pack --solid "$VENDOR642" vendor.img solid.blk
python3 -IB "$BOOT/h4-grid.py" "$SYSTEM646" "$AOSP" LatinIME.apk system.img
python3 -IB "$tool" pack --grid "$SYSTEM646" system.img grid.blk
```

On ARM64 run the pixel tests on the generated implementation. Use
the original private backing chain for the two disk overlays. QCOW2
headers encode the absolute path to their parent. A different path
changes the file hash. The verified system extent belongs only to
this virtual disk. Never apply these deltas to a physical block device.

```sh
bash "$BOOT/test-h4-direct.sh" driver/src/hwc2_device/h4-direct.inc
python3 -IB "$tool" derive --solid "$DISK646" "$GUEST646" solid.blk solid650/trial
python3 -IB "$tool" derive --grid solid650/trial/disk1.qcow2 solid650/trial/guest.gz grid.blk grid651/trial
```

Use the other six disks, snapshot settings and live observer from 646
with the 651 disk and guest. Check for the full combined pass in
`history.log` before discarding stopped guest RAM. Render from the
private captures before compressing them.

```sh
python3 -IB compare-h4-taps.py direct648f-frames.zip grid651a --screens --compare apps.mp4
python3 -IB render-h4-tour.py grid651a boot.mp4 --keyguard
```

| Artifact | SHA-256 |
| --- | --- |
| 650 driver | `0f41c883f150534b7bebd3c9b0312bde02ccd9053a23910e1f1d1af95cacffb5` |
| 650 and 651 vendor | `8f8e0854512b17c819d584e288ca58854e3942b97e55d9291ac7841c660980b8` |
| 651 system | `d191ed72307f0c5e24a258461c69eb0aa3b360305386c628d8c01ba9566a7b28` |
| 651 guest | `ec9247685efd523952f17af7d2e7fce82e14660523da40076e47c6f17cba9f57` |
| 651 disk at tested path | `d0927710674135a4d5e293f9fa3a430abce0a6360828476efefa9f961b73e222` |
| 648 F vs 651 A, 720 frames | `6fc7aebe7a7255110f9959d153d2de0ef6e6484bdd8a8a7fb5855139650e1f24` |
| 651 A boot and apps, 4090 frames | `8a0290c66e30d12fc1282389ba24dfc7eb329c145b3b2de48a7540c6e7df7749` |
| 651 C boot and apps, 4115 frames | `65669c8b57557d50b2e65e7a5a7063f519f8d177c08631b46ea4d7613bd473fe` |

The private Windows exports are under `outputs/ipad5-android16/VM-651`.
The Pi retains the compressed preview data and the backing chain.
Rollback for the VM uses the previous known disk and guest pair together.
