# Android 16 J72t VM trial 622

The launch-only experiment reached a focused Home in under 21 seconds on
three cold boots. The first Settings launch improved. Returns to Home
and scrolling still need work. These tests used two ARM64 vCPUs, 2 GiB of
RAM, the [621 vendor](h4-mapper621.md) and the same 1536 × 2048 virtual
display and Canvas launcher. The physical image, boot selection, iPadOS
and Omarchy were untouched.

## Timings

All times below are seconds from QEMU launch. The observers check Android
boot completion and enforcing SELinux before accepting launcher focus.
Drawer and keyboard times below are the first observed screen matches.

| Run | Home | Boot confirmed by | Launcher focus | Drawer | Keyboard |
| --- | ---: | ---: | ---: | ---: | ---: |
| 621 control | 18.95 | 19.25 | 20.28 | 21.25 | — |
| Opening and return experiment | 19.28 | 19.57 | 20.66 | 21.81 | — |
| 622 navigation | 19.24 | 19.53 | 20.56 | 21.26 | — |
| 622 search | 19.22 | 19.49 | 20.25 | 21.16 | 24.41 |
| 622 recorded tour | 19.57 | Before focus | 20.61 | — | — |

Each navigation run matched all 22 targets, including both Settings
and Files launches, taskbar launches and the return to Home. Times are
measured from synthetic gesture start through the sampled target frame.
The ActivityTaskManager row uses Android's own duration instead.

| Measurement in ms | 621 control | Both transitions changed | 622 launch only |
| --- | ---: | ---: | ---: |
| Android first Settings display | 2797 | 2084 | 1886 |
| First Settings screen match | 3373 | 2514 | 2357 |
| Second Settings screen match | 1327 | 929 | 1139 |
| First Files screen match | 2496 | 2127 | 2100 |
| Mean of eight app or search targets | 1832 | 1520 | 1566 |
| Mean of eight corresponding returns | 1735 | 2025 | 1804 |
| All 22 targets, mean | 1533 | 1530 | 1430 |
| All 22 targets, median | 1428 | 1508 | 1480 |
| All 22 targets, slowest | 3373 | 2837 | 2357 |

The eight openings are settings, settings2, files, files2, tapSettings,
tapFiles, tapClock and tapSearch. Each has one following return. There
is only one full navigation run per row group. Background memory pressure
varies. The aggregate median and several returns regressed, so the
measurements establish no uniform speedup. The launch-only build keeps
the original return path. The independent recorded run reported Settings
displayed in 1814 ms and a matching screen after 2086 ms. Search confirmed
the keyboard twice, deletion, retyping, focus in Clock and a return to
Home. The search result tap reached Clock in 2163 ms.

The recording sampled 425 preview frames. No sampled black frame appeared
in the nine-gesture tour. Visible scrolling changed 18.86 and 20.03 times
per second, with one missed sample on the upward scroll. The 60 Hz video
timeline repeats frames to preserve elapsed time. The VM still uses
software graphics. Virtual tests imported real Android buffers through
the simulated GPU registration backend, rejected a wrong pitch, verified
six bind/export/rollback pairs and checked three-plane YUV CPU readback.
Actual PowerVR presentation, hardware input and iPad boot time are unverified.

## Implementation and evidence

The control delegated the Settings opening to QuickstepLaunch. The
WindowManagerShell log showed 1594 ms from delegation to transition
finish, overlapping startup. Trial 622 requests zero custom animation
resources for ordinary launches. It retains the existing Recents branch,
abort and completion listeners, launch cookie, taskbar and Home handler.
The matching AOSP source change is in launcher3-j72t-motion.patch. It
applies at the Android source root to QuickstepTransitionManager.java
with SHA-256 `df7132d6844eac393658b470cbbe8ae6adb24174227a877a57198bbf727049d7`.
The source patch passed git apply --check. The tested incremental build
used LauncherMotion.java on the pinned styled launcher. It restores the
original method and compares serialized DEX files to detect extra changes.
An independent rebuild produced identical APK, ARM64 ODEX and VDEX files.

The log reader now checks split ART daemon and ExtServices records using
adjacent headers and times. The navigation recheck recovered the missing
ExtServices deletion result at sequence 14051. All 18 APEX pairs were
verified from the live log before records disappeared. The recorded
boot required a recheck of the DeviceLockController result at 5849,
which crossed a 16 KiB page. A concurrent compiler timing and exit record
followed it. The verified result was SKIPPED with zero compile time.
The original checks failed on incomplete records. The rechecks retained
the checks on package, sender and result.

The search run still needed manual page association. Two pages held the
start record at 8717 and the bind at 8757 for Permission Controller PID
1075. The full service name matched ActivityManager at 8718. Two more
pages held the split ExtServices receipt at 14451 and the following
deletion result at 14453. Re-reading the paired pages through the existing
decoders passed the two checks. Automated handling of both layouts remains
open. The navigation and recorded boots passed the pressure monitor check.
Background kills occurred on all three runs.

## Rebuild the VM system copy

Use a private work directory and the [current search launcher](h4-search617.md).
Use the VM system from trial 620 or 621 as VM621. The device archive uses
a different system image. H4 here is the original compiler input. Run the
commands below from the boot directory on Linux with Python 3.11 or later,
e2fsprogs and the paired AOSP prebuilts. Use new paths for every output.

    python3 -IB h4-press.py --current-search "$H4" "$AOSP" "$CURRENT"
    python3 -IB h4-motion.py build "$H4" "$AOSP" "$CURRENT" "$BUNDLE"
    python3 -IB h4-motion.py stage "$VM621" "$BUNDLE" "$OUTPUT"
    bash test-h4-host.sh

The bundle contains only the three launcher files. Staging copies the
input, checks the original hashes, writes only allocated extents, checks
labels, rereads the files and runs e2fsck. A separate reconstruction
matched the booted VM image byte for byte. The previous vendor builder
also reproduced its pinned SHA-256.

| Artifact | SHA-256 |
| --- | --- |
| VM input system | `7e43f644ad3ab362b8fb21ddcd0b60152c0c70e0c8436cac3cdf80e655c8c5fa` |
| VM output system | `6432d7bb62bdaa78a1957f66f82d1f8eb705e22af05c95729455163849498083` |
| Unchanged VM vendor | `9c65b4ea0ae41d32c6df3980c9222f4be0bcbd533d354985c699219b9ffd334b` |

For testing, put the output on a disposable VM overlay, refresh the system
hash in the guest manifest and active initramfs, then re-read both images.
The prior guest remains the fallback. Use test-h4-prime-navigation.py,
test-h4-keyboard-vm.py and record-h4-boot-tour.py on separate cold boots.
Collect the [mapper and memory checks](h4-mapper621.md) and the
[package checks](h4-preopt620.md) before releasing stopped VM memory.
The physical J72t trial requires separate graphics and recovery validation.
