# Android 16 scrolling on the J72t VM, trial 699

## What changed

Start with [697](h4-still697.md), including its original 8m ART
free-space setting. Only the VM composer and its image binding change.
This experiment leaves the physical iPad and [device diagnostic
694](h4-blend694.md) unchanged. No physical boot, panel output,
PowerVR performance or touch latency follows from these results.

For an opaque 1536 by 2048 XBGR application with the 48-row status
bar and 234-row compact taskbar, divide rows 48 through 1813 into
21,192 horizontal tiles of 128 pixels each. Each private scanout
buffer has 84,768 bytes of color keys and one validity flag.
The three buffers keep independent histories. Hardware Composer
still requires sole framebuffer ownership and the existing fence
and CPU synchronization checks.

Each key requires an exact NEON comparison of all 512 input bytes
against the first pixel repeated. A mixed tile always goes through
the original channel shuffle and alpha conversion. Zero means
unknown. A verified solid tile can skip its write only when the
last output at that exact position on that same buffer had the
same opaque color. A different layout invalidates the buffer's tile
history. Both bars are repainted on every frame. The separate
premultiplied splash path keeps its previous whole-row checks.

The H4COPY03 record keeps the direct flag in bit 0, saved splash
rows in bits 1 through 11, and saved opaque tiles above bit 11.
The audit requires a valid layer layout, mutually exclusive reuse
types and actual tile reuse in each swipe. The offline replay also
checks each measured frame's clocks, presentation, layers and
three released inputs. Skipped output bytes are a logical count.
They do not directly measure memory bus traffic.

## Validation

Two ARM64 builds matched SHA-256
`58cadc4d677d0b22dc4ccf2c709f3e33d75fb92cac7777f45d7ae380dfd2edad`.
The vendor delta covers 77 blocks. The larger composer reaches
logical blocks 28892 and 28893 in the second extent of inode 14.
On the pinned parent these map to 386928 and 386929. Block 386926
belongs to logical block 32767. The trial checks the overlay,
the outer filesystem, reconstructed image digests and vendor
filesystem before starting Android.

The Pi ARM64 comparison passed all 512 single-byte mutations,
boundaries, changed bars, invalidation, output guards, fully mixed
frames and 25 synthetic scrolling panels against PaintBars. The
isolated benchmark was nearly tied at 2.494 versus 2.489 ms.
The host suite passed 654 tests across 37 Python groups plus native
fixtures. Timed guest results follow below.

## Full cold tests

Pi 5 KVM, two guest CPUs, 2 GiB RAM, 60 Hz virtual panel, synthetic
120 Hz swipe samples and a disposable disk on each boot. Timings
start at QEMU launch, include unlocking and preserve the rapid 13
gestures and later app reopens. The driver measurement runs from
validation start to present entry on the six Settings swipes.

| Run | Boot confirmed, s | Home, s | Focus, s | Drawer, s | Frames | Median driver time, ms | Tiles skipped | Combined check |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A | 19.73 | 25.70 | 26.00 | 26.96 | 196 | 3.028 | 61.86% | Passed |
| B | 19.72 | 25.73 | 26.00 | 27.06 | 197 | 2.913 | 62.04% | Passed |
| C | 20.00 | 27.21 | 27.55 | 28.40 | 192 | 3.129 | 61.93% | Missing Clock restore log |
| D | 19.89 | 25.31 | 26.05 | 26.64 | 195 | 2.827 | 61.84% | Passed |

Run A missed one preview between 26.437 and 26.663 seconds into
the recording, after the main timed gestures. C showed the Clock
toolbar on reopen, but the activity history lacked its matching
restore record. The startup verdict stays incomplete.
A, B and D confirmed enforcing boot, all 18 APEX preopt pairs,
launcher focus and the complete navigation sequence. The four
runs have intact scroll windows and initial app measurements.

Across 780 frames the median driver interval was 2.925 ms.
The reference was 3.883 ms across 763 frames. This is a 24.7%
reduction for this operation. The 95th percentiles were 4.449
and 5.639 ms respectively. All 780 frames verified some reuse,
totaling 10,234,815 tiles, or 61.92% of eligible tiles.

Keep 699 experimental. The driver submitted all measured frames
on time. Each of the 15 long flips in 756 intervals had a matching
long requested interval. The reference had 18 long flips in 739
intervals. Eleven out of 24 swipes on each version had a preview
gap above 25 ms. Worst gaps were 34.79 ms on 699 and 34.59 ms
on 697. Median drag delay across run estimates increased from
48.35 to 53.16 ms. First movement rose from 63.78 to 65.94 ms.
The driver improvement did not translate to smoother interaction.

## Application response

| Median from tap, ms | Settings | Files | Clock |
| --- | ---: | ---: | ---: |
| First icon change | 75 | 41 | 38 |
| First recognizable layout | 1089 | 1071 | 755 |
| Longest unchanged center after icon feedback | 543 | 253 | 338 |

The extended feedback check correlates each interval of identical
central content with validated composer layers and preview timestamps.
The same center can persist across many different presentations.
Settings held for 460 to 681 ms over 27 to 36 frames. On each run
the largest part coincided with the three-layer premultiplied
launch surface and expanded bar, accounting for 352 to 431 ms.
The layout time does not prove input readiness.

On D the private stopped logs tied the Settings launch request to
window transition 5. Relative to ActivityTaskManager START 14247,
the shell received the request after 0.95 ms, finished its animation
after 348.04 ms at sequence 14311 and ActivityTaskManager reported
Displayed at 882.62 ms at sequence 14408. The gap was 534.58 ms.
Settings reported a 10.84 ms thread suspension at 840.88 ms.
These guest log times do not measure the host tap or scanout.
Check activity inflation, resource loading and first draw before
making another change to the animation timing.

## Reproduction

Use the same private 697 parent and ARM64 KVM harness. Set BOOT to
the checkout's boot directory and work in new private directories.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$FIXED_PAIR" "$ALLOCATOR" release --scroll-tiles
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-direct --scroll-tiles "$VENDOR697" release/composer vendor699.img
python3 -IB "$tool" pack --scroll-tiles "$VENDOR697" vendor699.img tiles.blk
python3 -IB "$tool" derive --scroll-tiles "$VM697/disk1.qcow2" "$VM697/guest.gz" tiles.blk trial699
bash "$BOOT/test-h4-host.sh"
# On ARM64, with the generated include files together
bash "$BOOT/test-h4-direct.sh" release/src/hwc2_device/h4-direct.inc
```

Keep both dictionaries from copy_entries with the same run's data
as still-rows.json and scroll-tiles.json, and the result as
copy-release.json. Replay the measurements and recording separately.

```sh
python3 -IB "$BOOT/replay-h4-spacing.py" --panels trace699{a,b,c,d}-logs.zip
python3 -IB "$BOOT/compare-h4-taps.py" --phases trace699a-logs.zip --holds trace699a-frames.zip
python3 -IB "$BOOT/render-h4-tour.py" trace699a/tour full.mp4 \
    --guided --contact-only --paced --motion-log trace699a-logs.zip
```

The 15-second clip covers run A from the start of the navigation
recording through the final return to Home. Its 470 consecutive
preview samples are presented at real speed without interpolation.
The export permits up to one extra tick of buffering. All 900 video
frames decoded and the timestamps matched the 60 fps timeline.
SHA-256 is `8ebbe5162a74ecb417dd803350eb0c49f6c27a1026704e88992f65916085238d`.
