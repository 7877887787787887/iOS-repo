# J72t Android 16 startup trial 619

January 1, 2027. The Pi ran isolated ARM64 KVM guests with two virtual
CPUs, 2 GiB RAM, synthetic touch, virtual NVMe and a 1536 × 2048 display.
These results cover a software-rendered Android guest. The physical
iPad was unavailable. No iPad boot, staging or storage change took place.

## Boot and interaction

Times are seconds from the QEMU launch marker. Clock latency starts at
the tap on the first matching search result. Each passing run required
enforcing SELinux, boot completion, rendered Home and delivered focus.
The keyboard tests also required the actual query text and icon, Android
show and hide acknowledgments, Clock launch, display and focus, then
return to a focused Home with the original SystemUI.

| Run | Home | Focus | Drawer | First keyboard confirmation | Tap to Clock |
| --- | ---: | ---: | ---: | ---: | ---: |
| Trial 618 comparison, full query | 23.32 | 24.34 | 25.31 | 28.29 | 3.10 |
| Clock precompilation only, full query | 23.16 | 24.21 | 25.29 | 28.04 | 2.62 |
| Trial 619, full query | 23.45 | 24.48 | 27.08 | 29.9974 | 3.01 |
| Trial 619, short query | 22.56 | 23.59 | 24.61 | 28.19 | 3.99 |
| Trial 619, extended navigation | 22.90 | 23.96 | 25.07 | — | — |

All 22 navigation targets matched. Median time to first sampled change
was 594.5 ms and median target match was 1542.2 ms. In this run Settings
first appeared 2098.7 ms after its tap and Files after 2565.3 ms. The
direct Clock shortcut took 1409.0 ms more than two minutes into the run.
These small samples do not show a consistent app speedup. One boot had
only 2.6 ms to spare before the keyboard threshold.

## Recorded boot

The separate recorded run first supplied a preview at 8.12 s. The opening
card marks the wait for that frame. Home appeared at 23.15 s and launcher
focus followed at 24.17 s. The tour opens the app drawer, scrolls through
Settings in both directions and visits Files and Clock. Each swipe produced
14 sampled content changes. There were no black navigation frames in the
samples. The recording preserves elapsed time using 449 preview samples.
Its 60 fps encoding repeats frames and cannot establish 60 fps rendering.

The local file `J72t-Android16-VM-619-boot.mp4` is a 63.30 s H.264 video
with 12 chapters. SHA-256 is
`d06fac46feeb193c5f8c56f292d241f5f3f6b1f6e271a267b58350cc6b123b0f`.

## Process evidence

Both comparison runs started Health Connect for SafetySourceBroadcastReceiver.
Android logged a Binder freeze failure for PID 1904, followed by a kill for
a component change at sequence 14299. With only Clock precompiled, that
sequence repeated for PID 1898 at 14984 and 14986.

The [source update](healthconnect-j72t-alias.patch) adds DONT_KILL_APP
when the receiver updates the legacy Settings alias. It preserves the
enabled and disabled branches, Safety Center checks and user profile logic.
The matching optimized AOSP DEX uses register v5 for that argument. Outside
the DEX integrity header only byte 0x3087ed changed. A second signed build
reproduced the same APK and APEX. Rebuilding the ExtServices module also
reproduced the [trial 618](h4-vm-618.md) bytes.

The 22-action trial started PID 1880 at sequence 13477, bound it at
13490 and logged a successful am_freeze event for the same cached process
at 15903. ExtServices PID 1478 completed cleanup at 13135. Neither short
trial retained the earlier Health Connect kill. The short-query trial
still logged throttling of Binder freezer callbacks. This evidence does
not verify notification delivery or Safety Center operation.

The standalone Clock diagnostic selected executable ARM64 speed ODEX
files for LatinIME PID 1527 and DeskClock PID 1800 at sequences 11139 and
13629. It stopped as soon as Clock appeared. The later app graphics tests
had no results in this diagnostic. A separate verbose ART run and one
baseline boot stopped when the second keyboard request was cancelled at
PHASE_CLIENT_ON_CONTROLS_CHANGED. Both showed a later onShown for the
same token. The observer rejected both and did not type into uncertain
keyboard state. The normal VM and the separate device archive omit the
verbose logging setting.

## Graphics

