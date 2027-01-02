# Android 16 cold boot and CPU monitoring on the J72t test VM

This run uses the [639](h4-keyguard639.md) default lock screen, fresh data,
two virtual CPUs, 2 GiB of guest memory, virtual NVMe and VKMS on the Pi 5.
The 635 system and 639 vendor images are unchanged. Bluetooth initially
stays off and app snapshots remain disabled. No physical image, device
tree, CPU setting or boot entry changed.

## Boot results

Times start at QEMU launch. The enforcing check requires both SELinux
enforcement and the Android init boot completion action. Home requires
the complete launcher raster after the normal swipe. These observations
are upper bounds. Blank entries mean that a step was not verified.

| Run | Enforcing check | Home | Navigation and diagnostics |
| --- | ---: | ---: | --- |
| B | 19.71 s | 26.58 s | Drawer at 29.38 s. All ten screen checks passed. Final Launcher focus verified. The initial CPU log was unavailable at exit. |
| C | 24.01 s | — | Prompt missed the 29 s recording cutoff. |
| D | 20.41 s | 33.70 s | All ten screens passed. Missed the boot target. |
| E | — | — | Input withheld. A copied preinit message confused the original verifier. Rechecking stopped RAM with the corrected verifier confirmed enforcing boot and sensor registration. |
| F | 19.72 s | 28.26 s | Launcher focus observed by 28.32 s. The keyboard icon was absent, moving Settings left. The recorder stopped before tapping the wrong app. |
| G | 19.72 s | 27.36 s | Launcher focus observed by 26.93 s and at exit. All gestures recorded. The final Downloads frame failed the visual check. |

C through G include additional live observation. Its overhead is unquantified.
The recorder now allows 40 s for the prompt and 46 s for Home. The target
remains 30 s. The kernel reader requires one raw printk preinit record and
ordered enforcement and boot completion records in that kernel region.

The recorder and the auditor now match two complete drawer grids and the
corresponding gear and label at x=118 or x=168. Replay of the F frame
rejected the wrong column and edits to the grid and tile. B and D produced
byte-identical audit reports after the change. G used x=168. The x=118
layout still needs an end-to-end run. In G the Downloads reference matched
at 2.77 s after the tap. At 3.36 s the bottom background changed while the
upper controls stayed the same. The strict final-frame check remains in place.

## Recorded motion

B used a 1536 by 2048 virtual display, a 384 by 512 preview and a real-time
768 by 1200 H.264 guide at 60 fps. The encoder holds the last available
preview during still periods or slow updates. Four previews were missed
outside the two measured scrolls. No black frames were detected in the
navigation checks. A 60 fps file does not establish sustained rendering
at that rate.

| Settings motion | Observed changes per second | Maximum guest gap | Missed captures |
| --- | ---: | ---: | ---: |
| Down | 60.02 | 19.12 ms | 0 |
| Up | 59.68 | 18.58 ms | 0 |

First complete screen matches after taps took 2.83 s for Settings, 2.76 s
for Files and 2.29 s for Clock. The full clip has 3,762 frames over 62.7 s.
The navigation cut has 2,166 frames over 36.1 s. Both are local to
`outputs/ipad5-android16/VM-640`.

## CPU policy and retained evidence

The 639 control logged missing CPU frequency directories before Android's
DropBox reporting service started. The recovered records included 338
failed service lookups and 388 missing wrapper messages. The VM now loads
the existing j72t-vm-freq module before the touch module. It exposes the
measured fixed host policy to the virtual CPUs. The Pi policy stayed at
2,500,000 kHz for 63.05 s in B and 63.84 s in G. This does not measure the
iPad clock.

In the dedicated A probe the CPU monitor started at sequence 3395 and
stopped periodic reads on boot completion at 9664. The recovered logs
contained zero lookup errors and 36 later DropBox submissions. C, D and F
also retained the monitor start and end. G lacked a unique monitor end.
Incomplete SystemUI start and bind records prevent a full startup audit.
The six tracked DRM error counters were zero in B and G. The checks do
not establish PowerVR support, physical display behavior or reliable
sub-30-second boot.

## Reproduction on the private fixture

| Input or output | SHA-256 |
| --- | --- |
| 639 virtual disk | `1e986b5497c1eca8e2879206a2afa1c3caf95920ed187ace5f9135fe0df9525a` |
| 639 guest.gz | `326b1ed7ed8b77398817a1771e52bd068b339d830c607a429003287b5f0c731c` |
| j72t-vm-freq.ko | `ee7d44a8b2e3a3f5d00abdbf8ad7e30a9b56ded7e7074eda7d3cfc94eba42508` |
| 640 policy.gz | `cd34a6844f25a4c43853aa072366c6358f06b139a26fe5ec078960684b042c12` |

Two independent builds of the VM ramdisk matched byte for byte. Use the
existing isolated H4 fixture and a fresh output path for each run.

1. Run `python3 -IB h4-vm-policy-guest.py guest.gz j72t-vm-freq.ko policy.gz`.
   Select policy.gz for the virtual guest only.
2. Before starting QEMU, save the policy with
   `khz=$(python3 -IB h4-vm-frequency.py start)`. Set the private DT property
   using `fdtput -t i virt.dtb / j72t-vm-policy-khz "$khz"` and verify it
   with fdtget. Keep the existing touch and preview properties.
3. Enable J72T_VM_NATIVE_SCAN and J72T_VM_PANEL_TIMING with value 1.
   Run `record-h4-keyguard.py "$origin" "$CAPTURE"` using the QEMU start
   time in monotonic nanoseconds. To collect additional evidence, run
   `audit-h4-policy-boot.py ram --observe-ns "$origin"` alongside the
   recorder and check its exit status separately.
4. After guest exit use `verify` in h4-vm-frequency.py with the saved
   frequency.json and a fresh snapshot. Check retained data using
   `read-vm-logd.py --check-exit ram`. The stopped-only mode of
   `audit-h4-policy-boot.py ram` can miss early logs after ring rotation.
5. Run `audit-h4-tour.py "$CAPTURE/tour" --stock-drawer --clock-canvas --require-clear`
   before `render-h4-tour.py "$CAPTURE" boot.mp4 --keyguard`. Keep failed
   checks separate from successful captures.
