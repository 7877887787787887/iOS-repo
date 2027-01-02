# Android 16 app launch and display tests on the J72t VM

These are fresh ARM64 KVM snapshots on the Raspberry Pi 5, with two
vCPUs, 2 GiB, default lock screen, enforcing SELinux, virtual 1536 by
2048 display and synthetic input. The [646 launcher](h4-feedback646.md)
and its 950 ms post-Home recording hold are unchanged. All holds count
toward the boot deadline. The system image is identical to 646. No
iPad files, boot entries or physical drivers were installed.

## What changed

The 646 D screen recording showed the app splash covering Files more
than two seconds after the tap. Android's ActivityTaskManager had reported
784 ms for that activity launch. These measurements start at different
events and do not prove the same thing. The visual comparison starts at
injected touch down and ends at the first expected app layout in the raw
preview. It does not measure readiness of every control.

* 647 changes four starting-window resources in a SystemUI overlay.
  The splash exit uses a fade with an 84 ms reveal, zero reveal delay
  and 50 ms icon fade. The overlay leaves the global animation scales
  and user settings alone. Two visual trials opened Files in 1.52 and
  1.79 s. The retained ExtServices check initially failed on both.
  A passed a separate recheck after the reader joined a split schedule
  record to its matching disable entry. B lacked the initial cleanup
  record. These are exploratory results.
* 648 adds two paths to the H4 software compositor on top of 647.
  Initial Home uses a 252-row taskbar, including the matching crop of
  a 268-row source. Returning Home also uses a 234-row crop. The new
  overlay path multiplies premultiplied RGB **and** alpha by layer opacity
  before blending. Scaling, unrelated crops and rotations still fall back
  to the client. The 634 recovery, fences, explicit synchronization,
  bounds checks and test-only atomic commit are unchanged.
* ARM64 tests exercised all panel pixels at seven opacity levels,
  both overlay orders, wallpaper, keyboard, taskbar heights, channel
  order, alpha and guard bytes. Both driver builds and both SystemUI
  overlay builds produced identical files. The repeated virtual disk
  and initramfs matched. The inner and outer filesystem checks passed.

## Results and exceptions

Times are seconds. Home and drawer are measured from QEMU launch.
The other columns start at the respective tap or swipe. Each row
represents a single run. Only an explicit combined pass verifies
all the startup, visual, graphics and retained service checks together.

| Trial | Home | Drawer | Swipe to drawer | Settings | Files | Clock |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 646 D | 27.65 | 29.64 | 0.781 | 2.336 | 2.575 | 1.892 |
| 648 B | 27.68 | 29.32 | 0.433 | 1.870 | 1.431 | 1.393 |
| 648 C | 26.76 | 28.36 | 0.399 | 2.138 | 1.418 | 1.496 |
| 648 D | 27.36 | 29.04 | 0.465 | 2.020 | 1.383 | 1.478 |
| 648 E | 27.40 | 29.08 | 0.475 | 1.532 | 1.558 | 1.473 |
| 648 F | 27.99 | 29.65 | 0.450 | 2.138 | 1.780 | 1.412 |

**F passed the combined checks.** Android reported boot completion
with SELinux enforcing by 19.71 s, Launcher focus by 27.48 s and a
matching grid after one drawer swipe. All 19 sampled drawer frames
used direct composition. The 15 using the new taskbar path took a
median 13.75 ms from validation to presentation start. All three
app launches used the new opacity path for eight samples each.
Settings, Files and Clock still used 4, 5 and 5 client frames in
their first 2.8 s, respectively. Local tap feedback took 81, 56 and
53 ms. The two Settings swipes measured 59.66 and 59.80 distinct
changes per second. The longest captured intervals were 20.71 and
17.65 ms. No swipe samples were missed. One preview was missed during
the Files splash between 1.16 and 1.23 s after that tap.

F also passed the SystemUI, CPU, Permission Controller, sensor service,
18 precompiled APEX APKs, ExtServices, graphics service and final
Launcher focus checks. Six later background kills were recorded.
All ten navigation checks had zero black frames. The six monitored
DRM error counters were zero. The evidence is limited to captured
screens and retained logs. Only F passed every combined check in
this series. 553 host tests in 36 suites and native checks passed.

