# J72t Android 16 VM response with a smaller ART reserve

## Experiment

Compare four fresh [697](h4-still697.md) runs and four fresh 698 runs.
Both use Pi 5 KVM with two guest CPUs, 2 GiB RAM, the same Android
system and kernel, SELinux enforcing, the same 1536 by 2048 virtual
60 Hz display, the same composer and the same six synthetic scrolls.
All runs include unlocking, first app opens and later Files and Clock
reopens. The only 698 vendor change is one byte in block 10609.
The guest manifest pins the resulting vendor image.

ART uses `dalvik.vm.heapmaxfree` to cap one part of the free space
target after garbage collection. The experiment changes 8m to 4m.
The 512k minimum, 0.75 target utilization, heap caps, both 4 ms
phase offsets, zram and low memory killer stay in place. A lower
target can cause more frequent collections. The change does not
imply 4 MiB of available RAM per process.

## Measurements

| VM | Boot confirmed, s | Home, s | Focus, s | Drawer, s | First list movement, ms | Drag estimate, ms | Swipes over 25 ms | Combined check |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 698 A | 19.74 | 25.76 | 26.01 | 27.06 | 70.74 | 54.06 | 3 of 6 | Missing Files redirect |
| 698 B | 19.74 | 26.19 | 26.03 | 27.42 | 67.42 | 51.76 | 2 of 6 | Passed |
| 698 C | 19.93 | 26.64 | 27.59 | 27.94 | 62.78 | 44.25 | 3 of 6 | Passed |
| 698 D | 19.88 | 26.63 | 27.57 | 27.89 | 66.31 | 51.88 | 2 of 6 | Passed |

The first list movement and drag figures are medians from six swipes
per run. Home is a measured pixel match. Focus is the first observer
confirmation, which can precede that match. Boot, Home, focus and drawer times start at VM launch.
All four runs have independent gesture measurements. B, C and D
confirmed the 4m setting, boot completion, launcher focus, the
18 APEX compilation checks and the retained graphics checks. D missed
one preview during the later Clock reopen. Exclude that reopen from
exact comparisons. The first Clock opening was intact.

| Median from tap, ms | Settings | Files | Clock |
| --- | ---: | ---: | ---: |
| 697 icon feedback | 70 | 57 | 35 |
| 698 icon feedback | 73 | 53 | 35 |
| 697 first layout | 1062 | 1151 | 766 |
| 698 first layout | 1060 | 1105 | 723 |
| 697 center hold | 481 | 247 | 338 |
| 698 center hold | 514 | 264 | 325 |

The center hold is the longest unchanged central region between
icon feedback and the first recognized app layout. It excludes the
bars. Layout detection precedes scanout and does not establish when
the app accepts input.

All medians use four measurements except the 697 Files layout and
hold, which use three. Keep 698 experimental. The median of the
per-run drag estimates increased from 48.35 to 51.82 ms. First
movement increased from 63.78 to 66.87 ms. Ten of 24 swipes had
gaps above 25 ms, compared with 11 of 24 on 697. Long flip
intervals went from 18 to 19 out of 739. Eighteen of the 19 had
a corresponding long requested interval. The shorter Files and
Clock medians do not establish a general speedup.

The worst pause on 698 A was 79.01 ms in the preview during the
last up swipe. The guest requested a 66.667 ms interval at sequence
896. Composer validation began 68.746 ms after the preceding frame.
Drawing took 14.755 ms and submission missed the target by 4.894 ms.
The flip interval was 82.484 ms. The next request was 83.333 ms apart.
These data locate delay before validation as well as one late
submission. The contributing CPU work still needs a trace.

## Files process lifetime

The offline audit checks the combined result and pressure records
against the app extract, matches the first launch and redirect, and
requires a previous broadcast start. A restart needs the exact
low memory killer victim, app UID, replacement start, activity and
timing. Reuse needs a later freeze of the original PID. Incomplete
evidence is kept separate even if the visible screen passed.

| Capture | Verified Files process | Total later kills | Redirect, ms | START to Displayed, ms |
| --- | --- | ---: | ---: | ---: |
| 697 A | 1487 replaced by 1930 | 3 | 244.60 | 595.00 |
| 697 B | 1481 reused | 2 | 34.30 | 471.33 |
| 698 B | 1478 reused | 2 | 61.27 | 476.63 |
| 698 C | 1514 reused | 2 | 38.08 | 450.78 |
| 698 D | 1511 reused | 1 | 45.44 | 493.38 |

Only five captures had complete startup evidence. Android's START
and Displayed events use the guest clock. Use the host preview
timer for tap-to-layout comparisons. On B the Files icon changed
at 48 ms, but its layout took 1,111 ms despite process reuse.
The next trace should identify where time goes between the launch
request, app drawing, transition and final presentation.

## Reproduction

Use private 697 inputs and the same rapid VM harness. Set BOOT
to the checkout's boot directory. Work in new private directories.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-shift --reserve "$VENDOR697" vendor698.img
python3 -IB "$tool" pack --reserve "$VENDOR697" vendor698.img reserve.blk
python3 -IB "$tool" derive --reserve "$VM697/disk1.qcow2" "$VM697/guest.gz" reserve.blk trial698
bash "$BOOT/test-h4-host.sh"
```

Archive the combined history and same-boot pressure and app extracts
with the tour, preview timestamps and driver records. Use the private
uncompressed tour for the video. The drag audit needs NumPy.

```sh
python3 -IB "$BOOT/audit-h4-app-pressure.py" trace698{b,c,d}-logs.zip
python3 -IB "$BOOT/replay-h4-spacing.py" --launches trace698{a,b,c,d}-logs.zip
python3 -IB "$BOOT/render-h4-tour.py" trace698b/tour full.mp4 \
    --guided --paced --contact-only --motion-log trace698b-logs.zip
```

The recording shows the first 15 seconds of navigation on the first
complete run, 698 B. The exporter places captured previews on the
60 fps timeline with up to one extra refresh of buffering and no
interpolation. The six first-movement captions use the unmarked
Settings list and original input timestamps. The video is silent.
The MP4 decoded successfully with 900 evenly spaced frames at
768 by 1200. SHA-256 is
`8a18c10c09b54339e119133525c0a9436e27746ea40efc6dfd4779a8f3893eb0`.
The host suite passed 651 tests in 37 groups plus native fixtures.
Four drag tests passed separately on the Pi.

This remains VM-only. No physical iPad access, installation, display,
PowerVR, touch or hardware boot timing is established by this test.
