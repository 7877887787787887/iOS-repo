# J72t Android 16 app response, independent graphics checks and device package

## What changed

Keep 677 as the reference and retain 687 for another timing test. Both
experiments start from [686](h4-restore686.md) and change only the two
vendor blocks for build properties and the guest binding. In 687 the
app and SurfaceFlinger offsets are both 7 ms. In 688 the app offset is
4 ms and SurfaceFlinger stays at 7 ms. These offsets are VM experiments.
Neither goes into the device archive.

Across three cold boots per version on Pi ARM64 KVM with two virtual
CPUs and 2 GiB RAM, fewer long gaps did little for finger tracking. The
first movement actually took a few milliseconds longer. Work next on
the interval from input dispatch to the first frame requested by the
app. Keep measuring both intervals separately.

| Measure | 686 | 687 |
| --- | ---: | ---: |
| Swipes with a preview interval over 25 ms | 7 of 18 | 3 of 18 |
| Long guest display intervals | 10 of 563 | 3 of 564 |
| Median changes per second on swipes | 59.63 | 59.75 |
| Median time to first list movement | 65.3 ms | 68.1 ms |
| Median of three run estimates for drag delay | 52.50 ms | 52.20 ms |
| Median first icon response for Settings, Files, Clock | 73 / 35 / 38 ms | 67 / 32 / 32 ms |
| Median first layout for Settings, Files, Clock | 1132 / 1171 / 822 ms | 1195 / 1113 / 764 ms |
| Median reopened Files layout and Clock toolbar | 903 / 334 ms | 881 / 297 ms |

These small samples include incomplete startup audits when a separate
frame audit still passed. They are descriptive. The 687 A tour was
chosen for the video because its combined check passed. Its worst
swipe gap was 19.69 ms. B and C peaked at 30.77 and 32.30 ms.

| VM | Home visible, s | Focus observed, s | Drawer, s | Combined audit |
| --- | ---: | ---: | ---: | --- |
| 687 A | 26.62 | 27.61 | 27.83 | Passed, two later background kills |
| 687 B | 26.70 | 27.58 | 27.94 | Incomplete Files redirect evidence |
| 687 C | 26.11 | 26.03 | 27.40 | Conflicting SystemServerTiming sequence 5364 |
| 688 A | 26.43 | 27.55 | 27.72 | Incomplete ART evidence |

Focus and the sampled pixels have independent observation times.
A missing log cannot establish whether a different activity path ran.
The reader now ignores corrupt timing text only when an impossible UID
and an embedded NUL occur together. The preopt reader can also verify a
page break with a second ART worker between two records. In 688 A this
recovered the DeviceLockController result, but the retained evidence
was still incomplete. No run was upgraded to passing after release of RAM.
The single 688 test had 4 long intervals out of 187, a 48.83 ms drag
estimate and two swipes with long gaps. It needs replication.

## How to reproduce

Use the [686 VM build and capture procedure](h4-restore686.md), the same
early ART observer, quick contacts, three pairs of swipes and
`J72T_VM_REOPEN=1`. Derive both from the same vendor image and guest.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
for mode in sync budget; do
  python3 -IB "$tool" install-shift "--$mode" "$VENDOR686" "$mode.img"
  python3 -IB "$tool" pack "--$mode" "$VENDOR686" "$mode.img" "$mode.blk"
  python3 -IB "$tool" derive "--$mode" "$VM686/disk1.qcow2" "$VM686/guest.gz" "$mode.blk" "trial-$mode"
