# J72t VM 658 and 659, input and frame timing

## What a tap looks like

In 659 C the first change near an icon took 58 to 82 ms. A recognizable
app screen took 1.03 to 1.63 seconds from the same contact. The app
screen check matches pixels and cannot establish when every control accepts
input. The virtual display showed six smooth scrolls once motion began.
The earlier identical configuration had one noticeable pause.

| Run | Settings | Files | Clock |
| --- | ---: | ---: | ---: |
| [656 C](h4-lift656.md) | 78.55 ms / 1.523 s | 50.94 ms / 1.163 s | 58.75 ms / 1.121 s |
| 658 C | 66.25 ms / 1.410 s | 51.00 ms / 1.414 s | 57.63 ms / 1.085 s |
| 659 B | 66.10 ms / 1.512 s | 55.88 ms / 0.987 s | 66.98 ms / 1.097 s |
| 659 C | 81.56 ms / 1.626 s | 57.99 ms / 1.183 s | 66.19 ms / 1.027 s |

Each cell gives the first local change and the first matching layout.
The timer starts immediately before sending input to QEMU. The local
check uses the same green-channel sample grid as 656. The recorded
contacts in 659 C lasted 41.5 to 41.6 ms. The display preview is sampled
before the touch marker and caption are added. There were no missing
previews from contact to layout in either 659 short-contact run.

## Cold starts

Raspberry Pi 5 KVM, ARM64, two virtual CPUs, 2 GiB, Android 16 enforcing,
software rendering and a virtual 1536 by 2048 panel at 60 Hz. Each run
used a fresh snapshot and stock animation durations. The times include
the wait for the unlock prompt and a 1.4 s settling interval. Short
contacts use six alternating swipes 1.1 s apart. Traced runs use two
swipes 3.8 s apart and 70 ms taps. The observer and log checks run
separately from the screen capture.

| Run | Input | Home (s) | Drawer (s) | Longest scroll gap (ms) | Combined checks |
| --- | --- | ---: | ---: | ---: | --- |
| 656 D | Traced | 23.458 | 24.793 | 18.90 | Pass, additional timing trace incomplete |
| 658 A | Traced | 25.911 | 27.198 | 18.47 | Missing shared ART evidence for HealthConnectController |
| 658 B | Short | 25.265 | 26.584 | 35.51 | Split DeviceLockController record |
| 658 C | Short | 24.911 | 26.148 | 34.30 | Pass |
| 659 A | Traced | 25.041 | 26.393 | 18.21 | Could not verify a unique Settings start and bind |
| 659 B | Short | 25.412 | 26.718 | 42.89 | Pass |
| 659 C | Short | 25.238 | 26.526 | 18.38 | Pass |

The 658 B record contained one HWUI warning between the ART result and
three startup markers. The reader now recognizes that exact payload and
checks UID, process, thread, sequence, clock and anchors. A targeted
replay recovered the skipped result at sequence 4120. Eight other pairs
were no longer retained. B remains a failed combined run. In 658 C the
mapper window analysis was run separately after the original checks.

659 B and C each verified 18 ART pairs, launcher focus before 30 s and
at exit, the app screens, a return Home, the retained phase property and
graphics services. No black navigation frames or retained DRM errors
were seen. The low-memory log recorded five later process kills in B and
two in C. These short tests cannot rule out future memory pressure.
The 659 C observer confirmed enforcing boot at 19.783 s and focus at
25.892 s. Home first appeared at 25.238 s.

## What changed

658 uses the same CPU composer as 656 with the earlier VM-only gralloc
library. It retains up to four mapping references per process on eligible
linear full-panel XBGR buffers in the ADBE test backend. Its fast path
requires UID 1000 and the main thread, checks usage and permissions and
keeps invalidate, flush and normal buffer release. Protected, camera
and hardware video buffers are excluded.

The independent 656 D timing analysis lost the return sample at sequence
718. In 658 A, FrameTimeline matched 35 of 35 Settings posts down and
28 of 30 up. All 63 retained mappings, with zero new mappings. The
median times from posting to compositor wake were 4.098 and 4.197 ms.
These observations do not establish the cause of any gap on other runs.

659 changes only `ro.surface_flinger.vsync_sf_event_phase_offset_ns` to
4,000,000 on top of 658. This tests a later compositor wake, allowing
more time to draw and less time to compose. The property and service
state checks cannot establish the scheduling of every frame.

