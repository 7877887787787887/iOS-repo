# J72t Settings first layout on the two-core Android 16 VM

## Result

Keep 703 experimental. Both corrected guests booted and passed the
combined startup and navigation audit. The median time from Settings
press to the first matching layout was 1,068.7 ms in these two runs,
compared with 1,089.3 ms in four [699 runs](h4-scroll699.md). The
difference of 20.6 ms is small compared with run-to-run variation.
The longest stationary part of a typical launch grew from 543.23 to
567.81 ms. No reliable speedup or sustained smooth scrolling follows
from this sample.

These tests used a Pi 5 KVM host, two ARM64 guest CPUs, 2 GiB guest RAM,
the same 699 composer, 1536 by 2048 virtual display at 60 Hz, rapid
synthetic contacts and 120 Hz swipe samples. The 384 by 512 previews
include polling delay. The iPad was untouched. This experiment provides
no measurement of physical cold boot, touch, PowerVR or panel timing.

## Trial 702

An extra 13 methods around AndroidX RecyclerView measurement, row
creation, binding and drawing supplement the original 27 [Settings
lifecycle markers](h4-settings701.md). The view logger stops emitting
events on the first RecyclerView draw exit. The hooks still have a
cost. Exclude this package from speed comparisons.

| Run | Home, s | Resume exit to first measure, ms | First layout pass, ms | Second, ms | Third, ms | Draw exit to Displayed, ms | Combined audit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A | 27.40 | 45.10 | 128.67 | 31.92 | 47.76 | 17.50 | Passed |
| B | 26.70 | 51.52 | 66.77 | 22.18 | 9.38 | 57.44 | Missing Clock restore record |
| C | 25.83 | 59.85 | 70.60 | 27.29 | 11.77 | 36.39 | Missing Clock restore record |

These three intervals come from paired dispatchLayoutStep2 timestamps.
The first two were inside measurement, the third inside onLayout.
Both the launcher and Settings ran on all three boots. No capture has
a complete nested row trace. Strict replay rejects these logs. The
explicit outer-only analysis requires complete matching outer markers
from the same Settings PID between the system's launch and display
records. It preserves the separate navigation verdict and excludes all
row totals. No missing interval is estimated.

## Trial 703

The stock Settings homepage uses a RecyclerView inside a NestedScrollView.
Measurement can lay out the entire list with an unspecified height.
When the final dimensions arrive, RecyclerView can repeat the work
because the layout manager still has the previous height.

The new code remembers only the list returned by TopLevelSettings and
only until its first layout. Before normal dispatch it checks for the
expected vertical linear manager and completed auto-measurement, no
pending changes, saved state or animations requiring layout, exact
width and unchanged measured dimensions. Every adapter position must
already have a corresponding measured row. Decorated bounds must tile
the available space without an offset, gap or overlap. If these checks
pass, the manager receives the exact final specs. Android retains
control of dispatch, pending changes, subsequent layout and drawing.
A decision of zero records reuse. Other results keep normal layout.
The hook does not fabricate frames or change the gesture timings.

The first experiment (703 A) crashed Settings on a missing
LinearLayoutManager.getReverseLayout method. The development AAR
included it, but the packaged DEX did not. The replacement uses the
available isLayoutReversed method and checks the actual decorated
bounds. The build now resolves helper dependencies against classes
in the shipped DEX, with an explicit list of inherited Android View
methods. It rejected the crashing helper and checked 62 references
in the corrected one. Only the corrected guest is registered in the
VM profiles. Both corrected image builds matched byte for byte.

| Measure | 703 B | 703 C |
| --- | ---: | ---: |
| Enforcing boot confirmed, s | 19.76 | 19.90 |
| Home visible, s | 26.63 | 26.20 |
| App drawer visible, s | 27.93 | 29.50 |
| Settings icon response, ms | 75.60 | 69.41 |
| Settings layout, ms | 1038.9 | 1098.5 |
| Longest unchanged Settings center, ms | 560.34 | 575.27 |
| Android START to Displayed, ms | 799.80 | 865.25 |
| Files layout, ms | 1150.3 | 978.9 |
| Clock toolbar, ms | 764.4 | 745.9 |
| First scroll motion, ms | 65.27 | 64.41 |
| Median drag estimate, ms | 52.30 | 45.11 |
| Swipes with a preview gap over 25 ms | 4 of 6 | 1 of 6 |
| Worst measured preview gap, ms | 63.96 | 33.90 |

The app timing records confirmed decision zero at 748.29 and 791.38 ms
on the guest launch clock. These records demonstrate the guarded branch
ran. They do not count internal dispatches in the uninstrumented list.
Both combined checks verified 18 APEX precompiled pairs and one drawer
attempt. B missed one preview in the later reopen test. Both main
recordings were complete. B recorded two later background kills, C one.
All 376 measured frames reached submission before their targets.
Of 364 intervals, 16 flips exceeded the long-gap threshold, with one
long flip without a matching long requested interval. The second swipe
down in C averaged only 46.29 content changes per second. Investigate
that window alongside the final swipe up in B.

Compared with 699 A, seven settled previews per run differed only in
22 pixels within the Storage summary. The bounding box was x 41 to 47
and y 412 to 417 at the top or y 133 to 138 after scrolling. The
comparison uses the preview rows 12 to 452 and excludes the bars.
It cannot establish correctness for other screens, sizes or languages.

## Reproduction

Use the pinned 671 system, AOSP tree and 699 VM backing chain from
[the previous experiment](h4-settings701.md). Start in a new directory.

```sh
for variant in views layout
do
  bash "$BOOT/build-h4-settings-timing.sh" "$AOSP" "$SYSTEM" "$variant" "--$variant"
  python3 -IB "$BOOT/h4-settings-timing.py" "$SYSTEM" "$AOSP" "$variant/Settings.apk" "$variant.img" "--$variant"
  python3 -IB "$BOOT/derive-h4-motion-vm.py" pack "--settings-$variant" "$SYSTEM" "$variant.img" "$variant.blk"
  python3 -IB "$BOOT/derive-h4-motion-vm.py" derive "--settings-$variant" \
    "$VM699/disk1.qcow2" "$VM699/guest.gz" "$variant.blk" "trial-$variant"
done
bash "$BOOT/test-h4-host.sh"
```

Use the 699 rapid navigation and reopen harness. Preserve the guest
tags J72Settings, J72Views and J72HomeList through the existing
`audit-h4-settings.py --collect` route. Replay each measure separately.

```sh
python3 -IB "$BOOT/audit-h4-settings.py" --outer-only trace702{a,b,c}-logs.zip
python3 -IB "$BOOT/audit-h4-settings.py" trace703{b,c}-logs.zip
python3 -IB "$BOOT/compare-h4-settings.py" trace699a-frames.zip trace703{b,c}-frames.zip
python3 -IB "$BOOT/replay-h4-spacing.py" --panels trace703{b,c}-logs.zip
```

The host suite passed 663 tests across 38 Python groups plus native
fixtures. Both real-time exports use the first 15 seconds of navigation,
13 gestures, 60 video frames per second and no interpolation. The clips
contain 500 original previews in B and 488 in C. All 900 output frames
per clip decoded with the expected timestamps.
