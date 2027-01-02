# J72t diagnostic image 657

The complete Android 16 trial ZIP now includes the
[656 composer](h4-lift656.md). It uses CPU composition with the previous
Android system and J72t kernel. This archive has only been tested offline.
No physical storage was touched. The iPad panel, touch, charging, PowerVR,
physical boot time and recovery remain unverified.

The private Windows export is
`outputs/ipad5-android16/VM-657/j72t-lift-complete657.zip`.
The full ZIP is 728,811,978 bytes. The small trial657.zip contains only
the seven launch files used in the disposable FAT test. It has no images.

## Verified contents

Two builds produced byte-identical archives. A separate comparison of every
member on Windows against 655 showed changes only to vendor.img, initrd,
images.sha256 and SHA256SUMS. The 1,409,286,144-byte system image, kernel,
device tree, trial arguments and host notice remained identical. The
134,217,728-byte device vendor restores the J72t memory policy and omits
the VM log hook. It retains the existing allocator. The 658 experiment
must stay separate.

The device initrd binds the two images to
`j72t-android-stage-d191ed72-e1a6fa3a`. Data and metadata remain volatile.
The Orchard test entry is `dev-j72t-android-44260bc1`. The 420 s recovery
setting cannot cover a hang before recovery code runs. There is no
permanent installation or change to the default boot entry.

* Offline verification covered all nine files, 121 APKs, 23 compressed
  and 15 ordinary APEX packages, 21 firmware files, 41 reachable kernel
  modules, 11,854 ELF dependency references and 5,890 segment alignments.
  Of 501 symbolic links, 16 refer to optional or runtime targets missing
  offline. Graphics node labels and ioctl access still need live checks.
* The simulated preflight accepted the matching trial. All 182 wrong
  profile substitutions across 14 profiles failed. The live preflight
  tool accepts the new profile, but no real device was contacted.
* The Pi exercised the publication code on a fresh 512 MiB loop-mounted
  FAT32 volume. Rollback after each of four writes and after publication
  passed. The writer preserved a synthetic Omarchy default and rejected
  collisions, the wrong profile and a changed initrd. The unmounted
  volume passed a read-only filesystem check.

## Reproduction

Use the original private 635 archive, 651 system image and 656 VM vendor.
Use new output paths for a repeat. These commands only create and inspect
a local archive.

```sh
python3 -IB "$BOOT/export-h4-lift.py" build "$DEVICE635" "$SYSTEM651" "$VENDOR656" release.zip
python3 -IB "$BOOT/export-h4-lift.py" verify release.zip
python3 -IB "$BOOT/audit-h4-package.py" --lift-diagnostic release.zip "$AOSP/prebuilts"
```

| Artifact | SHA-256 |
| --- | --- |
| ZIP | `a253e9e670a1979ec13dcf120ee6e770058a35d94177b953784809a6c8875788` |
| System image | `d191ed72307f0c5e24a258461c69eb0aa3b360305386c628d8c01ba9566a7b28` |
| Device vendor | `e1a6fa3ad6bccf09cc2d5e1effbdca133b4a9cdca4f6a9c954d2434cd217affa` |
| Composer | `e0def58f344993978cbda96e6db97a4452ae93ceaa851f68067559cfc07068b9` |
| Device initrd | `44260bc11934af58f4d8d69856ecf43e155de3bd833c87bce9dad3da79389f2f` |
| Trial file list | `187ac93da2ac7d957ce752eb956587869c9a8a428d0da8306206d9c70cf41f46` |
