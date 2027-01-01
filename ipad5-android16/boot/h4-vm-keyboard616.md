# J72t VM keyboard and graphics startup

January 1, 2027. These tests used two ARM64 virtual CPUs, 2 GiB RAM,
the 1536 × 2048 virtual display, ANGLE and SwiftShader on the Pi.
The input device was the USB tablet translated to one touch. Removing
the virtual USB keyboard made the tests use Android's on-screen keyboard.
The iPad and its physical diagnostic archive were unchanged.

## Keyboard restart

During an unmodified keyboard boot Android started LatinIME PID 1526 as
the input method service. Its own SystemBroadcastReceiver logged the
boot broadcast at sequence 11899 and a decision to kill its process at
12047. Its Process log reported signal 9 to PID 1526 at 12048. Zygote
confirmed the death at 12381. ActivityManager scheduled a restart and
started PID 1708. The first retained low-memory kill in this run was
later and targeted Provision. This identifies the cause in this run.
It cannot identify the sender of every earlier signal.

In AOSP LatinIME the receiver queries the current input method immediately
after handling the broadcast. A negative answer can terminate the process
even though Android has just started its service. The logs cannot tell
which input method query returned a negative answer.

The [source patch](latinime-j72t-boot.patch) returns after the boot-time
icon update. Android continues managing process lifetime. Package and
locale changes keep their previous behavior. For the existing H4 build
without Soong intermediates, [h4-latinime.py](h4-latinime.py) applies
the equivalent two-byte instruction change to the pinned AOSP DEX.
It checks the original source and package, uses the matching AOSP shared
test signer, checks ZIP alignment and compiles matching ARM64 ODEX and
VDEX with the original class loader context. A second build reproduced
all three file hashes.

## Two successful cold boots

Times use the host monotonic clock from QEMU launch after staging. A match
requires the actual rendered UI. The keyboard check also requires a
Launcher3 IME request and matching Android onShown event for each search.

| Event | First pass | Recorded pass |
| --- | ---: | ---: |
| Home | 23.594 s | 23.059 s |
| Launcher focus | 24.620 s | 24.143 s |
| App drawer | 25.765 s | 25.048 s |
| Keyboard visible | 28.610 s | 27.758 s |
| Keyboard show confirmed | 28.862 s | 28.027 s |
| First complete Clock search result | 32.440 s | 31.477 s |
| Clock opened after editing and retyping | 40.563 s | 39.966 s |
| Return Home | 44.466 s | 43.886 s |

Both passes verified a single keyboard process through two boot broadcasts,
search, backspace, clear, reopen, retype and app launch. SystemUI retained
its process, Launcher3 regained focus and SELinux stayed enforcing. Six
PowerVR binding and rollback pairs, EGL four-corner checks and CPU YUV
readback passed. The recorded pass had zero retained errors in the six
monitored DRM categories. Android still restarted the notification
assistant after a package change and rescheduled it during memory pressure.

The private real-time recording begins at Home. It contains 201 preview
samples over 21.78 seconds. Eight preview updates were missed. Blue dots
indicate synthetic touches. The H.264 file decoded successfully and matched
SHA-256 `bf2d8df6e61bc5481b092b4b4de55798ef2bdf1c4988ea6380ee868f906814f2`
after transfer.

Earlier trials exposed timing problems. One first letter was dropped
when tapping before onShown. Launcher3 can hide the keyboard on clearing
the last character. A tap as soon as the new result appeared once opened
Calendar. The observer now checks for the empty drawer and reopens search.
It requires the Clock icon and query to remain visible together for half
a second before tapping. This avoids the premature tap in the recorded
test. The underlying launcher transition still needs work. One earlier
trial acknowledged the first keyboard at 30.082 s. The timing goal is
not guaranteed on every boot.

## Navigation after the keyboard change

A separate cold boot using the same patched images reached Home at
23.138 s, attained launcher focus at 24.189 s, opened the app drawer
at 25.152 s and returned Home at 28.803 s. All 22 synthetic navigation
actions reached their expected screens. The median time from input to
the first sampled visual change was 615 ms. The median time to the
expected screen was 1,594 ms. These measurements include guest rendering
and the observer's sampling interval. Physical touch latency is unknown.

