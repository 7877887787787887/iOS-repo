# J72t Android 16 compositor and input tests, 691 to 694

## Decision

Keep [687](h4-response690.md) available for scrolling and 677 as the
reference. The new 693 compositor showed faster first layouts for
Settings and Files, but missed more refreshes. Keep 694 as an offline
device diagnostic. It does not include the VM timing experiments.
The physical iPad was not contacted or changed.

## Cold runs

Two KVM CPUs, 2 GiB RAM, 1536 by 2048 virtual panel at 60 Hz, Pi 5 host.
Boot confirmation requires Android boot completion with SELinux enforcing.
Focus is the first observed launcher focus. The drawer timer includes
the first launcher gesture. Each run performed three pairs of Settings
swipes, returned Home, opened Files and Clock and tested both again.

| Run | Boot confirmed by, s | Home visible, s | Focus, s | Drawer, s | Tracking estimate, ms | Longest gap, ms | Combined audit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 691 A | 19.95 | 26.50 | 27.56 | 27.84 | 45.86 | 49.16 | Pass |
| 693 A | 19.84 | 27.20 | 27.53 | 28.52 | 40.20 | 30.17 | Pass |
| 693 B | 19.92 | 27.55 | 27.57 | 28.83 | 50.89 | 33.32 | Incomplete memory monitor evidence |
| 693 C | 19.92 | 28.27 | 29.14 | 29.46 | 54.28 | 33.28 | Pass |

A and C on 693 confirmed all 18 preopt results, SystemUI identity and
final launcher focus. A showed zero later background kills and C showed
one. B lacks a consistent pair of low memory killer daemon (LMKD) monitor
messages. The new observer captured eleven live records on C before the
Home gesture. The join requires at least one identical monitor record
in the stopped guest before adding any missing rows. It rejects conflicting
sequences and keeps the checks on process identity, ordering and kills.
The cause of the incomplete evidence on B remains unknown.

### Tap response and scrolling

| Measurement | 687 | 693 |
| --- | ---: | ---: |
| First Settings layout, ms | 1194.7 | 952.2 |
| First Files layout, ms | 1112.5 | 964.8 |
| First Clock toolbar, ms | 764.3 | 767.2 |
| Tap to first icon change in Settings, Files, Clock, ms | 67 / 32 / 32 | 69 / 35 / 38 |
| Files reopened, ms | 881 | 855 |
| Clock toolbar reopened, ms | 297 | 351 |
| First list movement, ms | 68.1 | 64.0 |
| Tracking delay, median across run estimates, ms | 52.20 | 50.89 |
| Tracking delay, median across all 18 swipes, ms | 52.21 | 53.40 |
| Validation start to present entry, ms | 5.22 | 4.80 |
| Validation start to virtual display flip, ms | 9.28 | 9.28 |
| Visible list changes per second | 59.75 | 59.59 |
| Swipes with a preview gap above 25 ms | 3 of 18 | 6 of 18 |
| Long guest flip intervals | 3 of 564 | 8 of 563 |
| Submissions past target | 0 | 3 |

App results are medians from three separate cold runs per image.
The movement and graphics times are medians of 18 individual swipe
measurements unless marked otherwise. The per-swipe checks passed for
all rows, including runs with incomplete startup logs. A missed preview
outside the six swipes in 693 A occurred on the later return from Files.
The 21-second video uses the first passing run. It ends before that missed
preview. The full-length file includes the hold for virtual USB insertion.
Video export buffers by at most one refresh and generates no intermediate
motion. Statistics are computed from the raw captures before encoding.

These runs do not establish a consistent improvement in touch latency.
The recording estimates include gesture recognition and host polling.
Virtual display timing excludes the physical panel. All six retained
DRM error counters were zero in the 693 runs. For the next investigation,
trace the app buffer post and latch before the three late submissions
seen in B. Compare against the uninstrumented route to measure sampling cost.

### Drivers and settings

The original phase-offset API in AOSP
`frameworks/native/services/surfaceflinger/Scheduler/VsyncConfiguration.cpp`
adds a period if the computed app duration would be under one refresh.
Trial 691 instead used the work-duration API with 12.5 ms for apps and
9.667 ms for SurfaceFlinger. The stopped guest confirmed all three
properties. Three swipes had a gap above 25 ms, and an extra preview was
missing on the Clock reopen. This experiment remains optional.

Trial 692 tried to disable input resampling. Both runs failed the property
check. The second guest's kernel recorded an explicit SELinux denial
when vendor init tried to set `ro.input.resampling`. The trial was removed
from the builder and recorder. The builder also rejects that property
in the timing experiment's base. SELinux policy was unchanged. Neither
run is evidence for the performance of disabled resampling.

Trial 693 kept the 687 timing and system image. It uses the app resume
composer from 686 plus only the bar code from the earlier scanline patch.
It skips blending for fully opaque blocks and uses app pixels when every
channel of a block is zero. Mixed or malformed nonzero blocks still take
the saturating blend path. The tests on ARM64 covered single-lane exceptions,
guard bytes, status and taskbar sizes, clipped keyboard motion, app resume
and channel order. Both driver builds produced the same 319256-byte binary.
The WSL regression suite passed 628 tests in 36 suites. An additional
four gesture tests passed on the Pi. Replaying the archived images
reproduced each reported tracking estimate.

## Reproduction

Use the [686 capture settings](h4-restore686.md) with the same three
pairs of swipes, short taps, early ART observer, panel timing and reopen
test. The VM overlays must be derived on the host with their original
backing files.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-shift --work "$VENDOR686" work.img
python3 -IB "$tool" pack --work "$VENDOR686" work.img work.blk
python3 -IB "$tool" derive --work "$VM686/disk1.qcow2" "$VM686/guest.gz" work.blk trial691
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOCATOR" release693 --bar-blend
python3 -IB "$tool" install-direct --bar-blend "$VENDOR687" release693/composer blend.img
python3 -IB "$tool" pack --bar-blend "$VENDOR687" blend.img blend.blk
python3 -IB "$tool" derive --bar-blend "$VM687/disk1.qcow2" "$VM687/guest.gz" blend.blk trial693
bash "$BOOT/test-h4-direct.sh" release693/src/hwc2_device/h4-direct.inc
python3 -IB "$BOOT/replay-h4-spacing.py" trace693a-logs.zip
python3 -IB "$BOOT/audit-h4-drag.py" trace693a-logs.zip trace693a-frames.zip
```

## Device diagnostic 694

Only the ARM64 compositor from 693 was used to update the verified
674 device parent. The vendor image and three files that bind the boot
to that image changed relative to 689. No VM input or scheduling property
was transferred. The existing kernel, J72t device tree and application
system remain unchanged.

```sh
python3 -IB "$BOOT/export-h4-bar-blend.py" build "$ZIP674" release693/composer j72t-bar-blend-complete694.zip
python3 -IB "$BOOT/audit-h4-package.py" --bar-blend-diagnostic j72t-bar-blend-complete694.zip "$AOSP/prebuilts"
```

Both independent archives matched byte for byte. The ZIP is 728814421
bytes with SHA-256
`7d178f857df525a338b908c5d5ab75fd56c1f788beab42505fc7bd185b91c981`.
All nine device files, 21 firmware files, 41 reachable module entries,
121 APKs, 23 compressed and 15 standalone APEX packages passed offline
checks. There were 16 missing runtime or optional link targets. All
420 cross-profile substitutions were rejected. The disposable FAT image
passed rollback across four writes, post-publication validation, default
selection preservation and a read-only filesystem check. Actual device
storage, recovery, physical display, GPU and finger response remain untested.
