# J72t first-stage trial

This is an unbooted experiment for one S8003 iPad. Keep its storage identifier and
artifacts private. The scripts do not install a boot menu entry. Do not replace the
Omarchy entry, the Apple filesystem or the current device tree with this output.

On the ARM64 Pi, run `bash build-trial.sh INPUTS NEW_OUTPUT` for an assembly test.
The inputs are the local kernel Image.gz, s8003-j72t.dtb, j72t-internal-nvme-overlay.tar.gz,
the AOSP product's ramdisk/init copied as init, and the Debian bookworm ARM64
busybox-static executable at pkg/bin/busybox. The local omarchy.uuid.sha256
contains the SHA-256 of the 16 binary ext4 UUID bytes of the verified Linux
partition. This check identifies the partition and does not authenticate the device.
The two-argument build deliberately omits the image manifest and marks the
result INCOMPLETE. The preinit script stops before loading modules in that case.

A third argument selects a verified local Android export containing the kernel,
init, system.img, vendor.img and first-stage-inputs metadata. The builder checks
these against the manifest and the pinned kernel inputs before embedding image
digests. Android image files would need to reside in the j72t-android directory
at the root of the Linux filesystem. The builder does not put them there.

The intended path uses rdinit to check the live board and a nonzero NVMe HMB,
load both storage modules, check the Linux partition, require a clean filesystem,
set read-only block flags and bind the images to read-only loop devices. The
inspect mode stops after identity checks. It does not exercise loading modules,
mounting, write protection or Android startup.

Still required before use are validation of the loader's runtime DT fixups,
verification of storage protections, Android first-stage device discovery,
writable Android data and metadata, security providers and a recovery path.
The arguments file contains only the trial-specific additions. It is not a complete
boot configuration. No successful Android boot has been demonstrated.
