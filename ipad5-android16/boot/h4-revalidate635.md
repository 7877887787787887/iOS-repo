# J72t Android 16 trial 635 and VM experiment 636

The device archive includes the [trial 634 composer](h4-revalidate634.md).
It has passed offline checks. The iPad was unavailable. There was no
device write, restart or observation of the physical screen.

## Device package

Private file under the repository root
`outputs/ipad5-android16/VM-635/j72t-revalidate-complete635.zip`
(728,800,506 bytes). Two builds produced the same SHA-256.

| Item | SHA-256 |
| --- | --- |
| Archive | `11d212e8ae5001542865a962eb3cbc4f7ea8b5bee91c1df56cd1f60bac31fc11` |
| Composer | `4a41211024d820647985171d1207c889027570268017aa205a201e952f0ab6be` |
| Vendor | `9f69a6a3b8aca5838a63645e578eb71a43d576995ef61baddadfabbd927d6117` |
| Bound initrd | `bbb83152bef4012d4b51edf406fe918faa0ddfc191de4c3acc1bce7f96314c81` |

The [trial 633](h4-panel633.md) system image, kernel and J72t device tree
are unchanged. The vendor edit preserves the existing 75 composer blocks.
The exporter checks all other bytes except the ext4 write counter and
verifies the final image digest. It rebinds the trial to the updated image.
The composer requests fresh validation after a failed direct present.
The VM fault drivers and experimental allocator are excluded.

* The nine package files passed verification. Checks covered 118 APKs,
  38 APEX payloads, 19 vendor VINTF fragments, 21 firmware files, 41
  reachable kernel modules, 11,854 ELF dependency references and 5,890
  segment alignments. Sixteen runtime or optional link targets were absent.
* Basic GPU node permissions passed. Per-ioctl filters and live labels
  still need a device check. Raw block-device writes remain denied to
  the graphics allocator.
* The simulated preflight rejected incompatible packages before SSH.
  All 110 cross-profile substitutions failed as expected across 11 profiles.
  A disposable FAT volume retained its synthetic Omarchy default and
  rolled back after faults at each of four writes and final verification.
  The volume passed fsck. The 420-second recovery option cannot guarantee
  a return from early hardware hangs.
* The host run passed 528 Python tests across 34 suites and the native
  checks. See `VM-635/host-635-checked.log`.

## Virtual display evidence

The two-vCPU, 2 GiB ARM64 guest uses a virtual panel and synthetic input.
With an injected validation refusal, the packaged composer reached Home
at 19.02 s. Boot completion under enforcing SELinux was confirmed by
19.31 s, Launcher focus at 20.34 s and the drawer at 21.44 s.
All 22 navigation targets matched. Median time was 1,084.2 ms with
client composition. All 728 successful presents matched virtual display
submissions. No errors remained in the six DRM counters. Three background
kills were recorded without a protected process kill. See
`VM-635/denyd-logs.zip`.

Two Permission Controller records crossed discontiguous 16 KiB pages.
The log reader now checks record headers, identity and payload across
the split. The pressure check confirmed the bound process and active
LMKD monitors on the same saved guest. The optional `--panel-probes`
graphics check requires the two named VM probes, their allocator calls,
matching process identities, success records and clean exits. The
standard check still rejects these extra callers.

## VM-only format experiment

The prior run retained 14 RGBA_10101010 and nine YCBCR_P210 warnings.
The shared descriptor converter could not identify which entry point
produced those warnings. A separate run instrumented the allocator.
Both early and later samples showed ten negative capability checks for
each format, zero allocation attempts for either and no associated client
errors. These observations apply to this run only.

| VM 636 milestone | Time from launch |
| --- | ---: |
| Home visible | 18.36 s |
| Enforcing boot completion confirmed by | 18.70 s |
| Launcher focused | 19.57 s |
| Drawer visible | 21.77 s |

The tour saved 521 previews with no recorder skips. The six Settings
swipes measured 59.84, 51.67, 59.75, 59.75, 59.85 and 59.82 guest
changes per second. The longest measured gap was 33.28 ms. Settings and
Files reported 780 ms and 436 ms to display. No retained DRM errors or
protected kills were seen. The test does not establish a speedup, steady
60 fps, physical PowerVR output or a working J72t touch path.
Preserve `VM-636/formatfilm-logs.zip` and `VM-636/formatfilm-frames.zip`
for review. The published 60 fps clips use the normal trial 634 run.

## Reproduction

Use the original private inputs and fresh output paths. Set BOOT to this
source directory, DEVICE633 to the complete trial 633 archive and HWC634
to `VM-634/retry634.hwc`. Run the mocked preflight with the matching
`boot_reader.py` in the working directory.

```sh
TRIAL635="$OUT/j72t-revalidate-complete635.zip"
python3 -IB "$BOOT/export-h4-revalidate.py" build "$DEVICE633" "$HWC634" "$TRIAL635"
python3 -IB "$BOOT/export-h4-revalidate.py" verify "$TRIAL635"
python3 -IB "$BOOT/audit-h4-package.py" --revalidate-diagnostic "$TRIAL635" "$AOSP/prebuilts"
python3 -IB "$BOOT/test-tablet321-preflight.py" --revalidate-diagnostic "$TABLET321" "$LAUNCH104" "$TRIAL635"
bash "$BOOT/test-h4-host.sh"
```

For the VM experiment use the trial 634 VM vendor and guest inputs,
and the diagnostic allocator saved separately as `VM-635/formats.allocator`.
The allocator SHA-256 is
`08c0c1e9f33018327b3757307eab69faff583d5cbac37f5c553a1cffb556e0a5`.
The regenerated guest and image manifest matched the VM 636 run exactly.

```sh
python3 -IB "$BOOT/h4-vm-pacing.py" formats "$VM634/vendor.img" "$VM634/guest.gz" "$ALLOCATOR" "$OUT/format636"
```
