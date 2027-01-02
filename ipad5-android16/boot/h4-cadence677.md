# J72t Android 16 tap response and scrolling, VM trials 675–677

The [673 baseline](h4-workspace671.md) and all three experiments use the
same system image, launcher and graphics code. The Pi 5 runs an ARM64 KVM
guest with two vCPUs, 2 GiB RAM, a 1536 × 2048 virtual panel, 60 Hz output
and synthetic tablet touches. This is a cold boot to the default swipe
screen on each run. These results do not establish iPad boot time, touch
latency, physical panel output or PowerVR acceleration.

## What changed

Each trial starts from 673 independently. Only two vendor blocks change.
The build checks the original vendor and property file, filesystem,
modified image, delta and guest hashes. No experiment is enabled in the
674 physical diagnostic package.

- 675 sets only the SurfaceFlinger event phase to 4 ms. This isolates the
  change from the alternate mapper used in an earlier experiment.
- 676 sets only the app event phase to −2 ms. The corresponding defaults
  in the checked AOSP VsyncConfiguration.cpp are 1 ms.
- 677 keeps the original timing. It uses the target utilization (0.75),
  minimum free space (512k) and maximum free space (8m) from AOSP
  `frameworks/native/build/tablet-10in-xhdpi-2048-dalvik-heap.mk`.
  It keeps the existing heap start, 128 MiB growth limit, 256 MiB heap
  cap, 768 MiB zram and low-memory protections. Confirming the property
  values does not measure individual GC decisions or total allocated RAM.

## Cold runs

Each route has six Settings swipes and three taps to open apps. The gap
column counts swipes with a visible interval above 25 ms between changing
previews in guest time, excluding missing captures. At 60 Hz, 25 ms is
one and a half refresh intervals. It is a diagnostic threshold. A clean
swipe by this measure can still have jitter and initial input latency.

| Run | Home s | Focus observed s | Swipes with gaps | Worst gap ms | Long flips / intervals | Later background kills | Combined result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 673 A | 25.131 | 26.035 | 4 | 46.03 | 6 / 187 | 2 | Pass |
| 673 B | 26.660 | 27.592 | 3 | 32.90 | 3 / 186 | 3 | Pass |
| 675 A | 24.662 | 24.730 | 1 | 34.51 | 4 / 185 | 2 | Pass |
| 675 B | 26.442 | 27.552 | 2 | 36.66 | 3 / 188 | 1 | Incomplete ExtServices start evidence |
| 675 C | 25.428 | 26.066 | 4 | 36.44 | 7 / 184 | 4 | Incomplete SurfaceFlinger property evidence |
| 676 A | — | — | — | — | — | — | Failed before enforcing boot check |
| 676 B | 26.418 | 27.549 | 1 | 36.01 | 1 / 187 | 2 | Pass |
| 676 C | 27.426 | 27.573 | 3 | 36.32 | 3 / 185 | 5 | Incomplete AppSearch ART evidence |
| 677 A | 27.319 | 27.542 | 2 | 34.40 | 4 / 186 | 1 | Pass |
| 677 B | 27.893 | 29.117 | 1 | 30.52 | 1 / 188 | 2 | Pass |
| 677 C | 26.704 | 27.615 | 0 | 19.25 | 0 / 190 | 0 | Pass |

The drawer appeared at 28.512, 29.213 and 28.059 s in 677 A, B and C.
All three passed the combined history checks, including enforcing boot,
Home, focus, drawer, navigation and graphics. They had zero lost navigation
previews and zero black frames in the checked windows. A and B reclaimed
cached processes at the low watermark. A reclaimed Provision. B reclaimed
KeyChain and Photo Picker. The records retained in C showed no kills.
One clean run does not rule out future memory pressure.

## Response before encoding

Times below are milliseconds from synthetic contact to a changed preview
near the icon and to the first matching app layout, respectively. The
384 × 512 samples include host polling delay. A matching layout alone
does not establish readiness for the next input. The videos do not supply
the timing data.

