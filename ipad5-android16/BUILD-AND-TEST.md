# Building and checking the J72t Android 16 port

This is the source and test record for the experimental iPad6,12 target, J72tAP on S8003. The primary product is the low-memory tablet. No successful Android boot on this iPad has been demonstrated. Keep iPadOS and the existing Orchard installation intact.

## Source map

| Directory | Purpose |
|---|---|
| build-tools | Android source sync, local compilation, product verification and build timing |
| j72t-ui-product | AOSP overlay for the base device port, fstab, memory, audio, services, tablet and desktop profiles |
| kernel | Android kernel configuration, storage and service patches, pinned source retrieval, module and object checks |
| boot | First-stage init preparation, image and ramdisk binding, RAM-backed data, return experiments and QEMU launch |
| vm | Local ARM64 guest console and screen diagnostics, Android log decoding and resource mapping tests |
| gpu-probes and orchard-probes | GPU, battery, charging, sensor, audio, network, camera and sleep experiments |
| Repository workflows | Independent checks, kernel build and graphics jobs |

The Android tree is selected by `android-16.0.0_r1` and manifest revision `2e764235335a27ee8cc8efc16baef4c0f6a5b3fe`. Keep AOSP, Orchard sources and your local firmware outside this checkout. The scripts use the real product build outputs. A clean checkout alone cannot manufacture the private inputs. See the [product guide](README.md) and [startup and VM notes](boot/README.md) for the underlying port, package requirements and test commands.

## Host workflow

Use Linux or WSL with a case-sensitive filesystem, Python 3.11+, Git, repo, cpio, e2fsprogs, device-tree-compiler and the AOSP build dependencies. QEMU experiments use an ARM64 system emulator with VirtIO GPU, the matching 16 KiB-page guest kernel and software rendering. Prefer separate fresh output directories. The normal working tree contains no generated firmware or images.

1. Set `J72T_WORK` to an absolute Linux build directory. Set `J72T_VALIDATION_DIR` to the base port's validation directory. Run `bash build-tools/sync-android16.sh` from this directory. This populates the large external AOSP checkout and checks its manifest.
2. For a fresh workspace use `prepare-android16.sh` with the trusted base device source tar, absolute product overlay directory, kernel ZIP and private inputs ZIP. Provide their trusted archive digests through `J72T_KERNEL_SHA256` and `J72T_INPUTS_SHA256`. Preparation writes the device staging tree. Keep uncommitted device changes elsewhere.
3. Use the kernel and product instructions in the product guide. For the retained WSL layout, `build-tools/build-android16-local.sh` takes a private output directory and the absolute path to the product vendor builder. Use `J72T_BUILD_JOBS` to control worker count. Timing scripts sample Ninja logs. These estimates depend on the current build graph.
4. For a separate storage kernel, set `J72T_KERNEL_CANDIDATE` to its directory with kernel and vendor-modules subdirectories. Run `python3 -B build-tools/check-j72t-storage.py --validation "$J72T_VALIDATION_DIR" --candidate "$J72T_KERNEL_CANDIDATE" --vendor-image "$pair/vendor.img"`. Omit live mode for host-only validation. This checks the packaged modules, embedded configuration and storage inputs. Only a real running device can confirm the effective tree, memory allocations and disk protection.
5. Run the UI, service-package and ext4 checks described in the startup notes. Rebuild and bind the trial with fresh image digests after any image change. A manifest validates file consistency. It does not establish a trusted boot chain.

For the separate diagnostic kernel build, retain the ARM64 16 KiB QEMU configuration, set SERIAL_AMBA_PL011 and SERIAL_AMBA_PL011_CONSOLE, and use the r547379 Clang toolchain with `make ARCH=arm64 LLVM=1 O="$out" olddefconfig` followed by `make ARCH=arm64 LLVM=1 O="$out" -j5 Image`. Use a dedicated output directory. This serial kernel is for isolated loader tests only.

## J72t driver update for the next native kernel