The same LatinIME process handled both boot broadcasts and later input.
The six simulated PowerVR binding and rollback checks passed. The exit
scan found zero retained errors across the six monitored DRM categories.
Android again scheduled a restart of the notification assistant. Its
logs also contained a Binder freeze failure and display reconfiguration
warnings. The navigation pass does not establish a fault-free boot.

## First mapper lookup

One uninstrumented system probe exited with code 3 while the other
graphics probes succeeded. That error alone does not identify the cause.
An isolated experiment delayed the first worker lookup by 75 ms. With
the existing 50 ms wait all three clients timed out. The experimental
option permits 150 ms for only the first submitted request per resolver.
Subsequent requests keep 50 ms even if the first request fails. These are
requested waits. Scheduling can lengthen elapsed time.

| Client | 75 ms delay, original | 75 ms delay, extended | Extended, no delay |
| --- | ---: | ---: | ---: |
| System mapper | 52.387 ms timeout | 83.063 ms pass | 8.047 ms pass |
| PowerVR bridge | 51.457 ms timeout | 79.371 ms pass | 2.500 ms pass |
| App mapper | 109.164 ms timeout | 77.678 ms pass | 2.082 ms pass |

These are first resolver measurements from three separate boots. One
undelayed timing run lacked one of the binding log records and reproduced
the original keyboard restart. Its separate binding check was inconclusive.
The successful keyboard runs used the untimed mapper and updated keyboard.
Only GPU memory registration and mapping are simulated in the PowerVR
binding tests. This work does not establish physical GPU presentation.

## Reproduction

Use the original H4 system as the ART reference, the AOSP 16 checkout,
and the prepared graphics build and tablet321 system used for the declared
mapper. Run from the boot directory with new private output paths.

    python3 -IB h4-latinime.py "$H4_SYSTEM" "$AOSP" "$KEYBOARD_OUT"
    bash build-pvr-mapper5-declared.sh "$AOSP" "$MINIGBM" "$TABLET321" "$MAPPER_OUT" --cold-start

For a disposable trial 615 copy, replace LatinIME.apk and its two
oat/arm64 files in /system/product/app/LatinIME. Use the new
/lib64/libj72t_mapper5.so in the guest vendor image. Preserve inode labels,
validate the filesystems and update the active initramfs image manifest.
The verified images in this guest had these SHA-256 values.

| Image | SHA-256 |
| --- | --- |
| system.img | `2644afbef078f72e551113519a6596a22bc33c6bfddc16c5c6d238f263ce1fe8` |
| vendor.img | `2f5a1ba2bd842ab577c2f28d2f30ec212f5e63c6e9b8bce38c23562218ab8fe9` |
| Untimed mapper | `88b694650f86b9f425b041615e6004ba692279fb50e1e15012a2671b56ed31cc` |

The VM-only graphics stack includes the [trial 615 hooks](h4-vm-bind615.md).
Keep the test disks and timed libraries off physical devices. The standard
mapper build without options reproduced its original hash.

For diagnostics only, build separate overlays with --vm-cold-control,
--vm-cold-delay and --vm-cold. Run verify-pvr-cold-vm.py on their stopped
guest RAM with control, delay and cold respectively. Keep the independent
full-VM and binding verifiers enabled for the untimed guest.

For the keyboard run, omit usb-kbd, retain the touch fixture and start
the observer in the private staged VM directory at launch. Set the capture
variable only for the recording pass.

    J72T_VM_KEYBOARD_CAPTURE="$NEW_CAPTURE" python3 -B "$BOOT/test-h4-keyboard-vm.py" "$origin"
    python3 -IB "$BOOT/render-h4-tour.py" --guided "$NEW_CAPTURE" "$VIDEO"
    python3 -IB "$BOOT/verify-pvr-full-vm.py" --pvr-bridge ram
    python3 -IB "$BOOT/verify-pvr-pitch-vm.py" --bind ram
