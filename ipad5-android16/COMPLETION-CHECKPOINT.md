# J72t Android completion checkpoint

Reviewed January 1, 2027 against the goal of working VM and drivers with
full boot under 30 seconds. The overall goal remains incomplete.

| Requirement | Current evidence | Completion |
| --- | --- | --- |
| VM reaches interactive Android within 30 seconds | [Trial 621](boot/h4-mapper621.md) with the untimed mapper reached Home in 18.92 s. Boot completion with enforcing SELinux was observed by 19.19 s, focus by 19.94 s and keyboard by 24.03 s | Demonstrated in the VM |
| VM navigation remains functional | Trial 621 matched all 22 navigation targets with the same SystemUI and final Launcher focus. The untimed search passed. An earlier run lost the keyboard acknowledgment | Demonstrated with an intermittent issue |
| Interactive performance | Trial 621 reached Clock in 3.59 s from search. Trial 620 Settings swipes produced about 20 sampled changes per second | Further work needed |
| Simulated PowerVR image imports | Trial 621 recovered a 75 ms delayed padded import. The 225 ms stall triggered rejection and later full-size imports succeeded. All six cases passed with the untimed mapper | Tested under controlled delays, intermittent risks remain |
| Startup memory pressure | The control lost Permission Controller during direct reclaim. The trial 621 VM defers pressure monitoring until boot completion and verifies its activation | Tested in VM only |
| No outstanding runtime faults | The navigation run confirmed the controller froze normally and ExtServices completed cleanup. Intermittent keyboard cancellation, unrelated Binder callback throttling, notification delivery and a previous native fatal signal still need investigation | Incomplete |
| Physical J72t Home and input | Earlier native Android startup reached framework completion but failed display/focus | Incomplete |
| Physical boot under 30 seconds | No successful current-candidate physical timing | Unverified |
| Physical graphics acceleration | Isolated PowerVR tests and simulated import tests passed, full Android presentation remains unverified | Incomplete |
| Working hardware drivers under Android | Physical Wi-Fi connectivity, audio, charging, sleep and combined touch/display remain unverified | Incomplete |
| Matching complete physical candidate | Trial 620 adds 18 ARM64 preopt pairs and earlier sensor discovery to trial 619 with matching kernel and device tree | Prepared offline |
| Reliable recovery on this candidate | Trial 620 disposable FAT publication and rollback passed. Early hardware hangs and timed recovery on the iPad remain unverified | Incomplete |

## Evidence and next diagnostic

The exact candidate contains the local ADBE allocator and the BGRA
SurfaceFlinger change. It also includes mode-3 allocation diagnostics.
The previous physical allocator error of -12 was an Android error mapping.
It did not identify the kernel ioctl errno. The current diagnostics have
passed injected-error tests but have not captured that physical failure.

The next native trial needs the current candidate's allocator/DRM records,
SurfaceFlinger and SystemUI logs, input focus and visible panel result from
the same boot. Keep captured logs and identify any fatal process before
releasing the test data. Evaluate visible Home and working input separately
from sys.boot_completed.

The sensor service now begins discovery after module loading during
early-fs. Check which Apple IIO devices it actually exposes on the J72t.
Moving the five-second window earlier could miss a late device. Keep the
trial 619 archive available for comparison.

The user's instruction that the iPad is unavailable for a while remains in
effect. No device restart, image staging or hardware test was performed
during these offline preparation and audit steps. Device availability is
required to resolve the physical display fault and prove the hardware goals.

## Saved results

- [Trial 620 startup, sensor discovery, graphics and J72t archive](boot/h4-preopt620.md)
- [Trial 619 timing, Health Connect, graphics and J72t archive](boot/h4-startup619.md)
- [Cold boot, scrolling, keyboard and ExtServices](boot/h4-vm-618.md)
- [Immediate app selection and the new device archive](boot/h4-search617.md)
- [On-screen keyboard and mapper startup](boot/h4-vm-keyboard616.md)
- [Recorded boot, PowerVR image binding and rollback](boot/h4-vm-bind615.md)
- [OpenGL comparison and Vulkan startup failure](boot/h4-renderengine614.md)
- [Cold boot recording and PowerVR row alignment experiment](boot/h4-vm-pitch613.md)
- [VM startup and navigation](boot/h4-yuv-navigation608.txt)
- [Earlier instrumented VM failure and repeats](boot/h4-full605-navigation.md)
- [Complete image audit](boot/h4-yuv-audit610.txt)
- [Expanded graphics symbol audit](boot/h4-yuv-symbol-audit611.txt)
- [Simulated boot-volume rollback](boot/h4-yuv-entry-fat608.txt)
- [Package and archive details](TEST-RESULTS.md)

The latest private archive is under the repository root at
`outputs/ipad5-android16/VM-619/j72t-startup-complete619.zip`.
Its SHA-256 is
`89b37be404a0743214c354699b3e926f04fe7b383ac88ed6c29d814f0136736e`.
It is a physical diagnostic candidate requiring a hardware trial.
