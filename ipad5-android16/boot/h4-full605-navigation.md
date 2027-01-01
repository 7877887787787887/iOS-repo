# Android 16 VM startup and graphics on the full605 build

The first boot reached the drawer but failed to return Home. The next
two boots each passed 22 navigation actions and the same-boot graphics checks.
All times below start immediately before launching the prepared QEMU
guest. They exclude disk staging and device-tree preparation.

| Run | Home rendered | Focus observed | Drawer sampled | Home sampled again |
| --- | ---: | ---: | ---: | ---: |
| 1 | 24.4064 s | 25.2663 s | 26.0055 s | Failed |
| 2 | 23.2722 s | 24.1357 s | 25.0086 s | 28.8421 s |
| 3 | 23.3980 s | 24.4708 s | 25.6538 s | 28.9534 s |

## What went wrong in the first run

The drawer icon grid matched, but the white navigation glyphs remained at
row 459 on the 384 × 512 preview. The old input sequence tapped row 498
where the navigation strip was empty. All 225 pixels in the 15 × 15
Home target were light. The retained log scan also reported a native fatal
signal. The original VM memory was released before the process could be
identified. There is no evidence that the misplaced tap caused the crash
or that changing the tap fixes it.

The second boot used the same input sequence. The three dark buttons
appeared at row 498. The exit scan found no retained fatal signal or
monitored DRM errors. The guest did log service restarts under memory
pressure, including LatinIME. [Second run timings and checks](h4-full605-run2.txt).

Timed navigation now verifies the drawer and matches all three glyphs
before the first Home tap. Replaying the captured drawer previews selected
459 and 498 respectively. Blank and duplicated rows were rejected.
The raised position has only been checked in replay. A fresh live run
with raised buttons is needed to verify that input reaches that button.

## Third run with the updated observer

The observer confirmed enforcing SELinux and Android boot completion
before the swipe. It detected the normal row at 498. SystemUI retained
its original process and Launcher3 regained input focus after the last
return. The exit scan found no retained fatal signal or errors in the
six monitored DRM categories. ActivityManager again rescheduled a
notification service restart during memory pressure. These checks cannot
rule out unretained faults.

The median first sampled change across 22 actions was 602.4 ms. The
median time to the expected target was 1551.8 ms. First and second
Settings launches matched in 3604.3 and 1553.3 ms. Fast startup still
leaves substantial interaction delays. [Third run timings and graphics
checks](h4-full605-run3.txt).

Both completed runs passed the system and ordinary-app mapper checks,
RGBA, BGRA, FP16 and RGB10 pixel checks and three-plane CPU YUV readback.
The test app's retained log had no matching Mesa property denial.

## VM and scope

The ARM64 Pi ran KVM with two vCPUs, 2 GiB of guest RAM, virtual ADBE,
QEMU tablet input and snapshot disks. The adapted guest used the CPU YUV
allocator, the experimental PowerVR test hook and ANGLE/SwiftShader.
The [observer instructions](README.md#timed-navigation-with-the-full-android-graphics-probes)
describe the timing and checks.

| File | SHA-256 |
| --- | --- |
| Adapted system.img | `0650cc77e6f1903edae6e28bb2897c0a520ec9d7029544ebe606cfd6f1c88cca` |
| Adapted vendor.img | `fe1ef04aba3968fd8824189da69a9cfb3503b24aa1d42d2a57b6d2de78c84899` |
| Guest initramfs | `7ca4a37a3679431210169d9f193f5b5d0c3ca9b5e8f18e99cf4a747ab2e64fa0` |
| Top QCOW2 overlay | `82e92ef9de1bd81da3bb36663b2926dc7b76ba7f9786fd55048c7f77e794d5f2` |

These are sampled virtual display times. The Vulkan test uses a simulated
GPU interface. Physical PowerVR import, sustained frame rate, panel output,
touch and startup time on the J72t remain unverified.
