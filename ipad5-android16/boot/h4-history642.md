# Android 16 on J72t KVM with retained startup logs

The two-vCPU, 2 GiB Pi 5 VM runs the [635 system](h4-revalidate635.md),
the [639 virtual vendor](h4-keyguard639.md) with one init file extended
and the [640 CPU policy](h4-policy640.md). The default lock screen,
animation scales and enforcing SELinux policy remain enabled. Every trial
starts a fresh snapshot. Nothing here changes the physical iPad build.

## Results

Time starts at QEMU launch. Boot is when the recorder first verified
enforcing boot completion. The first check runs at 19.5 s, so the guest
may have completed earlier. Home requires a matching launcher image.
Focus is when the observer confirmed Android had given input to Launcher.
Drawer requires the app grid matching the position actually tapped.

| Trial | Boot confirmed by | Home | Focus by | Drawer | Settings down / up, changes per second |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 19.72 s | 25.69 s | 25.91 s | 27.44 s | 59.62 / 59.75 |
| B | 19.72 s | 26.20 s | 27.47 s | 27.89 s | 59.90 / 57.58 |
| C | 19.72 s | 24.87 s | 24.62 s | Incomplete | No scroll |
| D | 19.72 s | 26.56 s | 25.92 s | 28.21 s | 59.98 / 59.60 |

A, B and D passed all ten visual checks. A missed two preview
samples outside the measured scrolls and B missed one. The largest
interval between captured Settings changes on the return swipe was
18.51 ms in A and 34.73 ms in B. A reached a complete Settings view
2.36 s after tapping, Files in 2.56 s and Clock in 1.79 s. B needed
3.02, 2.68 and 2.02 s respectively. D missed four previews outside
the scrolls and opened those screens in 2.89, 2.58 and 1.93 s. D's
largest measured return gap was 19.39 ms. No black navigation
samples appeared in A, B or D. None of those runs needed a second
drawer gesture. The retry is covered by host tests only.

C reached Home and the final saved screen still showed the launcher
after the first app drawer swipe. The recorder rejected the unexpected
grid and ended the test. The failure log and final preview survive.
There is no complete navigation capture for C. This is a missed
interaction even though the boot time was under 30 seconds.

The updated recorder allows a single retry if the latest committed
screen still exactly matches the recorded Home and passes the launcher
pixel checks. An unknown screen stops the test before a tap. The retry
appears as a second gesture in the timing file and video, and its time
counts toward the deadline. A failed grid check now saves partial frames.

## Reading the checks

Early log scans competed with the guest and short Android log buffers
lost some startup events by the end of navigation. This VM asks logcat
to set main, events and system to 8 MiB each at Zygote startup. The
audit requires a single Android shell process to report all three sizes.
Only the system server identity and focus observer need early log scans
in addition to the recorder. Full processing happens after the VM exits.

Each passing check correlates SystemUI process start, bind, independent
ActivityManager text and service completion. It checks Launcher focus
during startup and after returning Home. It also checks the CPU monitor,
host policy counters, panel services, sensor service registration,
18 precompiled packages, ExtServices, Permission Controller, LMKD and
the six retained DRM error counters. Both swipe intervals require
matching Composer3 and DRM records for direct three-layer presentation.
The checker links the preview sequence and guest timestamp for each frame.

B initially failed because two aligned 16 KiB pages contained identical
copies of the same 256 presentation records. The checker now compares
complete pages, using the rule already applied to layer history. Partial,
conflicting and within-page duplicate presentations remain errors.

The additional graphics probes used by [637](h4-scanlines637.md) could
not be verified on A. The standard graphics check here uses the panel
services alone. The optional Health Connect controller check also
lacked a matching bind record in A. Neither check is counted as passed.
No real PowerVR, iPad panel, touch or other physical driver was tested.
A virtual display pass does not establish sustained 60 FPS on hardware.

## Recording

The two MP4s in `outputs/ipad5-android16/VM-642` show A. The virtual
panel runs at 1536 × 2048. The recorder reads its 384 × 512 previews
and scales them into the 768 × 1200 guide. It holds the latest preview
at each 60 Hz tick. Static content and missed frames remain visible for
their original duration. Both silent H.264 files decoded without errors.

| Video | Length | Frames | SHA-256 |
| --- | ---: | ---: | --- |
| J72t-Android16-VM-642A-navigation-60fps.mp4 | 39.68 s | 2,381 | `640ccea3ec6f496eabf2c3798e954796a7efdde836a1b361625ad777201f7280` |
| J72t-Android16-VM-642A-60fps.mp4 | 65.97 s | 3,958 | `07f5b9c51c7455650c8a5b062153b6f7a3c6c7584efc0e84e84f90d7566dbded` |

## Reproducing the test

Build with the original private inputs. Run the first command on the
build host and transfer the 8 KiB delta to the Pi. Run the second command
on the Pi with the original QCOW2 backing chain and a new output path.

```sh
python3 -IB "$BOOT/derive-h4-motion-vm.py" history "$VENDOR_639" history.blk
python3 -IB "$BOOT/derive-h4-motion-vm.py" derive --history "$DISK_639" "$POLICY_640" history.blk vm642
```

Only blocks 21 and 10750 of the VM vendor differ. Rebuilding from the
originals reproduced the two blocks, disk, ramdisk and manifest exactly.
Both filesystems passed read-only checks and both inner image digests
matched. The previous 641 delta also reproduced unchanged.

| Output | SHA-256 |
| --- | --- |
| Vendor | `7363002055f17719f7910730f9f2fa7e9aa66516dc7f9c82384eff8db28853d0` |
| Delta | `103b21ac86dbeb6eb1ee0c0abc7a07e99b7356a748dbae4a1561787744a34fc2` |
| Ramdisk | `8f00a0d6f881e8354b76caf8f0f344afdcbbcdb3715367cfde3c1a30187ce0f2` |
| Disk on the tested backing path | `c8f92149489ec0608dae3ea02b0dc9c61afd71a9e50611c911223f6f7c3ae77d` |

Use vm642/guest.gz and vm642/disk1.qcow2 in the 640 fixture. Keep the
six other virtual disks and the frequency and input setup from 640.
Enable the native scanner, panel timing, tablet style and the launcher,
app and clock Canvas modes. Leave the Home composer override unset.
Run from the private guest directory. Both observers need the same
monotonic launch timestamp in nanoseconds.

```sh
python3 -IB audit-h4-history.py --observe-ns "$origin" >history.log &
probe=$!
python3 -IB record-h4-keyguard.py "$origin" "$CAPTURE"
wait "$probe"
```

After guest exit and socket cleanup, keep the RAM file and capture tree
together until the checks finish. Require success from both observers
and the following checks before accepting a result.

```sh
python3 -IB audit-h4-history.py --residency >residency.log
python3 -IB audit-h4-history.py --check "$CAPTURE"
python3 -IB render-h4-tour.py "$CAPTURE" boot.mp4 --keyguard
python3 -IB render-h4-tour.py "$CAPTURE/tour" navigation.mp4 --guided
```
