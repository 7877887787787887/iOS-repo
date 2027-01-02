# J72t Android 16 VM input and frame pacing, trials 705 to 707

## Decision

Keep the timing changes experimental. The 707 guest tracked a steady
finger more closely in two runs. Clock tap feedback was still slower
than [704 C and D](h4-pointer704.md) and there were more long refresh
intervals. The 705 C clip is a good individual scroll sample. The
other 705 runs show why it cannot represent sustained performance.

The Raspberry Pi 5 ran ARM64 KVM with two virtual CPUs, 2 GiB guest
RAM and a 1536 by 2048 virtual display at 60 Hz. Inputs are scripted.
There was no physical iPad test. The VM does not measure the Apple touch
controller, panel latency, storage handoff or PowerVR execution.

## Tap to response and scrolling

All navigation runs use the same 40 ms taps, six swipes and timed
recorder. The drag estimates use the middle 100 to 380 ms of contact,
with input and observed pixels on the same host clock. The median is
over all individual swipe medians. The icon values measure the first
change near the tap. The screen times below measure the first matching
layout, including the toolbar for Clock. An app may still be busy.

| VM | Median first motion, ms | Tracking estimate, ms | Settings / Files / Clock icon, ms | Long flips | Swipes with a gap over 25 ms |
| --- | ---: | ---: | --- | ---: | ---: |
| 704 C, D | 51.39 | 40.72 | 70.80 / 52.83 / 39.79 | 11 / 368 | 4 / 12 |
| 705 A, B, C | 50.99 | 37.29 | 69.57 / 71.93 / 48.20 | 13 / 547 | 4 / 18 |
| 707 A, B | 49.64 | 35.47 | 69.60 / 49.62 / 46.43 | 13 / 360 | 4 / 12 |

705 replaces the two 4 ms phase offsets on 704 with requested work
durations of 12.5 ms for apps and 9.666667 ms for SurfaceFlinger.
707 changes only the latter to 12.666667 ms. This leaves three more
milliseconds for composition before the target refresh. The Settings
app, 699 compositor, kernel and heap policy stay the same. Two vendor
blocks changed from 704, plus the initramfs image manifest. The
combined checks require the requested properties in guest memory.
Those values alone do not prove individual scheduling decisions.

| Cold run | Home, s | Settings / Files / Clock screen, ms | Worst swipe gap, ms | Combined audit |
| --- | ---: | --- | ---: | --- |
| 705 A | 27.25 | 995 / 1097 / 712 | 34.27 | Passed |
| 705 B | 26.77 | 999 / incomplete / 813 | 35.64 | Incomplete Files redirect record |
| 705 C | 26.69 | 1067 / 1084 / 670 | 34.09 | Passed |
| 707 A | 26.67 | incomplete / incomplete / 758 | 36.10 | Passed |
| 707 B | 27.55 | 896 / 1193 / 708 | 34.14 | Incomplete ExtServices cleanup evidence |

An incomplete launch window means at least one missing preview.
The icon response and six swipes were independently observable on all
five boots. The two incomplete combined audits remain unresolved.
No launch duration is substituted from a warm reopen or from logcat.
705 C had a 597 ms period with the same Settings center content.
The Files and Clock icon submission-to-flip intervals on that run were
16.2 and 16.7 ms. On 707 A they were 5.7 and 2.0 ms. The icon responses
also improved from 60.28 and 58.51 ms to 48.11 and 47.74 ms between
those particular runs. Settings rose from 69.57 to 78.72 ms.

## What moves in the video

`audit-h4-travel.py` checks the raw gesture and guest display history,
reconstructs the paced 60 Hz output slots and tracks displacement
against the image preceding each swipe. It samples the middle of the
linear drag only. The region excludes the header, bars, scrollbar and
touch marker. A stationary tick has no change in the measured list
position. A large jump exceeds 1.5 times the mean input distance per
60 Hz tick for that swipe. This threshold is a diagnostic choice.
The optional video check also decodes all 900 presentation timestamps and requires
each tracked position to match the unmarked source within one pixel
of the 384 by 512 preview.

| Run | Stationary ticks | Large jumps | Mean absolute step error, preview pixels |
| --- | ---: | ---: | ---: |
| 704 C | 4 / 96 | 8 | 1.517 |
| 704 D | 3 / 96 | 3 | 1.039 |
| 705 A | 5 / 96 | 7 | 1.630 |
| 705 B | 2 / 96 | 2 | 0.868 |
| 705 C | 0 / 96 | 5 | 0.945 |
| 707 A | 3 / 96 | 8 | 1.641 |

