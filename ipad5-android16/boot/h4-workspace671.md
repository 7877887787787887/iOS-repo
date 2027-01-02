# Android 16 launcher response and Files transition on J72t

A tap can change the icon well before the app is usable. These trials
measure the first changed preview near the icon, the first matching app
screen and the cadence during six swipes inside Settings separately.
They use the Raspberry Pi 5 ARM64 KVM guest, two vCPUs, 2 GiB guest RAM,
software Canvas, a 1536 by 2048 virtual panel and synthetic touches.
The 384 by 512 previews include host polling delay. No physical iPad
was used. The VM timings cannot establish touch-to-glass latency.

## Finding the work on the UI thread

[Trial 667](h4-trace667.md) showed that the launcher spent most of the
early delay between pre-draw and posting a new buffer. In 668 and 669 a
private mapper timed full-size translucent Canvas buffers with the exact
app usage and geometry. The audit joins the launcher PID, thread, press,
buffer access and display submission before accepting a measurement.
The hold experiment in 669 has a four-buffer cap. Neither diagnostic
mapper ships in either device archive.

| Cold run | Settings ms | Files ms | Clock ms | Home s | Combined audit |
| --- | ---: | ---: | ---: | ---: | --- |
| 668 A timing only | 35.923 | 32.783 | 31.971 | 25.517 | Pass |
| 669 A retained mappings | 34.503 | 29.835 | 30.199 | 24.647 | Pass |
| 670 A cached artwork | 39.381 | 14.813 | 14.694 | 25.691 | Partial ExtServices record |
| 670 B cached artwork | 36.767 | 14.532 | 14.509 | 25.307 | Pass |

The millisecond columns above cover the interval while the Canvas buffer
was locked. Holding the mapping saved little. In 668 A, Files consumed
31.641 ms of thread CPU time while locked for 32.783 ms. In 670 B the
same pair took 14.391 and 14.532 ms. The mean for the two Home icons
fell from 32.377 ms to 14.637 ms across the two 670 runs. Settings opens
from the app drawer and did not benefit in this test.

670 retains the 668 timing mapper and produces the filtered header
background at its final size once per layout. At width 1536 and height
up to 2048 the bitmap can take up to 9 MiB more persistent memory than
its half-width source. The resize temporarily needs both bitmaps. Other
widths and taller layouts retain the original render path. In all four
671 runs the entire Home preview immediately before Files and Clock
matched 668 A byte for byte. The drawer differed by up to five channel
levels, with 11 pixels differing by more than two. This compares selected
previews only.

In 670 A the length and payload of a start record were on another 16 KiB
page. The revised ExtServices reader recovered it in isolation. It checks
both neighboring messages, lengths, the same identity and thread,
consecutive sequences and bounded ordered timestamps. Ambiguous fragments
are rejected. The original combined result remains incomplete.

## Response with normal drivers

671 starts from [665](h4-home666.md) and changes the launcher APK and
its ARM64 ODEX and VDEX. The guest uses neither timing launcher hooks nor
the diagnostic mapper. The following values are medians from the same
script, measured before adding video overlays.

| Contact to first local change | 665, three runs | 671, four runs |
| --- | ---: | ---: |
| Files | 53.65 ms | 36.45 ms |
| Clock | 53.05 ms | 36.39 ms |
| Both Home icons | 53.35 ms | 36.44 ms |
| Settings from the drawer | 75.48 ms | 66.27 ms |
| All taps | 62.36 ms | 39.48 ms |
| Swipes with gaps above 25 ms | 6 of 18 | 8 of 24 |
| Median changes per second during a swipe | 59.64 | 59.59 |

The Home icon median fell 32%. Scrolling showed no sustained improvement.
All twelve 671 responses had consecutive previews from touch-down to first
change. The screen times below include further work after the icon reacts.

