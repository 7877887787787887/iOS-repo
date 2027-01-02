# Android 16 device image pair in ARM64 KVM, trial 709

## What ran

All three boots used the exact system and vendor images from
[diagnostic package 708](h4-scroll708.md). The VM read back both entire
files after applying 16 vendor blocks over the private 699 overlay. The
ext4 staging and vendor checks passed. The copied blocks skip physical
block 386926, the final logical block of the vendor file.

The Pi 5 ran two virtual CPUs, 2 GiB guest RAM, a 1536 by 2048 virtual
display at 60 Hz and scripted input. The VM kernel, boot harness,
graphics endpoint and input path differ from the physical iPad. The
actual J72t device tree, bootloader, NVMe handoff, PowerVR GPU, touch
controller and panel remain untested here.

## Cold boot and interaction

| Run | Enforcing boot, s | Home visible, s | Launcher focus, s | App drawer, s | Combined startup check |
| --- | ---: | ---: | ---: | ---: | --- |
| A | 19.89 | 26.44 | 27.54 | 27.63 | Expected a VM-only log resize record |
| B | 19.82 | 26.35 | 27.57 | 27.69 | Expected a VM-only animation overlay |
| C | 19.79 | 26.11 | Unconfirmed | 27.35 | Could not establish a unique system server at the second live sample |

Each run showed the drawer on the first attempt and completed all 13
actions and the separate Files and Clock reopen test. The retained DRM
exit scans reported zero errors in the six checked categories. These
observations do not establish a clean startup audit.

| Run | Icon feedback, ms | First app layout, ms | Median first scroll motion, ms | Estimated drag delay, ms | Long flip intervals | Worst swipe gap, ms |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| A | 66 / 43 / 42 | 1147 / 956 / 858 | 59.18 | 42.78 | 3 of 185 | 33.31 |
| B | 67 / 57 / 36 | 1099 / 1133 / 901 | 59.34 | 43.28 | 3 of 186 | 33.28 |
| C | 79 / 52 / 45 | 1111 / 1127 / 860 | 63.36 | 52.39 | 4 of 185 | 33.79 |

App columns list Settings, Files and Clock in that order. Times start
at scripted contact and end at the first matching preview. A matching
layout can precede a fully usable app. Settings held its central pixels
unchanged for 405 to 426 ms during launch. Tile reuse and new release
fences were observed on all 574 direct swipe frames. Seven of 18 swipes
had a gap above 25 ms. All ten long flips also had long request
intervals. None were classified as a late compositor submission.

## Video and actual motion

`J72t-Android16-VM-709B-rapid-60fps.mp4` is the first 15 seconds of
navigation in B, selected for its complete timing and smooth mid-swipe
sample. Its SHA-256 is
`38de20dbd120821ed037027ed97d000f0106f0bc36ebe862652f6527f6aa6fb3`.
It contains 900 H.264 frames at 768 by 1200, including labels around
a scaled 384 by 512 preview. All timestamps matched 60 Hz within one
microsecond. No interpolation or speed change was used.

The unbuffered export schedules the latest available preview at each
tick. In B, 45 previews shared a tick in the first 15 seconds.
The paced export buffers by at most one additional tick. It preserved
the order of all 575 navigation previews across the full recording.
The recorded contact times and on-screen measurements stay unchanged.
This affects the video only.

| Run | Unbuffered repeated / large steps | Paced repeated / large steps |
| --- | --- | --- |
| A | 3 / 2 | Could not fit the one-tick buffer |
| B | 15 / 15 | 0 / 0 |
| C | 1 / 0 | 1 / 0 |

Each count covers 96 intervals from the middle 100 to 380 ms of six
swipes. A large step exceeds 1.5 times the expected distance. Only B
was encoded and decoded here. Its measured list positions agreed with
the source within one preview pixel. The counts exclude the beginning
and end of each gesture. Sustained smoothness remains unverified.

## Startup evidence

The earlier VM profiles include a log buffer resize hook and the
J72tVmMotion overlay. The device pair has neither. Trial 709 now
requires its pinned guest and QCOW2 overlay, rejects resize messages
and checks both Android window settings and their defaults at 1.0.
The stopped B guest contained 15 matching records for each setting.
Older motion profiles still require 0.5. A separate B log inspection
lacked the CPU monitor start and the allocator service identity.
C did not reach the final service checks. Preserve the failed results.
A future run needs earlier collection of rotated Android logs while
keeping the same-boot process identity checks.

## Reproduction

Use the private 699 overlay and the extracted 708 vendor image. The
QCOW2 hash in the log audit binds the original backing path. The VM
guest contains its own manifest. Never use that guest on the iPad.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" pack --device-pair "$VENDOR699" "$VENDOR708" vendor.blk
python3 -IB "$tool" derive --device-pair "$VM699/disk1.qcow2" "$VM699/guest.gz" vendor.blk trial
```

Use the [rapid timed route](h4-travel707.md#reproduction) with reopen
capture and the 709 guest. Retain the log and frame archives together.
Use the extracted frames for rendering. The motion audit also accepts
the compressed frames.

```sh
python3 -IB "$BOOT/render-h4-tour.py" trace709b/tour all.mp4 --guided --paced --contact-only --motion-log trace709b-logs.zip
ffmpeg -n -i all.mp4 -map 0:v:0 -map_chapters -1 -an -frames:v 900 -c:v libx264 -preset veryfast -threads 3 -crf 12 -pix_fmt yuv420p -movflags +faststart clip.mp4
python3 -IB "$BOOT/audit-h4-travel.py" trace709b-logs.zip trace709b-frames.zip --original
python3 -IB "$BOOT/audit-h4-travel.py" trace709b-logs.zip trace709b-frames.zip --video clip.mp4
```

The complete host suite passed 678 tests in 38 groups and the native
fixtures. The Pi passed the 50 history tests with their source fixtures
and five NumPy gesture tests.
