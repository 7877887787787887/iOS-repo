# J72t Android completion checkpoint

Reviewed January 1, 2027 against the goal of working VM and drivers with
full boot under 30 seconds. The overall goal remains incomplete.

| Requirement | Current evidence | Completion |
| --- | --- | --- |
| VM reaches interactive Android within 30 seconds | Trial 619 navigation reached Home at 22.90 s, launcher focus at 23.96 s and the drawer at 25.07 s. Two separate boots confirmed the keyboard at 28.1894 and 29.9974 s | Demonstrated in the VM, little margin on the slower run |
| VM navigation remains functional | Trial 619 reached all 22 targets. Two additional boots passed short and full Clock searches | Demonstrated for those actions |
| Interactive performance | The median target time was 1.54 s. Cold Clock launches from search took 3.01 and 3.99 s | Further work needed |
| No outstanding runtime faults | The navigation run confirmed the controller froze normally and ExtServices completed cleanup. Intermittent keyboard cancellation, unrelated Binder callback throttling, notification delivery and a previous native fatal signal still need investigation | Incomplete |
| Physical J72t Home and input | Earlier native Android startup reached framework completion but failed display/focus | Incomplete |
| Physical boot under 30 seconds | No successful current-candidate physical timing | Unverified |
| Physical graphics acceleration | Isolated PowerVR tests and simulated import tests passed, full Android presentation remains unverified | Incomplete |
| Working hardware drivers under Android | Physical Wi-Fi connectivity, audio, charging, sleep and combined touch/display remain unverified | Incomplete |
| Matching complete physical candidate | Trial 619 includes updated ExtServices, Health Connect and Clock with the original physical YUV vendor, kernel and device tree | Prepared offline |
| Reliable recovery on this candidate | Trial 619 disposable FAT publication and rollback passed. Early hardware hangs and timed recovery on the iPad remain unverified | Incomplete |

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

The user's instruction that the iPad is unavailable for a while remains in
effect. No device restart, image staging or hardware test was performed
during these offline preparation and audit steps. Device availability is
required to resolve the physical display fault and prove the hardware goals.

## Saved results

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
