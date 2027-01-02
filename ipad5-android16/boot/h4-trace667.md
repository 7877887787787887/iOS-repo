# Android 16 launcher timing on the J72t VM

VM 667 isolates the interval from a synthetic tap to the first changed
frame under the icon. It uses two Raspberry Pi 5 KVM vCPUs, 2 GiB of guest
RAM, software Canvas and the 1536 by 2048 virtual display at 60 Hz.
[VM 665](h4-home666.md) supplies the unchanged vendor image and row
composer. The timing launcher stays out of device archive 666.

The median of 12 complete tap measurements was 58.47 ms from input to
preview. Delivery to the launcher took 2.31 ms and pre-draw to buffer
post took 32.35 ms at the median. These are separate measurements.
The host test run passed 591 tests across 36 suites in WSL.

## Where the time goes

A press on an enabled, clickable icon or the tablet clock records the
MotionEvent time, the arrival at the press handler and the next pre-draw
callback. The code writes the timestamps only after traversal returns.
There are no touch coordinates in this log. The VM navigation recorder
separately saves its synthetic inputs. A drawer gesture can start over an
icon and produce its own earlier timing record.

The checker finds the first changed patch in the raw, unannotated preview.
It checks every preview up to that point and links the sequence to the
exact DRM commit and direct Home composition. It requires the matching
SurfaceFlinger target, a single launcher buffer for the same UID, PID and
presentation signal, and an ordered press before validation. Missing
history or a second candidate invalidates the measurement.

Only runs with a complete launch trace for all three taps at the final
sampling setting appear below. None missed a preview before feedback.
Runs E and F missed one later app preview each. The first five intervals below use Android clocks and sum to the guest
time from touch-down to virtual flip, subject to rounding. The last
column uses the host clock from QEMU input submission to preview capture.
These clocks are never subtracted from one another. The preview is taken
before virtual flip and includes host polling delay.

| Run and tap | Delivery ms | Until pre-draw ms | Pre-draw to buffer post ms | Post to validation ms | Validation to flip ms | Total to flip ms | Host preview ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D Settings | 2.07 | 6.06 | 35.64 | 14.57 | 15.49 | 73.83 | 69.58 |
| D Files | 2.67 | 10.89 | 32.40 | 1.24 | 15.57 | 62.77 | 59.95 |
| D Clock | 2.03 | 9.74 | 31.74 | 1.67 | 15.95 | 61.12 | 56.98 |
| E Settings | 2.38 | 4.89 | 37.59 | 12.67 | 15.24 | 72.78 | 71.57 |
| E Files | 2.42 | 6.28 | 32.77 | 0.76 | 15.38 | 57.61 | 50.89 |
| E Clock | 2.35 | 16.20 | 31.96 | 1.57 | 15.29 | 67.36 | 62.21 |
| F Settings | 2.06 | 2.93 | 35.71 | 14.60 | 15.43 | 70.73 | 66.08 |
| F Files | 2.47 | 6.94 | 31.48 | 2.09 | 15.70 | 58.68 | 53.85 |
| F Clock | 2.26 | 8.48 | 32.26 | 1.31 | 15.40 | 59.71 | 53.90 |
| H Settings | 2.44 | 12.38 | 36.15 | 14.18 | 15.57 | 80.72 | 75.83 |
| H Files | 2.21 | 1.92 | 32.30 | 1.19 | 15.61 | 53.24 | 48.84 |
| H Clock | 2.24 | 4.63 | 31.40 | 2.60 | 14.93 | 55.80 | 50.88 |

Pre-draw to post is the largest interval. It includes obtaining the
buffer, drawing, scheduling and queueing. A per-thread buffer trace is
needed before assigning the cost to a specific function. The existing
Settings Canvas probe covers system UID 1000 and an opaque buffer. It
does not measure this launcher. No speedup from timing instrumentation
is claimed. The VM cannot measure physical touch scanning, panel latency
or J72t PowerVR rendering.

## Cold starts

| Run | Home s | Navigation previews | Missed | Longest measured swipe gap ms | Startup audit |
| --- | ---: | ---: | ---: | ---: | --- |
| A | 25.248 | 579 | 12 | 31.30 | Missing ART anchor |
| B | 25.465 | 558 | 61 | 19.69 | Missing SurfaceFlinger property |
| C | 25.710 | 595 | 0 | 19.10 | Duplicate ART rows |
| D | 25.739 | 618 | 0 | 32.80 | DeviceLockController result incomplete |
| E | 25.664 | 626 | 1 | 32.57 | HealthConnectController header split, separate ART replay passed |
| F | 26.501 | 605 | 1 | 19.89 | AppSearch result incomplete |
| G | 26.952 | 595 | 2 | 32.05 | DeviceLockController tag split, separate ART replay passed |
| H | 26.536 | 641 | 0 | 32.80 | Pass |

Across 48 swipes, 9 had gaps over 25 ms. The median was 59.62
visible changes/s. No previews were missing during the measured
swipes. The slowest gap reached 32.80 ms. No tested navigation
preview was black.

