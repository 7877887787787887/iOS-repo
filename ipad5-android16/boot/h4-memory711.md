# J72t VM startup evidence and Android memory test

## Images and instrumentation

[709](h4-pair709.md) remains the reference for the exact images from
[device package 708](h4-scroll708.md). The new controls ran on the same
Pi 5 ARM64 KVM guest with two CPUs, 2 GiB of RAM, the 1536 by 2048
virtual panel, normal window scales, a fresh snapshot and scripted input.
Neither control is an iPad install image. Both keep the system image and
HWC3 service from 708. The physical iPad was unavailable.

- **710** changes vendor blocks 21 and 10750. The only file change is an
  init hook asking Android to retain 8 MiB each of main, system and event
  logs. It also reports the sizes. The audit checks these reports.
- **711** changes two additional vendor blocks, 18 and 10609. These
  contain the metadata and contents of build.prop. ART targets 75 percent
  heap utilization and between 512 KiB and 4 MiB of free heap. No
  process limits, display scheduling, zram or low-memory killer settings
  changed. The combined audit requires all three effective properties.

After adding the VM manifest, the two stages were read back from the
virtual disk and checked against the pinned system and vendor hashes.
A separate build from the archived 708 vendor image reproduced both
vendor images and the 711 changed blocks. The source image retained its
original hash.

| Trial | SHA-256 of vendor.img |
| --- | --- |
| 710 | `6af9f4d5d82e27de49c9466a425a18ff3a35e7fed38b11f32c1fbf95820db105` |
| 711 | `27eed93601038ef97fcba7c7cdcf120d05c9e2214a909a112777c34e8efeb7bf` |

## Cold launches and checks

Times in seconds start at VM launch. Home means the first matching
launcher preview after a scripted unlock. Focus is checked separately.
Drawer is the first matching grid after a swipe. Both passing runs also
finished the 13 navigation steps and a separate Files and Clock reopen
test after the 30 second mark.

| Trial | Enforcing boot | Home | Launcher focus | Drawer | Background kills | Combined check |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 710 A | 19.88 | 26.69 | 27.54 | 27.85 | 6 | Missing final SurfaceFlinger service state |
| 710 B | 19.92 | 25.12 | 26.04 | 26.31 | 3 | Final focus unconfirmed |
| 711 A | 19.92 | 26.45 | 27.54 | 27.64 | 3 | Split package record, see below |
| 711 B | 19.98 | 26.65 | 27.53 | 27.89 | 2 | Passed |
| 711 C | 19.94 | 28.18 | 29.11 | 29.46 | 3 | Passed |

710 B also had 19 duplicated composer slots in the saved pages. Keep
both control results incomplete. Count each identical kill record once.
Both 710 runs and 711 A lost the Files process. On B and C the original
Files process was reused within each boot. The Android START to Displayed
durations were 567 ms and 583 ms. These exclude time before START and
use a different endpoint from checking the layout. Memory pressure
remains and the heap change has no established latency benefit.

711 B and C each verified SELinux enforcing, SystemUI, launcher focus,
all 18 APEX APK precompilation records, sensor registration and three
graphics services in the same boot. The SurfaceFlinger, allocator and
composer PIDs were 708, 675, 683 on B and 707, 669, 682 on C. All six
DRM error categories were zero in the retained log. These are VM checks.
The virtual display cannot verify the iPad panel, touchscreen, PowerVR,
NVMe handoff or physical boot time. Keep 711 experimental.

## Where the delay is visible

App columns are Settings, Files and Clock in order. The first reaction
is a change near the recorded tap. A matching layout is the first
preview with the expected screen. It can precede full interactivity.
All values are milliseconds and include preview sampling delay.

| Run | Icon feedback | First matching layout | Estimated drag delay | Long flips | Worst swipe gap |
| --- | --- | --- | ---: | ---: | ---: |
| 711 B | 76 / 54 / 29 | 1276 / 1213 / 811 | 51.92 | 5 of 183 | 33.94 |
| 711 C | 64 / 38 / 35 | 1217 / incomplete / 948 | 46.42 | 3 of 185 | 33.19 |

Settings kept its central content unchanged for 478 ms on B. C first
matched Files at 1251 ms, but a missing preview during launch prevents
a complete measurement. B lost one sample after scrolling on the way
back to Home. C also lost a sample on the separate Clock reopen test.
No first icon response or swipe window had a missing sample.

First list movement took 54 to 71 ms. Four of twelve swipes had a gap
over 25 ms. None of the inspected submissions missed their target.
Tile reuse covered 188 of 189 direct swipe frames on B and 191 of 191
on C. Neither uninterrupted 60 Hz presentation nor immediate app opening
has been established.

In B the delay in Settings began about 619 ms after the tap. There were
23 recorded updates during that 478 ms interval, with identical central
content even while layer layouts changed. Files held its center for 252 ms
and Clock for 233 ms. The next latency investigation should trace when
Settings has its first usable content ready. The submission and flip for
the first icon response were only 8.15 ms apart. All eight long swipe
flip intervals across B and C coincided with long request intervals.
This evidence does not isolate the root cause.

## Video checks

The videos are real-time 768 by 1200 H.264 exports of scaled 384 by 512
previews with labels. The boot clip includes a waiting caption until
the first preview. It has 1,800 frames at 60 Hz. Four decoded frames
from the lock screen through Settings matched the source with mean
absolute channel errors below 3.1 on the 0 to 255 scale.

