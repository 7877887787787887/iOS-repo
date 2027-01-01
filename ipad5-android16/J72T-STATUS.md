# Android 16 on iPad 5 cellular · J72t

**January 1, 2027 · iPad6,12 · Apple A9 S8003 · API 36**

An earlier iPad trial reached Android framework completion at about 53 seconds.
Launcher3 had no input focus and SystemUI crashed. The current tablet321 pair
has passed offline checks and a VM test. A working Android Home screen on
this iPad remains unconfirmed.

A new trial with the unchanged tablet321 system image, CPU flexible-YUV
allocator and VM-specific vendor changes reached Home at 23.850 seconds,
confirmed focus at 24.899 seconds and matched the drawer at 25.676 seconds.
All 22 actions passed. The median first sampled change took 591.6 ms.
The separate iPad candidate passed offline entry and rollback tests.
[VM and entry checks](TEST-RESULTS.md#yuv-diagnostic-entry-and-tablet321-vm).

The exact YUV candidate also passed the full offline image audit, including
firmware, module reachability, library dependencies, 16 KiB alignment,
package signatures and the selected graphics imports.
[Audit evidence](TEST-RESULTS.md#full-yuv-candidate-image-audit).

An isolated VM test also verified that a normal `untrusted_app`
process could allocate RGBA and RGBX hardware buffers with SELinux enforcing.
The physical PowerVR buffer-import and display path remains the key blocker.
An opt-in allocator diagnostic now records the failing device and buffer
details in addition to errno; it passed an injected-error VM test. Its
separate host-only package and image binding have been verified; physical
staging and testing remain outstanding.
The earlier physical `-12` allocation result is a generic Android
`NO_RESOURCES` mapping, not proof of the underlying ioctl errno. The same
trial subsequently hit a separate Skia texture-format crash after a temporary
local-allocator switch. A new opt-in diagnostic also covers local display
buffer creation; it has passed a simulated-error VM test and its host-only
package has been verified. It has not been physically staged or tested.
The current image's intended BGRA compositor binary is present and its source
format-selection change passes host regression checks. Its physical EGL
import and panel behavior remain unverified.
An ordinary VM app confirmed ANGLE/SwiftShader BGRA texture upload and pixel
readback, then imported RGBA and BGRA Android HardwareBuffers into EGL and read
their pixels. Four-corner checks also passed both formats at 1536×48,
1233×48 and 1536×2048 in the VM, including buffers requested with GPU usage
only. Native iPad GPU rendering remains unverified.

## Build and startup

| Component | Strongest evidence | Remaining work |
| --- | --- | --- |
| Storage layout | Earlier iPad trials mounted read-only system and vendor images with temporary writable data and metadata. | Verify persistence and recovery before any permanent installation. |
| AOSP test build | Android 16 ARM64 userspace and the framework were built. | Test the current pair on the device. |
| system.img | 1,409,286,144 bytes. Header and bound digest passed. | Native trial of this exact pair. |
| vendor.img | 134,217,728 bytes. Header and bound digest passed. | Native trial of this exact pair. |
| ARM64 kernel, device tree and initramfs | Earlier kernels ran on J72t. The H4 kernel configuration, device tree and ramdisk binding passed offline checks. | Verify the current runtime handoff. |
| Early boot, first and second stage init | Earlier iPad trials progressed through mounts and Android service startup with SELinux enforcing. | Recheck remaining device denials under the current build. |
| Zygote, System Server, Package Manager, Activity Manager | Physical trial 82a606a8 reached these at 20.032, 23.671, 27.419 and 44.162 seconds. | Repeat on the current pair. |
| SystemUI and Launcher3 | Both started on physical hardware. The launcher lacked focus and SystemUI crashed during graphics buffer import. | Present and interact with Home reliably. |
| Boot animation | Start and exit observed in guest logs. | Confirm visible animation on the iPad panel. |
| Home and navigation | VM trial 608 passed 22 actions. Home appeared at 23.850 seconds and input focus at 24.899 seconds after launch. | Verify the physical panel and touchscreen together. |

## Boot and recovery

| Component | Verified status |
| --- | --- |
| Orchard and Omarchy A | Linux ran on the physical iPad. Several Android cold trials reached kernel and userspace startup. |
| Live kernel switch | A reliable switch while the internal NVMe root remains active is unverified. |
| iPadOS and Omarchy preservation | Staging retained the existing boot default and sibling files. Isolated trials do not establish a safe permanent layout. |
| Automatic fallback | Some failures returned to Omarchy, including a 300-second timeout. Early hangs and all failure modes remain unverified. |
| Return to iPadOS | iPadOS USB identity was observed after a failure. A controlled Android-to-iPadOS switch remains unproven. |
| Direct iPadOS-to-Android launch | No demonstrated handoff, working Dopamine launch integration or permanent triple-boot selector. |
| iPadOS app | Unsigned J72Check IPAs exist. The app verifies a board and files. It cannot boot Android. Signing, installation and physical app verification remain unconfirmed. |

## Drivers

| Component | Evidence | Open test |
| --- | --- | --- |
| CPU | A9 kernel support on hardware. Physical recovery trials used one CPU. The VM uses two virtual CPUs. | Both cores during native Android use. |
| NVMe | Physical image mounts succeeded. | Reliable live handoff and persistent storage. |
| Apple Z2 | 1,110 physical input reports and 2,054 position events. | Android touch-to-display latency. |
| PowerVR and Vulkan | Kernel initialization and isolated GPU readback passed for all 3,145,728 pixels at 1536 × 2048. | Stable Android composition and presentation on the panel. |
| Apple display controller | The physical Linux panel ran at 1536 × 2048 and 60 Hz. Isolated framebuffer imports succeeded. | Android scanout and sustained 60 FPS. |
| Android renderer | The tablet321 vendor selects SwiftShader with ANGLE. A separate PowerVR HAL is packaged. | Native acceleration under the full Android service stack. |
| BCM4355 Wi-Fi | Firmware initialized and wlan0 appeared. Offline service and library checks passed. | Android association and sustained traffic. |
| Bluetooth | Patch loaded with an address warning. | Pairing and reconnection. |
| Audio | Speaker PCM device detected and virtual playback tested. | Audible speaker output and microphone recording under native Android. |
| Battery and charging | Battery readings were available. Earlier trials discharged on USB. | Reliable charging under load. |
| Sleep and wake | VM display cycle passed. | Physical suspend and resume. |
| Cellular and camera | Cellular deferred. Camera incomplete. | Physical integration. |
| Firmware | All 21 vendor firmware files matched kernel copies. | Exercise each device on the current build. |
| Kernel modules | All 41 indexed modules were reachable from 15 load targets. | Confirm live driver binding and function. |

## Experimental PowerVR allocator metadata

VM diagnostic 535 found that Mesa selected its generic fallback for seven
real Android guest allocations. The allocator reported linear buffers, while
Mesa reported an unknown modifier, so the experimental import correctly
rejects them. VM diagnostic 536 retrieved matching layout metadata through
the vendor Mapper 5 library for all seven buffers. A bounds-checked layout
decoder and imported-handle adapter passed malformed-input and cleanup
tests. The experimental driver can now call a device-specific provider when
Mesa reports an unknown layout. Host mock and Android VM diagnostics passed;
end-to-end Vulkan import and physical J72t behavior remain unproven. A
declared-HAL provider passed VM tests using Android's real Binder service
manager, allocator and mapper. A bounded resolver passed real VM allocator
restart and paused-service tests, as well as concurrent metadata queries.
Vendor mapper calls, Android property startup and enforcing policy have since
passed a full VM boot probe; physical GPU behavior remains unverified. The AHB
extension remains unadvertised.
The prototype now also rejects image dimensions, pitch or image requirements
that exceed the actual backing. This fixes a gap found in its old simulated
fixture; the changed source passed host regressions and an Android ARM64
object compile. A separate experimental ICD was subsequently linked and
loaded in a no-GPU Android guest. Physical PowerVR testing remains outstanding.
The importer also now rejects plane metadata referring to a different fd;
simulated direct and provider-fallback cases passed, and the revised ICD
loaded in a no-GPU guest. It also loaded in a full enforcing Android VM through
the SP-HAL namespace with generated linker configuration and the
SurfaceFlinger security domain. Its AHB import branch and conservative check
still need physical validation.
In a separate full-Android VM test, a VM-only ICD hook called the driver's
actual mapper-provider lookup with a real buffer: the correct pitch passed
and an incorrect pitch failed. That test did not exercise Vulkan GPU import.
A later VM trial also reached that hook from a normal `untrusted_app` using
an explicit test-only SP-HAL lookup; normal Vulkan driver selection and
physical GPU behavior remain unverified.
[Diagnostic and evidence](TEST-RESULTS.md#bounded-binder-resolver-and-real-hung-allocator-vm-diagnostic-552).

## Performance and next acceptance test

VM trial 496 passed all 22 actions. Android reported completion at 20.802 s,
Home appeared at 24.761 s, and Launcher3 gained focus at 24.983 s.
The prepared runner reached the drawer in **28.0794 s**, including launch
setup but excluding reusable disk creation. The experimental setting
improved nine actions and slowed thirteen. Trial 496 missed two captures
in each swipe. Keep the default setting. Neither trial establishes 60 FPS.

Physical trial 82a606a8 reported framework completion at about 53 s.
The captured stream included 479 PRIME import failures and 34 GL abort
messages. The completion property stayed set through compositor restarts.
This was an earlier build. The physical sub-30-second goal remains open.

### Offline archive recheck

Both decompressed images in J72t-Android16-Tablet321-OFFLINE.zip matched
the included trial/images.sha256 on December 31. These hashes identify
the archived files for comparison with future physical trial logs.

| Image | SHA-256 |
| --- | --- |
| system.img | `7158b7019d01b9c8684a20b19664f1162bb77652cc158324b492270d4560a774` |
| vendor.img | `2e13bba179650c3f809623f92626dacf99a08cb11f9061a05b541cde79e2d1ae` |

The next physical milestone requires a visible launcher with input focus,
a successful touch gesture opening the drawer, and a return Home without
a compositor restart. Record the image hashes, startup time, USB availability
and recovery outcome for that trial.

## Evidence

- [Physical trial records](TEST-RESULTS.md#physical-cold-trials-on-2026-12-27)
- [Physical service timings and display failures](TEST-RESULTS.md#usb-service-trial-and-the-j72t-panel)
- [Offline package audit](TEST-RESULTS.md#offline-j72t-package-audit-486)
- [Graphics import audit](TEST-RESULTS.md#offline-graphics-import-audit-487)
- [Prepared VM trial 491](TEST-RESULTS.md#prepared-panel-recording-491)
- [VM comparison 495 and 496](TEST-RESULTS.md#vm-compositor-phase-comparison-496)
- [J72Check source](ipad-app/J72Check.swift)
# Latest VM integration result

The full Android VM reached boot completion with SELinux enforcing, and a
VM-only diagnostic passed with the declared graphics allocator and mapper.
Launcher3 was reported displayed in that same VM boot. Details and limitations:
[full boot test](TEST-RESULTS.md#full-android-boot-and-mapper-diagnostic-in-the-vm).
This does not establish working PowerVR acceleration, touch interaction, or a
usable Android home screen on the physical iPad. Those remain to be tested and
fixed when the iPad is available.

The latest provider also rejects incorrect color-component metadata. A new
enforcing VM boot tested real RGBA, RGBX and BGRA allocations through it.
[Results](TEST-RESULTS.md#mapper-color-component-validation-and-full-boot-vm-retest).
It also checks that the reported plane fits inside its DMA-BUF; boundary tests
and another full VM boot passed. [Results](TEST-RESULTS.md#mapper-plane-backing-size-validation-and-full-boot-vm-retest).

An offline tablet321 boot-entry planner now verifies the package and models an
Orchard entry. It has not installed or tested an entry on the iPad.
[Results](TEST-RESULTS.md#tablet321-offline-physical-entry-preparation).
Publication and rollback were also tested on a disposable FAT filesystem with
the real trial payloads and a synthetic Omarchy entry. [Results](TEST-RESULTS.md#tablet321-entry-on-a-disposable-fat-filesystem).
The writer now recognizes tablet321 as a separate pinned profile, tested on a
disposable FAT volume. It has no live installation command or registered
entry. [Results](TEST-RESULTS.md#tablet321-entry-writer-profile).
The Pi-side read-only H4 preflight now supports tablet321; its tests simulated
the device and SSH. The actual iPad preflight remains outstanding.
[Results](TEST-RESULTS.md#tablet321-read-only-live-preflight-preparation).

An opt-in allocator diagnostic preserves and reports the actual PRIME import
error through logging and cleanup. It passed host failure-path tests and an
Android VM boot; the physical failure still needs diagnosis on the iPad.
[Results](TEST-RESULTS.md#diagnostic-allocator-prime-error-preservation).
A VM-only controlled ioctl failure also confirmed the diagnostic error was
logged and returned under enforcing Android. [Results](TEST-RESULTS.md#controlled-prime-failure-inside-android-vm).
That allocator is now in a separate, verified host-only vendor and initrd
candidate; the original system image is referenced unchanged. It has not been
installed or booted. [Results](TEST-RESULTS.md#separate-tablet321-prime-diagnostic-package).
The same allocator and system image passed another full Android VM startup
with explicitly compared virtual-hardware adaptations. The physical candidate
itself remains unbooted. [Results](TEST-RESULTS.md#diagnostic-package-and-adapted-android-vm-boot).
The adapted VM also passed 22 sampled navigation actions with the diagnostic
allocator. The physical display, touch response and boot time remain untested.
[Results](TEST-RESULTS.md#diagnostic-allocator-vm-navigation-and-sampled-timing).
The diagnostic package now has a separately tested entry profile and read-only
preflight; neither has been run on the iPad. [Results](TEST-RESULTS.md#prime-diagnostic-entry-and-read-only-preflight).
In a separate enforcing VM boot, a system-path process loaded the experimental
mapper provider through the exported SP-HAL namespace using a real Android
hardware buffer. App-domain policy decisions were also audited offline; actual
app-process loading and physical GPU behavior remain unverified.
[Results](TEST-RESULTS.md#system-path-sp-hal-mapper-probe-and-app-policy-audit).

A disposable Android VM now exercises the actual experimental PowerVR ICD
memory-import code with a real Android hardware buffer and mapper, using a
simulated GPU winsys. Valid import and invalid-layout cases passed; the normal
ICD remains unchanged. Physical GPU import and Android presentation on the
iPad still require hardware testing.
[Results](TEST-RESULTS.md#real-android-hardware-buffer-import-through-the-experimental-icd-in-a-vm).

The VM-only real-buffer ICD import check now also passes in an ordinary
`untrusted_app` process under enforcing SELinux. This uses an explicit test
hook and simulated winsys; native GPU import and presentation are still
unverified.
[Results](TEST-RESULTS.md#app-domain-experimental-icd-import-with-a-real-android-buffer).

The more complete host-only local-display diagnostic now has its own pinned
entry and read-only preflight. Simulated preflight, profile-isolation and
disposable boot-volume tests passed; it is not installed or tested on the
iPad. [Results](TEST-RESULTS.md#local-display-diagnostic-entry-and-preflight-preparation).

A separate host-only display diagnostic now combines the mode-3 error
logging with YV12, FP16 and RGB10 client-format support. Reproducible builds,
host format checks, package binding and a 522-path vendor comparison passed.
The combined candidate has passed an adapted Android VM test but has not run
on the iPad. Its entry and preflight are prepared offline.
[Results](TEST-RESULTS.md#combined-display-diagnostic-and-client-format-candidate).

The combined diagnostic allocator has now run in an adapted full Android VM
using virtual ADBE. An ordinary app allocated FP16 and RGB10 buffers and
passed the existing RGBA/BGRA software-rendering checks. Physical ADBE,
PowerVR, physical pixel correctness and iPad startup remain unverified. [Results](TEST-RESULTS.md#combined-allocator-under-a-full-android-vm).

The combined diagnostic now has a distinct pinned entry and read-only
preflight. Mocked preflight, five-profile isolation and disposable FAT
rollback tests passed. It remains unstaged and untested on the iPad.
[Results](TEST-RESULTS.md#combined-diagnostic-entry-and-preflight).

The combined allocator's FP16 and RGB10 buffers have now passed four-corner
EGL pixel checks in the software-rendered Android VM. An unguarded VM run had app SELinux denials for a vendor Mesa property; an
experimental guarded run is described below. Physical rendering remains unverified.
[Results](TEST-RESULTS.md#fp16-and-rgb10-android-buffer-pixel-readback).

An experimental Mesa patch avoids the VM app's restricted vendor-property
lookup without changing SELinux. The guarded VM-only driver passed the app
graphics checks with no retained matching denial; an unguarded control
reproduced it. A non-hook guarded ICD was built but has not run on the iPad.
Its UID-based behavior and possible effect on authorized app settings need
review before integration.
[Results](TEST-RESULTS.md#experimental-mesa-app-property-guard).

A separate diagnostic allocator now supports CPU-only flexible YUV by
selecting its existing YV12 layout. An ordinary Android VM app passed
three-plane CPU readback after the original allocator failed allocation;
GPU, camera and protected requests were not broadened. The new host-only
candidate is not staged or tested on the iPad, and GPU YUV import remains
unimplemented.
[Results](TEST-RESULTS.md#cpu-only-flexible-yuv-allocator-candidate).

The experimental Mesa legacy YUV fallback now bounds descriptor copies and
checks plane counts. Host sanitizer tests and the enforcing VM graphics
regression passed. The VM reported boot complete at about 23.7 seconds.
Physical Android rendering and GPU YUV import remain open.
[Results](TEST-RESULTS.md#mesa-legacy-buffer-descriptor-bounds).
