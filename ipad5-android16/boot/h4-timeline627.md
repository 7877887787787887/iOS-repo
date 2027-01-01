# J72t Android 16 VM frame timing, trial 627

All four cold boots reached a focused launcher in under 21 seconds.
With the SurfaceFlinger offset at 4 ms, one run delivered 59.66 to
59.91 visible changes per second across all six Settings swipes. The
quiet repeat dipped to 54.01 on the first upward swipe. The timing
change stays optional. The 60 Hz VM has two ARM64 vCPUs, 2 GiB of RAM,
a 1536 × 2048 virtual display and a software renderer on Raspberry Pi 5
KVM. These results cannot establish physical iPad performance.

## Measurements

Times are seconds from QEMU launch. Confirmation is the time by
which Android boot completion and enforcing SELinux were observed.
Response is the mean simulated contact to first preview change on
the six swipes. The final row used the same image as samplec with
the new timing sampler off.

| Run | Profile | Home | Confirmed by | Focus | Drawer | Response |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| samplea | Standard cached | 19.494 | 19.778 | 20.532 | 23.270 | 62.6 ms |
| sampleb | App 3 ms earlier | 19.044 | 19.320 | 20.074 | 22.519 | 72.0 ms |
| samplec | SurfaceFlinger 3 ms later | 19.535 | 19.804 | 20.549 | 23.710 | 66.0 ms |
| sampled | Same, quiet repeat | 18.947 | 19.217 | 19.974 | 22.708 | 72.5 ms |

Rates count visible changes in the central preview using the guest
clock during motion. The longest gap measures time between distinct
previews. Small variations around 60 are normal for these short windows.

| Run | Down 1 | Up 1 | Down 2 | Up 2 | Down 3 | Up 3 | Longest gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| samplea | 59.65 | 48.22 | 59.79 | 55.43 | 59.96 | 53.76 | 43.14 ms |
| sampleb | 58.16 | 52.20 | 59.90 | 59.68 | 59.73 | 57.88 | 50.62 ms |
| samplec | 59.69 | 59.66 | 59.91 | 59.67 | 59.86 | 59.66 | 19.37 ms |
| sampled | 59.74 | 54.01 | 60.01 | 59.94 | 59.75 | 59.76 | 33.70 ms |

Every motion window had complete captures, with 759 distinct content
changes matched to 759 direct three-layer commits. The recorder
missed one preview outside motion in sampleb. Each run passed the
18 APEX package checks, the VM graphics and rollback checks, and
returned to Home with the same SystemUI process. All six monitored
DRM error counts were zero. The retained logs showed one, one,
three and one later background process kills respectively, with no
protected kills observed.

| Run | Display frames in motion | Matched Settings posts | Intervals over 25 ms |
| --- | ---: | ---: | ---: |
| samplea | 185 | 179 | 10 |
| sampleb | 190 | 190 | 5 |
| samplec | 194 | 188 | 0 |
| sampled | 190 | Sampler off | 3 |

The three instrumented runs matched 557 of 569 Settings posts. All
15 long intervals had a matching post. Each arrived after the estimated
wake for the missed target, by 0.129 to 28.639 ms. The observed median
time from wake to latch was 0.118 to 0.271 ms per swipe. Twelve unmatched
posts were left unclassified. The next useful comparison is a trace of
the Settings Canvas draw and buffer submission on upward swipes.

In samplec the predicted interval from display service wake to target
was 12.667 ms, compared with 15.667 ms in samplea and sampleb. This
confirms an actual scheduling change. The two 60 FPS videos are from
samplec. Both preserve real elapsed gesture timing. The short version
removes the idle time between swipes.

## How the timing check works

The Android 16 SurfaceFlinger FrameTimeline stores 64 recent display
frames by default. Settings motion has already rolled out of the
history when the full tour ends. The opt-in sampler takes a copy of
selected timing fields in each existing idle interval. It starts 1.4
seconds after first contact. Each copy must finish at least half a
second before the next input. There is no pause command or extra wait
in the route. Host activity in an idle interval could still change
later performance. Keep this diagnostic separate from normal runs.

The sampler uses the ARM64 layout in the paired AOSP
`frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.h`.
It reads only stable records in single guest pages and never follows
guest pointers. After guest exit the verifier does the following.

1. Confirm the Settings PID using Android's process start and bind
   records from the same system server.
2. Match each measured DRM commit to a validated direct composition.
   Link the requested presentation timestamp to a single display
   frame. Check that its wake and finish times bracket the hardware
   composer work and that its signal agrees with the virtual flip.
3. Match the exact signal time with a presented buffer owned by the
   same Settings process, UID and layer. Record missing posts explicitly.
   Require at least 90% coverage per gesture. Use the next buffer's
   previous latch timestamp to check the current display interval.
4. For requests more than 25 ms apart, estimate when the display
   service would have woken for the first skipped target. Add one
   60 Hz period to the prior target and subtract the observed time
   from predicted wake to target. Compare this estimate to the
   transaction post recorded in SurfaceFlinger. A positive difference
   means the post came later than that estimate.

The Canvas surfaces had no app vsync token, frame start or separate
GPU completion time. The post measures receipt at SurfaceFlinger.
It cannot separate drawing, CPU scheduling and transaction overhead.
The skipped targets have no observed wake, so their inferred timing
does not prove an exact deadline or cause.

## Log integrity and replay

Initial post-run checks stopped on incomplete log records. The
panel readback now requires an adjacent GPU-only result for the exact
same size, format, UID and writer. The pitch probe checks the following
Mesa record and preserves failure codes. For an ART daemon header
split before the sequence is complete, the reader also requires the
preceding system server dexopt record or two complete daemon skip decisions from the corresponding threads. Interleaved ART threads must
form an unbroken chain ending on the original thread's skip message.

One run contained a duplicate of an entire 16 KiB layout page with
256 matching records. The reader counts identical, fully occupied
pages once. A one-byte change, a partial page or an additional
validation within one page still reaches the normal strict layer
checks. These repairs were tested against original retained RAM,
including the two media package records that had interleaved threads.
The guest data was unchanged.

Run [the 625 procedure](h4-cold625.md#repeat-the-test) with the
[626 image pairs](h4-cadence626.md#reproduction). Copy the two new
timeline scripts alongside the other observer scripts. The timed
observer requires the native marker scanner in the same directory.

```sh
export J72T_VM_NATIVE_SCAN=1 J72T_VM_PANEL_TIMING=1 J72T_VM_REPEAT_SCROLL=1
export J72T_VM_FRAME_TIMELINE=1  # unset for the quiet repeat
python3 -IB "$BOOT/record-h4-boot-tour.py" "$origin" "$CAPTURE"
# After QEMU exits, omit --profile for the standard cached image.
python3 -IB "$BOOT/verify-h4-cold-tour.py" "$WORK/ram" "$CAPTURE" --profile shift >cold.json 2>checks.log
python3 -IB "$BOOT/render-h4-swipes.py" "$CAPTURE/tour" swipes.mp4
bash "$BOOT/test-h4-host.sh"
```

The host suite passed 500 tests across 34 suites. Private logs,
timestamped previews and videos stay in the VM-627 output directory.
No VM timing setting was applied to the physical iPad.