A reached focused Home but stopped because the initial visual check
expected the previous Canvas raster. The saved screen matched the
pre-existing H4 wallpaper digest. The recorder now selects that digest
only for the pinned 648 guest. B and D could not verify early first-boot
ART records at exit. C passed separate service and package rechecks after
handling an intervening garbage collection entry at a 16 KiB log split.
The observer now retains live package entries, requires common daemon
and system server records at exit and rejects conflicting sequences.
E had a second partial display history in guest RAM, including 191
duplicated frame records. The strict combined check rejected it.

A second video compares 646 D and 648 D. Both tours had zero skipped raw
previews. D on 648 showed direct composition on all 16 sampled drawer
frames and 8 fade frames in each app. The validation-to-present median
for the initial taskbar was 13.55 ms. The three fades measured 6.12,
6.61 and 6.03 ms. Four to five client frames per app still occurred
during the first 2.8 seconds. The video holds each captured frame
until the next one. 60 fps is the export rate. The side-by-side
timers stop on app layouts, independently of the added tap markers.

## Reproduction

Use the private input files from trial 646. Extract SystemUI.apk from
`/system_ext/priv-app/SystemUI/SystemUI.apk` in its system.img. VENDOR642
is the original VM vendor with retained logs, also used by 646.
Build in a new directory on the AOSP host.

```sh
bash "$BOOT/build-vm-startup-overlay.sh" "$AOSP" SystemUI.apk "$VENDOR642" splash launch
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" driver --launch
python3 -IB "$BOOT/derive-h4-motion-vm.py" install-direct splash/vm-vendor.img driver/composer vendor.img
python3 -IB "$BOOT/derive-h4-motion-vm.py" pack --direct "$VENDOR642" vendor.img direct.blk
```

Run the pixel checks on ARM64 with the generated headers. On the Pi
derive from 646, keeping all backing files available at their tested
paths. The command takes a new destination and verifies the disk.

```sh
bash "$BOOT/test-h4-direct.sh" driver/src/hwc2_device/h4-direct.inc
python3 -IB "$BOOT/derive-h4-motion-vm.py" derive --direct "$DISK646" "$GUEST646" direct.blk vm648
```

Use vm648/disk1.qcow2 and vm648/guest.gz with the other six disks,
snapshot settings and live observer from 646. The combined 648
audit checks direct drawer and partial-opacity launches by unique
HWC present interval and DRM submission time. Keep the guest RAM
until socket cleanup, residency, live observer and exit checks finish.
Use the canonical stock drawer audit with `--launch-composer` for
standalone review. The `--launch` option in place of `--direct` at
pack and derive time builds 647 from splash/vm-vendor.img.

```sh
python3 -IB compare-h4-taps.py echo646d-frames.zip direct648f-frames.zip --screens --compare apps.mp4
```

| Artifact | SHA-256 |
| --- | --- |
| Driver | `b749cfb5cce35a00de6178809fb7f77a9186f38020814805b1aed803ef07e86b` |
| Overlay APK | `5e9fd1c4a5ea90548f5c3ec975c909e55eac7400e573c7e782ee8734e68905f4` |
| Vendor | `a537b8d714e9179963876a903349bb70a7ff7f2dec597e0bfeaf2cc0c4dbc3dc` |
| Guest | `62f6589e5c8f8d8046de025dd4adaf76520684a2f24319fd2895c3e5d9f25a02` |
| VM disk at tested path | `2e679a4014009e153a9d1759fe60c065c038f5db728d067a1faa02d8a00ab980` |
| 646 D vs 648 F, 720 frames | `0fe7b32a550efc60cccb5eeb4f1f677ecb50bbc7187b7889d448642109b828a6` |
| 648 F full run, 4117 frames | `21a05f1ec69ba75de942395ae404295f9b6045ad3b6c59ae5263839d4c7df804` |
| 646 D vs 648 D, 720 frames | `a27b46781d7763858bb60551b7564b406f580b0c0114455031be2bb13136a870` |

The private Windows output directory is `outputs/ipad5-android16/VM-648`.
Physical PowerVR rendering, H4 scanout, touch response, boot time and
recovery on the cellular iPad remain unverified.
