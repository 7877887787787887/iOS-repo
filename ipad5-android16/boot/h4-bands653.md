# Android 16 launch and scrolling on the J72t test build

## What the recordings prove

The [651 baseline](h4-grid651.md) and 652 use the Raspberry Pi 5 ARM64
KVM setup with two guest CPUs, 2 GiB, enforcing SELinux, a 1536 by 2048
virtual panel and injected input. These measurements cannot verify physical
touch latency, PowerVR acceleration, internal storage or the iPad panel.

The software composer now has one persistent helper for the wallpaper and
app composite. The calling thread and helper claim disjoint 64-row ranges
inside the same buffer access. Both finish before the source fence is
released. The caller can finish alone if thread creation fails or the
helper has not started. The runtime audit checks messages from the actual
composer PID and requires work from both threads on multiple frames.
In D the service logged at least 129 shared frames.

The ARM64 comparison against 650 found identical output on 30 full panels
and 32 scaled cases, including paired layers. The large-crop median on
12 pairs went from 13.756 to 7.243 ms. Host checks include 4,096 draws,
guards, teardown and simulated thread creation failure. This measures one
drawing operation. A full launch has additional work.

## Seven stock cold starts

Times are seconds. Home and drawer start at QEMU launch. App times start
at injected touch down and end at the first matching visible app screen.
A through C include 950 ms of test settling after Home. D through G use
500 ms. All still wait 1.4 s after the lock prompt and 250 ms before the
first drawer swipe. A shorter test wait only changes when input arrives.

| 652 | Home | Drawer | Settings | Files | Clock | Over 16.67 ms | Combined audit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A | 28.04 | 29.767 | 1.406 | 1.217 | 1.160 | 6/247 | Split timing record |
| B | 28.25 | 30.048 | 1.431 | 1.237 | 1.098 | 4/245 | Late drawer |
| C | 27.93 | 30.103 | 1.653 | 1.227 | 1.109 | 7/253 | Late drawer |
| D | 28.55 | 29.779 | 1.594 | 1.302 | 1.149 | 6/254 | Pass |
| E | 28.41 | 29.613 | 1.676 | 1.050 | 1.109 | 3/241 | Incomplete ART log |
| F | 28.37 | 29.628 | 1.757 | 1.082 | 1.159 | 5/238 | Incomplete ART log |
| G | 28.91 | 30.179 | 1.509 | 1.415 | 1.163 | 7/259 | Late drawer |

All 21 app taps reached the intended screen. Median first local changes
were 78.4, 51.38 and 50 ms for Settings, Files and Clock. Median screen
times were 1.594, 1.227 and 1.149 s. The local change checks a small area
around the touch before any video overlays. A matching screen does not
establish that every control accepts input. No black preview was found.
C and F each missed a navigation preview elsewhere in the tour.

The launch sample counts compositor validation to present-start intervals
above one refresh in the first 2.8 seconds of each launch. The previous
three runs had 41 of 700 (5.86%). Here 38 of 1,737 (2.19%) exceeded the
budget. The first three with unchanged test waits had 17 of 745 (2.28%).
This is a component measurement. It excludes scanout and other sources
of latency. The slowest upward swipe in A managed only 51.38 changes/s.
The 652 D startup checks included a matching SystemUI PID, Launcher focus,
Permission Controller, sensor registration, all 18 precompiled APEX APKs,
graphics, ExtServices and exit checks. One stock run passed the full gate.
A later reader rejects timing messages containing embedded NULs and the
observer tries checked ART page joins before compression. Historical
failures still count.

## Short presses and repeated swipes

Trial H used the same 652 images with `J72T_VM_QUICK_CONTACTS=1`,
`J72T_VM_REPEAT_SCROLL=1` and the 500 ms Home hold. The recorder targets
40 ms presses and starts consecutive swipes 1.1 s apart. It leaves the
launch windows intact. This run passed the combined checks with enforcing
boot confirmed at 19.72 s, Home at 27.454 s, Launcher focus at 27.524 s and
drawer at 28.648 s. Three later background kills were recorded. All six
monitored DRM error counters were zero. One preview was missed on the
first return to Home, outside the scrolls and tap-to-app intervals.

| App | Contact | Local response | Matching layout |
| --- | ---: | ---: | ---: |
| Settings | 42 ms | 69.62 ms | 1.834 s |
| Files | 42 ms | 60.04 ms | 1.235 s |
| Clock | 42 ms | 57.28 ms | 1.085 s |

| Swipe | Visible changes/s | First change | Longest gap |
| --- | ---: | ---: | ---: |
| Down 1 | 57.88 | 61.4 ms | 32.35 ms |
| Up 1 | 59.47 | 60.7 ms | 18.63 ms |
| Down 2 | 59.84 | 60.5 ms | 19.21 ms |
| Up 2 | 59.61 | 60.5 ms | 18.48 ms |
| Down 3 | 59.67 | 57.0 ms | 18.93 ms |
| Up 3 | 59.52 | 56.7 ms | 18.67 ms |

The audit matched all six swipes to direct composition records, with no
missed captures in motion. The 14 screen checks found no black previews.
Six of 255 app submissions exceeded 16.67 ms. Across the seven original
runs and H, two passed the entire test. The 30 s deadline is not reliable.

## Video timing

The old export sampled the most recent host preview every 1/60 second.
Two commits could fall in the same output slot even when Android produced
a distinct update each refresh. The optional `--paced` scheduler chooses
the next output slot or one tick later using guest timestamps. It preserves
ordering and reserves a gap for intervals of at least 28 ms. It refuses
an unrepresentable burst. It leaves boot frames, input timestamps and
measurements unchanged. The opening static Home sample fills frame zero
for a standalone tour. No interpolated motion frames are used.

