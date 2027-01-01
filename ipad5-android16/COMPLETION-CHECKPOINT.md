# J72t Android completion checkpoint

Reviewed January 1, 2027 against the goal of working VM and drivers with
full boot under 30 seconds. The overall goal remains incomplete.

| Requirement | Current evidence | Completion |
| --- | --- | --- |
| VM reaches interactive Android within 30 seconds | In trial 615 the default compositor reached Home at 24.13 s, launcher focus at 25.15 s and the drawer at 28.05 s | Demonstrated on virtual hardware |
| VM navigation remains functional | Both OpenGL configurations passed all 22 actions and returned to a focused launcher with the same SystemUI | Demonstrated for those actions |
| Interactive performance | The optional inline compositor reduced median time to the target screen by 23% in one comparison but slowed Settings scrolling | Keep the default while investigating frame times |
| No outstanding runtime faults | LatinIME restarted after SIGKILL in trial 615. An earlier VM run recorded an unidentified native fatal signal | Both causes remain open |
| Physical J72t Home and input | Earlier native Android startup reached framework completion but failed display/focus | Incomplete |
| Physical boot under 30 seconds | No successful current-candidate physical timing | Unverified |
| Physical graphics acceleration | Isolated PowerVR tests and simulated import tests passed, full Android presentation remains unverified | Incomplete |
| Working hardware drivers under Android | Physical Wi-Fi connectivity, audio, charging, sleep and combined touch/display remain unverified | Incomplete |
| Matching complete physical candidate | Private archive and image audit passed, including firmware, modules, graphics symbols and dependencies | Offline preparation complete |
| Reliable recovery on this candidate | Disposable FAT rollback passed, early hardware hangs and current-candidate timed recovery remain unverified | Incomplete |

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

- [Recorded boot, PowerVR image binding and rollback](boot/h4-vm-bind615.md)
- [OpenGL comparison and Vulkan startup failure](boot/h4-renderengine614.md)
- [Cold boot recording and PowerVR row alignment experiment](boot/h4-vm-pitch613.md)
- [VM startup and navigation](boot/h4-yuv-navigation608.txt)
- [Earlier instrumented VM failure and repeats](boot/h4-full605-navigation.md)
- [Complete image audit](boot/h4-yuv-audit610.txt)
- [Expanded graphics symbol audit](boot/h4-yuv-symbol-audit611.txt)
- [Simulated boot-volume rollback](boot/h4-yuv-entry-fat608.txt)
- [Package and archive details](TEST-RESULTS.md)

The private archive is
`/home/j72build/android16/private-0e82d1c5/j72t-yuv-complete609.zip`.
Its SHA-256 is
`60262c9c8bdb76f1223ba2cb5de4e08755e875fe7ff6ed91afeb2aa3855b5af1`.
It is a physical diagnostic candidate requiring a hardware trial.