Both 704 C and 705 C passed the decoded pixel and timestamp check.
The other rows use recorded source pixels and the paced export schedule.
In a separate run, 703 F used the same timed recorder with Android's
normal pointer batching. It reached Home in 26.40 s with a 42.73 ms
drag estimate, two stationary ticks and one large jump across 95
intervals. The combined audit could not confirm the direct Settings
launch transition. The independent swipe result does not clear that
failure.

707 B had a burst outside the exporter's one-frame buffering limit.
Its raw tracking measurement stands separately. The 705 C video covers
the first 15 seconds after the launcher check. It uses 484 source
previews across 13 gestures, keeping the previous screen during holds.
One missing sample at 25.40 s lies outside this excerpt. During the
six swipes one of 185 display intervals exceeded 25 ms. The exporter
does not interpolate or speed up motion. The colored dot represents recorded
input, independent of Android's response.

SHA-256 for the private 705 C clip is
`e5e2fb1eb4ab135bba6e3458b5593301616f625e7e88d87e46a88c63784d6051`.

The side-by-side private export pairs the original 704 C and 705 C
movies from their first frames, without retiming either gesture stream.
Its 900 timestamps were also checked at 60 fps. SHA-256 is
`27aaafea9802b997a06dfd3f9aa934760ae5b6c979deb0637f509366aa7a35f6`.

## Separate graphics guest 706 A

This puts the 699 tile compositor onto the 637 graphics probe system
instead of changing the navigation image. The older, unlocked route
uses longer intervals between gestures. Home appeared at 18.03 s,
boot and enforcing SELinux were confirmed at 18.37 s, and launcher
focus was observed at 19.23 s. Do not compare this time with 705 or
707 as a boot improvement.

- The stopped guest passed the PowerVR library, mapper and pitch checks.
  Vulkan found no physical GPU. The VM import probe used a simulated
  winsys. RGBA and BGRA four-corner EGL readback through 1536 by 2048
  and app YUV readback passed.
- All 192 swipe frames had direct copies, changed release fences and
  verified tile reuse. The full history also included 79,636 reused
  rows on 53 frames. The largest gap between changing swipe previews
  was 18.93 ms. Six app post records were missing from FrameTimeline.
- Graphics service identities matched. All 18 preoptimized APEX APK
  pairs passed. Two later background kills were retained. No protected
  kill or DRM failure was found in the checked log.

The host checks passed 673 tests in 38 groups and the native fixtures.
Four additional NumPy-based drag tests passed on the Pi.

## Reproduction

Use the private [704 chain](h4-pointer704.md#reproduction) and the
[rapid route](h4-rapid695.md#reproduction) with timed moves and reopen
capture. Preserve the original raw frames and timing logs together.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
for mode in pointer-work pointer-earlier; do
  python3 -IB "$tool" install-shift "--$mode" "$VENDOR699" "$mode.img"
  python3 -IB "$tool" pack "--$mode" "$VENDOR699" "$mode.img" "$mode.blk"
  python3 -IB "$tool" derive "--$mode" "$VM704/disk1.qcow2" "$VM704/guest.gz" "$mode.blk" "$mode"
done
python3 -IB "$tool" probe-tiles "$VM637/disk1.qcow2" "$VM637/guest.gz" "$COMPOSER699" probe706
# Use the 690 three-pair graphics capture and stop the guest before checking RAM.
python3 -IB "$BOOT/verify-h4-cold-tour.py" "$VM706/ram" trace706a --profile shift --canvas-map hold --home-composer --transitions --keyboard --probe706
bash "$BOOT/test-h4-host.sh"
python3 -IB "$BOOT/test-h4-drag.py"
python3 -IB "$BOOT/render-h4-tour.py" trace705c/tour all.mp4 --guided --paced --contact-only --motion-log trace705c-logs.zip
ffmpeg -n -i all.mp4 -map 0:v:0 -map_chapters -1 -an -frames:v 900 -c:v libx264 -preset veryfast -threads 3 -crf 12 -pix_fmt yuv420p -movflags +faststart clip.mp4
python3 -IB "$BOOT/audit-h4-travel.py" trace705c-logs.zip trace705c --video clip.mp4
```
