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

For an already assembled two-argument trial, the desktop can do the final step
without transferring the images to the Pi. Run the following with Python 3.11+
from this directory. Use the independently recorded initrd SHA-256 from the
original Pi build. The test uses the local kernel directory containing the
matching NVMe overlay, temporary synthetic images and a libarchive tar reader.

    python3 test-bind-export.py TRIAL KERNEL_DIRECTORY TRUSTED_INITRD_SHA256
    python3 bind-export.py TRIAL TRUSTED_INITRD_SHA256 VERIFIED_EXPORT NEW_OUTPUT

The binder relies on the build pipeline's completed filesystem and UI checks.
It verifies the exported checksums and board, requires the identical init and
storage inputs, then inserts the image digests into the newc archive. If the
init changed, rebuild the trial. The output remains host-only. Keep the image
files in the verified export. The manifest proves consistency, not authenticity.

### Optional software service experiment

For disposable startup testing only, AOSP includes software Gatekeeper and
KeyMint reference packages. They lack hardware isolation. Keep this trial
separate from the base vendor image. Never use real credentials, accounts,
production keys or persistent user data. No install or activation is performed.

With the J72t userdebug build configured and its original images exported,
use the existing AOSP build environment and the same OUT_DIR. Build only the
two intermediate targets so they stay out of the product vendor directory.
From the AOSP root, with project pointing to this repository's ipad5-android16
directory and J72T_WORK set to the AOSP parent directory, run

    targets=()
    for module in com.android.hardware.gatekeeper.nonsecure com.android.hardware.keymint.rust_nonsecure; do
        targets+=("$OUT_DIR/target/product/j72t-port/obj/ETC/${module}_intermediates/$module.apex")
    done
    m -j6 "${targets[@]}"
    bash "$project/build-reference-vendor.sh"

The builder copies the vendor staging directory and uses AOSP build_image
with the existing file list plus the two packages. It verifies the embedded
APEX digests, SELinux labels and filesystem. The reference checker also reads
the service manifests inside those packages. The older static services checker
only examines loose VINTF fragments and cannot confirm services inside APEXes.
Repeat the image checks and first-stage preparation on this new pair before
binding a separate host-only candidate. Runtime APEX activation, service
registration and Android boot remain unverified.

The intended path uses rdinit to check the live board and a nonzero NVMe HMB,
load both storage modules, check the Linux partition, require a clean filesystem,
set read-only block flags and bind the images to read-only loop devices. The
inspect mode stops after identity checks. It does not exercise loading modules,
mounting, write protection or Android startup.

The first-stage trial uses a fresh 384 MiB ext4 data filesystem on loop2
and a 32 MiB metadata filesystem on loop3. Both use sparse RAM backing.
All changes disappear on reboot. The 432 MiB tmpfs ceiling limits their combined
backing storage, and actual memory use grows with writes. Do not use this
experimental build for real accounts or personal data.

The builder needs Python 3.11+, e2fsprogs, cpio, binutils and fdtget on the Pi.
For a hardware storage test, use the extracted templates and restore-volatile
script alongside pkg/bin/busybox in a private directory on the J72t under
Orchard. Run test-orchard-loop.sh there as root with loops 0–3 and 7 free.
The test uses a private mount namespace and temporary images under /tmp on
tmpfs. It checks synthetic system/vendor markers and real template writes
after remount. It does not run Android init or use the NVMe partition.

Still required before use are validation of the loader's runtime DT fixups,
verification of storage protections, Android first-stage device discovery,
Android access to the temporary filesystems, security providers and a recovery path.
The arguments file contains only the trial-specific additions. It is not a complete
boot configuration. No successful Android boot has been demonstrated.