652 B had no dropped navigation previews at capture. The standalone
export would have lost 41 of 488 previews to slot collisions. The new
export retains all 488. Decoding a crop of Settings text away from the
touch marker confirmed 36 consecutive changes down and 30 up in both
the original-length and excerpt videos. The full B tour includes a nine
second Files observation window for a simulated charger event. The short
clip cuts between gestures and omits this later overlay. These are the
inclusive 60 Hz frame ranges of the full B export used by the short clip.

```text
0-83  173-313  436-513  665-741  894-986  1104-1241  1644-1710  1849-1980  2125-2215
```

## Offline J72t diagnostic 653

The builder starts with the 635 device package. It replaces the image
pair, removes the VM log hook from a private vendor copy and rebinds
the initrd and checksums. The kernel, J72t device tree, boot arguments
and recovery selection are inherited unchanged. The new stage is
`j72t-android-stage-d191ed72-f9d9ca1a`. The three overlays shorten the
splash, start Bluetooth off and disable task snapshots to avoid a previous
system server crash. Recents can show placeholders. Rendering uses the
CPU composer and ANGLE with SwiftShader. The actual panel still needs
a physical test.

Two builds matched exactly. The 728,812,273 byte ZIP contains nine files,
including a 1,409,286,144 byte system image and a 134,217,728 byte vendor
image. Offline checks covered 121 APKs, 38 APEX packages, 21 firmware files,
41 reachable modules, 11,854 ELF references and 5,890 segment alignments.
Of 501 links, 16 have runtime or optional targets absent offline. Basic
graphics policy checks passed. Live labels and ioctl filters remain open.

The simulated preflight rejected wrong profiles before SSH. All 132
cross-profile substitutions were rejected across 12 profiles. A disposable
512 MiB FAT32 volume passed rollback at four writes and after publication,
collision checks, a changed initrd rejection and preservation of a synthetic
Omarchy default. No physical boot volume was accessed. No boot entry was
installed. The 420 s recovery setting cannot guarantee recovery from an
early hang.

## Reproduction and rollback

Use the same private inputs and backing paths as 651. The overlay image
is the pinned pre-driver VM vendor from the 648 build. Use an empty
working directory and retain each parent alongside its matching guest.
The derivation commands are exclusively for the virtual disk.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$PWD/driver" --bands
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-direct --bands "$OVERLAY_VENDOR" driver/composer vendor.img
python3 -IB "$tool" pack --bands "$VENDOR650" vendor.img bands.blk
python3 -IB "$tool" derive --bands "$DISK651" "$GUEST651" bands.blk trial
python3 -IB "$BOOT/export-h4-bands.py" build "$DEVICE635" "$SYSTEM651" vendor.img release.zip
python3 -IB "$BOOT/export-h4-bands.py" verify release.zip
python3 -IB "$BOOT/audit-h4-package.py" --bands-diagnostic release.zip "$AOSP/prebuilts"
bash "$BOOT/test-h4-host.sh"
```

Use the 651 recording setup and check the explicit combined pass in
`history.log`. A zero VM exit alone is insufficient. Render before archiving
the private frames. Roll back in KVM by restoring the 651 disk and guest
together. The physical boot files remain unchanged.

```sh
python3 -IB compare-h4-taps.py --screens bands652b bands652h
python3 -IB render-h4-tour.py bands652b/tour navigation.mp4 --guided --paced
python3 -IB render-h4-tour.py bands652h boot.mp4 --keyguard --paced
```

The host checks passed 562 tests across 36 suites plus native tests.
Private Windows exports are under `outputs/ipad5-android16/VM-652` and
`outputs/ipad5-android16/VM-653`. Hashes below use SHA-256.

| Artifact | Hash |
| --- | --- |
| CPU composer | `fd3ace71549c723324ca46cb55a215a50c15456476f209a06c73dc5b4afe4558` |
| System | `d191ed72307f0c5e24a258461c69eb0aa3b360305386c628d8c01ba9566a7b28` |
| VM vendor | `b6b91084e242f733ef983cd0bb90c4f5138c4fd7662f4a9bf37b56d07df1b093` |
| VM guest | `10c7c7827610443d71e57ab8acfc95351f0c5b6ea26d25e0c55dac7cd47c0ef3` |
| VM disk at tested location | `8171993594d9cc764bdb517e02a44bbaebd23f5d77f69b69b7702faf10f65ab1` |
| Device vendor | `f9d9ca1ac5e51465d73d8bb5ff9919c150319e6e5f833400544733215ee4cd02` |
| Device initrd | `438bfb882ef6a68df55b344d96c9176fe20bda0effc3933ff8c4aec9ae6e4bde` |
| Device ZIP | `63accef57f004236d1fbc332c476c9afb0fc23baf43b3b40f4f7133d6458a084` |
| B highlights, 901 frames | `a02d57b44351cf545e64390b2f1bb5ca4f58c6d4077a1f5afc65ebef3f19e12a` |
| B continuous, 2381 frames | `4fa5c134901979603a49b93da66dc86112df4b84cb051452585709351a1908cb` |
| D boot, 4124 frames | `367d094738e09d62d05c3041893f4d9de30d25040f2cdbc6c2a9342267ddc794` |
| H boot and short taps, 3998 frames | `305a4b0abbc73c9881908e74d341a59bd6a6bef3853ec8f1f4e3dad72e06fc69` |
