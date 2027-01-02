# J72t Android 16 app response on the ARM64 VM

## Decision

Keep the app image in 701 experimental. The median Settings layout
took 1,142 ms in two 701 runs against 1,089 ms in four [699 runs](h4-scroll699.md).
The earlier median hold of 543 ms grew to 605 ms. Small samples and
different background loads limit the comparison. Neither result
justifies putting the change in a physical iPad build.

These are cold Pi 5 KVM runs with two virtual CPUs, 2 GiB RAM, the same
699 composer, a 1536 by 2048 virtual display at 60 Hz and synthetic touch
events. Each starts with a disposable overlay. All four passed the combined
startup and navigation audit, including enforcing mode and 18 APEX preopt
pairs. A pass confirms navigation. The tap and swipe measurements below
show the remaining delays. Physical touch, panel scanout, PowerVR and
physical boot time remain unverified. No iPad files changed.

| Run | Boot confirmed, s | Home, s | Focus, s | Drawer, s | First list motion, ms | Drag estimate, ms | Swipes over 25 ms | Worst gap, ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 700 A | 19.93 | 26.75 | 27.60 | 28.04 | 67.01 | 53.16 | 4 of 6 | 66.75 |
| 700 B | 19.96 | 27.04 | 27.58 | 28.31 | 66.62 | 51.05 | 4 of 6 | 82.94 |
| 701 A | 19.89 | 26.62 | 27.57 | 27.85 | 68.84 | 53.33 | 2 of 6 | 33.29 |
| 701 B | 19.94 | 27.05 | 27.50 | 28.32 | 67.00 | 51.11 | 3 of 6 | 52.16 |

The host timers below start at the recorded press. Feedback means the
first local icon change. Layout means the first matching screen, including
the toolbar for Clock. A hold is the longest period of unchanged center
content before that screen. These measurements do not establish the time
when every control accepted input.

| Run | App | Feedback, ms | Longest hold, ms | Layout, ms |
| --- | --- | ---: | ---: | ---: |
| 701 A | Settings | 78.89 | 678.65 | 1160.9 |
| 701 B | Settings | 72.70 | 530.47 | 1122.5 |
| 701 A | Files | 31.78 | 283.06 | 1010.4 |
| 701 B | Files | 55.96 | 233.71 | 1084.1 |
| 701 A | Clock | 31.72 | 342.45 | 727.4 |
| 701 B | Clock | 31.84 | 348.92 | 764.4 |

All 381 measured scroll frames on 701 reached submission before their
targets. All eight long display intervals in 369 intervals also had a
long requested interval. One preview was missed during B's later reopen
test. Both main captures had full coverage. Neither retained a later
low-memory kill. Both 700 runs had later background kills. The Settings
window on 700 B missed a preview, so its hold and layout are excluded.

## Trial 700 timing probes

The two builds are siblings. Trial 700 replaces the development Settings
APK and its matching ARM64 code in a private copy. Its 27 method probes
emit literal begin and end labels with no arguments. Both runs recorded
25 matched calls. Suggestions and split-pair initialization were absent.
The audit joins the markers to the Settings process, the system server
and the matching ActivityTaskManager sequence numbers. It rejects
incomplete, misnested or conflicting records.

| Guest log interval | A, ms | B, ms |
| --- | ---: | ---: |
| START to activity onCreate entry | 72.37 | 69.30 |
| Activity onCreate | 227.16 | 242.32 |
| Activity onStart | 239.15 | 194.69 |
| Dashboard onResume | 56.23 | 70.31 |
| Dashboard onResume exit to Displayed | 271.48 | 272.14 |
| START to Displayed | 885.15 | 858.62 |

Intervals omit the gaps between lifecycle methods. Nested methods are
already included in their parents. These timestamps are guest log times.
They must stay separate from host preview timers and include probe overhead.
The final interval still includes multiple stages. Measure the first view
traversal, list binding, drawing and buffer queueing separately before
attributing it to the graphics driver.

## Trial 701 precompilation

Keep the original Settings APK and VDEX. Generate a class-only profile
for 1,283 classes selected from the homepage, dashboard, preference,
fragment, list and related packages. Use Android 16 profman and
dex2oat64 with the original speed filter and class loader context.
Install the resulting odex and a new compressed Settings.art alongside
the untouched VDEX. The two START to Displayed intervals were 878.83
and 753.49 ms. Readback verifies the new files. The trace does not
independently confirm ART mapped Settings.art at runtime.

Both builds reproduced byte for byte. The tool checks the exact parent
and writes inode 13 in an anonymous copy, verifies the complete inner
image hashes and runs filesystem checks before returning a new overlay.
The 700 and 701 overlays each depend on the 699 backing chain.

## Reproduction

Work in a new private Linux directory with BOOT pointing to this source
directory, AOSP to the project checkout, SYSTEM to the 671 release system
image and VM699 to the tested 699 overlay directory.

```sh
bash "$BOOT/build-h4-settings-timing.sh" "$AOSP" "$SYSTEM" probes
python3 -IB "$BOOT/h4-settings-timing.py" "$SYSTEM" "$AOSP" probes/Settings.apk timing.img
python3 -IB "$BOOT/h4-settings-image.py" "$SYSTEM" "$AOSP" image.img
for kind in timing image
do
  python3 -IB "$BOOT/derive-h4-motion-vm.py" pack --settings-$kind "$SYSTEM" "$kind.img" "$kind.blk"
  python3 -IB "$BOOT/derive-h4-motion-vm.py" derive --settings-$kind \
    "$VM699/disk1.qcow2" "$VM699/guest.gz" "$kind.blk" "trial-$kind"
done
bash "$BOOT/test-h4-host.sh"
```

Use the same rapid ARM64 harness as 699. For 700, run
`python3 -IB "$BOOT/audit-h4-settings.py" --collect` in the stopped
VM workspace before releasing guest memory if the capture script does
not already extract these tags. Include apps.json and launch-diagnostic.json
with history.log, timing.log and tour.json in each log archive.

```sh
python3 -IB "$BOOT/audit-h4-settings.py" trace700{a,b}-logs.zip
python3 -IB "$BOOT/replay-h4-spacing.py" --panels trace701{a,b}-logs.zip
python3 -IB "$BOOT/render-h4-tour.py" trace701a/tour full.mp4 \
    --guided --contact-only --paced --motion-log trace701a-logs.zip
```

660 host tests across 38 suites and native fixtures passed. For the
real-time video the static Home frame is already visible at time zero.
Anchor it before assigning refresh ticks. This lets the first two moving
frames occupy ticks 2 and 3 while preserving the measured gap from Home.
The first 15 seconds include 494 source previews, all 13 gestures and
the original waits. The 900 H.264 frames decoded with correct 60 fps
timestamps. The exporter adds no intermediate motion and can buffer
up to one extra refresh tick. SHA-256 of the clip is
`9b0fcc47461598ffe75b2a3934a3e7cb9cd2b2608b02882bc7e1d438386c75cb`.
