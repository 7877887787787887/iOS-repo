# J72t tile compositor diagnostic 708

This is an offline diagnostic package for the cellular iPad 5. Keep the
host-only marker and the 420 second recovery setting. The package was
never installed or booted on the iPad during this check.

## Contents and checks

Two builds produced the same 728,815,307 byte ZIP. The only change to the
vendor filesystem payload from 694 is the ARM64 HWC3 service used in
[699](h4-scroll699.md). It can reuse unchanged opaque tiles and release
inputs after the copy. The trial initramfs and two checksum lists bind
the new vendor image. The kernel, device tree, required arguments, host
marker and system image retain their original hashes. This excludes the
experimental Settings app, VM log policy and [705 and 707 timing
changes](h4-travel707.md).

| File | SHA-256 |
| --- | --- |
| j72t-scroll-tiles-complete708.zip | `eed5888a2d8b567fa9df03f19e76e48e10977376d25bfe733e48ce035046a6e0` |
| system.img | `49fc096991deee54b9dbeea593fa2df76c930eb57c8c70d22639ed8518c7b690` |
| vendor.img | `14817490cd04371a41b212748f47ba158bbea18b2b5963920105913a9f2f9a9d` |
| ARM64 composer | `58cadc4d677d0b22dc4ccf2c709f3e33d75fb92cac7777f45d7ae380dfd2edad` |

The offline audit checked all nine files, signatures on 121 APKs and
38 APEX packages, 21 firmware files, 41 reachable modules, audio paths
and 11,854 ELF dependency references. Out of 501 guest links, 485 resolved
offline. The audit prints the 16 known optional or runtime links and
their first missing path. A changed target still fails validation.

## Display handoff

The packaged tree must have a disabled, unpopulated framebuffer. The
Orchard boot path must provide a live one. Preflight checks the captured
tree before staging. It requires one active 1536 by 2048 framebuffer with
6144 byte rows, the expected format, a 64 byte aligned address, sufficient
space and no overlap with the 18 MiB NVMe buffer. Both direct and reserved
descriptions passed in synthetic fixtures. All 23 invalid controls were
rejected. These checks cannot establish a running display pipeline,
advancing frame counter, actual touch orientation or safe NVMe handoff.

## Results and reproduction

The Pi 5 ARM64 pixel test exercised three independent output buffers and
a splash overwrite. Median draw time over 25 synthetic scrolling panels
was 4.630 ms for the reference and 2.523 ms with tile reuse. A separate
scaled draw took 20.976 ms. This measures CPU drawing alone. Physical
presentation, input latency and PowerVR acceleration remain unverified.

675 host tests in 38 groups passed. The mock preflight rejected an
unpopulated display. All 462 wrong substitutions across 22 profiles were
rejected. A disposable FAT image passed rollback after each of four
writes and after publication. Its synthetic Omarchy default survived,
and the unmounted image passed fsck. Real recovery remains untested.

Use the private 694 ZIP, the 699 ARM64 executable and Android prebuilts.
Run from the boot directory in Linux. The last step uses the extracted
template from the verified archive.

```sh
python3 -IB export-h4-scroll-tiles.py build "$ZIP694" "$COMPOSER699" release.zip
python3 -IB export-h4-scroll-tiles.py verify release.zip
python3 -IB audit-h4-package.py --scroll-tiles-diagnostic release.zip "$AOSP/prebuilts"
python3 -IB test-h4-display-tree.py "$TRIAL/s8003-j72t.dtb"
```
