# J72t Home composition, VM 664 and 665, diagnostic archive 666

The row version reduced median Home composition time by 11.3% in these
tests. Tap response across the entire system still took about four refresh
periods. The three runs used the same short contacts, drawer position,
Settings swipes and simulated charger as [662](h4-fade663.md).

## Driver comparison

Run on the Raspberry Pi 5 with two ARM64 KVM vCPUs, 2 GiB guest RAM,
software rendering and a virtual 1536 by 2048 panel at 60 Hz. Each driver
starts with 662's system, mapper, display timing and splash overlays.
No physical iPad was connected to these tests.

* 664 interpolates wallpaper in 128-pixel tiles with two rows of scratch.
  Its median Home time increased to 10.70 ms. It remains a VM comparison.
* 665 reads whole rows. It reuses a horizontally interpolated row only
  when the immediately preceding row in this worker's band calculated
  that exact source row. Each worker uses a 6 KiB scratch row. The row
  buffer expires on return. Every draw still reads the source under its
  current fences. Launch overlays, shade and app windows keep the existing
  paths.
* Both passed the ARM64 pixel tests. The test compared all output bytes
  and guards against the original interpolation path using a transparent
  foreground. Four crops included fractional, full and edge coordinates.
  A second draw changed the wallpaper in place and omitted the taskbar.
  All results matched exactly. Maximum channel error relative to the
  independent floating-point Home reference was two levels.

| Measurement | 662 | 664 | 665 |
| --- | ---: | ---: | ---: |
| Cold boots | 3 | 2 | 3 |
| Direct Home samples | 242 | 173 | 259 |
| Median validation to present call, ms | 9.332 | 10.697 | 8.280 |
| Longest same interval, ms | 16.528 | 19.200 | 25.760 |
| Intervals over 16.67 ms | 0 | 3 | 1 |
| First changing frame, median validation to present call, ms | 8.415 | 9.772 | 7.190 |
| First changing frame, median validation to end of preview copy, ms | 10.507 | 11.180 | 8.167 |
| Median contact to local feedback, ms | 60.225 | 51.363 | 62.358 |
| Swipes with gaps over 25 ms | 10/18 | 5/12 | 6/18 |
| Median visible changes/s per swipe | 58.13 | 59.61 | 59.64 |

Home intervals cover retained direct submissions with the exact `home`
layout. For first feedback, the comparison joins the changing preview
near each tapped icon to the same guest timestamp, unique DRM commit,
composer interval and layer layout. No preview was missing between
touch-down and first local change on any of the 24 taps. QEMU acknowledged
the nine 665 contacts in 1.06 to 1.53 ms. That is host command timing.
The response measurement includes host polling. Compositor intervals
use the guest clock. Preview, virtual flip and physical scanout are
distinct events. A short swipe may measure slightly above 60 changes/s.

Neither faster Home drawing nor the change in swipe gaps proves an
improvement in input dispatch. App windows during Settings scrolling
do not use this wallpaper path. The next trace should capture app-side
input delivery and the first launcher buffer post. A long draw, missed
deadline or delayed app post could each postpone the first visible change.

## Cold boots

| Run | Home s | Drawer s | Settings ms | Files ms | Clock ms | Longest swipe gap ms | Combined audit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 664 A | 25.326 | 26.612 | 1124 | 1311 | 846 | 33.15 | Pass |
| 664 B | 24.354 | 25.614 | 1156 | 1548 | 796 | 33.96 | Conflicting ART records |
| 665 A | 24.525 | 25.817 | 1076 | 1112 | 896 | 33.54 | Pass |
| 665 B | 25.404 | 26.672 | 1290 | 946 | 954 | 33.20 | Pass |
| 665 C | 25.965 | 27.260 | 1316 | 1099 | 817 | 32.79 | Incomplete ART records |

App times measure first matching layout. All five tours completed with
zero black navigation previews. 665 A and B each verified enforcing boot
by 20 seconds, launcher focus by 26 seconds, 18 precompiled APEX app
pairs and early sensor HAL registration. Both had two later process kills
in the low-memory records and zero retained DRM errors. In 665 C the
WifiDialog result crossed a log page. Only the suffix remained available
for inspection at exit. A partial message cannot establish the result.
The run remains incomplete. This does not diagnose a Wi-Fi hardware fault.

The real-time 665 A recording has 160 startup and 592 navigation previews.
Four startup previews were missed near 18.69 and 19.49 s. No navigation
previews were missed. A one-tick pacing buffer kept all 42 otherwise
colliding navigation samples. The 60 fps files contain 4,111 frames for
the full tour, 1,140 for the 22 to 41 s excerpt and 720 for the aligned
662 C versus 665 A tap comparison. No motion interpolation was used.

## Device archive

