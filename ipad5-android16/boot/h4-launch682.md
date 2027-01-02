# J72t Android 16 launch latency, experiments 678 to 681 and package 682

## Decision

Keep [677](h4-cadence677.md) as the VM reference. The new 681 composer
reduced median time inside the fade by 16.1 percent. Settings and Files
both took longer to appear across the four runs. Keep the corresponding
device build 682 opt-in. Physical touch, acceleration, display, storage
handoff, recovery and cold boot remain unverified with this package.

## What a tap looked like

These are cold runs in the Pi 5 ARM64 KVM guest with two vCPUs, 2 GiB
RAM, software drawing, a 1536 x 2048 virtual panel at 60 Hz and synthetic
contacts. Timing comes from previews and logs before encoding. Preview
timing includes host sampling delay. A changed pixel near the icon and
a recognizable app layout are separate milestones. Neither guarantees
that the app will process another touch immediately.

| Median across four runs | 677 A-D | 681 A-D |
| --- | ---: | ---: |
| Home, seconds | 27.545 | 26.801 |
| First motion after swipe, ms | 66.75 | 65.05 |
| Changes per second during swipes | 59.63 | 59.61 |
| Swipes with a gap over 25 ms, count | 4 of 24 | 6 of 24 |
| Settings feedback / layout, ms | 71.59 / 1181.5 | 77.15 / 1279.0 |
| Files feedback / layout, ms | 37.78 / 1153.3 | 42.35 / 1278.8 |
| Clock feedback / layout, ms | 38.67 / 929.4 | 35.37 / 930.8 |
| Pooled fade validation to present entry, ms | 6.598 | 5.538 |
| 95th percentile of that interval, ms | 9.131 | 8.216 |
| Fade samples, count | 91 | 85 |

The gap count excludes lost captures. All 681 navigation frame sequences
were complete. A gap under 25 ms can still exceed a single 60 Hz refresh.
The fade sample covers part of composition. It omits app startup and scanout.
No speedup claim for the whole system follows from these small samples.

| 681 run | Boot checked s | Home s | Drawer verified s | Worst swipe gap ms | Background kills | Combined audit |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A | 19.93 | 26.77 | 28.02 | 36.35 | 0 | Pass |
| B | 19.93 | 26.09 | - | 33.02 | 1 | Incomplete ExtServices record |
| C | 19.95 | 27.50 | - | 30.09 | 1 | Incomplete composer record |
| D | 19.75 | 26.83 | 28.15 | 19.98 | 1 | Pass |

In D, focus was observed at 27.62 s. The six swipes took 56.6 to 70.8 ms
to react. No lost previews or long flip intervals occurred over 187
checked intervals. Low memory reclaimed cached Provision. The Android
server's START to Displayed records measured 881, 684 and 693 ms for
Settings, Files and Clock. Contact to recognizable screen took 1250, 1322
and 946 ms. Those intervals have different endpoints. Files redirected
after 73 ms. Investigate startup and the time before Android dispatches
the tap separately from rendering.

The 41.17 s real-time tour maps 617 navigation previews to 2470 H.264
frames with recorded contact markers and up to one refresh of buffering.
This avoided three collisions in the video timeline. The 12 s comparison
aligns 677 C and 681 D by contact. Both clips run at 60 fps. Static
content stays on screen through waits. No generated motion was added.

## Experiments and audits

- Added 677 D to the previous three passing baseline runs. It passed
  with Home at 27.77 s and drawer at 29.17 s.
- 678 enabled the Android USAP pool with a maximum of two processes.
  Three runs gave median Home at 26.55 s. A preceded the stronger identity
  checks, B exposed an incorrect system server UID check and C had
  conflicting ART evidence. The pool is excluded from the device build.
- 679 split fades between two workers. Both runs passed. Median fade time
  rose to 8.346 ms over 46 samples. Do not use this helper by default.
- 681 checks every 16-byte group across a candidate foreground row under
  the existing fence. Only a fully periodic row reuses its scaled vector.
  Other rows and system bars use the original blending order. ARM64 tests
  compare against scalar output including the final lane, seven opacity
  settings, both layer orders, taskbar heights and raised positions.
- Two split log records caused B and C to stop during validation. Saved
  memory confirmed B's ExtServices start, bind and cleanup and C's six
  composer reports. The readers check adjacent sequence, writer and
  timestamp evidence. Only the affected checks were repeated on those
  snapshots. B and C remain incomplete. D passed with both reader fixes.
- Host tests passed 612 cases in 36 groups. Run the combined history
  audit against the stopped guest before releasing its memory. The
  archived spacing replay alone cannot certify a boot.

## Private input reproduction

Use matching private 677 inputs for the VM, the 674 archive for the
device and separate empty outputs. The VM launcher used
`J72T_VM_REPEAT_SCROLL=1 J72T_VM_QUICK_CONTACTS=1 J72T_VM_EARLY_ART=1`.
The build and verification steps below do not install anything on a tablet.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOCATOR" release681 --flat-fade
python3 -IB "$tool" install-direct --flat-fade "$VENDOR677" release681/composer vendor681.img
python3 -IB "$tool" pack --flat-fade "$VENDOR677" vendor681.img flat.blk
python3 -IB "$tool" derive --flat-fade "$VM677/disk1.qcow2" "$VM677/guest.gz" flat.blk trial681
python3 -IB "$BOOT/export-h4-flat-fade.py" build "$ZIP674" release681/composer release.zip
python3 -IB "$BOOT/audit-h4-package.py" --flat-fade-diagnostic release.zip "$AOSP/prebuilts"
bash "$BOOT/test-h4-host.sh"
```

## Device diagnostic 682

Only the composer was transplanted into the 674 vendor image. The initrd
and trial bindings were rebuilt. The 674 system image, memory policy,
launcher, boot kernel and overlays remain unchanged. Stage
`j72t-android-stage-49fc0969-4a1a9588` uses entry
`dev-j72t-android-51b0adcf`. Two builds matched byte for byte by SHA-256.

| File | SHA-256 |
| --- | --- |
| composer | `75e0dcea331a474e3b13ac9b9fefd80ef51eba5aca784e0bde5ba7b034af7164` |
| vendor.img | `4a1a9588f487b73fc62700b3124b6f50bf33627c0f404a18e1fe28927f48234b` |
| initrd | `51b0adcfa27d7cfb7a6e2805ba351fb0c60869850a4f3e46666d8c9675d7d8f6` |
| j72t-flat-fade-complete682.zip | `dc4ed0d07455dd4d97f6a5681acb60ae1d571455044cede943c012d7ca8a147e` |

All nine device files passed offline validation. The audit checked 121
APK, 23 CAPEX and 15 standalone APEX signatures, including verification
of the 23 inner APEX files. It checked 11854 dependency names across
1655 ARM64 files and 5890 segment alignments. All 342 cross-profile
substitutions failed as expected. Simulated preflight and rollback on
disposable FAT storage passed, including four interrupted writes and a
synthetic Omarchy default. No iPad boot volume was accessed.
