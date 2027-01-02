# Taps and scrolling on the J72t Android 16 VM

## Decision

Keep 695 experimental. Its six rapid swipes had fewer long display
intervals than the other two trials. The longest gap still reached
almost 50 ms, and the median tracking estimate was slightly worse than
693 F. The tests used one rapid run per configuration. There is no
consistent winner or evidence for changing the physical device defaults.

The runs used Pi 5 ARM64 KVM with two virtual CPUs, 2 GiB guest RAM,
a 1536 by 2048 virtual panel at 60 Hz and synthetic input. No physical
iPad test took place. [Device diagnostic 694](h4-blend694.md) is unchanged.

## Rapid test

The older test holds the drawer for 2.9 seconds and Settings for 4.4
seconds before the next input. Rapid mode sends the same 40 ms app
taps and the same six 120 Hz swipes. It starts the next input after
1.05 seconds for the drawer, 1.85 for Settings and 0.8 for each swipe.
The simulated charging ripple now occurs on the final Home screen.
The normal route still checks charging in Files. Both routes require
a settled Files view. The launch analysis stops before the next gesture.

| Cold VM | Home, s | Launcher focus, s | Drawer, s | Full audit |
| --- | ---: | ---: | ---: | --- |
| 687 F | 26.79 | 27.62 | 28.09 | Missing or ambiguous ART record |
| 693 F | 27.04 | 27.47 | 28.28 | Missing second Files launcher start |
| 695 B | 26.74 | 27.60 | 28.02 | Passed, one later background kill |

All three passed the separate screen and swipe checks. On 695 B the
boot observer confirmed enforcing mode and boot completion at 19.74 s.
It verified all 18 APEX preopt pairs. The low memory killer removed
com.android.provision in the background. No preview was missed during
the 559-frame main capture or the 149-frame reopen capture. The initial
rapid route lasted 13.48 s from first contact through last release.

| VM | Icon feedback for Settings / Files / Clock, ms | First layouts, ms | First list motion, ms | Drag estimate, ms | Long flips / intervals | Worst gap between content updates, ms |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 687 F | 79 / 52 / 32 | 1090 / 1031 / 714 | 70.4 | 54.8 | 8 / 183 | 42.58 |
| 693 F | 63 / 59 / 38 | 1211 / 1137 / 787 | 60.9 | 48.3 | 9 / 183 | 34.50 |
| 695 B | 69 / 56 / 38 | 1162 / 1101 / 924 | 65.2 | 50.9 | 6 / 184 | 49.32 |

First motion and drag are medians across six swipes. The icon and screen
timers start at the recorded press, using local pixel changes and the
first matching layout respectively. A matching Clock toolbar does not
establish that every control is ready. These observations precede scanout.
The drag estimate includes gesture recognition and sampling.

Trial 695 changes both SurfaceFlinger phase properties from 7 to 4 ms
using the same compositor, system and heap as 693. Only vendor block
10609 and the guest binding change. Both 4 ms properties were verified
on 695 B. Validation to flip rose from 9.20 to 12.23 ms. All six long
intervals on B had long requested intervals, including one 50 ms request.
None of the submissions missed its target. The next useful measurement
is when the app posts and when SurfaceFlinger first has work to latch.

## Diagnostic runs

- 695 A used the normal short-tap test, reached Home in 26.47 s and
  had five long flips out of 181 intervals. The startup audit lacked
  the first Files display record. The header was split 11 bytes into
  the writer IDs at a 16 KiB boundary. A replay on the stopped guest
  matched its only header prefix, two neighboring text records and
  binary event 15233 with the same component and 625 ms duration.
  Text entry 15234 gave 624.96 ms from START to Displayed. This repairs
  the isolated check. The original combined result remains incomplete.
- On 693 D an optional Canvas trace was unavailable. On 693 E the
  longer sampling schedule overlapped the timed charging interval. The
  middle return did not match the expected Settings screen. Four
  individual motion windows had usable FrameTimeline records. Three
  late posts were 0.48 to 1.21 ms past the estimated nominal wake time.
  Exclude both runs from the rapid comparison.

## Reproduction

Use the [693 setup](h4-blend694.md) with the pinned parent. Derive
the overlay on the same host as its backing disks.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-shift --headroom "$VENDOR693" headroom.img
python3 -IB "$tool" pack --headroom "$VENDOR693" headroom.img headroom.blk
python3 -IB "$tool" derive --headroom "$VM693/disk1.qcow2" "$VM693/guest.gz" headroom.blk trial695
export J72T_VM_RAPID=1 J72T_VM_QUICK_CONTACTS=1 J72T_VM_REPEAT_SCROLL=1
export J72T_VM_EARLY_ART=1 J72T_VM_PANEL_TIMING=1 J72T_VM_REOPEN=1
# After a fresh private capture and collection of the corresponding logs
python3 -IB "$BOOT/replay-h4-spacing.py" trace695b-logs.zip
python3 -IB "$BOOT/audit-h4-drag.py" trace695b-logs.zip trace695b-frames.zip
python3 -IB "$BOOT/compare-h4-taps.py" --screens --phases trace695b-logs.zip trace695b-frames.zip
python3 -IB "$BOOT/render-h4-tour.py" trace695b/tour full.mp4 --guided --paced --contact-only
```

The 15-second clip uses the first 900 frames of the navigation recording.
It excludes the later idle charging observation. The dot follows the last
known contact at each video sample and disappears on release. Timings
are computed from the original previews. The export can buffer a preview
by one extra refresh to avoid collisions. It preserves long gaps and
does not interpolate motion. The video decodes at 768 by 1200, H.264,
60 fps. SHA-256 is
`52957f92819d12432f154a7f40ba01f04a0e54038ef5c4f67f306f0ac4144c4d`.
The host suite passed 633 tests in 36 groups.
