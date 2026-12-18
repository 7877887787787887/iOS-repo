# iPhone 4S Alpine launcher

The [launcher preview release](https://github.com/7877887787787887/iOS-repo/releases/tag/iphone4s-n94-alpine-v0.2.0-preview) contains the Windows launcher toolkit and an N94 U-Boot FIT image. The launcher verifies the kernel, device tree and initramfs against the bundle's SHA-256 manifest before starting QEMU or building a FIT image.

## Launch the virtual console

Extract the launcher toolkit to a directory, then open `Launch-QEMU.cmd`. It uses Python 3 and QEMU for ARM on the host. The Nano + SGX ZIP and Alpine's ARM virtual kernel are included in the toolkit. Press Enter at the Alpine console prompt and use `n94-info` to check the release and RAM root. `poweroff -f` ends the session. The VM runs with its network and disk devices disabled.

To use a specific QEMU installation from a terminal, run the launcher with its path:

```powershell
python launch.py --bundle iphone4s-n94-alpine-nano-sgx.zip qemu --qemu <path-to-qemu-system-arm>
```

The virtual kernel is from the Alpine 3.25.1 ARMv7 virtual ISO. For a different extraction directory, pass its `boot/vmlinuz-virt` with `--kernel`. This mode tests the Alpine userspace on QEMU's `virt` board. [Alpine ARMv7 release directory](https://dl-cdn.alpinelinux.org/alpine/v3.25/releases/armv7/) · [QEMU Arm boards](https://www.qemu.org/docs/master/system/target-arm.html)

## Export a Linux boot image

```powershell
python -m pip install -r requirements.txt
python launch.py --bundle iphone4s-n94-alpine-nano-sgx.zip fit --output iphone4s-n94-alpine.itb
```

The FIT contains the Orchard N94 kernel, the flash-disabled N94 device tree, and the Alpine initramfs as a single image. A FIT-capable boot environment verifies the three embedded SHA-256 hashes and hands the device tree and initramfs to ARM Linux. The export checks the board identifier and the disabled flash setting before it writes the file. [U-Boot FIT documentation](https://docs.u-boot.org/en/latest/usage/fit/howto.html) · [Linux ARM boot protocol](https://docs.kernel.org/arch/arm/booting.html)

The phone requires an already-authorized N94 boot environment compatible with the FIT format, or an authorized environment that accepts the three individual boot files from the original bundle. The export and the launcher start at that handoff. Physical boot on the iPhone and compatibility with Orchard's device launcher are unverified. [Orchard N94 device status](https://orchardlinux.org/devices/iphone-4s/)

## Verification

U-Boot running on QEMU verified the exported N94 FIT and all three embedded SHA-256 hashes. A second FIT built for QEMU's ARM board with the same Alpine initramfs reached the serial shell through U-Boot and shut down cleanly. The release includes both logs and the direct virtual-launch log.
