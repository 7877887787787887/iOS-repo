# J72t Android 16 trial 617

January 1, 2027. The Pi ran ARM64 KVM with two virtual CPUs, 2 GiB of RAM,
a 1536 × 2048 virtual screen and the default threaded GL configuration.
Android used ANGLE and SwiftShader. All input was synthetic. The physical
iPad remained unavailable and was left untouched.

## Selecting the wrong app

In a fresh trial 616 guest a search for “Cl” showed only Clock. A tap at
preview coordinates (68, 91) started Calendar at log sequence 16062.
Android reported Calendar displayed at 16424. A separate control run got
stuck after clearing search. The text field was empty while Calendar,
Camera, Contacts and Clock remained in the results. A full-query control
opened Clock correctly, so this was intermittent.

Launcher3 kept the app grid and search grid visible during a 300 ms
transition. The [launcher changes](launcher3-j72t-search.patch) use the
existing zero-duration path for this transition and ignore results that
arrive for a query the user has changed. Cancelling pending callbacks
alone cannot cancel a model task that has yet to post its result.

The transition-only experiment opened Clock on the first tap in two
short-query runs and a full-query run. In the first comparison, the
384 × 512 RGB buffers before tapping matched byte for byte across the
failed control and successful experiment. The latter requested Clock at
sequence 15152, displayed it at 15510 and delivered focus at 15662.
These observations support the transition fix. They do not isolate the
cause of every earlier failure.

The combined build also checks the current query. The observer no longer
waits half a second after seeing the result. It taps once on the first
sample that matches the text, icon and label. It requires the Android
activity start, display record, delivered input focus and rendered Clock
screen. It also checks the same keyboard and SystemUI processes, return
to a focused launcher, Android boot completion and SELinux enforcement.

| Time since QEMU launch | Final short query | Final full query, recorded | Navigation |
| --- | ---: | ---: | ---: |
| Rendered Home | 23.297 s | 22.997 s | 23.154 s |
| Launcher focus observed | 24.316 s | 24.100 s | 24.247 s |
| App drawer | 25.011 s | 25.254 s | 25.237 s |
| First keyboard acknowledged | 27.872 s | 28.200 s | Not measured |
| First full Clock query | 29.651 s | 31.027 s | Not measured |
| Cleared drawer | 31.526 s | 33.310 s | Not measured |
| Result after retyping | 34.120 s | 36.198 s | Not measured |
| Clock visible after tapping result | 36.253 s | 39.390 s | Not measured |
| First return Home | 40.113 s | 43.209 s | 28.738 s |

Time starts after staging. The app launched in 2.13 and 3.19 seconds
from search. Android reported start, display and focus sequences
15935/16285/16295 and 16351/16600/16722. The navigation boot reached
all 22 expected screens. Median input to first sampled change was 557 ms
and median time to target was 1,525 ms. Different boots varied, so this
does not prove a general speedup. The recorded pass sampled 201 previews
and missed seven updates in 21.59 seconds. The video holds frames at
real-time speed. The private MP4 decoded and its SHA-256 matched after copying.

## Graphics evidence

All three combined-build runs passed the Android hardware buffer, EGL
four-corner and YUV readback tests. All six PowerVR binding and rollback
cases passed with simulated GPU memory mapping. The navigation boot
initially appeared to lack one of 21 records. The first seven payload
bytes of record 15046 were at the end of a 16 KiB page. Its last 80 bytes
began a different page immediately followed by pitch record 15047.
Both headers identified the same UID, PID and thread. Their timestamps
were 62,555 ns apart.

The [reader](verify-pvr-pitch-vm.py) requires a unique matching sequence,
length, time range and tag across pages. The original strict expected
record checks still apply. Corrupting the tag or changing the reported
free count in a copy of the captured memory caused rejection. Two reads
of the unchanged capture produced identical complete reports. No errors
were retained in the six monitored DRM categories. Physical PowerVR
rendering and panel presentation are still unproven.

## Device archive

