# J72t Android completion checkpoint

Reviewed January 2, 2027 against the goal of working VM and drivers with
full boot under 30 seconds. The overall goal remains incomplete.

| Requirement | Current evidence | Completion |
| --- | --- | --- |
| App launch and scrolling | [712 B](boot/h4-launch-rows713.md) passed combined startup and navigation. Home appeared in 27.22 s, tracking took 44 ms and Settings opened in 1.25 s. [Recorded VM tour](https://raw.githubusercontent.com/7877887787787887/iOS-repo/163896daa486ef707f296bba2e1dc07d0751bf5d/J72t-Android16-712B-navigation-60fps.mp4) | Across 712 A to D, 7 of 24 swipes had gaps over 25 ms. Three startup audits were incomplete. 714 combines the new driver with the earlier Settings and timing changes. Offline files verified, ARM64 KVM retest pending. |
| Device display diagnostic | [713](boot/h4-launch-rows713.md#713-device-diagnostic) reproduced the archive exactly and passed package, profile isolation and disposable FAT rollback tests. | Host-only. No physical staging, boot, panel or input verification. |
| VM startup and memory | [711 B and C](boot/h4-memory711.md) passed combined startup and navigation checks. Home appeared in 26.65 and 28.18 s. The app drawer opened at 27.89 and 29.46 s. | VM-only logging and heap changes. Four of 12 swipes had gaps over 25 ms. Settings took 1.22 to 1.28 s to appear. Physical startup remains unverified. |
| Exact device images in KVM | [709 A to C](boot/h4-pair709.md) used both 708 images. Home appeared in 26.11 to 26.44 s. All three navigation runs completed. | Each combined startup audit lacked required evidence. Seven of 18 swipes had gaps above 25 ms. The VM used a different kernel and display. |
| Device display package | [708](boot/h4-scroll708.md) reproduced the ZIP byte for byte. Three-buffer ARM64 pixel tests passed. Median synthetic drawing fell from 4.630 to 2.523 ms. | Offline checks reject missing framebuffer data and NVMe overlap. Physical display, touch and recovery remain unverified. |
| VM drag and tap response | [705 to 707](boot/h4-travel707.md) tested two compositor timing profiles. 705 C reached Home in 26.69 s with 34.71 ms estimated drag delay. The decoded video had no stationary ticks during the six sampled mid-drag windows. | Five large jumps remained. App launch delays, two incomplete combined audits and variable scroll gaps rule out a sustained 60 fps claim. |
| VM tile compositor and graphics | [706 A](boot/h4-travel707.md#separate-graphics-guest-706-a) passed tile reuse on all 192 swipe frames, EGL and YUV readback, service checks and PowerVR library probes. | Separate unlocked guest. The VM has no physical GPU. |
| VM Settings touch and recording | [704 C and D](boot/h4-pointer704.md) passed cold navigation with Home at 27.05 and 27.39 s. Median first list motion fell from 65.27 to 51.39 ms across 12 swipes per pair. | Four swipes still had gaps over 25 ms. Recorder and guest both changed. Physical latency remains unmeasured. |
| VM Settings first layout | [702 and 703](boot/h4-settings703.md) isolated three layout passes. Corrected 703 B and C passed with Home at 26.63 and 26.20 s. | The first version crashed Settings. Both corrected runs used the guarded layout change. Median tap to layout was 1.07 s and five of 12 swipes had gaps over 25 ms. Keep experimental. |
| VM Settings and tap response | [700 and 701](boot/h4-settings701.md) passed four cold navigation checks. Home appeared at 26.62 to 27.05 s. | Settings layout took 1.14 s on 701. Five of 12 swipes had a gap above 25 ms. Keep the app image experimental. |
| VM scrolling driver | [699 A, B and D](boot/h4-scroll699.md) passed the combined check. Home appeared in 25.31 to 27.21 s across four boots. C lacked the Clock restore log. | Median driver processing fell 24.7% across measured scroll frames. Drag increased to 53.16 ms and 11 of 24 swipes still had gaps above 25 ms. Keep 699 experimental. |
| VM tap response and memory | [698 B, C and D](boot/h4-reserve698.md) passed the combined check. Home appeared in 25.76 to 26.64 s across four boots. A lacked a Files redirect record. | Files reused its process on all three full passes. Median Settings and Files layouts still took 1.06 and 1.11 s. Drag increased to 51.82 ms. Keep 698 experimental. |
| VM launch rendering | [697 A and B](boot/h4-still697.md) passed the combined audit. Four cold boots showed Home in 26.25 to 27.45 s. Two startup audits were incomplete. | Median time for the affected frames fell 36 percent. Files openings were slower, and 11 of 24 swipes still exceeded 25 ms between changes. Keep 697 experimental. |
| VM tap and scroll response | [696 F](boot/h4-copy696.md) passed the combined check. Home appeared in 26.50 s. The three icons reacted in 42 to 77 ms, and layouts took 0.81 to 1.12 s. | Ten of 24 swipes across four runs still had gaps over 25 ms. Keep 696 experimental. |
| VM rapid navigation | [695 B](boot/h4-rapid695.md) passed the combined check with Home at 26.74 s, drawer at 28.02 s and 13 inputs in 13.48 s. | Icon feedback took 38 to 69 ms. Five of six swipes had content gaps over 25 ms. Keep 695 experimental. |
| VM 691 and 693 | [Boot and gesture tests](boot/h4-blend694.md) recorded three 693 Home times of 27.20 to 28.27 s. A and C passed the combined audit. B lacked consistent LMKD monitor evidence. | Settings and Files opened faster. Six of 18 swipes had a gap above 25 ms. Keep the earlier scrolling comparison. |
| Device diagnostic 694 | [Offline archive](boot/h4-blend694.md#device-diagnostic-694) passed rebuild, image, signature, isolation and simulated rollback checks. | Optional test only. Physical display, recovery and latency remain unverified. |
| VM 687 and 688 | [Gesture and tap measurements](boot/h4-response690.md) found 3 of 18 swipes with long gaps on 687, down from 7. Home in 26.11 to 26.70 s. | One combined pass on 687. Estimated drag delay remains about 52 ms. |
| Device 689 and graphics VM 690 | [Offline package](boot/h4-response690.md#j72t-device-diagnostic-689) matched two builds and simulated rollback. [Separate VM](boot/h4-response690.md#graphics-vm-690) passed four graphics probes and confirmed boot by 19.18 s. | No physical GPU in KVM. No physical installation, boot or recovery test. |
| VM 683 to 686 | [Tap and scroll checks](boot/h4-restore686.md) recorded Home in 26.62 to 27.52 s across three 686 cold boots. Clock reopened in 321 to 349 ms. A and C passed the combined audit. B had conflicting ART records. | The VM compositor handled all 12 matching restore frames directly. Seven of 18 swipes still had a gap over 25 ms. Physical performance remains unverified. |
| VM 678 to 681 and app response | [Launch and scroll tests](boot/h4-launch682.md) measured four 681 Home times from 26.09 to 27.50 s. A and D passed the full audit. B and C recovered individual records only. | Median fade work dropped 16 percent. Settings and Files took longer to appear. Keep 677 as reference. |
| Device diagnostic 682 | [Package checks](boot/h4-launch682.md#device-diagnostic-682) verified matching rebuilds, signatures, isolation and simulated rollback. | Optional offline build. Physical boot and drivers are unverified. |
| Tap delay and scroll timing | [VM 675 through 677](boot/h4-cadence677.md) compared two phase offsets and the AOSP tablet heap targets. All three 677 runs passed with Home in 26.70 to 27.89 s and drawer in 28.06 to 29.21 s. Fifteen of 18 swipes stayed within 25 ms between changes, compared with five of 12 on 673. Median time to first motion was 67 ms. | Scrolling improved in this sample. App starts still take about a second. VM only. This experiment used 674 as its device reference. |
| Tap response and Files transition | [VM 668 through 673](boot/h4-workspace671.md) cut median Home icon feedback from 53.35 to 36.44 ms in 671. Both 673 cold boots passed, with Home at 25.13 and 26.66 s. A raised opaque Files frame took 3.94 ms in 673 B | 7 of 12 swipes in 673 still had gaps over 25 ms. Later low-memory kills remain |
| Device diagnostics 672 and 674 | [Offline package](boot/h4-workspace671.md) combines the uninstrumented launcher and raised-bar composer. Two builds matched. All 306 mismatched profiles were rejected and disposable FAT rollback passed | Physical iPad display, touch, PowerVR and cold boot remain unverified |
| Tap timing and scroll cadence | [VM 667](boot/h4-trace667.md) traced 12 taps. Median input delivery took 2.31 ms, pre-draw to buffer post took 32.35 ms and first preview took 58.47 ms | 9 of 48 swipes still had gaps over 25 ms. One of eight combined checks passed with focus at 27.56 s. Hardware untested |
| Home rendering and feedback | [VM 664 and 665](boot/h4-home666.md) measured direct Home composition. Median time fell from 9.33 to 8.28 ms with whole rows. Two 665 runs passed with Home at 24.52 and 25.40 s | The third run lacked a complete ART result. Median feedback took 62.36 ms and six of 18 swipes still had gaps over 25 ms |
| J72t diagnostic 666 | [Device package](boot/h4-home666.md) isolates the 665 composer on top of 663. Two builds matched. All 240 mismatches were rejected and disposable FAT rollback passed | Offline only. Physical iPad boot, performance and recovery remain unverified |
| First app launches | [VM 660 to 662](boot/h4-fade663.md) tested half window scales and a shorter splash fade. Three runs passed the combined check with Home at 24.52 to 25.82 s. In 662 C Settings appeared in 1.29 s, Files in 1.09 s and Clock in 0.82 s | Initial response still took 49 to 82 ms in 662 C. Swipes had gaps up to 35.62 ms in that run. Six other runs lacked full audit evidence |
| J72t diagnostic 663 | [Device archive](boot/h4-fade663.md) changes only the launch overlay and its image bindings from 657. Repeat builds matched. All 210 mixed combinations were rejected and disposable FAT rollback passed | Offline only. Hardware boot, display, input and recovery remain unverified |
| Tap response and scroll cadence | [VM 658 and 659](boot/h4-reuse659.md) measured buffer reuse and SurfaceFlinger timing. Both 659 short-contact runs passed the combined checks. C reached Home at 25.24 s and all six Settings swipes had gaps under 18.4 ms | B had a 42.89 ms gap. C still took 58 to 82 ms for local feedback and 1.03 to 1.63 s for app screens. VM only |
| J72t diagnostic 657 | [Device archive](boot/h4-lift657.md) includes the 656 composer. Two builds matched, all 182 cross-profile substitutions were rejected, and disposable FAT rollback passed | Offline only. The physical screen, touch, PowerVR, power, recovery and boot time still need hardware tests |
| Scroll pacing and raised taskbar | [VM 656 C](boot/h4-lift656.md) passed the full checks with Home at 24.70 s and drawer at 25.92 s. Raised taskbar took 3.56 ms. Five swipes showed 59.52 to 59.68 changes/s | First swipe showed 54.67 changes/s with three delayed presentation requests. A and B failed the original log checks. This driver has only been tested in the VM and in ARM64 pixel comparisons |
| Lock screen, tap response and scrolling | [VM 654](boot/h4-shade655.md) passed three combined runs with Home at 24.30 to 25.26 s and drawer at 25.60 to 26.57 s. First local changes took 50 to 82 ms. F captured all 631 navigation previews | Three of eight 654 attempts passed the complete audit. Settings took 1.44 to 1.73 s on passing runs. One swipe gap reached 34.64 ms |
| J72t package 655 | [Offline validation](boot/h4-shade655.md) passed repeat generation, package checks, 156 mixed-profile rejection tests and simulated FAT rollback | Uninstalled. Physical panel, PowerVR, input, power, boot time and recovery remain open |
| Tap latency and scrolling | [652 and 653](boot/h4-bands653.md) reduced over-budget compositor intervals from 41/700 to 38/1737 on the original gestures. Short-press run H reached Home in 27.45 s and the drawer at 28.65 s. Six swipes gave 57.88 to 59.84 visible changes/s | D and H passed the full VM audit out of eight runs. Settings still took 1.83 s to appear in H. One swipe had a 32.35 ms gap |
| J72t diagnostic archive | [653](boot/h4-bands653.md) built identically twice. Package, graphics policy, isolation, simulated preflight and disposable FAT rollback checks passed | Offline only. Physical display, acceleration, touch, recovery and time to Home remain unverified |
| App launches and drawer stability | [VM 651](boot/h4-grid651.md) reached Home in 27.55 to 29.25 s on three cold starts. All nine taps opened the intended apps. A and C passed the full checks with the drawer at 29.22 and 29.64 s | B opened the drawer at 30.94 s. Median first response was 56 to 79 ms by app. 41 of 700 sampled launch submissions exceeded the 60 Hz budget. Physical timing remains open |
| App launch and direct composition | [VM 648 F](boot/h4-launch648.md) passed combined checks with Home at 27.99 s, drawer at 29.65 s, 19 direct drawer samples, 3 verified app fades and 59.66 / 59.80 changes per second on Settings swipes | Full app layouts took 1.41 to 2.14 s. One preview missed during Files startup. Earlier runs lacked complete evidence. Physical iPad and reliable cold starts remain open |
| First visible tap response and startup | [VM 646](boot/h4-feedback646.md) recorded 56 to 81 ms for Settings, Files and Clock across four fresh snapshots. D passed the combined checks with Home at 27.65 s and the drawer at 29.64 s | Full screens took 1.84 to 2.59 s. A and B needed a second swipe. Physical touch and panel latency remain unmeasured |
| Cold boot with startup logs and display checks | [VM 642](boot/h4-history642.md) reached Home in 24.87 to 26.56 s on four fresh snapshots. A, B and D passed the combined SystemUI, focus, CPU, direct composition and navigation checks with the drawer open by 28.21 s | C stayed on Home after the first swipe. Six measured Settings swipes ran at 57.58 to 59.98 changes per second. Actual iPad drivers and boot time remain unverified |
| Default lock screen and charging | [Trial 641](boot/h4-motion641.md) Base E matched Home at 25.82 s and the app drawer at 27.43 s. Half B verified SystemUI start, bind and startup completion, plus Launcher focus by 27.43 s. Wired charging animation cleared in Files | Separate VM results. Two other runs exceeded 30 s. The half-duration settings remain optional |
| CPU monitoring and cold boot | [VM 640](boot/h4-policy640.md) restores virtual CPU policy reporting. B matched Home at 26.58 s and the drawer at 29.38 s. G confirmed focus by 26.93 s and matched Home at 27.36 s. D needed 33.70 s | Two complete visual tours. G failed the final Files check. Startup logs incomplete and physical drivers unverified |
| Cold boot with default keyguard | [VM 639](boot/h4-keyguard639.md) uses the 635 system image and two additional vendor overlays. Two fresh starts matched Home after a normal swipe at 26.91 and 26.95 s. Run B matched the drawer at 29.77 s | Visual VM result. Initial focus time and hardware behavior unverified |
| System server graphics crash | Both 638 tours crashed in the SwiftShader path. Two 639 tours with app snapshots off returned to focused Home without a detected crash. Bluetooth starts off in both profiles | VM mitigation. Early service evidence incomplete |
| VM reaches interactive Android within 30 seconds | Three [trial 637](boot/h4-scanlines637.md) cold runs reached Home at 18.48–18.92 s, confirmed enforcing boot completion by 19.26 s and Launcher focus by 20.15 s. The drawer appeared by 22.72 s | Demonstrated in the VM |
| Virtual display recovery | After a forced preparation failure, trial 634 required fresh validation and passed 22 actions. The next submission took 525 ms after cleanup. The previous build retried without validation | Tested in the VM. Physical behavior remains unknown |
| VM navigation remains functional | Trial 637 matched 22 of 22 targets and returned to focused Home with the same SystemUI. The median match took 528.4 ms. Trial 633 had a separate keyboard run | Demonstrated in the VM |
| Interactive performance | Trial 637 reduced median Home composition to 12.35–12.61 ms from 13.70 ms in 634. Ten of twelve swipes measured at least 59.75 changes per second. The slowest measured 53.81 with a 39.37 ms gap | Further work needed |
| Simulated PowerVR image imports | Trial 621 recovered a 75 ms delayed padded import. The 225 ms stall triggered rejection and later full-size imports succeeded. All six cases passed with the untimed mapper | Tested under controlled delays, intermittent risks remain |
| Startup memory pressure | The control lost Permission Controller during direct reclaim. The trial 621 VM defers pressure monitoring until boot completion and verifies its activation | Tested in VM only |
| No outstanding runtime faults | The navigation run confirmed the controller froze normally and ExtServices completed cleanup. Intermittent keyboard cancellation, unrelated Binder callback throttling, notification delivery and a previous native fatal signal still need investigation | Incomplete |
| Physical J72t Home and input | Earlier native Android startup reached framework completion but failed display/focus | Incomplete |
| Physical boot under 30 seconds | No successful current-candidate physical timing | Unverified |
| Physical graphics acceleration | Isolated PowerVR tests and simulated import tests passed, full Android presentation remains unverified | Incomplete |
| Working hardware drivers under Android | Physical Wi-Fi connectivity, audio, charging, sleep and combined touch/display remain unverified | Incomplete |
| Matching complete physical candidate | Trial 635 adds fresh display validation after failed direct presentation to trial 633, with the J72t kernel and device tree | Prepared offline |
| Reliable recovery on this candidate | Trial 635 rolled back after all five simulated FAT faults. Early hardware hangs and timed recovery on the iPad remain unverified | Incomplete |
| Optional graphics formats | VM 636 reached focused Home at 19.57 s. The two unsupported formats accounted for 20 capability queries and zero allocation attempts. One swipe fell to 51.67 screen changes per second | Diagnostic allocator kept in the VM |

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

- [Trial 637 composer, cold boots, navigation, compressed logs and 60 fps recording](boot/h4-scanlines637.md)
- [Trial 635 device package, recovery and VM 636 format checks](boot/h4-revalidate635.md)
- [Trial 634 compositor recovery and 60 fps videos](boot/h4-revalidate634.md)
- [Trial 633 device package, ADBE validation and VM timing](boot/h4-panel633.md)
- [Trial 632 keyboard and 60 Hz scrolling measurements](boot/h4-keyboard632.md)
- [Trial 631 Home and dock changes](boot/h4-home631.md)
- [Trial 621 PowerVR import and pressure tests](boot/h4-mapper621.md)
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
`outputs/ipad5-android16/VM-635/j72t-revalidate-complete635.zip`.
Its SHA-256 is
`11d212e8ae5001542865a962eb3cbc4f7ea8b5bee91c1df56cd1f60bac31fc11`.
It is a physical diagnostic candidate requiring a hardware trial.
