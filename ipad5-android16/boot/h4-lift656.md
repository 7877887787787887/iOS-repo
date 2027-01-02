# J72t VM 656, raised taskbar during app startup

In [654 F](h4-shade655.md) the Settings launch briefly used exactly three
premultiplied layers. The 234-row taskbar started at row 1780 instead of
1814. The old driver recognized that position with a fourth layer only.
The client fallback at order 230 spent 76.47 ms from the start of validation
to the start of present. The control 652 A also had a fallback at that
geometry.

The new path checks the base, 48-row status bar and raised taskbar with
the same layout and fence guards as before. It blits the last 34 rows from
the underlying app without reading beyond the taskbar. The ARM64 reference
test checked every pixel and both output guards for raised compact, expanded
and docked compact bars. All three passed. The staged driver, VM vendor and
delta reproduced independently. The 36 host suites passed 567 tests, in
addition to native checks.

## What changed on the VM

Both runs below used the same VM configuration as 654 F with short taps,
six Settings swipes and default animation durations. The figures refer to
injected input and virtual panel previews. No physical iPad was used.

A reached Home at 24.980 s. Settings order 243 matched the previous
three-layer geometry. It went direct in 3.53 ms. This is a comparison of
two individual presentation intervals. First feedback and first matching
layout still took 76 ms and 1.689 s for Settings, 78 ms and 1.175 s for
Files, and 54 ms and 1.098 s for Clock. All 614 navigation previews were
captured. The longest preview gap during Settings startup fell from 152.0
to 75.8 ms between these two runs. The first and third swipes had gaps
of 33.21 and 31.75 ms. The 654 F and 656 A recordings do not establish
an improvement in every tap or launch.

The first combined audit failed on Files. The stopped memory contained
a copy of 232 consecutive 64-byte records in a 16 KiB layer page and 24
zero slots. A complete page contained those exact 232 records followed by
24 more. The reader now ignores a zero-padded aligned copy only if its
entire populated prefix matches exactly one complete layer page. Repeats
inside a page, conflicting bytes, truncated pages, and ambiguous
prefixes still use the strict checks. Rechecking A's saved memory
found 57 direct submissions in Files including seven fade samples. This was
a targeted replay. A remains a failed combined run.

B reached Home at 25.115 s. Settings, Files and Clock took 1.653, 1.188
and 1.112 s to show matching screens. One preview was missed outside
the three tap-to-layout intervals. The combined audit encountered the
same pattern in the separate presentation history. The first 212 records
matched one full page followed by a zero-filled tail in the copy. The
reader now uses the same checks for both kinds of record. A targeted
replay found all three launch paths. B remains a failed combined run.
Negative tests cover changed prefix and tail bytes, repeat records, short
pages, and ambiguous copies.

## Latest run C

C passed the combined audit. Enforcing boot was observed at 19.715 s,
Home at 24.702 s and the drawer at 25.922 s. All 70 lock screen submissions
of the relevant types went direct. The raised taskbar in Settings took
3.56 ms. All three launches used direct composition throughout the measured
windows. Five of 241 validation-to-present-start intervals exceeded 16.67 ms.
Six recorded DRM error counters were zero. Two background process kills
occurred. No black navigation frames were recorded.

| App | First local change | First matching screen |
| --- | ---: | ---: |
| Settings | 78.55 ms | 1.523 s |
| Files | 50.94 ms | 1.163 s |
| Clock | 58.75 ms | 1.121 s |

The first Settings swipe showed 54.67 visible changes/s. At submissions
616, 622 and 626 the requested presentation timestamps were already
33.33 ms apart. All three also had a flip gap above 25 ms. No additional
gap appeared only at flip. Validation took 3.33 to 3.73 ms on those
three frames. The next step is to trace app and SurfaceFlinger scheduling
before validation. These samples do not identify which stage requested
the slower cadence. The other five swipes showed 59.52 to 59.68 changes/s.
First motion took 64.2 to 70.6 ms. The audit now includes the first
visible change, longest gap, requested gaps and observed flips per swipe.
This reporting change was replayed on C's traces after the combined run.

The C recording includes all 624 captured navigation previews, with one
missing sample near 64.75 s after Clock had opened. All six measured swipes
and the 19-second excerpt from 22 to 41 s had complete captures. The
encoder uses the same one-frame pacing buffer as 654. It preserved four
updates that would have been assigned the same output slots as their
neighbors. It does not invent motion between previews.

## Reproduce

Use the same private build inputs as 654, including the VM parent 651.
This driver remains a VM experiment. The physical diagnostic archive
655 contains the previous driver. Keep its system, vendor, initrd and
kernel together. No device installation or boot test was performed here.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$PWD/driver" --lift
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-direct --lift "$OVERLAY_VENDOR" driver/composer vendor.img
python3 -IB "$tool" pack --lift "$VENDOR650" vendor.img lift.blk
python3 -IB "$tool" derive --lift "$DISK651" "$GUEST651" lift.blk trial
bash "$BOOT/test-h4-host.sh"
```

For the pixel test run `test-h4-direct.sh` with the resulting absolute
`driver/src/hwc2_device/h4-direct.inc` path on the ARM64 host. Use the
654 F recorder settings with the matching 656 guest. Restore the 651
guest and disk together for rollback. Compare private captures with the
following command.

```sh
python3 -IB compare-h4-taps.py --screens ../shade654/shade654f-frames.zip lift656a --compare taps.mp4
```

The 12-second side-by-side clip aligns each touch down. It uses three
four-second windows and retains the original speed inside each window.
Windows exports are under `outputs/ipad5-android16/VM-656`.

| Artifact | SHA-256 |
| --- | --- |
| CPU composer | `e0def58f344993978cbda96e6db97a4452ae93ceaa851f68067559cfc07068b9` |
| VM vendor | `b7ed4ce4f2f0477929d941772cc59aaf7c8aacbe653fc9e7c96d9381c9a573f0` |
| VM delta | `6bb4b6619cff62c98739a48e6badf25b0cd389d2953e03346b06008f8071671d` |
| VM disk at tested path | `68df08f80d6f161e755f83f04ea6ea8a4d23ebf85282c2ddad9d5548cc8c0dfd` |
| VM guest | `e33465b7de941a89a74c1d1d18e28a133ef53a36ea5afb701e61d9e6c8990203` |
| Comparison, 720 frames | `fc235eaf96b1496619e110ce16369bc990ea83c7254de66e091001fb8c6bf8dd` |
| C full recording, 4111 frames | `0399faa805d4403a1c79d150cd549ee07bd096894b68f168af122ea6c1cde9be` |
| C short recording, 1140 frames | `d27db8959f9f8f0cdb0feab7ff955f20e5db242ab4db85aa820671696cc69d37` |
