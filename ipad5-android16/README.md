# Android 16 for the fifth-generation iPad J72t

[J72t status by component](J72T-STATUS.md) ? [Build, NVMe and VM test guide](BUILD-AND-TEST.md) · [Test results, hashes and next steps](TEST-RESULTS.md) · [Boot and recovery experiments](boot/README.md)

This is a development overlay for the cellular iPad6,12 with the TSMC A9. The UI build checks for `apple,j72t` and `apple,s8003` in the device tree. Shared driver filenames containing `j72s` and the kernel's `iPad6,11 Touchscreen` input name are intentional. Do not use this build for J72s.

**Android reached framework boot completion on a physical J72t. A usable Home screen remains unverified on the iPad.** During [trial 82a606a8](TEST-RESULTS.md#usb-service-trial-and-the-j72t-panel), the Pi saw `sys.boot_completed=1` and Launcher3 around 53 seconds from kernel startup. The launcher lacked input focus and graphics buffer imports failed. This evidence applies to the earlier test pair. Current tablet321 validation uses an ARM64 VM.

| Component | Verified scope |
| --- | --- |
| Linux and early Android startup | Orchard Linux ran on the iPad. A physical Android trial mounted read-only system and vendor images, reached Zygote and started System Server. |
| Android Home and interaction | The VM reached Home, accepted input and passed navigation tests. The physical display still needs a successful end-to-end trial. |
| Storage and recovery | Physical trials used temporary writable data and metadata. Some failures returned to Omarchy. Reliable recovery and persistent installation remain unverified. |
| Graphics | The physical GPU passed isolated offscreen tests. The tablet321 vendor image selects SwiftShader with ANGLE. Physical Android acceleration remains unverified. |
| iPadOS app | [J72Check](ipad-app/) is an unsigned file checker. Neither a signed device test nor a direct operating system switch has been demonstrated. |

This directory contains source and host checks. It includes no installable images, device firmware, user data, bootloader or installation procedure. The iPhone project in the parent directory is independent.

The tablet target uses 16 KiB pages, ARM64 with secondary ARM support, a 64-bit primary zygote, the PowerVR Vulkan HAL and a 1536 × 2048 panel at 320 dpi. That corresponds to 768 × 1024 dp before system insets. The product uses low-memory settings and packages product and system extension content in the system image.

The J72t UI product uses Android's ARM64-only startup profile with a single
64-bit Zygote and 64-bit dex2oat. This keeps the app runtime aligned with
the 16 KiB kernel and ARM64 PowerVR driver. Apps requiring 32-bit native
libraries cannot run on this product. Regenerate the build plan after changing
the ABI and verify the rebuilt system and vendor images together.

## DFU detection and offline installer preparation

Run these commands from this directory on Linux with Python 3.11 or newer and
device-tree-compiler installed. The USB check runs on the machine with the USB cable.

```sh
python3 -B -m unittest -v test_j72t_dfu
python3 -B j72t_dfu.py
```

The read-only check accepts one Apple DFU device with CPID 8003 and BDID 12
(hexadecimal). These [device descriptors](https://github.com/libimobiledevice/libirecovery/blob/1.2.1/src/libirecovery.c)
identify the J72t board variant, not a unique tablet. Exit code 1 means detection
failed. Code 3 means matching descriptors were found but installation is unavailable.
The tool never sends a USB command, restores firmware or changes storage.

For a trusted local export containing system.img, vendor.img, init, ui-check.json,
kernel/ and first-stage-inputs/ with their SHA256SUMS manifests, prepare an offline
archive on a filesystem with enough free space for another copy.

```sh
python3 -B j72t_dfu.py --prepare /path/to/export --output /path/to/new-inputs.tar
```

The archive contains private build inputs. Keep it local. Checksums check consistency
and cannot establish authenticity. A successful archive is not flashable. Stock
[Apple secure boot](https://support.apple.com/guide/security/boot-process-for-ipad-and-iphone-devices-secb3000f149/web)
requires signed boot stages. A verified boot path, live device tree, storage mapping
and data protection checks are still missing. No installation is implemented.

### Orchard space check

With a trusted Orchard release tree matching the reviewed v0.4.5 layout module,
run `python3 -I orchard_space.py /path/to/orchard-release < snapshot.json`.
The snapshot uses the JSON output of a read-only `sfdisk --json /dev/nvme0n1`
inspection with a top-level `compatible` array from the same running iPad's
device tree. Keep the snapshot private. Only the partition start, size and type
fields are needed from each partition. No serial numbers are needed.

The check uses the installed Orchard J72t profile and its checksum-pinned
install_layout.py options function. Exit 2 means no eligible free range, 1
means invalid inputs and 0 means Orchard found a free range. This estimates
Orchard Linux space only. Existing Linux replacement options are always excluded.
Free bytes inside an existing filesystem do not count as unallocated sectors.
No output authorizes installation or proves Android would fit.

## Prepare a dedicated Linux workspace

Use an x86-64 Linux AOSP build host. Install the Android build prerequisites, Python 3.10 or later with lxml, GNU Make, a host C compiler with sanitizers, binutils, device-tree-compiler, e2fsprogs, kmod, patch, the kernel build dependencies and the libdrm runtime. Choose a fresh absolute path without whitespace. The scripts patch the two kernel trees and the AOSP checkouts of minigbm, drm_hwcomposer and hardware/interfaces.

From the root of this repository, set the paths and sync AOSP. The manifest for `android-16.0.0_r1` is pinned below.

```bash
set -e
project="$PWD/ipad5-android16"
export J72T_WORK=/absolute/path/to/j72t
aosp="$J72T_WORK/aosp"
device="$aosp/device/apple/j72t-port"
mkdir -p "$aosp"
(
    cd "$aosp"
    repo init -u https://android.googlesource.com/platform/manifest -b android-16.0.0_r1
    test "$(git -C .repo/manifests rev-parse HEAD)" = 2e764235335a27ee8cc8efc16baef4c0f6a5b3fe
    repo sync -c -j4
)
```

Apply the overlay to the pinned [base device port](https://github.com/7877887787787887/ipad5-android-j72t-build). Access to that repository is required. Preserve LF line endings, including in SELinux policy files.

```bash
git -c core.autocrlf=false clone https://github.com/7877887787787887/ipad5-android-j72t-build.git "$device"
git -C "$device" -c core.autocrlf=false checkout --detach 6a0b1a799bd44ab27de3037b977e0e7b7a316d56
cp -a "$project/j72t-ui-product/." "$device/"
(cd "$device" && python3 -B -m unittest discover -s scripts)
```

## Build the kernel candidate

Extract two independent, clean copies of the [Orchard v0.3.8 Apple 16 KiB kernel source](https://github.com/OrchardLinux/orchard/releases/download/v0.3.8/kernel-source-apple-16k.tar.gz) with the kernel Makefile directly under `$J72T_WORK/kernel-source` and `$J72T_WORK/kernel-android-source`. The source archive used here had SHA-256 `2f4c537bbe415c4c44eb6a660ced546bab66e87c6b07a72a282996c0fb1512a7`.

Supply the matching original J72t `candidate.config` and `s8003-j72t.dtb` under `$J72T_WORK/kernel`. The first pass generates `kernel-storage-build/.config`. The Android pass derives its own configuration, checks selected objects and compares the rebuilt device tree with the original.

```bash
bash "$project/kernel/build-storage-kernel.sh"
bash "$project/kernel/build-storage-kernel.sh" --android
python3 -B "$project/kernel/check-android-objects.py"
python3 -B "$project/test-j72t-touch.py"
bash "$project/kernel/build-storage-kernel.sh" --android --full
```

The full build prints a unique staging directory under `$J72T_WORK/j72t-storage-*`. Use that exact directory below. Review `android-kconfig.json` for differences from the Android 6.12 reference. A successful device configuration check does not certify Android compatibility.

The full Android kernel stage checks the imported symbol versions of the NVMe and vendor modules against that build's `Module.symvers` and records counts in `module-versions.json`. This requires the 16 KiB ARM64 configuration with basic module versioning. Run `python3 -B "$project/kernel/test-module-versions.py"` with Clang on the host to exercise the checker on synthetic ARM64 objects. A match still requires a real module load test.

The included kernel patches adapt code from [Android Common Kernel](https://android.googlesource.com/kernel/common/+/2b61eb911346e930d0453e4b405b52f6c17df1f1/) and the [J72t ADBE patch](https://github.com/7877887787787887/ipad5-android/blob/dcd07c1514b9c906756353cdb07f202fe5badfde/android-stage/adbe-argb-primary.patch). Retain the upstream copyright and license notices. Patch regeneration is separate from building.

## Build and inspect Android

### Optional desktop product

Use the same board inputs as the tablet build below. Select the desktop product in a separate output directory after the tablet build finishes. Both products share the AOSP source tree and driver staging paths.

```bash
export OUT_DIR=out-j72t-desktop
export J72S_FIRST_STAGE_OUTPUT_DIR="$J72T_WORK/first-stage-desktop"
bash "$device/scripts/build-j72t-vendor.sh" --desktop "$aosp" "$candidate/kernel" "$firmware" "$vulkan"
python3 -B "$project/check-j72t-ui.py" --desktop --plan "$aosp/$OUT_DIR"
python3 -B "$project/check-j72t-ui.py" --desktop --images "$aosp/$OUT_DIR/target/product/j72t-port"
```

The J72t desktop profile opts into AOSP desktop sessions on the internal display, drag-to-maximize, split screen, freeform windows and picture-in-picture. It keeps Launcher3 Quickstep and SystemUI. It disables the framework low-RAM flag to allow multi-window, keeps the existing app heap limits and requests at most two active desktop tasks. The default tablet product retains low-RAM mode. Test taskbar visibility, keyboard and mouse input, app resizing, memory pressure and returning to fullscreen on a booted device. External display support and Android GPU acceleration remain unverified.

### Low-memory tablet product

The J72t audio controller uses NCO clock channel 2. The UI build stages the Orchard `clk-apple-nco.ko` driver from the matching kernel archive and loads it before the MCA audio driver. Keep the new modules separate from any existing baseline inputs.

Provide a locally sourced Orchard J72t firmware cache accepted by the base port's `scripts/stage_j72s_firmware.py` and a vendor Vulkan directory from its `scripts/build-android-gpu.sh`. The latter must contain the matching `Android.bp` and `vulkan.j72s.so`. Set the three example paths to those inputs and the kernel stage.

```bash
candidate="$J72T_WORK/j72t-storage-XXXXXXXX"
firmware="$J72T_WORK/inputs/firmware"
vulkan="$J72T_WORK/inputs/vulkan"
export J72T_SEPARATE_MODULES=1
export OUT_DIR=out-j72t J72T_BUILD_JOBS=4 NINJA_HIGHMEM_NUM_JOBS=1
export J72S_FIRST_STAGE_OUTPUT_DIR="$J72T_WORK/first-stage"
bash "$device/scripts/build-j72t-vendor.sh" --ui "$aosp" "$candidate/kernel" "$firmware" "$vulkan"
python3 -B "$project/test-j72t-audio.py"
bash "$project/test-adbe-layers.sh"
bash "$project/build-display-probe.sh"
python3 -B "$project/test-j72t-ui.py"
python3 -B "$project/check-j72t-ui.py" --plan "$aosp/$OUT_DIR"
python3 -B "$project/check-j72t-ui.py" --images "$aosp/$OUT_DIR/target/product/j72t-port"
```

The build selects `j72t_ui-aosp_current-userdebug`, requests first-stage init and both raw ext4 images, and checks the filesystems and UI components. The separate image checker reads the image contents with debugfs. The fixture test deliberately corrupts temporary files. The touch and display host tests use synthetic inputs. None of these commands contacts the iPad.

## Check the keystore prerequisites

Run `python3 -B "$project/test-j72t-services.py"` for synthetic inventory tests. With the product output directory in `out="$aosp/$OUT_DIR/target/product/j72t-port"`, run `python3 -B "$project/check-j72t-services.py" --plan "$out"` to list possible provider files. The plan deliberately returns exit code 2 because filenames alone are inconclusive. Run this separately from a build shell using `set -e`.

Once both images exist, run `python3 -B "$project/check-j72t-services.py" --images "$out"`. This checks system clients and default KeyMint and Gatekeeper AIDL declarations in the main vendor manifest and its XML fragments. It reports legacy Keymaster separately. The check excludes ODM, SKU overrides and manifests inside APEX packages. A zero exit status still requires runtime validation of service registration, device-backed protection and successful startup.

## Check charging after Android starts

Run `python3 -B "$project/test-j72t-charging.py"` for offline tests. After Android boots, use `python3 -B "$project/check-j72t-charging.py" --serial "$serial"` with an authorized ADB serial. The check reads the product, board, battery gauge, Lightning source and Android BatteryService. It never sets current limits or changes battery state. Device tree and power supply files must be readable from the Android shell.

The default four readings span at least 90 seconds. Exit code 0 requires consistent reports, positive battery current and an increase in stored charge. Code 2 means charging was unconfirmed, including when full or when the counter has not yet advanced. Code 1 indicates a read or verification error. A mismatch during a plug change may reflect sample timing.

## Remaining device work

Validate the boot handoff, NVMe initialization and host memory buffer, partition mapping, encrypted data mounts and a device-bound KeyMint provider before attempting a persistent installation. An earlier VM test stopped at Keystore2. Physical tests under Orchard Linux established GPU readback and PCM submission. Wi-Fi had packet loss. Android still needs a full boot, hardware rendering, physical touch, audio playback and capture, networking, charging and suspend/resume tests. Preserve the existing device installation and data.