During the full-query trial one Bind record had 11 header bytes at the end
of a physical page. The remaining header and payload were at the start
of another page. The verifier now uses the complete adjacent Mesa and Pitch
records, writer, sequence, nanosecond timestamps and exact payload length
to validate this split. Rechecking the original RAM recovered sequence
14588 between 14587 and 14589. All 21 checks passed. Tests reject corrupt
and ambiguous joins and retain incorrect rollback counts as failures.

Both combined query runs and the extended navigation run passed the
ordinary-app YUV CPU readback and the six simulated PowerVR bind and
rollback pairs. The retained DRM error scans had zero hits. The guest
uses ANGLE and SwiftShader. PowerVR memory registration is simulated.
Physical acceleration, panel output and touch remain unverified.

## Separate device candidate

The physical archive is `j72t-startup-complete619.zip`, 727,979,142 bytes.
Its SHA-256 is `89b37be404a0743214c354699b3e926f04fe7b383ac88ed6c29d814f0136736e`.
It starts from the verified [trial 617](h4-search617.md) device archive.
Only the two modules, DeskClock ODEX and associated image bindings changed.
The physical kernel, device tree, vendor image and recovery arguments match
the previous device archive. The VM uses a different vendor with synthetic
graphics probes. Never stage the VM disks on hardware.

| Identity | SHA-256 or name |
| --- | --- |
| Physical system | `e37230ab046381eea38867ba4a26e9c3a8338922870cd9eb8ecdc62fab935c08` |
| Physical initrd | `8fb2d50338aa4e2d701ac3e0d4f7ddeb76e748c4eea56af2c11d0f5075b95e04` |
| Physical staging directory | `j72t-android-stage-e37230ab-6164a6b7` |
| Offline entry | `dev-j72t-android-8fb2d503` |
| Normal VM system | `7efc2954bd9fff96d6604235a49e49e546f525a4bb4351180e72d309945e5d01` |
| Normal VM vendor | `2f5a1ba2bd842ab577c2f28d2f30ec212f5e63c6e9b8bce38c23562218ab8fe9` |

The offline audit verified both filesystems, 118 APKs, 38 APEX packages,
21 firmware files, 41 reachable modules and 11,854 dependency references
across 1,637 ARM64 files. Sixteen optional or runtime link targets were
absent. Eight profiles produced distinct entries and rejected all 56
cross-profile substitutions. A fresh 512 MiB FAT32 loop image passed
write and post-publication rollback, collision rejection, changed-initrd
rejection and preservation of the synthetic Omarchy default. These checks
do not establish physical recovery. A matching on-device preflight is
still required before staging.

## Reproduction

Use a fresh private directory on Linux. From the boot directory, set H4
to the original launch104 system image and SEARCH to the complete physical
trial 617 ZIP. Use the paired AOSP 16 checkout with its standard test keys.
The build commands below repackage the pinned optimized code. Source
patches and product makefiles alone do not reproduce these artifacts.

    python3 -IB build-h4-extservices.py "$H4" "$AOSP" "$OUT/ext.capex"
    python3 -IB build-h4-extservices.py --health-connect "$H4" "$AOSP" "$OUT/health.apex"
    python3 -IB h4-clock-canvas.py --speed "$H4" "$AOSP" "$OUT/clock"
    python3 -IB export-h4-startup.py build "$SEARCH" "$OUT/ext.capex" "$OUT/health.apex" "$OUT/clock/DeskClock.odex" "$OUT/619.zip"
    python3 -IB export-h4-startup.py verify "$OUT/619.zip"
    python3 -IB audit-h4-package.py --startup-diagnostic "$OUT/619.zip" "$AOSP/prebuilts"
    bash test-h4-host.sh

Use the same three files in a private copy of the [trial 618 VM](h4-vm-618.md).
Keep the VM-specific vendor, refresh the system digest and verify the
filesystem before boot. Run the keyboard observer, the 22-action navigation
observer and the recorded tour on separate boots. Use the full navigation
run for the cached-process check. It needs enough time for a normal freeze.

    python3 -IB verify-extservices-vm.py --health-connect "$RAM"
    python3 -IB verify-pvr-pitch-vm.py --bind "$RAM"
    python3 -IB verify-app-buffer-vm.py --pvr-import "$RAM"
    python3 -IB verify-app-yuv-vm.py --success "$RAM"
    python3 -IB read-vm-logd.py --check-exit "$RAM"