The current startup ZIP and the existing CI job use the earlier kernel.
The Pi's cached apple-16k component is associated with the December 18
Orchard development recipe. Its kernel lock names
[e136b3f](https://github.com/OrchardLinux/linux/commit/e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df).
The recipe establishes a source candidate. The installed tablet kernel
and its live device tree still need comparison.

On Linux with Python 3.11+, Git and GNU tar, run from this directory.
Use a private working directory outside this repository. The compressed
source takes about 259 MiB. Allow several GiB for extraction.

```sh
revision=e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df
work=$(mktemp -d)
curl -fL "https://codeload.github.com/OrchardLinux/linux/tar.gz/$revision" -o "$work/source.tar.gz"
python3 -B boot/prepare-orchard-drivers.py --archive "$work/source.tar.gz" \
    --netfilter-reference "$J72T_WORK/orchard-v038-apple-16k.tar.gz" --output "$work/candidate"
```

Use the original v0.3.8 archive linked in README.md as the Netfilter reference.
The development archive duplicates ten uppercase target files into their
lowercase match paths. Preparation verifies both archives and restores only
these six headers and four C sources on a case-sensitive filesystem.

This creates a patched source tree in `candidate/src`, an initial
`candidate/build/.config` and a revision record. It checks the archive,
four patch digests, baseline configuration and original display source.
The display change is specific to the J72t A9 non-full-layer primary
plane. It retains the overlay formats and the other boards' paths.
The seed enables the A9 memory cache, PMIC ADC, hardware monitoring and
CPU and GPU cooling. The GPU operating points and temperature thresholds
come from Orchard's board sources. No fixed clock or voltage is requested.

When resuming compilation, first resolve the configuration with the Android
LLVM toolchain. From the same directory and shell, use a unique release
suffix for this experimental kernel and all of its modules.

```sh
src="$work/candidate/src"
out="$work/candidate/build"
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
make -C "$src" O="$out" olddefconfig
python3 -B boot/prepare-orchard-drivers.py --check-config "$out/.config"
make -C "$src" O="$out" DTC_FLAGS=-@ apple/s8003-j72t.dtb
```

Compare the generated J72t tree with the published board tree before
building a full kernel. Confirm PCIe mappings, the NVMe reservation,
thermal zones, charger properties and GPU operating points. Preserve
the loader's runtime fixups. A new kernel requires a matching module set,
vendor image and initrd, and a new recovery validation. Existing archive
pins, timer and module checks remain bound to their earlier inputs.
Keep the candidate separate from all installed boot entries.

### Package the matching native drivers

After validating the new device tree and compiling `Image.gz` and
`modules` with the same settings, stage the modules in a new private
directory on the Linux build host. This requires kmod (including depmod
and modinfo), fdtget and the trusted base device scripts. The packager
compares module bytes before Android strips debug data. Keep the
module install unstripped and the output directory separate from the
installed module tree.

```sh
device="$J72T_WORK/aosp/device/apple/j72t-port"
installed=$(mktemp -d "$work/installed-XXXXXXXX")
make -C "$src" O="$out" DTC_FLAGS=-@ INSTALL_MOD_PATH="$installed" INSTALL_MOD_STRIP= modules_install
depmod -b "$installed" "$(cat "$out/include/config/kernel.release")"
export J72T_KERNEL_BUILD="$out"
export J72T_KERNEL_CANDIDATE="$work/native-package"
python3 -B build-tools/package-native-kernel.py --build "$out" \
    --installed "$installed" --scripts "$device/scripts" --output "$J72T_KERNEL_CANDIDATE"
python3 -B build-tools/check-j72t-storage.py --validation "$J72T_VALIDATION_DIR" \
    --candidate "$J72T_KERNEL_CANDIDATE" --kernel-build "$out"
```

For a separate trial kernel after packaging, run
`bash boot/build-timed-kernel.sh "$J72T_WORK" "$work/candidate"`.
This checks the tested configuration, reboot source and board DTB and
builds in a private mount namespace. It leaves the base kernel untouched.
The timer requires a functioning kernel and a preloaded return image.

The new package path requires release `7.3.0-rc1-j72t-android-dev16k`.
It creates `kernel/`, `early/`, `vendor-modules/` and `driver-check.json`.
Use the product guide's separate module staging with
`J72T_SEPARATE_MODULES=1` and this package's `kernel/` as the input.
Keep both exported paths set for `build-tools/verify-vendor-drivers.sh`
when checking the rebuilt vendor image. The older CI bundle targets a
different release and retains its original fixed module inventory.

If the native j72t_ui AOSP staging tree, host tools, system image and
verified first-stage init already exist and only the modules changed,
run `bash build-tools/repack-native-vendor.sh "$work/vendor-trial"`.
Set J72T_WORK, J72T_VALIDATION_DIR, J72T_KERNEL_BUILD and
J72T_KERNEL_CANDIDATE to absolute paths first. Use a new private output
directory outside AOSP. The script copies the vendor tree, regenerates
module indexes, rebuilds ext4 with the existing AOSP file contexts,
checks the packaged modules and stages unbound first-stage inputs.
It does not create a launchable ramdisk or modify the original images.

To repeat the packaging regression test on the previous Android build,
run `build-tools/test-native-kernel.py` with Python 3.11+, the same
`--scripts` option, and `--build` and `--installed` pointing to the
previous 7.3.0-rc1 build and its unstripped module installation. The test
uses a temporary directory and never runs make or loads any driver.

### Check native firmware, graphics and SELinux

Run on raw ext4 images with Python 3.11+ and `dissect.extfs` (tested
with 3.15). Use the `devices/j72t/firmware.json` file from the
`dev-20261218.1608` Orchard recipe. The check pins that manifest by
digest. It reads both images without mounting them. Keep the images,
recipe and extracted policy private.

```sh
private=$(mktemp -d)
python3 -B build-tools/check-native-firmware.py images \
    --system "$pair/system.img" --vendor "$pair/vendor.img" \
    --recipe "$orchard/devices/j72t/firmware.json" --policy-out "$private/vendor.policy"
python3 -B build-tools/test-native-loads.py "$pair/vendor.img"
```

Use the printed policy SHA-256 as `policy_digest`. The second command
needs the SETools Python bindings (tested with Debian python3-setools
4.4.1). It queries the binary policy offline and leaves the host policy
untouched.

```sh
python3 -B build-tools/check-native-firmware.py policy "$private/vendor.policy" \
    --sha256 "$policy_digest"
```

The first command checks packaged inputs including the firmware
symlink, device-specific files and labels, graphics libraries, module
startup service and Android policy mapping digest pairs. The second
checks selected SELinux allow rules. Neither command validates actual
driver initialization, hardware-specific ioctl behavior, Android's choice
of policy at startup or a rendered frame. Continue to run the kernel and
module checks separately.

## VM diagnostics

To inspect saved logs without starting QEMU, run the following from the
private directory of a single VM run. Keep different boots separate.

    python3 -B "$tools/watch-preview.py" --replay logcat.preview*

The watcher orders events by log sequence and removes duplicates across
samples. The home timeline measures offsets from the latest home request.
`keyguard-setup=true` means SystemUI requested the lock screen during
initialization. A keyguard sleep token can change the foreground process
state while the screen remains on. A taskbar creation request alone cannot
confirm the launcher drew a frame. Compare the launcher display event,
screen captures and response to input.

The separate system server timeline uses the PID named by Zygote when it
reports an exit. Its time offsets are measured from each power manager
sleep request. Hardware suspend requires separate evidence. Missing events can reflect gaps
in the samples. Verify the launcher frame and responsiveness again after
wake before treating sleep as working.

Run the VM launcher from the AOSP root following the startup notes. Use a new private VM directory per trial. In that directory set `tools` to the absolute path of the vm source folder and build the log parser with `g++ -O2 "$tools/decode.cc" -lzstd -o decode`. It needs the zstd development headers.

1. Run `python3 -B "$tools/watch-preview.py"` and `python3 -B "$tools/capture.py"` in separate terminals. Capture is passive by default and expects a 1536 × 2048 framebuffer. The log watcher continues for up to 22 samples even when Android reports a displayed launcher window. Check for a later server or renderer crash.
2. Run `python3 -B "$tools/check-overlays.py"` between samples. It reads the local `vm-profile` marker and expects three mappings for `previews-off`, four for `startup-previews-off` and five for `home-trial`. Use `--profile` for a trial without a marker. A missing mapping makes the command exit unsuccessfully. Guest memory can contain stale records. Confirm actual timing with the logs and captured frames.
3. For a separate input trial, `capture.py --keep-awake` sends a Shift tap while Android appears awake. The lock screen can ignore these events. With `--wake-once`, the recorder can attempt one virtual power press after a logged timeout and two black frames. Use neither flag for the passive timing test.

Run `python3 -B "$tools/test-display.py"` to exercise the parser and observation logic offline. It uses synthetic data and never connects to QEMU.

These diagnostics assume the isolated 6 GiB QEMU guest with no network or host disks. They use its private monitor socket and short-lived local scratch files in RAM. Logs and frames are sensitive. Do not commit them. Keep the diagnostic directory out of the checkout.

## Orchard probes

Use a dedicated private `J72T_PROBE_DIR` for probe outputs. The native probes require the matching base port sources and an ARM64 cross compiler. Review each experiment before use on hardware. Some temporarily switch services or radio state, the Wi-Fi performance script changes a saved connection, and the isolated sleep probe requests suspend. None is needed to build Android. Tests under Orchard cannot establish the corresponding Android HAL works.

## Windows log monitor

Use `build-tools/watch-build.ps1 -Once -LogRoot <private-directory> -LogPrefix <run-name> -Mode full` to read existing logs. The script looks for the prefix with `.stdout.log` and `.stderr.log` suffixes and writes a local status JSON next to the logs. Keep that file private. The `direct` and `resume` modes recognize incremental builds. Set `-Baseline` to the original Ninja task count for the same graph. The default of 171284 belongs to one historical build. The estimate becomes unreliable after a graph change. The process check looks for a matching Windows WSL launcher and can miss jobs started inside Linux. The monitor never starts a build or a VM.

See [test results](TEST-RESULTS.md) for the exact distinction between the private hardware image pair and the modified guest images.

## Publishing changes

The working PC uses a repository-local post-commit hook on `codex/j72t-android16`. It checks the outgoing commit history using `build-tools/sync-commits.py` and pushes only fast-forward updates to this project's GitHub branch. It never stages files. Only reviewed source belongs in a public commit. Automatic screening is a backstop and cannot catch every secret. Review failures, network issues or a diverged remote leave commits local. To retry, run `python3 -I ipad5-android16/build-tools/sync-commits.py` from the repository root. The hook is local to this checkout and can be disabled by renaming its post-commit file. No credentials are stored in the hook.
