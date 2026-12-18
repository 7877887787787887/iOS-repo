# Alpine RAM boot for iPhone 4S

This build targets the iPhone 4S (`iPhone4,1`, N94/N94AP, Apple A5 S5L8940X, models A1387 and A1431). It combines Alpine 3.25.1 ARMv7 userspace with Orchard's 6.12.0 ARMv7 kernel and a modified N94 device tree. The system starts a BusyBox shell and keeps its filesystem in RAM. Changes disappear on reboot.

## Downloads and status

The [preview release](https://github.com/7877887787787887/iOS-repo/releases/tag/iphone4s-n94-alpine-v0.1.0-preview) contains three bundles with SHA-256 checksums. **Nano and SGX** is the most complete build. The **peripherals** bundle has the earlier hardware diagnostics. The **minimal RAM** bundle is the smallest console image.

The ARMv7 userspace boots in QEMU. The latest bundle passed an interactive nano save, 11 Mesa Softpipe pixel checks, and tests of a virtual framebuffer, sound card, tablet, and Ethernet adapter. See [TESTING.md](TESTING.md) for the coverage and [PERIPHERALS.md](PERIPHERALS.md) for the firmware inputs. A native test on the N94 is pending a working RAM loader.

The [launcher preview](https://github.com/7877887787787887/iOS-repo/releases/tag/iphone4s-n94-alpine-v0.2.0-preview) adds a Windows QEMU launcher and an N94 FIT export. See [LAUNCHER.md](LAUNCHER.md) for both entry points.

| File | Purpose |
| --- | --- |
| `zImage-n94` | ARM Linux kernel from Orchard v0.4.5 |
| `s5l8940x-n94-ram.dtb` | N94 hardware description with the internal flash controller disabled |
| `initramfs-n94.cpio.gz` | Alpine ARMv7 filesystem, PID 1 startup and the `n94-info` command |
| `kernel.config` | Orchard's configuration for the shipped kernel |
| `SHA256SUMS` | File integrity checks |

## Native boot prerequisite

Use an existing, working N94 RAM loader that can pass all three files to Linux. It must use the supplied DTB and set `/chosen/linux,initrd-start` and `/chosen/linux,initrd-end` to the actual initramfs range. Keep `rdinit=/init` and the desired console arguments if the loader replaces `/chosen/bootargs`. This bundle starts at the Linux handoff stage.

The supplied DTB disables the S5L8940X flash controller before the kernel probes it. The init script checks that setting again before starting a shell on N94. The RAM filesystem contains no disk setup, format, or mount step for internal storage. Treat native boot as experimental until the exact bundle reaches a prompt on an iPhone 4S.

If the DWC2 peripheral enumerates, the phone presents a USB CDC ACM serial console. On Windows, look for a new COM port under **Ports (COM & LPT)** and open it at 115200 8N1 with flow control off. Press Enter for the shell and run `n94-info`. The directly attached console grants root access. Append `n94.usb_serial=0` to the kernel arguments to disable it. The kernel also has UART and framebuffer console support. The framebuffer needs the boot environment to initialize scanout, and local input depends on the available hardware drivers.

The first hardware check is the Alpine banner, a working shell over serial, and `n94-info` showing the N94 board and `Internal flash: disabled`. The minimal build ships a console userspace. See [PERIPHERALS.md](PERIPHERALS.md) in the peripheral edition for its additional drivers, tools and firmware inputs. Phone hardware operation requires a native test.

## Rebuild

From the source directory, use Python 3.11 or newer. The builder checks the published SHA-256 hashes for Alpine's minirootfs and Orchard's kernel platform and config, then writes the bundle to `outputs/n94-alpine-ram`. The builder works on Windows without WSL or an ARM compiler.

```powershell
python -m pip install -r requirements.txt
python build.py
```

## Test the userspace in QEMU

Take `boot/vmlinuz-virt` from the Alpine 3.25.1 ARMv7 virtual ISO. QEMU's `virt` machine uses this separate kernel to test the same `initramfs-n94.cpio.gz` shipped in the phone bundle. The test exercises init and the shell on ARMv7. Physical Apple peripherals and the N94 kernel require the phone.

```powershell
qemu-system-arm -machine virt -cpu cortex-a15 -m 512 -nographic -monitor none -nic none -kernel vmlinuz-virt -initrd initramfs-n94.cpio.gz -append "console=ttyAMA0 rdinit=/init quiet"
```

Press Enter at the console prompt, run `n94-info`, and check for Alpine `3.25.1`, `armv7l`, and a RAM root. The guest takes no disk image. Use `poweroff -f` to finish.

## Upstream inputs

- The exact ARMv7 kernel revision is `99fb8b24eb4e4115e962915c5eec28e7015f471d`. The matching source tarball is `kernel-source-apple-armv7.tar.gz` in the release assets. Its SHA-256 is `0d36aef3bc982333133871f48f497c52aa81fc6564781d95d6fea69852573909`. [Orchard v0.4.5](https://github.com/OrchardLinux/orchard/releases/tag/v0.4.5) · [N94 device-tree change](https://github.com/OrchardLinux/linux/pull/383)
- Alpine supplies the ARMv7 minirootfs, BusyBox, and musl. [Alpine ARMv7 releases](https://dl-cdn.alpinelinux.org/alpine/v3.25/releases/armv7/) · [Alpine package sources](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.25-stable)
- The independent N94 Linux project reports physical RAM boots of a different kernel and Alpine userspace. Orchard's iPhone 4S page marks its own build as untested on the model. [N94 Linux hardware status](https://github.com/orhunnx/n94linux) · [Orchard iPhone 4S status](https://orchardlinux.org/devices/iphone-4s/)
