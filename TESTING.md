# Testing the iPhone 4S Alpine image

QEMU's ARM `virt` machine can run the ARMv7 initramfs with Alpine's matching `vmlinuz-virt` kernel. Its virtual display, tablet, sound, and network devices exercise the Linux userspace interfaces. The classic-device QEMU-iOS fork lists iPhone 4 and iPhone 5 hardware, with no Apple A5 N94 machine in its published device table. [QEMU Arm machines](https://www.qemu.org/docs/master/system/target-arm.html) · [QEMU-iOS device table](https://github.com/samhenrigold/qemu-ios)

| Check | In emulation | On the phone |
| --- | --- | --- |
| Shell and editor | Boot to the serial shell. Run `nano /tmp/check.txt`, write a line, save, exit, and read it back. | Repeat over the native USB serial console. |
| Display and input | A virtual 640 × 960 framebuffer can run `n94-hw display`. A virtual tablet can exercise the `evtest` command in `n94-hw touch`. | Check the physical screen for color bars. Initialize the touchscreen with the matched firmware, then tap and drag while watching for input events. |
| GPU | `n94-gpu software` runs the Mesa EGL/GLES triangle and pixel checks with Softpipe. | `n94-gpu info` checks the SGX render node. `n94-gpu render` checks pixel readback and verifies that Mesa reports the SGX543 renderer. It requires the N94 firmware pair. |
| Audio | A virtual ALSA device can play a fixture through QEMU's WAV backend. | Check `n94-hw audio` for an ALSA card once the N94 sound path is available. |
| Network | A VM with virtual Ethernet can exchange data with a local fixture. | Check that `iw dev` reports an interface and that `n94-hw wifi-scan INTERFACE` can see an access point. |
| Battery, charging, Bluetooth and camera | The included tools can be started without the target peripherals. | Use `n94-hw power` and `n94-hw camera` to inspect the devices once their board support is available. |

The first native milestone is a USB serial shell on the actual `iPhone4,1`, with `n94-info` showing `Internal flash: disabled`. The kernel, N94 DTB, and initramfs need a working RAM loader that can pass the three files to Linux. Orchard lists N94 as a supported build target and describes its own iPhone 4S hardware test as pending. Independent N94 Linux work reports a physical Alpine RAM boot on a different kernel. [Orchard iPhone 4S status](https://orchardlinux.org/devices/iphone-4s/) · [Independent N94 Linux hardware results](https://github.com/orhunnx/n94linux)

The ZIP's `verification` folder records the emulated results. Use the files listed in `SHA256SUMS` together so the kernel, device tree, and userspace come from the same build.