| Run | Home s | Settings ms | Files ms | Clock ms | Worst swipe gap ms | Later low-memory kills | Combined audit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 671 A | 25.654 | 1228 | 1087 | 921 | 32.24 | 2 | Incomplete SurfaceFlinger property |
| 671 B | 25.599 | 1186 | 1178 | 847 | 32.68 | 3 | Missing or ambiguous first-boot ART record |
| 671 C | 25.432 | 1231 | 1123 | 934 | 30.86 | 1 | Pass |
| 671 D | 25.232 | 1165 | 1132 | 849 | 31.92 | 2 | Pass |

The virtual Home screen appeared within 30 seconds in all four runs.
Only C and D also passed the combined startup and navigation audit.
The navigation recorder missed one preview each in A, C and D. There
were no black frames reported in the navigation checks. The recorded
virtual display changes and real-world display output are distinct.

## Files and the raised taskbar

In all four 671 Files launches, a 1536 by 234 premultiplied taskbar
at y=1780 over a 48-row status bar and an opaque RGBX base triggered
client composition. The four validation-to-present intervals were
123.67, 119.78, 129.48 and 148.48 ms. In D the corresponding preview gap
was 164.7 ms. In C a missing capture spanned the transition.

673 lets the existing PaintBars path handle this exact checked layout.
It copies the visible 34 bottom rows from the base. The fence, format,
blend, transform, crop, position, stride, size and Vulkan backend guards
still apply. The ARM64 pixel test passed for both compact positions and
the expanded bar, including guard bytes and channel order.

| Run | Enforcing boot check s | Home s | Focus observed s | Settings ms | Files ms | Clock ms | Files longest preview gap ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 673 A | 19.730 | 25.131 | 26.035 | 1173 | 1122 | 869 | 41.8 |
| 673 B | 19.862 | 26.660 | 27.592 | 1273 | 961 | 809 | 36.0 |

Both passed the combined audit with zero missed navigation previews,
zero black frames during the navigation checks and zero retained DRM
errors. A moved directly from expanded to compact bars. B reproduced the
raised opaque geometry in Files and Clock. The direct validation-to-present
times at those frames were 3.94 and 4.19 ms. Neither Files launch used
client composition. B showed first local changes at 75.38, 30.24 and
42.39 ms for Settings, Files and Clock. Settings took longer to show its
full layout than in the 665 A comparison. This change only covers a
specific transition.

Seven of twelve 673 swipes had gaps above 25 ms. The worst gap was
46.03 ms in A and 32.90 ms in B. A and B had two and three later
low-memory kills respectively. The next performance work should trace
the missed Settings redraws separately from launch composition and
compare memory pressure against the half-size artwork. No run establishes
sustained 60 fps, physical PowerVR acceleration or a physical boot time.

## Offline J72t diagnostics

672 applies the uninstrumented 671 launcher to the 666 archive.
674 uses the same system with the 673 composer installed in a copy of
the 672 device vendor. The bound stage is
`j72t-android-stage-49fc0969-555e3c7f`. The diagnostic kernel, J72t tree,
boot arguments, original memory policy and volatile data templates are
preserved. The VM vendor and timing mappers are excluded. Each ZIP
matched an independent rebuild. Each profile has separate pinned
checksums, test entry and preflight checks.

The final host suite passed 597 tests across 36 suites plus native
checks. The offline audit verified 121 APKs, 38 APEX packages, 21 firmware
files, 41 reachable modules, graphics imports, audio configuration and
image bindings. Sixteen optional or runtime links were absent offline.
All 306 cross-profile substitutions across 18 profiles were rejected.
Mocked preflight and disposable FAT32 tests checked collision rejection,
rollback after each of four writes and after publication, the synthetic
Omarchy default and filesystem integrity after unmount. This is a
host-only trial package. No iPad storage was accessed.

## Reproduction

Use private pinned inputs and empty output locations. Run the AOSP build
and package commands in WSL. Use the ARM64 Pi for the pixel tests and
the disposable KVM guests. Retain the stock drawer, repeat-scroll,
short-contact and early ART checks from 665. The initial mapper trials use
`build-pvr-vendor.sh --vm-map-home` or `--vm-map-home-hold` and the
corresponding VM profiles `--home-map` and `--home-hold` on 667.
For 670 build the launcher without `--plain` from the 667 timing bundle
and derive `--wall` on 668.

