# iPhone 4S Alpine peripheral edition

This edition keeps the N94 RAM-only boot contract from [README.md](README.md). The kernel and device tree come from the same verified Orchard release. The expanded initramfs adds the relevant kernel modules, GNU nano, a touchscreen firmware loader and the Cascadia Mesa userspace for PowerVR SGX543. Use `nano FILE` at the shell. `EDITOR` and `VISUAL` point to nano when the editor is present.

| Hardware | Included in this build | Phone test and prerequisites |
| --- | --- | --- |
| Display | N94 framebuffer, framebuffer console, and 640 × 960 color bars | `n94-hw display` checks the framebuffer's size, depth and pitch before drawing. The loader must leave the panel scanout initialized. |
| Touch | `apple-z2` and its dependencies, `z2-boot` compiled for ARMv7, and `evtest` | `n94-hw touch-start` requires an N94 firmware personality and the attached panel's calibration. After initialization, `n94-hw touch` shows input events. |
| Wi-Fi | `brcmfmac` USB driver and dependencies, regulatory database, `iw` and `wpa_supplicant` | The BCM4330B2 firmware needs NVRAM for the exact radio module. After Linux reports an interface, `n94-hw wifi-scan INTERFACE` brings up that interface and scans. |
| Battery and charging | Built-in HDQ battery-gauge driver and telemetry via `n94-hw power` | Battery telemetry needs a native check. The D1881 charging backend is absent from the shipped Orchard kernel; charging control is pending. |
| Audio | Built-in Apple ASoC and CS42L63 drivers, plus ALSA tools | `n94-hw audio` lists playback devices. The published N94 device tree has the codec disabled and lacks the N94 sound path, so the speaker and microphone still need a board driver integration. |
| Bluetooth | HCI UART and Broadcom dependencies, plus BlueZ tools | The published board tree leaves the Bluetooth UART disabled. N94 radio power sequencing and a matching patchram are pending. |
| GPU | Built-in SGX kernel driver, isolated Mesa 26.1.8 with the Cascadia Gallium SGX driver, and `n94-gpu` | `n94-gpu info` probes the render node. `n94-gpu render` requires the N94 GPU microkernel and 3D event program and checks that Mesa selected SGX543. `n94-gpu software` exercises the fallback in a VM. |
| Camera | H4 ISP module with dependencies and V4L2 tools | The camera needs an N94 ISP description, sensor setup, and firmware. |
| Internal storage | Flash controller disabled in the same N94 device tree | RAM-only. Persistent NAND and dual boot remain outstanding. |

Use `n94-hw status` for the device list and `dmesg` for kernel probe and firmware errors. Cellular is deferred. This edition runs Alpine userspace.

## Add hardware-matched firmware privately

The ready-made bundle contains the public regulatory database. Board-specific binaries and per-unit calibration stay in a private build. When you already have the correct peripheral files, arrange them under a local directory like this:

```text
N94.mtprops
N94.cal.bin
brcm/brcmfmac4330.bin
apple/sgx543.fw
apple/n94-sgx/gl-event.pds
```

The two touch files form a pair. `N94.cal.bin` is the 1,024-byte panel calibration for this phone. The Wi-Fi file is a USB TRX with the NVRAM chosen for the phone's Murata, SEMCO, or USI module. The GPU pair consists of the N94 SGX543FW version 1 microkernel and the 168-byte N94 3D event program. The builder supplies the descriptor consumed by Cascadia Mesa. Supply each pair independently with files verified for this model and firmware version.

From the source directory, use the verified `n94-armv7-nano-sgx-userspace.tar.gz` build input, Python 3.11 or later, and the dependencies in `requirements.txt`. Keep private builds in a nonshared directory.

```powershell
python -m pip install -r requirements.txt
python build.py --peripherals n94-armv7-nano-sgx-userspace.tar.gz
python build.py --peripherals n94-armv7-nano-sgx-userspace.tar.gz --firmware-dir <private-firmware-directory> --output <private-output-directory>
```

## Provenance

- The kernel and DTB are from the same Orchard v0.4.5 ARMv7 platform as the minimal edition. The module list starts with Apple Z2 input, Broadcom USB Wi-Fi, HCI UART, Bluetooth protocols and the H4 ISP. The build follows `modules.dep` to include their dependencies. [Orchard release](https://github.com/OrchardLinux/orchard/releases/tag/v0.4.5) · [N94 device-tree review](https://github.com/OrchardLinux/linux/pull/383)
- `z2-boot` was compiled statically with Alpine GCC 15.2.0 and Linux headers 7.2.1 from the Project Cascadia source pinned at `2806481ad8a919c23256f9ce981e6673d1975481`. The archive includes the source and license. [Touchscreen loader source](https://github.com/sasobhabha/Project-Cascadia/blob/2806481ad8a919c23256f9ce981e6673d1975481/devices/a5/tools/z2-boot.c) · [N94 peripheral bring-up notes](https://github.com/sasobhabha/Project-Cascadia/blob/2806481ad8a919c23256f9ce981e6673d1975481/devices/a5/docs/n94-bringup.md)
- The SGX Mesa libraries are from Cascadia release `a5-2026.12.06.1241-8a0544fe` and run from `/opt/n94-sgx`. The build compiles Cascadia's `gltri` and `sgxinfo` for Alpine ARMv7, using the shipped Orchard kernel's UAPI header for `sgxinfo`. The public Mesa library archive used here was verified against its GitHub release SHA-256. [Cascadia release](https://github.com/rzxvx/Project-Cascadia/releases/tag/a5-2026.12.06.1241-8a0544fe) · [SGX Mesa sources and tests](https://github.com/rzxvx/Project-Cascadia/tree/8a0544fe/devices/a5/mesa)
- Alpine's package manager verified the Alpine repository packages before installing them into the build root. The complete package list is stored in `usr/share/n94-package-versions.txt` in the userspace archive. [Alpine package sources](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.25-stable)