Each navigation clip has 900 frames with the original timing, no
interpolation and no extra buffering. The first uses measurements and
a contact marker. The second uses gesture labels and a touch trail
because the Files launch capture is incomplete. In the first 15 seconds,
27 incoming samples in B and 26 in C shared an export tick with the
preceding sample. The videos cannot show every submitted frame.

The decoded navigation checks tracked list movement in the middle
100 to 380 ms of each of six swipes per video. All 900 timestamps in
each clip matched the 60 Hz schedule within one microsecond. List
positions matched source pixels to within one preview pixel. B had
three stationary intervals and three jumps above 1.5 times the expected
movement in 96 intervals. C had none of either in 96 intervals.
This sample excludes the beginning and end of each gesture.

| Local file | SHA-256 |
| --- | --- |
| `J72t-Android16-711B-first-30-seconds.mp4` | `80f32d2935d1d6ef8af4d93b08868df1f7597b3221c59d7cacbaad519757eff8` |
| `J72t-Android16-711B-navigation-60fps.mp4` | `39feaa06f9bddf94f5a4f5431dff1f2136905000dba98d5557c38cec0840b8fd` |
| `J72t-Android16-711C-navigation-60fps.mp4` | `dccf1e6a90d1994bd7ddd64d3d0423610d60e97a8425d5ddc65ee061f2fef9f1` |
| `trace711b-logs.zip` | `b2df89d6913f9fa15ae34bae90126c56495b1336e1c88bbfd2863395c9a62631` |
| `trace711c-logs.zip` | `d9a325d4d831f829a16550a72cdcec0df0646114d27c89f8336c81dd58fa3056` |

## What happened to the missing package record

In 711 A the first 30 bytes of a DeviceLockController verification record
were at the end of a 16 KiB guest page. The remaining 378 bytes were
at the beginning of a different page. A system_server garbage collection
message followed the OEM lock lookup, before both network startup
messages. The reader only recognized that message before the lookup.

The reader now checks for exactly this additional position. It still
requires one unambiguous continuation, the original ODEX verdict and
skip, all three startup messages, ordered sequences, the same process,
the full result and the original 200 ms bound. Tests reject the wrong
PID or thread, out-of-order sequences, truncation, a second intervening
message, a damaged anchor and duplicate tails.

The corrected reader recovered sequence 4121 in the stopped 711 A guest.
All 18 APEX APK pairs and sensor registration passed on recheck. An
independent graphics check on that same guest confirmed SurfaceFlinger
PID 705, allocator 677 and composer 689. The original combined run
remains recorded as incomplete.

## Reproduction

Use private copies in Linux and the ARM64 KVM launcher from the 709
workspace. The original path of a QCOW2 backing file is part of its hash.
Only the per-run snapshots may be written by the guest. Keep all VM
files off the boot volume.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" history --pair-history --image "$VENDOR708" control.img
python3 -IB "$tool" pack --pair-history "$VENDOR708" control.img control.blk
python3 -IB "$tool" derive --pair-history "$VM709/disk1.qcow2" "$VM709/guest.gz" control.blk "$VM710"
python3 -IB "$tool" install-heap --pair-reserve control.img reserve.img
python3 -IB "$tool" pack --pair-reserve control.img reserve.img reserve.blk
python3 -IB "$tool" derive --pair-reserve "$VM710/disk1.qcow2" "$VM710/guest.gz" reserve.blk "$VM711"
```

Use the [standard timed rapid tour](h4-pair709.md#reproduction) with
startup observation and Files and Clock reopen capture. Keep the
original run log, live history, exit checks and frame index together.

```sh
bash "$BOOT/test-h4-host.sh"
python3 -IB "$BOOT/audit-h4-app-pressure.py" trace711b-logs.zip
python3 -IB "$BOOT/render-h4-tour.py" trace711b full.mp4 --keyguard --contact-only
ffmpeg -nostdin -n -i full.mp4 -map 0:v:0 -map_chapters -1 -an -frames:v 1800 -c:v libx264 -preset veryfast -threads 3 -crf 12 -pix_fmt yuv420p -movflags +faststart first30.mp4
```

To check the two navigation videos, extract the archived frames into
the corresponding directories for rendering. Keep the ZIPs for the
source comparison. The local host suite passed 680 tests in 38 groups
and the native fixtures.

```sh
python3 -IB "$BOOT/compare-h4-taps.py" --holds --phases trace711b-logs.zip trace711b-frames.zip
python3 -IB "$BOOT/compare-h4-taps.py" --screens --phases trace711c-logs.zip trace711c-frames.zip
python3 -IB "$BOOT/render-h4-tour.py" trace711b/tour b.mp4 --guided --contact-only --motion-log trace711b-logs.zip
python3 -IB "$BOOT/render-h4-tour.py" trace711c/tour c.mp4 --guided
for s in b c
do
    ffmpeg -nostdin -n -i "$s.mp4" -map 0:v:0 -map_chapters -1 -an -frames:v 900 -c:v libx264 -preset veryfast -threads 3 -crf 12 -pix_fmt yuv420p -movflags +faststart "$s-15s.mp4"
    python3 -IB "$BOOT/audit-h4-travel.py" "trace711$s-logs.zip" "trace711$s-frames.zip" --video "$s-15s.mp4" --original
done
```