| Run | Settings feedback / layout | Files feedback / layout | Clock feedback / layout |
| --- | ---: | ---: | ---: |
| 673 B | 75.38 / 1272.7 | 30.24 / 961.2 | 42.39 / 809.0 |
| 677 A | 63.70 / 1160.0 | 33.30 / 1081.2 | 41.73 / 841.1 |
| 677 B | 75.51 / 1146.0 | 44.96 / 1225.8 | 41.60 / 909.0 |
| 677 C | 72.55 / 1289.5 | 31.70 / 1165.3 | 35.75 / 949.8 |

Across the 18 swipes in 677, the median delay to first movement was
67.05 ms (57.5–91.2 ms). The median rate once moving was 59.63 visible
changes/s. The two 673 runs measured 66.45 ms and 57.93 changes/s.
The Home icon median was 38.68 ms in 677 and 39.55 ms in 673. Files and
Clock both took longer to show their layouts in 677 C than in 673 B.
Files briefly changed appearance in each run and settled again, consistent
with the [previously observed charging effect](h4-motion641.md).

Of 564 intervals in 677, five flips exceeded 25 ms. Four already had
long requested intervals, one was long only at the flip. In 673 all nine
long flips in 373 intervals also had long requests. Changing the
SurfaceFlinger phase in 675 reduced the typical remaining time from
submission to target to about 6 ms and still had 14 long flips in 557
intervals. 676 B and C had four in 372 intervals but slower Home icon
feedback. These samples are small. Keep 677 as a candidate for repeat
tests. Further work should time input delivery and app startup separately
from scrolling, including the time before the first visible change.

## Failure evidence

In 676 A the observer stopped before sending input. Replaying the retained
RAM found one kernel preinit anchor and the checkpoints `image-check`,
`temporary-storage` and `restore-templates`. The next `image-mounts`
checkpoint was absent. The VM runs template restoration and read-only
image verification concurrently here. The evidence cannot identify which
operation delayed the boot. There is no evidence the app phase was active.
The timeout now prints only recognized checkpoints in a bounded window
following a unique kernel anchor. The saved 676 A failure reproduced this
sequence. Neither the checkpoint list nor a successful video capture
replaces the combined audit.

The observer retains early ExtServices ActivityManager messages before
rotation and checks the server identity, binary start and bind, matching
start message and cleanup records. The pressure summary rejects conflicting
writers, sequence counts and levels. Incomplete log messages carry no
inferred memory figures. Previous incomplete runs remain incomplete.

## Reproduce with private VM inputs

Use the [673 build](h4-workspace671.md) and fresh output paths. Transfer
the small delta files to the Pi for the derive commands. Keep the short
contacts, three scroll pairs, CPU policy and early ART checks from 673.

```sh
set -eu
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-shift --phase "$VENDOR673" vendor675.img
python3 -IB "$tool" install-shift --lead "$VENDOR673" vendor676.img
python3 -IB "$tool" install-heap "$VENDOR673" vendor677.img
python3 -IB "$tool" pack --phase "$VENDOR673" vendor675.img phase.blk
python3 -IB "$tool" pack --lead "$VENDOR673" vendor676.img lead.blk
python3 -IB "$tool" pack --heap "$VENDOR673" vendor677.img heap.blk
for name in phase lead heap
do
    python3 -IB "$tool" derive "--$name" "$VM673/disk1.qcow2" "$VM673/guest.gz" "$name.blk" "trial-$name"
done
python3 -IB "$BOOT/replay-h4-spacing.py" trace677?-logs.zip
python3 -IB "$BOOT/compare-h4-taps.py" --screens --phases trace677c-logs.zip trace677c-frames.zip
bash "$BOOT/test-h4-host.sh"
```

The spacing replay joins each DRM submit to one composer presentation and
checks the six direct swipe windows before reporting. It works from the
retained logs without booting Android. It cannot reconstruct an absent
boot or revalidate services from those logs. The host suite passed 604
tests in 36 groups.

The 677 C video uses the real-time renderer with one tick of possible
buffering to map guest updates onto 60 Hz video. All 600 navigation previews
fit without collisions. The side-by-side video aligns 673 B and 677 C on
synthetic contact. The captures and failed guest RAM stay private.
