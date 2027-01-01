# J72t ARM64 VM cold boot and first scroll, trial 625

The first downward swipe reached 59.63 to 59.73 visible changes per
second on three cold boots. We kept the [624 cached composer](h4-composer624.md),
system image, ramdisk, virtual devices, two vCPUs and 2 GiB of guest RAM
unchanged. The host now runs the package and service memory scans after
the tour. These tests used a Raspberry Pi 5 with KVM. The results apply
to the software-rendered VM only.

## Why the first swipe was slow

The earlier harness launched two optional RAM scans 25 seconds into
each run. Host file timestamps showed their last results around 30 s.
The first swipe started around 29 s. In a diagnostic guest, waiting
15.2 extra seconds before the first swipe raised its rate from 31.73
to 57.78. This suggested elapsed time or competing work mattered even
when Settings had never scrolled before.

We then removed that wait, kept the original gestures, and moved both
scans after guest exit. The time from the previous flip to the next
validation on the first downward swipe fell from a median of 18.14 ms
to 1.43–1.47 ms. The longest observed gap dropped from 71.29 ms to
18.56–19.13 ms. This is evidence of interference from the host test
workload. It does not identify the precise mix of CPU scheduling and
memory bandwidth costs.

## Measurements

All times are seconds from QEMU launch. Boot confirmation is the time
by which the observer found Android's boot-complete action and enforcing
SELinux. The recorder checks rendered Home, launcher focus, the app
drawer and Settings in that order. It confirms the same SystemUI
process and launcher focus after the final input. The first two rows
predate the separate boot confirmation timestamp.

| Run | Home visible | Boot confirmed by | Launcher focus | App drawer | Settings |
| --- | ---: | ---: | ---: | ---: | ---: |
| 624 repeat with live checks | 18.910 | Before focus | 19.988 | 22.750 | 27.254 |
| quiet625 | 19.018 | Before focus | 20.055 | 22.989 | 26.995 |
| second625 | 19.146 | 19.423 | 20.179 | 22.937 | 26.769 |
| third625 | 19.576 | 19.851 | 20.598 | 23.283 | 27.176 |

| Run | Down 1 | Up 1 | Down 2 | Up 2 | Down 3 | Up 3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 624 repeat | 31.73 | 52.68 | 59.77 | 59.75 | 59.64 | 57.53 |
| quiet625 | 59.67 | 57.63 | 59.62 | 57.65 | 58.25 | 59.54 |
| second625 | 59.73 | 55.74 | 59.72 | 59.58 | 59.57 | 55.71 |
| third625 | 59.63 | 51.93 | 59.59 | 57.84 | 59.79 | 59.60 |

Rates count visible changes in the central preview during motion, using
the guest display clock. All 1,608 navigation previews were captured in
the three standard 625 runs with no missing sequences or black previews.
All 576 DRM submissions during the 18 motion intervals matched direct
three-layer compositions. The upward swipes still had occasional gaps
of about 33 ms. The worst upward swipe measured 51.93 changes per second.
The side-by-side recording aligns 624 repeat and second625 by the start
of each gesture. Each half uses a 60 FPS video clock with real elapsed
motion and no interpolated frames.

## Validation

The new post-run checker passed on second625 and third625. It requires
a focused Home in strictly less than 30 seconds, checks every capture
timestamp against the guest DRM history, rejects extra waits and lower
input sampling rates, and checks the display and navigation evidence.
It reports the measured FPS even if a swipe falls short of 60.

Both guests passed all 18 APEX package checks, the sensor service startup
order, ExtServices, Permission Controller, app YUV CPU readback, simulated
PowerVR buffer registration and six bind and rollback tests. All six
tracked DRM error counters were zero. The three standard runs retained
two, four and three background process kills respectively. There were
no protected kills in the retained logs. Longer sessions and actual
PowerVR scanout, iPad touch and the physical boot path remain unverified.

Initial checks on the diagnostic and two standard guests lost individual
records at 16 KiB page boundaries. The log reader now checks adjacent
records and sequence numbers, identities, observed byte fragments and
timestamps before joining them. Rechecks used the original stopped RAM.
The host suite passed 489 tests across 34 suites, including missing,
ambiguous and mismatched fragment cases.

## Repeat the test

Use the disposable trial 624 cached ARM64 guest and timed VKMS module.
Keep the host scans out of the timed input path. Use a fresh capture
directory. Run the first command with the existing VM launch timestamp
from the private staged working directory as its observer. Run the
second after QEMU exits, before releasing the guest RAM.

```sh
export J72T_VM_PANEL_TIMING=1 J72T_VM_REPEAT_SCROLL=1
unset J72T_VM_PREFETCH
python3 -IB "$BOOT/record-h4-boot-tour.py" "$origin" "$CAPTURE"
# After QEMU exits
python3 -IB "$BOOT/verify-h4-cold-tour.py" "$WORK/ram" "$CAPTURE" >cold.json 2>checks.log
python3 -IB "$BOOT/render-h4-swipes.py" "$CAPTURE/tour" swipes.mp4
python3 -IB "$BOOT/render-h4-tour.py" "$CAPTURE" boot.mp4 --boot
```

The verification command uses the sibling scripts in the boot directory.
When the optional native scanner is enabled, keep its built module beside
the reader. The private VM-625 output directory holds raw frame archives,
logs, composer matches, the two post-run reports and the videos. The
diagnostic pause was never added to the standard route.
