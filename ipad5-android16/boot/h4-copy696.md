# J72t Android 16 VM input response, test 696

## Result

Keep this release-fence change experimental. In the passing run the
Settings icon changed in 77 ms, but the central image then held still
for 580 ms during launch. The first matching Settings layout took
1.02 s from the tap. Six of 185 display intervals during scrolling
exceeded 25 ms. Each of those six had a long requested interval and
none missed the submission deadline. The driver change alone has
not resolved the waits.

The Pi 5 hosted ARM64 KVM with two virtual CPUs, 2 GiB guest RAM,
a virtual 1536 by 2048 panel at 60 Hz and injected gestures. All
times refer to the VM. The physical iPad, its boot configuration
and [diagnostic 694](h4-blend694.md) remain unchanged.

## Rapid cold boots

All four 696 recordings passed the separate gesture and layout
checks. Only F passed the combined startup and navigation check.
A, B and D count toward the gesture measurements, including failures
to meet the frame budget. Keep their startup results incomplete.

| Run | Home visible, s | Focus observed, s | Drawer visible, s | Swipes with gaps above 25 ms | Longest content gap, ms | Median drag estimate, ms | Combined check |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [695 B](h4-rapid695.md) | 26.74 | 27.60 | 28.02 | 5 of 6 | 49.32 | 50.88 | Passed |
| 696 A | 26.99 | 27.50 | 28.30 | 2 of 6 | 33.12 | 48.98 | Missing one Files display record |
| 696 B | 26.65 | 27.58 | 27.92 | 2 of 6 | 32.60 | 51.16 | Missing final launcher focus |
| 696 D | 26.48 | 27.54 | 27.79 | 3 of 6 | 33.24 | 53.92 | Incomplete ART first-boot record |
| 696 F | 26.50 | 27.52 | 27.68 | 3 of 6 | 33.81 | 52.29 | Passed |

F confirmed boot completion with SELinux enforcing by 19.72 s,
SystemUI startup, all 18 APEX preopt pairs, launcher focus at exit,
zero retained DRM error counts in six categories and no observed
later low-memory kills. The recorder captured 516 previews on the
main route and 165 on the reopen route without a skipped preview.
The 13 main inputs span 13.47 s. Files reopened in 922 ms. The Clock
toolbar reappeared in 351 ms.

| App | F icon feedback, ms | F longest unchanged center after feedback, ms | F first layout, ms | Median first layout on A/B/D/F, ms |
| --- | ---: | ---: | ---: | ---: |
| Settings | 77.47 | 579.98 | 1021.5 | 1195.1 |
| Files | 45.08 | 231.27 | 1124.2 | 1072.4 |
| Clock | 41.62 | 423.91 | 811.6 | 786.1 |

Icon and layout timing start at injected contact. The content check
uses a 384 by 384 crop of the raw 384 by 512 previews, rows 48 through
431 inclusive. A change of even one byte ends the hold. It rejects
missing previews. A hold can include a static splash or waiting for
the app. It does not establish that the main thread was blocked.
Layout recognition cannot determine when every control accepts taps.

Across the 24 rapid swipes the median first motion was 66.53 ms and
the median of per-swipe tracking estimates was 52.93 ms. The median
content update rate was 59.65 changes/s. Ten swipes had a gap over
25 ms and 18 of 740 flip intervals were long. No submission missed
its target in these swipe windows. This small series and the single
695 B comparison do not establish a repeatable input latency gain.
The estimates include input recognition and preview sampling and
exclude physical scanout.

## Driver and timing evidence

H4 copies the input layers to its own target. On a pair of consecutive
successful copies it may return the prior present fence for the prior
input buffers when the fence has already signalled. The current display
fence still governs scanout. Fallback composition, an unsignalled or
invalid fence, failed present, power change or deinitialization prevent
reuse across that boundary. The builder keeps the same system image
and 4 ms phase settings as 695. Two ARM64 builds matched. The pinned
vendor delta changes 69 blocks.

The VM records the choice under `H4COPY01`. The audit joins the order,
present times, route, fence status and release counts to each commit.
It confirmed the earlier release on all 764 swipe frames and all
2,292 input layer releases in A/B/D/F. That verifies selection of the
new path, without proving that the app can produce the next frame
earlier.

The B focus event straddled a 16 KiB page. A separate stopped-guest
recheck succeeded by requiring a unique server grant and the adjacent
Taskbar draw with matching sequence and timing. It did not rerun the
whole combined check.

The optional FrameTimeline diagnostic changes the delays between
swipes. It is excluded from the rapid samples. On C and E, sampling
0.85 or 1.4 s after first contact missed late previews. The current
test waits 1.7 s before its first scan, 0.85 s before each subsequent
scan and leaves at least 0.5 s before the next input. G captured
every preview but lacked a Clock restore log and display target rows
at sequences 738, 868 and 934. The first two swipes could be matched
independently. Four long intervals there had Settings posts about
0.59 to 8.03 ms after the estimated nominal wake. No wake for a
missed target is observed directly. These partial results leave
the reason for late application frames open.

## Reproduction

Start with the private [695](h4-rapid695.md) inputs and the toolchain
used by the H4 composer builder. Use a new output directory for
each build and the private KVM test harness for each cold capture.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$FIXED_PAIR" "$ALLOCATOR_BUILD" release --copy-release
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-direct --copy-release "$VENDOR695" release/composer release.img
python3 -IB "$tool" pack --copy-release "$VENDOR695" release.img copy-release.blk
python3 -IB "$tool" derive --copy-release "$VM695/disk1.qcow2" "$VM695/guest.gz" copy-release.blk trial696
export J72T_VM_RAPID=1 J72T_VM_QUICK_CONTACTS=1 J72T_VM_REPEAT_SCROLL=1
export J72T_VM_EARLY_ART=1 J72T_VM_PANEL_TIMING=1 J72T_VM_REOPEN=1
# For a separate diagnostic, unset J72T_VM_RAPID and set J72T_VM_SHORT_TRACE=1.
# After the corresponding cold capture
python3 -IB "$BOOT/replay-h4-spacing.py" trace696f-logs.zip
python3 -IB "$BOOT/audit-h4-drag.py" trace696f-logs.zip trace696f-frames.zip
python3 -IB "$BOOT/compare-h4-taps.py" --holds --phases trace696f-logs.zip trace696f-frames.zip
python3 -IB "$BOOT/render-h4-tour.py" trace696f/tour full.mp4 --guided --paced --contact-only
```

The clip uses the first 900 frames, excluding the later charging
observation. The guide marks actual contacts. The export buffers by
up to one extra refresh to resolve collisions and preserves long
intervals. There are no generated in-between frames or speed changes.
Verified H.264, 768 by 1200, 15 seconds at 60 fps, SHA-256
`ef6cb590ac10235c17fcf3359ed5ddfab7bf910970de889f3030e136308b6352`.
The host suite passed 639 tests in 36 groups.
