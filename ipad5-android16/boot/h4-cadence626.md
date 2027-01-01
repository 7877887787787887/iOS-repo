# J72t Android 16 VM timing trials 626

The ARM64 guest reached a focused Home screen in under 21 seconds on
all three cold boots. No configuration kept all six Settings gestures
at 60 visible changes per second. Keep the [625 defaults](h4-cold625.md)
for the timed VM and leave both timing profiles and worker pinning
optional. All results here are for a Raspberry Pi 5 KVM host, two
virtual CPUs, 2 GiB of guest RAM and a 60 Hz virtual display. These
trials used software rendering and synthetic input.

## What changed

Each experiment changed one aspect of the 625 test. The two timing
experiments used the same [cached composer](h4-composer624.md).
Each vendor and ramdisk pair was reproduced and checked against
the hashes in [h4-vm-pacing.py](h4-vm-pacing.py).

* **sf4a** used the shift profile. The SurfaceFlinger phase offset
  was 4 ms, 3 ms later than the default.
* **leada** used the lead profile. The app phase offset was −2 ms,
  3 ms earlier than the default.
* **pina** kept the cached guest image unchanged. We put the observer
  on host CPU 0, limited QEMU to CPUs 1–3 and assigned the two KVM
  workers to CPUs 2 and 3. The running threads confirmed both masks.
  This affected just the test processes.

We verified the explicit settings and both graphics service states
in the retained Android property trees. These checks cannot prove how
the scheduler handled each frame. The shift run used a separate
property check. The lead run also passed the combined profile check.

## Cold starts and visible motion

Times are seconds from VM launch. Confirmation is the time by which
the observer saw boot completion and enforcing SELinux. First change
is the mean time from the first simulated contact to a visible change
across the six Settings gestures. It excludes physical touch and panel
latency.

| Run | Home visible | Confirmed by | Launcher focused | Drawer visible | First change |
| --- | ---: | ---: | ---: | ---: | ---: |
| sf4a | 19.297 | 19.564 | 20.312 | 23.240 | 66.1 ms |
| leada | 19.734 | 20.002 | 20.784 | 23.509 | 66.5 ms |
| pina | 18.906 | 19.176 | 19.939 | 22.464 | 59.8 ms |

Rates below count distinct preview changes per second during motion
using guest timestamps. Short sampling windows can give values slightly
over 60 on a 60 Hz display. Longest gap measures visible changes.

| Run | Down 1 | Up 1 | Down 2 | Up 2 | Down 3 | Up 3 | Longest gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sf4a | 59.69 | 55.57 | 59.99 | 59.72 | 57.92 | 59.66 | 33.99 ms |
| leada | 59.79 | 58.04 | 60.03 | 59.95 | 56.50 | 60.22 | 33.06 ms |
| pina | 59.98 | 54.07 | 59.68 | 59.65 | 56.24 | 59.59 | 36.91 ms |

## Where the gaps appeared

The [composer audit](audit-h4-composer.py) pairs a guest hardware
composer request with a DRM commit and its flip completion. It flags
intervals over 25 ms, one and a half refresh periods. We replayed the
same check on the archived 625 captures.

| Run | Intervals | Long requests | Long flips | Long flips only | Unchanged commits |
| --- | ---: | ---: | ---: | ---: | ---: |
| quiet625 | 188 | 3 | 3 | 0 | 0 |
| second625 | 186 | 4 | 4 | 0 | 0 |
| third625 | 184 | 5 | 5 | 0 | 0 |
| sf4a | 185 | 2 | 2 | 0 | 1 |
| leada | 187 | 3 | 3 | 0 | 0 |
| pina | 187 | 5 | 5 | 0 | 0 |

Across 1,117 intervals, every long flip coincided with an already
long gap in requested presentation times. One commit during sf4a
repeated the same preview pixels. The next useful measurement is
when the app finishes each frame relative to SurfaceFlinger picking
it up. The results do not isolate a single cause. One trial of each
change gives too little evidence to switch defaults.

## Validation and limits

All three runs passed the 18 APEX package checks, the app buffer and
YUV tests, the simulated PowerVR import checks and the six bind and
rollback cases. All six tracked DRM error counts were zero. The
recorder captured 544, 549 and 536 navigation previews respectively.
One preview was skipped outside the measured motion windows in leada.
No swipe had a missing capture or black preview. Logs retained one,
two and three background process kills respectively. No protected
kill was seen. Longer sessions, the iPad display, hardware GPU access,
physical input and the actual iPad boot time still need testing.

One package result crossed a log page boundary between a compiler
timing entry and a daemon exit. The log reader now verifies the
neighboring sequence, timestamps, identities, record lengths and
exact successful exit before accepting this order. The recheck used
the original stopped guest. The host suite passed 492 tests across
34 suites.

## Reproduction

Follow [trial 625](h4-cold625.md#repeat-the-test) for the fresh private
guest, observer and stopped-memory checks. To use a timing profile,
build the matched pair from the original vendor and timed ramdisk,
then stage the generated pair together. Run the last command only
after QEMU exits. Use a new output directory for each build.

```sh
profile=lead  # or shift
python3 -IB "$BOOT/h4-vm-pacing.py" build "$profile" "$VENDOR" "$TIMED" "$NEW" --composer "$CACHED"
# Stage and run the timed VM with this pair following the 625 procedure.
python3 -IB "$BOOT/verify-h4-cold-tour.py" "$WORK/ram" "$CAPTURE" --profile "$profile" >cold.json 2>checks.log
```

For the affinity run, use the unchanged cached image and omit
`--profile`. On the four-core host, launch QEMU through
`taskset -c 1-3 python3 -IB "$BOOT/pin-h4-kvm.py" qemu-system-aarch64`
with the staged arguments. Prefix the recorder with `taskset -c 0`.
Keep all heavy memory scans after the timed run.

Private VM-626 archives retain the logs and timestamped frames. The
three pina videos show the six swipes, the navigation tour and the
full cold start with navigation. A 60 FPS video clock holds the last
available preview until the next one arrives. The swipe cut removes
idle time between gestures. All gestures play at recorded speed.
