# Android 16 on J72t, lock screen and app response

## Startup changes

The [652 driver](h4-bands653.md) sent the lock screen to client composition.
In a fresh control run A, 65 matching submissions before Home took a median
73.10 ms each from validation to present start. The 654 driver recognizes
the wallpaper, optional full app, status bar, full premultiplied shade and
optional taskbar in that order. It uses the same two CPU workers and 64-row
bands as 652. Other layouts retain the existing paths and fence checks.

On ARM64, all 15 new full-panel tests matched a reference with independently
blended status and shade pixels. Both workers contributed to all 15. The
30 wallpaper comparisons and 32 scaled and paired comparisons against 650
also matched. The clock and prompt differed slightly from client composition.
The recorder checks a distinct pair of pixel hashes for 654. It still
requires an actual swipe, Android enforcing boot and a complete Home frame.

## Cold starts on Raspberry Pi 5 KVM

These tests used a 2 GiB, two-CPU ARM64 VM, simulated power, injected
touches and a 1536 by 2048 virtual 60 Hz display. The guest used default
animation durations. Times start at QEMU launch and include the 1.4 s
wait after detecting the lock prompt. A to E pinned QEMU to host cores
1 to 3, the recorder to 1 and the log observer to 0. F onward used the
default scheduler. H used the original contacts and two swipes. All other
runs used 40 ms app taps and six swipes.

| Run | Driver | Prompt (s) | Home (s) | Drawer (s) | Direct shade frames | Combined checks |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| A | 652 | 24.419 | 28.593 | 29.780 | 0/65 | Pass |
| B | 654 | Unrecognized | — | — | — | Old prompt hashes rejected the new pixels |
| C | 654 | 22.568 | 24.807 | 27.177 | 73/73 | Damaged split ART record |
| D | 654 | — | 24.651 | — | — | Charging animation still over Files at the check |
| E | 654 | 22.764 | 25.281 | 26.587 | 78/78 | Missing retained ART evidence |
| F | 654 | 22.220 | 24.431 | 25.692 | 69/69 | Pass |
| G | 654 | 22.530 | 24.684 | 26.099 | 43/43 | Corrupt duplicate timing headers |
| H | 654 | 22.783 | 25.255 | 26.571 | 68/68 | Pass |
| I | 654 | 22.040 | 24.296 | 25.599 | 81/81 | Pass |

A and C used the same CPU placement and gesture timing. Home appeared
3.786 s earlier in C. The median interval for matching layers dropped to
11.85 ms. The sum fell from 4.454 to 0.894 seconds. Layer counts differ
and one comparison cannot predict every boot. C did not pass the log audit.

From D onward the recorder can end the swipe retry wait when Home appears.
It still checks stability for 500 ms, then waits 250 ms before opening the
drawer. This affects drawer timing only. From E onward the recorder keeps
Files open for at least 9 seconds and through 56.5 s since launch to observe
the charging animation clearing. The recording includes these waits.

The log reader rejects embedded NULs in page-spanning ART text and invalid
system UIDs on split SystemServerTiming headers. Conflicting intact copies
still fail. The observer also checks all 18 precompiled packages early,
before log compression. Historical failures are retained. Check the explicit
combined pass in history.log independently of VM exit status.

## Time after tapping

First change measures the region under the touch before video annotations.
Screen time ends at the first recognized layout. Neither measures physical
touch-to-photon latency or proves every app control is ready.

| Passing 654 run | Settings change / screen | Files change / screen | Clock change / screen | Launch samples over 16.67 ms |
| --- | ---: | ---: | ---: | ---: |
| F | 66 ms / 1.727 s | 55 ms / 1.114 s | 57 ms / 1.116 s | 4/247 |
| H | 72 ms / 1.437 s | 50 ms / 1.214 s | 53 ms / 1.149 s | 4/241 |
| I | 82 ms / 1.557 s | 54 ms / 1.296 s | 62 ms / 1.142 s | 8/241 |

The last column samples validation to present start in the first 2.8 s
of each app launch. F had a 76.47 ms fallback during Settings with a
three-layer raised taskbar at row 1780. The longest gap between preview
updates through that launch was 152 ms. F and H captured every navigation
preview. I missed one after Settings feedback. All three had zero black
navigation frames. Low-memory kills of background processes still occurred.

F's six swipes produced 57.87, 59.62, 59.64, 59.58, 59.61 and 59.57
visible changes/s. The first had a 31.42 ms gap. H measured 59.61 and
59.55 with a maximum gap of 18.35 ms. I measured 54.39 and 57.50 on the
first pair with a 34.64 ms gap, then 59.59 to 59.69. Uneven first swipes
and app startup delays remain. The rates refer to guest changes during
motion, independently of the video encoder.

