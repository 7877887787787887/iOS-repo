# J72t Android 16 VM Settings scroll test, trial 628

**The recorded run reached Home in 19.51 seconds and averaged 59.87
visible changes per second across six Settings swipes.** One of the
other runs dipped to 55.68 on a swipe. Keep mapping reuse opt-in.
The Pi 5 KVM guest used two ARM64 vCPUs, 2 GiB of memory, a 60 Hz
virtual panel and software rendering. Physical iPad graphics, input
latency, boot time and stability remain unverified.

## Cold boot results

Times are seconds from VM launch. Confirmation requires Android boot
completion and enforcing SELinux. The FPS columns show rates from
guest timestamps during motion. Short measurement windows can fall
on either side of the nominal refresh rate. Response is mean time
from simulated contact to the first visible preview change.

| Run | Home | Confirmed by | Launcher focused | Swipe FPS range | Longest gap | Response |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| traca | 19.299 | 19.571 | 20.307 | 57.60–59.99 | 36.43 ms | 67.9 ms |
| holda | 19.513 | 19.787 | 20.531 | 59.72–60.25 | 19.07 ms | 67.4 ms |
| holdb | 18.872 | 19.151 | 19.895 | 59.79–60.07 | 18.38 ms | 69.2 ms |
| holdc | 18.799 | 19.071 | 19.818 | 55.68–59.97 | 33.08 ms | 69.1 ms |

The boot and navigation checks passed on all four runs. The full
post-boot audit passed on traca, holda and holdc. In holdb the
SurfaceFlinger snapshots lacked display targets for sequences 568,
698 and 828. The preview and compositor records are available, but
that run failed the timeline audit. No missing targets were inferred.

The first upward swipe in holdc missed two refreshes. At sequences
540 and 572 the app posted 2.031 ms and 7.962 ms after the nominal
wake times. The drawing buffer was locked for 19.466 ms and 26.802 ms
while the thread consumed 9.757 ms and 10.513 ms of CPU time.
The evidence leaves the cause of the off-CPU time open. There were
two skipped tour captures outside the measured swipe windows. All
six swipe windows have complete capture coverage. One incomplete
event pair was excluded from the holdc trace.

## What changed

Both builds use the same 4 ms SurfaceFlinger offset and the cached
composer. Only the allocator and its image binding differ. The trace
mode records CPU and monotonic timestamps at map and unlock. The
hold mode also retains one mapping reference for each eligible buffer,
up to four per process. Settings used three. One full screen mapping
covers 12 MiB of existing storage. The driver still observes the
normal lock, invalidate, unlock and destruction paths. This test is
restricted to the main thread of UID 1000, the VM ADBE backend, the
exact linear 1536 by 2048 XBGR8888 layout and frequent read/write
usage. Protected, camera and hardware video buffers are excluded.

Across the six swipe medians, the time between map completion and
unlock fell from 13.069 ms in traca to 11.451 ms in holda. Main thread
CPU time in that interval fell from 11.351 ms to 9.448 ms. The map
and unlock calls themselves had cost just 0.08 ms combined. This
comparison measures work inside the interval. It does not identify
the cause of each saved cycle or establish a device speedup.

The baseline had 188 matched posts, each with a fresh mapping.
Two incomplete event pairs were excluded from its full trace. The
first reuse run had 192 matched posts and zero fresh mappings during
those posts. Each swipe needs at least 90% mapping coverage of its
matched posts. Identical repeated surface records require independent
evidence from a unique Settings unlock within 4 ms before posting.
Conflicting copies, ambiguous unlocks or a missing display target
still fail verification.

## Video fidelity

The 12-second scroll video uses the holda preview samples at their
recorded times, with idle time removed between gestures. The previous
fixed trims missed six distinct scrolling frames when resampling at
60 FPS. The exporter now tries trim positions within half an output
frame of the original start. For this clip the only changes were
0.417 ms earlier for down2 and 1.389 ms earlier for up2. There is
no motion interpolation or speed change. `--require-all` rejects
an export that would skip a measured scrolling sample.

The 720-frame H.264 file includes 35, 31, 34, 30, 35 and 30 measured
motion samples. For all 195, the decoded panel crop downscaled to the
384 by 512 preview size matched its expected source more closely by
squared RGB error than either adjacent sample in the same swipe.
The full cold boot video is 4,342 frames at 60 FPS, with startup and
idle periods preserved. It holds the most recent preview between
updates. Only the short export was checked for complete swipe coverage.

## Reproduction

Follow [the 626 procedure](h4-cadence626.md#reproduction) to produce
the shift profile and [627](h4-timeline627.md) for the timed observer.
Set `AOSP` to the source checkout, `PAIR` to the pinned allocator input
directory, `SHIFT` to the shift image pair and `BOOT` to this directory.
Use fresh output paths for each mode.

```sh
mode=hold  # repeat with trace for baseline
J72T_PRIME_DIAGNOSTIC=3 bash "$BOOT/build-pvr-vendor.sh" \
    "$AOSP" "$PAIR" "$PWD/$mode-lib" "--vm-map-$mode"
python3 -IB "$BOOT/h4-vm-pacing.py" map "$mode" \
    "$SHIFT/vendor.img" "$SHIFT/guest.gz" \
    "$PWD/$mode-lib/libminigbm_gralloc.so" "$PWD/$mode-guest"

# Use the resulting vendor and ramdisk together with the same 622 system.
# Record with the 627 timed observer. Run the following after QEMU exits.
export J72T_VM_NATIVE_SCAN=1
python3 -IB "$BOOT/verify-h4-cold-tour.py" "$WORK/ram" "$CAPTURE" \
    --profile shift --canvas-map "$mode" >cold.json 2>checks.log
python3 -IB "$BOOT/render-h4-swipes.py" "$CAPTURE/tour" scroll.mp4 --require-all
python3 -IB "$BOOT/render-h4-tour.py" "$CAPTURE" boot.mp4 --boot
bash "$BOOT/test-h4-host.sh"
```

Both libraries rebuilt with identical digests. Host tests cover access
modes, excluded layouts, the four-buffer limit, unmapping and teardown.
The image builder reproduced both trial vendor hashes, guest bytes and
manifests, including the original system hash. The host suite passed
505 tests across 34 suites. Raw images, frame archives and recordings
stay outside Git. The local output directory is
`outputs/ipad5-android16/VM-628`.