done
python3 -IB "$BOOT/test-h4-drag.py"
python3 -IB "$BOOT/audit-h4-drag.py" trace687a-logs.zip trace687a-frames.zip
python3 -IB "$BOOT/render-h4-tour.py" trace687a boot.mp4 --keyguard --paced
python3 -IB "$BOOT/audit-h4-reopen.py" trace686a --compare trace687a --output reopen.mp4
```

The gesture check needs NumPy. It validates the guest commit history
and matches unmarked list edges in the 384 by 512 previews against
the frame before touch. The sampled region excludes status, taskbar and
scroll indicator. Each unambiguous displacement from 100 to 380 ms
is mapped to its crossing time along the recorded gesture. Both times
use the recorder's clock. The estimate includes touch slop and sampling.
It cannot establish physical touch-to-display latency. Each run uses the
median of its six swipe medians. Accepted samples numbered 293, 301 and
97 for 686, 687 and 688 respectively.

Render the videos before archiving the raw folders. The 60 fps tour
buffers by up to one refresh. The comparison aligns the first tap and
holds the latest recorded image through pauses. Neither generates
intermediate frames. All timing comes from the original captures.

## J72t device diagnostic 689

This offline diagnostic substitutes only the 319256-byte ARM64
composer from 686 into the verified 674 device archive and rebuilds
the initrd and digest bindings. Restore refers to resuming an app.
The kernel, system, memory policy and overlays come from the device
parent. Keep the existing boot selection. No physical installation,
reboot, input, GPU, panel or recovery test took place.

```sh
python3 -IB "$BOOT/export-h4-restore.py" build "$ZIP674" "$COMPOSER686" j72t-restore-complete689.zip
python3 -IB "$BOOT/export-h4-restore.py" verify j72t-restore-complete689.zip
```

Two builds matched byte for byte. ZIP size 728813632 bytes, SHA-256
`a5b1f6645eeb47c6d00fe85da8f4059f575bce963ec53eeaff97c51474007da8`.
The offline audit passed all nine files, 1409286144-byte system,
134217728-byte vendor, 21 firmware files, 121 APKs, 23 compressed and
15 standalone APEX packages, and 11854 ELF dependency names. Sixteen
runtime or optional link targets were absent offline. Wrong package
substitution failed before simulated SSH. All 380 cross-profile
substitutions were rejected. A disposable FAT test verified rollback
across four writes and kept its synthetic Omarchy default.

## Graphics VM 690

The standard timing image lacks the isolated graphics probes. This
separate image uses the older 637 test system and the same 686 composer.
Its startup time cannot be used as a speedup for 687 or the iPad.
Run the 637 three-pair tour and retain the stopped VM for these checks.

```sh
python3 -IB "$tool" probe-restore "$VM637/disk1.qcow2" "$VM637/guest.gz" "$COMPOSER686" trial690
python3 -IB "$BOOT/verify-h4-cold-tour.py" "$STOPPED/ram" "$CAPTURE" --profile shift --canvas-map hold --home-composer --transitions --keyboard --probe690
python3 -IB "$BOOT/audit-graphics-services.py" --panel-probes "$STOPPED"
bash "$BOOT/test-h4-host.sh"
```

The combined check matched 715 frames, including 713 directly composed.
The new probe profile permits two additional exact geometries, a raised
opaque taskbar stack and a clipped Home taskbar. The original keyboard
profile still rejects them. Home appeared in 18.84 s, boot completion
with SELinux enforcing was confirmed by 19.18 s, focus by 20.06 s and
the drawer by 22.31 s. All 18 preopt checks passed. The retained logs
showed four background kills, three display reconfiguration warnings
and a broadcast warning. No protected kill, fatal signal or DRM commit
error was identified. Three of six swipes had a gap over 25 ms.

All four graphics checks passed, including PowerVR loading in SPHAL,
Vulkan instance creation, rejection of incorrect pitch, six simulated
memory binding and cleanup pairs, RGBA and BGRA readback through
1536 by 2048, and ordinary-app YUV CPU readback. The VM has no physical
GPU. Memory registration uses a simulator and EGL uses ANGLE/SwiftShader.
Physical acceleration and presentation remain unverified. The WSL test
run passed 624 tests in 36 suites. Four additional gesture tests passed
on the Pi.