| Swipe | 659 B changes/s | B longest gap (ms) | 659 C changes/s | C longest gap (ms) | C first change (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Down 1 | 59.84 | 17.88 | 60.04 | 18.38 | 74.8 |
| Up 1 | 55.85 | 42.89 | 59.77 | 17.68 | 70.1 |
| Down 2 | 59.88 | 19.25 | 59.97 | 17.86 | 70.0 |
| Up 2 | 59.75 | 18.95 | 59.97 | 18.25 | 71.5 |
| Down 3 | 59.83 | 17.93 | 59.81 | 17.98 | 70.1 |
| Up 3 | 59.79 | 17.58 | 59.80 | 18.32 | 68.6 |

Rates use distinct content updates and elapsed guest time inside each
swipe. A short sample can slightly exceed the nominal refresh rate.
First change uses the host clock from contact and includes the distance
needed to start a drag. Neither measurement includes a physical panel.

In 659 B the first return had flip gaps at 678 and 680 and requested
gaps at 680 and 682. The slowest Settings draw in that interval took
27.495 ms. In C there were no requested or observed flip gaps over
25 ms while scrolling. The slowest draw in those windows took 14.549 ms.
Both runs used three buffers per window and no new mappings. The window
check counts unlocks after the first submission through the last and
requires at least 90 percent coverage with retained references. Only the
separate timing trace matches individual posts. The C launch paths still
included three validation-to-present-start intervals over 16.67 ms.

The next performance target is cold app launch, especially Settings.
The two runs do not demonstrate a consistent latency reduction. Retain
the 656 baseline for comparisons. The physical [657 archive](h4-lift657.md)
has neither experimental change. No iPad was contacted.

## Reproduce

Use the private 656 inputs, retained mapper from 628 and a new directory
for each output. The vendor, block delta, disk, guest and manifest
matched on repeat generation for both profiles. Each disk embeds its
absolute backing path. For 659 use the pinned 658 pair at the tested
path. A new 658 disk produced with a different 656 backing path will
fail the parent digest check. Roll back by selecting the original 656 disk and
guest together. Keep all VM files separate from device archives.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-reuse "$VENDOR656" "$HOLD_MAPPER" vendor658.img
python3 -IB "$tool" pack --reuse "$VENDOR656" vendor658.img map.blk
python3 -IB "$tool" derive --reuse "$DISK656" "$GUEST656" map.blk trial658
python3 -IB "$tool" install-shift vendor658.img vendor659.img
python3 -IB "$tool" pack --shift vendor658.img vendor659.img phase.blk
python3 -IB "$tool" derive --shift "$DISK658" "$GUEST658" phase.blk trial659
bash "$BOOT/test-h4-host.sh"
```

Use the [656 recorder](h4-lift656.md) with the matching guest and disk.
For the short contacts, set J72T_VM_REPEAT_SCROLL and J72T_VM_QUICK_CONTACTS
to 1. For the separate trace, unset those two and set J72T_VM_FRAME_TIMELINE
and J72T_VM_CANVAS_SNAPSHOT to 1. Keep the default host scheduler. The
host suite passed 572 tests across 36 suites plus native checks.

## Real-time recordings

The three-tap clip uses three independent 3 s segments. Each begins
500 ms before touch-down. The exporter rejects missed samples in any
segment and shows the measured times when their previews appear.
The full recording has 606 navigation previews with no missing sequence.
Eight boot previews were missed between 18.23 and 19.80 s before unlock.
The 19 s excerpt spans 22 to 41 s. A buffer of at most one additional
video tick preserves all eight otherwise colliding navigation previews.
No interpolated motion or playback speed changes were used.

```sh
python3 -IB "$BOOT/compare-h4-taps.py" phase659c-frames.zip --responses taps.mp4
# For the full recording use the expanded private frame directory.
python3 -IB "$BOOT/render-h4-tour.py" phase659c full.mp4 --keyguard --paced
ffmpeg -nostdin -v error -xerror -n -ss 22 -i full.mp4 -t 19 -map 0:v:0 -map_chapters -1 -an -c:v libx264 -threads 3 -preset veryfast -crf 14 -pix_fmt yuv420p -movflags +faststart short.mp4
```

The private Windows outputs are under `outputs/ipad5-android16/VM-658`
and `outputs/ipad5-android16/VM-659`. Only source and notes are published.

| Artifact | SHA-256 |
| --- | --- |
| Mapper | `61b282984a438333472fdfb02d93966911718301c60f4e486b619c8788152102` |
| 658 vendor | `f187275cf93ca5512cf7029bc192544ebc302ecae1465ef6fe486089cc6fa2d2` |
| 658 delta | `56f31ef4c5d71b367e46a5d88c032bd2466ded38cba98818a19ee2b1afd04373` |
| 658 disk | `afd42b420da0c2dd4e63417c55d346eb237e34488cdcb3345a4b006e6c0d9234` |
| 658 guest | `a1cd8d4d50adeb0d5c8fd156e6c3595f0ff293adfdb8d2095661ca33d4aff72e` |
| 659 vendor | `c1e936222416152ca690bdf9c14b3a5276e494aea1e27aeecff413989e507454` |
| 659 delta | `cbd6c0c97f11fd9b7492bd1fcc0879be9814915feacf06512475ce99e1a8e47a` |
| 659 disk | `8c1037d9cc1415dbb4a66e382d23ce970ee61502c7dcc2928e1da9650ea73dcb` |
| 659 guest | `fbfa863b952a9ce8db82cb2bf36f5b495709f22d5f40750ab1ece09b75108392` |
| 659 C taps, 540 frames | `33eb4edc7949685130bc66311300a86085820ac11b5145e5422606ea487e0fcf` |
| 659 C scroll, 1140 frames | `a985d5fe2fc179889571463ac1522a1595ec2058e775d1667cb12a212097f724` |
| 659 C full, 4111 frames | `5484bd447efcad321e001e02c6db3a744a43d1d95567aec0faf1ddce349abead` |