```sh
python3 -IB "$BOOT/h4-native-wall.py" --plain "$SYSTEM104" "$AOSP" "$FEEDBACK646" "$SYSTEM651" release671
python3 -IB "$BOOT/derive-h4-motion-vm.py" pack --plain "$SYSTEM651" release671/system.img plain.blk
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOCATOR" release673 --opaque
python3 -IB "$BOOT/derive-h4-motion-vm.py" install-direct --opaque "$VENDOR665" release673/composer vendor673.img
python3 -IB "$BOOT/derive-h4-motion-vm.py" pack --opaque "$VENDOR665" vendor673.img opaque.blk
python3 -IB "$BOOT/export-h4-workspace.py" build "$ZIP666" release671/launcher release672.zip
python3 -IB "$BOOT/export-h4-opaque.py" build release672.zip release673/composer release674.zip
python3 -IB "$BOOT/audit-h4-package.py" --opaque-diagnostic release674.zip "$AOSP/prebuilts"
bash "$BOOT/test-h4-host.sh"
```

```sh
bash "$BOOT/test-h4-direct.sh" release673/src/hwc2_device/h4-direct.inc
python3 -IB "$BOOT/derive-h4-motion-vm.py" derive --plain "$VM665/disk1.qcow2" "$VM665/guest.gz" plain.blk trial671
python3 -IB "$BOOT/derive-h4-motion-vm.py" derive --opaque trial671/disk1.qcow2 trial671/guest.gz opaque.blk trial673
python3 -IB "$BOOT/audit-h4-press.py" trace670b-frames.zip trace670b-logs.zip
python3 -IB "$BOOT/compare-h4-taps.py" --screens --phases trace673b-logs.zip trace673b-frames.zip
python3 -IB "$BOOT/compare-h4-taps.py" --screens rows665a-frames.zip trace673b-frames.zip --compare taps.mp4
python3 -IB "$BOOT/render-h4-tour.py" trace673b full.mp4 --keyguard --paced
```

The full renderer uses the expanded capture directory. Private recordings,
phase records and audits are in `outputs/ipad5-android16/VM-668` through
`VM-674` on the desktop. The 673 B comparison aligns touch-down with
665 A. The full tour uses one tick of pacing for colliding samples.
The files are encoded at 60 fps with no generated intermediate motion.
Frame timings in the tables come from the original traces.

| Artifact | SHA-256 |
| --- | --- |
| 668 mapper | `155eb82b26b5f0c85a959b89d594fc96292a6e6c357fb0ae0f00af2d5382919e` |
| 669 mapper | `cac743b54436a593ce65c596d1ef1d0c32981c07cc6ff04ced1ce02abf4cb0d1` |
| 670 timing system | `f3be37bf906dc948c42132322bf73d383a847a42c86159d67929becea6a777dc` |
| 671 and 674 system | `49fc096991deee54b9dbeea593fa2df76c930eb57c8c70d22639ed8518c7b690` |
| 671 VM disk | `1071c8ba71640e16a57f33cd172503358f61d8dbcf7c10358ade5450da446976` |
| 672 device ZIP | `c0e8489161866ac3309f2dd3adefa0188946e779518be46870ac5220b8ad7fa1` |
| 673 composer | `8d2837eae047c972f9121e87f8f0a39fce3a0d4d4ab1bf90df92d5fd03f10874` |
| 673 VM disk | `d44f48ed2e4783d0cfb389c470c95a4a6f02f1ce6ea0276852e9a759363e31b3` |
| 673 VM vendor | `e890b54f5e97e6d61aa68004480c9edb3e535b178f1b20141a6d8ca4fc5da72b` |
| 674 device vendor | `555e3c7f044654fddcbc72c6f1b02adc5842b85d398295b0c259467437a425d4` |
| 674 device ZIP | `8c9fa34996f303a7dc46e192715954caf508a839370de6b565bdd2d7360c0f9b` |
