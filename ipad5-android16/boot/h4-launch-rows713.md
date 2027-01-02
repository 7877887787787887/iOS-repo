# J72t Android 16 response and graphics tests, builds 712 to 714

[Watch the 15 second 712 B recording](https://raw.githubusercontent.com/7877887787787887/iOS-repo/163896daa486ef707f296bba2e1dc07d0751bf5d/J72t-Android16-712B-navigation-60fps.mp4) or
[inspect its decoded motion results](https://github.com/7877887787787887/iOS-repo/blob/163896daa486ef707f296bba2e1dc07d0751bf5d/J72t-Android16-712B-navigation-60fps-verification.json).

**712 B passed the combined cold boot and navigation check.** The virtual
tablet showed Home in 27.22 seconds and the app drawer in 28.51 seconds.
Settings still took 1.25 seconds to show its first matching layout.
Keep the driver experimental. The 713 package has passed offline checks.
The 714 timing experiment has been built but has no boot measurement.

## What changed on the VM

The Pi 5 ran an ARM64 KVM guest with two CPUs, 2 GiB RAM, a fresh disk
snapshot and the 1536 by 2048 virtual display at 60 Hz. 712 replaces the
composer on the [711 pair](h4-memory711.md). It keeps both animation
scales at 1.0. One translucent app launch layer needs the underlying
wallpaper. Within a worker's band, the new code reuses horizontally
interpolated rows as the next scanline moves down the wallpaper.
For uniform rows it computes the interior color once and still applies
the individual coverage masks at both edges. Paired restore layers and
fully opaque launches keep their previous path. Nothing carries across
draw calls or input fences.

The ARM64 fixture matched all 30 reference panels, 32 scaled panels and
32 translucent cases. In the translucent cases the median fell from
11.040 to 9.602 ms and the 95th percentile from 11.612 to 10.038 ms.
The input images and timings for these controlled cases are separate
from the VM observations.

## What a tap feels like

The table compares the [two 711 runs in the previous report](h4-response711.json)
with [all four new 712 recordings](h4-response712.json). Entries are
medians. Each swipe contributes one observation to each scroll metric.
The last column isolates the only new run that passed the entire audit.
Only one 711 Files layout had a complete capture window. Comparisons of
these small samples are descriptive.

| Measurement | 711 B and C | 712 A through D | 712 B |
| --- | ---: | ---: | ---: |
| Home from VM launch, s | 27.41 | 27.15 | 27.22 |
| App drawer, s | 28.67 | 28.44 | 28.51 |
| Clock icon, ms | 31.8 | 34.9 | 31.8 |
| Files icon, ms | 46.0 | 39.8 | 37.9 |
| Settings icon, ms | 69.6 | 70.4 | 70.2 |
| First visible list movement, ms | 67.4 | 59.3 | 57.3 |
| Estimated finger tracking delay, ms | 51.1 | 44.0 | 44.1 |
| Settings layout, ms | 1246 | 1198 | 1255 |
| Files layout, ms | 1213 | 1219 | 1200 |
| Clock layout, ms | 880 | 935 | 885 |
| Swipes with a gap above 25 ms | 4 of 12 | 7 of 24 | 2 of 6 |
| Worst observed swipe gap, ms | 33.94 | 34.23 | 33.46 |

Icon response is the first change near the synthetic touch. Layout is
the first matching preview and can precede full interactivity. Tracking
uses the middle 100 to 380 ms of each gesture. The slowest onset in 712
was 84.25 ms. Do not infer zero input lag or uninterrupted 60 fps.

For scaled launches with non-unit plane alpha, median validation to
presentation was 15.037 ms over 23 frames in 711 B and C, then 12.912 ms
over 66 frames in 712. The 95th percentiles were 22.873 and 19.312 ms.
Including the older incomplete 711 A adds 14 frames and gives 15.211 ms
for the reference median. These are driver intervals. Some non-unit
values round to opaque in the painter. The replay requires matched
layers, submission order and timestamps, and excludes incomplete launch
windows. The four 712 runs had 14 long flips over 737 swipe intervals,
all accompanied by long request intervals. There were zero submissions
past the requested target. The launch optimization does not directly
alter list scrolling.

On 712 B, Android reported 927 ms between START and Displayed for
Settings, 629 ms for Files and 636 ms for Clock. These use Android's
own endpoints. The unchanged center of Settings lasted 490 ms despite
26 recorded frames in that interval. The earlier icon feedback took
70 ms, including an 8.1 ms submit to flip interval. Improving only the
last display step cannot remove the full delay. See Android's guides to
[launch time](https://developer.android.com/topic/performance/vitals/launch-time)
and [slow rendering](https://developer.android.com/topic/performance/issues/render).

The video uses real-time 384 by 512 previews enlarged for a 768 by 1200
export. The original timestamps drove all 900 frames. No interpolation
or speedup was applied. The six sampled mid-gesture windows had one
repeated position, no large jumps in 94 intervals and no collisions in
the 15 second schedule. The SHA-256 of the downloaded MP4 matched
`44d18400ec9d83405d5967309a195591208be8dac7fd1ca6de30e99f3bdeba55`.

## Startup checks

| Run | Enforcing boot, s | Home, s | Focus, s | Drawer, s | Background kills | Combined check |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 712 A | 19.96 | 27.07 | 27.53 | 28.36 | 1 | Incomplete final focus |
| 712 B | 19.90 | 27.22 | 27.51 | 28.51 | 1 | Pass |
| 712 C | 19.72 | 26.47 | 27.52 | 27.83 | 2 | Incomplete log writer identity |
| 712 D | 19.93 | 27.44 | 27.55 | 28.74 | 1 | Incomplete AppSearch evidence |

The passing run includes the launcher, SystemUI, SELinux enforcing,
18 APEX APK checks, sensors, three graphics services and the 13-step
route. The separate Files reopen lost one preview. The focus header on
A crossed a 16 KiB page after byte 23. A bounded reader recovered
sequence 16865 with matching DeskClock stop events, token and times.
C split a log writer UID across two pages. The reader now requires the
actual bytes and three consecutive matching log size reports. The A and
C replays also passed sensors, graphics and 18 precompilation checks.
D's AppSearch tag was split across pages with several interleaved
compiler records. Its check remains unresolved. Original verdicts stand.

## 713 device diagnostic

The 728,816,622 byte ZIP was assembled twice with identical bytes.
Only the composer executable changed inside the [708](h4-scroll708.md)
image pair. The trial initrd and checksum bindings were regenerated.
The device memory policy, kernel, J72t device tree, 420 second timeout
and host-only marker remain intact. The VM logging hook and modified
Settings app are absent.

All nine files and image bindings passed. Checks included 121 APKs,
38 APEX payloads, 21 firmware files, 41 reachable kernel modules,
11,854 dependency references, the allocator, audio and Wi-Fi files.
Simulated preflight and 506 cross-profile rejections across 23 profiles
passed. A private disposable FAT32 loop image passed rollback checks at
four writes and after publication, collision rejection, synthetic Omarchy
default preservation and a read-only filesystem check.

No physical iPad was accessed, staged or booted. The bootloader must
populate the framebuffer. The panel, PowerVR, touch latency, NVMe
handoff, recovery and boot time remain unverified on the device.

## 714 low latency VM experiment

714 combines the [704 Settings first-layout and unbuffered pointer
request](h4-pointer704.md) with [707 display timing](h4-travel707.md)
and the 712 composer. It keeps 704's 0.5 window and transition scales
and its 8 MiB maximum free heap. It requests 12.5 ms for applications
and 12.666667 ms for SurfaceFlinger. The 707 pair reached 35.47 ms
median tracking, with slower Clock feedback. A fresh run must check
that tradeoff. The system image, 73-block vendor patch, rebuilt guest
manifest, driver readback and both ext4 checks passed. The standalone
vendor rebuild matched exactly. The wrong timing parent was rejected.
The Pi became unreachable before the 714 QCOW2 readback and boot.
The desktop cannot supply ARM64 KVM timing.

| Artifact | SHA-256 |
| --- | --- |
| ARM64 composer, 335640 bytes | `cc16ce63451c4c5719641b1f0d92de715b93bb0a7e1041e6cbdbfdf31299a8d8` |
| 712 VM vendor | `6e2a604c152589e79b32ed5a913d264725ecc772e573c5cb95ad35a85da55f8d` |
| 713 complete host-only archive | `d6efb6ea51eb033879d561f8cafed227d4ba4ea83c16fe1e20f890f240d76fc2` |
| 713 vendor | `f32988135dfc2ce0d46cd33c8fafb501664902ef02e3c2af3ba016ac9d3f6551` |
| 714 VM system | `f1a85bb06a84999f72af16f1fb717fd2a7939433c60528625ed6c6770ad86790` |
| 714 VM vendor | `a3dcf928aa15f71f0d4bcb6ca298a944c4e97361f8831687d6686c414b6f8d70` |
| 714 VM patch | `89a89c699bab11d6740fcdfaed15091260d8e747756de771f5484a8506931502` |
| 714 VM guest | `c988a56c368ba25beee9f068d48327b1598c5d2dae30a11b1cf77a2d66c0fd69` |

## 715 independent VM disk

The 714 QCOW2 route requires the original 704 backing chain on the
ARM64 host. As a second route, 715 uses the exact 714 system and vendor
bytes on a new sparse raw disk. The guest adds one final CPIO entry to
bind the synthetic filesystem UUID. A different guest digest identifies
715 in the recorder and all motion checks. Keep results separate from
714 since a flat disk can affect I/O latency.

Run on a Linux filesystem that supports sparse files. Allow roughly
3 GiB transient disk space and 4 GiB free RAM for readback. The script
creates files in a fresh directory and never mounts a volume.

```sh
python3 -IB "$BOOT/build-h4-standalone.py" "$SYSTEM704" vendor714.img "$GUEST714" independent715
```

The desktop build produced a 120 GiB logical disk with about 1.5 GiB
allocated. GPT partition 3 starts at sector 94799872 and has 155199488
sectors. The checks read the ext4 UUID at byte 1128 and read both nested
images by the exact directory and file names in the pinned guest.
All three ext4 filesystems passed read-only checks twice. A swapped
system and stale vendor were rejected before creating a disk. The
updated host suite passed 689 tests in 39 groups. Guest SHA-256 is
`70a7351f70fa93ca14fa991577b65d7302ed041e48a9a863cb1fbb10fbd2ca97`.

Preserve sparse allocation when copying disk1. Use the raw snapshot
route in test-staged-nvme.sh, the matching VM kernel, six auxiliary
namespaces and the regular two-core 2 GiB KVM options. Replace only
the root prefix of the VM command line with root-args. It is not a
complete command line. This is a disk and initramfs fixture. It does
not supply the kernel or prove boot, latency, or physical NVMe support.

## Desktop functional test of 715

The [desktop launcher](run-h4-standalone-tcg.sh) takes the standalone
disk directory and a private, extracted 713 trial directory. It checks
the exact dual CPU service kernel, guest, command line and disk contents
before starting the two-core ARM64 virtual machine. All seven synthetic
NVMe namespaces use temporary snapshots. It requires Linux, QEMU system
ARM, device tree tools, Python 3.11 or later, gdisk, fdisk and e2fsprogs.
Keep all files inside a private Linux workspace.

```sh
bash "$BOOT/run-h4-standalone-tcg.sh" independent715 "$TRIAL713" --check
bash "$BOOT/run-h4-standalone-tcg.sh" independent715 "$TRIAL713"
```

Use the printed temporary directory for observation from a second
terminal. The timestamps from the observer start when it attaches.
They cannot measure the full boot when the observer attaches late.

```sh
cd "$WORK"
python3 -IB "$BOOT/observe-staged.py" 435 --vkms --vm-entry --portrait
python3 -IB "$BOOT/read-vkms-preview.py" "$WORK" primary.png
```

The first desktop configuration triggered Orchard recovery during
storage driver setup. The failing module was the synthetic power driver.
Its backlight support requires the display-cycle flag. The CPU policy
module also requires a frequency value. The corrected tree sets both,
retains the power key and declares touch, lights and PCM. The 2500000
kHz property is synthetic. It does not set the host or iPad clock.

QEMU 8.2.2 on x86-64 then reached both Android init stages, SELinux
enforcing, SurfaceFlinger, 1536 by 2048 scanout and the Android boot
animation. The VM reported boot completion and created a Launcher3
process. Android also recorded SystemUI and Phone startup ANRs, a
KeyguardService timeout and a Launcher3 TouchInteractionService timeout.
The initial display timeout forced the display on. A primary plane
sample at guest second 321 still showed the temporary startup screen.
Do not use these translated observations as KVM or iPad performance
measurements.

**Home check failed.** Android requested the Launcher3 activity but
logged launch and pause timeouts and an application-not-responding
event. Twelve late primary samples through guest second 397 did not
match Home. The panel went to sleep. Two content provider publication
timeouts and slow process starts also appeared. Their causes need
comparison on ARM64 KVM. The observer exited with status 1.

**Timer handoff observed in this VM.** The kernel logged the 420 second
trial deadline and kexec. The new Orchard kernel ring matched the
recovery command line and recorded execution of /init. The disposable
VM was stopped there. This does not confirm a full Omarchy login or
recovery on a physical iPad.

The kernel log wrapped before the separate preinit-to-completion check
could find its first marker. There were 116 USB device controller errors
in one retained window. The device vendor file sets up the Apple USB
gadget controller, absent on QEMU virt. The emulated USB tablet and
keyboard are host-side input devices. Setting `J72T_VM_INIT_LOG=1`
on the launcher and observer enables the existing expanded VM log mode.
Both command lines passed offline preflight. The run used the original
ring, so expanded retention still needs a full boot test.

## Reproduce

Use private inputs, fresh output directories and the exact upstream
QCOW2 paths. The 704 VM has the 699 vendor. Commands that use the VM
disk run on the ARM64 KVM host. Never use a physical disk for these
experiments. The host suite passed 688 tests across 39 groups and the native fixtures.
The combined checks keep the normal and half-duration
profiles distinct. Run the [timed tour](h4-pair709.md#reproduction)
with the startup observer and keep a separate capture for each run.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$FIXED_PAIR" "$ALLOCATOR_BUILD" "$DRIVER" --launch-rows
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-direct --launch-rows "$VENDOR711" "$DRIVER/composer" vendor712.img
python3 -IB "$tool" pack --launch-rows "$VENDOR711" vendor712.img rows712.blk
python3 -IB "$tool" derive --launch-rows "$VM711/disk1.qcow2" "$VM711/guest.gz" rows712.blk "$VM712"

python3 -IB "$BOOT/export-h4-launch-rows.py" build "$ZIP708" "$DRIVER/composer" diagnostic713.zip
python3 -IB "$BOOT/audit-h4-package.py" --launch-rows-diagnostic diagnostic713.zip "$AOSP/prebuilts"

python3 -IB "$tool" install-shift --pointer-earlier "$VENDOR699" timing707.img
python3 -IB "$tool" install-direct --pointer-rows timing707.img "$DRIVER/composer" vendor714.img
python3 -IB "$tool" pack --pointer-rows "$VENDOR699" vendor714.img rows714.blk
python3 -IB "$tool" derive --pointer-rows "$VM704/disk1.qcow2" "$VM704/guest.gz" rows714.blk "$VM714"
bash "$BOOT/test-h4-host.sh"
```

Run the Settings pointer audit separately on 714. For each recording
with a retained frame archive, replace the sample name below. The
response report joins raw timestamps with the saved analyses. It checks
each icon's frame sequence, excludes missing samples and shows the
passing subset separately. Keep the private archives local.

```sh
python3 -IB "$BOOT/audit-h4-settings.py" trace714a-logs.zip
name=trace712b
python3 -IB "$BOOT/audit-h4-drag.py" "$name-logs.zip" "$name-frames.zip" >"$name.drag.json"
python3 -IB "$BOOT/compare-h4-taps.py" --screens --phases "$name-logs.zip" "$name-frames.zip" >"$name.phases"
python3 -IB "$BOOT/report-h4-response.py" "$name-logs.zip"
```