The private diagnostic archive contains the new launcher and LatinIME,
including ARM64 ODEX and VDEX. The physical YUV vendor, kernel, J72t tree,
boot arguments and host-only warning are byte-identical to trial 609.
The boot archive contains the new image hashes and four updated staging
paths. Other recovery contents match the prior candidate. System and
vendor still use read-only loop mounts with temporary data and metadata.
VM graphics hooks are absent from this device update.

| File | SHA-256 |
| --- | --- |
| Private diagnostic ZIP | `217136a99ae4edbca8a94a6e1273085ef87f3205e31e421e2df45b29c7f124f8` |
| Device system.img | `5d470d18b08adfb3c90b588e2aebe1cbba15552ffaa479c6583df8c5a6c09a77` |
| Device vendor.img | `6164a6b784a962853c785dbb2a1c26cfbd244173b3bfb066d9bd0490c76802ef` |
| Device initrd | `53f868ed313fb80a3341cb21be6d29b00a156bb960b94d37c31738ce95022677` |
| VM system.img | `65168ce436005f3691e7a4bbbb1188dc75e9acdd5c136059b3d1132ff40b5ad4` |
| VM vendor.img | `2f5a1ba2bd842ab577c2f28d2f30ec212f5e63c6e9b8bce38c23562218ab8fe9` |

The full offline audit checked 118 APKs, 38 APEX payloads, 41 kernel
modules, 21 firmware files, 16 KiB alignment and audio, graphics and Wi-Fi
dependencies. Sixteen optional or runtime link targets were absent. Seven
boot profiles produced distinct entries and all 42 cross-profile swaps
were rejected. A disposable 512 MiB FAT image passed publication,
collision, changed-initrd and rollback tests. Its simulated Omarchy
default was preserved. This does not verify automatic return on hardware.
The new profile is for offline use. Physical preflight and staging remain
outstanding. Do not substitute the old YUV preflight for this candidate.

## Reproduction

Use the original H4 image for compilation, the complete YUV archive for
packaging and new private paths on Linux. Run from the boot directory.

    python3 -IB h4-press.py --current-search "$H4" "$AOSP" "$LAUNCHER_OUT"
    python3 -IB h4-latinime.py "$H4" "$AOSP" "$IME_OUT"
    python3 -IB export-h4-search.py build "$YUV_ZIP" "$LAUNCHER_OUT" "$IME_OUT" "$ZIP"
    python3 -IB export-h4-search.py verify "$ZIP"
    python3 -IB audit-h4-package.py --search-diagnostic "$ZIP" "$AOSP/prebuilts"
    bash test-h4-host.sh

Use --instant-search to build only the transition experiment. The
combined build compiles the callback from the patched Java source.
[LauncherSearch.java](LauncherSearch.java) transplants only its body into
the known DEX. Restoring the original method must reproduce the reference
serialization. Two independent builds matched in all three output files.

For a disposable [trial 616 guest](h4-vm-keyboard616.md), replace only the
Launcher3QuickStep APK and its ARM64 ODEX and VDEX. Preserve labels and
update the guest image binding. Run the same keyboard observer, setting
J72T_VM_SEARCH_PREFIX=1 for the short-query test. Use a separate run for
recording. The ordinary-app verifier still requires all 21 records.

## Remaining startup issue

In a control boot the ExtServices cleanup receiver completed deletion,
scheduled job 27, then disabled itself at sequence 13880. Android killed
the same process for the package change at 13896 and scheduled a restart
of the notification assistant at 13898. The proposed
[source change](extservices-j72t-cleanup.patch) keeps the one-shot receiver
disabled and asks Android to keep the shared process alive. It also updates
the existing ExtServices unit test expectation. A private source copy
compiled against API 36 and D8 emitted state 2 and flag 1. That isolated
compilation used signatures for the job scheduler dependencies. The full
ExtServices module and its Android tests have not run with the change.
The patch is excluded from both images. Binder freeze warnings and an
earlier unidentified native fatal signal remain open.