666 starts from the complete 663 device archive. Only the composer
executable was replaced in the vendor filesystem. Its readback through
debugfs matched the ARM64 build across multiple extents. The device
initrd and two manifests were rebound to stage
`j72t-android-stage-d191ed72-b239f383`. The system image, Linux kernel,
DTB, host marker and boot arguments remained byte-identical. The build
keeps the device memory policy and volatile data and metadata.

Two ZIP builds matched. The nine-member archive passed the offline audit
including 121 APKs, 38 APEX packages, 21 firmware files, 41 reachable
modules, graphics imports and audio configuration. Sixteen optional or
runtime link targets were absent offline. The host suite passed 584 tests
across 36 suites plus native checks. All 240 mismatched substitutions
across 16 profiles were rejected. Mocked preflight and disposable FAT32
publication passed, including rollback after each of four writes and
after publication. The synthetic Omarchy default survived. The unmounted
512 MiB filesystem passed read-only checking.

Physical Android boot, panel output, PowerVR rendering, charging, touch
and recovery still need testing. No device storage or boot selections were
changed. The 420 s fallback cannot recover every early hang. Keep archive
663 intact as the previous diagnostic candidate.

## Reproduction

Use matching private inputs from 662 and 663. Use new paths for each
repeat. Both drivers, VM vendors, block deltas, guest images, disk
overlays and image lists reproduced.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
for mode in tiles rows; do
    bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$PWD/$mode" "--$mode"
    python3 -IB "$tool" install-direct "--$mode" "$VENDOR662" "$mode/composer" "$mode.img"
    python3 -IB "$tool" pack "--$mode" "$VENDOR662" "$mode.img" "$mode.blk"
    python3 -IB "$tool" derive "--$mode" "$DISK662" "$GUEST662" "$mode.blk" "$mode-vm"
done
python3 -IB "$BOOT/export-h4-rows.py" build "$DEVICE663" rows/composer release.zip
python3 -IB "$BOOT/audit-h4-package.py" --rows-diagnostic release.zip "$AOSP/prebuilts"
bash "$BOOT/test-h4-host.sh"
```

Run `test-h4-direct.sh` on ARM64 with each built
`src/hwc2_device/h4-direct.inc`. Use the 662 recorder with the matching
trial and the same two short-contact switches. After capture use the
expanded directory or its private frames archive and corresponding logs.

```sh
python3 -IB "$BOOT/compare-h4-taps.py" rows665a-frames.zip --phases rows665a-logs.zip --screens
python3 -IB "$BOOT/render-h4-tour.py" rows665a full.mp4 --keyguard --paced
python3 -IB "$BOOT/compare-h4-taps.py" --screens stock662c-frames.zip rows665a-frames.zip --compare comparison.mp4
```

Local evidence is under `outputs/ipad5-android16/VM-664` through
`VM-666`. First response records are in `VM-665/all.phases`.

| Artifact | SHA-256 |
| --- | --- |
| 664 composer | `ca3111eb8d58cc7854f138d91247de3463688004262c449628bf5f9810c82ebb` |
| 664 vendor | `6455adefeabd60263b53d129d549d4899116c17ac2fab7fb5da5dcbe82e8faf1` |
| 664 delta | `b5cd53c90f2499767fb5f346eef72c5c36ffadb257c784803ad177c0f7af04bb` |
| 664 disk | `cf686eb8d2d91f83a98fb60355e9ffe252801bd364ca615a046c9bdcd8f815fa` |
| 664 guest | `508b9641a738277e5a7d3f23fce343024482286d648a44b065b2785a115edc23` |
| 665 composer | `372a55e059c8ec2c6feed181c439358d30511b1775e396ad3dcd0db64cd056f1` |
| 665 vendor | `1165564a349b0358558551b9da7a47d557a1fb63370d32fd1d6482493316e805` |
| 665 delta | `6892fe7bd8dca56b592b4fb49a48a4c0b7b70e5ceb79f74436f0423c364d3393` |
| 665 disk | `6256ed66a84146c7c21277d9ca07ed646d66ec595c82052cec840af79e2d093d` |
| 665 guest | `851ee9a86c1ab8a31fe27413775a9db160e3f43aba3fcb382d511e6573d887df` |
| 666 ZIP | `e4375ab6ca148e07520948693dba595268ebe570299571a8a6119f1402c63c53` |
| 666 device vendor | `b239f38315283b78504d33cc032f05a0d27fdcb5782927f1fd8102984819d68f` |
| 666 initrd | `ee40d88bf99427225c704511dd10ca09a4de64f252b5e015294b5d6a8aef7280` |
| 666 trial list | `51b5632fa370e35839d63ea7c0bce4103dd5a8d0e985dfbbeeed281ec1eb826e` |
