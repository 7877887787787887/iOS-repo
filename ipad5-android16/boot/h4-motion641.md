# J72t Android 16 cold starts, charging and transition timing

The standard VM keeps [640](h4-policy640.md). The optional motion image
changes two initial SettingsProvider values to 0.5 for new data, without
changing the system image, animator duration, display rate or lock screen.
The VM still uses two ARM64 vCPUs, 2 GiB, VKMS, synthetic touch and the
existing simulated power supply. These tests cannot verify Apple hardware.

## Cold boots

Start the clock at QEMU launch. Home is the first complete launcher raster.
Drawer is the first verified grid matching the column actually tapped.
Every run used a fresh snapshot. The longer Files hold was enabled throughout.

| Run | Window scales | Checked enforcing boot by | Home | Drawer | End of navigation |
| --- | --- | ---: | ---: | ---: | --- |
| Wire A | stock | 19.72 s | 27.25 s | 30.12 s | All ten visual checks passed |
| Wire B | stock | 19.74 s | 28.05 s | 31.03 s | All ten passed |
| Half A | 0.5 | 19.72 s | 27.32 s | 30.12 s | All ten passed |
| Half B | 0.5 | 19.73 s | 28.54 s | 33.37 s | All ten passed and final Launcher focus verified |
| Half C | 0.5 | 19.75 s | 30.27 s | 31.91 s | Ten visual checks passed. Early and final focus unconfirmed |
| Base D | stock | 19.74 s | 31.47 s | — | First Home return switched to the Canvas raster. Failed the strict wallpaper check |
| Base E | stock | 19.72 s | 25.82 s | 27.43 s | All ten passed and final Launcher focus verified |

The early observer and gesture timing varied. These are individual results,
not a controlled comparison of the two builds. In particular the initial
swipe came 250 ms after the prompt in Half C and 750 ms in Base D. Both
needed another swipe. The current recorder waits 1.4 s from the prompt,
then rechecks it. The previous fixed minimum of 24 s is gone. There is
a shorter filming pause after Home. Neither change speeds up Android code.

Base E ran without the intensive early history scans. It matched the lock
screen at 21.70 s, sent a single swipe at 23.10 s and opened the drawer
with the next gesture. A separate focus probe could not establish a unique
server at 23.6 s. This run has visual proof of input and a later focus
record, but no early focus time. Settings scrolling measured 59.78 and
59.92 visible changes/s with no missed swipe samples. Four preview frames
were missed outside the scrolls. The first full screen matches after taps
were 3.58 s for Settings, 2.44 s for Files and 1.90 s for Clock. No black
navigation samples or retained errors in the six DRM counters were found.

Half B confirmed CPU monitor start and completion, a matching SystemUI
process start, bind and independent ActivityManager record, SystemUI
StartServices at 1,545 ms duration, Launcher focus by 27.425 s and focus
again after Clock. Its app grid changed from ten icons to nine during
the drawer hold. The recorder tapped Settings at x=118 after the change.
The first ten-icon grid appeared 791 ms after the swipe began. The
nine-icon grid used for the tap appeared after 2,621 ms. The other cold
runs had partial or conflicting startup records or missed the focus check.
The strict audit still requires all of these signals for a pass.

Half A/B/C first Files matches were 2.35/2.09/2.50 s, Settings
3.47/2.72/2.18 s and Clock 1.66/2.04/1.98 s. Android's stored global
settings records included both 0.5 values. The results are mixed, so
the motion profile remains optional.

## Why the Files background changed

The VM power driver schedules a USB insertion 46 s after registration.
Wire A retained step 1 and a healthd transition from discharge to USB
charging at 120,000 microamps. The guest contained a dynamically named
Wired Charging Animation window. The paired AOSP SystemUI
WiredChargingRippleController places this effect at the bottom center
and removes its window on completion. AOSP RippleView sets a nominal
1,750 ms duration. The visible interval can be shorter.

At 50.931 s Wire A first showed the background change. At 52.331 s
the entire Downloads area again matched the pre-effect image byte for
byte. The effect cleared after 1.33 s on Wire B and 1.23 s on Base E.
The new check hashes preview rows 13 through 483 including the affected
lower area. Files stays open nine seconds. The final view must match
and remain settled for at least half a second. Base E had 1.67 s of
stable display before leaving Files. The test leaves the charging
effect enabled. Physical charging on the iPad remains unverified.

## Reproduction

Use the [639 build instructions](h4-keyguard639.md) to prepare the
stock VM vendor. Keep the existing VM-only CPU policy ramdisk. The
commands below use private inputs and fresh output paths.

```sh
bash "$BOOT/build-vm-startup-overlay.sh" "$AOSP" "$SETTINGS_PROVIDER" "$VENDOR_639" motion motion
python3 -IB "$BOOT/derive-h4-motion-vm.py" pack "$VENDOR_639" motion/vm-vendor.img motion.blk
python3 -IB "$BOOT/derive-h4-motion-vm.py" derive "$DISK_639" "$POLICY_640" motion.blk vm641
```

Pack on the build host. Derive on the Pi with the original backing chain,
qemu-img, debugfs, e2fsck and sufficient free RAM for scratch images.
Do not run derivation while the VM is active. Pass the resulting guest.gz
and disk1.qcow2 to the 640 snapshot fixture. Keep the other six disks.
The tool only prepares the two changed files and the image manifest.

The two test-signed overlays and resulting vendor images matched across
independent builds. Reversed inputs were rejected. The final 36,864-byte
delta covers nine 4 KiB blocks. The final VM disk was checked and the
system and vendor contents read back and hashed. Anonymous RAM verification
reproduced the same three output files in a six-second build and check.
That is host-side preparation time.

| Output | SHA-256 |
| --- | --- |
| Vendor | `6b3eaccfc4e1213b2cacdc17e834ca4fea6268a25ed20e07e1e5e07d3ddf73a4` |
| Delta | `24999a4e8ed898c9c4e1b0c9257921940beac375cbaf38fc0e2462168cbd9427` |
| Ramdisk | `19f17ac84ba0257abd387f7f4875f9829775647b2d58569aa6c579625c2273a9` |
| Disk overlay on this backing path | `1d7417763b445ec4e7e38c54eaec143518f2a96b14df03b1347b5fb30ab30312` |

For the fully monitored run, launch the policy observer with the same
origin as the keyguard recorder per the 640 instructions. Always check
the observer's exit status separately from the recorder and the screen
audit. Raw images, videos and per-run logs remain private. The physical
candidate stays at [635](h4-revalidate635.md).

The 66-second Base E recording is under `outputs/ipad5-android16/VM-641`.
The guide runs at 60 fps and repeats unchanged previews in real time.
All 3,960 encoded frames decoded successfully. The SHA-256 is
`5f2c22878e6abf15f9951687ea0f4a6da7aee78542dc6ff375e6e4437fd8a6e9`.