The full startup verdict is separate from the press measurement. In A the
1.55 s scan missed the first Settings frame. B read earlier but blocked
the preview loop during subsequent animation. C bounded the native
search to 4 MiB at a time with overlapping keys and let the recorder run
between chunks. It captured every navigation preview, but the Settings
display timestamp was missing. From D onward the background scan starts
at 380 ms. It can affect app opening after the first visible change.
Playback preserves the timing of gestures and stalls.

Starting in B, the early ART check reads intact records at 11.5 s. It only
accepts a complete set corroborated by the second observation. The final
stopped-guest checks still apply. C included exact duplicates of two
split daemon records. The reader now collapses byte-identical copies and
rejects conflicting payloads or levels. E had six bytes of an ART header
on the preceding page. The reader checks the complete registration,
three worker threads, their skip records and matching application paths
on the two pages. An independent replay of E passed sensor registration
and all 18 ART pairs. G split the last package result inside the log
tag. The reader now checks the reassembled tag and APEX path against
the preceding verified ODEX and the following three startup records.
G also passed the standalone replay. Both original combined audits
remain incomplete. The timing check for G lacked the launcher surface.

H passed the combined check. Android reported enforcing boot at 19.86 s,
Home was visible at 26.54 s and input focus was observed at 27.56 s.
All 18 ART pairs, SystemUI, permission controller, ExtServices, sensor
registration, input, direct composition and graphics service checks passed.
No retained DRM errors appeared. There were two later low-memory kills.
Startup capture kept all 163 previews and navigation kept all 641.
The first and last measured swipes in H had gaps of 31.69 and 32.80 ms.
In H the Settings icon changed after 75.83 ms and the first matching
Settings layout appeared after 1.20 s. Files took 48.84 ms and 1.58 s,
and Clock took 50.88 ms and 1.07 s. Finding the layout does not prove
that every control is already responsive. One combined pass is limited
evidence of repeatability.

## Videos and reproduction

The 68.52 s recording of H includes the full cold boot and app tour.
It contains 4,111 encoded frames with no preview collisions during
navigation. The 42.28 s navigation recording of C includes 595 samples
and 2,537 encoded frames. Up to one refresh of buffering preserved the 12
samples that otherwise collided at the same playback tick. The 9 s
recording is D, with 540 encoded frames and the original wait for each
of the three app layouts. All three decode at 60 fps. They preserve real
elapsed time and use no motion interpolation. D had one 32.8 ms gap
during scrolling, outside its three app launch clips.

Repeat builds matched for the launcher, system image, overlay disk and
ramdisk. Rebuilding the uninstrumented feedback launcher produced
identical APK, ODEX and VDEX files to the original 646 reference.
Use the private fixtures and 665 host environment described in
[h4-home666.md](h4-home666.md).

```sh
python3 -IB "$BOOT/h4-launch-trace.py" build "$SYSTEM104" "$AOSP" "$DOCK631" launcher
python3 -IB "$BOOT/h4-launch-trace.py" stage "$SYSTEM651" launcher system.img
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" pack --press-trace "$SYSTEM651" system.img trace.blk
python3 -IB "$tool" derive --press-trace "$DISK665" "$GUEST665" trace.blk trial
bash "$BOOT/test-h4-host.sh"
```

Keep the same stock cold tour, panel timings, quick contacts and repeated
scrolls. Set `J72T_VM_LAUNCH_TIMING=1` and `J72T_VM_EARLY_ART=1`.
After guest exit, run `python3 -IB audit-h4-press.py --collect >press-stamps.log`
in the private staging directory with the matching host scripts and
scanner. Include the result and the full composer history in the
corresponding logs ZIP. The startup ZIPs, timing reports and videos are local to
`outputs/ipad5-android16/VM-667`. Private frames stay on the Pi.

```sh
python3 -IB "$BOOT/audit-h4-press.py" trace667d-frames.zip trace667d-logs.zip
python3 -IB "$BOOT/render-h4-tour.py" trace667h full-boot.mp4 --keyguard --paced
python3 -IB "$BOOT/render-h4-tour.py" trace667c/tour navigation.mp4 --guided --paced
python3 -IB "$BOOT/compare-h4-taps.py" trace667d --responses taps.mp4
```

| Artifact | SHA-256 |
| --- | --- |
| System | `714a03b9dd8cbf7d8b7205058b8d2ace7ead1aca1382995e7e3f26f5c18e6fe4` |
| Delta | `f93f218304a27b0a8bf22a14a8f2e740d69509deec23148dd967bed5060bc47c` |
| Overlay | `0da99e0a592708b2c853ab897cf148c9e7cb68794349dc08c8c854f4af19273a` |
| Guest | `f19d4957d45ba5d8dc9f90d2f05ad8502c288368db98d57e1a0399c724b0bd3c` |
| Full boot MP4 | `69abbc476434c96cc0d8be705893fd6a204e7220ada1f32a608f1b824f6c953d` |
| Navigation MP4 | `1364d5bae687a91efbcb50aa08268f5ca6f82d72a8a7bda34b2e716ef7b4a0bb` |
| Tap MP4 | `c5266d63d25e90879c5d48d814443f805cbd63ab4e13f9e23fced13551c7330b` |
