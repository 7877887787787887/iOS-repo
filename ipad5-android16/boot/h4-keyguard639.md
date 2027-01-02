# Cold boot with the J72t system image and the default lock screen

## Setup

The Pi 5 KVM fixture has two virtual CPUs, 2 GiB of guest RAM, virtual NVMe,
a 1536 × 2048 VKMS display and USB tablet input. The video uses the
384 × 512 preview, scaled to 768 × 1024 inside the portrait guide.
It plays in real time at 60 frames per second. Each tick uses the latest
available preview. Slow rendering and unchanged screens repeat frames.
The guide shows the time from QEMU launch, including the wait for the first
display frame. No physical iPad or PowerVR driver was exercised.

The read-only guest mount checks, snapshot disks, SELinux enforcing and
normal swipe prompt stayed in place. Each run started with fresh data.
Both images were extracted from the final virtual disk and hashed again.
The system image is unchanged throughout. The 635 control uses both
original images. Only the VM copies of vendor and the embedded guest
image checksums changed for 638 and 639. The separate VM 637 uses
different software and remains the benchmark for repeat scrolling.

| Image | SHA-256 |
| --- | --- |
| 635 system | 38fa239fbd5fa8cb57b881029152d312aa35ebb7889423294c76ba89ef89614a |
| 635 vendor | 9f69a6a3b8aca5838a63645e578eb71a43d576995ef61baddadfabbd927d6117 |
| 638 vendor | a8e100fa4d7e56785f078d3168d235a548d4e919ce936fb9ffb5c3dc25583ca7 |
| 639 vendor | d7d10e166d3f89ad4b18057dc7aa43390100339f6ee80da5fd89dfc7e66f3f77 |

## What changed

- 635 reached Home after a normal swipe. The guest has no Bluetooth
  controller. Three boots recorded 3, 3 and 6 Bluetooth native crashes.
  The HAL reported no device and HciHal startup timed out.
- 638 sets the initial Bluetooth preference off. The Bluetooth services,
  feature declarations and user controls remain installed. This does not
  repair the missing controller or test turning Bluetooth on.
- The first 638 tour tapped Search because the drawer includes the
  keyboard app. The next one selected Settings after checking the gear
  and label. Both runs recorded system_server SIGSEGV in a worker with
  vulkan.pastel.so at 0x744130 and 0x83f61c on the stack. Logs included
  an execmem denial for the system_server render thread. No change to
  SELinux permissions was made.
- 639 adds config_disableTaskSnapshots to avoid generating app previews
  when leaving activities. Android can show placeholders in Recents.
  This isolates a rendering path. It does not address every way the system
  server could invoke the software renderer.

## Two 639 cold runs

| Launch to milestone, seconds | A | B |
| --- | ---: | ---: |
| Enforcing boot completed by | 19.76 | 19.78 |
| Lock screen matched | 21.38 | 21.29 |
| First swipe sent | 24.00 | 24.00 |
| Home matched | 26.91 | 26.95 |
| App drawer swipe sent | 29.12 | 29.15 |

Both tours reached the last Home screen with Launcher focus, zero retained
DRM failures in the six checked categories, and no detected native crash.
This is a limited result. The early SystemUI start/bind events and graphics
allocator service log were unavailable for the stricter post-run checks.
The same-process, pressure, preoptimization and service identity checks
remain inconclusive. The elapsed time to initial focus is unknown.

Run A showed the correct Downloads view for several frames before a color
transition broke the final screenshot match. In B the recorder held Files
for 3.5 s instead of 4.5 s. The original Downloads pixel check passed.
The cause of the later change still needs investigation. The audit checks
a separate drawer layout and distinguishes the initial Canvas raster from
the H4 wallpaper composition after returning from an app.

Run B checked all ten screens or movements without a black navigation
sample. The app drawer matched at 29.77 s. The two Settings scrolls had
52.97 and 59.48 observed changes per second with maximum gaps of
31.17 and 18.63 ms. Two preview updates were missed during the wider
navigation run, both outside these scroll measurements. The first complete
screen matches after taps took 3.42 s for Settings, 2.48 s for Files and
2.09 s for Clock. Those times include transitions.

## Reproduce on a disposable guest

Extract the SettingsProvider and framework resource APKs from 635 system.
These commands create new VM vendor images using the AOSP test signer.
Both were rebuilt byte-for-byte. A mismatched base was rejected.

```sh
bash "$BOOT/build-vm-startup-overlay.sh" "$AOSP" "$SETTINGS_PROVIDER" "$VENDOR_635" "$OUT/bt" bluetooth
bash "$BOOT/build-vm-startup-overlay.sh" "$AOSP" "$FRAMEWORK_RES" "$OUT/bt/vm-vendor.img" "$OUT/previews" snapshots
```

Use the 637 snapshot fixture with the selected read-only images above
and their guest checksum manifest. Verify the files *inside* the final
disk before launch. The three guest hashes in record-h4-keyguard.py pin
the tested ramdisks. The overlay builder does not create a VM disk.
Start the observer from the private staging directory during launch.
Keep the runtime checks separate from the recording result.

```sh
J72T_VM_PANEL_TIMING=1 python3 -IB "$BOOT/record-h4-keyguard.py" "$ORIGIN_NS" "$CAPTURE"
python3 -IB "$BOOT/audit-h4-tour.py" "$CAPTURE/tour" --stock-drawer --clock-canvas --require-clear
python3 -IB "$BOOT/render-h4-tour.py" "$CAPTURE" "$OUT/boot.mp4" --keyguard
bash "$BOOT/test-h4-host.sh"
```

The original boot and focus verifier is unchanged. The keyguard video
uses its own visual timeline and does not substitute an inferred focus time.
The new run B MP4 contains 3,784 frames at 60 fps. Its SHA-256 is
`91018e4eedc9b7ce528d9f90ddc8052835161229c76fecaf11876be4e1c27175`.
The video, images and logs are private under outputs/ipad5-android16/VM-638.
The hardware trial remains [635](h4-revalidate635.md).
