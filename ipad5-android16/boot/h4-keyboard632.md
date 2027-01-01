# J72t Android 16 VM trial 632

All six timed Settings swipes measured 59.78 to 59.86 changes per
second. The longest observed frame interval during those gestures was
18.85 ms. The 60 fps H.264 export kept all 192 motion samples. After
decoding, each sampled scroll region matched its intended source more
closely than the neighboring frames. The full tour skipped one preview
sample outside the measured swipes. A 60 fps file holds the last image
between guest updates.

This is a two-vCPU, 2 GiB ARM64 KVM guest on the Pi with a 1536 by
2048 virtual panel. The 384 by 512 diagnostic preview is scaled for
playback. All input is synthetic. The physical iPad, PowerVR, panel and
digitizer were outside this test.

## Recorded cold boot

| Event | Time since launch |
| --- | ---: |
| Home pixels | 18.03 s |
| Boot completion and enforcing SELinux confirmed | 18.35 s |
| Launcher focus | 19.20 s |
| App drawer | 21.46 s |

The same SystemUI survived the tour. The retained logs showed five
background kills, no protected process kill, and zero errors across
the six DRM counters. All 18 checked APEX APK pairs were up to date.
These results cover one recorded boot and do not establish sustained
performance or memory stability.

## Search and keyboard

The opt-in `--keyboard` composer extends [trial 630](h4-transitions630.md)
on the [trial 631 dock system](h4-home631.md). It draws a premultiplied
1536 by 2000 foreground below the 48-row status bar. A translated
foreground must have a matching integral source crop, ending at the
bottom of the panel. A separate four-layer path supports the 234-row
taskbar during the return to Home. Other geometry, nonidentity transforms,
unready fences and incompatible buffers retain the existing fallback.
The software path still requires the VM's pastel Vulkan property.

| Metric | Dock baseline | Keyboard trial |
| --- | ---: | ---: |
| Keyboard composition, median | 99.720 ms, 57 client frames | 16.668 ms, 76 direct frames |
| Keyboard slide, median | 98.893 ms, 9 client frames | 16.319 ms, 23 direct frames |
| Search result tap to Clock pixels | 2400.9 ms | 1233.5 ms |
| Return to Home since VM launch | 35.73 s | 31.04 s |

These are separate recorded runs. Composition measures HWC start to
present entry. The longest stationary keyboard composition took
21.093 ms. The test does not prove every keyboard frame fits 60 Hz.

An intermediate trial timed out checking the cleared drawer. The old
sample was taken with a fifth layer still present on the client path.
The entire lower region matched the settled baseline exactly on the
direct path. The observer now selects that reviewed digest for the
Home composer and retains the original client digest for older guests.
Both still require the placeholder, app icon, correct format and a
stripe-free image. The repeat verified IME show, query, delete, clear,
hide, second show, full retype, Clock display and focused Home.

## Reproduction

Use fresh output directories. Pair the 631 dock guest with its existing
transitions vendor and unchanged dock system. Run the arithmetic test
on ARM64 with both generated include files together. Use the launch
and capture procedure in [trial 630](h4-transitions630.md) on a
disposable guest. Run the cold audit after that guest exits.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$PWD/hwc" --keyboard
bash "$BOOT/test-h4-direct.sh" "$PWD/hwc/src/hwc2_device/h4-direct.inc"
python3 -IB "$BOOT/h4-vm-pacing.py" taskbar keyboard \
    "$DOCK/vendor.img" "$DOCK/guest.gz" "$PWD/hwc/composer" "$PWD/display"
python3 -IB "$BOOT/verify-h4-cold-tour.py" "$WORK/ram" "$CAPTURE" \
    --profile shift --canvas-map hold --home-composer --transitions --keyboard
python3 -IB "$BOOT/render-h4-swipes.py" "$CAPTURE/tour" swipes.mp4 --require-all --home-composer
python3 -IB "$BOOT/render-h4-tour.py" "$CAPTURE" boot.mp4 --boot
bash "$BOOT/test-h4-host.sh"
```

For the keyboard run, use a fresh guest with `J72T_VM_HOME_COMPOSER=1`
and `J72T_VM_KEYBOARD_CAPTURE` pointing to a new private directory.
Launch `test-h4-keyboard-vm.py` as the observer and pass the monotonic
launch timestamp in nanoseconds. Render that directory with
`render-h4-tour.py "$J72T_VM_KEYBOARD_CAPTURE" keyboard.mp4 --guided`.

Two composer compiles matched. The vendor update and guest ramdisk
were independently reproduced with the pinned builder. The ARM64
test compared all channels against a scalar reference for the resting
keyboard, three clipping positions and compact Home. Local videos,
hash-checked captures and reports are under `outputs/ipad5-android16/VM-632`.