## Device archive 655

The offline archive uses the physical 635 kernel and device tree, 651
system and a device-specific vendor with the 654 composer. The exporter
removes the VM startup hook, binds the initrd to the image pair and targets
only `j72t-android-stage-d191ed72-6ab927ca`. It retains volatile data and
the 420 s recovery setting. An early hang can prevent recovery. Bluetooth
defaults off, task snapshots are disabled and splash exit is shortened.
Recents may show placeholders. Rendering uses the CPU and ANGLE/SwiftShader.
PowerVR acceleration, panel output, charging and touch require device tests.

Two builds matched byte for byte. The package passed 121 APK, 23 CAPEX
and 15 APEX signature checks, 21 firmware checks, the 41-module dependency
check and 11,854 ELF dependency references. Of 501 symlinks, 16 optional
or runtime targets were absent offline. The preflight used simulated
devices. All 156 mixed pairs across 13 profiles were rejected. A disposable
FAT volume passed rollback after four individual writes and after publication.
The test retained the synthetic Omarchy default and passed fsck. No iPad
files were changed.

## Reproduction

Use [651](h4-grid651.md) as the VM parent and the same pinned private
inputs described in [653](h4-bands653.md). Keep all parent images.
Use a fresh directory. The CPU composer, vendor, block delta, disk and
ramdisk matched on repeat builds. The host run passed 566 tests in 36
suites plus native checks.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$PWD/driver" --shade
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-direct --shade "$OVERLAY_VENDOR" driver/composer vendor.img
python3 -IB "$tool" pack --shade "$VENDOR650" vendor.img shade.blk
python3 -IB "$tool" derive --shade "$DISK651" "$GUEST651" shade.blk trial
python3 -IB "$BOOT/export-h4-shade.py" build "$DEVICE635" "$SYSTEM651" vendor.img release.zip
python3 -IB "$BOOT/export-h4-shade.py" verify release.zip
python3 -IB "$BOOT/audit-h4-package.py" --shade-diagnostic release.zip "$AOSP/prebuilts"
bash "$BOOT/test-h4-host.sh"
```

For F and I set J72T_VM_REPEAT_SCROLL and J72T_VM_QUICK_CONTACTS to 1
in the 651 recording setup. Leave both unset for H. Use the current
recorder and observer. Restore the 651 disk and guest together for VM
rollback. With private RGB captures restored, run the following.

```sh
python3 -IB compare-h4-taps.py --screens shade654f shade654h shade654i
python3 -IB render-h4-tour.py shade654f boot.mp4 --keyguard --paced
```

F includes 631 navigation previews. Buffering by up to one output frame
resolved three slot collisions without interpolating motion. The short
video is seconds 22 through 41 of the same recording. Windows exports
are under `outputs/ipad5-android16/VM-654` and `VM-655`. SHA-256 values
follow.

| Artifact | SHA-256 |
| --- | --- |
| CPU composer | `7566c917454b84239afc31665fc524bb927ea273742dab5101349558aa6ba615` |
| System | `d191ed72307f0c5e24a258461c69eb0aa3b360305386c628d8c01ba9566a7b28` |
| VM vendor | `a0bc5a5c45ecae49e7c23386c2b1d8fc77d9e07b3d6f5108eeddfb0f6168dd74` |
| VM delta | `27fb9ce00e6fec68ee61158f782bb128eb7faacd16abac700e79018abbc3384f` |
| VM disk at tested path | `5849c7d3d4a165f93aa6b8c4bb0e0ba89f86678d61bc3ed08638b85887701769` |
| VM guest | `45b1c78c0ce032afb2179109dc464fc1c69a060a4d39d20f7ca043cd2b835f6e` |
| Device vendor | `6ab927cab9aa33273cab382b294ab53f1e43944c6c86bd6bc403cb73ade96f83` |
| Device initrd | `527ba3297a3660df9feffef6e3518c97d6db54e4973f8c7ff2c535b4004fd113` |
| Device ZIP | `584fc6081b42a7d525d1e254d1913c52c12ab433b5ce4a2a1f3db213f0b46d9b` |
| Full video, 4111 frames | `08daac560e8588b091e53c257f702ce71111d1b6f1b550b9149e9c2c9e8c0779` |
| Short video, 1140 frames | `956f1ac117b31f8a1762a7a48c84288760259215f94fa161dc9c6c1fc5253350` |
