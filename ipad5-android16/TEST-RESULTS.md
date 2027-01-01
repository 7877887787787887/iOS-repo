# J72t iPad Android 16 build and runtime audit

## Ordinary app to experimental PowerVR mapper in a VM

In a full enforcing Android KVM boot, an `untrusted_app` allocated a real
128×128 RGBA HardwareBuffer and explicitly loaded the VM-only PowerVR test
HAL through the SP-HAL loader function resolved from `libvulkan.so`. Its
test-only ICD hook invoked the driver's actual mapper-provider lookup: the
real layout passed and a deliberately wrong pitch failed. The verifier tied
the result to the app PID/UID, its untrusted-app allocator and mapper service
lookups, and the preceding ordered RGBA/BGRA EGL buffer tests. A modified
app success record was rejected. The separate SurfaceFlinger-domain probe
and Launcher3 display were also reported in the same boot.
[VM record](boot/app-pvr-mapper-vm588.txt).

The VM-only test APK SHA-256 is
`cfee93a04e652110ad4a559ea27ebc925d94d8ccc3eb29603ffe037e339baaf1`.
The adapted VM system image SHA-256 is
`6c06e58b6fccca8779db79291fd8a0c68cb206a14a0422eff0656e4b41b08d63`;
its vendor image is
`0f31e6daf676b18c85fc92c56ee8f5f20bc5d6739088ad21bf82274a85f394fe`.
The app explicitly uses a platform-private loader function for this probe;
it does not show that the normal Vulkan loader selects PowerVR, that the
full Vulkan memory import works, or that the iPad GPU or display works. The
test ICD's extra hook must never be installed on the iPad.

## PowerVR ICD-to-mapper connection in full Android VM

A disposable test-only ICD exposes a hook that calls the experimental
driver's actual `pvr_try_mapper5_layout` function. In an enforcing full
Android VM, a SurfaceFlinger-domain service loaded that ICD through the
exported SP-HAL namespace, allocated a real 128×128 RGBA HardwareBuffer,
and called the hook. The ICD's own `dlopen` resolved the declared mapper
provider, accepted the real buffer's layout, and rejected a deliberately
wrong pitch. Android service-manager records for the same probe PID confirmed
allocator and mapper lookups. The probe created a Vulkan instance and found
no physical GPU; the existing mapper probe and Launcher3 display also passed.
The verifier rejected a modified bridge success record.
[VM result](boot/pvr-icd-mapper-vm587.txt).

The hook is inserted only with `--vm-hook` and is not part of the normal
experimental ICD. A default rebuild matched the previous non-hook ICD bytes.
The hook ICD SHA-256 is
`0badd4c0a55f893bb4c5064f7b3744059574e3ad8cd4d5d4b8458ab16d7924c8`;
the VM probe is
`65d66a5423454959a0e74d3a967898065750a9b58aad9688f5a159614c06df0e`.
The adapted VM system and vendor image SHA-256 values are respectively
`c39bd3ea4753ba1a88f102de83a0fe702b0a339010a4aa2926a854f43a27349d`
and `0f31e6daf676b18c85fc92c56ee8f5f20bc5d6739088ad21bf82274a85f394fe`.
This is a metadata-connection test, not a call to the complete Vulkan memory
import branch. It does not test physical PowerVR execution, presentation or
the iPad, and the experimental extension remains unadvertised.

## Experimental PowerVR ICD in full Android SP-HAL namespace

A disposable full Android KVM boot used the plane-fd-validated experimental
ICD through a separate VM-only service. The probe checked its own SELinux
domain was `u:r:surfaceflinger:s0`, opened the generated linker configuration,
verified the exported `sphal` namespace, loaded the experimental Vulkan HAL
through `android_load_sphal_library`, enumerated six instance extensions,
created a Vulkan instance and found no physical GPU. Its init service exited
successfully; the verifier matched its UID/PID to the Android log record and
rejected an altered success record. SELinux was enforcing, the existing mapper
SP-HAL probe passed and Launcher3 was reported displayed in the same boot.
[VM record](boot/pvr-icd-sphal-vm586.txt).

The isolated guest used an enlarged VM vendor image with the experimental HAL,
ICD and Rogue library, a VM-only probe/service, and the existing software
renderer. Its image SHA-256 values were
`1625cabc9fe31346e744e24c564af9b90a7825e15a008c7e2c42a5c3bc63fc69`
for system and
`c06942331448c3b608ddefbf8c76581b7430a26fc885af9b0dc63bc89f018b73`
for vendor. The probe SHA-256 was
`25277756c18545d895c1967edab00b009c352c76fa18f2edddd7cc4b60669d01`.
This improves on the earlier minimal guest's linker-path test; it does not
create a PowerVR device, execute the ICD's AHB import branch, render on the
physical GPU, or establish iPad display or touch behavior. No physical image
or iPad boot entry was modified.

## Experimental PowerVR plane-fd validation

The experimental AHB importer previously validated plane format, modifier,
offset and pitch but imported `handle->data[0]` without checking that the
gralloc plane metadata referred to that fd. A simulated direct-layout test
with mismatched plane and imported fds reproduced acceptance before the fix.

The importer now requires the one reported plane fd to equal the fd it will
import, on both the direct-linear and unknown-modifier provider paths. If
gralloc cannot report a plane fd, the provider fallback now fails closed.
This is conservative: a different fd that refers to the same underlying
buffer is also rejected until its identity can be established safely. The
earlier real Android VM fallback diagnostic reported `fd_match=1` for its
seven observed buffers; physical behavior remains unverified.

Simulated tests reject mismatched fds, unavailable gralloc metadata, undersized
backing and provider override of a mismatch while retaining valid imports.
The actual patched source cross-compiled for Android ARM64; a private ICD was
linked with prior build objects, matched prior exports and dependencies, and
two links from the same inputs matched byte-for-byte.
[Host test](boot/pvr-ahb-plane-fd-host584.txt),
[build record](boot/pvr-ahb-plane-fd-build584.txt).

The experimental ICD SHA-256 is
`8b663ea818a5d9fb392ceb9616f6d20e8d0413c9c11ca69ee4e88ee7bc04df03`.
It loaded through the experimental HAL and created a Vulkan instance in an
isolated guest without a physical GPU. The guest used a test linker path and
warned that generated Android linker configuration was absent.
[Guest record](boot/pvr-ahb-plane-fd-vm584.txt). No GPU-backed import, physical
iPad test, extension advertisement or production image installation occurred.

## Linked experimental PowerVR bounds-fix ICD

The backing-bounds fix below was linked into a separate Android ARM64
PowerVR ICD using existing private Mesa build objects. Before relinking, the
prior `pvr_device.c` object was recompiled and matched byte-for-byte; the
prepared versions of the four patched Mesa files matched the expected prior
source. The new library's exported symbols and dynamic dependencies matched
the earlier ICD, ELF LOAD segments were 16 KiB aligned, and host build RUNPATH
and private source paths were removed. Two separate links using the same
existing inputs produced identical bytes. [Build record](boot/pvr-ahb-linked-583.txt).

The stripped ICD SHA-256 is
`cce4bbad606aa29056796526274a24b2cc7b708776420e93fc81053c49af65ae`.
Its private WSL directory is
`/home/j72build/android16/private-0e82d1c5/pvr-ahb-bounds583`. It is not in
the iPad image or a release package.

An isolated ARM64 KVM guest loaded the pinned ICD through the experimental
HAL, enumerated six instance extensions, created a Vulkan instance and found no
physical GPU. The separate Android allocator Binder test also passed its
RGBA/BGRA transfers. [Guest record](boot/pvr-ahb-load-vm583.txt),
[pinned runner](boot/test-pvr-ahb-bounds-vm.sh). The guest reported a missing
generated linker configuration and used its test library path. This was not
a full enforcing Android boot, GPU-device creation, actual AHB import through
PowerVR, or physical iPad test. The AHB extension remains unadvertised.

## Experimental PowerVR AHB backing-bounds fix

Review found a real gap in the experimental PowerVR hardware-buffer import
path and its simulated-winsys fixture. The fixture's prior positive image was
128×64 pixels at 4 bytes per pixel with a 512-byte pitch, but its backing was
only 16 KiB. The import accepted it because the requested allocation size
matched the fd size; matching those values did not establish that the image
fit. With an explicit undersized-image regression, the old code failed the
test before the fix.

The experimental patch now rejects zero dimensions, zero or too-short pitch,
an incomplete last row, a zero image requirement and an image requirement
larger than the actual backing. The arithmetic uses division against the
remaining backing to avoid overflow. The check runs before importing the fd
or acquiring an AHB reference, including when the fallback mapper provider
accepts the layout. Valid positive fixtures now use a 128×32 image with a
16 KiB backing. Simulated tests separately cover an incomplete last row, an
oversized image requirement, too-short pitch, zero height and the fallback
provider path, plus the previous ownership and rollback cases.
[Host test](boot/pvr-ahb-bounds-host581.txt). The changed device source also
cross-compiled for Android ARM64 using the pinned Mesa build inputs;
[compile check](boot/pvr-ahb-bounds-android581.txt). The separate Mesa
format-and-usage mapping regression passed.

The earlier simulated-winsys positive image tests therefore did not prove
valid backing geometry; the corrected fixture and new checks supersede that
part of their evidence. This change is in the experimental, unadvertised
PowerVR AHB prototype only. A later private ICD link and no-GPU guest load are
described above. It has not been installed on the iPad or tested with a
physical GPU or display.

## GPU-usage-only HardwareBuffer VM checks

The ordinary-app test now repeats each panel-size RGBA and BGRA case with
only Android GPU sampling and GPU color-output usage requested. It imports
each HardwareBuffer into EGL without a CPU lock, clears four individual
corner pixels through GLES and reads back the expected RGBA colors. All six
GPU-usage cases and all six CPU-written cases passed at 1536×48, 1233×48 and
1536×2048 in one enforcing Android KVM boot. The verifier matched the ordered
records to the app's UID/PID and rejected an altered full-size BGRA result.
Android reported Launcher3 displayed. [VM record](boot/app-ahb-gpu-vm580.txt).

VM APK SHA-256:
`59c0f7f1384c9a2b72a5715c138291d26318a7624046c119420fcbee63c592aa`.
Adapted VM system image SHA-256:
`ee3ea93251daa89fb8b6bb268a2c4cf2f438a9db1328b527d7d47ebfa44d3cf9`.
GPU-only describes the requested Android buffer usage; the guest renders via
ANGLE/SwiftShader in software. The check samples four pixels per buffer and
does not establish physical PowerVR acceleration, scanout or touch.

## Panel-size HardwareBuffer-to-EGL VM checks

In a fresh enforcing Android KVM boot, an ordinary app allocated RGBA and
platform BGRA HardwareBuffers at 1536×48, 1233×48 and 1536×2048. For each
buffer it checked the returned descriptor and stride, wrote four different
colors at the corners using that stride, unlocked and waited for any fence,
imported the buffer as an EGL image, attached it to a GLES framebuffer and
read all four corners in RGBA order. All six cases passed using ANGLE and
SwiftShader. The verifier matched the ordered results to the same app PID and
UID, checked the allocator/mapper lookups, and rejected a modified full-size
BGRA result. The system-path SPHAL probe also passed, and Android reported
Launcher3 displayed. [VM record](boot/app-ahb-panel-vm579.txt).

VM APK SHA-256:
`fb693853c2b2b42b2fdecbc122e556e37eba1f7c38fd90e8be9728d6240076bb`.
Adapted VM system image SHA-256:
`ff0ec4602a31af16bc8a2ff81a8d38992984c7c3cc168f3c22a9ee14ce25bb17`.
Each case sampled four pixels, not the entire image. All allocations in that
test included CPU-write usage; a later GPU-usage-only VM test is above. Neither
verifies physical PowerVR, compositor presentation, the iPad panel or touch.

## Android BGRA HardwareBuffer-to-EGL VM check

The ordinary-app VM probe now tests Android's platform BGRA hardware-buffer
format (value 5) in addition to RGBA. It allocated the 1×1 buffer, wrote
BGRA bytes 191,128,64,255 through a CPU lock, unlocked and waited for any
fence, imported it as an EGL image, attached it to a GLES framebuffer and read
RGBA bytes 64,128,191,255. The same app and boot also passed RGBA hardware-
buffer import, ordinary BGRA texture readback, Binder allocator/mapper checks
and enforcing SELinux. Launcher3 was reported displayed. The verifier matched
the ordered records to the app UID/PID and rejected a modified BGRA result.
[VM record](boot/app-ahb-bgra-vm578.txt).

The signed VM test APK SHA-256 is
`2626827ef38a17abe8c9ef544cd3b18cfa3e73cb63ef5b801bd0d4123327b4a5`,
and the adapted VM system image SHA-256 is
`cf5dcff02394cba3e3a2004f1e86c3f01e80ee56e5f25a1a8b0e8e0fb7d45f7c`.
The BGRA value comes from Android's platform-private header, and the test uses
ANGLE/SwiftShader on virtual hardware. It does not test Skia's full rendering
pipeline, PowerVR, iPad panel presentation or touch.

## Android app HardwareBuffer-to-EGL VM check

An ordinary Android app allocated a 1×1 RGBA HardwareBuffer with CPU-write,
GPU-sampling and GPU-color-output usage. Its native test wrote bytes
64,128,191,255, unlocked the buffer, waited for any returned fence, imported
the buffer with `eglGetNativeClientBufferANDROID` and `eglCreateImageKHR`,
attached the EGL image to a GLES texture and framebuffer, and read the same
RGBA bytes back. SELinux was enforcing; the app's matching UID/PID and
allocator/mapper lookups, ANGLE/SwiftShader renderer, BGRA texture test and
ordered HardwareBuffer result were checked in the same VM boot. Android also
reported Launcher3 displayed. The verifier rejected an altered success record.
[VM record](boot/app-ahb-egl-vm577.txt).

The first native test APK compressed its library and Android did not locate
it in the preinstalled app. The successful APK stores the library
uncompressed and 16 KiB aligned; its ELF LOAD segments are 16 KiB aligned.
Its SHA-256 is
`a0e55a5bd3b9f0850284197282a8b6a8977498d2df07697dd32098851d403c76`.
The VM-only system image SHA-256 is
`4edc87051fa597e28527acb5b6557b8b2797aebfb787754243ddbf1fef1c1ca8`.
This verified one RGBA buffer in a virtual SwiftShader app context. The later
separate BGRA test is described above. Neither verifies the real PowerVR GPU,
SurfaceFlinger presentation or the iPad display.

## Android app GLES BGRA VM check

An ordinary `untrusted_app` in a fresh enforcing Android KVM guest allocated
the RGBA and RGBX hardware buffers used by the earlier app test, then created
an EGL pbuffer context. It reported ANGLE on SwiftShader and the
`GL_EXT_texture_format_BGRA8888` extension. A known RGBA clear read back the
expected pixel. A one-pixel BGRA texture with bytes 191,128,64,255 was attached
to a framebuffer and read back as RGBA 64,128,191,255 with no GLES error.
The app PID and UID matched the allocator/mapper lookups and all three ordered
app GLES log records. A modified BGRA success record was rejected by the
verifier. Android reported Launcher3 displayed in that boot.
[VM record](boot/app-gles-bgra-vm575.txt).

The signed VM test APK SHA-256 is
`5c3d83fd769d806603837ae18c53539c73e96effab526bcbfb25d7e41492cb1c`;
the adapted VM system image is
`16b27afc56c99ff06f6932c37ac974c939951aff56e34b662ac0fde43224208d`.
The VM uses SwiftShader and virtual hardware. That texture test did not import
an Android HardwareBuffer into EGL; the later separate RGBA test is described
above. Neither demonstrates physical PowerVR, iPad panel presentation or the
earlier physical Skia crash being fixed.

## Skia BGRA format mapping check

The 82a606a8 physical trial's temporary local-allocator switch reached a
SurfaceFlinger abort in Skia's backend texture/color-type validation. The
current tablet321 system image contains the intended modified SurfaceFlinger:
its extracted SHA-256 is
`9d703d3846e8ec4f541b119265ae4f1c42fa6c814ddea78bb2381e0286079765`.
This matches the binary pinned by `adbe-images.py`.

The source transformation was factored into a small helper; an exact text
comparison confirmed it emits the same source as the previous builder. A
host-side C++ test exercised the actual Skia format-selection function before
and after the change. BGRA selects the BGRA external texture format, the
seven existing formats and unknown fallback remain unchanged, non-OpenGL
contexts remain rejected, and source drift is rejected. The Android header's
BGRA value and Skia's BGRA color-type mapping were checked as well.
[Test record](boot/skia-bgra-host-test573.txt).

This supports the format-selection change but does not test EGL image import,
the physical GPU, panel output or whether the observed iPad crash is fixed.

## Host-only local display diagnostic package

Built and verified the mode-3 local-display and PRIME diagnostic in a separate
host-only tablet321 package. The private candidate is at
`/home/j72build/android16/private-0e82d1c5/dumb-device-package572` in WSL.
The original system image remains an external verified reference. The new
vendor and initrd are bound to a distinct stage path.

Vendor SHA-256:
`f11dd516abee5ed7b12cd54766975ab361fe152e0be8367c501541b4b0f99f54`.
Initrd SHA-256:
`8ac038be49b7ed6d393288b5f368b3b40240c12e613627653119869d393776cd`.
The shared verifier checked the kernel, image binding, recovery files,
allocator and filesystem. An extracted comparison checked 522 vendor paths
and found only the allocator content changed; the builder separately checks
its mode and SELinux label. Modified allocator, system reference and initrd
were rejected, as was an attempt to overwrite the candidate. The earlier
mode-2 package still passed its original verification and delta comparison.
[Test record](boot/h4-dumb-device-package-test.txt).

No boot entry was created and no iPad image or storage was changed. This is
an untested physical diagnostic, not proof of Android display or recovery.

## Local display allocation diagnostic and physical log clarification

In the older 82a606a8 physical run, a 1536×2048 framebuffer allocation
failed in PRIME import; Android reported `-12`. The pinned AIDL allocator maps
any nonzero driver allocation result to `NO_RESOURCES`, and the Android
Gralloc5 client maps that status to `NO_MEMORY`. Therefore `-12` does not
identify the kernel ioctl errno or prove RAM exhaustion. The old ioctl log
does not contain the kernel errno.

That same physical run later temporarily switched to a local ADBE allocator.
The subsequent SurfaceFlinger failure was a Skia backend texture/color-type
mismatch. The current tablet321 candidate already includes the later local
ADBE allocator and BGRA Skia mapping, but that pair has not undergone the
equivalent physical Android display test. The previous PRIME diagnostic only
logs import failures; absence of its message would not prove allocation or
display succeeded with the local allocator.

Opt-in build mode `J72T_PRIME_DIAGNOSTIC=3` now additionally logs the saved
errno, DRM device and requested/aligned dimensions when ADBE's dumb-buffer
creation fails. It preserves the errno despite stat or logging side effects.
Host tests covered successful creation, failed stat, changed errno and missing
errno. A full Android KVM guest intentionally issued the ioctl to `/dev/null`;
the captured log and a matching successful probe confirmed the expected
ENOTTY, device 1:3 and 1536×48 (aligned 1536×64) request. PRIME diagnostics,
SELinux enforcing and Launcher3 display were also verified in that VM boot.
[VM record](boot/dumb-device-android-vm571.txt).

The new mode-3 ARM64 allocator SHA-256 is
`7ae35a3b66fbc64ede09610461d2b91dededc348021b9e68b6f42dd3abdd5308`.
It was subsequently placed in the host-only package described above. The VM
used simulated graphics and a deliberate test error; it does not show whether
the physical Skia fix works.

## Host-only PRIME device-info package

The enhanced PRIME diagnostic is now packaged separately against the pinned
tablet321 system image. The new vendor image and initrd are bound to each
other and a separate stage path. The unchanged system image is an external
reference. The private candidate is in WSL at
`/home/j72build/android16/private-0e82d1c5/prime-device-package570`.

Vendor SHA-256:
`1693c8fd6e15f3eb2749c5d9347068e628dee8b34ca31b36ac808a22b76e179d`.
Initrd SHA-256:
`701649de7cca3b06922294d7336aa366143b6a01fc5a5e34234d2a54a31aafe2`.
Verification checked the image binding, kernel, recovery contents, allocator
and filesystem. Comparison of 522 extracted vendor paths found only the
allocator content changed. Modified allocator and system-reference inputs
were rejected, and building over an existing candidate was rejected. The
prior diagnostic package still verifies with its original pins.
[Test record](boot/h4-prime-device-package-test.txt).

This remains a host-only diagnostic. No boot entry was created and no iPad
image or storage was changed. The comparison covers extracted paths and file
content; the builder separately verifies the allocator mode and SELinux label.
The actual PowerVR error and successful Android display remain unverified.

## PRIME device-info diagnostic, December 31

Added an additional opt-in allocator build (`J72T_PRIME_DIAGNOSTIC=2`) that
retains the saved ioctl errno and records whether `fstat` succeeded for the
importing DRM fd and buffer fd, the DRM device major/minor, buffer mode and
buffer size. The default allocator and the existing diagnostic mode remain
unchanged. The diagnostic adds no installation or iPad boot entry.

The host test exercises the actual twice-patched import function, successful
and failed stat calls, missing ioctl errno, and stat/logging calls that alter
errno. Both the new test and the original errno regression passed. The ARM64
diagnostic allocator built with ABI checks; its SHA-256 is
`ec6f1b32d6a6c9c1d378bebd1013784998727c2eca1f5e8ccab878902832b1af`.

An isolated Android VM deliberately tried an ioctl on `/dev/null`. The new
record correctly reported ENOTTY, character device 1:3, successful stat
checks, and the synthetic buffer's mode and size. The verifier matched the
error and successful probe to the same Android process. SELinux was enforcing,
the guest reached boot complete around 21.3 seconds, and Launcher3 was
reported displayed. The VM-only vendor image SHA-256 was
`7b98fd21642860e96841866ef15640d888ed26708463d5e22129157c7ac08cbd`.
This injected error is not the iPad failure. This build has not been packaged
for the physical iPad, and no physical PowerVR import or boot was tested.

## Ordinary app hardware-buffer check, December 31

In an isolated Pi KVM guest, the VM-only `J72AppHardwareBufferProbe` was
preinstalled as an ordinary app. With SELinux enforcing, it allocated and
checked 128×128 RGBA and RGBX `HardwareBuffer` objects with GPU sampling and
color-output usage. Its logd record and the allocator and mapper service
lookups matched the same UID and PID in the `untrusted_app` domain. The
system-path SPHAL probe also passed and Launcher3 displayed during this boot.
The VM recorded `sys.boot_completed` around 22.5 seconds; this is not an iPad
boot-time measurement. `verify-app-buffer-vm.py` checks the captured VM RAM.

The first test app directory was inaccessible because the test workspace's
umask made it mode 0700. Android reported `No packages found in split`.
Setting the VM-only app directory to 0755 resolved that packaging error.
The final VM-only system and vendor image SHA-256 values were respectively
`b4712d02d1b1950a2cf4ed956ad887f9ec63b36f784e556295fa57d6e3615185`
and `dc08d9081ef0bf845c334c6ae76dc1df500ba26c0436a70df7da4575196d0493`;
the signed test APK was
`68b6d8c99b8d126688a018e309e32685931865a579a91509c5d4861ae7272885`.
These are VM adaptations, not images ready to install on the iPad. This test
does not establish app-side SPHAL loading, PowerVR import or actual display.

## Physical cold trials on 2026-12-27

All times below came from the iPad or the Pi's USB observer. The board was
apple,j72t on S8003, with 16 KiB pages, Android 16 API 36 userdebug, one
CPU for recovery, and SELinux enforcing. Raw logs, board IDs, firmware,
partition images, kernels containing firmware and recovery payloads stay private.

| Trial ID suffix | Physical observation | Outcome |
| --- | --- | --- |
| f5034846 | The /dev mount stayed busy after preinit | Early failure reported and Omarchy returned |
| 66736250 | USB debugging, APEX ready, no GPU render node | 51 Vulkan initialization aborts in the capture |
| c1e357f6 | Confirmed firmware path, SELinux labels, same absent render node | 56 Vulkan initialization aborts and the 300 s timer returned to Omarchy |
| 12beb16a | PowerVR, Z2, BCM4355, audio and AOP initialized with built-in firmware | Android RescueParty requested a reboot after more graphics faults. The next observed USB identity was iPadOS |
| 82a606a8 | Android framework reported completion around 53 s, launcher had no focus | SystemUI crashed on buffer import. A temporary allocator change exposed a Skia format failure. The next observed boot was Omarchy |
| 02173e7d | Local ADBE allocator and BGRA SurfaceFlinger, USB recovery | Staged and tested offscreen. Superseded by the H4 trial after the XR24-only guest failed |
| 91d64777 | H4 kernel with XR24 and opaque AR24 on J72t S8003, quiet console, unchanged 02173e7d ramdisk | Added and verified under Omarchy. Original boot files and default matched. No cold test yet |

For c1e357f6, the kernel reported PID 1 had stopped sharing filesystem
state at 10.735 s. The exact touchscreen firmware path was visible to
userspace and failed with ENOENT from the driver. The candidate kernel
resets its filesystem view to nullfs at that transition. The direct
request fails before the secondary firmware_load fallback denial.
The next kernel embedded 21 files, 2,032,155 bytes, from the pinned
vendor. Each name, pointer, length and byte range was verified in the
linked ARM64 image. The source config delta was confined to the two
extra firmware settings. The module ABI comparison passed.

The captured windows for 66736250 and c1e357f6 contained 50,055 and
77,406 lines including overlap. SELinux audit events dropped from 281
to 114. The earlier 102 SurfaceFlinger and 50 sensor sysfs read denials
and 1,122 Mesa property warnings were absent in the next capture.
Repeated rows within each boot were indexed and associated audit messages
were grouped by audit serial and contexts. Counts describe retained
windows. They do not prove the absence of events outside those windows.

The 12beb16a capture had 91,143 rows, 56,631 distinct raw lines and
1,187 SELinux events. The new graphics clients attempted 697 reads of
the restricted Mesa property type. The suspend service attempted 350
reads of unlabeled wake statistics. Android mounted system and vendor
read-only without replay and data and metadata read-write on temporary
storage. A later vold scan of the raw loop devices was denied.
The AOSP HAL reported the iPad5 speaker PCM device, wlan0 appeared,
and the Bluetooth patch loaded with a default Bluetooth address warning.
The kernel logged a regulatory key error. Wi-Fi connectivity, pairing,
sensor accuracy, actual sound and charging remain separate tests. USB
reported 500 mA and the battery was discharging.

The physical touch trace counted 1,110 SYN_REPORT frames and 2,054
position events on the iPad6,11 Touchscreen. These are input events,
not a measurement of touch-to-pixel latency. Vulkan initialized and
SurfaceFlinger failed during the 128 × 128 shader priming texture.
Setting service.sf.prime_shader_cache to zero for this boot let System
Server, SystemUI and Launcher3 start. Screen enable was logged at
100.624 s. Subsequent 1233-pixel-wide buffer imports still aborted
SurfaceFlinger. ANGLE needed VK_KHR_swapchain and application EGL
initialization failed. The 25 abort records comprised 10 shader warmup
textures, five other textures and 10 EGL failures. No stable home screen
or boot completion was observed in this run.

### USB service trial and the J72t panel

The 82a606a8 run retained 134,373 lines from the iPad, including 56,657
duplicates across snapshots. There were 77,716 distinct raw lines and 48
distinct SELinux audit events. The four ext4 loop files mounted around
10.5 s, with read-only system and vendor and temporary writable metadata
and data. Android loaded both regulatory certificates. The Broadcom
firmware initialized. Nine firmware fallback denials and 19 devtmpfs
directory write denials remained. The capture also includes limited
shell, KeyMint, init, ueventd and vold denials. No general permission
to write devices, access serial numbers or load arbitrary firmware was
added. The battery discharged on USB at 82 percent.

| iPad event | Time from kernel startup |
| --- | ---: |
| Zygote startup marker | 20.032 s |
| System Server | 23.671 s |
| Package Manager ready | 27.419 s |
| Activity Manager ready | 44.162 s |
| Screen enable request after a keyguard draw timeout | 48.565 s |
| Pi first saw sys.boot_completed=1 and Launcher3 present | About 53 s |

The primary window did not have launcher focus. The complete Android
stream after the ADB reconnect contained 479 PRIME import failures and
34 GL abort messages. The SystemUI allocation included a 1536 × 48 RGBA
surface with usage 0xb00. The pipeline's initial DART check was
inconclusive. A RAM-only bind of a local allocator followed by an
allocator service restart changed the failure to three Skia backend
texture format and color type mismatches. Android's completion bit stayed
set through SurfaceFlinger restarts. The observer now reports framework
and launcher focus separately. Neither is physical proof of display.

The debugger read back 419,999 ms after renewing the service timer.
Android USB disappeared about 259 s into the boot, before that renewed
deadline. The Pi saw DFU and a separate Orchard launch followed by
Omarchy. The capture cannot establish what caused the disconnect or
prove a successful timer return.

The 02173e7d pair uses the physical ADBE controller for allocations and
the ARM64 Skia BGRA mapping. The rebuilt allocator uses default debug
settings without reading the vendor debug property from app processes.
The two new images differ from the service pair in 118 and 6 blocks
of 64 KiB. Both passed all five ext4 checks on the host and the tablet.
The tablet warned about last-write times less than a day in the future.
Hashes matched and the existing default, kernel, splash, device tree,
ramdisk and sibling boot entries passed readback.

Three isolated tests ran on the physical tablet in Omarchy with these
exact images read-only. RGBA and BGRA survived clone, release and
reimport with 3,145,728 pixels each. The two-process Binder RPC test
verified the same formats and pixel counts. On two runs the display
controller imported the 1536 × 48 buffer and registered and released
three concurrent 1536 × 2048 XRGB framebuffers. These tests did not
select a framebuffer for display. The Linux panel remained active at
1536 × 2048 and 60 Hz, with its ordinary two framebuffer IDs also
alternating at idle. The isolated Android linker warned that its
generated configuration was absent. The display tests need a separate
runtime check of composition, frame delivery, touch and stability.

### Bound H4 startup without the temporary FallbackHome overlay, 2026-12-30

Run 106 used the two-core launch package with early GL and the bound
startup animation. It omitted the temporary FallbackHome style APK.
The ARM64 KVM guest retained virtual display, touch and launcher
configuration, no Bluetooth HCI and the 768 MiB blank data template.
It preserved the packaged graphics driver and compiled policy digests.
First stage appeared at 2.528 s, SurfaceFlinger at 7.055 s, the Android
completion property at 20.851 s and the visible AR24 frame at 27.146 s.
The captured Home frame showed the search bar, wallpaper and dock.
First drawer change was 98.5 ms and major change 360.7 ms. Settings
matched at 3821.4 ms and 1578.6 ms. Navigation and exit checks passed.
The guest did not report an ART verification marker on this profile.
This is virtual hardware timing. No physical startup was attempted.

### H4 launch inventory and repeated VM checks, 2026-12-30

The offline two-core launch package passed the kernel and ramdisk
binding, first-stage mount, SHA-256 and read-only e2fsck checks.
The 1,409,286,144-byte system and 134,217,728-byte vendor images were
read intact. The audit counted 3,884 regular files including extracted
APEX contents, 101 JARs, two ZIPs, 118 APKs and 38 APEX packages.
The API 36 signature check passed on all 156 outer packages and 23
inner APEX archives with zero top-level warnings. Each payload passed
AOSP AVB verification with its packaged key and hash tree. This test
build still uses nonsecure KeyMint and Gatekeeper implementations.

Of 501 links, 485 resolved in the offline guest namespace. Sixteen
absent targets were reviewed separately. Ten are optional ODM paths,
four depend on runtime filesystems, one references product ADB keys
and one is the base-system hwservicemanager compatibility link. The
vendor fragments advertise no HIDL HAL. No host files were substituted.
All 41 modules were reachable from 15 load roots. The audit checked
13 vendor service targets, 19 interface fragments, 24 interface entries
and five service paths inside vendor APEX packages. All 5,848 LOAD
segments in 1,637 ARM64 files met 16 KiB alignment. All 11,854 needed
library names had candidates. Symbol and namespace resolution remain
runtime checks.

The packaged apple_z2 module matched the saved timing build byte for
byte. The trial selects apple,j71t-touchscreen on apple,j72t. The
J71T classic report parser passed host address and undefined-behavior
sanitizers with synthetic contacts, releases and invalid frames using
the packaged IDC and trial geometry. The 8/16 ms polling change lives
in the distinct J72 worker. It cannot establish a J72t latency benefit.
The ARM64 CPU and timeout fixture passed 17 cases and rejected modified
preinit and incorrect image bindings. Audio schema checks passed.

| VM configuration | Runs | Visible Home range | Median | Under 30 s |
| --- | --- | --- | --- | --- |
| Bound launch, default split scheduling | 106–113 | 26.225–31.256 s | 27.788 s | 6/8 |
| Temporary FallbackHome style | 114–116 | 25.838–32.176 s | 31.557 s | 1/3 |
| Default style, separate host cores for KVM workers | 118–120 | 27.392–31.138 s | 28.301 s | 2/3 |

Run 117 stopped at the host affinity check because QEMU did not name
its workers. Enabling debug thread names fixed identification. This
aborted setup had no Home measurement. Every completed guest passed
the navigation and exit checks. Runs 110–113 tested extra navigation
instead of Settings. On 106–109 Settings matched at median 3847 ms
then 1832 ms. Boot completion in 106–113 ranged from 20.274 to 20.851 s.
Launcher3 took 5359–8525 ms of activity time. The frame followed its
display event by 6–111 ms. Neither optional configuration showed a
consistent improvement. The series checker returned failure for all
three groups because each missed the deadline at least once.

All timings are from fresh ARM64 KVM guests with two vCPUs, 2 GiB,
virtual touch, 1536 x 2048 VKMS and software rendering. Physical panel,
PowerVR acceleration, charging, Wi-Fi, sound, suspend and automatic
return remain unverified on the new combination. No hardware boot
files or default selection changed.

### Launcher3 timing diagnostics, 2026-12-30

In the follow-up series, guest 4 reached the visible Home frame at
31.551 s. Android reported an 8741 ms activity launch. The process
bound 4338.7 ms before the estimated launch origin. The creation request
arrived at 0.5 ms, onCreate returned at 6934.2 ms and the callback
duration was 182 ms. Approximately 6752 ms passed between the request
and entry to the callback. Guest 5 reached Home at 30.435 s. The
corresponding pre-callback interval was 6470.1 ms, the callback was
187 ms and the remaining time to the display event was 1973.3 ms.
These were diagnostic runs with additional CPU 0 reads. They do not
isolate the cause of the delay or demonstrate a speed improvement.
Guest 3 retained only the display event when sampled. The decoder
excludes incomplete breakdowns. Five host fixtures passed on both
the Linux desktop environment and the ARM64 KVM host.

### Samsung One UI Home on the H4 system image, 2026-12-30

The signed Samsung launcher 17.0.11.95 remains incompatible. The earlier
guest logged a failure in DeviceStateManagerWrapper. The signed DEX
references DeviceStateManager() directly. The H4 framework.jar contains
that constructor. Its ART class data marks that member blocked for
ordinary apps. This check reads the API flags from the exact packaged
DEX in declaration order. It leaves the APK, app privileges, boot class
path and platform access rules intact. The separate donor SystemUI APK
had failed its integrity check and was excluded.

The offline checker confirmed the Home APK digest and API 36 signer
and checked the pinned system image. It resolved the 45 boot JAR paths
recorded in Settings.odex plus two window libraries from the system
and unpacked APEX files. Counts are distinct static references. Some
methods move between columns when a missing class gains a definition.
These counts are neither runtime failures nor a percentage of readiness.

| Library set | Missing classes | Methods | Fields | Members of absent classes | Total |
| --- | --- | --- | --- | --- | --- |
| H4 packaged | 175 | 210 | 15 | 485 | 885 |
| H4 with existing experimental adapters | 159 | 221 | 15 | 411 | 806 |
| H4 with adapters including popup | 158 | 221 | 15 | 403 | 797 |

The experimental SemTipPopup implements the referenced constructor
and seven other members using public Android widgets. The SDK 36
build and host placement checks passed in portrait, landscape and
narrow windows. The isolated staging test added the library and its
conditional dependency to a temporary RAM copy, read back the bytes
and labels and passed read-only e2fsck. The original digest still
matched after cleanup. The popup and Samsung Home have no successful
runtime result on H4. All launcher timings in the H4 results concern
AOSP Launcher3. No Samsung APK is included in the build.

The optional `--check-swap` mode disassembled the signed package again
and matched two direct constructor calls, including the constructor in
DeviceStateManagerWrapper seen in the earlier crash. With
`--verify-adapter` the staging checks succeeded, the original digest
still matched, and the command returned 2 for incompatibility. This
was a read-only compatibility decision. No Samsung launcher was
installed or selected.

The expanded swap check matched the launcher's exact member references
against the packaged framework.jar DEX class tables. It identified 309
distinct members marked blocked for ordinary apps. Each had at least
one matching instruction in the signed launcher. These members have
definitions, so the count is separate from the missing-symbol table.
The check covers exact declaring classes and omits inherited lookups,
reflection and other JARs. The count cannot predict how many failures
would occur at runtime. The observed startup failure remains the
DeviceStateManager constructor. Keep Launcher3 available.

Run from the boot source directory on the Linux build host with the
private inputs. The checker needs Python 3.11+, e2fsprogs, the pinned
AOSP prebuilts and over 2 GiB free on /dev/shm. Exit success means the
audit reproduced the recorded results, including the incompatibility.

```bash
python3 -I -B home-compat/check-h4-home.py "$package/pair/system.img" "$home_apk" "$aosp" --verify-adapter
# The separate swap check returns 2 for the pinned incompatible pair.
python3 -I -B home-compat/check-h4-home.py "$package/pair/system.img" "$home_apk" "$aosp" --check-swap --verify-adapter
python3 -I -B home-compat/test-h4-home.py
python3 -I -B test-home-launch.py
( cd "$aosp" && bash "$boot/home-compat/test-tips.sh" )
```

### H4 frame pacing and app tests, 2026-12-30

The J72t display driver exposes a single 60 Hz mode. Its vblank
handler is interrupt driven. In the current virtual display profile
SurfaceFlinger reported a period in the range 16,650,000 to 16,669,999
ns. A 60 Hz scheduler gives about 16.67 ms per frame. Rendering can
take much longer. The guest also confirmed precompiled Settings code.

The optional read-only physical test is for a later Android boot.
It checks J72t product properties, screen size and the Apple SPI
touchscreen path. It reads retained HWUI frame timing for Launcher3,
Settings and Files. Frame completion can precede or differ from actual
panel presentation. The optional 12-second touch test filters the
evdev stream on the tablet. Only timestamps of moving reports are
returned. Gaps over 100 ms are counted separately. This measures
motion report intervals. It cannot infer the sensor clock or physical
touch-to-photon latency. Insufficient history or missing device access
prevents a complete result. No persistent setting, UI event or driver
change is required. Host parser and filter tests passed. The hardware
check awaits the physical iPad.

```bash
python3 -I -B test-j72t-panel.py
python3 -I -B measure-j72t-panel.py "$adb_serial" --touch
```

Ten fresh in-memory guests (121-130) completed launch, navigation and
the exit scan. Visible Home ranged from 27.275 to 33.636 s with a
median of 29.878 s. Six met the strict 30 s limit. Median Settings
times were 4073.5 and 1980.65 ms. Four runs also had a host timing
observer. A separate Looper diagnostic (131) recorded a 3380 ms main
thread dispatch in Launcher3 and frame callbacks lasting 2714 ms in
Settings and 1925 ms in Files. The trace does not isolate the exact
cause. Diagnostic results are excluded from the timings below.

The desktop build produced two experimental ARM64 SwiftShader drivers
at JIT level 1. The two-cluster variant reduced raster ticket lanes
from 16 to two. The alternate LLVM variant reduced machine-code
optimization. Queue and pixel tests passed in isolation, including
forward and reverse channel conversion with padding checks. Run 133
stopped before guest creation at a profile check. The subsequent
harness allowed a controlled comparison on private VM copies only.
In 134 the LLVM variant reached Home in 29.070 s but missed six
action windows, including the nine-second first Settings window.
Files first matched at 6047.2 ms. This variant was removed from the
VM allowlist. Run 136 with two raster clusters took 32.409 s to Home
and 4347.8 ms for the first Settings screen. Neither change was
adopted for the tablet.

For the matched app checks, runs 132 and 135 were followed by a
four-guest sequence with the conversion candidate first and last.
Each used two virtual CPUs, 2 GiB, 16 KiB pages, 1536 x 2048 portrait
VKMS with AR24, synthetic input and temporary data. The Home timer
ends at a verified Launcher3 frame. The app timer starts at virtual
touch down and ends at a matching screen sample. A separate frame
check verifies the destination after each measurement window.

| VM driver | Runs | Home median | Below 30 s | Settings first / second | Files first / second |
| --- | --- | --- | --- | --- | --- |
| Packaged | 132, 138, 139 | 30.546 s | 1/3 | 4644 / 1711 ms | 4115 / 1652 ms |
| Channel conversion | 135, 137, 140 | 27.133 s | 2/3 | 4057 / 2104 ms | 4028 / 1795 ms |

Both groups passed the exit checks and eventually reached all screen
destinations. Each group missed one of the 15 drawer measurement
windows. The four-guest sequence alone recorded 28.605 s median for
the packaged driver and 28.913 s for the candidate. The extra runs
did not establish a reliable improvement. Both groups failed the
strict comparison. Neither candidate is selected in the iPad image.

The repeat runner accepts a sixth argument for the reviewed conversion
driver. It uses a fresh log directory and cycles of four guests in
candidate, packaged, packaged, candidate order. The normal five-argument
mode retains the previous workload. Replay of saved logs exercised both
modes. The per-guest exit code tracks the Home deadline. The combined
app report also fails on an incomplete timing window. Diagnostic runs,
unexpected driver evidence, missed checks and duplicate guests cannot
be used for the comparison.

```bash
python3 -I -B test-h4-apps.py
python3 -I -B test-j72t-report.py
bash repeat-h4-kvm.sh 4 "$package" "$responsive_vm" "$h4_files" "$new_logs" "$swizzle_driver"
python3 -I -B report-h4-apps.py "$new_logs"/guest-*.log
```

Run 141 was a separate recheck of the packaged driver. The first
Settings view showed the taskbar tutorial. The timing sample covers
the upper portion of the list. Reopening Settings must also expose
the Display row. This extra final-frame check distinguished all six
pairs of saved first and second launches and passed in the fresh VM.
Run 141 reached Android completion at 20.621 s and Home at 26.874 s.
All 14 timing windows matched. Settings took 5592.8 and 1675.1 ms,
Files took 3906.8 and 1591.8 ms. The five drawer transitions had a
median of 1073.9 ms and the five Home returns 2211.5 ms. The retained
exit scan, scheduler and ART checks passed. The first launch is still
slow. Rechecking the original H4 launch package after the adapter
test passed the binding, filesystem, signature, ELF and module checks.
The same 16 runtime or optional link targets were absent offline.
The seven host regression suites ran 67 tests with no failures.

### Native iPad file check, 2026-12-30

The SwiftUI app in `ipad-app/J72Check.xcodeproj` verifies a local
copy of the H4 launch104 directory. It checks iPad6,12 and J72tAP
separately from the file results. If the OS does not expose both
values the board stays unconfirmed. The app reads nine pinned files
from the selected directory with a 1 MiB buffer and checks SHA-256
against values compiled into the app. Its target is iPadOS 16 or later.
It does not need a network connection, modify a partition, execute a
kernel, change the boot selector or make a bootability claim.

The [native build](https://github.com/7877887787787887/iOS-repo/actions/runs/52830203004)
used Xcode 26.6 on macOS. The reader tests passed for board identity,
a multi-buffer hash, incorrect sizes and checksums, missing files,
path traversal, symlinks and unchanged test content. The build created
an unsigned ARM64 IPA. The downloaded archive and IPA hashes matched.
The app binary includes all nine H4 digests and its metadata specifies
the iPad family and iPadOS 16.0. No signing identity or provisioning
profile was supplied. There was no physical installation, UI test or
iPadOS boot transition. Only the source files are in this repository.

On a Mac with Xcode, `bash ipad-app/build.sh /absolute/new/build-dir`
runs the reader tests and builds an unsigned IPA. For a device build,
open the Xcode project and use a development signing team. To prepare
a local test folder, use Python 3.11 or later on the Linux build host.
Keep the archive private. It contains the local device images and
firmware. The checker expects the original H4 system, including the
host-only marker. The disposable optimization trials use different
hashes and intentionally fail this check.

```bash
python3 -I -B boot/export-h4-check.py "$archive" --from-package "$package"
python3 -I -B boot/export-h4-check.py "$archive"
```

Extract the private archive locally and use Choose folder to select
the launch104 directory containing trial and pair. A successful test
checks file integrity only. The app does not implement the private
iOS loader from the Omarchy demonstration.

### Additional ARM64 compilation and startup measurements, 2026-12-30

The H4 system already supplies speed code for Launcher3, Settings and
SystemUI. The experiment compiled ContactsProvider, DocumentsUI,
DownloadProvider, ExternalStorageProvider, LatinIME, NetworkStack
and SettingsIntelligence with the Android 16 host compiler using
the existing loader contexts and boot path. All seven original VDEX
files matched the compiled outputs. A second build from the pinned
system and its unpacked APEX files yielded the same 14-file digest.
Recompiling the existing Settings profile reproduced its earlier pair.
An added file, missing file, symlink and changed VDEX were rejected
by the inventory test. Staging against the original system path was
rejected. Only the seven ODEX files changed in the temporary image.

| Guest | Filter confirmed by ART | Boot property | Visible Home | Settings first / repeat | Files first / repeat |
| --- | --- | --- | --- | --- | --- |
| 144 | speed | 20.608 s | 26.612 s | 5170.9 / 2099.9 ms | 4057.6 / 1783.5 ms |
| 145 | verify | 20.216 s | 26.984 s | 3735.9 / 2297.1 ms | 4479.3 / 1846.8 ms |

Both ARM64 KVM guests passed all 14 input windows, 60 Hz scheduler
period, Settings ART, service recovery timer and retained exit checks.
The host also sampled log metadata during navigation in run 144.
One sample per variant does not establish a speed advantage. The
shipped pair is unchanged. The 30 s deadline remains inconsistent.

Use `boot/h4-app-art.py SYSTEM_IMG AOSP NEW_OUTPUT` to reproduce
the experimental directory. In a disposable H4 app comparison, set
`J72T_VM_APP_ART` to its absolute path or to `baseline`. Both use
`J72T_VM_FILES_TEST=1` and `J72T_VM_PACING=check` with the bound
direct-init launch and packaged graphics. The reporter distinguishes
the two variants and checks which mode ART actually selected.

Instrumented guests 142, 143 and 146 reported long Launcher3 main
thread callbacks of 7915, 7803 and 6463 ms respectively. These runs
are excluded from performance results. The Quickstep diagnostic did
not recover a complete taskbar timeline, so those delays remain
unattributed. A missing timestamp is not a zero-duration callback.

### Launcher3 unlock and taskbar timings, 2026-12-30

The diagnostic guest now verifies a 16 MiB main log buffer and reads
the original taskbar messages immediately after the Home frame check,
before app navigation. The Android log daemon compresses completed
chunks. Reading the original entries earlier leaves a larger window
for timing analysis. The guest no longer runs a second logcat and
awk pipeline after unlock. The host reports only fixed event names
and elapsed times. The performance trials use the normal main buffer.

| Diagnostic guest | Visible Home | Main dispatch | Profile interval | Taskbar creation interval | Unlock to add-view marker |
| --- | --- | --- | --- | --- | --- |
| 147 | 28.135 s | 2555 ms | 768.0 ms | 1541.4 ms | 2553.8 ms |
| 148 | 32.135 s | 7933 ms | Missing | Missing | Missing |
| 149 | 25.901 s | 2834 ms | 1183.1 ms | 1467.9 ms | 2833.6 ms |
| 152 | 30.584 s | 6838 ms | 3184.9 ms | 3411.9 ms | 6837.3 ms |

The first two used the previous 4 MiB setting. Guest 147 had extra
host sampling. Guests 149 and 152 used the new buffer and early
collection. In 152 the main thread logged completion of the launcher
grid setup 2841.6 ms after starting the profile interval. The profile
interval also includes updating the All Apps action. The creation
interval includes initialization through the first attach marker.
The final add-view message precedes a call to add the root view.
It closely tracks the end of the long dispatch in the complete traces.

Together the two intervals grew by 3945.8 ms from 149 to 152. These
are wall times. They include waiting, scheduling and execution, so
the trace alone cannot identify a CPU, disk or renderer bottleneck.
All four guests passed the exit scan. Diagnostic runs are excluded
from the performance report. Missing markers, restarts, conflicting
sequence numbers and out-of-order samples prevent a full breakdown.
The tablet and its images were unchanged.

Run the separate diagnostic with `J72T_VM_PACING=trace` on a bound
direct-init H4 Settings VM. It returns status 2 by design. Confirm
the exit scan and the final diagnostic message before using timings.
The host regression suites passed 133 tests on the desktop, including
simulated USB and recovery checks. The seven relevant suites run
again on the ARM64 Pi passed 90 tests.

### SurfaceFlinger transaction recording comparison, 2026-12-30

Two fresh, bound Android 16 VMs used the packaged renderer at 1536 x
2048 with two vCPUs, 2 GiB of RAM and the same touch script. Android's
userdebug compositor can record each transaction. Both runs checked the
actual state reported by SurfaceFlinger after Home appeared.

| Guest | Transaction recording | Boot property | Visible Home | Settings first / repeat | Files first / repeat |
| --- | --- | --- | --- | --- | --- |
| 150 | Disabled in RAM | 20.804 s | 29.875 s | 5137.4 / 1462.6 ms | 3831.7 / 1862.9 ms |
| 151 | Enabled by default | 20.596 s | 29.745 s | 3684.1 / 3095.7 ms | 3647.3 / 1816.1 ms |

All 28 action windows matched. Each guest also passed the second
Settings screen check, 60 Hz scheduler check, ART status, service
timer and retained exit checks. The first Settings launch showed the
taskbar tutorial. The first and second launch results favored different
settings, and the Home difference was 130 ms with one guest per mode.
The original configuration stays in place. Both Home times were within
0.3 s of the deadline.

To repeat, set `J72T_VM_SF_TRACE=disabled` or `enabled` on the
bound direct-init H4 app test with `J72T_VM_FILES_TEST=1`,
`J72T_VM_PACING=check` and the packaged driver. Leave `J72T_VM_APP_ART`
unset. Compare both logs with `report-h4-apps.py`. The harness checks
the original and edited system image digests and the compositor's
response. Only the disabled case changes the private RAM copy of
system.img. A separate reproduction rejected a symlink, an extra
hard link, the wrong input and a second edit. The original image
digest still matched after testing.

### SurfaceFlinger worker counts on the ARM64 VM, 2026-12-30

The private SwiftShader build now supports `--jit 1 --swizzle --sf-workers 1`
and the corresponding two-worker control. Only the compositor selects
the experiment when the default pool would have two workers. The app
processes use the existing worker count. CPU affinity, scheduling
priority, queue policy, JIT level and screen geometry stay the same
between the two variants. The VM checks the number of named rendering
threads in SurfaceFlinger after Home. An unavailable or contradictory
count fails the run.

Each driver was built twice. The incremental builds recompiled six
C++ translation units against two existing caches, relinked the
1,471-object manifests and reproduced both library digests. The ELF
export, library and 16 KiB alignment checks passed. Both queue relay
directions passed in the offscreen probe. RGBA to BGRA at 1536 x 2048
and the reverse operation at 1535 x 2047 had zero mismatched pixels
and zero altered padding bytes. The standalone probe tests queues and
color conversion. The full VMs exercised the compositor worker change.

| Guest | Observed SF workers | Visible Home | Settings first / repeat | Files first / repeat | Matched input windows |
| --- | --- | --- | --- | --- | --- |
| 154 | 1 | 26.908 s | 3782.8 / 1581.5 ms | 2997.8 / 1683.4 ms | 13/14 |
| 155 | 2 | 28.525 s | 3967.9 / 2283.0 ms | 4206.8 / 1689.5 ms | 14/14 |

Run 153 reached Home but lacked the worker count marker. The diagnostic
command was replaced with a direct process listing and count check.
The first drawer swipe in 154 missed its three-second measurement
window. The final drawer check and the rest of the navigation passed.
The median return to Home was 2445.8 ms with one worker and 2178.6 ms
with two. The strict application comparison failed. The results do
not support changing the packaged driver.

Reproduce with `repeat-h4-kvm.sh 4 PACKAGE RESPONSIVE_VM H4_FILES NEW_LOG_DIR --sf-workers ONE_DRIVER TWO_DRIVER`.
The runner accepts the two reviewed library digests in order and
tests one, two, two and one workers in fresh guests. That ordering
and rejection of reversed drivers were checked with synthetic logs.
Only the two measured guests above entered this comparison.

### Precompiled Android system server on H4, 2026-12-30

The VM experiment compiles the Android 16 services JAR with the ART
`speed` filter. The control keeps the packaged `speed-profile` code.
Two builds with the original class loader context, boot class path,
startup profile and host dex2oat64 produced identical files. Rebuilding
the earlier seven-app experiment also reproduced all 14 files.

The original launch package passed its manifest and image checks.
The experimental system copy was checked separately against its own
digest in RAM. Of 3,216 extracted system entries, only services.art
and services.odex differed. File names, types, modes, link targets
and services.vdex were unchanged. The ODEX grew from 5,951,528 to
55,326,360 bytes. The experimental system image had just 892 KiB
of free space left inside its fixed-size file system.

Both image pairs passed read-only file system checks, package signature
checks for 118 APKs and 38 APEX packages, the kernel module audit and
11,854 dependency checks across 1,637 ARM64 files. Both had the same
16 runtime or optional link targets absent during offline inspection.

Guest 156 did not provide a usable compiler filter reading. In a
separate diagnostic guest (157), ART reported that services.odex was
up to date with the speed filter and selected it for execution. The
marker appeared at 16.839 s. Both diagnostic runs were excluded from
the timings. The four measured ARM64 guests used two vCPUs, 2 GiB of
RAM and the packaged software renderer at 1536 x 2048. Boot property
times mark Android's completion signal. Visible Home requires the
Launcher3 activity and its matching display frame.

| Guest | Filter | Boot property | Visible Home | Settings first / repeat | Files first / repeat | Matched input windows |
| --- | --- | --- | --- | --- | --- | --- |
| 158 | speed | 20.264 s | 26.423 s | 3923.9 / 2108.7 ms | 3890.8 / 1837.5 ms | 14/14 |
| 159 | speed-profile | 20.388 s | 26.702 s | 4921.0 / 2221.7 ms | 3686.1 / 2276.6 ms | 14/14 |
| 160 | speed-profile | 20.175 s | 26.444 s | 4398.2 / 2476.4 ms | 3346.6 / 1548.7 ms | 14/14 |
| 161 | speed | 20.228 s | 27.212 s | 3643.0 / 1556.8 ms | 4005.9 / 1830.2 ms | 14/14 |

All four guests passed the launch, Settings ART, display pacing and
exit checks. The first Settings screen included the taskbar tutorial.
These times measure simulated input to a matching screen. They do
not measure the iPad digitizer or sustained frame rate.

Home arrived 279 ms earlier in the first comparison and 768 ms later
in the second with the speed filter. Median first Settings improved
from 4.66 to 3.78 s, while median first Files regressed from 3.52 to
3.95 s. Two samples per filter and mixed outcomes provide insufficient
evidence to change the packaged image. The experiment stays opt-in.

Build with `python3 -IB h4-app-art.py --server H4_SYSTEM_IMG AOSP NEW_BUNDLE_DIRECTORY`.
Use `repeat-h4-kvm.sh 4 PACKAGE RESPONSIVE_VM H4_FILES NEW_LOG_DIR --server-art BUNDLE`
for the same order. For a separate ART diagnostic, set
`J72T_VM_SERVER_TRACE=1` with `J72T_VM_SERVER_ART` set to the absolute
bundle directory or `baseline` on a bound H4 guest with Settings, Files
and `J72T_VM_PACING=check`. The diagnostic returns status 2 even when
confirmed. The timing report excludes instrumented runs.

The desktop passed 139 tests across ten suites, including simulated
USB and recovery tests. Seven suites on the ARM64 Pi passed 96 tests.
Synthetic comparison cycles verified the guest order and rejected
reversed worker builds, a wrong bundle and an incomplete argument list.
No physical iPad test or installation was performed.

### Launcher3 main thread during taskbar setup, 2026-12-30

The existing Looper diagnostic now samples Launcher3's main thread
from inside the disposable ARM64 guest. It reads the task's stat and,
when available, schedstat counters. The host pairs adjacent samples
from one launcher process with the Quickstep user unlock event.
It omits gaps and rejects conflicting sequences, restarted processes
and inconsistent clocks. The figures are differences between counter
samples, rounded to 0.1 ms. A sleep state is a point observation.

| Diagnostic VM | Boot property | Visible Home | Main dispatch | Retained CPU intervals |
| --- | --- | --- | --- | --- |
| 162 | 20.250 s | 27.965 s | 4158 ms | Unavailable in saved log |
| 163 | 20.336 s | 31.294 s | 7814 ms | 72 |
| 164 | 20.593 s | 26.710 s | 2767 ms | 58 |

The Android logging utility retained the line ending in the first
run. Updating the parser recovered samples from the still-running
guest. The saved 162 log remains incomplete. Guest 163 included an
extra system trace attempt which returned no usable wake records.
The trace was removed before guest 164. Guest 163's CPU data is useful,
although the missing final activity marker prevents a complete taskbar
timeline in 163. These runs cannot establish a performance change.

From 3964.3 to 7528.4 ms after unlock in 163, all 13 adjacent intervals
during taskbar creation showed 0.0 ms of execution and 0.0 ms of
runnable wait. Every sample ended in the sleeping state. In 164 the
same pattern occurred from 1439.2 to 2380.7 ms. This evidence directs
the next investigation toward the outstanding work Launcher3 waits
for. It does not identify a specific lock, graphics operation or IPC.

Use the normal bound H4 guest with Settings and Files and set
`J72T_VM_PACING=trace` for this diagnostic. Each of the three runs
passed the exit scan, returned diagnostic status 2 and was rejected
by the app timing comparison. The packaged image and normal timing
profile are unchanged. Ten desktop suites passed 141 tests. Seven
ARM64 host suites passed 98 tests.

### Launcher drawing and first gesture on H4, 2026-12-30

In a disposable diagnostic VM (167), the launcher main thread slept
for about 4.87 seconds during taskbar inflation. The interval overlapped
a 4.87 second draw span on RenderThread. Nested spans include shader work.
The earlier diagnostic (166) recorded a 2.59 second sleep ending in a
RenderThread wake. The wake context alone does not identify the cause.
Diagnostic runs add atrace and log processing and are excluded below.

The taskbar constructs IconButtonView, which calls the icon factory's
getWhiteShadowLayer. For one test build, this method requested the
software shadow bitmap path. Only the AOSP test-signed launcher was
rebuilt. Two builds produced identical APK, ODEX and VDEX files.
The private test image changes all three together and verifies the
resulting digest. The packaged Android images stay unchanged.

Trial 168 reached visible Launcher3 at 26.217 s and matched all 14
gesture windows. A comparison of the 384 by 512 previews against run 160
found identical Home and Files pixels below the first ten rows.
The Settings preview differed in the tutorial illustration. This is a
sampled frame comparison, not a full-resolution or physical display test.

A separate four-guest comparison used the experiment in guests 1 and 4
and the packaged launcher in guests 2 and 3. All used the same H4
two-core profile, 2 GiB, 16 KiB guest pages and portrait 1536 by 2048
AR24 output. The first drawer time adds the observed swipe-to-frame
delay to the timestamp of the injected swipe on the host boot clock.
This includes time spent on test preparation after the Home frame.

| Guest | Launcher | Visible Home | First drawer from boot |
| --- | --- | --- | --- |
| 169 | Software shadow | 30.761 s | 33.842 s |
| 170 | Packaged | 27.341 s | No match in the three-second gesture window |
| 171 | Packaged | 26.829 s | 29.893 s |
| 172 | Software shadow | 29.656 s | 33.023 s |

The two software shadow runs were slower to Home than both controls.
Median time to visible Home increased from 27.085 to 30.209 seconds.
The experiment matched 28 of 28 gesture windows and the controls
matched 27 of 28. The later full drawer check passed in 170. Runs
171 and 172 showed the dock icons at different heights during startup.
Their drawer, return to Home and Files previews matched below the first
ten rows. All four completed the Android service and exit checks.
The comparison returned 1 as expected for the misses.

Retain the packaged launcher. This small comparison does not establish
the underlying cause of variation or repeatable sub-30-second startup.
See the [reproduction steps](boot/README.md#compare-taskbar-shadow-drawing-on-the-packaged-launcher).

Diagnostic 173 used the shadow candidate and reached Home at 31.780 s
with additional logging. The original observer marked its trace
incomplete because Android log added a blank line. A second read of the
same live guest with the corrected decoder recovered 35 of 35 timed
records, 474 switches and zero reported trace warnings. That read used
74 scheduler samples and 16 launcher markers. The test now covers the
empty record, duplicate sequences and lost or malformed events.

The launcher waited 2949.4 ms for a RenderThread wake during the
3677.8 ms profile interval. A 2952.9 ms draw span included a 2889.5 ms
span classified as swap or buffer queue work. Overlapping nested spans
describe the same interval. The observation cannot separate shader
compilation, rendering, buffer availability and host scheduling. Check
those costs before making another change to icon drawing.

### ARM64 graphics queue timing and geometry compilation, 2026-12-30

Run 174 used an instrumented version of the channel conversion driver.
The two-core guest reached visible Home in 28.024 seconds with Looper
logging. This diagnostic is excluded from the timing comparison. The
scheduler trace was incomplete. A separate read of the live guest found
274 distinct slow Vulkan and compiler records for the same Launcher3
process. Only calls lasting at least 8 ms were recorded. The queue
continues to wait for pending work before giving Android a frame.

During taskbar creation the longest observed image release lasted
1597.55 ms. The driver reported 1597.33 ms inside queue idle with just
0.03 ms of thread CPU. On other threads the union of observed shader
optimization and machine-code generation intervals overlapped that
release for approximately 1493 ms. These intervals include scheduler
delays. They do not represent 1493 ms of CPU time. The diagnostic
observer now captures the driver records before navigation.

Run 179 exercised that observer on a fresh diagnostic boot. It retained
260 slow driver calls. Of the 1320.390 ms covered by the longest frame
release, 1228.813 ms overlapped optimization or machine-code generation.
The GPU report was captured during the VM run. It requires no raw
shader, frame or memory dump. Its additional processing delays the
first synthetic input, so the diagnostic is excluded from the comparison.

The geometry experiment lowers the LLVM machine-code optimization
level only for vertex and triangle setup routines in the per-instance
queue driver. Pixel shader code generation, frame synchronization,
the two queues and channel conversion use the same settings as the
control. Queue relay, full portrait and odd reverse conversion checks
passed on the geometry and diagnostic builds. No changed padding or
mismatched pixels were observed.

The new draw test rendered two triangles into a 128 by 128 image and
verified every pixel after the first and two repeated submissions. Across
eight alternating fresh ARM64 user-mode processes in WSL the median
first submit to idle took 1295.795 ms on the control and 1071.354 ms
on the geometry variant. Repeated submissions took 1.301 and 1.521 ms
respectively. The isolated Android loader warned about the absent
system linker configuration and used the supplied private library path.
The emulator timings include translation overhead.

The native ARM64 test used the same 16 KiB aligned probe and private
Android runtime on the Pi. It repeated the eight-process comparison
first with default scheduling and then with process affinity restricted
to two host CPUs. All 48 native draws passed their pixel checks. The
Android loader issued the same configuration warning. Each fresh
process used its first draw for the cold sample and two later draws for
the repeated sample.

| Host CPU selection | Control cold median | Geometry cold median | Control repeated median | Geometry repeated median |
| --- | --- | --- | --- | --- |
| Default | 67.251 ms | 40.805 ms | 0.078 ms | 0.081 ms |
| Two host CPUs | 65.456 ms | 40.177 ms | 0.086 ms | 0.089 ms |

The separate full Android comparison ran four fresh H4 VMs with the
conversion driver as control. Both variants used two guest CPUs, 2 GiB
of RAM, ARM64 16 KiB guest pages, a 1536 by 2048 virtual display and the
bound system image. All 56 action windows matched. The observer verified
the return to Home, Settings and Files screens and the final exit checks.

| Guest | Compiler | Boot property | Visible Home | First drawer since boot |
| --- | --- | --- | --- | --- |
| 175 | Geometry | 20.882 s | 31.120 s | 33.737 s |
| 176 | Control | 20.713 s | 31.842 s | 35.426 s |
| 177 | Control | 20.602 s | 32.205 s | 35.673 s |
| 178 | Geometry | 20.483 s | 25.767 s | 29.053 s |

The threshold test returned 1 because three guests missed 30 seconds.
With only two samples per variant, the observed 28.444 s median to
visible Home on the geometry build and 32.023 s on the control do not
establish a reliable speedup across boots. Median first Settings and
Files matches were 4054.5 and 3567.7 ms for geometry, compared with
4593.6 and 4025.2 ms for the control. Reopening Files took longer with
geometry, 2047.2 versus 1928.0 ms. Below the first ten rows, the
384 by 512 drawer, return to Home and both Files previews matched
between 177 and 178. Initial Home and Settings differed near the dock
and tutorial. Retain the geometry driver as a VM experiment. This does
not demonstrate hardware PowerVR performance or a physical tablet boot.

### Small rendering targets and visible startup, 2026-12-30

The VM-only small-target driver builds on the fast geometry variant.
It lowers LLVM machine-code optimization for a new pixel program on a
single-sample first color attachment up to 192 by 192. A large image
can still compile and cache the regular optimized version. The original
packaged vendor image is unchanged.

The two-queue relay and full portrait and odd reverse channel conversions
passed. The viewport checks used one pipeline on 128 by 128, 192 by 192,
193 by 192, 192 by 193, 1536 by 2048 and 128 by 128 backing images.
All 16,384 viewport pixels matched on every readback. The larger images
only supplied backing storage in this test. The original drawing probe
rebuilt to the same digest. The staging guard rejected the candidate in
both diagnostic and unpaced profiles before writing the VM copy.

Across eight alternating native ARM64 processes restricted to two host
CPUs, the small-target median first submission took 34.895 ms versus
40.591 ms for geometry. The repeated median increased from 0.097 to
0.137 ms. The standalone Android loader reported its missing system
linker configuration and used the private library directory. This
experiment measured software rendering on the Pi. A second series
of eight processes returned 35.830 versus 40.389 ms cold and 0.140
versus 0.089 ms on repeat draws.

The Android test used fresh full-resolution H4 guests with two virtual
CPUs, 2 GiB RAM, 16 KiB pages, SELinux enforcing and no driver timing
instrumentation. The last column includes the signal scan, frame capture,
test delay and actual swipe. Android's activity duration uses a separate
clock and overlaps the other intervals.

| Guest | Driver | Boot property | Launcher3 activity duration | Visible Home | First matched drawer |
| --- | --- | --- | --- | --- | --- |
| 180 | small | 20.415 s | 8.357 s | 30.907 s | 34.175 s |
| 181 | geometry | 20.656 s | 8.582 s | 30.148 s | 33.420 s |
| 182 | geometry | 20.395 s | 8.194 s | 30.965 s | 33.561 s |
| 183 | small | 20.218 s | 4.389 s | 25.428 s | 28.837 s |

Only guest 183 reached both Home and the first matched drawer in
under 30 seconds. The two small-target boots differed by 0.197 s at
the boot property and by 5.479 s at Home. They spent 10.492 s and
5.210 s respectively between those milestones. The interval from the
Launcher3 display log to the first detected Home frame was at most
119 ms in these four boots. The long delay precedes that log.

Within each pair, the drawer, return to Home and both Files previews
matched below the top ten rows. The initial Home and Settings previews
differed in the dock and animated taskbar tutorial.

All 56 gesture windows matched. Median Settings first launch took
4847.3 ms for small targets versus 4407.1 ms for geometry, with
1536.1 versus 2362.1 ms on reopening. Files took 3731.2 versus
3895.5 ms on first launch and 1711.5 versus 1907.0 ms on reopening.
The four-guest report exited 1 for three missed Home deadlines. Keep
the candidate experimental. Two guests per driver with this spread
cannot establish a reliable improvement. No physical iPad was used.

### Original tablet style for Launcher3, 2026-12-30

The AOSP launcher has an optional tablet layout with a live clock and
date, a search control, four workspace shortcuts, an original curved
gradient background and nine rounded app icons. The style covers Home,
the drawer and taskbar icons. Android's Settings screens, notifications
and application interiors retain their original designs. The style
uses the existing AOSP test key and original Launcher3 code, with a
second DEX and changes to selected layout and grid resources. The app
manifest and signing identity are unchanged. No Samsung code is included.

Two independent builds of the final APK, ARM64 speed code and VDEX
matched byte for byte. The prior software-shadow launcher also rebuilt
to its original digest. Staging pins each launcher file separately and
verifies the updated disposable system image. The base system and vendor
files stay in the original package.

Guest 184 tested the new widget and workspace with the original icons.
All 14 action windows matched. Home appeared at 30.020 s. Guest 185
added the rounded icons. Its separate preview collector tried to create
a directory under an absent parent, so its timing report is invalid.
The live VM remained accessible. Direct synthetic gestures on that guest
opened the drawer, Search, Clock, Settings and Files. The clock advanced
a minute and the launcher returned after the app tests. These are
observations from the preview session only. The diagnostic collector
is absent from the timed runner.

Guest 186 started fresh with the final files. Its visual checks require
the new shortcut row, clock area, search field, dock icons and app
drawer. The stock and styled checks reject each other's captured Home
and drawer frames. The system reported the Launcher3 activity at
30.550 s and the matching frame at 30.610 s. The first matched drawer
arrived at 34.239 s. All 14 input windows matched, including two visits
each to Settings and Files. The report returned 1 for the missed Home
deadline. The 157 local regression tests and 109 tests on the Pi passed.
These results are from ARM64 virtual guests. The physical iPad and its
boot selection remain untouched.

### Tablet style with two ARM64 software graphics drivers, 2026-12-30

Four fresh H4 KVM guests used the same final Launcher3 files as guest
186. The geometry variant lowers code generation optimization for
vertex and setup work. The control uses the packaged driver. Both use
two virtual CPUs, 2 GiB of RAM, 16 KiB guest pages and a 1536 x 2048
portrait display. The Launcher column is Android's activity duration.
All other columns are times from guest start.

| Guest | Driver | Boot complete | Launcher | Home | First swipe | Drawer open |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 187 | Geometry | 20.216 s | 8.303 s | 30.401 s | 31.632 s | 33.532 s |
| 188 | Packaged | 20.764 s | 6.351 s | 27.872 s | 29.146 s | 31.967 s |
| 189 | Packaged | 20.604 s | 6.493 s | 27.545 s | 28.781 s | 30.899 s |
| 190 | Geometry | 20.370 s | 8.789 s | 31.474 s | 32.725 s | 34.364 s |

Both packaged boots showed Home within 30 s. Guest 186 previously took
30.610 s with those files. The packaged driver stays the default. The
harness took 1.23 to 1.28 s to send the first swipe after matching Home.
Even with earlier Home frames, the two packaged guests needed another
2.82 and 2.12 s from the swipe to the fully matched drawer. These times
include animation. The 30 s interaction goal remains open.

All 56 action windows passed. The styled Home, drawer and return captures
passed the corresponding visual checks and failed the stock checks. The
initial dock on guest 190 passed the icon presence test before matching
the exact settled dock pixels. All four returns matched the settled
dock. Drawers and returned Home frames in both pairs matched pixel for
pixel below the status bar. The first Settings screenshots differed in
the animated taskbar tutorial. Neither trial changes the iPad.

Separate trace guests used an instrumented driver, scheduler tracing,
CPU sampling and Looper logging. The harness excludes those runs from
timed results. Guest 191 exposed two issues in the first sampler. It
assumed at most two threads named RenderThread and treated a sequential
scan of hundreds of processes as instantaneous. Its process report was
rejected. Attempt 192 stopped before guest startup because staging
detected the changed sampler digest. The revised sampler records scan
duration and allows multiple threads sharing a name. A regression test
checks that the exact sampler matches the pinned digest before staging.

Guest 193 reported seven contiguous intervals entirely within the
launcher unlock to taskbar root view interval, including the final
scan duration. The sample starts were 132.1 to 3102.1 ms after unlock.
The last scan took 50 ms. The root view event occurred at 3646.9 ms.
Of 5200 CPU-ms attributed to observed processes, system_server used
1090, Launcher3 used 970, SurfaceFlinger used 740 and SystemUI used 720.
Across six of those intervals the launcher's RenderThread group ran
for 717 ms and spent 1407 ms runnable in the queue, summed over threads.
Those waits can overlap. The longest retained graphics release was
1485 ms, of which 1194 ms overlapped recorded compiler calls. This
points to both CPU contention and software graphics compilation as
candidates for further measurement. It does not establish the impact
of changing either on the packaged driver or the physical iPad.

All 161 host checks and 113 Pi checks in the selected regression suites
passed. The real-image guard also rejected incompatible driver and
launcher combinations before modifying the staged image. The style
archive passed its ten file checksums. Home and drawer in the archive
matched both packaged runs byte for byte.

### Startup layout and launcher bitmap trials on H4, 2026-12-30

Android Settings can show an indeterminate horizontal progress bar
after two seconds in FallbackHome. An optional resource overlay retains
the localized title and its fade, with no continuously animated bar.
The original boot animation stays enabled. The observer requires Android
to report that the overlay is enabled. A separate host task captured
two primary plane previews per guest after the boot property. In the
second previews at 23.37 to 23.99 seconds of guest uptime, the middle
two guests showed the bar. The other two showed only the title over
the background. The source layout, compiled resource reference, APK
signature and overlay digest were checked on the host. The original
theme overlay also rebuilt to its earlier digest.

All four boots used fresh data, the same styled launcher, packaged
graphics driver and full H4 portrait profile. The Launcher column is
the Android activity duration. The remaining times are from VM start.

| Guest | Progress bar | Boot complete | Launcher | Home | First swipe | Drawer open |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 194 | Static title | 20.393 s | 5.694 s | 29.205 s | 30.447 s | 32.794 s |
| 195 | Animated | 20.516 s | 9.448 s | 32.047 s | 33.285 s | 35.992 s |
| 196 | Animated | 20.750 s | 8.933 s | 30.402 s | 31.638 s | 33.622 s |
| 197 | Static title | 20.457 s | 6.593 s | 28.476 s | 29.745 s | 32.118 s |

The static title had a 2.384 s lower median Home time in this series.
Previous runs 188 and 189 with the animated bar reached Home earlier
than either static trial. The four runs provide a reason to investigate
further, with too much variation to establish a repeatable improvement.
The static title remains optional. No run in this group opened the
drawer before 30 s.

The new optional `--require-drawer` report requires a valid timestamp
and the matched first drawer before 30 s. All existing checks must pass.
A replay of run 171 passed at 29.893 s with the original launcher.
Styled runs 186, 188 and 189 missed the stricter goal. The report
also separates test preparation after Home from swipe response time.

All 56 action windows matched. Across the two pairs, the first swipe
to the fully matched drawer took a median 2359.7 ms with the static
layout and 2345.6 ms with the original. The static guests showed Home
before the dock reached its final position. Both pairs had identical
sampled drawer, returned Home and Files pixels below the status bar.
The first Settings captures differed inside the taskbar tutorial.

A separate Launcher3 trial targets the two kinds of offscreen bitmap
work observed in launcher setup. The original Android source constructs
the notification dot via DeviceProfile, DotRenderer and createPill.
The experiment uses BitmapRenderer.createSoftwareBitmap for the pill
and the AOSP software mode for the white icon shadow. Only the two
instruction operands and the DEX header checksums changed inside the
original launcher DEX. All other unsigned APK entries matched the
styled launcher. Two builds matched exactly, including the ARM64 ODEX
and VDEX. The image verifier accepted a staged system copy and the
bundle checks rejected a mix of experimental and original inputs.

Guest 198 used both CPU bitmap changes with the standard animated
startup screen. The boot property appeared at 20.671 s. Android's
Launcher3 activity duration was 9.153 s. Home appeared at 31.749 s.
The swipe began at 32.986 s and the first drawer matched at 34.738 s.
The 1752.6 ms gesture interval is one observation. Neither the boot
deadline nor a consistent reduction in first swipe time was established.

All 14 actions in guest 198 matched, bringing the five-guest total
to 70 of 70. Home, drawer, returned Home and both Files previews
matched guest 195 pixel for pixel below the status bar at 384 x 512.
The Settings difference was within the taskbar tutorial. All five
guests passed their exit scans, 60 Hz scheduler and Settings ART
checks. This does not measure sustained frame rate or physical touch.

The desktop ran 164 checks and the Pi ran 116. The startup layout
verifier rejected the original signed theme overlay. The runner also
rejected reversed launcher inputs before creating a trial. Neither
experiment is enabled by default. No iPad partition or boot selection
changed. See the [reproduction instructions](boot/README.md#measure-the-complete-first-swipe-on-tablet-home).

### Software Canvas on styled Launcher3, 2026-12-30

The new H4 variant changes the application-level hardwareAccelerated
boolean on the test-signed AOSP launcher. It uses both CPU bitmap paths
from guest 198. The DEX files, ODEX and VDEX match that trial, as do
all non-signature APK entries except four bytes of the manifest. Two
independent builds matched. The original driver, boot animation,
portrait resolution, two virtual CPUs, 2 GiB RAM and 16 KiB page
profile stay in place. Other Android processes retain their normal
graphics paths. There is no physical GPU measurement in this series.

Guest 199 reported Launcher3 at 23.155 s. The old pixel signatures
rejected its rendered Home. Four captured frames showed a functional
launcher. Separate gestures on that calibration guest opened the
drawer, Settings and Files and returned Home. This failed trial is
excluded from timing results. The new checks use the same screen
regions, with exact Canvas-specific hashes. Cross-checks rejected each
renderer on the other renderer's captures. At the sampled 384 x 512
resolution, guest 200 and guest 198 differed by a mean absolute value
of 0.117 per 8-bit channel on returned Home and 0.086 in the drawer,
excluding the first ten rows.

Each guest starts with blank data. Timing begins at VM launch after
host staging. It includes Android startup, the activity display event,
a matching frame and the first successful swipe. Drawer time includes
input test preparation. The Launcher column is the activity duration
reported by Android.

| Guest | Temporary startup | Boot complete | Launcher | Home | Drawer open |
| --- | --- | ---: | ---: | ---: | ---: |
| 200 | Animated bar | 20.554 s | 3.461 s | 24.854 s | 26.775 s |
| 201 | Animated bar | 20.371 s | 7.148 s | 29.373 s | 31.712 s |
| 202 | Animated bar | 20.601 s | 5.986 s | 27.632 s | 29.614 s |
| 203 | Static title | 20.806 s | 2.539 s | 24.852 s | 27.078 s |
| 204 | Static title | 20.115 s | 3.271 s | 25.563 s | 27.465 s |
| 205 | Static title | 20.351 s | 2.224 s | 23.157 s | 26.910 s |

The original progress bar series missed the interaction target on
guest 201. The strict report returned 1 and the packer refused to
produce an archive. The static series had a median of 24.852 s to
Home and 27.078 s to the open drawer. The three first swipes took
997.6, 641.5 and 2516.6 ms. Earlier Home can coincide with a slower
swipe. These are consecutive groups of three fresh boots, with no
claim about long-term reliability or a physical iPad.

All 42 gesture windows in the static group matched. Median times from
input to matching frame were 6.477 s and 2.812 s for the first and
second Settings launches, 4.017 s and 1.980 s for Files, and 2.176 s
for returning Home across all 15 returns. The physical display and
touchscreen were outside this test. The H4 image audit and synthetic
Apple touch decoder checks also passed separately.

Independent desktop and Pi packers produced identical private archives
with SHA256
`1e9a99e3c0a190ece6c47dc9387003c032a77238da216f77235f165ae4bc8110`.
The extracted files matched all six checksums. Applying the extracted
launcher to a fresh temporary H4 copy reproduced CANVAS_SYSTEM. The
add-on includes the temporary static title, the three matched Launcher3
files, the three numeric results and reproduction instructions.

Guest 206 ran separately with four additional Home controls. Boot
completion occurred at 20.346 s, Home at 24.021 s and the first open
drawer at 26.472 s. The extended observation period is for the extra
gestures. This guest is excluded from the packaged results.
All 22 actions matched and the exit scan passed. From Home, tapping
Settings and Files after their earlier launches took 2.400 and 2.720 s.
Tapping the header clock and search field opened their respective apps
in 2.660 and 1.898 s. All four Home returns matched. This checks the
destination screens, without executing queries or setting alarms.

### Software Canvas for Settings and Files, 2026-12-30

The ARM64 comparison keeps the Launcher3 tablet layout, static
temporary title, Android animation, driver, virtual display, CPU and
RAM profile used by guests 203 through 205. Only the two test-signed
APK files in the scratch image differ. Settings disables the existing
hardwareAccelerated flag. DocumentsUI adds it at application scope
with a value of false. The decoded manifest comparison covered the
whole tree. Both APKs retained the original AOSP platform test
identity, code and resources. Two independent APK builds matched.
Rebuilding Launcher3 with the shared signing helper also reproduced
the existing APK, ODEX and VDEX exactly.

Guest 207 collected calibration frames and deliberately exited without
a score. Software drawing changes text and icon rasterization. At the
384 x 512 preview scale, the mean absolute change from guest 203
below the first ten rows was 0.149 per 8-bit channel for first-open
Settings and 0.104 for Files. The same regions now have separate
exact signatures. The second Settings opening must expose the Display
row below the initial taskbar tutorial. The validators also reject the
other renderer's frames.

| Guest | Boot complete | Home | First drawer | Settings first / repeat | Files first / repeat |
| --- | ---: | ---: | ---: | ---: | ---: |
| 208 | 20.727 s | 24.691 s | 26.910 s | 3629.8 / 2849.5 ms | 3482.2 / 2431.5 ms |
| 209 | 20.495 s | 23.799 s | 27.405 s | 5332.7 / 3021.1 ms | 3106.5 / 2165.7 ms |
| 210 | 19.856 s | 23.926 s | 25.849 s | 4728.6 / 2921.1 ms | 2990.0 / 2292.1 ms |

The three guests passed all 42 gesture windows and exit checks. The
median Home time was 23.926 s and the median first open drawer was
26.910 s from VM launch. Compared with the preceding launcher-only
group, the median first Settings and Files screen times fell 27.0%
and 22.7%. Reopening took 3.9% and 15.7% longer respectively. The
median time to the first 32 changed samples on initial Settings input
rose from 424.8 ms to 668.5 ms even though the destination appeared
sooner. These samples can include unrelated screen changes. The
comparison uses two small sequential groups. Keep this optional
while investigating earlier input feedback and repeat launch costs.

The standard exit scanner ran on all three guests.
An independent scan after the last gesture on guests 209 and 210
found zero retained errors in each of six DRM categories. The extra
scanner was not running for 208.
The extra scanner looks for the error messages emitted by the paired
Android DRM framebuffer importer and atomic state manager. Duplicate
copies of log records count once. Retained records are incomplete by
nature. A clean scan cannot establish physical display reliability.

All 167 host tests across ten suites passed. The original H4 kernel,
initrd, device tree and image checksum files verified. The original
system and vendor image bytes matched their digests. The ARM64 BusyBox
renderer from the original initrd passed all 20 checkpoint patterns.
The original image path, a symlink bundle and a mismatched launcher
control were rejected in separate checks. No physical launch or iPad
storage change was made. See the [reproduction steps](boot/README.md#h4-settings-and-documentsui-software-canvas).

### Classic Z2 input on ARM64 KVM, 2026-12-30

The J72t launch104 tree selects apple,j71t-touchscreen. Its matching
vendor module uses the J71T classic parser and the N1 IRQ handler.
The similarly named J72 delayed work path is gated on a different
variant. Its adaptive delay values do not establish a physical touch
report rate for this device.

The original virtual tablet converted USB directly to single-touch
events. The optional input module generates classic frames from the
same QEMU source, runs the bound driver's parser and uses real Linux
multitouch slots. Two contacts in the pre-Android self-test cover the
panel extremes, Y inversion, stable tracking across reordered reports,
motion, dropped contacts and final release. A separate event in the
kernel log confirms a tracked upward swipe and release during Android.
The guest input name matches the original iPad6_11_Touchscreen.idc
file in the verified vendor image. No physical SPI transfer is simulated.

Guest 213 used the decoder without packet framing and the static
launcher. It completed boot at 20.328 s, displayed Home at 24.955 s
and opened the drawer at 27.363 s. All 14 actions matched. The
final module also checks the Gen2 framing with the driver's validator.
The startup check includes corrupt header, corrupt payload, truncated
packet and trailing-byte cases. All 29 versioned imports matched the
pinned kernel. Two builds of the final module were byte-identical.
Rebuilding the original mode still yielded the previous module hash.

Guest 214 used the final module, the static launcher, Canvas apps
and extended shortcut checks. Its attachment marker appeared at
1.889 s. Boot completed at 21.236 s, Home matched at 25.260 s and
the drawer matched at 27.540 s. All 22 actions matched in order,
including Clock and Search from the header and Home after each tap.
Initial Settings and Files times were 4872.1 and 3200.8 ms. Their
second opens took 2733.2 and 2264.5 ms. All six retained DRM error
counts were zero in both guests. The ten desktop suites passed 169
tests. The three Pi suites passed 75 tests after the missing source
extractor was copied into the host test directory.

These runs exercise synthetic packets and Android navigation. The
two-contact check runs before Android starts. Hardware calibration,
real multitouch gestures in apps, touch-to-display latency and the
physical GPU remain unverified. See the [build and test guide](boot/README.md#run-the-h4-classic-multitouch-decoder-in-the-vm).

### Two contacts in the Android launcher, 2026-12-30

Two fresh static-layout guests repeated the standard Gen2 trial.
A separate opt-in launcher and module add the two-contact diagnostic.
All measurements start at guest launch, excluding host staging. The
drawer measurement includes the automated delay before the first swipe.

| Guest | Boot property | Confirmed Home | Open drawer | Checks |
| --- | ---: | ---: | ---: | --- |
| 215 | 20.534 s | 23.517 s | 25.7964 s | 14 timed actions |
| 216 | 20.251 s | 25.970 s | 27.9487 s | 14 timed actions |
| 219 | 20.553 s | 24.254 s | 27.2687 s | 22 timed actions plus spread and pinch |

Guest 217 enlarged the whole header. The app row verifier had a
mistyped digest and the captured image showed a clipped clock. The
verifier now uses the normal Canvas row digest. The diagnostic scales
only the search field. Guest 218 passed expansion and failed restoration.
Both failures are excluded from the successful table. Android's tablet
configuration specifies a minimum scaling span of 32 mm. The revised
pinch runs from 218 to 116 sample pixels, keeping its final samples
above the nominal minimum while still shrinking to less than 60 percent.

Guest 219 exercised two mirrored contacts through the pinned Gen2
parser, Linux slots and Android ScaleGestureDetector. The search
field grew by 25 percent and returned to normal. The tests required
a fresh frame for each change, a visible clock and the original app
row. The eight shortcut actions followed the two-contact test.
The six retained DRM error counters were zero. The first Settings
and Files matches took 6.256 and 3.822 s. The four shortcut matches
took 1.793 to 2.695 s each. These measure time to recognized content,
including rendering, and do not establish touch latency. The two launcher builds
produced identical APK, ODEX and VDEX files. Two builds of the optional
module matched as well. The normal module kept its existing digest.

These are portrait H4 VM results using two virtual CPUs, 2 GiB of
guest RAM and 16 KiB pages. The diagnostic leaves the normal Android
launcher bundle unchanged. It exercises a synthetic second contact
in one app. Independent fingers, the physical SPI controller, GPU,
panel, touch latency and native boot on the iPad remain unverified.

### Reduced motion with Canvas apps and classic input, 2026-12-30

The packaged H4 path now passes the optional animator setting to the
guest. It had only reached the unbundled path. Each experimental boot
used fresh guest data, two virtual CPUs, 2 GiB, the same 1536 by 2048
portrait VM profile, Canvas Settings and Files, and the Gen2 input
test. Animation scale zero was read back between boot completion
and the first verified Home frame. Boot times exclude host staging.

| Guest | Mode | Boot complete | Home | Open drawer | Result |
| --- | --- | ---: | ---: | ---: | --- |
| 214 | Earlier classic, normal animator | 21.236 s | 25.260 s | 27.5403 s | 22 actions |
| 220 | Classic, reduced | 20.353 s | 24.504 s | 26.8784 s | Failed final return timing |
| 221 | Pinch, reduced | 20.588 s | 24.639 s | 26.7380 s | 22 actions and two gestures |
| 222 | Classic, reduced, three regions | 20.929 s | 24.723 s | 26.7985 s | 22 actions |
| 223 | Pinch, reduced, three regions | 20.383 s | 24.167 s | 26.3675 s | 22 actions and two gestures |

The later RGB frame from guest 220 showed Home. Two of 630 green
samples in the settled dock differed from the original reference by
three and two levels. The RGB difference was localized to the Gallery
tile. The missing time stays missing. New reduced-motion profiles
check exact samples of Search and the app row as well as the dock,
allowing a second reviewed dock digest only after Search. The full
RGB check is independent. The measured profiles remain distinct.

Guest 222 compared with 214 reached Settings in 2364.2 versus 4872.1 ms
and Files in 2516.8 versus 3200.8 ms. Their second opens took 1514.5
and 1938.3 ms. Tap to the matched Settings, Files, Clock and Search
shortcut destinations took 1478.1, 1601.7, 2080.2 and 1713.5 ms.
Return from Search took 2706.1 ms versus 2481.1 ms, with different Home
checks. These small sequential trials show visible delays remain.
They do not isolate causation or measure a physical touchscreen.

Guests 221 through 223 each recorded zero retained errors across
all six monitored DRM categories. The private ZIP was extracted on the Pi for 223. The read-only probe
after the drawer confirmed SystemUI StartServices in 546 ms for the
process identified by ActivityManager. This is Android's duration for
that one phase. The extra RAM scans ran after the drawer measurement
and may affect subsequent app timings. The driver still uses synthetic
input and virtual graphics. Physical boot, panel, GPU and touch on
the iPad require separate tests.

The ten existing host suites and the new SystemUI tests passed 174
checks. A wrong launcher base, corrupt archive and changed module
were rejected. The combined private ZIP SHA256 is
`1dd850ad64ea4cd5918a38ef0115e169ba6ff9dd88506f0a040c9712bc1758fe`.
See the [VM instructions](boot/README.md#run-a-reduced-motion-tablet-vm).

### Timed Android services and launcher input focus, 2026-12-30

The private ARM64 H4 guest now verifies SystemUI service startup
during boot, samples the actual launcher pixels and checks Android
InputDispatcher event 62001 for a matching focus request and delivery.
The first drawer action uses the original automated touch path. Times
in seconds start at guest launch and include observation cost. The
first drawer result includes test setup and gesture time. Host image
preparation precedes launch.

| Guest | Animation exited | Boot complete | SystemUI confirmed | Runtime confirmed | Visible Home | Input focus | Open drawer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 226 with pinch | 20.517 | 20.904 | 22.530 | 23.642 | 25.295 | 26.338 | 28.6625 |
| 227 regular | 20.244 | 20.519 | 22.151 | 20.519 | 24.834 | 25.878 | 28.1939 |

Runtime confirmation requires both Zygote and SurfaceFlinger running
while sys.boot_completed is set. SystemUI's own StartServices calls
took 505 and 500 ms respectively. These durations overlap boot.
Confirmation times are upper bounds from the host, including the
time to scan the guest's retained Android logs.

Guest 224 reached Home but failed service verification. Two reads
of the private init.svc.bootanim property by the experimental vendor
init probes were denied. The final implementation avoids these
triggers. It reads the normal Android init exit record with a zero
status and positive elapsed time. SELinux remained enforcing.
Guest 225 completed the actions but lacked the retained original
SystemUI process record at the final check. That does not prove
a restart. Neither 224 nor 225 is counted as a pass.

The new test increases and verifies the main and system log buffer
limits at 16 MiB apiece. Both guests matched all 22 timed actions, the same
SystemUI startup record before and after navigation and zero retained
errors across the six DRM categories. The two earlier incomplete
runs failed replay with the final reporting code. Guest 227 matched
first opens of Settings in 2430.5 ms and Files in 2149.9 ms. The
second opens took 1385.8 and 1758.0 ms. These are screen match times.
The checks use retained records, so they cannot rule out every
transient fault. Guest 226 included the extra spread and pinch checks.
Simulated USB input, virtual display and CPU graphics do not establish
any performance or boot time for physical hardware.

The desktop rechecked the bound H4 system and vendor image hashes,
read-only filesystem status, archive signatures, 41 kernel modules,
38 APEX payloads, 11,854 dependency names and 16 KiB alignment.
The same 16 expected runtime or optional links were absent offline.
The classic touch parser matched the shipped module and passed
the host sanitizer fixture. The clean checkout host tests passed
178 checks across 11 suites. [GitHub validation](https://github.com/7877887787787887/iOS-repo/actions/runs/52870562955) also passed the independent checks. Run `bash boot/test-h4-host.sh` from
the project directory for the image-free checks. See the
[VM instructions](boot/README.md#run-a-reduced-motion-tablet-vm).

### Battery and Lightning reporting in the styled H4 VM, 2026-12-30

The two CPU, 2 GiB ARM64 KVM guest used the J72t portrait profile,
Android 16, classic Gen2 input and the reduced-motion Canvas apps.
Both builds of the optional virtual supply module matched the SHA256
in the boot README. The saved launch104 files including system.img
and vendor.img still matched the pre-test manifest.

Trial 228 stopped before launch because a Python validation function
was called before its definition. Trial 229 ran after that fix. The
host sampled the guest's retained Android and kernel logs during 229.
BatteryService reported unplugged, USB 500 mA, dedicated AC 2100 mA,
and unplugged at 34.23, 60.25, 90.27 and 120.30 guest seconds.
Both online samples gave 5 V. Both offline samples cleared the source
and current limit. Settings also showed USB charging. The first
Home, two charging frames and a later unplugged Home provided two
distinct status icon patterns for an automated check in trial 230.

| Guest | Boot completed | Visible Home | Input focus | Open drawer |
|---|---:|---:|---:|---:|
| 229 | 20.561 s | 24.357 s | 25.393 s | 27.5322 s |
| 230 | 20.732 s | 25.082 s | 26.123 s | 28.0178 s |

Times start at VM launch. The first open drawer met the 30 s target
in both runs. Subsequent actions and power tests ran for over two
minutes. Both passed 22 timed actions, SystemUI continuity and the
final retained DRM check with zero counted failures. The second
guest verified all four status icon samples and all four power
states automatically. A local replay rejected four deliberately
swapped charging and discharging icons. All 184 image-free H4 tests
passed locally, and GitHub run 52872383084 passed independent checks
for code commit 61db894.

These readings demonstrate Android's response to scripted Linux
power supplies. They provide no physical charger, gauge, thermal,
battery life, panel or iPad boot evidence. The optional time-to-full,
state-of-health, date, charging state and policy nodes remained
absent in the guest. Graphics still used software rendering.

### Android Lights and virtual J72t backlight, 2026-12-30

The pinned s8003-j72t.dtb and matching iPad 5 source both specify
1973 for the maximum brightness. The optional Linux backlight class
device supplies this range at the HAL's expected sysfs path. The
combined module built identically three times. Rebuilding the earlier
battery-only module also reproduced its original hash. The original
launch104 kernel, tree, ramdisk and Android pair matched the manifest.

| Guest | Boot completed | Visible Home | Input focus | Open drawer |
|---|---:|---:|---:|---:|
| 231 | 20.729 s | 24.091 s | 25.137 s | 27.2719 s |
| 232 | 21.116 s | 25.401 s | 26.443 s | 28.7329 s |

The first guest checked DisplayManager readbacks and four virtual
backlight levels with the same system UID and writer PID. The second
guest also required the PID of android.hardware.light-service.j72s
at every sample. Use the second log with the current stricter report
tool. These measurements include read-only checks of guest memory
by the host. Both runs used the reduced-motion Canvas configuration,
classic touch, two virtual CPUs, 2 GiB and SELinux enforcing.

The VM reported a starting level of 0.39763778. The kernel saw
789 at startup, 402 for a request of 0.2, 1578 for 0.8 and 789
after restoration. The framework first maps the request to 8-bit
grayscale. The Android HAL then scales to the board range. The
initial and restored framework values also agreed. All four
BatteryService states, battery icon checks, 22 timed actions and
SystemUI continuity passed in each guest. The retained DRM checks
reported zero failures in the six monitored categories.

The image-free H4 suite passed 190 checks. GitHub run 52873810881
passed independent validation on 7812470. No physical iPad was
involved. This exercises the packaged HAL through Linux class I/O
in QEMU. Physical backlight levels, DWI hardware commands, panel
wake and hardware rendering still require on-device verification.

### Screen-off and wake with the H4 virtual power button, 2026-12-30

The Android 16 VM used the classic touch decoder, software Canvas
apps, two vCPUs, 2 GiB, the virtual supply fixture and the virtual
backlight. The button used the QEMU PL061 GPIO line mapped to Linux
KEY_POWER. The optional test ran after all normal navigation checks.

Both original attempts, guests 233 and 234, met the boot deadline
and failed the post-wake drawer check. The first failed with a
camera wake reason and a Java crash. In guest 234 the kernel logged
suspend-to-idle entry and exit. The backlight was off for 3178 ms.
GestureLauncherService reported 269 ms between button presses and
launched the camera. PowerManagerService reported a camera wake.
Camera2 failed to start CameraActivity with an array length of zero
and index zero. This evidence came from a filtered read of the
guest logs before RAM release. The direct camera path remains open.

Android's GestureLauncherService compares input uptime with a 300 ms
double-press threshold. A brief, self-expiring 450 ms wakeup event at
screen blank in the VM driver allows that interval to expire before
the kernel enters suspend. Neither the gesture setting nor Camera2
was modified. The two original failures remain rejected by the new
reporter. A second module build reproduced the same hash.

| Guest | Android complete | Home | Input focus | Drawer | Wake to Home | Swipe to drawer after wake |
|---|---:|---:|---:|---:|---:|---:|
| 235 | 21.639 s | 25.990 s | 27.077 s | 29.1634 s | 172.8 ms | 771.7 ms |
| 236 | 20.548 s | 24.416 s | 25.516 s | 27.4554 s | 172.7 ms | 893.2 ms |

Both fresh guests passed the initial 22 actions and the additional
swipe and tap after wake. Each reported WAKE_REASON_POWER_BUTTON.
Both had kernel suspend-to-idle entry and exit in the retained ring.
In 235 the host inspected those messages separately. The VM clocks
reported 2677 ms elapsed and 643 ms active. The stricter 236 test
required the ordered kernel messages and an explicit suspend result.
Its backlight was off for 2679 ms with 651 ms active, giving 2028 ms
of suspend. Use 236 for the current report format. Its last tap after
wake returned to Home in 1233.3 ms. All timings include observation
overhead. Boot timing begins at VM launch after host preparation.

The exit scans found no retained process crashes or failures in
the six monitored DRM categories on the revised guests. The original
boot artifacts matched their manifest. All 198 image-free H4 checks
passed locally. A subset of 51 passed on the Pi. GitHub independent
validation passed on 0f35e64 in run 52876176382. These results apply
to the ARM64 VM. Physical GPIO, panel timing, suspend and battery
life on the iPad require separate testing.

### Camera2 and the styled Android 16 VM, 2026-12-30

Trial 237 reached Home but failed the input focus gate. A separate
diagnostic on that same guest opened Camera through the drawer.
CameraActivity reached CaptureModule.init, which requested the facing
of camera zero. AndroidCameraDeviceInfo.getCharacteristics indexed a
zero-length array and the app crashed. This reproduced the earlier
wake failure without a power-button gesture.

Trial 238 used a guarded Camera2. The same app process reported zero
devices, and focus returned to the launcher. The frame check failed.
The original SetActivitiesCameraReceiver disables the launcher alias
when no camera feature is advertised. The captured drawer showed eight
apps instead of nine. Trial 239 kept the alias available for retries
in the VM. The exact nine-icon drawer came back after the tap, the
Home control worked and the process-bound event passed. The reported
suspend duration was 2030 ms and the wake-to-Home time was 179.8 ms.
Two local builds produced identical APK, ODEX and VDEX files. The
equivalent platform source patch passed a dry run.

Trial 239 remains incomplete. Boot completion took 21.937 s, Home
26.891 s, focus 28.077 s and the drawer 30.2981 s. The final kernel
log scan lacked the classic Z2 swipe and scheduler period markers.
A successful camera-path check cannot establish an overall pass.
This VM has no camera hardware. Neither capture nor a physical iPad
boot was tested.

### Real-time styled navigation recording, 2026-12-30

Trial 240 used the normal reduced-motion guest without the camera
experiment. The system completed boot in 21.546 s. The first verified
Home frame arrived in 25.296 s, input focus in 26.333 s and the drawer
in 28.3036 s. The host then completed all 22 actions and captured
a separate continuous 36.61 s navigation sequence. The two exported
copies differ by touch indicators. Checks on the original frames found
Home, the drawer, Settings, a changed list, the original Settings list,
Home, Downloads, Home, Clock and Home in order. The two list swipes
each produced ten distinct captured content frames. The 30 fps H.264
output uses repeated frames. These measurements do not imply 30 or 60
unique frames per second.

Trial 240 was incomplete in the original report. A concurrent read of
the same kernel log observed the Z2 swipe record and 60 Hz scheduler
period marker, then saw both disappear before the exit scan. The updated
observer checks after navigation actions as well as on exit. It retains
evidence of pacing errors even when a success is also present. The
original report remains unchanged.

### Combined driver checks and silent stereo output, 2026-12-30

The Pi ran fresh J72t-profile H4 guests with synthetic Gen2 input, two
virtual CPUs, 2 GiB RAM, reduced motion, software Canvas and the guarded
Camera2. All times are host seconds from guest launch, excluding setup.

| Trial | Boot completed | Visible Home | Input focus | Drawer | Outcome |
| --- | ---: | ---: | ---: | ---: | --- |
| 241 recording control | 20.755 | 24.429 | 25.489 | 28.0249 | 22 actions, tour and final checks passed |
| 242 combined | 20.352 | 24.475 | 25.564 | 27.8306 | 22 actions, display cycle, battery, lights and Camera2 passed |
| 243 added ALSA mixer | 19.645 | 23.330 | 24.372 | 26.5229 | Missing or conflicting framework power transitions |
| 244 added AudioTrack | 20.537 | 23.791 | 24.844 | 27.1498 | Navigation passed, PCM frame drops observed |
| 245 paced PCM | 19.565 | 23.030 | 24.073 | 26.0552 | 22 actions, wake, Camera2 and silent stereo passed |

Trial 241 saved the swipe and display-period events before the kernel
log wrapped. Trial 242 included 2028 ms of suspend and matched the Home
frame 173.1 ms after wake. Its retained AudioSystem records showed
repeated strategy, volume and device lookup failures. These were outside
the navigation checks. The vendor image expects a specific ALSA sound
card. Trial 243 provided a VM-only implementation of those controls.
Android selected Speakers, Speaker Playback Switch and Speakers Switch.
The retained AudioSystem errors disappeared. The screen and Camera2
returned, but the power-button assertion failed and this is not a pass.

In trial 244 AudioTrack advanced by all 24,000 stereo frames while
AHAL_StreamAlsa logged repeated 4096-frame drops. The output writer
can receive a short write from MonoPipe and still acknowledge the
requested count to Android. The new VM experiment enables the existing
blocking writer in the test audio service. The guest uses the original
H4 policy, endpoint names and test signers. The revised test rejects
retained ALSA transfer warnings and requires evidence from the kernel,
the audio process and the Android application API.

Trial 245 passed the combined checks. The virtual speaker route played
24,000 frames of digital silence at 48 kHz in two channels. The retained
log showed PCM teardown without transfer warnings or AudioSystem errors.
The virtual display returned to Home 199.4 ms after wake following
2030 ms suspended. The virtual backlight returned to 789 after testing
402 and 1578. Camera2 handled zero devices and returned to the launcher.
The retained DRM scan found zero errors in the six monitored categories.

The guest still logged a failure loading Effect_Tick.ogg, invalid volume
index ranges, AudioFlinger moveEffects warnings and an invalid display
wake-lock request. The separate PCM probe does not test UI sounds.
Keep the blocking writer confined to this VM. Real speaker output,
hardware wake and the physical J72t boot time remain unverified.

The local checks covered 209 tests across 15 suites.
[Independent host checks](https://github.com/7877887787787887/iOS-repo/actions/runs/52882332821)
passed for the audio test code. The VM logs, video and guest binaries
remain private.

### Codec2 software service and UI sound test, 2026-12-30

The VM used the same J72t-profile H4 images as trial 245. The tap file
was present at /product/media/audio/ui/Effect_Tick.ogg and its Ogg header
described 48 kHz stereo Vorbis. The media APEX contained liboggextractor,
and the software codec APEX contained libcodec2_soft_vorbisdec and its
XML declaration. The vendor targets FCM 202504. The framework declares
IComponentStore/software over AIDL and limits HIDL to level 8. Without
a selection property the paired HalSelection.cpp defaults to HIDL.

* Trial 246 reproduced the missing Codec2 service list and the SoundPool
  failure. The observer missed the combined Zygote and SurfaceFlinger
  marker, so this run failed the report checks.
* Trial 247 selected media.c2.hal.selection=aidl in the private vendor
  copy. Codec2 listed software, system_server created the Vorbis decoder
  and the post-boot SoundPool probe decoded the original tap. This run
  failed the focus check. Only the delivery event was retained. ALSA also
  logged a position query with no open device.
* Trial 248 included the events buffer in log retention and rechecked
  the runtime trigger after sampling the launcher. Boot completed at
  20.126 s, Home appeared at 23.981 s, focus was confirmed at 25.011 s
  and the drawer matched at 27.3134 s. Measurements use elapsed host
  time from guest launch and exclude image preparation.

All 22 navigation actions ran. The virtual display recovered Home
172.7 ms after wake. Synthetic power, backlight restore, zero-camera
handling and the SoundPool tap test passed. The Android probe reported
24,000 stereo frames. No retained ALSA drops or sound load failures
were found. **Trial 248 failed the combined audio check.** It recorded
two ALSA position requests with no device open. Retained messages
also included three invalid volume ranges, two AudioFlinger moveEffects
warnings and an invalid display wake-lock request. The strict observer
did not issue a passing report.

The J72t primary stream kept its selected PCM route after ALSA teardown.
The new h4-pcm-standby.patch guards position reads until successful
startup. The host test compiled the original and patched methods with a
test double. The original queried closed handles after standby, a failed
restart and shutdown. The patched version made zero closed queries and
propagated active-stream errors. The ARM64 test APEX still needs a
source rebuild and a fresh VM run before this change can be credited
to Android. The physical tablet was unavailable.

The 211 host tests across 15 suites passed. The temporary ext4 tests
and both product audio policy checks passed. [Independent host checks](https://github.com/7877887787787887/iOS-repo/actions/runs/52884469823)
passed for the Codec2 changes. The standby C++ test requires the paired
AOSP tree and runs separately.

### Standby-aware audio service in the VM, 2026-12-30

Trial 249 reused the private J72t H4 pair, with two vCPUs, 2 GiB, 16 KiB
pages and the same navigation and driver exercises as 248. The image
preparation step used a new test-signed APEX. Its builder compiles the
ARM64 position method into a copy of the pinned audio service and keeps
the rest of that service including the earlier pacing change. The
source version now consults the worker's open proxy list directly
instead of maintaining a separate started flag.

The standby method has the following independent checks.

* The host C++ test compiled the original and revised J72s methods with
  an ALSA test double and exercised input, output, failure and recovery.
* A freestanding ARM64 test on the Pi exercised both position entries.
  The first standalone test had a linker layout error that placed a
  constant at address zero. After assigning a read-only segment above
  zero, the test passed. Its 60 method bytes matched the guest method.
* Two APEX builds matched byte for byte. Both the inner filesystem and
  outer signature verified. The original system and vendor stayed
  unchanged. The PC and Pi audio add-on archives matched and their
  files matched the ones used by the guest.
* The 212 host tests passed across 15 suites. The ARM64 and C++ tests
  above ran separately.
  [Independent host checks](https://github.com/7877887787787887/iOS-repo/actions/runs/52885879027)
  passed for the new method and verifier.

**Trial 249 passed the combined VM checks.** Times are host seconds
from guest launch. They exclude private image preparation and later
diagnostics.

| Boot property | SystemUI ready | Home visible | Launcher focus | App drawer |
| ---: | ---: | ---: | ---: | ---: |
| 20.490 | 22.051 | 24.608 | 25.648 | 27.9399 |

All 22 navigation actions completed. Synthetic power, brightness and
the zero-camera guard passed. Following 2029 ms in suspend the Home
frame matched 172.9 ms after wake. SELinux was enforcing. All six
monitored graphics error counters were zero. The retained audio
records contained the 24,000-frame stereo result and successful tap
decode from the same process. A separate replay against the guest's
retained RAM applied the stricter close-order check. It found 17
later close records from that HAL and zero ALSA warnings or errors.
The test counts later closes across the navigation sequence. It cannot
attribute each close to a particular application's stream.

Remaining issues include a display wake-lock request at sequence 5255
before PowerManagerService entered phase 500 at sequence 5856. The
paired source only looks up the display after systemReady. This explains
the rejection without establishing which caller requested the lock.
There were also Media Quality Service, Codec2 configuration and
media resource query errors. The previous volume range and moveEffects
messages did not appear in this snapshot. Log retention is incomplete,
so these issues remain open. No physical iPad or speakers were tested.

### AudioService startup and guided video, 2026-12-30

Trial 250 recorded the main system server thread entering AudioService
at sequence 5738, the invalid-display wake request at 5778 and the end
of AudioService startup at 5780. This timing narrowed the search without
a Java stack trace. The trial reached the drawer in 29.0156 s but lacked
complete framework sleep evidence and remains incomplete.

The opt-in H4 variant passes Display.INVALID_DISPLAY for the partial
handleAudioEvent wake lock. CPU protection and the acquire and release
calls remain in place. Two builds produced identical hashes for the jar,
profile and three ARM64 ART files. All 4,491 profile entries matched.
The equivalent source patch passed a dry run on the paired AOSP tree.

**Trial 251 passed the combined VM checks.** Times in seconds from
guest launch exclude staging. The Pi ran two virtual CPUs and 2 GiB RAM.

| Boot property | SystemUI ready | Home visible | Launcher focus | App drawer |
| ---: | ---: | ---: | ---: | ---: |
| 20.058 | 21.677 | 24.191 | 25.224 | 27.1081 |

The retained startup records span the 47 ms AudioService start and the
power service callback. No invalid-display request appeared. All 22
actions completed. The display cycle included 2,021 ms in suspend and a
Home match 173.2 ms after wake. SELinux was enforcing. The six tracked
DRM error counts were zero. AudioTrack returned 24,000 stereo frames of
silence and SoundPool decoded the tap. Media Quality Service, codec
configuration and resource query errors remain in the captured log.
No physical iPad display, touch panel or audio path was tested.

The guided and clean video exports use trial 241. Both preserve the
36.62 s recording and its 286 preview updates over 1,099 encoded frames.
Both decoded completely. Ten distinct content samples appeared during
each Settings scroll. The second scroll restored the initial list.
The synthetic touches and the 30 fps timeline do not measure panel
latency. The guided version places cues outside the preview.

### DeskClock launch and post-wake tour, 2026-12-30

In trial 241, four dark preview updates spanned 543.7 ms while opening
Clock. Trial 240 also showed four. The RGB audit of the raw capture
rejects trial 241 with --require-clear. The encoded 241 video held
the dark area for 17 frames at 30 fps. These are presentation frames,
not a physical display measurement.

The opt-in H4 add-on uses software Canvas only for the main DeskClock
activity. Two private builds matched, aapt showed exactly one extra
attribute and the source patch applied to the paired AOSP tree in a
dry run. The AOSP test certificate, alignment and unchanged APK contents
were checked. The same compiled code and resources are used.

Trial 252 reached Clock and the original hardware-rendered toolbar
check rejected its new rasterization. It remains incomplete. Inspection
found 583 different toolbar pixels and all four tab labels. The new
test keeps separate full toolbar and sampled hashes for each renderer.
Trial 253 passed all 22 actions and recorded a fresh tour. The raw
clock transition had no dark updates. Its report predates the extra
green-grid counters used from trial 254. The basic recording profile
excludes the PCM and startup wake add-ons. Its retained logs still
show sound loading failures and an invalid display wake request.

All startup times are host seconds from QEMU launch. Direct and tour
times measure from input to the first matching controls. The second
visit occurs after the 22 app checks.

| Trial | Home | Focus | Drawer | Direct Clock | Clock in tour | Dark time in tour |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 241 control | 24.429 | 25.489 | 28.0249 | 2223.1 ms | 2255.0 ms | 543.7 ms |
| 253 Canvas | 25.617 | 26.654 | 28.5814 | 1436.7 ms | 1054.1 ms | 0 ms |
| 254 combined, incomplete | 23.695 | 24.752 | 26.7838 | 1527.3 ms | 803.8 ms | 0 ms |
| 255 combined | 24.956 | 25.991 | 28.2213 | 1384.5 ms | 556.8 ms | 0 ms |

Trial 254 included the audio and power drivers, sleep cycle and
Camera2 guard. The Clock brightness grid had zero dark samples across
42 updates and all nine post-wake actions had zero dark frames. Two
required kernel messages were missing at exit. This run is incomplete
and its original report was not promoted. Trial 255 retains the
first complete Settings ART and overlay observations in the existing
navigation checkpoints, including failures. It also checks again
before the tour and at exit. The 265 s limit covers the extended
post-boot tests. The boot goal remains 30 s.

**Trial 255 passed the combined VM checks.** The guest completed boot
in 19.936 s. Both previously missing records were present at 50.595 s.
All 22 initial actions passed. Clock had 41 direct updates without a
dark brightness grid. The virtual power and backlight checks passed.
After 2,030 ms suspended, Home matched 330.9 ms after wake. The
zero-camera handling check, tap sound decode and 24,000 silent stereo
frames passed. All six monitored graphics error counts were zero.

The post-wake tour contained 278 preview updates across 36.62 s.
Scrolling yielded eight different content samples going down and ten
going up. The original Settings content returned. Files took 2.393 s
in this tour. All nine actions finished with no detected dark update.
Both exports decoded 1,099 frames each. Their SHA-256 hashes matched
across machines. The 30 fps stream repeats frames. These are VM timings
and do not establish touchscreen, GPU or display performance on the iPad.

Two reads of the same guest log found four invalid volume curves and
two effect-move warnings before the eleven volume ranges at sequences
5126–5147. Neither kind appeared later in the retained sample. The
playback result was at sequence 16295. These early warnings remain open.

The optional audio picture-profile source patch passed 32 decision
cases before and 32 after the change on both x86-64 and ARM64 Linux.
The test compiles the paired configure branch and the service lookup
guard with a counter in place of IPC. This is source-level evidence.
The guest still uses its original media library. The TV-only picture
profile service, Codec2 configuration and required-resource query
messages need further work. A successful PCM test checks digital
silence, not physical speaker output.

The 224 host tests passed in 16 suites on the PC and Pi.
[GitHub validation](https://github.com/7877887787787887/iOS-repo/actions/runs/52890669303)
passed for the timing observer and volume checks.

### H4 audio profile and Quickstep focus, 2026-12-30

Two clean builds in WSL produced identical H4 ARM64 library and fixture
bytes. The first experimental fixture faulted on the Pi because its
read-only data was mapped at zero. The corrected fixture links that
data at 0x100000 and passed all 16 cases. This was a host test failure.
The original system image remains unchanged. Only the disposable VM
copy contains the compiled audio profile helper.

Trial 256 reached Home in 23.887 s but failed the original global
picture service check. In the retained diagnostics the 12 Vorbis
configurations no longer had the 12 missing picture service errors
seen in trial 255. One lookup remained in HEVC. The revised check
requires explicit positive Vorbis evidence and separately accounts
for a video lookup only with matching HEVC log records.

Trial 257 stopped before the first gesture. The Quickstep input
grant at sequence 13690 crossed a 16 KiB page boundary 30 bytes into
the event payload. The next virtual page was elsewhere in guest RAM.
Replaying the captured fragments recovered the grant for request
13366. The reader requires a unique continuation, matching launcher
channel, consistent reason length and the next log sequence with
a compatible timestamp. Synthetic tests reject missing, ambiguous,
stale and truncated fragments. The trial was ended via QEMU and
is excluded from navigation results.

Trial 258 passed with SELinux enforcing. The 2 vCPU, 2 GiB KVM guest
reported boot completion at 20.919 s. Home appeared at 25.987 s, input
focus at 27.026 s and the drawer at 29.3097 s, including guest preinit.
These timings exclude host image preparation. All 22 navigation actions
passed. After a 2028 ms simulated suspend, Home returned in 212.6 ms.
The test covered virtual power and brightness, zero-camera handling,
48 kHz silent stereo playback and SoundPool decoding. The six monitored
DRM error counters were zero.

The nine post-wake gestures took 36.62 s. The 276 captured updates had
zero detected black frames and ten distinct content samples for each
scroll direction. Settings, Files and Clock matched after 1405.9,
1565.0 and 559.9 ms respectively during the recording. The guided
and clean H.264 videos decoded completely and their hashes matched
after transfer. Both use wall-clock timing with held preview frames.

The retained records contain 12 Vorbis creations, zero audio picture
service errors and one HEVC lookup error. All 11 volume ranges preceded
playback. This sample had no volume curve or effect-move warnings.
Earlier samples varied. Twelve Codec2 configuration errors, one failed
resource query (6) and a DeskClock debugger agent message remain.
Physical sound, display acceleration, touch and boot are unverified.

All 228 host checks passed in 16 suites on the PC and Pi.
[GitHub validation](https://github.com/7877887787787887/iOS-repo/actions/runs/52892915739)
passed for the media and input changes.

### H4 Vorbis tuning comparison, 2026-12-30

Trial 259 retained the existing output usage request and recorded
its status. In all 12 cases, the Codec2 interface error was followed
at the very next log sequence by a software Vorbis output usage
response of 6 (C2_BAD_INDEX) for 0x5200081c. The diagnostic also
retained a media server resource error. Android reported boot complete
at 20.879 s, visible Home at 25.155 s, focus at 26.187 s and the
app drawer at 28.6296 s. Three early volume curve errors and two
effect-move warnings were present.

The paired source decision method and the compiled H4 helper agreed
on all 128 cases on x86-64 and ARM64 Linux. The 231 host tests passed
in 16 suites on each machine. [GitHub validation](https://github.com/7877887787787887/iOS-repo/actions/runs/52894939165)
passed. The source patch was applied to a scratch tree for testing.
Only the pinned VM library was rebuilt with the new helper.

Trial 260 used the capability guard. The 2 vCPU, 2 GiB guest reported
boot completion at 20.480 s, Home at 24.142 s and input focus at
25.188 s. The first drawer match was at 28.6866 s. It was 57 ms later
than trial 259, so the single comparison does not establish a startup
speedup. All 22 actions and nine post-wake gestures passed. Home was
visible 174.8 ms after wake. All six monitored DRM error counts were
zero. No black frames were found among the post-wake samples.

The retained trial 260 records showed 12 Vorbis creations, 12 missing
resource tuning decisions and 10 missing output usage decisions. Each
logged decision reported 30 descriptors. Two usage records could not
be confirmed individually. There were zero retained component interface
configuration errors. The same-process audio probe had both decisions,
24,000 silent frames at 48 kHz stereo and a successful SoundPool decode.
All 11 volume ranges preceded playback. This run had no retained curve
or effect-move warnings, though they still occur on other runs.

A separate scan across process tags found a remaining resource query
failure in FuseDaemon during HEVC setup, in the same process as the
missing picture service message. The guard test checks media server
resource errors and does not cover that video case. The DeskClock
debugger agent warning also remains. No physical hardware was tested.

### HEVC configuration, decoded output and navigation, 2026-12-30

Trial 261 stopped during staging. Trial 262 corrected the staging
variable and tested the updated software codec decisions in a fresh
2 vCPU, 2 GiB H4 VM. Boot completion was observed at 20.874 s, Home
at 25.142 s, focus at 26.174 s and the drawer at 28.177 s. All 22
actions and the nine recorded gestures passed. The HEVC decoder reported
35 descriptors. The scan across log tags found no retained resource
query errors or missing HEVC picture service. This tested configuration.

Trial 263 added a three-frame MediaCodec pixel check. Gralloc rejected
YV12 usage 0x33, the software decoder failed to obtain a graphic block
and the pending output request was cancelled. The test failed. A separate
launcher display event crossed a noncontiguous 16 KiB boundary. The new
reader recovered the 2159 ms activity duration from the saved evidence.
This does not change the recorded Home time or turn trial 263 into a pass.

Trial 264 added CPU-only YV12 in the ADBE allocator. Two independent
ARM64 builds produced identical bytes, with the same exported ABI,
dependencies and 16 KiB load alignment. FFmpeg independently checked
the reference frames. MediaCodec decoded the three pictures in the
VM and verified all 18,432 samples, three timestamps and end of stream.
The silent PCM, SoundPool and separate HEVC ByteBuffer checks passed.

Boot completion was observed at 20.499 s, visible Home at 23.986 s,
input focus at 25.019 s and the first drawer match at 27.195 s. All
22 timed actions had matches. The 36.62 s post-wake recording captured
277 preview updates. The nine gestures passed the separate tour audit
with zero sampled black frames. Settings showed 10 distinct states in
each scroll direction. Both MP4 exports decoded without errors. The
recording samples a preview and holds each frame until its next update.

The overall trial 264 result was a failure. Log entry 8456 for a Vorbis
capability decision contained non-text bytes after a partial component
name. Its raw pages were released when the guest exited. A new reader
can join split decisions when a unique page has the exact following
sequence, matching process, thread, priority, tag and a close timestamp.
The new regression test covers a noncontiguous tail, mismatched headers
and duplicate candidates. No missing record was reconstructed for 264.

Trial 265 passed the combined VM checks. The host tests passed 237
cases each on the Pi and desktop. Seven pairs of saved messages also
survived 496 synthetic splits. The VM reached boot completion at 20.258 s,
Home at 24.571 s, input focus at 25.607 s and the drawer at 27.7055 s.
All 22 actions matched. Home after wake took 414.9 ms. The 36.62 s
recording had 284 preview updates and nine gestures with no sampled
black frames. The guided and clean MP4s each decoded all 1099 frames.
The codec logs showed 12 Vorbis resource and 12 usage decisions.
All six monitored DRM error counters were zero. All 11 volume ranges
were present. Unlike trial 264, no early volume errors were retained.

The passing checks have limits. Both trials had a Codec2Client release
transaction failure in the HEVC probe process after Java returned from
release and logged the correct decoded output. Native teardown remains
unverified. Trial 265 also logged unsupported gralloc formats 0x3b and
0x3c and a DeskClock debugger warning. These tests cover the VM with
software graphics. Real iPad display, audio, power and touch are untested
with this configuration.

### H4 asynchronous release and graphics diagnostics, 2026-12-30

The 264 and 265 shell processes exited immediately after the Java
release call. In this AOSP tree the JNI entry point calls releaseAsync.
JMediaCodec handles kWhatAsyncReleaseComplete by stopping its looper.
In trial 266 the probe identified its one new MediaCodec_looper and
waited for that thread to finish before reporting success. This changes
the disposable test process. Platform media services and the base H4
images were unchanged. Two DEX builds matched byte for byte. FFmpeg
verified the test stream independently. Both hosts passed 238 tests.

A live allocator scan after Camera2 returned Home counted 14 unsupported
RGBA_10101010 descriptors and 10 unsupported YCBCR_P210 descriptors.
It found no other service warnings and no retained error messages from
GraphicBufferAllocator, C2AllocatorGralloc or C2SoftHevcDec. AIDL
Allocator::isSupported and allocation both call convertToCrosDescriptor.
The Android APV decoder queries P210 support and HardwareBitmapUploader
can test 10-bit RGBA with a one-pixel allocation. The logs cannot
attribute every request to a caller. Neither format is verified as
supported. The test still uses software graphics and virtual devices.

Trial 266 passed. Boot completion was observed at 20.384 s, Home at
23.984 s, launcher focus at 25.018 s and the drawer at 27.3794 s. All
22 actions and the nine post-wake gestures matched. Home returned in
198.4 ms after wake. No black previews were observed during the tour.
The silent audio, 12 pairs of Vorbis decisions, independent software
HEVC configuration, three frames, 18,432 samples and end of stream
all passed. The probe verified looper exit. No Codec2Client errors
from that process, release transaction failures or unlinkToDeath
messages appeared in the retained diagnostics. This is one run.
The DeskClock debugger message persists. The physical device and
native GPU have not been tested with this revision.

### H4 graphics allocator format queries, 2026-12-30

Trial 267 used a rebuilt AIDL allocator service and the same CPU YV12
library as 266. The new service checks the existing minigbm mapping
before responding to single-layer isSupported calls for RGBA_10101010
and YCBCR_P210. It logs allocation attempts separately at both entry
points. Unmapped formats still return false. Two builds in different
directories matched byte for byte after normalizing the embedded source
path. Dependencies matched and the added import was exported by the
paired minigbm library. An independent vendor copy rejected changes
to the input digest, mode, label and executable path. The correct
replacement passed metadata, byte readback and filesystem checks.
The original image hash did not change.

Both hosts passed 239 tests. The private package extracted on ARM64
Linux matched the tested inputs. Its independent replay passed. The
early scan recorded eight negative 1x1 RGBA queries and ten negative
320x240 P210 queries. Neither allocation entry point was observed for
those formats. The display still uses the software graphics path.

The independent audit after display wake and Camera2 return recorded
14 RGBA and ten P210 queries at the same respective sizes. Both
allocation paths had zero retained requests for these formats. The
other allocator warnings and the three monitored client error counts
were zero. This explains the observed probes with these workloads.
It does not establish HDR support or prove every request was retained.

The 2 vCPU, 2 GiB VM passed boot completion at 20.898 s, visible Home
at 24.777 s, focus at 25.807 s and the first drawer at 27.9446 s from
guest launch. All 22 timed actions and nine recording gestures matched.
Home returned 198.1 ms after wake. The post-wake tour contained 280
preview updates over 36.61 s and no sampled black frames. Software HEVC
decode and looper exit passed. The retained Vorbis decisions covered 11
resource and 12 usage records. One resource record is unconfirmed.
Three early volume curve errors and two early moveEffects warnings
preceded all 11 stream ranges. None were observed after setup.

The wider diagnostic scan found a separate scheduling issue. An offline
replay of 1,078 retained libprocessgroup error records yielded 537
complete process writes denied across 34 target IDs. The path counts
were 179 foreground, 136 root, 133 background, 87 top-app and two
restricted. System server made 517 of those writes. There were also
538 generic follow-up messages and three damaged records. Do not sum
both types as independent failures. Both hosts passed 240 checks with
this added parser. The current AOSP image uses v1 CPU, cpuset and blkio
profiles. The paired kernel checks the opener and target credentials
at write time. The records lack a controller ID and the relevant open
credentials. Measure actual group membership and transition results
before attributing app delays to these failures. No permissions were
changed. Wakeup sysfs access errors and missing Android DropBox service
messages also require follow-up. Physical drivers remain unverified.

### H4 VM scheduling and navigation trial 268, 2026-12-30

The isolated dual scheduling kernel built twice with identical compressed
bytes. Both builds passed configuration, symbol version and embedded
firmware checks. The desktop and Pi each passed 243 host checks.
The VM retained SELinux enforcement. No package or iPad was modified.

Android reported boot at 21.015 s, visible Home at 25.159 s, input focus
at 26.209 s and the open drawer at 28.6785 s. All 22 pre-sleep actions
passed. The display returned Home in 199.6 ms. The nine-action recording
captured 263 updates over 36.61 s, 11 distinct Settings views down and
10 up with no sampled black frames. Both real-time H.264 exports decoded
through frame 1099. Settings first appeared at 1.296 s, Files at 2.127 s
and Clock at 1.089 s after their respective inputs in the warm tour.
Only Settings improved over the preceding recording. No overall speedup
is established. The graphics allocator check, silent PCM route and
three-frame HEVC decode passed. The additional volume audit rejected
a damaged retained stream 4 record. Ten other ranges were readable.
One Vorbis usage decision was absent from the retained sample.

Early kernel records showed system_server moving one target into both
CPU and cpuset top-app groups, and another into the three background
groups. Mid-run and post-Camera2 counts showed zero retained process
write denials, down from 537 in trial 267. The independent final log
scan also found zero libprocessgroup errors. Three zero-return requests
from the low-memory killer lacked confirmed membership for the same
Photo Picker process. Android logged a kill and exit for that target.
This is consistent with the kernel skipping an exiting process, though
the exit flag was not captured. The strict placement audit did not pass.
By Camera2 the ring had overwritten the early moves. Capture earlier
on the next run. Remaining suspend-service and framework messages need
separate investigation. The timing and driver results cover the VM only.

### H4 VM wakeup and sleep verification, 2026-12-31

Three disposable ARM64 guests ran on the Pi with two virtual CPUs,
2 GiB RAM and enforcing SELinux. Trial 269 traced the kernel devices.
Trial 270 changed four VM sysfs labels and limited the read tracing to
the five relevant devices. Trial 271 added kernel suspend statistics and
buffered the screen capture in host RAM. The private package was unchanged.

| Trial | Android boot complete | Home visible | Launcher input focus |
| --- | ---: | ---: | ---: |
| 269 | 20.663 s | 24.874 s | 25.910 s |
| 270 | 21.035 s | 24.678 s | 25.719 s |
| 271 | 20.889 s | 24.496 s | 25.538 s |

The control logged 240 denied wakeup reads. Its separate tour ran, but
the final observer could not recover the start of the PowerManagerService
phase 500 callback. It rejected the audio startup check. The next guest
verified the startup boundaries, all 11 volume ranges and no wakeup
read denials. The recording check rejected Settings. One 3.51 s gap
skipped 30 preview updates during an SD write. Later frames showed the
Settings list responding to gestures. Both partial trials remain excluded
from the count of successful full runs.

The placement checks found coordinated background and top-app moves
and zero retained process-group write denials. Trials 269 and 271
separately identified three requests per run for a leader with PF_EXITING
set before attachment. These are excluded from successful placements.

Trial 271 independently matched the five wakeup name callbacks and both
statistics reads to Android's suspend service. The kernel measured
163.801 ms of suspend overhead, 2029.836 ms asleep and IRQ 16 on wake.
The backlight clocks measured 2030 ms asleep. No generic sysfs read
permission was granted. The kernel and policy each built twice with
identical digests. The private VM archive SHA256 is
`1ac94e7e1f42b4dfaf0e6ccdabd083df904f2bb600fad704c43529d6f9c30e19`.

Trial 271 passed the full guest suite. The drawer opened at 27.9385 s
and Home returned 173 ms after wake. It passed 22 actions before sleep
and a nine-gesture recording after wake. The capture held 273 previews
over 36.62 s, with 12 preview updates skipped versus 38 in trial 270.
Settings, Files and Clock appeared at 1586.5, 1797.8 and 969.1 ms in the
warm recording. All sampled frames cleared the black-frame check. Both
H.264 exports decoded through frame 1099. The host suite passed 249 tests
on the desktop and 249 on the Pi. GitHub run 52905259418 passed.

The final scan counted zero wakeup read errors in 270 and 271. In 271
the earlier missing time and reason errors were also absent. An invalid
zygote_kwl unlock was still logged just before autosuspend enabled.
The paired init.zygote64.rc acquires this lock on restart. SystemSuspend
tries to release it when enabling autosuspend, and Linux reports EINVAL
for an unknown lock. This fits the cold boot observation. Two InputReader
country reads were denied, and 176 retained messages reported an
unpublished Android DropBox service. Determine their timing against
service startup. Two volume curve errors and two effect warnings preceded
initialization of all 11 stream ranges. None recurred in the retained
sample after setup. The PCM test is silent. Synthetic power and virtual
display tests cannot validate physical charging, GPU or touch support.

### H4 virtual USB input and Android reporting, 2026-12-31

The same J72t profile ran in fresh ARM64 guests on the Pi with two virtual
CPUs, 2 GiB of RAM and enforcing SELinux. Times are relative to VM boot.
Host image staging and verification precede the measurements.

| Trial | Boot complete | Home frame | Launcher input focus |
| --- | ---: | ---: | ---: |
| 272 | 20.841 s | 23.628 s | 24.669 s |
| 273 | 21.094 s | 25.103 s | 26.156 s |
| 274 | 20.774 s | 24.655 s | 25.696 s |

Trial 272 stopped at the first Home battery check. The retained frame
had the wallpaper where the status bar should have been. The observer now
waits for a newer frame on an exact match for those 14 rows within the
original deadline. It still requires the battery check before navigation.

The input kernel and matching ARM64 policy were each reproduced twice.
Both 273 and 274 traced two QEMU USB HID country registrations and both
reads returning 00 in the same system_server that started SystemUI.
The guest policy grants read access to only those two labeled files.
These tests cover virtual input and the synthetic Z2 gesture path.

In 273, 384 retained SystemServiceRegistry entries reported the missing
DropBox service. The stack showed ActivityManager looking up DropBox to
report an error before service publication, causing a further error.
The optional guard in 274 kept the CPU monitor error visible at log
sequence 3435, skipped one early report and observed startup at 3499
through 3501. A live sample showed 56 enabled submissions after startup.
The rebuilt services kept all 4491 profile entries and reproduced all
five compiled files. Disassembly confirmed the ready branch enters
the original method. No system services were disabled.

In the retained log for 274 no SystemServiceRegistry DropBox failure
was found. Other errors remain, including CPU monitor and country detector
initialization. Log retention is incomplete. The latter error is distinct
from USB HID property access.

Trial 273 passed the full navigation and exit checks. Trial 274 passed
the separate tour audit, sleep and return to Home. The final observer
then failed to confirm a unique Camera2 start and no-device log pair.
The retained camera process message alone cannot prove the pair. Keep
this as an unresolved failure. Subsequent observer checks did not run.
For the next trial, capture camera start and no-device records during
the camera action, checking process identity and sequence before exit.

Both 36.63 second video exports for 274 decoded through all 1099 frames.
The tour recorded 282 preview updates and missed eight updates. It
contained 13 distinct Settings views going down and 11 going up, with
zero black frames in the audited recording. Captures of Files and Clock
and the final Home frame passed. Screen content was sampled in real time.

The desktop and Pi each passed 254 checks in 20 suites. GitHub run
52907786967 passed on efec94a. The observed boot timing difference
between 273 and 274 is too small to establish a speed improvement.
The source preview is 384 by 512 pixels. Playback follows the original
timing with repeated frames at 30 fps. A physical J72t boot, its touch
latency, GPU acceleration, charging and audible output remain unverified.

### H4 CPU policy, Camera2 identity and native package checks, 2026-12-31

These ARM64 KVM trials used two virtual CPUs, 2 GiB RAM, 16 KiB pages
and enforcing SELinux. Times start at the VM launch clock after staging.
They do not include physical bootloader time.

| Trial | Boot complete | First Home frame | Launcher input focus |
| --- | ---: | ---: | ---: |
| 275 | 20.718 s | 23.345 s | 24.403 s |
| 276 | 20.660 s | 24.626 s | 25.677 s |
| 277 | 21.242 s | 25.754 s | 26.788 s |

Trial 275 confirmed the Camera2 launch at sequence 18444 and its no-device
message at 18561, both from app UID 10059 and PID 2472. The final sample
retained the same pair. The run failed the motion setting readback gate.
It did not establish the reason for the missing evidence in 274.

Trial 276 sampled init markers while waiting for the first Home frame.
The independent ring sample saw zero animator scale by 21.042 seconds.
The observer confirmed it at 23.765 seconds before the frame. The
reporting threshold and 30 second requirement were unchanged. Both
Camera2 samples agreed on UID 10060, PID 2498 and sequences 18480
and 18593. The test exercised the no-device behavior only.

The VM-only fixed policy module built twice with identical SHA-256
ee7d44a8b2e3a3f5d00abdbf8ad7e30a9b56ded7e7074eda7d3cfc94eba42508.
The Apple driver attempted a cluster lookup on the virtual CPUs and
returned ENOENT. QEMU does not supply those physical domains. The new
module then registered a single virtual operating point derived from
the Pi host's 2500000 kHz Linux policy. Android's CpuMonitorService
started monitoring at log sequence 3432 and handled boot completion at
9481. It reused one recent sample taken within the 500 ms minimum interval.
The host did not receive clock requests from this driver.

Trial 276 captured registration in the running VM, but the marker was
missing from retained RAM after the tour. It failed the final policy
audit. Trial 277 instead checks the complete kernel registration during
boot, then verifies Android service evidence and host policy counters
at exit. It still requires a matching frequency, an unchanged transition
counter, clock residency covering the test and the CPU monitor's boot
handler in system_server. Motion readback was confirmed at 24.221 seconds.

Trial 277 passed all combined VM gates. The guest registered the
2500000 kHz policy, the host reported a stable frequency policy for 255.87
seconds and Android's monitor reached the boot handler at sequence
9524. Launcher input focus was verified at 26.788 seconds and the first
app drawer opened at 29.0284 seconds. The two camera samples matched
UID 10060, PID 2519 and sequences 18572 and 18682. Display restoration
took 155.2 ms after 2023 ms of virtual suspend. Silent playback and HEVC
decoding passed. The retained display scan recorded zero DRM errors.
The VM uses software rendering. The original vendor selects pastel
even though its separate Mesa PowerVR library is present.

The navigation recording contained 271 preview updates with 13 skipped
updates, ten distinct views scrolling down and nine scrolling up. No
sampled black frames were found. First Settings and Files drawer
actions took 3458.4 and 2658.6 ms. The later direct taps measured
1446.5 and 1650.5 ms. No physical latency or performance gain is implied.
The audio probe found 12 volume curve errors and two effect warnings
before stream setup, with none in either category during or after setup.
There are unresolved system warnings. This run does not establish
error-free operation or repeated success for this new VM profile.

All 261 checks across 21 host suites passed on the desktop and the Pi.
GitHub runs 52910116020 and 52910359559 passed.

The separate offline audit used the original H4 launch package, including
both ext4 digests, filesystem checks, 118 APK signatures, 38 APEX payloads,
41 indexed kernel modules, 11854 ELF references and 5848 aligned segments.
Of 501 guest links, 16 had expected runtime or optional targets absent.
Both Twister cores referenced the shared controller and seven CPU levels
from 300 to 1800 MHz. The S8003 GPU referenced its firmware and four levels
from 340 to 723 MHz. All eight temporary device tree mutations were rejected.
Both CPU release addresses are zero in this template. Runtime bootloader
fixups, storage isolation and physical device operation remain unverified.
No iPad or original package was changed.

The saved kernel matched the packaged Image.gz and all 11885 vmlinux
exports matched the corresponding rows in the pinned module build.
All 3640 imported symbol versions matched across 41 vendor modules and
the two initrd NVMe modules. Native verification rejected the KVM test
kernel. Both saved Z2 builds matched the packaged module and passed the
address and undefined behavior sanitizer runs. Each run checked 14336
synthetic two-contact position frames and eight releases covering all
rows and columns of the 1536 by 2048 touch coordinate space. Contact
order alternated on each frame. These tests do not measure physical lag.

### H4 audio initialization and recorded navigation, 2026-12-31

Trial 278 repeated the previous VM settings. Home accepted input at
26.702 seconds. Only three of four synthetic power samples were retained,
so the combined check failed. Trial 279 failed vendor readback before
boot. Sharing one script file across the two independent power and light
samplers kept the next disposable image at 128 MiB with intact labels.

On the desktop and Pi, the three pinned vendor XML inputs produced the
same 11856-byte engine configuration. The desktop validated the result
against the paired Android 16 schema and checked all 260 points across
75 curves, including the internal CALL_ASSISTANT copy of PATCH.
Trial 280 showed the HAL parsing 15 groups before stream setup. A
standalone scan later missed that message and failed the combined check.
The earlier trial 277 had 12 retained invalid curve errors. The later
scan of 280 had zero, with the two early moveEffects warnings remaining.

Trial 281 retained the HAL record at sequence 827, checked all 11 stream
ranges and step factors at 4553 through 4567, and verified silent PCM at
15021. No invalid curve errors were retained. The two early moveEffects
warnings remained. All four virtual power states, backlight writer,
display cycle, safe zero-camera handling, HEVC and Vorbis checks passed.
Boot completion took 21.511 seconds, Home 25.371 and input focus 26.425.
The observer scanned audio records before sending the first swipe at
30.386 seconds. The drawer opened at 31.159, failing the combined 30 s
target. Settings first matched at 2652 ms and Files at 2900 ms. Their
subsequent Home shortcuts matched at 1576 and 1466 ms respectively.

The 36.62 second trial 281 recording contained 268 preview updates and
seven skipped updates. The capture audit found no black frames, with 14
distinct screen contents during the downward scroll and 12 during the
upward scroll. Both H.264 exports decoded without error. The guided
version had ten chapter starts matching the recorded gesture captions.
The clean version had no chapters or visual annotations. Both use 1099
encoded frames at 30 fps, holding sampled frames on the recorded timeline.
These VM results do not measure physical panel refresh, touch latency,
GPU acceleration, battery behavior or audible output on the iPad.

Trial 282 deferred the observer's three early audio scans until the first
return from the drawer. Recording was disabled in this timing run. Boot
completion was observed at 20.662 seconds, the Home frame at 24.342,
input focus at 25.376 and the drawer at 27.327. All four synthetic power
states and the 15-group audio check passed. The required normal boot
animation exit record was missing. The report rejected the run despite
the fast Home time. The reason that line was absent is unknown.

Trial 283 repeated trial 282 with the same scripts and recording off.
The normal animation exit was present with status zero and a 12.475
second duration. Android reported boot completion at 20.990 seconds.
SystemUI services were ready by 22.600, the Home frame by 23.976,
Launcher3 input focus by 25.012 and the drawer by 26.954. The first
Settings and Files screen matches took 2664 and 2397 ms. Subsequent
shortcut matches took 1419 ms for Settings, 1785 for Files, 1469 for
Clock and 1755 for Search. This is a test of the ARM64 KVM guest with
two virtual CPUs, 2 GiB of RAM, a virtual display and synthetic input.
The recording above comes from trial 281.

Trial 283 passed the combined under-30-second check and all 22 navigation
actions. The virtual display, synthetic power cycle, 15-group audio,
silent playback, HEVC pixels and fixed guest CPU policy passed. Both
hosts passed 264 tests across 21 suites. Repeatability remains open
given the missing power and animation records in earlier trials.

### H4 software press feedback and VM log retention, 2026-12-31

Trial 284 verified two identical copies of all four BatteryService
samples and the 15 audio groups. The init animation exit record was
still missing after a second log read. The strict startup check failed.
The observer now checks again immediately before reading the first
Home frame, after the launcher activity scan.

Trial 285 used the press feedback build and enabled kernel logging
for init in the VM. The normal animation exit appeared. The 128 KiB
buffer lost the boot banner and the early ALSA ready record. The three
mixer controls and playback were still present. The observer rejected
the run and the disposable guest was stopped. In trial 286 a 512 KiB
buffer retained both records. The active ring was selected by its
command line and expansion message. These are VM-only options.

The two Launcher3 builds produced identical APK, ARM64 ODEX and VDEX
files. Of 1135 APK entries only the secondary DEX, taskbar feedback XML
and three signature entries differed from the preceding Canvas build.
A captured Settings frame in 286 showed a blue Home press state, and
the early return screen matched. The direct Settings return later missed
the timing check. Its saved dock matched six earlier Search returns
byte for byte. Differences from the primary dock were limited to the
Gallery tile. The matcher now accepts either existing exact dock
digest after any app. Field and app row checks remain mandatory. The
test accepted the saved return and rejected one-bit changes in each
region as well as Drawer, Settings and Files frames. Trial 286 remains
recorded as a failure. Both desktop and Pi passed 269 tests in 21 suites.

Trial 287 passed the full VM check with the recording enabled. Observed
times from guest launch were 20.839 seconds for boot completion, 22.382
for SystemUI readiness, 24.597 for the first Home frame, 25.632 for
input focus and 28.212 for the app drawer. The pre-launch staging time
is excluded. All 22 navigation actions matched. The first Settings and
Files opens took 2643 and 2519 ms. Home shortcuts took 1276 ms for
Settings, 1650 for Files, 1463 for Clock and 1381 for Search.

The raw recording had 243 updates with six skipped. It showed 13
distinct content samples scrolling down and 12 scrolling back up, with
zero detected black frames. Both 36.63 second video exports decoded and
matched the Pi copies. Ten guided chapter starts matched the captions.
The pressed taskbar issue decreased from 145 retained RippleDrawable
errors in trial 280 to zero in 287. This comparison includes differences
in guest logging and proves neither a general speedup nor an error-free OS.

Both power records matched at 34.55, 60.59, 90.64 and 120.75 seconds.
The display cycle, silent playback, explicit volume ranges, Camera2
handling without a camera, HEVC pixels and guest CPU policy passed.
The display scan retained no DRM errors. Remaining messages included
two early audio effect moves, two taskbar constructor lookups, missing
composer capability queries and a wide-gamut configuration mismatch.
The VM does not establish native PowerVR acceleration or touchscreen,
audio, charging, storage or sleep operation on physical hardware.

### FP16 client layers and guided swipes in the H4 VM, 2026-12-31

Trial 288 used a disposable ARM64 guest with the FP16 client allocator.
Two builds matched and rebuilding the previous YV12 option reproduced
the previous library. The host test checked 12 usage combinations,
plane count and 8-byte strides including a 1536-pixel row. All 270 host
tests in 21 suites passed on both the desktop and Pi.

Android reported boot completion at 21.343 seconds. SystemUI was ready
at 22.918, Home appeared at 24.866, input focus arrived at 25.900 and
the drawer matched at 28.240. These times start at guest launch after
staging. All 22 navigation checks passed. The first Settings and Files
opens took 2610 and 2614 ms. Shortcut opens took 1527 ms for Settings,
1815 for Files, 1460 for Clock and 1410 for Search.

The nine-gesture recording retained 242 preview updates with three
skipped. The audit found ten distinct samples scrolling down, nine
scrolling back up and zero black frames. Both real-time MP4s decoded
fully and matched their copies by SHA-256. The guided version shows
each swipe and has ten verified chapter starts. The 36.63 second
exports hold the latest preview between updates.

Retained HWUI wide-gamut configuration errors fell from eight in 287 to
zero with the new allocator. No retained DRM errors or SELinux denials
were found. The optional format audit saw only capability queries for
RGBA_10101010 and YCBCR_P210. Seven warnings about a separate 101010-2
configuration remain, along with delayed frames. The VM used ANGLE
on SwiftShader. Physical FP16 rendering, display gamut and PowerVR
acceleration remain unverified.

### Android window and client buffer verification, 2026-12-31

Two independent builds of the new allocator and final test DEX matched.
Rebuilding the previous FP16 library and HEVC-only DEX also reproduced
their prior digests. The driver test used the real minigbm lookup code
to check render and texture access, 4-byte RGB10_A2 stride, YV12, FP16,
and rejection of direct scanout and unsupported use flags.

Trial 289 stopped during staging. The runner cleared its own layer
option when removing inherited options. Trial 290 exported it after
the reset and verified two window formats. The FP16 query requested
the default fixed-point component type and failed. The shell recorded
a launch failure after the successful HEVC decode, which also caused
the combined HEVC check to reject the run. Both remain failures.

Trial 291 explicitly chose floating-point components for FP16 and
fixed-point components for RGBA8 and RGB10_A2. The shell process read
six expected pixels across three offscreen windows, acquired matching
64 by 32 hardware buffers from ImageReader, and released all windows.
The 10-bit client format is RGBA_1010102. A separate allocator audit saw
16 negative RGBA_10101010 queries and ten negative YCBCR_P210 queries,
no attempts to allocate either format and no retained client errors at
the three monitored allocator and decoder tags.

The timing check matched two retained slow SystemUI frames before
the display wake cycle. They covered 5384 ms of guest time together.
A 3919 ms swap interval coincided with 3725 ms of the traversal interval on a
second frame. This timing indicates overlap without establishing which
operation or thread was blocking. The guest used SwiftShader. Physical
graphics, driver performance and boot time on the iPad remain unverified.

From guest launch after staging, Android boot completed in 20.561 s,
SystemUI readiness was observed at 22.123 s, Home at 24.736 s, input
focus at 25.816 s and the drawer at 27.971 s. All 22 actions passed.
The first opens of Settings and Files matched at 2415 ms and 2364 ms.
The display cycle, wake navigation, virtual power and lighting, camera
absence handling, silent PCM and HEVC checks passed. The runner returned
zero. This trial omitted the optional tour recording.

The retained 101010-2 HWUI configuration warning count fell from seven
in trial 288 to zero. The wide-gamut, DRM and SELinux denial counts
remained zero. Four composer messages at error severity and nine
skipped-frame reports remained. This comparison cannot establish
a general speedup. All 274 host tests in 21 suites passed on both
the desktop and Pi.

### SystemUI software shader compilation on the ARM64 VM, 2026-12-31

Trial 292 collected 75 SystemUI trace spans. The longest recorded swap
ran from 21.438 to 25.292 seconds. Eleven consecutive CPU intervals
inside it covered 3.580 seconds between scan starts. Across two to four
render threads the counters added up to 651 ms scheduled and 2874 ms
waiting to run. Thread times can overlap. The retained extract had 60
complete samples. The analysis excluded gaps and a torn record. The
saved payloads lack writer UIDs, so this is a timing reconstruction
only. These numbers cannot establish which work stalled the frame.
Tracing was off for the comparison below.

The two fresh guests used the same swizzle and queue settings. Trial 293
selected LLVM CodeGenOpt::None in SystemUI alone. The runtime check
verified the marker from SystemUI, absent from 294. Two incremental
builds produced identical experimental libraries. Both libraries passed
offscreen queue relay, full and odd-size channel conversion, padding,
and repeated triangle tests.

| Measurement | Standard compilation, 294 | Experimental, 293 |
|---|---:|---:|
| Android boot complete | 20.956 s | 20.728 s |
| Home visible | 24.922 s | 24.471 s |
| Launcher input focus | 25.965 s | 25.528 s |
| App drawer visible | 27.944 s | 27.696 s |
| Longest retained SystemUI swap | 4475 ms | 3156 ms |
| Time covered by four retained slow frames | 8646 ms | 5560 ms |
| First Settings match | 2362 ms | 2477 ms |
| First Files match | 2532 ms | 2844 ms |
| Median of 22 navigation matches | 1527 ms | 1564 ms |
| Home after display wake | 252 ms | 1218 ms |

Times begin at guest launch after staging. An action match measures
time from the input to the expected screen. Both runs passed all 22
actions, the display cycle, three window formats and the graphics
error checks. Neither retained log showed an SELinux denial or a
wide-gamut or 101010-2 configuration error. Each retained six composer
capability errors. Skipped-frame reports fell from 12 to eight.

The experiment won 15 of 22 action comparisons, but the sum changed
by only 39 ms. The slower first app opens and wake result warrant
repeat tests in alternating order. Keep this optional. The default
VM still uses its original driver. One pair of software-rendered
guests cannot predict PowerVR or physical iPad performance.

### H4 display composer, wake timing and reverse-order checks, 2026-12-31

Trial 295 failed at the Camera2 process identity check after completing
the 22 navigation matches. Its retained faults did not include the
damaged start record, so the cause remains unconfirmed. Do not count
it as a pass. Trial 296 captured both the Android binary process event
and ActivityManager start from the same system-server thread. Replaying
those launch bytes with six deliberate page splits in the UID field
passed. Tests reject missing, ambiguous and contradictory continuations.
The reader still needs a complete start and a corresponding app event
in the same scan. These tests cover zero devices in the VM.

Trial 296 ran the shader control before the experiment in 297. Both
passed the full guest suite. A separate gralloc audit of 296 failed to
produce a result. The strict gralloc audit of 297 passed. Both trials
used extra read-only host observers near wake. The large difference
between brightness and the Home check prompted a stricter observer
starting with 297. A guest frame timestamp must now be later than the
entire millisecond of the brightness callback. Keep wake results separate
across this change. In 297 the matching frame arrived 859 ms after the
guest restoration timestamp. The navigation dock changed while the
search field and app row already matched.

| Trial | Boot complete | Home | Input focus | Drawer | Longest retained UI swap |
|---|---:|---:|---:|---:|---:|
| 296 control | 20.251 s | 23.675 s | 24.712 s | 26.738 s | 3723 ms |
| 297 SystemUI shader change | 20.946 s | 25.098 s | 26.168 s | 28.090 s | 1188 ms |

Across 293, 294, 296 and 297 the mean of the two per-run maximum
retained swaps dropped from 4099 to 2172 ms with the shader change.
Mean input focus instead took 25.848 s versus 25.339 s on the control.
The first Settings match took 2841 ms versus 2403 ms on average.
The small sample and different host observers limit interpretation.
Keep the standard shader compiler.

The HWC3 build uses the existing ADBE and headless EDID patches.
For valid displays it returns an empty optional for decoration support
and zero layer picture profiles. A host test of the two patched methods
also confirmed that unknown display handles return bad-display errors.
Two builds produced the same 302672-byte ARM64 executable with four
16 KiB aligned load segments and the packaged service's dependency list.

Trial 298 used the candidate with the packaged SwiftShader driver.
The 2 vCPU, 2 GiB, 16 KiB page VM used a 1536 by 2048 virtual display.
After staging, Android signaled completion at 21.164 s, Home matched at
24.500 s, Launcher3 had focus at 25.548 s and the drawer matched at
27.767 s. The first Settings and Files screens took 2795 and 2383 ms.
All 22 actions, display sleep and wake, Camera2 zero-device handling,
silent PCM, video and three window formats passed. The strict allocator
audit found only capability queries for the two unsupported formats.
The six retained DRM error categories and observed SELinux denials
were zero. Both desktop and Pi ran 283 host checks in 21 suites.

The service's two targeted errors were absent in the live sample
and retained log. Identification data and per-frame metadata keys
still returned unsupported. The retained log contained 11 skipped-frame
messages, and the longest retained SystemUI swap was 4208 ms. The
last Home commit before the lights callback preceded it by about 2 ms.
The first matching commit observed after it followed by 926 ms.
Host time from wake input to verified Home was 1161 ms. This result
does not demonstrate a latency improvement. Keep the service opt-in
while repeating wake and frame tests. Native iPad boot, hardware
rendering, power management and input remain unverified.

### Launcher3 navigation buttons and a new gesture recording, 2026-12-31

The optional VM build changes the taskbar show delay from 250 ms to
zero. The AOSP delay protects fingerprint transitions. These tests
use an unlocked VM and do not exercise a fingerprint sensor. Two
builds produced matching APK, ODEX and VDEX files. Compared with the
press-feedback build, the DEX executable change was the delay constant.
The regular launcher and the physical boot files remain unchanged.

| Trial | Delay | Android complete | Home frame | Input focus | Drawer matched | Home with all buttons after brightness restore |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 299 | 250 ms | 21.065 s | 26.235 s | 27.292 s | 29.468 s | 807 ms |
| 300 | 0 ms | 20.561 s | 24.182 s | 25.228 s | 27.454 s | 599 ms |
| 301 | 0 ms | 21.833 s | 25.185 s | 26.231 s | 28.170 s | 377 ms |

Startup times begin at guest launch after staging. The last column
uses guest time and checks the first sampled Home frame with all three
navigation glyphs matching the pre-blank reference. For trial 300 the
looser Home check matched at 482 ms with 39 white Back pixels. The
full check required 40 Back, 51 Home and 55 Recents pixels. Replaying
the saved preview frames confirmed the 599 ms measurement. The control
is a single run. These measurements cannot establish a consistent
speedup or physical display latency.

Trial 299 passed the combined suite. Trial 300 passed 22 navigation
actions and silent playback but **failed** the volume audit. Its early
snapshot held no engine configuration. The old error also covered
invalid curves, so the exact reason remains open. The audit now reports
counts for distinct configurations and invalid curves before and after
stream setup, with the same pass criteria. The updated tests exercise
missing, conflicting and repeated evidence.

Trial 301 passed the combined suite. The separate early observer saw
HAL sequence 922, and the built-in audit retained it through playback.
All 15 volume groups and 11 streams passed. The post-exit scan did
not find that configuration again. This illustrates the limits of
retained logs without explaining trial 300. Both hosts passed the
updated 288 checks in 21 suites.

The real-time tour recorded nine gestures and 235 preview updates.
Four preview updates were skipped. The recording showed nine distinct
content samples scrolling down in Settings and ten scrolling back up.
No black preview frames were detected. The guided and clean 36.63 s
MP4s each decoded 1099 frames and the ten guided chapter times were
verified. The export holds the last captured image between updates.
It does not measure the physical panel refresh rate.

The retained logs included seven skipped-frame messages and one
SELinux denial for init writing to the tracefs error_report_end
directory. The longest retained SystemUI buffer swap took 4497 ms.
No policies were relaxed. These results cover the VM with SwiftShader.
Native boot, display, touch and physical audio remain unverified.

### BootReceiver event activation and SystemUI queue measurements, 2026-12-31

Trial 301 recorded an enforcing SELinux directory write denial at
error_report_end. AOSP init opens the enable file with O_CREAT. In
the pinned Orchard kernel, lookup_open can check the parent directory
before resolving an uncached eventfs entry. Trial 302 requested a
bounded lookup before the existing write. Trial 303 restored the
original script. Both started the same read-only kernel observer.
Two independent module builds matched. The edited private system copy
passed all five e2fsck passes. No SELinux rules or trace events changed.

| VM result | 302 with lookup | 303 control |
|---|---:|---:|
| Tracefs directory denial observed in early ring | No | Yes |
| Initially inactive, then five active samples | Yes | Yes |
| Android boot complete | 21.144 s | 21.296 s |
| SystemUI services ready | 22.759 s | 23.001 s |
| Home visible | 25.769 s | 24.861 s |
| Launcher3 input focus | 26.854 s | 25.933 s |
| App drawer open | 28.7626 s | 28.2144 s |
| Time remaining to 30 s | 1237.4 ms | 1785.6 ms |
| Home with complete navigation glyphs after brightness restore | 780 ms | 1025 ms |

The lookup logged 0 ms. The control reproduced the denial at 6.922 s
of guest uptime and the event still became active. The observer checks
the global tracepoint key and never subscribes. It cannot prove that
BootReceiver processed a real error. Keep the change optional. This pair
shows no startup speed benefit. Startup begins at VM launch after staging.

The combined runner now requires startup service and delivered focus
evidence for a verified sub-30 s result. A legacy gesture timing alone
cannot earn it. The host tests covered absent service checks and an
exact 30 s boundary. Both machines passed 291 checks in 21 suites.

Both full VM runs passed 22 navigation actions, wake, camera absence
handling, silent playback, volume policy, codec and EGL window checks.
The first 302 run used the initial log reader. Replaying its captured
markers with the stricter reader also passed. The final report checks
were rerun on both full logs. Neither run tested the physical iPad.

For the longest retained SystemUI swap in each of six trials, HWUI's
last native-window calls were much shorter than the swap interval.
The frame audit now reports these counters separately. Durations in ms
are from the same retained frame in each row.

| VM | Swap interval | Last dequeue | Last queue |
|---|---:|---:|---:|
| 298 | 4208.051 | 0.010 | 0.186 |
| 299 | 1514.205 | 0.008 | 0.182 |
| 300 | 3824.718 | 0.010 | 1.708 |
| 301 | 4496.700 | 0.010 | 2.969 |
| 302 | 3356.828 | 0.011 | 0.177 |
| 303 | 4449.763 | 0.012 | 0.237 |

Trial 300 still failed its volume audit. The queue and dequeue counters
are last-call measurements. They do not identify all work or stalls
inside ANGLE and SwiftShader. Profile synchronization and compiler work
overlapping the slow swaps before changing queue depth.

### SystemUI compiler and driver timings, 2026-12-31

Trial 304 used a diagnostic ARM64 SwiftShader build in the H4 VM.
The first read and the post-navigation audit matched. Replaying the
125 retained SystemUI driver records with three retained frame records
on the desktop gave the same result. The longest complete startup swap
ran from 20.775629 to 25.069622 seconds on the guest monotonic clock.
No malformed spans or incomplete startup frames were counted.

| Within the 4293.993 ms swap | Observed overlap |
|---|---:|
| Union of all measured calls | 4293.327 ms |
| Union of JIT and optimization calls | 4069.811 ms |
| Queue idle wait | 4292.895 ms |
| Setup routines | 1811.076 ms |
| Vertex routines | 1298.553 ms |
| Pixel routines | 1005.153 ms |

Intervals overlap. The idle call used only 22 microseconds of thread
CPU time. Five contained setup calls and five vertex calls used
421.901 ms of thread CPU combined. One setup call took 882.6 ms with
41.0 ms of thread CPU. This identifies compilation during the wait
but cannot apportion the rest between scheduling, synchronization and
other work. The diagnostic is excluded from the performance table.

Trial 305 tested a variant without timing probes that changes LLVM target
optimization only for SystemUI vertex and setup routines. The early
probe observed both markers from SystemUI. Other clients and pixel
shaders keep their previous settings. The reference runs used the same
classic launcher, packaged composer and standard swizzle settings.
Times start at guest launch after staging.

| Trial | Input focus | Drawer | Longest retained startup swap | First Settings | First Files |
|---|---:|---:|---:|---:|---:|
| 294 control | 25.965 s | 27.944 s | 4475 ms | 2362 ms | 2532 ms |
| 296 control | 24.712 s | 26.738 s | 3723 ms | 2443 ms | 2365 ms |
| 305 geometry | 25.920 s | 28.401 s | 2319 ms | 3235 ms | 2327 ms |


Both VMs passed the full guest checks, including the 22 timed actions,
display cycle, audio and HEVC tests. Trial 304 reached boot completion
at 21.250 s, Home at 25.769 s, focus at 26.836 s and the open drawer at
28.829 s. Trial 305 reached boot completion at 21.189 s and the checked
Home frame at 24.880 s. The final report code reproduced both results
byte for byte on the Pi and desktop.

Against trial 296, 23 of 29 saved previews from 304 and 22 of 29 from
305 matched exactly. The seven changed previews in 305 differed by
5 to 157 pixels per 384 by 512 image. The Home preview matched exactly
in 305. Both runs retained the three navigation glyphs on Home and
after Search. The fault logs had no retained AVC denials but included
12 and 10 skipped-frame messages respectively.

The shorter observed swap in 305 did not improve drawer time. First
Settings launch was slower than both controls. The average across
the 22 actions was 1566 ms, versus 1527 and 1523 ms in the controls.
Keep the variant optional. A single trial cannot establish a speedup.
A follow-up should compare thread scheduling and blocked time with
compiler time in the same startup window.

Each ARM64 variant had identical digests across two links using cached
unchanged objects. Both passed independent queue, fill, reverse blit,
odd-size and viewport tests. There were zero pixel mismatches in the
128 by 128 viewport with backing images up to 1536 by 2048. The separate
offscreen checks exercise the ordinary driver path. The Android VM
checked the SystemUI-specific branches. All 295 host tests in 21 suites
passed on both the Pi and desktop. Physical iPad timings remain unknown.

### SystemUI runnable wait and shorter graphics polling, 2026-12-31

Trial 306 ran the new SwiftShader compiler timer in the H4 guest. The
longest retained startup swap took 3249.923 ms. The time union of the
JIT and optimizer calls inside it was 3097.013 ms. The scheduler audit
matched 20 disjoint calls, each with a nice value of -4 at both ends.
Three snapshots at different times and a live audit on the same guest
agreed. Independent desktop replay reproduced the result.

| Matched compiler calls | Milliseconds |
|---|---:|
| Elapsed inside the calls | 2771.034 |
| Thread CPU | 539.131 |
| Runnable wait from scheduler counters | 2223.533 |
| Extra time bracketing the calls | 3.425 |

Runnable wait accounted for about 80% of those matched intervals. A
613.801 ms optimizer call spent 607.129 ms waiting for CPU time and
6.521 ms executing. Exclusions included one partial call, two missing
matches and five imprecise pairs. One damaged scheduler record was
retained. Do not attribute all swap time to runnable wait or infer
which competing process caused it. This diagnostic reached the boot
property at 20.794 s, Home at 24.565 s, input focus at 25.598 s and
the open drawer at 27.768 s. Exclude it from speed comparisons.

Trial 307 tested the swizzle build with a shorter Marl polling loop.
It used the packaged composer and the same two virtual CPUs and 2 GiB
guest RAM. Only the nominal polling interval changed in the driver.
The 22 actions included the initial drawer swipe. Drawer timestamps
include the test input schedule. Swipe time starts at injected input.

| Trial | Home | Input focus | Drawer | Swipe time | Longest startup swap | First Settings | First Files |
|---|---:|---:|---:|---:|---:|---:|---:|
| 294 control | 24.922 s | 25.965 s | 27.944 s | 731 ms | 4475 ms | 2362 ms | 2532 ms |
| 296 control | 23.675 s | 24.712 s | 26.738 s | 757 ms | 3723 ms | 2443 ms | 2365 ms |
| 307 short polling | 24.925 s | 25.974 s | 28.115 s | 881 ms | 3911 ms | 2708 ms | 2252 ms |

Median time to a first main-content change was 543 ms versus 637 and
613 ms in controls. Twelve actions showed an earlier first change than
both controls and five were later. The median target-screen match was
1570 ms versus 1527 and 1575 ms. Seven screens matched earlier and
seven matched later than both controls. Trial 307 opened Files sooner
on both attempts. The initial Settings and drawer matches were slower.
Keep the polling adjustment optional. A single run cannot establish
a speedup or show that worker polling caused the observed queue delay.

Both drivers reproduced byte for byte across separate links using
cached unchanged ARM64 objects. Each passed the independent queue test,
full RGBA conversion, odd reverse conversion and triangle draw. The
viewport test found zero mismatched pixels across all checked sizes up
to a 1536 by 2048 backing image. These are software rendering tests.

Android completed all 22 navigation actions, display cycle, Camera2
no-device handling, silent PCM, media and exit checks in both trials.
The first 307 wrapper exited with status 1 after the VM finished. It
looked for the codegen marker even though the guest logged shortspin.
The corrected wrapper passed on the Pi using a byte-identical replay
of the original guest log in place of launching KVM again. A regression
test checks both correct and incorrect markers for each driver mode.
The replay does not count as a second boot. The final host suites
passed 301 checks across 21 suites on each of the Pi and desktop.

Against trial 296, 24 of 29 saved previews in 306 and 26 of 29 in 307
matched exactly. The three differences in 307 affected 16, 16 and
157 pixels in the lower dock region. All three navigation glyphs were
present on Home and after Search. The two measured boots used KVM
with staged images. Native iPad startup and input remain unverified.

### Offline J72t tablet system and KVM tests, 2026-12-31

The Windows WSL and Raspberry Pi builds independently reproduced the
same tablet system and trial hashes. The tablet system contains the
One UI-inspired AOSP Launcher3, matched ODEX and VDEX, Settings, Files
and Clock. Six file contents changed among 3216 extracted paths.
Names, types and link targets matched. Vendor, kernel, device tree,
required arguments, recovery members and host-only warning matched
the original H4 package. Only the stage paths and system digest were
updated inside the initrd. Neither the live boot allowlist nor any
installed device was changed.

The exported nine-file ZIP matched the new tablet308 checker profile
and was rejected by the original profile. Both ext4 checks passed.
The offline audit found 118 signed APKs, 38 verified APEX payloads,
11854 ELF dependency references, 5848 aligned segments, 501 links
including 16 expected runtime or optional absences, and 41 indexed
vendor modules. All 11885 exports matched. The 3640 versioned imports
matched across the vendor modules and two early storage modules.

The dual-core recovery shell passed 17 timer and CPU cases. The ARM64
panel renderer passed 20 patterns. The USB and storage fixture checked
armed and unarmed paths, six injected failures and eight cleanup and
dispatch outcomes. Eight device-tree corruptions were rejected. Two
saved Apple Z2 builds matched the packaged module. Both passed 14336
synthetic two-contact frames plus eight releases under sanitizers.
None of these checks establishes live return or actual panel behavior.

| ARM64 KVM trial | Boot property | Home frame | Input focus | First open drawer |
|---|---:|---:|---:|---:|
| 308 with recording after navigation | 21.588 s | 26.850 s | 27.889 s | 29.9683 s |
| 309 without recording | 21.086 s | 25.337 s | 26.369 s | 28.7916 s |

The new VM mode rechecked the unchanged tablet system digest after
guest preparation. The emulation still adapted the vendor image and
boot environment, including virtual hardware, a fallback overlay and
reduced motion. The timer starts at guest launch after staging.
The minimum measured margin of 31.7 ms is small. Repeated testing
is needed before assuming reliable startup under 30 seconds.

The original 308 report rejected the normal SystemUI recheck message
as experimental. The corrected parser requires this specific message
and rejects experimental driver markers. The wrapper passed using the
unchanged guest log and capture after the original run. This replay
did not count as a separate boot. The 36.61 s navigation tour retained
247 updates with three skipped preview updates, ten distinct Settings
views scrolling down and nine back up. No sampled black frames were
observed. Both real-time H.264 exports decoded through all 1099 frames.

### J72t tablet virtual power, display and audio, 2026-12-31

The unchanged tablet308 system image ran in fresh ARM64 guests with
the pinned virtual supply and display module. The J72t profile used
two vCPUs, 2 GiB and 16 KiB pages, enforcing SELinux, reduced motion,
a virtual display and adapted vendor and boot files. All times are host
observations beginning at guest launch after staging. The deadline
includes the first matching open drawer frame.

| Trial | Boot complete | Home | Focus observed | Focus to swipe | Drawer | Full result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 310 | 21.027 s | 24.855 s | 25.891 s | 1239.7 ms | 28.2160 s | Passed |
| 311 | 21.007 s | 25.989 s | 27.040 s | 732.5 ms | 28.4318 s | Failed power evidence |
| 312 | 20.587 s | 24.743 s | 25.775 s | 742.3 ms | 27.3805 s | Passed |

Only the bound profile drops the fixed 500 ms wait after confirmed
focus and a Home sample, starting with 311. This advances the test
input. It establishes no reduction in Android boot time by itself.
The retained input timestamps and action durations still determine
the first drawer time. Earlier reports from 308, 309 and 310 matched
desktop replay after excluding the newly added time breakdown.

Trial 310 checked four synthetic supply states, brightness 789 to 402
to 1578 to 789, 2028 ms suspended and a fresh Home frame 1123.3 ms
after the wake command. The post-wake swipe and return worked. Trial
311 also showed new frames and both gestures but the Android framework
check could not confirm a unique sleep and wake pair. The cause is
unknown. The host still rejects that log.

Trial 312 added an early PowerManagerService snapshot after confirming
the post-restore frame and before the two post-wake gestures. The
late scan remains mandatory. The combined sequence must contain only
one power-button sleep and one matching wake in order. All conflicting
transitions remain failures. This guest also staged a standby-aware
audio APEX and silent ALSA driver in the VM without a Camera2 change.
Both snapshots showed the same sleep and wake events. The guest spent
2027 ms in suspend and Home was visible 1018 ms from the wake pulse.
The first swipe after wake opened the drawer in 713.3 ms and the return
took 1018.1 ms. All 22 startup and navigation actions passed. Median
time to first sampled change was 593.15 ms. The silent endpoint accepted
24000 stereo frames at 48000 Hz. SoundPool decoded Effect_Tick.ogg.
No retained errors appeared in the six DRM categories checked.

The Pi and desktop replay reports agreed byte for byte after adding
the early and late event counts. All 309 tests in 21 suites passed on
both hosts. GitHub validation ran against the test code in 905bf9f.
A single combined success cannot establish reliability. Physical touch,
charging, GPU, audio and native startup remain unverified.

### Measuring gesture feedback and a second source for sleep, 2026-12-31

The tablet VM now reports medians by gesture type. Timing starts at
input injection. The navigation strip has a separate sample from the
main content. A primary-plane commit alone can repeat the old image.
All 22 exact target checks and the 30 s first drawer limit still apply.

Trials 312 and 313 used the standard SurfaceFlinger settings. Trials
314 and 315 requested debug.sf.enable_gl_backpressure=false in the
private vendor copy. Init observed the property at 7.362 and 6.856 s
respectively while SurfaceFlinger was running. The packaged Android
system, software driver and 1536 by 2048 mode stayed the same.

| Trial | Boot property | Home | Input focus | First open drawer | Full test |
|---|---:|---:|---:|---:|---|
| 312 | 20.587 s | 24.743 s | 25.775 s | 27.3805 s | Passed |
| 313 | 20.549 s | 25.724 s | 26.773 s | 28.7267 s | Both snapshots missed sleep |
| 314 | 20.855 s | 24.886 s | 25.920 s | 27.5480 s | Guest log audit missing |
| 315 | 20.276 s | 24.144 s | 25.174 s | 26.5738 s | Passed |
| 316 | 20.829 s | 24.900 s | 25.943 s | 27.6664 s | Passed |
| 317 | 20.683 s | 25.057 s | 26.096 s | 27.8434 s | Passed with button masks |

In 313 both RAM scans retained the same wake. Neither showed the
matching power-button sleep. The kernel and the preview showed a
screen cycle. The cause of the missing framework record is unknown.
The observer still rejects the run.

Trial 314 added a system log check in Android. Both memory snapshots
retained the same two transitions. The guest was instructed to quit
after the last gesture and no independent audit was found. Starting
with 315 the observer waits for a matching Android audit before QMP
quit, then requires the same log sequence in the exit scan. The
additional wait occurs after the post-wake gestures. It does not
alter the startup measurement.

Both 315 and 316 retained the same system-server events in the early
and late scans. The filtered Android system log confirmed the same
power-button sleep and wake order. The 24,000-frame virtual speaker
test, Effect_Tick.ogg decode and post-wake gestures passed. Trial 316
restored the regular SurfaceFlinger setting. Timings are from guest
launch after staging. These are whole VM observations, with no
isolated measurement of time spent in a particular GPU queue.

| Median across each group in ms | 315 experiment | 316 standard |
|---|---:|---:|
| Home button area first change, 9 taps | 63.4 | 71.1 |
| Main content first change on Home, 9 taps | 701.6 | 574.7 |
| Matched Home, 9 taps | 1796.7 | 1616.3 |
| Matched drawer, 5 swipes | 703.7 | 797.3 |
| Matched app from drawer, 4 taps | 2219.0 | 2051.25 |
| Matched shortcut, 4 taps | 1525.7 | 1502.7 |

The overlap experiment reached the drawer sooner, but all three
other destination medians were worse in 315. Keep it optional.
Neither one comparison nor the rejected runs establish a consistent
speedup.

### Navigation buttons after the brightness callback

The saved initial and post-navigation Home frames from 310 through
315 all matched one white-pixel mask across three 15 by 15 regions.
Five of their six first post-wake frames differed. An independent
observer in 316 sampled every update through the first fully drawn
buttons. At 740.856 ms after the backlight callback it counted 13,
51 and 36 white pixels for Back, Home and Recents. The prior Home
check accepted this partial frame. At 858.682 ms the counts matched
the 40, 51 and 55 reference. The new wake check requires the complete
675-bit shape mask as well as the existing Home checks. A regression
test rejects fading and one-pixel shifts at equal white-pixel counts.

Trial 317 used the normal SurfaceFlinger setting. It rejected a
partially drawn Home after wake. The first accepted commit was
952.927 ms after brightness returned. The independent count sampler
reported 952.926 ms with no missed updates through that point. The
initial, post-wake and returned Home screenshots matched the same
button mask. Android confirmed the power-button transitions. The
host saw the fully drawn Home 1200.1 ms after the wake request.
Post-wake gestures reached the drawer in 795.1 ms and Home in
1023.6 ms. All 22 navigation actions, virtual audio, power and exit
checks passed. No errors were retained in the six DRM categories
checked. Median main content change across actions was 596.6 ms.
Settings and Files first opened in 2796.4 and 2425.4 ms.

Both hosts passed 315 tests in 21 suites. Desktop replay matched the
Pi reports for 315, 316 and 317 byte for byte. The offline archive
still matched all nine package digests, 118 APK and 38 APEX checks
and the 43-module kernel audit. Both Z2 module builds passed 14336
synthetic position frames and eight releases each. These results do
not establish physical iPad boot, actual touch latency, hardware GPU
acceleration, audible output, charging or reliable native recovery.

### Tablet Codec2 comparison with the packaged audio APEX, 2026-12-31

The Android 16 source in `frameworks/av/media/codec2/hal/common/HalSelection.cpp`
defaults to HIDL when the selection is unset. The packaged software
store uses AIDL. The earlier PCM trials changed both the selection and
the audio APEX. Trials 318 through 320 kept the original audio APEX
and omitted the VM sound card. A separate SoundPool test loaded
`/product/media/audio/ui/Effect_Tick.ogg` without playing the sample.

Two builds of the offline comparison image on the desktop and the
Pi's pre-adaptation vendor copy matched SHA256
`2e13bba179650c3f809623f92626dacf99a08cb11f9061a05b541cde79e2d1ae`.
The ext4 consistency check passed. Comparing the original and
updated trees covered 289 regular files, 197 symbolic links and
36 directories. Only /build.prop changed. It gained the single line
`media.c2.hal.selection=aidl` and retained mode 0600, root ownership
and the vendor_file SELinux label. Both audio APEX files hashed to
`e0dc43889c3b3b7057a5241dd7fb87213ae6f3de76c96c6dc883b189755b69f9`.

Trial 318 reached Home in 25.622 s. An independent kernel log check
saw successful decoding. The navigation observer missed the marker
and the automated report rejected this trial. The observer now checks
for both success and failure during navigation. Trial 319 used the
original property file. It reached Home in 26.441 s and failed the
tap check at 84.541 s. A sample of retained SoundPool records showed
22 load failure messages. Several records may describe the same
sound. Desktop replay rejected both incomplete and failed
results.

Trial 320 used the AIDL candidate. The host observed boot completion
at 21.201 s, Home at 25.046 s, input focus at 26.081 s and the app
drawer at 27.5932 s. Timing starts at guest launch and excludes image
preparation. The observer recorded the success marker at 83.200 s
during navigation. The probe runs after startup and the host
checks it periodically, so this time does not measure decode duration.
A separate log sample found the software Codec2 service and the
creation of the Android Vorbis decoder. It contained no SoundPool
load errors.

All 22 navigation actions passed in trial 320. Following the virtual
power-button wake, one partially drawn navigation frame was rejected.
Home matched at 1052.2 ms. Opening the drawer and returning took
832.4 ms and 1017.7 ms. The desktop reproduced the Pi's JSON report
byte for byte. Both hosts passed 318 tests in 21 suites. GitHub
independent validation passed on 0f7be75.

This is a separate offline candidate. The tablet archive and its
checker are unchanged. Physical boot, speaker output, touch response
and hardware acceleration on the J72t remain unverified for this build.

### Offline tablet321 and two fresh ARM64 KVM boots, 2026-12-31

The desktop and Pi independently built the Codec2 tablet package
from tablet308. The system, kernel, physical device tree, audio APEX
and recovery payload stayed unchanged. The new vendor digest is bound
in images.sha256 outside and inside the initrd. Four paths in preinit
now use j72t-android-stage-7158b701-2e13bba1. Both earlier and new
profiles rejected crossed manifests, boot scripts and image bindings.
The live checker still rejects both offline profiles.

The private tablet321 ZIP was 724205724 bytes, SHA256
`4549873f4228d6b6107366c35875a0339752fd3e361723b3f9fd94e786bdfe90`.
Both ZIPs passed the nine-file checks against their own compiled
inventories and were rejected by each other's profile. The package
audit checked 118 APKs, 38 APEX packages, 11854 ELF dependency
references, 5848 aligned segments and 3640 imports across 43 modules.
The guest link check classified 16 links as runtime or optional.
Both saved touch builds matched the vendor module and passed 14336
simulated positions and eight releases apiece.

The packaged audio audit compares seven XML files with AOSP and
checks the service binary, Codec2 selector, ALSA card, I2S clocks,
speaker, headphone and microphone routes and the MCA and CS42L81
device-tree links. The j72s-speaker and j72s-mic endpoint names
also appear in the paired J72t StreamPrimary implementation. Both
the source and staged policy passed the Android audio schema. Eight
CPU/GPU mutations and ten audio mutations were rejected on temporary
copies. These checks do not demonstrate audible output or recording.

| Guest | Boot complete | Home | Input focus | Drawer | Wake to Home |
| --- | ---: | ---: | ---: | ---: | ---: |
| 321 | 21.021 s | 25.904 s | 26.938 s | 28.8693 s | 1011.6 ms |
| 322 | 21.145 s | 25.315 s | 26.352 s | 28.0486 s | 1232.5 ms |

Both timed runs used the pinned initrd and verified the packaged
selector before applying virtual hardware adaptations. Neither run
patched the selector, installed the PCM fixture or replaced the audio
APEX. Both decoded Effect_Tick.ogg, completed 22 navigation actions,
passed the power and wake checks and retained no errors in the six
monitored DRM categories. Trial 322 rejected two incomplete navigation
button frames on wake. The desktop reproduced both reports byte for
byte. First Settings opens took 2550.6 and 2922.7 ms. Files took
2338.2 and 2353.8 ms.

Times start at VM launch and exclude preparation. Both machines passed
320 host tests in 21 suites. The two-vCPU guest
uses software rendering, VKMS and simulated touch. These trials
cannot establish native iPad boot time, physical GPU acceleration,
charging, touch response or automatic hardware recovery.

[Linux validation](https://github.com/7877887787787887/iOS-repo/actions/runs/52944175103)
and the [unsigned checker build](https://github.com/7877887787787887/iOS-repo/actions/runs/52944174987)
passed for b105146. The downloaded IPA matched the workflow checksum.
The checker verifies files in place and has no boot or installation function.

### Tablet321 VM audio checks, 2026-12-31

Trial 323 used the original packaged audio APEX and the virtual stereo
card. Android reported playback and decoded Effect_Tick.ogg, yet the
final scan found 411 retained ALSA warnings. A separate earlier sample
contained 155 reports of 4096 dropped frames each and two reports of a
position query without an open device. These samples overlap.

Trial 324 added a deadline to MonoPipe writes and protected position
queries in standby. Warnings disappeared from the retained sample.
Trials 325 and 326 added driver counters and failed the stronger check.
The raw printk buffer retained part of the log suffix after each record.
After accounting for this layout, a live sample from 326 showed six
separate 4096-frame playback intervals overlapping one 506 ms request.
The writer slept about 98 ms after a full 85 ms period. Trial 327
removed the full-write delay, but the app reported a 500 ms sample
finished after only 179 ms. This failed the timing check. Trial 328
caps full-write pacing at 80 ms for 4096 frames at 48 kHz and retries
an incomplete write at 1 ms intervals until the deadline. One live
sample advanced 24576 frames in 512 ms, but the session retained 16
ALSA output errors and failed validation.

Trial 329 sets the tinyalsa period size multiplier to two in the
disposable guest. The tablet321 files and the audio test binaries
used by 328 remain identical.

The VM-only library and signed APEX each reproduced byte for byte on
two builds. The module and DEX also reproduced. Nine compiled MonoPipe
tests included a stalled reader and a partial write. The private
tablet321 archive retained its original digest. The experimental files
are separate and the installed iPad software was untouched.

In trial 329 the ARM64 KVM guest reported boot complete at 20.555 s. The first
confirmed Home frame arrived at 24.640 s and input focus at 25.683 s.
The drawer matched at 27.0961 s. These times start at VM launch and
exclude preparation. First Settings and Files targets took 2982.7 and
2275.1 ms. The second Settings target took 1452.5 ms.

The AudioTrack probe reported 24000 frames after 429 ms. One matching
virtual driver stream queued and advanced 24576 frames between 57540
and 58052 ms of guest elapsed time. This measures 512 ms of mixed
output. The in-guest sleep audit found both power
events but the independent log reader recovered only the off event.
The run failed this second check before final audio validation.

The counters cannot isolate an individual app or verify
audibility. Other virtual streams still show short start and stop
intervals. The test does not establish gapless playback across apps.

The private VM fixture archive has SHA256
`e3b9f5c216128bbb2012fb4a70b49a1b6e8819c3f9e6bb0e23ef500b325dc9dd`.
It contains only the signed test APEX, counter module, probe and
instructions. Use the trial 329 scripts with it. Keep it separate from
the base package and all physical boot paths.

Trial 330 repeated the configuration unchanged. Boot completed at
20.711 s, Home appeared at 24.791 s, focus at 25.824 s and the drawer
matched at 27.5815 s. The virtual card again advanced 24576 frames in
512 ms. Android reported the 24000-frame sample complete in 404 ms.
Both desktop and Pi passed 321 host tests across 21 suites.

Trial 330 passed all 22 navigation actions. Both power snapshots
and the Android sleep audit recorded off and on. Home matched
1010.4 ms after wake. The final scan retained zero ALSA warnings
and zero errors in the six monitored DRM categories. The desktop
reproduced the Pi report byte for byte. These measurements cover a
two-vCPU ARM64 VM with VKMS, software graphics, simulated touch and
a silent audio sink. Physical iPad behavior remains unverified.

### Repeated AudioTrack playback in the tablet321 VM, 2026-12-31

Trial 331 used three independent AudioTrack instances with silence.
Trial 332 used three stereo markers per track. Both used the original
tablet321 archive with a disposable audio APEX and the tinyalsa period
size multiplier from trial 329. These are VM launch times, excluding
host preparation. The guests used two ARM64 virtual CPUs, 2 GiB RAM,
VKMS, software rendering and simulated touch.

| Trial | Boot complete | Confirmed Home | Input focus | Drawer |
| --- | ---: | ---: | ---: | ---: |
| 331 | 20.516 s | 24.697 s | 25.735 s | 27.4981 s |
| 332 | 20.461 s | 24.219 s | 25.272 s | 27.0922 s |
| 333 | 20.673 s | 24.293 s | 25.325 s | 27.6143 s |

| Requested frames | Trial 331 app time | Trial 332 app time | Trial 332 marker end positions | Spacing |
| ---: | ---: | ---: | --- | ---: |
| 24000 | 429 ms | 430 ms | 3032, 12032, 21032 | 9000 frames |
| 48000 | 977 ms | 955 ms | 26512, 44512, 62512 | 18000 frames |
| 96000 | 1937 ms | 1934 ms | 20224, 56224, 92224 | 36000 frames |

The app times measure playback head progress. The driver detected all
nine marker pairs in the expected order in three different streams.
The playback counters advanced to 24576, 86016 and 143360 mixed frames,
past the final marker in each stream. These counts include other mixed
output. Brief starts and stops outside the marked intervals remain
under investigation. No physical iPad audio or GPU behavior was tested.

The desktop compiled the actual Java generator and the driver's sample
reader and checked them together with ring wraps, lower gain, repeated
callbacks and invalid input. Silent, missing and swapped channels
produced no valid sequences. Both module and probe pairs reproduced
byte for byte. Private VM-only ZIP digests follow.

- Trial 331 used `026a484694f5dcfd7c83ec52f0842e5514fa21bdca0bf31b19d5778e220c51b2`.
- Trial 332 used `2b1ec4e824bd38f4ff4cbf9cb060b71c9cec7bbf6bb1c7739e5aee4a3dbf1505`.

Trial 331 passed all 22 actions and the sleep and wake checks. Trial
332 failed after the stereo observations above. Android's own sleep
audit found both power transitions, but the independent host log
reader found only the off event. It stopped before the final playback
audit. The new host reader can reconstruct transition payloads across
noncontiguous 16 KiB pages when the tag and header are complete and
exactly one tail matches a following system server record. Synthetic
tests cover both directions, unexpected wake reasons, conflicting
candidates, other processes and stale headers. The missing event in
332 cannot be attributed conclusively to a page split.

Trial 333 repeated the marked test. The three AudioTrack elapsed times
were 405, 905 and 1908 ms. The three sets of end positions were
3032/12032/21032, 10128/28128/46128 and 24320/60320/96320.
The first Settings and Files targets matched in 2429.4 and 2483.5 ms.
Their second matches took 1441.4 and 1688.0 ms.

Trial 333 passed 22 navigation actions, the stereo marker checks and
the display cycle. Early and late reads and the Android audit saw both
power events. Home matched 1010.7 ms after wake. No ALSA warnings or
errors in the six monitored DRM categories were retained. The desktop
reproduced both passing reports byte for byte. The final host suites
passed 324 tests on each machine. A redundant UID and PID filter on
the host power reader was added after launching 333 and covered by
the host tests. The live transition checker already filtered these IDs.
The VM results do not verify a native iPad boot.

### Streaming stereo on the tablet321 virtual card, 2026-12-31

A fourth AudioTrack submitted 1536000 stereo frames at 48 kHz during
navigation. Android's playback head can advance despite a break in
the underlying virtual playback. The new check tracks 128 numbered
markers, Android underrun counts, the driver clock and the amount of
audio queued. It requires one playback interval for the whole stream.

| Trial | Mixer burst in frames | tinyalsa multiplier | Observation |
| --- | ---: | ---: | --- |
| 334 | 4096 | 2 | Playback split. Only 123 markers across two intervals despite the final Android frame count. |
| 335 | 4096 | 4 | All 128 markers in one run in 31.883 s. The first short track overlapped the driver for 322 ms of the required 350 ms. |
| 336 | 1024 | 6 | Multiple breaks. Android stopped at 1512448 frames in 35.160 s. |
| 337 | 2048 | 6 | Multiple breaks in 33.855 s despite a complete Android frame count and zero reported underruns. |

The smaller bursts used private changes to the standard nominal
latency. Neither was retained. The next test kept the original bounded
APEX and the four-burst buffer from trial 335. Its playback pointer
reports complete virtual DMA periods. Previously a late timer could
advance the pointer into an unfinished period beyond the last queued
frame. This change leaves capture and the other test modes alone.

The desktop rebuilt the module and DEX twice with identical hashes.
The host test compiled the actual pointer and sample inspection code
and exercised period boundaries, delayed callbacks, wrap, capture and
missing, duplicated and shifted markers. The reports for 330, 331 and
333 reproduced byte for byte.

Trial 338 reached Android boot complete at 20.504 s, the first
launcher frame at 24.867 s and input focus at 25.910 s. The drawer
matched at 27.638 s. The log recorded 22 navigation actions. The
display cycle passed with both power events and Home 405.6 ms after
wake. All six retained DRM error counts were zero.

The independent stream check passed on the saved samples for 335 and
338 and rejected 336 and 337. Trial 338 recorded all 128 markers from
30608 through 1554608 with zero spacing or sequence errors. Android
reported 1536000 frames in 31.934 s with zero underruns both while
feeding and after draining. The single driver interval included other
mixed frames and advanced all 1593344 queued frames.

Trial 338 still failed the combined check. The first playback head
reached 24000 frames in 405 ms. The driver started 84 ms after the
request, leaving 321 ms of overlap. The third head reached 96000 frames
in 1896 ms, below the 1900 ms minimum. All nine short markers reached
the virtual card. Keep these timing failures open. The earlier 333
result covers only the three shorter tracks.

The final host suites passed 325 tests on the Pi and desktop, including
a clearer error for multiple playback intervals added after the trial.
The original tablet321 ZIP retained its SHA256. This VM has no physical
audio output. None of these runs establishes native J72t performance.

### Android presentation timing and SystemUI boot observation, 2026-12-31

The static AudioTrack head used in trial 338 measured mixer consumption.
Trial 339 also sampled AudioTrack.getTimestamp until Android reported
the final frame. These are observations of the silent guest route.
A presentation timestamp can describe committed output. It cannot
establish when a physical speaker would produce sound.

| Short track | Head reached end | Presented frames at that point | Final timestamp observed |
| --- | ---: | ---: | ---: |
| 24000 frames | 405 ms | 12288 | 631 ms |
| 48000 frames | 981 ms | 36864 | 1257 ms |
| 96000 frames | 1859 ms | 81920 | 2186 ms |

Trial 339 passed its initial combined test, including 22 actions,
sleep, wake and all 128 numbered markers. The input focus and drawer
observations were at 25.732 and 28.095 s. The separate timestamp samples
passed the new checks on replay. That run predated the final streaming
timestamp and the new report format.

Trial 340 failed. All three short clips reached their final timestamp.
The long track split into two intervals with 8 and 119 markers.
Android reported zero underruns. After the test the driver also
reported a discontinuity in the application pointer on another
interval. The record had zero marker IDs and four hits, the sentinel
for a rewind or a jump beyond the ring. Keep both failures visible.

Trial 341 reached boot complete in 20.694 s. The observer could not
read the SystemUI service total and aborted before navigation. The
entry crossed two nonadjacent 16 KiB pages inside the log tag.
The revised reader recovered the 924 ms total from the live guest
before the host timeout and from the saved fragments on the desktop.
Tests cover six split positions, stale or conflicting results and
wrong processes. The failed trial remains excluded from startup results.

Without navigation load, trial 341 used a six-burst buffer. Its first
short clip took 708 ms to present. The long playback head reached the
end at 31.649 s, earlier than the 31.8 s lower limit. The presentation
timestamp reached the end at 32.256 s. This trial cannot count as a pass.
Trial 342 went back to a four-burst buffer, split into eight 2048-frame
periods for more frequent virtual DMA completion reports. It retains
the 4096-frame mixer burst and the independent head and drain limits.

Trial 342 reached Android boot complete at 20.974 s. The launcher
frame appeared at 24.595 s, input focus at 25.635 s and the drawer at
27.3837 s. Settings matched at 2286.7 ms on first launch and 1466.9 ms
on the second. Files took 2477.2 and 1741.0 ms.

| Track | Playback head elapsed | Presentation elapsed | Frames presented when the head reached the end |
| --- | ---: | ---: | ---: |
| 24000 frames | 406 ms | 632 ms | 14336 |
| 48000 frames | 956 ms | 1182 ms | 38912 |
| 96000 frames | 1935 ms | 2211 ms | 86016 |
| 1536000 frames | 31959 ms | 32196 ms | 1523712 |

The driver found the nine short markers and all 128 numbered stream
markers. The stream stayed in one interval and the marker positions
ran from 26512 to 1550512. Android reported zero underruns during
feeding and one after drain. The check allows one after the finite
buffer runs out. A single pass cannot establish long-term reliability.

All 22 navigation targets matched. Both power transitions appeared in
the early, late and Android system checks. Home returned 1011.3 ms
after wake. No ALSA warnings or errors in the six DRM categories were
retained. The final report checker on both machines reproduced the
original JSON byte for byte. Both hosts passed 327 tests in 21 suites.
The new DEX and PCM module also reproduced in separate desktop builds.

The offline tablet321 archive retained its original digest. A new
desktop audit matched all nine iPad checker files, 118 APKs, 38 APEX
payloads and 3640 imports across 43 early and vendor modules. Two saved
touch module builds each passed 14336 simulated positions and eight
releases. These checks cover the archive and test harness. The PCM
card, adapted audio service, VKMS display and power events are virtual.
No physical J72t was accessed.

### Repeat of the VM presentation and navigation trial, 2026-12-31

Trial 343 repeated the two-vCPU, 2 GiB ARM64 KVM test on the same
tablet321 system image with the paired VM audio and display fixtures.
Both times start at VM launch after staging. The physical iPad was
unavailable. The desktop reproduced both reports byte for byte.

| VM milestone | Trial 342 | Trial 343 |
| --- | ---: | ---: |
| Android boot complete | 20.974 s | 20.509 s |
| First matching Home frame | 24.595 s | 24.292 s |
| Confirmed input focus | 25.635 s | 25.343 s |
| First matching drawer | 27.3837 s | 27.0904 s |
| First Settings launch | 2286.7 ms | 2970.3 ms |
| Second Settings launch | 1466.9 ms | 1551.6 ms |
| First Files launch | 2477.2 ms | 2432.1 ms |
| Second Files launch | 1741.0 ms | 1923.1 ms |
| First complete Home frame after brightness restore | 796.075 ms | 763.747 ms |

Both guests passed all 22 navigation targets. A separate frame sampler
in trial 343 observed seven updates after brightness restoration before
all three navigation buttons appeared with Home. Their white pixel
counts matched the pre-sleep reference and no preview updates were
skipped during the sample. Both early and late power observations
and the Android system log agreed on sleep and wake.

In trial 343 the short tracks reached their presentation timestamps in
631, 1156 and 2260 ms. The long track reached the end of mixer
consumption after 31.896 s and final presentation after 32.164 s.
The virtual driver saw 128 markers in one interval with no sequence
or spacing errors. There were no underruns during feeding and one
at the end of the finite stream. There were no retained ALSA warnings
or errors in the six monitored DRM categories. No physical output was
measured.

### VM log search, playback timing and tablet navigation, 2026-12-31

The optional native reader searches the same read-only guest mapping as
the Python reader. It reports candidate offsets to the existing decoders.
On one Pi CPU, both readers found all 102 inserted matches per key in a
96 MiB synthetic mapping of alternating random and zero-filled blocks.
Median times over six passes per reader were 95.14 and 32.91 ms for the
focus key, and 64.03 and 32.99 ms for the native fault key, respectively.
These numbers measure host searches. They exclude Android rendering.

Trial 344 used the standard reader because the launcher clears inherited
VM options. It reached the app drawer after 26.3813 s but failed the old
audio overlap test. The playback head advanced 302 ms before final
presentation. The original overlap was 31739 ms. The timestamped
driver overlap was 32041 ms. The updated continuity check accepts the
saved interval and still rejects a missing tail or a short driver run.
The original combined run remains failed.

Trial 345 explicitly required the native reader. The launcher frame
appeared at 24.866 s, focus at 25.235 s and the drawer at 26.3605 s.
Final presentation took 32092 ms. The head reached the end at 31767 ms,
33 ms before the independent lower bound. The revised checker reports
that failure separately. Neither audio trial qualifies as a full pass.

Trial 346 stopped before launch. Recording requires the tablet308
manifest while the streaming audio trial uses tablet321. The two
packages pin the same system image, with different vendor and initrd
digests. The manifest checks stayed enabled.

Trial 347 used tablet308 and the native reader. Android reported boot
complete at 21.581 s. The host saw Home at 25.742 s, input focus at
26.119 s and the drawer at 27.3636 s. The time from the Home frame to
the first swipe was 769.4 ms. For comparison, that interval in 342 and
343 was 1786.2 and 1794.8 ms. The profiles differ in audio and power
fixtures, so these times cannot isolate the effect of the reader.

All 22 navigation targets passed. Settings took 2442.6 and 1320.4 ms.
Files took 2281.5 and 1798.2 ms. A subsequent 36.62 s recording shows
the apps reopening. It captured 248 preview updates and skipped nine.
The audit found 12 distinct content samples in each scroll direction,
the expected destination screens and zero black frames in the capture.
The desktop reproduced the report byte for byte. The Pi and desktop
each passed 333 host tests in 22 suites with each reader. This was a
virtual display and input test. The physical iPad was untouched.

### Measuring the virtual PCM buffer during Android navigation, 2026-12-31

The new DMA trial requests six 2048-frame periods at 48 kHz. This
reduces the configured capacity from 341.3 to 256 ms while retaining
the 4096-frame mixer burst. The driver reports the negotiated ring
size, period, threshold and initial write position for the numbered
stream. The observer compares its process and start time with the
corresponding playback interval. These tests use a silent VM card.

Trial 348 reached the drawer at 25.7705 s. Android's system log audit
reported both sleep and wake and the restored Home frame took 716.4 ms.
The independent host reader saw wake only, so the trial failed before
audio verification. The reader now checks for power service tags split
across nonadjacent 16 KiB pages as well as split message bodies. Tests
cover every split inside the tag, wrong processes, damaged text and
ambiguous continuations. The specific cause in 348 remains unknown.

Trial 349 observed a 12288-frame buffer, 2048-frame period, 6144-frame
threshold and 8192 frames at start. Its long stream passed in isolation.
However the driver signaled a rewind or a jump larger than the ring in
a different playback interval starting at 78431 ms. The combined test
failed. Trial 350 observed the same buffer geometry and both power events,
but detected 127 of 128 stream markers and seven sequence or spacing
errors despite Android reporting every frame. It also failed.

A simulated 12288-frame ring reproduced those counts after one stereo
frame was zeroed in marker 121. This demonstrates a possible failure
mode without determining what happened in 350. The unmodified sequence
passed with a smaller secondary signal mixed in. The DMA driver now
declares SNDRV_PCM_INFO_NO_REWINDS for playback so ALSA checks forward
progress before the sample inspector runs. The marker, presentation
and underrun requirements are unchanged.

Trial 351 started a new 2 GiB, two-vCPU ARM64 guest using the
forward-only driver and the unchanged tablet321 system. Android
reported boot complete after 20.803 s. Home appeared at 24.422 s,
input focus at 24.768 s and the drawer at 26.4852 s. The timer begins
at VM launch after staging. All 22 navigation targets passed. Settings
took 2462.4 and 1381.4 ms, Files 2450.8 and 1527.9 ms. The full Home
frame appeared 992.694 ms after brightness returned. Both host scans
and the Android audit observed sleep and wake.

All nine short stereo markers and all 128 stream markers passed. The
playback head took 31.931 s and final presentation took 32.143 s.
The 1536000-frame stream recorded no feeding underruns and one at
the end of the finite track. No ALSA warnings or monitored DRM errors
were retained. The host rebuilt the module twice with identical bytes.
A separate host check compiled the paired kernel's application pointer
function with a test callback. It rejected a rewind and an oversized
advance, accepted normal wrap and rolled back a rejected update.

Trial 352 used the same module and six periods. The drawer opened at
25.8708 s. Sleep and wake passed but the long stream split across two
intervals. The first ended at 81863 ms and the second started at
81907 ms. The driver saw only 4 plus 123 markers. The combined run
failed even though Android reported all 1536000 frames and zero
feeding underruns. Only one of the two six-period trials with this
module passed all checks.

Trial 353 used an experimental configuration with the same forward-only
driver, four bursts and 16 periods. The driver measured 16384 frames
with a 1024-frame period and 8192 frames queued at start. Boot complete
was 20.403 s, Home 23.909 s, input focus 24.276 s and drawer 25.9077 s.
All 22 navigation actions and sleep checks passed. The full Home frame
returned 257.191 ms after brightness restoration. The 128 markers were
continuous. Playback head and presentation elapsed times were 31.832 s
and 32.144 s respectively. The final report tool reproduced this
experimental report byte for byte.

Trial 354 used the new --dma-fine-pcm option with the same driver.
Boot complete was 20.808 s, Home 24.537 s, input focus 24.905 s and
the first drawer 26.3506 s. Sleep and wake passed. The driver recorded
128 markers in one interval with no sequence errors. The playback
head reached the end at 31.781 s, 19 ms below the existing minimum.
The timestamp reached the final frame after 32.093 s. The combined
run failed. Both DMA configurations remain experimental.

The Pi and desktop passed all 334 tests in 22 suites with each reader.
The desktop reproduced the successful reports from 351 and 353 and
rejected 19 deliberately corrupted variants of each. The module and
probe were packaged separately from the tablet files.

The desktop rechecked the original offline package against all nine
checker digests, 118 APKs and 38 APEX payloads. It matched 11885 kernel
exports and checked 3640 module imports across 43 early and vendor
modules. Both saved touch builds passed 14336 simulated positions and
eight releases apiece. The link audit resolved 485 of 501 guest links.
The other 16 matched the expected ten optional ODM paths, four runtime
mounts, the product ADB keys path and the hwservicemanager compatibility
link. The vendor interface check found no HIDL requirement. The tests
cover simulated touch and power, virtual sound, software rendering and
offline package integrity. These tests did not access a physical iPad.

### Clocked virtual audio writes and widescreen navigation, 2026-12-31

Trial 355 applied a sample clock after 65536 startup frames. Home
appeared at 24.234 s and the launcher gained focus at 24.610 s. The
playback head elapsed time was 32.017 s. Although Android reported
1536000 presented frames, the driver observed 123 markers followed
by five markers in a new interval. The second interval reported five
errors. The trial failed the continuity check.

The new --clock-pcm experiment increases the initial reserve to
128 ms across 98304 frames. It keeps the same 16384-frame DMA buffer,
8192-frame start threshold and 1024-frame periods. A deterministic test
of the patched AOSP write loop exercised 375 bursts, scheduling delays,
partial grants, interrupted sleeps and a transfer that crosses the
priming boundary. Both the original and clocked writers passed the
nine existing cases. Two builds of the new ARM64 library matched.
The rebuilt original signed APEX retained its original digest.

Trial 356 used the new option. Boot completed at 20.381 s. Home
appeared at 24.489 s, input focus at 24.854 s and the drawer at
26.1335 s. The log recorded all 22 navigation targets, both power
transitions and the Android sleep audit. A Home frame returned
750.937 ms after brightness restoration. The audio head took 32.158 s
and the final presentation took 32.420 s. Despite no feeding underruns
or retained ALSA warnings, the driver recorded three intervals with
69, 1 and 58 markers. The continuity check failed. Neither timing
experiment establishes reliable playback. Keep this option off by
default. Both trials used silent virtual devices only.

The Pi and desktop passed 335 tests in 22 suites with each log reader.
Reports for trials 342, 343, 347, 351 and 353 replayed byte for byte.
The 1920 by 1080 widescreen export reused the 248 preview updates
from trial 347. All 1099 encoded frames decoded without errors. The
ten chapter cues start at the original input captions. The desktop
copy matched the Pi SHA-256 digest. The display area is an enlarged
384 by 512 capture, so this cannot measure physical display performance.

### Measuring virtual audio refills while opening apps, 2026-12-31

The timing module records the previous application position before
each nonempty refill. It compares that position with elapsed samples
at 48 kHz. It keeps counts and timing only. A host replay exercised
the driver with an empty commit, two valid updates, a late write and
a stopped stream. The synthetic data included a 108 ms gap and a
48-frame deficit. The stereo tests also replayed the actual Java
markers through 12288, 16384 and 20480-frame rings. Repeated builds
produced identical ARM64 modules and the original probe DEX.

Trial 357 used the clocked writer from 356 with the timing module.
Boot completed at 20.717 s, Home appeared at 24.875 s and input focus
at 25.230 s. The 22 navigation targets were recorded. The long track
split into four intervals with 21, 50, 52 and 5 markers. The second
interval reached a minimum lead of 248 frames, about 5.17 ms, at the
end of a 165.313 ms gap. Android reported zero feeding underruns and
all 1536000 frames. The driver continuity check failed.

Trial 358 preserved the clock through scheduling gaps of up to three
bursts and allowed one burst of credit when a primed pipe resumed
after a longer pause. The deterministic tests included a 125 ms
delay and a complete 375-burst stream after idle. Boot completed at
21.262 s with Home at 24.817 s and input focus at 25.184 s. All 22
navigation targets were recorded. The first marked interval ended
185.318 ms after its last refill. The two intervals recorded 68 and
60 markers. The stream log also contained an unexpected UID despite
a matching probe PID. Its cause is unresolved. The verifier rejected
the record. No timing or identity check was relaxed.

Trial 359 increased the virtual ring from 16 to 20 periods without
changing the 1024-frame period. The measured start threshold rose
from 8192 to 10240 frames. The driver saw 12288 frames at start and
128 markers with zero errors in one interval. Boot completed at
20.576 s and Home appeared at 23.936 s. All four DWI writes were
present but only three DisplayManager readings passed the Android
log filter. The trial stopped before full presentation checks.
The reason for the missing record remains unknown.

The VM now logs a second copy of each brightness readback as it does
for BatteryService. The observer requires one complete sequence and
at least three matching copies in order. A simulated pair missing
different readings was rejected. A complete sequence with one
missing copy passed only after the four independent kernel writes
matched. Neither the HAL brightness scale nor the test deadlines
changed.

Trial 360 passed with the same 20 periods and the paired brightness
logs. Android booted at 20.130 s. Home appeared at 23.684 s, focus
at 24.058 s and the first drawer at 25.844 s. All 22 navigation
targets passed. Settings took 2392.3 and 1708.7 ms. Files took
2512.0 and 1592.8 ms. Both log tags retained four samples and the
kernel recorded brightness levels 789, 402, 1578, 789. Sleep and
wake passed with Home restored 958.358 ms after the backlight.

The driver started 164 ms after the long playback request compared
with 84 ms in 358. The sample clock measured at least 2127 frames
(44.31 ms) of lead at refills. The longest refill gap was 277.663 ms.
All nine short markers and all 128 long markers passed in order.
The long playback head took 31.876 s, and final presentation took
32.219 s. There were zero underruns while feeding and one at the end
of the finite track. The desktop reproduced the JSON report byte for
byte and rejected 29 altered variants of the playback evidence.

Trial 361 repeated the same configuration. Boot completion was
20.752 s, Home 24.263 s, input focus 24.620 s and drawer 26.1148 s.
All 22 targets, four brightness measurements in each log and sleep
and wake were recorded. The 48000-frame track started in the driver
at 64423 ms. Android reported final presentation at 65416 ms with
zero age. Its last marker implied 48000 frames at the tail. Only
993 ms had elapsed against a required 1000 ms. This failed the
existing check even with its 2 ms tolerance. The new regression case
uses these observations. The error now distinguishes early timestamps
from other presentation failures.

A separate replay of the saved long-stream data checked continuity,
DMA geometry and refill timing. It confirmed all 128 markers, a
31.883 s head interval, 32.225 s to presentation and 7751 frames
of minimum lead at refills. This partial replay lacks the original
tap ordering evidence. The combined run remains failed. The larger
buffer is experimental. One of the two runs with paired brightness
logs passed every combined check.

The Pi and desktop passed 337 host tests in 22 suites with each log
reader. Reports 342, 343, 347, 351, 353 and 360 replayed unchanged.
The offline tablet321 audit rechecked the exact system and vendor
images, kernel, initrd, 118 APK signatures and 38 APEX payloads.
The 16 absent guest link targets matched the allowlist. Across 43
early and vendor modules the audit checked 3640 imported symbols.
The two-contact replay covered 14336 positions and eight releases.
The charging and service suites each passed eight host tests. The
temporary ext4 image tests and the AOSP and staged audio policy
checks also passed. All measurements above are from a disposable
2 GiB, two-vCPU ARM64 guest or offline checks. No iPad boot, physical
audio, native GPU or charging result follows from them.

### VM playback counters and navigation recording, December 31

The AIDL worker resets the proxy frame counter on a position query.
The output thread also incremented it on writes. The experimental
--submitted-pcm library separates the count of actual writes from
the count reported by the framework. This removes a shared write
path. It does not establish what caused the early result in 361.
The library built twice with identical bytes. Exported symbols,
dynamic library dependencies and 16 KiB segment alignment passed.
The original resume APEX also rebuilt with its previous digest.

Trial 362 used tablet321 with this option and --record. From guest
launch, boot completion took 20.555 s, Home 24.500 s, launcher input
focus 24.872 s and the drawer 26.4021 s. All 22 navigation targets
matched. Home returned 977.541 ms after backlight restore. A separate
36.62 s tour then recorded nine gestures with 252 preview updates
and two missed updates. The audit found 14 distinct Settings samples
down, ten up and zero black frames. The three silent MP4 exports
decoded through all 1099 frames each. These are held preview frames
on a 30 fps timeline. They do not measure the physical panel.

Trial 362 failed the combined check. The one-second track took
1630 ms against the unchanged 900 to 1500 ms range. The driver
was already running when the probe requested playback. The head
reached the end at 1031 ms with 25600 frames presented. Both
the probe and its deadline preceded the recording. Separate replay
of the stream counters verified 128 ordered blocks, 32.219 s until
presentation and 407 refills. That replay lacks tap ordering and
does not count as a full pass.

Trial 363 repeated the same setup without capture. Boot completion
took 20.402 s, Home 24.665 s, focus 25.036 s and drawer 26.4521 s.
Display wake passed. The one-second presentation again failed, at
1589 ms. The driver had been active for 2819 ms before the request.
At the end of mixer consumption, 27648 of 48000 frames had been
presented. The long stream again passed partial replay with 128
markers and zero underruns while feeding. The capture is unnecessary
to reproduce the short-track delay. Keep this mode experimental.

The updated checker reports the failed measurement and its limits.
Both host readers passed 337 tests in 22 suites on the desktop and
on the Pi. The C mock checked partial writes, errors, serialization
and reopening. The desktop also passed the mock with undefined
behavior sanitization. These tests cover a silent virtual device.
Neither trial verified sound or startup on the physical iPad.

### Steady PCM pacing and playback during an existing route, December 31

The optional steady configuration keeps the 20480 frame ALSA buffer,
1024 frame periods and 12288 frames queued at start. The writer
builds 1024 frames of lead across eight bursts instead of 6144
across 24. It no longer issues a free burst on resume. The output
library from 362 still counts actual writes. The original tablet
images, 30 s startup target and audio timing limits are unchanged.

| ARM64 guest | Boot complete | Home | Focus | Drawer | One-second clip |
| --- | ---: | ---: | ---: | ---: | ---: |
| 364 | 20.704 s | 24.242 s | 24.606 s | 25.8679 s | 1290 ms |
| 365 | 20.381 s | 24.755 s | 25.118 s | 26.5049 s | 1381 ms |
| 366 | 20.834 s | 24.202 s | 24.563 s | 26.1268 s | 1399 ms |
| 367 | 20.224 s | 24.484 s | 24.836 s | 26.1850 s | 1382 ms |

Trials 364 and 365 passed all 22 actions, the wake cycle, all three
short playbacks and all 128 stream markers. Android reported 1536000
frames presented on each long stream, zero underruns while feeding
and a final counter of one after feeding. In 364 the driver started
168 ms after the middle request. In 365 the virtual card was already
running for 2648 ms. The first stereo marker places the start of the
new clip about 339 ms after the request. The final timestamp followed
its estimated end by 42 ms. The same diagnostic reports the 7 ms early
timestamp in 361 and rejects this record.

Trial 366 used a second silent track to keep the route active
through the one-second clip. It ran on the same driver interval,
starting 3090 ms after that interval began. The host retained two
of the required three presentation records. The 24000 frame record
was missing. This trial failed even though the 48000 frame probe
was within limits. The reason for the missing record is unknown.
The revised active probe writes two copies. At least one must be
complete, with all retained copies agreeing on sender, content and
event order.

The paired probe in trial 367 passed with both sets complete. The
driver interval started 2608 ms before the one-second request. The
first marker places playback 293 ms after the request and the final
timestamp about 89 ms after the estimated end. All three short
tracks, 128 stream markers, 22 actions and the power cycle passed.
The long stream retained 1217 frames of minimum lead at refill,
about 25.4 ms. It reported no underruns while feeding and one after
feeding. The small margin warrants further stress testing.

Reports 364, 365 and 367 replayed byte for byte. Each rejected 29
modified audio records. The active test rejected six additional
changes. Both log readers passed 339 tests in 22 suites on each of
the desktop and Pi. The tests include missing, contradictory and
reordered presentation copies.

The ARM64 library rebuilt identically twice. The previous tracking
APEX retained its original digest. Rebuilding the active probe with
the driver from source produced the exact files used by the guest.
The deterministic MonoPipe tests exercised a blocked output, a
125 ms scheduling interruption, 375 writes before idle and 375
partial writes after idle, and the end of priming.

The offline tablet321 audit rechecked the original images, the kernel
and initrd, 118 APK signatures, 38 APEX payloads, 3640 imports in
43 modules and the simulated recovery paths. The contact replay
verified 14336 position frames and eight releases. The AOSP package
and hardware boot files are unchanged. This uses a test-only vendor
copy and a silent virtual card. It provides no physical iPad result.

### Host preparation and full VM launch timing, December 31

On the Pi, six interleaved checks of the same 23 files (1740486074
bytes) took 7.2167, 7.1765 and 7.1678 seconds with sha256sum and
1.4149, 1.3054 and 1.3057 seconds with the Python verifier. The new
median saves 5.87 seconds on archive validation. No digest is reused.
These are warm host filesystem measurements.

In trial 368, runner setup took 0.26 s, archive verification 1.31 s,
preflight 0.34 s, staging 8.27 s, filesystem creation 8.99 s and
configuration 0.07 s. The host total was 19.24 s. After VM launch,
boot completion took 21.970 s, Home 26.108 s, launcher input focus
26.496 s and the app drawer 27.7082 s. The combined time from the
runner to the drawer was about 46.95 seconds. Only the guest interval
met the 30 s goal. These times cannot predict physical tablet startup.

All 22 navigation targets and the display cycle passed. The one-second
clip completed in 1356 ms on a route already open for 2803 ms. All 128
stream markers arrived in one interval. The report replay matched
byte for byte and rejected 35 altered audio records. Both readers
passed 341 tests in 22 suites on the desktop and the Pi.

### Prepared read-only H4 cold boot on ARM64 KVM, run 370

Preparing the private tmpfs disk once took 19.76 seconds. Run 370
started with new guest RAM and temporary QEMU snapshots. The host
opened disk1 read-only and a second digest check after exit confirmed
the original files were unchanged. Setup dropped from 19.24 seconds
in run 368 to 3.32 seconds, including 1.32 seconds for the original
archive and 1.31 seconds to verify and attach the fixture.

Android reported boot complete at 20.793 seconds, showed Home at
25.063, gained input focus at 25.444 and matched the first drawer
at 26.8346. Including host setup the drawer took 30.1546 seconds,
154.6 ms over 30. The one-time preparation is separate. This is one
VM measurement and gives no physical J72t boot or latency guarantee.

All 22 actions matched, including Settings at 3.3081 seconds on its
first drawer launch. The display restored Home, drawer and return.
The silent stream presented 1,536,000 frames with zero underruns or
errors. The six retained DRM error counters were zero. Desktop replay
matched the Pi report byte for byte and rejected 35 altered cases.
Both scan modes passed 343 tests across 22 suites on both hosts.

### Parallel archive and disk checks, active playback trials 372?378

All measurements here use the ARM64 KVM tablet guest on the Pi. No
physical iPad boot, touchscreen, PowerVR or speaker test is implied.
One-time disk preparation for the final pair took 19.45 seconds.
Every row includes verification and a new VM with a temporary overlay.

| Trial | Launch setup (s) | Guest drawer (s) | Combined (s) | Outcome |
| --- | ---: | ---: | ---: | --- |
| 372 | 2.24 | 26.4198 | 28.6598 | Passed |
| 373 | 2.14 | 26.7104 | 28.8504 | Conflicting audio presentation copies |
| 375 | 2.12 | 25.7437 | 27.8637 | First two clips shared a driver interval |
| 377 | 2.19 | 28.2422 | 30.4322 | Guest passed, combined deadline missed |
| 378 | 2.13 | 26.9557 | 29.0857 | Passed |

The first three boots used the older probe. Trial 373 retained no
conflicting payloads, so the cause remains unknown. A synthetic split
across nonadjacent pages reproduced a reader failure. The new reader
requires a unique following record for recovery and prints diagnostic
hashes on disagreement. Trial 375 passed the copy check but recorded
one set of stereo IDs 1234 where two separate sets were required.

The revised probe waits six seconds before starting background playback.
Both final runs passed the guest checks, including 22 navigation actions,
display wake and all three separate stereo patterns. The silent stream
presented 1,536,000 frames per run without underruns. The combined timing
report correctly failed the pair because run 377 exceeded the deadline.
Both hosts passed 347 tests across 22 suites in each scan mode.

### Sparse boot observation and audio markers, trials 379?383

The Pi previously read the whole guest memory mapping when looking
for a kernel banner before it existed. On an isolated sparse 2 GiB
tmpfs file containing one 16 KiB page, that search allocated the full
file and took 590 ms. The new search took 0.035 ms and left allocation
at 16 KiB. It also found a later banner near the end of the file.
These are monitor timings. Boot time still starts before QEMU.

Trial 379 reached the drawer in 28.8773 seconds including setup, but
the silent virtual driver saw 127 of 128 stream markers and reported
21 sequence or spacing errors. The cause is unconfirmed. Mixing a
half-level marker with the packaged 48 kHz tap in a synthetic overlap
test produced 76 corrupt alignments for ID 106. The stronger marker
survived all tested alignments. No period, ordering or count threshold
changed. Trial 381 captured 128 markers correctly and reached the
drawer in 29.5544 seconds, but lacked proof of a normal boot animation
exit. The verifier reports missing or duplicated startup records by name.

Trials 382 and 383 used the revised silent probe and the same prepared
disk with fresh memory and temporary writes. Initial setup took 20.824
seconds once. The runs include both archive and disk checks on each
launch. Timing in seconds for the ARM64 KVM guest follows.

| Trial | Host | Android boot complete | Home | Focus | Drawer | Host plus drawer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 382 | 2.10 | 20.543 | 24.761 | 25.171 | 26.2919 | 28.3919 |
| 383 | 2.12 | 21.297 | 25.577 | 25.942 | 27.3294 | 29.4494 |

Both passed all 22 actions, screen wake and the silent stream with
128 markers and zero underruns. The prepared files verified after
both exits. Both scan modes passed 350 tests across 22 suites on
the desktop and Pi. Physical iPad performance remains unmeasured.

### J72t ADBE buffer layout checks on the build host

The earlier physical failure included a 128 by 128 shader warmup
texture and imports 1233 pixels wide. The expanded ARM64 probe adds
private RGBA buffers at 128 by 128 and two test heights (48 and 128)
for width 1233. It preserves the SystemUI import and both AR24 and
XR24 registration checks for the three 1536 by 2048 display targets.
The matching host test uses the pinned minigbm code and simulates DRM
allocation and destruction. It passed 269 buffer lifetimes including
widths 1216 through 1281 and rejected short planes, short storage,
bad pixel strides, offsets and unpadded odd widths. At width 1233
both a 5120-byte pitch and 5376-byte pitch passed for textures.

Two Android 16 builds produced identical ARM64 probes with SHA256
26abcd64cc0ea85de27e02074857ab805e4e11450d63541ee04dd0bee62536ff.
The local ADBE allocator matched the existing library byte for byte.
All 23 required dynamic symbols matched exports from the four paired
libraries. The expanded probe has not run on the physical device.
A successful host test does not establish PRIME import, SurfaceFlinger
stability, hardware acceleration or presentation on the tablet.

### J72t cross-process buffer imports on x86-64 and ARM64

Both the desktop under Linux and the Raspberry Pi passed six separate
cross-process imports with the pinned ADBE minigbm backend. Each case
created storage after fork, passed its descriptor through a private
Unix socket and used drv_bo_import and drv_bo_map in the child. The
DRM ioctls were simulated. Cases covered 1536 by 48, 128 by 128 and
1233 by 48 and 128 at both 5120 and 5376 byte pitches. The sender
verified inverted pixels and unchanged padding. The test also rejected
a one-byte-short plane and a modified row guard. The existing 269
simulated buffer lifetimes passed on both machines.

Two builds of the expanded Android Binder RPC executable produced
SHA256 359a98c1018b643c7040faa2cd98819a10360d0762c86e4a5e4b7e46f54203a2.
All 48 required symbols matched exports from six paired libraries.
The four load segments have 16 KiB alignment. The local gralloc
library matched the tablet321 vendor copy byte for byte. The separate
PowerVR probe also built reproducibly. Physical ADBE imports and
Android Binder execution of the new cases are still unverified.

### Android Binder graphics in isolated KVM, trials 390?396

The first guest passed after trimming NVMe serial padding. Trial 391
failed mounting vendor. Waiting for all devices worked once in 392 but
393 could not find linker64. The original runner assumed device order
matched namespace order. The revised runner checks all three devices
and maps them by sysfs namespace ID. Earlier failures did not record
those IDs, so the cause remains unconfirmed.

Trials 394, 395 and 396 passed with the pinned tablet321 pair and build
388. Each transferred six buffers between two Android processes with
Binder RPC, checked 1536x2048 RGBA and BGRA pixels and four smaller
RGBA layouts including padding guards, and returned zero. All three
recorded sequential IDs. The linker warned about absent generated
configuration as expected in this minimal chroot. These tests use
virtual DRM and explicit library paths. They do not test physical
display hardware, Android service permissions or full boot time.

### Android DRM imports and framebuffer registration, trials 397?400

Three fresh H4 guests passed the combined Binder and framebuffer probes.
The latter held three 1536x2048 targets with 6144-byte pitch and
12582912 bytes each. Each registered as XR24 and AR24. The 1233-wide
layers padded to 1280 pixels. Trial 397 characterized the results and
398?399 enforced every layout and native AR24 success. Trial 400 passed
the original Binder-only path. A replay accepted the original report and
rejected four modified copies with AR24 EINVAL, bad pitch, nonzero exit
or a failed BGRA transfer. The original physical Omarchy kernel previously
rejected AR24. The new tests cover the H4 virtual card only.

### Swipe frame intervals and ARM64 host marker scan, trials 407-409

All three fresh KVM guests used the same verified prepared fixture.
Host time includes launch checks, excluding one-time fixture creation.
Each passed 22 actions and wake with zero audio underruns and zero
retained DRM error counts. The first swipe had no missing preview
sequence numbers through the matching frame. Host and VKMS frame
intervals differed by at most 0.84 ms up to that point.

| Trial | Host s | Android boot s | Drawer s | Host plus drawer s | Swipe first content ms | Swipe match ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 407 | 2.09 | 20.662 | 25.8686 | 27.9586 | 153.9 | 720.3 |
| 408 | 2.15 | 20.147 | 26.7400 | 28.8900 | 148.8 | 997.9 |
| 409 | 2.15 | 20.928 | 26.7863 | 28.9363 | 256.3 | 921.5 |

407 used the original host scan. 408 and 409 batched four NEON
vectors per reduction. On the Pi a 128 MiB zero buffer search for
the fatal signal marker took median 20.94 ms before and 9.90 ms
after over eight samples per version. The additional timers in 409
measured 227.9 ms scanning for native faults and 18.3 ms checking
Home. End-to-end gains are unproven. The 2867.8 ms swipe in 406
and the 1382 ms focus-to-input gap in 408 remain unexplained.

### Non-root ARM64 VM graphics probes, trials 410-414

The earlier isolated test used root. Trial 410 dropped privileges and
passed Binder RPC and AR24 registration. Trials 411 and 414 also checked
the pinned image service and device rules before both probes. Trial 413
passed the Binder-only path. Each positive guest required an EACCES
control on its private 0600 node, then used the packaged 0666 rule.
Both Android programs ran as UID 1000, GID 1003 with supplementary
group 1026, no capabilities and no_new_privs. Trial 412 used an
intentionally wrong expected group in a copy of the guest script.
It exited 1 before running either probe.

The report reader accepted 414 and rejected copies with root UID,
capabilities, missing denial or image checks, AR24 rejection, bad pitch,
failed BGRA transfer or nonzero exit. This is discretionary access
testing under a private init. It does not verify service SELinux domains,
physical display scanout or PowerVR acceleration. No image was edited.

### Packaged graphics policy and live process checks, trials 415-416

The tablet321 system, system_ext and product policy identifiers matched
the vendor precompiled policy metadata. libsepol computed the expected
init transitions from the actual SELinux executable attributes. The
checks passed for process transition, execute, entrypoint, SurfaceFlinger
Binder calls, buffer and fence descriptor use and basic GPU access.
Raw block writes were denied. Reversing the HAL labels failed. The
allocator cannot use files opened by SurfaceFlinger. The allocator
AIDL takes a descriptor and returns handles, so the reverse direction
is checked as a denial. The composer has both directions.

415 passed with 20.611 s boot complete, 25.247 s input focus and
26.8964 s drawer plus 2.14 s host setup. A live diagnostic found a
servicemanager caller message for SurfaceFlinger UID 1000 PID 702 in
u:r:surfaceflinger:s0. The allocator logged negative 0x3b and 0x3c
queries. The equal PID and UID checks do not prove HAL SELinux labels.

416 ran extra boot diagnostics. Three live property/logd comparisons
agreed on UID 1000 for allocator 665, composer 677 and SurfaceFlinger
690, with stable start times. The compositor reported missing display
bounds and panel orientation. Its source falls back to config width
and unknown height on missing EDID bounds. The H4 guest reached an
AR24 launcher frame at 26.423 s, logged 22 navigation actions and
restored the wake frame. It FAILED the overall check because the
normal boot animation exit was not observed. No valid full startup
time is claimed for 416. The VM does not exercise physical PowerVR.

### Expanded init logging and live SELinux identities, trials 417-419

Derived a separately hashed diagnostic configuration from the original
read-only prepared H4 disk. The VM requested a 512 KiB kernel log and
printk.devkmsg=on. All three runs observed normal bootanim status 0.
The missing record from 416 cannot establish the original cause.

417 failed the audio check for missing or conflicting speaker or tap
records. Live inspection independently matched service manager caller
contexts, init PIDs, retained properties and logd. 418 failed the
post-navigation SurfaceFlinger state check. The previous observer did
not distinguish absent from conflicting records. The final reader
rejects missing data and conflicts and ignores empty property names
without a populated value. The audio check gathers speaker evidence
during navigation and the actual SoundPool callback before power
testing. It combines those records with the exit scan and still
requires a single consistent result for each.

419 passed with SELinux enforcing. Service manager UID 1000 caller
records matched the expected allocator, composer and SurfaceFlinger
domains and init PIDs 667, 685 and 702 respectively. The same PIDs
matched logd and service properties after navigation. Android reported
boot completion at 20.611 s, AR24 Home at 24.770 s and focus at
24.995 s. The drawer matched at 26.4684 s, or 28.6284 s including
2.16 s per-launch preparation. One-time fixture creation is separate.
All 22 actions passed. The wake frame returned in 786708 us, with no
retained DRM errors or audio underruns. Both audio records were present
before power testing. Replay matched the saved JSON and separately
rejected removal of either graphics marker, animation exit, SoundPool
success or expanded log verification. This was a virtual display test.

### H4 virtual panel metadata, trials 420-422

The separate panel variant uses the Orchard s8000 1536x2048 entry
(148x197 mm), normal orientation, synthetic 60 Hz detailed timing and
a premultiplied plane. It changes only vkms.ko in the VM overlay.
The original kernel and sparse disk were shared read-only. Clean
rebuilds of the 422 module matched SHA-256
7dedc9e40ba491a9304557bda4ac8d4a93f5437a4bfd8aeefd5898b2b7899452.
libdisplay-info on the Pi parsed the embedded EDID as J72t Virtual
with no conformance failures.

420 fell back to 1024x768 and was stopped. Virtual connectors require
explicit EDID property attachment. 421 restored the portrait mode and
eliminated the bounds and orientation warnings, but failed the prior
composer log check because the composer emitted no messages. 422
requires a kernel record of the actual UID 1000 AR24 preparation,
rejects retained drmhwc warnings/errors and checks the composer PID
against init, the service manager and service properties. PID 679
matched. The DRM alpha-format blend property warning also disappeared.
SurfaceFlinger still warned about dispatch thread naming and legacy
IDisplayService registration.

422 passed with Android boot complete at 20.520 s, Home at 25.134 s,
focus at 25.355 s and drawer at 27.2864 s. With 2.14 s host overhead
the total was 29.4264 s excluding one-time preparation. All 22 actions
passed. Wake took 949682 us. There were zero retained DRM error counts
and zero audio underruns. The mode is a virtual timing, not measured
frame throughput or evidence of physical panel support.

### Prepared virtual panel repeat and timing check, 2026-12-31

423 reached boot complete at 20.797 s, Home at 24.546 s, input focus at
24.775 s and the drawer at 26.7572 s. Host setup added 2.13 s for a total
of 28.8872 s. Both 422 and 423 passed 22 actions and the exit scan on
separate cold guests using the same prepared disk. The median including
host checks was 29.1568 s. The one-time disk preparation is excluded.

Replayed both logs with the updated reporter. Prepared launches now
require a runner-to-ready time strictly below 30 seconds in addition to
the guest timing check. All 42 Linux app tests passed including missing
evidence and the exact boundary. These two runs measure the VM only.

### Parallel prepared checks and failed continuous playback in 424, 2026-12-31

424 ran both preflight checks concurrently. Setup took 1.89 s after
2.14 and 2.13 s in 422 and 423. Android boot completed at 21.005 s,
Home appeared at 25.431 s and focus at 25.656 s. Drawer input at
25942.5 ms plus 1015.8 ms to match and host setup gives 28.8483 s.
This is an intermediate timing only. The full run FAILED.

HAL PID 683 stopped at 99350 ms with 708608 frames queued and advanced.
Its final refill preceded stop by 211662 us. It restarted at 99472 ms.
The 128 markers split into 59 and 69. The second interval reported 69
sequence errors despite zero AudioTrack underruns. The Settings shortcut
input at host elapsed 99086.3 ms is a possible load correlation only.
No retained DRM errors were counted. Keep this failure out of passing
series and require uninterrupted playback on subsequent runs.

The updated diagnostic preserves the failure and reports the gap only
for unambiguous matching driver counters. The shell propagates the
original failure before creating a summary. Linux passed 36 PCM tests
and 43 app tests, including independent failure injection for both
parallel checks. A driver correction remains outstanding.

### Virtual PCM stop state and timer jitter in 426 and 427, 2026-12-31

425 derived the post-stop fixture from the panel digest. Two builds
of the ARM64 driver matched SHA-256
34203aa33d57b5cfa6d961aadb67d76e7a5766e0311f5f3407a6ec3159f20f4a.
The module records ALSA state after the stop transition and callback
lateness. The verifier matches the stream interval and HAL PID to
driver counters. Replaying 426 with the stricter PID comparison gave
the original report byte for byte.

| Run | Boot complete | Home | Focus | Drawer including setup | Peak callback delay |
| --- | ---: | ---: | ---: | ---: | ---: |
| 426 | 20.004 s | 23.936 s | 24.155 s | 27.3437 s | 1.819358 ms |
| 427 | 20.606 s | 25.313 s | 25.535 s | 28.6874 s | 0.116169 ms |

Both used 1.91 s host setup excluding one-time preparation. Both
passed all 22 actions, display cycle and exit checks. Each stream
presented 1536000 frames, 128 ordered markers, zero underruns during
feeding, final counter 1 after feeding, and one driver interval.
Both synchronized in SETUP with zero callbacks over one period late.
The minimum measured lead at refill was 1568 and 4884 frames. Neither
run reproduced the failure in 424. This does not establish its cause.

Separately built the one-period restart reserve twice. The ARM64
libraries and signed APEX files matched byte for byte. The deterministic
MonoPipe tests passed at 48 kHz with interrupted, partial, delayed
and consecutive writes. The candidate APEX digest is
c4b7cb983b7a22a22b8df8ed9cdce260a608e76bc5b2bd8c9f57cf47648b4424.
It has not been booted. Both runs above used the steady APEX.

### Restart reserve on the virtual panel, runs 428 and 429, 2026-12-31

The two cold guests used the same new disk, the synchronized PCM
module from 426 and 427, and the signed restart reserve APEX
c4b7cb983b7a22a22b8df8ed9cdce260a608e76bc5b2bd8c9f57cf47648b4424.
A private 6 GiB tmpfs in a user mount namespace held the temporary
fixture. Preparation mounted the input tablet directory read-only.
The namespace exited after both guests and released the temporary disk.

| Run | Boot complete | Focus | Ready including setup | Minimum lead at refill | Longest refill gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| 428 | 20.599 s | 25.131 s | 28.2940 s | 76.417 ms | 170.727 ms |
| 429 | 20.756 s | 24.954 s | 29.1195 s | 57.875 ms | 204.248 ms |

Setup took 1.92 and 1.96 s excluding one-time disk preparation.
Both passed all 22 actions, display cycle and exit checks. All 128
markers stayed in order on each long stream. Both reported zero
underruns during feeding, final counter 1 after feeding, SETUP at
synchronization, no XRUN then and zero callbacks over one period late.
The prior two guests had minimum leads of 32.667 and 101.750 ms.
The new results fall within that range. These trials do not establish
a causal improvement or a fix for 424. Keep the candidate opt-in.

The 18 Linux unittest suites passed 264 tests. The MonoPipe harness
passed the partial, delayed and consecutive write cases. Replaying
428 with altered APEX, probe or module digests failed as expected.
The series verifier also rejected mixed audio components from 427
and 428. No physical tablet or physical speaker was tested.

### First Home frame readiness and graphics evidence, runs 430?432, 2026-12-31

After rejecting a frame, the bound tablet observer now waits for the
sequence to advance before copying the plane again. It polls the header
every 4 ms and retains both coherent-copy and battery checks. The first
two guests shared one prepared disk. The last used a fresh preparation
with the same panel, restart reserve and synchronized PCM profile.

| Run | Android boot | Status pending samples | Home check | Drawer including host | Full result |
| --- | ---: | ---: | ---: | ---: | --- |
| 430 | 20.319 s | 2 | 189.8 ms | 28.5750 s | Pass |
| 431 | 20.425 s | 6 | 615.3 ms | 28.2094 s | Fail |
| 432 | 20.285 s | 4 | 366.3 ms | 28.3244 s | Pass |

All rejected first Home samples after focus matched the launcher but
showed bare status wallpaper. The first swipe followed the completed
check by 4.7, 2.3 and 2.7 ms respectively. Earlier trials lack this
breakdown. No guest frame rate or Android startup speedup is inferred.

431 lacked a complete retained init.svc.surfaceflinger property after
navigation. The original code stopped before full audio verification.
Its partial timing is the sum of host setup, input time and match
latency. The exact reason for missing property evidence is unknown.
The updated verifier still rejects the log.

432 used the new missing-property handling and passed on the first
read. Its kernel AR24 composer PID 701 matched Android. Both successful
guests passed all 22 actions, wake, 128 ordered audio markers and the
exit scan with zero retained DRM error counts. Neither guest exercised
a live retry. Synthetic tests cover missing, conflicting and misordered
records. The expanded host runner passed 370 tests across 24 suites.

### SurfaceFlinger property area verification, runs 433 and 434, 2026-12-31

The new check follows the Android 16 Bionic property tree for
init.svc.surfaceflinger after the first drawer round trip and after
navigation. Both fresh preparations used the restart reserve and
instrumented PCM profiles. Their disk digests differ. The old flat
record checks still apply to all nine graphics properties.

| Run | Boot complete | Home | Focus | Ready including setup | Wake frame |
| --- | ---: | ---: | ---: | ---: | ---: |
| 433 | 20.316 s | 24.121 s | 24.337 s | 28.1353 s | 999836 us |
| 434 | 20.426 s | 24.758 s | 24.982 s | 28.6593 s | 839432 us |

Both passed all 22 actions, 128 ordered stream markers, the graphics
identity checks and exit scan. Both found the clean running record at
offset 900 within the property area at both checkpoints. The entire
120-byte record fit in one 16 KiB page. This does not explain the
missing record from 431. The new parser rejects records requiring a
second page. No unrelated physical pages are combined.

433 used the first observer implementation. 434 used the integrated
post-navigation check and retry handling. Neither required a retry.
Both logs replayed successfully with the final report parser. Altered
copies of 433 missing a checkpoint, repeating it, changing the offset
or lacking independent service evidence were rejected. The failed
431 log remained rejected. The host suite passed 372 tests across
24 suites. After improving an error message the 46 app tests passed
again and the 434 report was byte-identical on replay.

### Retained portrait buffer during Android Binder resize, trial 435

The isolated ARM64 KVM guest passed nine ordered transfers between
PIDs 115 and 114 as UID 1000. The initial 1536x2048 RGBA texture
survived a BGRA target, landscape, odd widths in both orientations
and four UI transfers. Both processes verified padding guards. All
three simultaneous AR24 targets registered on virtual DRM. Guest exit
was zero. In a separate private probe, resetting the retained pixels
to their initial values immediately after the 2048x1536 transfer
triggered exit 22 and the host rejected the report.

Rebuilding the padded binary twice with the cached build 388 libraries
produced ca2bddf528e77f6c47d43089b3a4cb115d5eaa7256d2e457b8edec5e5069c057.
The standard PowerVR probe retained its prior hash. The test uses
the tablet321 image pair under a private init with no generated linker
configuration. This is a buffer lifetime test, with no measurement of
framework boot latency, physical rotation or native GPU acceleration.

### Virtual primary plane updates, trials 436-445

The first display probe failed before submitting a buffer. Adding
software write usage for the CPU pattern in the VM probe allowed the
three submissions. The observer initially counted the XR24 boot
console. It now recognizes that console before and after the test.
The registration-only tablet probe rebuilt with its prior SHA-256.

442 and 443 each passed the initial modeset and two completed page
flips as UID 1000. Both sets of host reads matched AR24 IDs 46, 48 and 50
at sequences 12, 14 and 16. Each run verified 589824 RGB samples
from the VM kernel preview. Trial 444 flipped one bit of the final
sample in a temporary host observer. The host rejected frame index
2 at (1532, 2044) despite guest exit zero. Trial 445 passed the four-input
registration test without modesetting. These isolated runs use
a private init and CPU-drawn buffers. They measure neither Android
boot time nor actual Apple panel or GPU output.

### Timed virtual primary redraws, trials 446-453

Each interval includes CPU painting a fresh 1536x2048 pattern and
a completed virtual page flip. DRM event timestamps give the elapsed
time and the sequence gaps give skipped refreshes. Each guest used
the same ARM64 probe, SHA-256
52078d46f29a9099cf7f0087a51f440fe527eef2a8d974de7cf6bda4d517b17b.

| Trial | 180 intervals (us) | FPS | Skipped | Longest (us) |
| --- | ---: | ---: | ---: | ---: |
| 446 | 3000011 | 60.000 | 0 | 16667 |
| 447 | 3033344 | 59.340 | 2 | 50000 |
| 448 | 3000011 | 60.000 | 0 | 16667 |
| 449 | 3016677 | 59.668 | 1 | 33334 |
| 450-452 each | 3000011 | 60.000 | 0 | 16667 |
| 453 | 3000010 | 60.000 | 0 | 16667 |

446 copied observed previews to temporary storage and 447-449 kept
the latest in memory. 450-453 read headers during the timed updates
and copied the final sample at sequence 378. All runs checked four
sets of 196608 sampled RGB values. The earlier stalls cannot be
attributed to observer overhead from these short runs alone.
The isolated VKMS probe skips application rendering and physical
hardware. The full host run passed 377 tests in 25 suites, including
synthetic skipped, repeated and inconsistent timing records.

### Android action traces, trial 454

Measured the packaged tablet321 Android VM through the first matching
sample for every action. Boot complete was 20.332 s, Home 24.296 s
and drawer including host setup 28.4588 s. All 22 actions and wake
passed. Replaying the guest log with the updated report code counted
504 primary observations and 174 changes in the sampled green body
region. Six sequence positions went unobserved across four actions.
Those actions have no inferred commit rate or longest gap.

| Action | Median first content (ms) | Median destination (ms) |
| --- | ---: | ---: |
| Five drawer swipes | 140.6 | 785.2 |
| Nine Home taps | 710.7 | 1696.0 |
| Four drawer launches | 621.55 | 2158.2 |
| Four shortcuts | 455.3 | 1412.05 |

First Settings took 2708.3 ms and second Settings 1666.1 ms. First
Files took 2240.3 ms and second Files 2076.1 ms. Drawer swipe windows
showed 8.57 to 10.82 primary commits per second, including repeated
body samples. This is not a sustained animation FPS measurement.
Static intervals are possible. No app or guest driver was modified.

The host passed 378 tests in 25 suites. The 434 report replayed
byte for byte. Five altered 454 logs failed for a missing trace,
duplicate sequence, incorrect match time, reversed guest clock
and no body change. The guest used bench425 with the new observer.
The per-action report was generated on the desktop after collection.

### Android motion settings and application timing, trials 455-456

455 was a temporary experiment explicitly writing window and transition
animation scales in addition to animator duration. The experiment
changed the kernel confirmation string without changing its reader.
The strict report rejected the missing readback. Even using the raw
drawer time of 28.2031 seconds and setup of 1.92 seconds gives
30.1231 seconds. The additional writes were discarded.

456 used --bound-tablet --check-motion --reprime-pcm. It kept the
usual animator duration write and only read the other two scales.
At 21.414 s the observer confirmed zero for all three. Boot completion
was 20.467 s, Home 25.617 s, input focus 25.836 s and first drawer
27.0606 s. Including host setup took 29.0406 s. All 22 actions and
the power cycle checks for virtual sleep and wake passed. Exit retained
zero errors across the six monitored DRM categories.

Median destinations were 645.4 ms for five swipes, 1780.6 ms for nine
Home taps, 2249.8 ms for four drawer app launches and 1625.65 ms for
four shortcuts. The extra writes have no demonstrated advantage.
The checks establish the global settings, not the source of delays
in app rendering or activity launch. No hardware image changed.

379 tests passed in 25 host suites. The 454 replay matched its
previous JSON values. Copies of 456 with missing, duplicate, late
or unsolicited scale evidence and a conflicting failure were rejected.

### Atomic display synchronization in the private VKMS guest, 457-460

The AOSP drm_hwcomposer source uses DRM atomic tests, nonblocking
updates and output fences. The pinned Orchard adbe_h4.c source
(2fb4a96bacc9cf4ebb5ee32ec25c0d9c37caaf1bbc4c771b97aff53200ac4320)
declares DRIVER_ATOMIC, registers a primary plane and waits for flip
completion before h4_settle. In the matching kernel tree drm_plane.c
and drm_crtc.c attach IN_FENCE_FD and OUT_FENCE_PTR. This source
review cannot establish runtime behavior on the device.

457 passed with a missing-framebuffer control. The final ARM64 probe
added an invalid input fence and rebuilt twice to SHA-256
1ee6c015cee630679dc309815ea09f47d63116eede9f89cdba7d2a8469f1431f.
458-460 each rejected both invalid requests, validated a good test-only
request with no output fence or framebuffer change and completed 181
nonblocking atomic submissions. All 181 output sync files reported
success. The next 180 requests imported the preceding signaled fence.
The preview checked three initial buffers and the final painted sample.

| Trial | 180 intervals (us) | FPS | Skipped refreshes |
| --- | ---: | ---: | ---: |
| 458 | 3000010 | 60.000 | 0 |
| 459 | 3016677 | 59.668 | 1 |
| 460 | 3000011 | 60.000 | 0 |

380 tests passed in 25 host suites. The isolated probe uses DRM
directly on a virtual card and CPU painting. Outstanding checks
include an unsignaled producer fence, the physical display pipeline
and native GPU rendering.

### Unsignaled producer during atomic presentation, trials 464-471

The pinned guest has SYNC_FILE with SW_SYNC disabled. Two independent
module builds using its pinned development kernel ABI produced SHA-256
09671083fde56bee90d9a503764b3784f2ffc68e24f1be80fd197230a43470dd.
The VM module requires linux,dummy-virt, apple,j72t and the dedicated
j72t,ipc-fence-test compatible. Only the six-input runner enables it.

464-466 held the last submission for 180.198, 180.181 and 180.143 ms.
The corresponding primary samples followed release requests by 39,
32 and 40 microseconds. The separate preceding redraw burst missed
two refreshes in 464 and none in 465 or 466. 467 passed without the
optional module. Removing the acquire dependency in 468 returned 83.
A stale errno obscured that result, so the final probe logs poll events.

470 passed with the final ARM64 executable. The timed burst covered
180 intervals in 3000011 us, followed by a separate hold of 180.204 ms.
Primary sequence advanced from 378 to 380, framebuffer 46 to 48.
The host matched 196608 sampled pixels of the new pattern. The kernel
sample followed the release request by 27 microseconds. In 471 a
private copy again omitted the input dependency. The acquire fence
remained pending while the output fence and page flip were already
ready. The guest exited 83 and the host rejected the run.

381 tests passed in 25 host suites. This exercises VKMS with a manual
software producer in a private guest. No hardware kernel or image
was replaced. Panel timing and native PowerVR remain unverified.

### Explicit SurfaceFlinger layer caching and VM failures, 472-475

Both experiments used the packaged tablet321 system and standard
reprime PCM path. The two flags select opposite values of
debug.sf.enable_layer_caching on a private vendor copy. Init observed
SurfaceFlinger running with the requested value at 7.125 and 7.259 s.
The default still leaves this property alone. No actual cache hit
count was measured.

| Trial | Cache | Raw drawer with setup (s) | Median swipe (ms) | Home (ms) | App from drawer (ms) | Shortcut (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 472 failed | On | 29.3645 | 709.2 | 1795.3 | 2566.2 | 1767.05 |
| 473 failed | Off | 28.7921 | 720.9 | 1646.4 | 1896.0 | 1624.5 |

All 22 destination samples matched in each. On was faster in seven
actions with a median paired time difference of +55.3 ms. These are
diagnostic samples only. Neither run belongs in a passing series.

472 failed the continuous PCM check with marker groups 11, 1 and 116.
The retained counters for HAL 679 show two empty queues at stop and
gaps of 188 and 264 ms. Both post-stop states were XRUN, with peak
callback lateness under 33 microseconds. AudioTrack reported zero
feeding underruns. The revised diagnostic reports multiple gaps only
when each interval matches one counter in order. It still rejects
the split. These observations do not establish why refills stalled.

Both runs missed the SurfaceFlinger property tree after sleep. 472
failed audio before retry. 473 passed audio but missed the second
property scan. 474 with default properties found two complete trees
before sleep and was rejected. No exception was added for duplicates.
New diagnostics distinguish identical from differing pages and count
header, key and offset evidence when a complete tree is missing.

A separate read-only observer in 475 found two 16 KiB pages before
Home with the same SHA-256, used length 1180 and offset 900. A later
sample found just one. The tablet321 init executable contains both
appcompat_override paths. See system/core/init/property_service.cpp
and bionic/libc/system_properties/system_properties.cpp in the local
AOSP source. Mirroring is plausible. Memory bytes alone cannot prove
which mapping owns a page or explain its disappearance.

475 observed boot completion at 20.349 s and Home at 24.834 s. Both
graphics checkpoints passed at offset 900. All 22 actions matched.
The audio driver stopped at 86213 ms with no queued frames remaining
and restarted at 86349 ms. The 136 ms gap split the markers 10+118.
The final refill was 231183 us before the first stop. This default
run failed and shows the split is possible without a cache override.
The driver still needs a continuity fix. 383 host tests in 25 suites
passed. These do not turn a failed guest into a pass.

### Virtual playback reserve and Files timing, 476 and 477

All three observed queue-empty stops in 472 and 475 fall between
consecutive VKMS samples in files2, the second Files launch from
the drawer. In 472 the driver stopped at guest 86713 and 87328 ms
and restarted 188 and 264 ms later. In 475 the stop at 86213 ms
lasted 136 ms. Display samples surrounding the stops were 104.685,
172.075 and 85.158 ms apart, respectively. Both use guest boottime.
These samples identify overlap only. They do not establish a cause.

The six-burst experiment kept the 48 kHz rate, 1024-frame periods,
reprime APEX, initial 12288 frames and standard navigation workload.
It changed capacity from 20480 to 24576 frames and start threshold
from 10240 to 12288 frames. Run 476 used private fixed constants
and 477 used the integrated --six-burst-pcm option on a fresh fixture.
The updated verifier also replayed 476 and rejected grouping it with
the smaller buffer from 456.

| Run | Boot complete | Home frame | Drawer with setup | Active clip estimate | Minimum lead | Longest refill gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 456 reference | 20.467 s | 25.617 s | 29.0406 s | 286 ms | 85.583 ms | 169.680 ms |
| 476 | 20.484 s | 24.547 s | 28.9826 s | 270 ms | 45.729 ms | 180.336 ms |
| 477 | 20.446 s | 24.361 s | 28.4948 s | 276 ms | 92.938 ms | 170.638 ms |

Both independent runs passed 22 actions, graphics, display cycle and
exit checks. Each retained 128 ordered markers with zero feeding
underruns, final counter 1, no XRUN at synchronization or late ticks.
The series verifier correctly refused to pool distinct prepared fixtures.
The default stays unchanged. Two clean trials with variable refill lead
cannot prove a starvation fix or a latency improvement. These are silent
VM probes only. The Linux host ran 384 tests in 25 suites and the
separate Java and C stereo harness passed all four ring sizes.

### VM memory allocation, gesture timings and sleep evidence, 478 and 479

478 preallocated the same 2048 MiB shared RAM file with two QEMU
threads in an isolated mount namespace. The temporary experiment added
prealloc=on,prealloc-threads=2 to memory-backend-file in bench433.
479 used the standard on-demand mapping. Guest capacity, 16 KiB pages,
two virtual CPUs, 1536 by 2048 VKMS and six-burst audio were unchanged.
Sampled QEMU process counters from /proc/PID/stat every half second
with 16384-byte host pages. By five seconds RSS was 136368 and
135637 pages respectively. Neither showed a major fault through Home.
There is little host paging left to avoid by the time apps open.

478 reached boot complete at 21.184 s, Home at 25.153 s and the
drawer at 28.0319 s, or 29.9919 s with reported setup. Its 8.1 ms
nominal margin falls below the host timer resolution. This was a
failed trial. The display blanked, brightness and Home returned,
and the Android sleep audit recorded both events. The independent
PowerManagerService reader recovered only wake sequence 20582 from
both snapshots. Preserve that failure. Preallocation stays disabled.

479 includes the Python interpreter startup in measured preparation.
The launch endpoint now rounds up after the monotonic stopwatch starts.
The display cycle takes an extra PowerManagerService snapshot during
the existing blank wait. It retains all entries through the ordering
and conflict checks and still requires both independent sources.

Median times in ms. Each interval is calculated per action first.
The first two columns measure four drawer app launches. Other columns
measure time from input to first matching screen. The older trials
were replayed through the same response code including 478's complete
22 action windows before the later power failure.

| Run | Input to first commit | First content to destination | Drawer app | Shortcut | Home | Swipe |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 476 | 198.55 | 1392.65 | 2012.2 | 1409.85 | 1647.3 | 740.1 |
| 477 | 206.95 | 1450 | 2056.85 | 1576.05 | 1646.9 | 772.4 |
| 478 | 202.85 | 1462.25 | 2081.7 | 1649 | 1681.1 | 707.3 |
| 479 | 198.5 | 1794.05 | 2305.05 | 1440.45 | 1747.3 | 717.7 |

479 reported boot complete at 20.471 s and Home at 24.532 s.
The drawer matched at 26.543 s or 28.483 s with setup. The new
blank check captured off 19872. Both later checks recovered off
19872 and on 20032. Android audit 20345 matched before and after
exit. Home returned 936.638 ms after brightness restoration. All
128 stream markers passed with zero feeding underruns.

The run still failed. The SurfaceFlinger property check found the
expected offset 900 before sleep but no keyed tree among 165 headers
after navigation or at retry. Zero errors in the six retained DRM
categories does not replace the missing property evidence.
No physical iPad was used. 385 tests passed across 25 host suites.

### Live Android compositor identity after wake, trials 480 and 481

Two fresh guests used one prepared disk with native scanning, six-burst
virtual audio and the display cycle. The pinned shell sampler now reads
init.svc.surfaceflinger using getprop and requires pidof to return a
single compositor. The observer verifies the running state and the PID
against the pre-navigation domain sample before exit and again from
retained RAM. The original Bionic tree and service identity checks
still run. A successful property read can bring a page into memory.
It cannot establish why trial 479 lacked the page.

The offline power report now includes the blank snapshot. It had only
replayed the early and late lists despite the observer using all three.
The verifier rejects a wake event during blank, conflicting records,
a different audit sequence, and loss of both property checkpoints on a
panel run with compositor audit enabled. New series cannot mix audited
and older trials.

| Run | Boot complete | Home frame | Drawer with setup | SurfaceFlinger PID | Audit sequence | Wake to Home after light |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 480 | 20.837 s | 25.110 s | 29.6117 s | 711 | 20539 | 775.335 ms |
| 481 | 20.658 s | 24.699 s | 28.8430 s | 695 | 21099 | 768.731 ms |

Both passed 22 navigation actions, graphics and exit checks. Each
recorded the property at offset 900 before and after navigation, six
zero DRM error counts, 128 ordered stream markers, zero feeding
underruns and no XRUN at synchronization. The virtual clip estimates
varied from 237 to 366.333 ms. Drawer launches took median 1903.4 and
1867.65 ms. Neither trial establishes native iPad performance.

The paired replay verified both audits with 388.3 ms minimum boot
margin. The host ran 386 tests in 25 suites. Final offline replay
reproduced both complete JSON reports. Five separate removals from
each log failed replay as expected. These included every compositor
marker, the blank sample and the final property checkpoint. The
additional runner check for compositor_running was added after the
pair started and verified against both saved results.

### Faster prepared image checks on the Pi, run 482

The disk reader feeds each allocated extent directly into SHA-256
through a read-only mapping. The saved byte count, ordered sparse
boundaries and payload stay in the same digest format. The archive
reader maps files of at least 1 MiB and checks the largest file in
parallel with the remaining entries. The independent disk and archive
checks must both finish before the guest starts.

In a private tmpfs namespace, bench435 and bench436 verified the
same prepared disk and pinned responsive archive in order A B B A A B.
Each timed pair started one archive task and hashed disk1 in the
calling thread, waiting for both. These are warm verification times.
The pair measurements exclude setup, small boot files, scripts and
the outer fixture digest. All six returned 23 verified archive entries
and disk digest fe4a2dd70c3f48c6e1a9a9a697182d7f4911f8a38affd94a27103c9301143dd9.

| Reader | Three combined checks in seconds | Median |
| --- | --- | ---: |
| Original | 1.39873, 1.38291, 1.38136 | 1.38291 |
| Mapped | 0.97484, 0.97424, 0.98148 | 0.97484 |

This saved 408 ms at the median, about 29.5% of the verification
workload. On the actual launch, archive_and_fixture took 1.08 s
and total host preparation took 1.63 s. Runs 480 and 481 used 1.94
and 2.01 s for preparation. Run 482 reached boot complete at 20.865 s,
Home at 24.958 s and drawer at 27.2071 s, or 28.8371 s with setup.
The guest timings vary independently of the host optimization.

Run 482 passed all 22 actions and the final scan. Both compositor checks
passed, six DRM error counts were zero and Home returned 927.347 ms after
backlight restoration. All 128 silent stream markers arrived in order,
with zero feeding underruns and no XRUN at synchronization. Replay matched
the JSON report and rejected five missing evidence cases.

The Linux host passed 388 tests in 25 suites. Five archive and disk
tests also passed on the Pi, including a sparse 120 GiB logical disk with
a partial last page, an allocated zero page, empty and threshold-sized
archive files and changes to each payload. These are disposable VM tests.

### Classic Z2 touch timing in the prepared VM, run 483

The optional --classic-timing module built twice with identical SHA-256
4dc26e2d2eace36b7fac32016ae7009b73ea57bf2524fd36b4f41edd3ac0da93.
A control --classic build matched the original pinned module. Use the
--timed-touch option before --bound-tablet --six-burst-pcm for this
diagnostic only. The kernel logged four boottime timestamps for each
contact with no touch coordinates.

The VM attached Z2 at 1.824 s, completed boot at 20.361 s and drew
Home at 24.409 s. The drawer matched at 26.9941 s or 28.5541 s
including verification and setup. The guest reported 24 complete
contacts in order, 22 navigation actions and two wake gestures.
The first 22 gave median press processing 6.158 microseconds and
release processing 4.417 microseconds. The maxima were 7.944 and
11.315 microseconds respectively.

| Group | Count | Median press processing, us | Press sent to first content, ms | Press sent to destination, ms |
| --- | ---: | ---: | ---: | ---: |
| Drawer launch | 4 | 6.463 | 621.269 | 2047.906 |
| Shortcut | 4 | 6.370 | 566.603 | 1560.684 |
| Swipe | 5 | 5.797 | 144.949 | 711.608 |
| Home | 9 | 6.518 | 686.703 | 1693.930 |

The two display intervals use the guest timestamp of the sampled
primary update. They include time awaiting release where relevant.
The decoder does not account for the much longer delay to the sampled
update. These observations cannot distinguish Android input dispatch,
application scheduling and rendering. They exclude the physical sensor,
SPI, display scanout and pixel response.

All 128 audio markers were ordered with zero feeding underruns.
Sleep, wake, both compositor checks and exit passed. The Linux host
passed 389 tests in 25 suites. Replay matched the complete JSON report.

### HWC strategy prediction and release timing, 484 and 485

Both private trials ran the timed classic Z2 module, six-burst virtual
PCM, 1536 by 2048 VKMS and the full bound display cycle. Only the
requested HWC prediction policy differed. The guest init condition
confirmed debug.sf.predict_hwc_composition_strategy at 7.330 s and
7.334 s respectively. In the local AOSP source SurfaceFlinger.cpp
reads the property, DisplayDevice.cpp passes it to CompositionEngine
and Output.cpp checks frame eligibility before using asynchronous
preparation. The confirmed property is not a counter of predictions
or successful frames.

| Trial | Requested | Boot complete | Home frame | Drawer including setup |
| --- | --- | ---: | ---: | ---: |
| 484 | Off | 20.993 s | 25.278 s | 28.4039 s |
| 485 | On | 20.605 s | 24.758 s | 28.1061 s |

Times below use guest boottime in milliseconds. Each interval is
calculated within a gesture and then summarized by median. Negative
release-to-content values mean the swipe changed the body before
release. Content is the first 32-sample change. Target is the first
matching application or launcher screen.

| Action | Off release to content | On release to content | Off press sent to target | On press sent to target |
| --- | ---: | ---: | ---: | ---: |
| Swipes | -5.1 | -5.7 | 726.7 | 712.0 |
| Drawer apps | 525.7 | 536.6 | 2136.2 | 2157.1 |
| Shortcuts | 351.8 | 544.5 | 1381.0 | 1548.4 |
| Home | 662.2 | 606.4 | 1644.7 | 1811.4 |

Off was faster on 12 of 22 matched actions by press sent to target,
with a paired median difference of -9.88 ms across all 22. One boot
per setting cannot establish superiority. Keep the default. Median
first content to target for drawer launches was 1546.7 and 1555.5 ms.
This portion accounts for more time than waiting for release or the
first sampled content change.

Both full trials passed all navigation windows, the sleep cycle, the
live compositor audit and both property tree checks. Six monitored DRM
error counts stayed zero. Each stream retained 128 ordered markers and
zero feeding underruns. The host ran 390 tests in 25 suites. Replay
matched both original reports plus the new release and content timing
fields, and rejected missing, duplicated and mismatched property markers.
No physical touchscreen, panel or GPU timings were measured.

### Offline J72t package audit 486

The tablet321 system and vendor pair passed the H4 codec audit.
All 21 firmware files matched the kernel table. The BCM4355 PCI
path and board type, driver alias, Wi-Fi HAL selection and factory
export, service bindings and both Wi-Fi framework JARs passed.
The 16 absent link destinations matched the existing runtime and
optional list. All 392 tests in 25 host suites passed.

In a disposable extraction, a one-byte change to regulatory.db.p7s
and a changed j72s.xml library path were each rejected. No device
was booted for this audit. Radio initialization and association
remain unverified on the physical iPad.

### Offline graphics import audit 487

Checked strong dynamic imports of the tablet321 PowerVR HAL (233),
SwiftShader HAL (331), Vulkan loader (96), ANGLE EGL (117), GLES2
(206) and GLES1 (159). All matched direct providers. Both HALs
export a 248-byte HMI object. The image selects pastel with ANGLE.

The parser recognizes indirect functions printed by GNU readelf as
an OS-specific type. The packaged sync_wait is a global in libsync.so.
Bionic linker.cpp find_verdef_version_index and linker_soinfo.cpp
check_symbol_version explain why it can satisfy the LIBSYNC request.
A differently versioned default export is rejected by the host test.
This static check cannot establish on-device acceleration or scanout.

### Higher input cadence and real-time VM video 488

The same Settings swipe distances and nominal contact times now
use 62 and 59 positions including initial contact. Actual durations
were 521 and 493 ms. The earlier trial 362 used 13 positions each.
The new recording had 256 captured updates and four missed updates.
All 22 navigation checks and the clear-screen tour passed. Host
validation passed 394 tests in 25 suites.

| Direction | Trial 362 views | Trial 488 views | First change | Longest gap | First to last change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Down | 14 | 14 | 99.2 ms | 86.1 ms | 645.6 ms |
| Up | 10 | 13 | 96.5 ms | 51.7 ms | 548.7 ms |

The 8 s real-time excerpt decoded to 480 frames and retained all
27 visible changes. A separate motion preview uses simulated positions
and is excluded from measurements. A single comparison across VM
builds cannot isolate input rate. The gesture spans still imply only
about 20 and 22 changes/s. The 60 fps encoding holds each screen until
the next captured update.

The recording mode built its temporary disk from scratch in the
launch path. Setup took 18.89 s. Android reported boot completion
20.905 s from guest launch and Launcher display at 24.772 s.
The drawer check including setup took 46.096 s. This run missed
the end-to-end 30 s goal. Physical performance remains unmeasured.

### Prepared recording and VM observer fixes 489 and 490

Recording now participates in the configuration digest for the prepared
six-burst profile. The first trial took 1.57 s from runner entry to QEMU
launch. It observed the Home frame at 24.365 s after launch. The observer
then missed a Quickstep focus request crossing a 16 KiB page boundary.
A read-only check in the still-running guest found the original request
at sequence 13804 and the grant for the same channel at 14183. The
request reader requires the full channel, a unique continuation with
the correct reason and a nearby Quickstep draw event. A request alone
still fails. The failed disposable guest was stopped after inspection.

490 confirmed the frame at 24.279 s and focus at 24.510 s. Two retained
SurfaceFlinger property trees then stopped the observer. Their metadata
matched but that reader did not compare full pages. Neither trial counts
as a completed run. The live reader now retries up to three times only
for a pair of identical pages and requires a unique unchanged result.
The final independent check still rejects duplicate trees.

396 host tests passed in 25 suites. Replaying 488 produced identical
app report bytes and matched all earlier tour metrics. One update was
missed during the downward scroll, none on the return.

### Prepared panel recording 491

The VM passed with 1.60 s of per-launch setup, Android completion
at 20.027 s from launch, AR24 Home at 23.908 s, focus at 24.133 s
and drawer at 26.2409 s. The prepared runner reached the drawer in
27.8409 s. Building the initial fixture was separate. The observer
found a single SurfaceFlinger tree at offset 900 before sleep and
after navigation. All 22 actions passed. Six retained DRM error
counts were zero. No physical iPad trial ran.

The 36.61 s tour captured 262 updates with seven missed and no black
samples. A separate read-only header observer matched all 30 sampled
timestamps in the two swipe windows through 420 ms after release.
The virtual CPU threads were busy about 82 to 86 percent with less than
0.5 percent runnable wait in those windows, sampled every 50 ms.

| Swipe | Changed views | Missed during motion | Observed changes/s | Longest gap without loss |
| --- | ---: | ---: | ---: | ---: |
| Down | 15 | 0 | 21.57 | 50.69 ms |
| Up | 13 | 1 | 19.46 | 66.68 ms |

The 60 fps export decoded all 2197 frames. The 480-frame Settings
excerpt retained 15 and 13 visible changes. The guest still often
took three 60 Hz periods between updates. Profiling rendering and
composition is a higher priority than increasing host CPU priority.

### SurfaceFlinger transaction tracing and scrolling 493 and 494

493 aborted after the first swipe because two identical 16 KiB property
pages persisted across the immediate retries. A live observer can now
wait for the next navigation checkpoint. Conflicts fail immediately.
An unchanged unique tree remains mandatory before sleep and the final
retained check still requires a unique tree. Host validation passed
398 tests in 25 suites, including changes and duplicates across checks.

494 used --native-scan --sf-transaction-trace 0 --bound-tablet
--six-burst-pcm --record with the same panel, images and CPU count
as 491. Init observed the requested property at 7.433 s. This run
checked the setting rather than the internal tracing state. Both
property checks found a single tree at 900. All 22 actions passed,
with zero errors in the six retained DRM categories.

| Measure | 491 default | 494 requested off |
| --- | ---: | ---: |
| Guest boot completion | 20.027 s | 21.106 s |
| First Home frame | 23.908 s | 25.056 s |
| Launcher input focus | 24.133 s | 25.278 s |
| Prepared runner to drawer | 27.8409 s | 28.7945 s |
| Downward changes per guest second | 21.57 | 20.07 |
| Upward changes per guest second | 19.46 | 18.42 |
| Missing sequences during swipes | 1 | 3 |

17 of 22 matched action times were shorter in 494, with a median
difference of -62.75 ms. Settings and Search shortcuts improved while
Files and Clock took longer. The independent header observer also
missed sequences 1842, 1874 and 1880. The remaining gaps reached
50.93 ms down and 51.67 ms up. No black frames were sampled.
The eight-second 60 fps clip decoded to 480 frames with 14 and 12
visible list changes. With only one completed recording per setting
and different capture losses, keep the default. This comparison
has no physical device measurements.

### VM driver timing during Settings scroll 495

Two builds of the optional VKMS timing module produced SHA-256
86e86c34e6b9a4f76a0b401fa1ff9d8dca2f3806facba2d85ecdac1a0f83af02.
The prepared runner passed in 28.9289 seconds including 1.56 seconds
of per-launch setup. Guest boot completion took 20.928 seconds,
the Home frame 25.545 seconds and focus 25.773 seconds. All 22
navigation checks passed and the final scan retained no errors across
the six DRM categories. 399 host tests passed across 25 suites.

The guest supplied 1111 completed display updates. The tour captured
249 preview updates and missed three outside the two scroll intervals.
The desktop matched all 29 swipe commits by timestamp and sequence
against the guest history. The eight-second export decoded 480 frames
and retained all 15 and 14 visible changes.

| Median duration in ms | Down | Up |
| --- | ---: | ---: |
| Between DRM submissions | 49.240 | 49.348 |
| Submission through flip wait | 16.041 | 16.096 |
| Preview copy within that interval | 0.969 | 0.825 |
| Flip wait return to next submission | 33.555 | 33.300 |

Observed rates were 21.56 and 21.68 changes per guest second.
The largest gap occurs before the next submission. This includes
Android rendering, composition, scheduling and any remaining driver
cleanup. The probe cannot identify the exact source within that gap.
These are guest measurements. Physical display timing remains unknown.

### VM compositor phase comparison 496

Trial 496 kept the timing module, touch script, display, memory and
virtual CPUs from 495. Android init observed the 6 ms phase property
while SurfaceFlinger was running at 7.246 s. Trial 495 left it unset.
Both passed 22 actions and reported zero retained DRM errors in the
six monitored categories. 400 host tests passed in 25 suites.

| Metric | 495 default | 496 requested 6 ms |
| --- | ---: | ---: |
| Prepared runner through drawer | 28.9289 s | 28.0794 s |
| Guest boot completion | 20.928 s | 20.802 s |
| First Home frame | 25.545 s | 24.761 s |
| Launcher focus | 25.773 s | 24.983 s |
| Down / up median submission interval (ms) | 49.240 / 49.348 | 43.531 / 43.731 |
| Down / up median flip return to next submission (ms) | 33.555 / 33.300 | 32.603 / 32.461 |
| Captured list changes down / up | 15 / 14 | 14 / 13 |
| Missed captures down / up | 0 / 0 | 2 / 2 |

The four missing preview sequences 1860, 1866, 1902 and 1914 all had
long intervals from the preview stamp to return from the sampling
function (34.53, 35.56, 35.03 and 38.25 ms). Wall time includes any
preemption. The next preview began less than 0.7 ms after each copy
returned. A recorder polling every 3 ms can miss these frames. Pixel
changes during those commits remain unknown. All 480 encoded frames
decoded. The clip retained the 14 and 13 captured changes.

Nine actions were faster with the experimental setting, with a paired
median delay of 72.3 ms across all 22 actions. Keep the default.
The two individual trials cannot establish an overall speed gain.
The physical iPad was not part of this comparison.

### VM preview scheduling experiment 497

Two independent builds of the optional prefetch module matched SHA-256
8d42e61591bf8ed02fd31708f6dff7d30b802f49f3f8be27057bb190af915593.
401 host tests passed across 25 suites. GitHub validation 53026232551
passed. Trial 497 used the same requested 6 ms phase as 496, two virtual
CPUs, the tablet321 base and a fresh prepared disk. Only the desktop
replay required the additional scheduler evidence for this first trial.

Android reported completion at 20.561 s, Home appeared at 24.434 s,
and focus arrived at 24.658 s. The drawer opened at 26.588 s, or
28.158 s including launch preparation. All 22 actions passed. There
were zero errors in the six retained DRM categories and no black frames
in audited previews. The recorder retained 260 frames and missed 11
over the whole tour. All 480 encoded frames of the scroll clip decoded.

| Missed swipe preview | Copy elapsed ms | Guest runnable delay ms |
| --- | ---: | ---: |
| 1834 | 34.602 | 33.956 |
| 1840 | 34.670 | 33.783 |
| 1846 | 33.781 | 33.081 |
| 1868 | 34.017 | 33.154 |
| 1874 | 33.877 | 33.204 |

All five gaps coincided with involuntary guest switches. Uninterrupted
samples peaked at 1.636 ms down and 1.299 ms up. Across 1124 commits
all 12 samples longer than 10 ms included a switch. Pi thread schedstat
samples covered roughly 65 to 202 s after launch. Maximum observed
run-delay increments were 4.642 and 3.846 ms for the two busy threads.
Host accounting is separate and is not synchronized per guest commit.

Compared with 496 the recorded down/up changes fell from 14/13 to
13/12, and median submission intervals were 43.622/43.813 ms.
Nine of 22 actions improved with a paired median slowdown of 17.4 ms.
Keep prefetch experimental. Investigate guest scheduling of the preview
work separately from the 32 ms median gap after flip return. A missing
preview does not establish a dropped physical frame. No iPad was used.

### Follow-up analysis of trial 497 scheduling

The retained commit and scheduler histories matched for all 1,124
commits. Of 635 samples with no guest switch, median copy time was
0.667 ms and none exceeded 10 ms. Of 489 samples with an involuntary
switch, median copy time was 0.962 ms and median recorded runnable
delay was 0.228 ms. All 12 copies over 10 ms were in the latter group.
The largest recorded runnable delay was 82.489 ms. A guest switch is
therefore associated with the long tail but most switched samples were
short. Scheduling changes need an A/B trial with the same capture and
full navigation checks before they can be considered an improvement.
These observations concern the instrumented VM preview path.

### VM copy priority experiment 498

A VM-only module temporarily set the current display copy worker to
nice -10 and restored its previous nice value after the copy. It used
the prefetch instrumentation from trial 497. The module SHA-256 was
f86c1b30a9f9704d8429992719a465dad8f99ea91475f8f0d3fb8f61800fb49e.
401 host tests passed across 25 suites. Trial 498 passed all 22 actions
and the desktop timing replay. It reached Android completion at
20.685 s and the drawer after 29.3152 s including launch preparation.
Trial 497 took 20.561 s and 28.158 s respectively.

The down swipe retained 14 changes and missed no previews, compared
with 13 changes and three missed previews in 497. The up swipe retained
13 changes and missed two previews, compared with 12 and two. Median
submission intervals remained roughly 44 ms in both directions.
Twelve of 22 action timings improved and the paired median changed by
-0.8 ms. One run per setting cannot establish a general improvement.
Changing a shared worker's priority can affect other work. The priority
experiment is opt-in, remains VM-only, and is not the default.

The earlier 497 module remains pinned in the runner. Reproducing 498
requires J72T_VM_EXPERIMENT_NICE=1 while building the prefetch variant,
and explicitly pinning the resulting digest in an isolated VM fixture.
Never use this option for a physical driver.

### VM copy priority repeat 499

A second independent experimental module build matched the 498 digest.
The repeat passed 22 navigation actions and its timing replay, with no
black captured frames. Android completion took 21.013 s and the prepared
runner reached the drawer in 28.973 s including 1.57 s preparation.
Trial 498 took 29.3152 s and trial 497 took 28.158 s.

The downward swipe retained 15 changes with one missed preview. The
return retained 13 changes with one missed preview. Long copy intervals
remained, with maxima 35.114 and 34.596 ms. Median submission intervals
were 43.936 and 43.681 ms. The two priority runs remain slower to reach
the drawer than the single baseline and retain 34-35 ms copy stalls.
Keep the option experimental. A controlled repeated baseline is needed
before attributing changed preview counts to priority. The observations
are from the VM and do not measure the physical iPad.

### Baseline VM scheduling repeat 500

A second run of the prefetch timing driver without the temporary nice
change passed 22 navigation actions and the offline timing replay.
Android boot completion took 20.876 s. The drawer opened in 28.8533 s
including preparation. The down swipe captured 15 changes with one
missed preview and the up swipe captured 13 with two missed. Maximum
copy intervals were 35.419 and 34.437 ms.

The previous baseline took 28.158 s and captured 13 and 12 changes.
The priority runs took 29.3152 and 28.973 s and captured 14/13 and
15/13. The second baseline overlaps the priority results in captured
changes. Median submission intervals stayed near 44 ms across all
four runs. These small samples do not show a clear priority benefit.
The default remains unchanged. Physical Android performance remains
unmeasured.

### Offline native probe archive recheck

The retained J72t-ADBE-probe-385.zip and J72t-ADBE-Binder-388.zip
passed ZIP CRC checks. Every file listed in each embedded SHA256SUMS
matched its archived contents. The adbe-buffers binary in both archives
and gralloc-ipc in 388 have ELF64 ARM64 headers. These checks establish
archive integrity and architecture only. They do not establish that
either binary works with the current physical kernel, SELinux policy,
driver or Android images. The iPad was unavailable for a native test.

### Physical graphics probe diagnostics 502

The private adbe-buffers probe now distinguishes unsupported descriptors,
allocation errors, invalid returned layouts and failure to open the
display card. Invalid layout reports include dimensions, format, plane
count, stride, size, offset and use flags. Existing ioctl errors continue
to report errno. Successful test behavior is unchanged.

Two independent ARM64 builds produced identical probe SHA-256
3bc6b57954f5134f436d0ab3cb4f08bada94d388818b80fc344bf4ded18b890d.
The allocator build passed the existing ABI and image checks. Both
gralloc-ipc and ipc-flip retained their pinned digests. The Orchard
probe runner accepts this exact diagnostic digest alongside the earlier
probe. The host suite passed 401 tests in 25 suites and the runner
passed bash syntax validation. This is improved failure evidence for a
future physical trial. The updated probe was not run on the iPad.

### ARM64 VM execution of diagnostic probe 503

The improved probe from 502 ran in a private ARM64 KVM guest with
tablet321 system and vendor images mounted read-only. The Binder
gralloc import probe and diagnostic buffer probe both returned zero.
The 128x128, 1233x48, 1233x128 and 1536x48 buffers imported.
Three full-screen framebuffers registered as XR24 and AR24 and were
released. The runner now accepts the original and diagnostic probe
digests. A one-byte modification was rejected before launching QEMU.
The runner passed bash syntax validation.

This guest uses virtual DRM. It does not reproduce the physical
PowerVR hardware, Android compositor service or the iPad's card
numbering. The native failure and physical Home screen remain unverified.

### Missing display diagnostic test 504

The private ARM64 VM first ran the improved probe without the card1
alias and required the new display-open diagnostic and a nonzero exit.
It then created the VM alias and passed the buffer import and
framebuffer checks. The earlier probe also passed with the updated
runner. The negative test is enabled only for the diagnostic probe
digest. These tests exercised virtual DRM. No physical display was
disconnected and the iPad was not tested.

### Tablet321 physical probe selection

The isolated Orchard ADBE probe runner now accepts the exact Tablet321
system and vendor image digests through the staged-tablet321 selection.
The allocator extracted from that vendor matched the pinned ADBE
allocator digest 56d08ffbb9427607b9da0586e6e608f5cda6abe6ea918780d2f1fd54d9e555cd.
The image hashes matched the existing Tablet321 package checks and the
runner passed shell syntax validation. The selection preserves the J72t
board, Apple driver, image ownership and digest checks. It does not
stage images or alter the iPad. The new physical path has not been
exercised on-device, so probe compatibility remains unverified.

### Tablet321 probe selection checks

Four host tests now exercise the Orchard runner before privileged
execution. They verify the Tablet321 ADBE selection, the private
mount, network and PID namespace arguments, rejection of an unsupported
probe selection, rejection of an unknown image selection and continued
support for the older staged ADBE pair. A stub replaces sudo and no
mounts or device changes occur. The complete host suite passed 405 tests
in 26 suites. These checks do not execute the privileged physical path
and do not establish that the images are staged on the iPad.

### Tablet321 staging binding check

The Orchard probe's Tablet321 image hashes and expected stage directory
now have a host test against h4-tablet-codec.py's actual package binding.
The check passed with the four existing selection tests. This confirms
that the runner and package builder name the same staged image pair.
It does not establish that either image is present on the iPad.

### Tablet321 two-core configuration audit

The package's pinned J72t tree describes two Apple Twister CPUs. Its
required boot arguments select nr_cpus=2 and j72t_return=420-dual.
The full Tablet321 offline audit passed with a new argument check.
Negative tests rejected a one-core value, the wrong recovery timer,
duplicate CPU or timer arguments, maxcpus and invalid text. The package
audit still verifies the device tree, images and manifest separately.
This confirms package configuration, not physical second-core startup
or a successful automatic return after every possible failure.

### PowerVR Android buffer source comparison

The local AOSP Mesa checkout is commit
1ab807486dbc8cd2a1bb6c10d2ebebc5e545faca. Its PowerVR
pvr_device.c advertises EXT_external_memory_dma_buf and accepts
VK_STRUCTURE_TYPE_IMPORT_MEMORY_FD_INFO_KHR in pvr_AllocateMemory.
The same source file contains no Android hardware-buffer import case.
The checkout's shared vk_android.c provides common Android buffer
property handling, and its lavapipe implementation recognizes the
Android import structure. These references identify potential integration
work but do not demonstrate that the common implementation can be
enabled for PowerVR without driver-specific lifetime, format and
synchronization handling.

This checkout has not been established as the exact source of the
PowerVR binary used in the physical trial. The earlier physical result
reported that Android hardware-buffer support and its properties entry
point were absent. Do not advertise the extension or select PowerVR
for Android composition based on this source inspection alone.

### Tablet321 PowerVR binary identity

Extracted /lib64/hw/vulkan.j72s.so from the verified Tablet321 vendor
image read-only. Its SHA-256 is
1e20bb676579bf027e6298a6afebb0c10bfd4d3f7c56bab565bc76737ecf604e
and ELF build ID is 0f63369eb7e9db38bd5e927f7dff5a501a601e1b.
Its embedded version reports Mesa 27.0.0-devel (git-7df85604e5).
The retained source excerpts under outputs/ipad5-android16/mesa-7df85604
carry the matching revision label. The PowerVR physical-device excerpt
advertises EXT_external_memory_dma_buf. Its device allocation excerpt
handles IMPORT_MEMORY_FD_INFO_KHR. These extracted snippets alone do
not establish their provenance or all build flags, and the embedded
version string is not a reproducible-build proof.

The separate AOSP Mesa checkout at commit 1ab807486dbc8cd2a1bb6c10d2ebebc5e545faca
is an older tree and should not be assumed to produce the installed
binary. The prior physical finding of absent Android hardware-buffer
support remains the relevant runtime evidence. No extension was enabled
and no device was modified.

### Isolated older Mesa PowerVR build feasibility

Built the PowerVR Vulkan driver from the local AOSP Mesa 25.0.0-devel
checkout 1ab807486dbc8cd2a1bb6c10d2ebebc5e545faca. Meson 1.3.2 and
development headers were extracted from Ubuntu packages into a private
workspace without installation. The configuration selected
imagination-experimental and disabled Gallium, window-system platforms,
OpenGL, EGL and LLVM. Ninja completed all 556 build steps after the
isolated include and library paths were supplied.

The output is an x86-64 Linux shared object, SHA-256
3f83187991a1925a462a5b7ccaef340d9189199a43511ed7db44907ed84fb4cb.
The build tree is /home/j72build/android16/private-0e82d1c5/mesa-linux-experiment2.
No GPU runtime test was performed. This proves the older source can
build in an isolated host environment. It is not an ARM64 Android driver,
does not reproduce the packaged Mesa 27 development binary, and cannot
be installed on the iPad. The source checkout remained unchanged.

### Experimental Android ARM64 Mesa 25 PowerVR build

The MSI's Android NDK 27.2 ARM64 sysroot was copied to an isolated
desktop workspace. Its transfer archive SHA-256 matched on both
machines. An Android API 35 cross configuration of the local Mesa
25.0.0-devel checkout 1ab807486dbc8cd2a1bb6c10d2ebebc5e545faca
compiled all 576 Ninja steps, including the PowerVR Vulkan and Rogue
libraries. The build used the AOSP Clang r547379, Android stub option
and the existing Android libdrm library for linkage. The Mesa source
checkout remained unchanged.

After stripping debug information both outputs were AArch64 ELF files
with 16 KiB LOAD alignment. The Vulkan library SHA-256 is
987335ac4226df0bb8e474096e6ea22b1a69e53a016a79b3ac5bf9654104b457.
The Rogue library SHA-256 is
b0fed1a93a6e721ccc466f91ba6473a09b0e4bfbe2eed6662eee0d4069594ca7.
The Vulkan library exports the ICD entry point but no HMI Android HAL
object. It depends on the separate Rogue library and other Android
libraries. These are experimental build outputs, not a replacement for
the packaged driver. Android HAL loading, Android hardware-buffer
support, kernel compatibility, runtime behavior and the iPad display
remain unverified. No image or device was modified.

### Experimental PowerVR Android HAL bridge 516

The separately built Mesa 25 PowerVR ICD had no Android HMI object.
A private experimental bridge now exports the 248-byte HMI module and
delegates Vulkan instance entry points to the ICD. It does not add
Android hardware-buffer support or change the packaged driver. A host
unit test covered invalid device names, missing ICD entry points, open,
module fields and close.

The bridge and smoke executable were cross-built twice with identical
digests. The ARM64 bridge has 16 KiB LOAD alignment and SHA-256
363230325bdc9c183430d5293ba447ba4088d016cc63b528a5e49d0828814e70.
An isolated ARM64 Android VM loaded the bridge with the two experimental
Mesa libraries under Android graphics credentials. It opened the HAL,
enumerated six instance extensions, closed successfully and returned
zero. The existing Binder graphics tests in that guest also passed.
The first host parser rejected the extra credential record despite a
zero guest status. A separate private test runner then explicitly
validated that record and the HAL result.

The guest has virtual DRM and no PowerVR GPU. No Vulkan device or
frame was created. The bridge uses Mesa 25 with Android API 35 stubs,
while Tablet321 uses Mesa 27 development and Android 16. HAL linkage,
hardware-buffer import, kernel compatibility and graphics rendering on
the iPad remain unverified. Do not install this experimental build.

### Experimental HAL instance lifecycle 518

The private Android ARM64 guest loaded the experimental Mesa 25 bridge,
created a Vulkan 1.0 instance through its Android HAL, queried
vkEnumeratePhysicalDevices and vkDestroyInstance, observed zero
physical GPUs with VK_SUCCESS, destroyed the instance and closed the
HAL. The retained Binder buffer checks also passed. The probe executable
SHA-256 is 1bdaf53b1721dfc219714e825f6c749b49b0ceedf5e14b916092f180eb011337.
The host bridge unit test passed again.

This validates a no-GPU Android loader and instance lifecycle in the
private guest. It does not exercise physical PowerVR enumeration, GPU
rendering, hardware-buffer imports, compositor integration or iPad
boot. The experimental Mesa 25 libraries remain uninstalled.

### Experimental PowerVR AHB import path 519

A patch against the local Mesa 25 checkout adds a prototype Android
hardware-buffer import branch to the PowerVR memory allocator. It
obtains the borrowed DMA-buffer descriptor, uses the existing PowerVR
FD import path, avoids closing that borrowed descriptor, retains the
AHardwareBuffer after import and releases the reference with the Vulkan
memory. Conflicting FD and hardware-buffer imports and missing handles
are rejected. The extension remains unadvertised.

The patch applied cleanly to the pinned source. An isolated Android
ARM64 build completed 576 steps, and a separate Linux x86-64 build
completed 556 steps. The stripped Android ICD has SHA-256
0af9f82058aa36d2c0a1d59f29fb4e63221e759c29e584d8616d6ce69a623130
and 16 KiB LOAD alignment. The private ARM64 VM loaded it through the
experimental HAL, completed the no-GPU instance lifecycle and passed
the retained Binder tests.

The VM did not execute the new AHB import branch because it has no
PowerVR device. Buffer properties, formats, dedicated allocations,
export, synchronization, zero-size handling, real GPU access and
physical kernel compatibility are incomplete or unverified. Mesa 25
also differs from the packaged Mesa 27 development driver. The
prototype is not suitable for installation or extension advertisement.

### Simulated PowerVR AHB ownership tests 520

A host fixture now extracts the actual patched Mesa 25 free_memory and
pvr_AllocateMemory functions and runs them with a simulated winsys and
Android buffer references. The test passed with address and undefined
behavior sanitizers. It covered successful borrowed-FD import and
release, import failure, undersized backing storage, heap exhaustion,
missing buffer and descriptor, conflicting FD and AHB inputs, and the
separate Vulkan-owned FD close path. The borrowed descriptor remained
open and the AHB reference count returned to its initial value in the
tested cases.

The script verifies the source revision, copies the two source files to
a temporary directory and applies the patch there. The original Mesa
checkout remains unchanged. This test does not run the real DRM winsys,
Android framework, format negotiation, synchronization or a GPU, and
the extension remains disabled.

### AHB prototype overflow and duplicate-input handling 521

The simulated winsys test identified that aligning a near-UINT64_MAX
import size could wrap before the backing-store size comparison. The
experimental allocator now rejects a size that cannot be aligned
without overflow, before calling the winsys. It also rejects repeated
Android hardware-buffer import structures. Tests exercise the actual
patched functions and verify that these failures do not call the
winsys, close the borrowed descriptor or retain the buffer. The
address and undefined-behavior sanitizer fixture passed.

The modified Android ARM64 ICD rebuilt and has stripped SHA-256
0ee4ae28341b6a7aaac710bffd7d360b8a0202d7f5c1e07da7e9aba3ab117aa3.
It loaded in the no-PowerVR Android VM, completed the HAL instance
lifecycle and passed the retained Binder checks. The actual AHB
import branch remains untested on a real winsys or GPU. Buffer property
and format validation, synchronization and the Android extension are
still incomplete. Do not install the prototype.

### AHB allocation size validation prototype 522

The experimental PowerVR import obtains the backing descriptor's size
with lseek, as the Mesa Android buffer-properties path does, and rejects
a nonpositive size or a requested allocation size that differs before
calling the winsys or retaining the buffer. This addresses the Vulkan
import size requirement for the prototype's descriptor path. It does
not implement or advertise the properties extension.

The actual patched allocator passed simulated-winsys tests with
sanitizers for an exact size, smaller and larger mismatches, an
unseekable descriptor, duplicate inputs, overflow, cleanup and existing
FD ownership cases. A separate overflow test still exercises the raw
FD path after the added AHB check. The ARM64 ICD rebuilt with stripped
SHA-256 51798963be908dfe3eb62f2a41d5fe6246d32bdb50d41b82d6d2b157eb76cfef
and 16 KiB LOAD alignment. The private Android VM loaded it and passed
the no-GPU HAL lifecycle and Binder tests.

No actual AHB import was performed on a real PowerVR winsys. Android
buffer format, usage, memory type, dedicated allocation, export and
synchronization requirements remain incomplete or unverified. The
extension remains disabled and the build is not suitable for installation.

### AHB memory-type guard 523

The local Mesa 25 PowerVR physical device defines one memory type.
Its common Android buffer-properties implementation reports all
device memory types as eligible. The experimental import now rejects
a memoryTypeIndex outside that reported range before reading the
buffer descriptor or importing its FD.

The simulated-winsys sanitizer test passed for index zero and rejected
index one and UINT32_MAX without importing the descriptor or retaining
the buffer. The existing size, ownership, overflow and cleanup tests
passed. The ARM64 ICD rebuilt with stripped SHA-256
e8e9db49ccc5eb22dd914af28419dbecda12487c33d2c6bfc1879c42ad54973b.
The private no-GPU Android VM loaded it and passed the HAL instance and
Binder checks.

The memory-type guard reflects the common Mesa 25 properties behavior.
The AHB properties extension is not exposed, and no physical GPU import,
format, usage or synchronization support is demonstrated.

### AHB non-image import guard 524

The experimental import now checks Android buffer format and usage
when the allocation has no dedicated image. It requires a BLOB with
GPU_DATA_BUFFER usage and rejects repeated dedicated-allocation
structures. The simulated-winsys sanitizer test rejected a non-BLOB,
missing usage and duplicate dedicated structures before importing.
It also exercised the distinct dedicated-image path and retained all
earlier size, ownership and cleanup checks.

The ARM64 ICD rebuilt with stripped SHA-256
6eee3ff6056175ae484510659d94f49464ea18d9eb71980cff9a7af16fe202a4.
The no-GPU Android VM loaded it and passed the HAL instance and Binder
checks. This adds only the non-image format and usage gate. Dedicated
image dimensions, format and usage compatibility, image layouts,
synchronization, export, AHB properties and actual PowerVR imports
remain incomplete or unverified. The extension stays disabled and the
prototype must not be installed.

### AHB dedicated-image dimension and usage checks 525

The experimental PowerVR import now checks a dedicated image's width,
height and array-layer count against the Android buffer description.
It also requires at least one of the GPU framebuffer, sampled-image or
data-buffer usage bits. The existing non-image BLOB rule remains.
Simulated-winsys sanitizer tests rejected mismatched dimensions and
layers and absent GPU usage before importing. A matching image-shaped
fixture passed. These tests use a synthetic image object, not a real
Vulkan image or GPU.

The modified ARM64 ICD rebuilt with stripped SHA-256
9bedaca22cb6a6bec0dde590b6da3bd63f92670236449df7aa5e637705998106.
The private no-PowerVR Android VM loaded it and passed the existing
HAL instance and Binder checks. Image format equivalence, detailed
usage equivalence, layout, synchronization, export and hardware
execution remain incomplete or unverified. The Android hardware-buffer
extension is still disabled. Do not install this prototype.

### Experimental AHB known-format compatibility check 526

For dedicated images, the Mesa 25 prototype now compares a known
Android buffer format mapped by vk_ahb_format_to_image_format against
the image's Vulkan format. The check rejects a mismatch when both
formats are defined. If either is undefined, the prototype does not
establish format compatibility. External and implementation-defined
formats remain unverified.

The actual patched allocator passed simulated-winsys sanitizer tests
for matching and mismatched known formats and the undefined paths.
The mapping function was mocked in the host fixture. The ARM64 ICD
rebuilt with stripped SHA-256
834f378e7e6d4015f80887adec51a6c2acb386db93e7ce01021c6f6c7b798665
and passed the private no-GPU Android HAL lifecycle and Binder checks.
That guest did not import a hardware buffer or render a frame. This is
not complete format, layout, feature or usage validation. The extension
remains disabled and the prototype is not suitable for installation.

### Experimental AHB image usage equivalence 527

The experimental dedicated-image import checks Android buffer usage
against Mesa 25's vk_image_usage_to_ahb_usage mapping when the image
requests a mapped use or creation flag. This covers sampled and input
attachments, color and depth-stencil attachments, storage, cube and
protected flags. When none of those flags is present, the prototype
keeps the separate at-least-one-GPU-usage check instead of applying
the helper's sampled-image fallback.

The simulated-winsys sanitizer fixture rejected missing requested
usage and creation flags and accepted the matching combination.
The mapping helper was mocked in the host test. The ARM64 ICD rebuilt
with stripped SHA-256
c03b14359417acbe3d6905ffe18b00364797066dc9d7040c3480a11731f9b956.
The private no-GPU Android VM loaded it and passed the HAL instance and
Binder checks. No actual hardware buffer was imported by a PowerVR
device. Unknown formats, image layout, synchronization, export,
extension properties and the physical iPad remain unverified. The
extension remains disabled and the prototype must not be installed.

### Experimental Android BGRA mapping 528

The older Mesa 25 common Android mapping returned VK_FORMAT_UNDEFINED
for Android format 5, HAL_PIXEL_FORMAT_BGRA_8888. The retained newer
Mesa 27 source excerpt maps AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM to
VK_FORMAT_B8G8R8A8_UNORM. The Mesa 25 Android stub and the AOSP graphics
header both identify that format as 5. The experimental patch adds
the corresponding case to Mesa 25's common mapping function.

A host test extracts the actual patched Mesa functions and NDK
constants, checks RGBA, RGBX, BGRA, unknown and BLOB mappings, and
checks several image usage mappings. The patched PowerVR allocator's
simulated-winsys sanitizer fixture passed a BGRA match and rejected a
BGRA/RGBA mismatch. The ARM64 ICD and its Rogue dependency rebuilt,
with stripped SHA-256 values
7a1465c80d6de3721d43d48570a0cd219269656a11c6c68c888f5ea55141e8e4
and 70dcfb30244c33b1cec6d21d52fb2dbcbcf9dc24b19ddd4a896747c278cf9a12.
The private Android VM loaded both and passed the no-GPU HAL and Binder
checks.

No GPU imported or rendered a BGRA buffer in these tests. The newer
Mesa excerpt's provenance and complete build are not verified. AHB
extension properties, features, modifiers, synchronization, real
PowerVR compatibility and physical presentation remain unverified.
The extension is disabled and the prototype must not be installed.

### AHB properties error handling prototype 529

The experimental Mesa Android buffer-properties routine now rejects
missing buffers or handles, invalid or unseekable descriptors and
nonpositive backing sizes. It rejects zero or more than 32 reported
memory types and constructs the full 32-bit mask without an undefined
32-bit shift. These checks happen before returning allocation size and
memory type bits. The existing common format-property path remains.

Host sanitizer tests exercise the actual patched properties function
with mocked Android buffers and memory-property dispatch. They cover
valid sizes, one and 32 memory types, zero and 33 types, missing handles,
invalid and unseekable descriptors, empty storage, format-property
copying and format-query failures. The format helper itself is mocked.
The ARM64 ICD and Rogue libraries rebuilt, loaded in the no-PowerVR
guest and passed the existing HAL instance and Binder checks. The
guest did not call the AHB properties entry point on a real GPU.

These changes do not enable the Android hardware-buffer extension.
Real driver capability queries, format features, memory types, image
layouts and GPU synchronization remain unverified. Do not install the
prototype.

### Experimental return of imported Android buffers 530

The Mesa 25 PowerVR prototype now contains a
GetMemoryAndroidHardwareBufferANDROID implementation for memory imported
from an Android hardware buffer. It returns the same buffer and acquires
a reference. A simulated-winsys sanitizer test verified identity,
reference retention and release, missing inputs and rejection of memory
that was not imported from an Android buffer.

The ARM64 ICD rebuilt with stripped SHA-256
ba37167a66dd677c9ea24c25c9a3310c6899d3fb550ed7c34ce71d1ac9a08a80.
The no-GPU Android VM loaded it and passed the HAL instance and Binder
checks. The buffer return function was not exercised by that guest.
Exporting other Vulkan allocations, image layout, capability reporting,
synchronization and real GPU imports remain incomplete or unverified.
The AHB extension remains disabled and this prototype must not be
installed on the iPad.

### Experimental AHB export and bind gates 532

The prototype now records whether AHB export was requested and whether
a dedicated image has been bound. Returning the buffer requires export
permission and, for a dedicated image, successful binding. The
experimental image binding path rejects a different image or nonzero
offset and marks bindings only after the complete batch succeeds.

The sanitizer fixture exercises the actual patched allocator, buffer
return and image bind functions with a simulated winsys. It covered
non-exportable memory, return before binding, wrong image and offset,
successful bind and return, and a two-image bind with failure and
rollback. It also retained BLOB export, imported-buffer identity,
reference, overflow, format and property checks. The mapping test
passed against the patched common Mesa helper.

The ARM64 ICD rebuilt with stripped SHA-256
a73ae39231f72b9c9a82043d6d66b372d45200447705e8eb96ae0769342f8085.
The private Android guest loaded it and passed the no-GPU HAL lifecycle
and Binder checks. This does not exercise a real PowerVR bind or image
export. Dedicated-image allocation/export, format features, modifiers,
synchronization and physical presentation remain incomplete or
unverified. The extension stays disabled and must not be installed.

### Experimental AHB BLOB export allocation 531

The Mesa 25 prototype can allocate an Android BLOB through the common
Mesa helper for an AHB-exportable Vulkan buffer allocation and retain
it through the existing import path. It rejects dedicated-image export
allocation, incompatible FD import and oversized BLOB requests, and
returns an error for zero-sized allocations instead of asserting.
Controlled tests cover allocation, buffer return, imported-buffer
re-export, failure cleanup and rounded backing storage. These tests use
mocked Android allocation and a simulated winsys. The ARM64 driver
rebuilt and the no-GPU Android guest passed the HAL and Binder checks.
No real AHB allocation or export was exercised on Android hardware.

### Experimental AHB dedicated-image export 533

The Mesa 25 prototype now allows the Vulkan zero-allocation-size form
for a dedicated image requested for Android buffer export. It asks the
common Mesa helper to allocate the Android buffer and validates that the
imported backing is large enough for the PowerVR image requirement.
It retains the earlier requirement that the image bind succeeds before
the buffer is returned. Zero-sized non-image allocations still fail
gracefully in this prototype.

The experimental common mapping now converts VK_FORMAT_B8G8R8A8_UNORM
back to Android BGRA format 5, complementing the earlier import
mapping. Tests of Mesa's actual mapping functions passed in both
directions. The simulated-winsys sanitizer test covered a dedicated
BGRA image export, return before and after bind, too-small backing and
zero image requirement, along with the existing import and BLOB tests.
Android allocation, buffer metadata and the GPU were mocked.

The ARM64 ICD rebuilt with stripped SHA-256
87c969d3fdd348a7d4189dbf50e1b5677063467221078ea04f7a56c747541a15.
The private no-GPU Android guest loaded it and passed the HAL lifecycle
and Binder checks. No real dedicated AHB was allocated, bound or
rendered. AHB layout, modifiers, feature reporting, synchronization,
physical kernel compatibility and iPad presentation remain unverified.
The extension stays disabled and the prototype must not be installed.

### Experimental AHB linear image layout validation 534

For dedicated Android images the prototype now queries gralloc buffer
metadata before importing memory. Its initial supported path accepts a
single linear plane for RGBA, RGBX or BGRA, with the expected DRM
fourcc, zero offset and a row stride matching the PowerVR image's
first mip level. It also requires one mip level, one layer and one
sample. Other layouts are rejected in this prototype until their
handling is implemented.

The sanitizer fixture exercises the actual patched allocation function
with mocked gralloc metadata. It covered gralloc creation and query
failures, wrong plane count, modifier, fourcc, offset and stride, as
well as incompatible image layout, mip count and sample count. Matching
mocked metadata passed. Existing AHB ownership, image bind, export,
property and format tests also passed.

The Android ARM64 ICD rebuilt with stripped SHA-256
4f7e83bc381cf23ce480808181c3a0888abe2c3a2cae4979afab26006f46a2b7.
It loaded in the no-PowerVR guest and passed the HAL lifecycle and
Binder checks. The guest did not execute this import branch. Gralloc
metadata, actual DMA-BUF contents, color semantics, GPU rendering,
nonlinear or multiplane images and physical iPad compatibility remain
unverified. The extension stays disabled and must not be installed.

### FAT32 trial on a copy of the boot files, 2026-12-27

The Pi read the GPT header and active boot files from the live iPad.
The test populated a fresh 512 MiB FAT32 loop volume in RAM with the
58 active files. It used 4096-byte sectors, one sector per cluster,
eight reserved sectors and two FATs. The test ran as an unprivileged
user inside a private mount namespace. Original cluster locations,
free space contents and flash behavior were outside the test.

Orchard read all 14 existing entries. Four simulated fsync errors and
one injected failure after entry publication each restored the file
and directory inventory. A successful write exposed the complete
15th entry, preserved Omarchy as the default and passed byte comparison
through Orchard's extent reader. A duplicate publish failed without
changing the inventory. The unmounted filesystem passed fsck.fat -n.
These are handled errors. Abrupt power loss and the physical launch
remain untested. The writer has no live installation command.

### Physical J72t launch preflight on 2026-12-27

#### Follow-up image staging and timer controls

The subsequent live run published separate read-only system and
vendor images on the tablet's Omarchy root. Only eight 64 KiB system
blocks changed. The vendor patch was empty and the vendor copy has
its own inode. Both passed digest and ext4 checks. The filesystem
tool warned about a last-write time less than a day in the future.
A second live preflight verified the files on the iPad, all 14 existing
entries, the modeled extra entry and the unchanged boot session.
No launch kernel or menu entry was installed.

The one-core renewal check used a word match that could match the
prefix of the dual timer argument. Its independent CPU check previously
blocked two-core operation. The client now checks unique complete
arguments and matching CPU masks before both queries. Thirteen fixture
tests passed on the desktop and Pi. The temporary Pi helper was updated
with a backup. The active DFU service still invokes Orchard directly.
No real Android renewal, reboot or dual-core selection occurred.

#### Initial read-only pass

The new launch package passed embedded kernel configuration and
Orchard parser checks. The previous single-core H4 profile also passed.
A damaged listing, truncated stream, extra byte and modified kernel
were rejected before live inventory checks. Twelve RAM boot unit tests
passed.

The Pi checked the launch pair and archive. On the running tablet
the original boot FDT and live memory properties agreed, including
the 18 MiB NVMe HMB reservation outside RAM and the PCIe link to it.
Both CPUs were possible and online. Namespace layout, partition start
and size and the private filesystem binding matched. Boot space was
185 MiB free and root space was 44 GiB free. The new stage was absent.

The reader validated 14 installed entries and an additional in-memory
candidate. The modeled default remained Omarchy. Wrong board, absent
root and missing payload checks failed as expected. The boot session
identity was unchanged. The images stayed on the Pi. This did not
test actual FAT placement, hardware startup, panel output or recovery.

### Physical PRIME lifetime check on 2026-12-27

With the original Omarchy driver active, two unprivileged processes
on the J72t exchanged twelve batches per run. Each included one
1536 × 48 buffer and three 1536 × 2048 buffers. The allocating process
closed its references before the receiver imported each buffer.
The receiver closed the incoming descriptor before re-exporting
and comparing every pixel. Both processes checked their descriptor
counts after every batch.

Two control runs and one strict run of the final probe verified
144 transfers and 108 XR24 registrations. All 108 AR24 registrations
returned EINVAL. The strict test failed as intended. A separate
negative test with a deliberately incorrect expected pixel pattern
failed on the first block. No display mode or plane was changed.
The result narrows the format issue on the original kernel. It does
not establish the cause of the earlier Android import failures or
verify the replacement H4 driver on hardware.

### ARM64 KVM responsiveness

#### Offline launch package on 2026-12-27

The desktop and ARM64 host each reproduced the system image with
two-fps startup dots and early GL preload from the physical ADBE pair.
They reproduced the same trial listing, including its new recovery
archive. The physical vendor digest remained unchanged. Both ext4
checks passed on each host with a last-write time warning of less
than a day. Negative image and preinit checks and 17 CPU and timer
cases passed on each. Desktop fixtures also covered cleanup, dispatch,
USB timing and panel rows.

Run 104 booted that system image directly in KVM. Virtual input,
launcher and display configuration, temporary Home overlay, larger
blank data, missing Bluetooth HCI and other VM device changes still
apply in the disposable guest. The packaged graphics drivers remained
in use. First stage appeared at 2.397 s, Android completion at 20.183 s,
Launcher3 at 25.211 s and visible AR24 Home at 25.428 s. The first
drawer change took 34.6 ms and major change 348.3 ms. Settings matched
at 4223.6 ms and 1752.8 ms. Navigation, ART, overlay and exit checks
passed. This does not prove startup timing on the iPad.

Run 105 repeated the same profile. Android completion was observed
at 20.277 s and Home at 26.808 s. The first major drawer change took
216.4 ms. Settings matched at 4032.2 ms and 2044.7 ms. Navigation,
ART, overlay and exit checks passed again.

The first desktop recovery test returned before the intended fault
and failed the display and data-attachment milestones. The H4 preview
module requires a dedicated no-map window, which the failure guest
had omitted. The harness now supplies the same 1 MiB reservation at
0x90000000 for the pinned H4 preview module in packaged dual-service
failure tests. The virtual NVMe HMB reservation was unchanged.
The rerun saw display initialization and armed recovery at 4.220 s,
failed data attachment at 29.270 s, return announcement at 32.290 s
and Orchard kernel and init at 34.248 s. This covers an injected
pre-dispatch failure in emulation. Physical storage, USB reconnection
and the installed Omarchy desktop remain outside the test.

#### Packaged H4 conversion driver comparison on 2026-12-27

Runs 102–103 repeated the direct profile with the SWIZZLE CPU driver
in place of packaged pastel in the guest. The system image retained
the run 101 digest. The test verified the replacement bytes and label,
the remaining protected graphics binaries, compiled policy and vendor
properties. The unmodified source vendor image retained its digest.
A separate guard test rejected the all-client queue driver, a symlink
and an incorrect size without mutating the copy.

| Run | Driver | Boot property | Visible Home | First drawer change | Settings first / repeat |
| --- | --- | ---: | ---: | ---: | ---: |
| 99 | Packaged | 20.537 s | 30.676 s | 194.2 ms | 3525.7 / 2377.9 ms |
| 100 | Packaged | 20.352 s | 26.716 s | 91.2 ms | 4197.0 / 1428.0 ms |
| 101 | Packaged | 20.317 s | 26.396 s | 77.4 ms | 4281.8 / 1374.6 ms |
| 102 | SWIZZLE | 20.180 s | 26.079 s | 167.7 ms | 4275.7 / 2775.5 ms |
| 103 | SWIZZLE | 20.256 s | 26.054 s | 116.6 ms | 4247.7 / 1406.2 ms |

Both experimental guests passed the launcher frame, navigation,
Settings ART, overlay and exit checks. Settings times measure a
matched screen after simulated taps. Neither the small timing sample
nor the isolated conversion benchmark establishes improved interaction
latency. This library also changes queues and JIT behavior. It remains
opt-in for KVM. No boot files were changed on the iPad.

#### Packaged H4 handoff timing on 2026-12-27

The packaged Settings APK matched the guarded build's platform
certificate and FallbackHome style ID. Building the temporary Home
overlay from each produced identical signed bytes. These runs kept
the packaged Settings APK, the packaged graphics drivers and the
virtual device adaptations from runs 95–96. All enabled the temporary
background overlay in the guest.

| Run | First stage | Boot property | Launcher3 activity time | Visible Home |
| --- | ---: | ---: | ---: | ---: |
| 97 | 4.321 s | 22.766 s | 8317 ms | 32.863 s |
| 98 | 4.374 s | 22.498 s | 4952 ms | 29.011 s |
| 99 | 2.459 s | 20.537 s | 8443 ms | 30.676 s |
| 100 | 2.750 s | 20.352 s | 5530 ms | 26.716 s |
| 101 | 2.403 s | 20.317 s | 5234 ms | 26.396 s |

For 99–101 a separate private initrd removed the two-second sleep
after cleanup and before exec of Android init. Comparing all 66
archive members confirmed identical modes and just that one line
removed from preinit. The USB and failure delays were unchanged.
The direct variant passed 17 CPU and timer cases, 8 simulated cleanup
and init dispatch outcomes and the panel and recovery fixtures.
The separate desktop failure guest reported data attachment failure
at 31.279 s, return announcement at 34.282 s and Orchard init by
36.317 s. This checks recovery before dispatch. It does not test
the physical display or physical storage handoff.

All five runs verified the app drawer, Home, Settings, overlay,
prebuilt ART and final guest exit scan. Runs 97 and 99 missed the
strict 30-second threshold. This sample demonstrates an earlier
first stage without establishing consistent launcher timing.
Run 101 had its first visible drawer change at 77.4 ms and a major
change at 364.4 ms. Settings matched the expected screen at 4281.8 ms
on first launch and 1374.6 ms on repeat. These measurements use
synthetic input and a virtual screen, separate from the physical
buffer tests.

#### Packaged H4 Android userspace in KVM on 2026-12-27

Run 91 retained both packaged Android images. The virtual board
supplied PCI, NVMe, VKMS and touch and omitted physical USB tracing.
The display showed the Android wordmark, then the lock screen with
a low storage notification. The guest slept and a virtual wake and
swipe exposed Launcher3. A frame was captured manually. The automated
observer missed the launcher event, and the exit scan found a Bluetooth
fatal signal. This run was incomplete. The VM lacks Bluetooth HCI.

Run 92 stopped before launch because the template progress markers
interrupted the expected restore sequence. The stager now preserves
those markers around the background restore and waits for both the
restore and verification before attaching images.

Runs 93–96 used the packaged CPU and service checks and the ADBE
graphics binaries. Virtual input, Home and display overlays and
timing diagnostics were added to the guest vendor copy. The VM
omitted Bluetooth declarations and used blank 768 MiB temporary data.
The physical pair and installed boot files were unchanged.

| Run | System change | Boot property | Home frame |
| --- | --- | ---: | ---: |
| 93 | None | 26.843 s | 32.830 s |
| 94 | Two fps boot dots | 22.234 s | 31.792 s |
| 95 | Dots and early GL request | 22.487 s | 29.104 s |
| 96 | Repeat of 95 | 22.729 s | 32.876 s |

The shell wrapper changed during run 93, so the report was rerun
on its saved log after the exit scan. Launch and report now parse
together. Runs 95 and 96 verified unchanged Vulkan, allocator,
composer, vendor properties and compiled policy digests. A desktop
rebuild matched their system SHA-256
`65f9956e2abb3115c7c4b9b95f9e715f8208dd1bc3b1522aaf0e567104bc2f91`.
Android reported Launcher3 activity durations of 5971 and 8475 ms
respectively. Boot completion varied by 242 ms but the observed Home
frame varied by 3772 ms. The sub-30-second result remains inconsistent.
These tests provide no physical panel or radio evidence.

#### Offline H4 dual package on 2026-12-27

The private package starts from the verified one-core H4 files and
retains the physical system and vendor bindings, J72t tree and Orchard
return contents. It selects the two-core service kernel and arguments.
Preinit loads the return image before checking possible and online CPUs
and the positive remaining timer value. Independent final builds matched
the listing digest `50f358ec249d32359078fc77f4209cf8df00e51a4603b279a51def665fd78d1c`.

The packaged ARM64 shell passed 17 CPU and timer cases. Three negative
checks rejected a modified script and incorrect system or vendor pins.
The USB, storage cleanup and panel checkpoint tests passed. Run 89
stopped at the old preinit allowlist. Run 90 accepted the pinned new
script only with the expected ADBE pair. It used synthetic PCI, NVMe
and VKMS and injected a data attachment failure into the guest copy.
The packaged CPU and timer checks were preserved. The guest observed
armed recovery at 4.212 s, the failure at 30.248 s, return announcement
at 33.253 s and Orchard kernel and init by 39.629 s. The harness did
not reach Android UI in this failure test. No physical installation,
CPU handoff or recovery was attempted.

#### Dual H4 service kernel on 2026-12-27

The private build combined the J72t H4 plane, USB service kernel,
21 verified firmware files, CPU stop and kill symbols and the 420-dual
timer. The original one-CPU image and installed selector were unchanged.
The compressed candidate SHA-256 was
`7325b5681056368d4bbca65af459992f832ad65a77fd30cc8516c45f9393c0b1`.

The recovery harness rejected an unrelated development image because
its filesystem size did not match. With the bound USB trial pair, run
81 confirmed two CPUs and the service timer. Data attachment was
deliberately failed at 28.963 s. The guest announced return at
31.967 s and reached the Orchard kernel at 33.219 s and init at 34.415 s.

Run 82 exercised expiry with the original USB trial userspace.
Android reached second stage at 30.797 s. The virtual GPU was
unavailable to its Vulkan RenderEngine. The log captured repeated
initialization aborts, SurfaceFlinger termination at 119.204 s and
Zygote termination at 128.385 s. This was a failed Android startup.
A second monitor covering the active printk region captured the
deadline request around 420 s. The original observer recorded the
Orchard kernel at 421.626 s and Orchard init at 422.738 s.

The original automated run was incomplete. The Android banner rolled
out of the ring and its observer missed the request. The independent
capture showed stale bytes immediately after the request text.
The updated parser retains the original ring position and checks
the printk prefix without requiring a trailing NUL. It passed replay
of the captured request and a simulated banner overwrite.

Run 85 repeated the full expiry trial with the corrected observer.
Both CPUs, the dual service timer, armed recovery, both Android init
stages and SELinux enforcement were observed. The recovery guest
again lost Zygote and SurfaceFlinger at 121.944 s. The observer
captured the return request at 421.360 s and found the Orchard
kernel and init by 423.612 s. The harness exited successfully after
the host deadline stopped QEMU. This verifies the recovery path
only. Android did not finish booting in this recovery guest.

Separate Pi KVM tests used that same kernel with the portrait H4
Android userspace, simulated display, relay software driver and
the run 76 settings. Both confirmed two CPUs, the dual service timer,
armed recovery, SELinux enforcement, overlay status, ART readback,
two Settings round trips and a complete exit scan.

| Run | Boot property | Launcher frame | First Settings list | Repeat list |
| --- | ---: | ---: | ---: | ---: |
| 83 | 20.934 s | 27.081 s | 4.265 s | 1.697 s |
| 84 | 21.291 s | 27.210 s | 4.255 s | 2.270 s |

Run 84 also passed five drawer and navigation round trips and three
swipe round trips. Median Home latency was 98.3 ms to first commit,
345.5 ms to navigation feedback and 931.1 ms to main content change.
Back took 106.8, 489.2 and 704.5 ms respectively. The longer input
sequence ran after the measured Home frame. The Pi guests exited
before timer expiry. Neither virtual platform verifies hardware
scanout, Apple CPU shutdown or a working Omarchy desktop after return.

#### Matching the recovery trial CPU count on 2026-12-27

Run 78 stopped before launch because the virtual button check only
accepted two cores. The portrait profile now supports that button
with one core and still verifies the same GPIO driver. Run 79 used
the run 76–77 settings plus `J72T_VM_SINGLE_CPU=1`. The kernel
reported one processor at 0.455 s. The original preinit CPU check
remained in place. Both Settings round trips, the drawer, Home, ART,
overlay, system log size and exit scan passed. The timing test failed.

| Observed milestone | One virtual CPU | Two virtual CPUs, runs 76–77 |
| --- | ---: | ---: |
| First stage | 3.132 s | 2.414–2.597 s |
| SurfaceFlinger | 8.010 s | 7.183–7.469 s |
| Android boot complete | 30.299 s | 20.838–21.233 s |
| Launcher frame | 40.796 s | 26.489–27.184 s |
| Settings list on first tap | 7.079 s | 4.386–5.066 s |
| Settings list on repeat tap | 4.219 s | 2.536–2.719 s |

The largest startup gap developed after SurfaceFlinger started.
Android reported an 8698 ms Launcher3 activity time on one core.
A single run cannot predict physical Apple A9 timings. The VM uses
synthetic storage and display devices and omits the physical return
timer. No physical boot settings were changed.

#### Temporary Home and log retention on 2026-12-27

The portrait H4 KVM trials used 1536 × 2048, 2 GiB RAM, two virtual
CPUs, early GL, split host affinity, precompiled Settings and the
per-instance SwiftShader queues with semaphore relay. Two independent
builds of the single-style Settings overlay matched byte for byte.
It requests an opaque background for temporary Home. A captured
Launcher3 frame still showed the regular wallpaper and dock.

| Run | Boot property (s) | Launcher frame (s) | System log | Exit check |
| --- | ---: | ---: | --- | --- |
| 74 | 20.790 | 26.751 | Default | Incomplete |
| 75 | 21.146 | 27.152 | Default | Incomplete |
| 76 | 20.838 | 26.489 | 4 MiB | Passed |
| 77 | 21.233 | 27.184 | 4 MiB | Passed |

Runs 74 and 75 lacked retained ActivityManager evidence at exit.
The cause of the missing records remains unconfirmed. Runs 76 and 77
read back the increased system buffer size at 7.396 and 7.787 seconds.
The timer excludes host preparation and the later input tests.
The earlier runs 63–66 without the overlay ranged from 27.736 to
32.221 seconds. This small sample cannot isolate the overlay's effect.

Both complete runs verified overlay activation, Settings ART, drawer
and Home navigation, two Settings round trips and the final scan.
From injected tap to sampled Settings list the first opens took
5065.9 and 4385.5 ms. Repeat opens took 2535.9 and 2719.2 ms.
These delays remain visible even with Home under 30 seconds.

The physical H4 boot entry still uses one core for recovery. Its
kernel, initrd and J72t device tree matched the staged checksums
under Omarchy. These tests did not switch the iPad to Android or
exercise the physical panel, input or automatic return.

#### SurfaceFlinger CPU usage on 2026-12-27

Run 69 exposed only the diagnostic shell's processes and lacked a
retained ActivityManager record for the final check. Run 70 added
the standard Android shell readproc group for the diagnostic command
and sorted by CPU. In two retained samples SurfaceFlinger used 125%
and 136% of a possible 200%. Launcher3 used 12% and 10% respectively.
The VM had 768 MiB of zram configured. Swap used in these samples
was 98,880 and 117,328 KiB. These are guest counters.

Run 71 used thread-level samples with the new SwiftShader worker
option. The main SurfaceFlinger thread showed nice −8 while both
J72tSFWorker threads showed nice 0. In one sample each worker used
66.8% CPU and the launcher RenderThread used 11.2% with nice −4.
The activity took 9927 ms. The diagnostic boots are excluded from
the timing target because of the sampling work. Captured samples
are partial. They establish contention and do not prove causation.

Run 72 used the optimized conversion driver with its original
scheduling and requested SurfaceFlinger layer caching. The system
property file matched the new digest. Boot completion appeared at
20.634 s and the Home frame at 32.191 s. The Launcher3 activity
took 8764 ms. Navigation, Settings, ART and exit checks passed.
The property does not demonstrate any specific layer reuse.

Run 73 repeated the worker priority experiment without tracing or
the layer caching property. The boot property appeared at 21.536 s,
the activity took 9066 ms and Home was confirmed at 32.400 s.
Settings matched at 4384.4 and 2331.4 ms. Both returns, ART status
and the exit scan passed. Neither experiment met the time goal.
The baseline VM settings and tablet boot configuration are unchanged.

#### ARM64 full-image color conversion on 2026-12-27

The offscreen queue probe uploaded a pattern with varying red, green,
blue and alpha bytes, converted RGBA8 to BGRA8 using vkCmdBlitImage,
and read it back into a sentinel-filled buffer. At 1536 × 2048, all
3,145,728 pixels matched and all 393,216 row padding bytes survived.
The reverse 1535 × 2047 test uses a width that leaves a three-pixel
tail. All 3,142,145 pixels and 401,212 padding bytes passed. Both
directions passed on the physical iPad's PowerVR Apple A9 with Mesa
under Omarchy and on ARM64 Android SwiftShader. Mesa printed the
nonconformance and compressed texture border warnings. Neither test
used the display, the Android hardware composer or shared ADBE buffers.

The optional software driver swaps four pixels per vector and handles
remaining pixels individually. Two incremental builds in different
private directories produced identical libraries after remapping the
generated source paths. Both reused the same unchanged AOSP objects.
The VM rejects the earlier path-dependent prototype.

On a Pi 5 with two host cores allowed, five fresh Android linker
processes per driver ran the full-size test in interleaved order.
The median time from submission to fence completion was 40.237 ms for
the per-instance driver and 9.876 ms with the optimized conversion.
All ten passed. This includes upload, blit and readback, including
first-use costs, and excludes the comparison loop. It does not measure
frame rate. The isolated Android linker warned that the normal
linker configuration was absent. Private dependencies were supplied.

Run 67 used the prototype. The boot property arrived at 21.013 s and
Home at 32.860 s. Both Settings returns and ART confirmation passed.
No ActivityManager records survived the exit scan, so it was incomplete.

On the J72t itself, the same Android Bionic probe, dependencies and
software drivers ran unprivileged from a private temporary directory
under Omarchy. Five interleaved fresh processes per driver measured a
median 59.539 ms for the original and 11.278 ms for the optimized
driver. All ten matched. A separate reverse run per driver matched in
59.419 and 11.261 ms respectively. The temporary tablet files were
removed and the display stayed connected. This measures A9 CPU work
in SwiftShader separately from the native Mesa PowerVR tests above.

Run 68 used the reproducible optimized library. The Android boot
property appeared at 21.468 s and Home at 31.628 s. Both Settings
returns, ART confirmation and the exit scan passed. The run missed
the time target. No observation established whether the launcher
exercised this particular operation. The driver remains opt-in.

#### CPU affinity and guarded Settings on 2026-12-27

The host CPU experiment puts the observer on CPU 0 and QEMU on
CPUs 1–3. Both masks were checked in procfs. The guest retains
two vCPUs, 2048 MiB memory, SELinux enforcing, full portrait output,
the patched per-instance two-queue driver and early GL request.

Run 61 reached the Android boot property at 22.459 s, Launcher3 at
29.053 s and the AR24 Home frame at 29.060 s. Three swipe cycles and
the Home return passed. There was no host throttling indication.

The original Settings compilation was for a different APK. The
disposable guest removes it when installing the Bluetooth fix.
The first new compilation used CC and fell back to imageless mode.
The CMC build matched both boot image checksums and the shared
libraries in the original header. The final build also matches the
original /system/system_ext package location. A separate clean build
reproduced both expected digests. Run 62 stopped before QEMU when
the animation installer rejected the new image. The stager now checks
a distinct pre-animation digest when both ART files are present.

Run 63 reached the boot property at 20.994 s and confirmed Home at
27.736 s. The first and second Settings menu samples took 4704.3 and
2649.6 ms. Both Home returns and the exit scan passed. Run 64 used
the same system digest. The property appeared at 21.161 s, but the
launcher frame arrived at 32.221 s. The first input baseline was
unavailable, so this run supplies no input result. The host now
retries an incoherent baseline for up to 250 ms before injecting
any event. A persistent failure aborts the test.

Run 65 confirmed Home at 29.148 s. It sampled the Settings list at
4219.1 ms and 2692.0 ms and verified both returns. Android's ART dump
reported ARM64 primary ABI with speed compilation and prebuilt origin.
The final guest memory scan did not find a retained ActivityManager
record, so the result remains incomplete. This absence alone cannot
establish an ActivityManager crash. Replaying the log through the
reporter still requires exit evidence.

Run 66 repeated the same options. The boot property appeared at
21.331 s, Launcher3 at 27.837 s and the AR24 frame at 27.843 s.
Settings matched in 4954.5 ms and 2137.6 ms. Both returns, ART
readback and the final crash scan passed. The post-input ART marker
was read at 75.931 s. That timestamp includes the test gestures.
Three of the four boots with the rebuilt system reached Home under
30 s, with a median of 28.496 s. Run 65 lacks exit evidence and
run 64 missed the timing goal. The results do not establish a
consistent reduction in application latency or physical boot time.

#### Early GL context and Settings trials on 2026-12-27

Runs 57–59 requested early HWUI context creation with the same patched
per-instance SwiftShader GL profile as run 56. The guest property file
matched its expected digest. This does not prove when HWUI created a
context. Each VM had two virtual CPUs, 2 GiB of RAM, a 1536 × 2048
virtual screen and blank data. Times start at QEMU launch, excluding
host image staging. Home requires the Launcher3 event and matching
AR24 pixels. The three preload runs had a median of 30.326 seconds.
Only one met the goal, so the option stays off by default.

| Run | Early GL requested | Boot property (s) | Home confirmed (s) | Launcher activity (ms) |
| --- | --- | ---: | ---: | ---: |
| 56 | No | 22.216 | 32.442 | 9023 |
| 57 | Yes | 22.103 | 28.873 | 5312 |
| 58 | Yes | 22.472 | 32.453 | 8648 |
| 59 | Yes | 23.184 | 30.326 | 6663 |
| 60 | No | 22.587 | 33.857 | 9234 |

Runs 57 and 58 passed three drawer swipe cycles each. Run 58 also
passed five Home or Back navigation cycles. Median time to the first
content change was 876.0 ms for Home and 606.5 ms for Back.

In run 59 the first Settings tap changed content at 631.1 ms and
matched the sampled Settings list at 5034.2 ms. A full-color region
check and Home return passed. A taskbar tutorial covered the lower
part of Settings. The original system image contains a Settings.odex
with the speed compiler filter. These VM tests do not confirm which
compiled code Android used, GPU acceleration or physical touch lag.

Run 60 repeated the Settings sequence twice without early GL preload.
The first menu matched at 4852.8 ms and the second at 2334.6 ms.
Both returns to Home and the exit scan passed. The second menu
appeared sooner, although its first content change came later
(1144.8 versus 618.4 ms). Process residency was not measured.
Both menu detectors rejected the saved Home and app drawer frames
and a changed green sample in the Settings list.

#### Binary semaphore and PowerVR transfer checks on 2026-12-27

The C probe first filled two independent 64 KiB buffers on two
queues and checked every 32-bit word. It then wrote new patterns on
queue 0, copied half of the first buffer to the second on queue 1 and
copied the other half back on queue 0. Two binary semaphores carried
the dependencies. The host waited only on the last submission in this
phase. Both buffers had to contain both new patterns in the right order.

The unprivileged probe ran twice on the physical J72t under Omarchy
using Mesa PowerVR Apple A9. Both runs passed, with 262,144 bytes
checked per run and no mismatches. The display remained connected.
Mesa warned about Vulkan conformance and incomplete support for
compressed texture border colors. These tests cover offscreen transfers.
They do not exercise Android composition, presentation or sampling.

The old level 1 SwiftShader driver completed the independent fills
but timed out twice on the dependent transfer. BinarySemaphore::wait
held the semaphore mutex across internal.wait(). BinarySemaphore::signal
needed that same mutex. The private build now releases the outer lock
while the Marl event waits and reacquires it afterwards. External
semaphores and timeline semaphores are unchanged. Both the per-instance
and all-client builds passed ten consecutive isolated ARM64 Android
runs apiece. The stager rejects the earlier experimental hashes.

Run 54 used the patched per-instance driver and direct Vulkan HWUI.
Launcher3 reported display at 28.635 s but the matching frame arrived
at 31.294 s. The swipe failed. The last captured frame still showed
Home. This run cannot confirm that the earlier stripe issue is fixed.

Run 55 used GL with two queues for all clients. SurfaceFlinger started
at 7.231 s and the portrait modeset followed at 8.379 s. The launcher
appeared at 33.302 s. All five drawer round trips and the exit scan
passed. The median Home content change took 962.2 ms. Earlier attempts
with global two-queue support stalled before modesetting. This run
also differs in JIT level, so the boot comparison alone does not
isolate the effect of the mutex change.

Run 56 used GL with the framework-only two-queue profile. The boot
property appeared at 22.216 s, but Home was confirmed at 32.442 s.
Launcher3 reported 9023 ms of activity startup. The normal Home tap
and three swipe cycles passed along with the exit scan. The first
Home content change took 975.2 ms. Both patched GL guests missed
the timing goal. The original VM default remains unchanged.

#### Physical queue creation and VM response on 2026-12-27

The unprivileged Linux queue probe ran on the live S8003 J72t under
Omarchy. Mesa identified PowerVR Apple A9. Family 0 reported flags
0x7 and two queues. A logical device created with two queues returned
two distinct non-null handles. No GPU commands were submitted. The
driver warned of nonconformance and an unfinished compressed border
color path. After cleanup the panel was still connected and the GPU
returned to runtime suspend. This does not validate Android composition.

The physical GPU clock table listed 340, 474, 550 and 723 MHz with
the simple_ondemand governor. Lightning reported an SDP connection
with 500 mA maximum and input limit. Battery status was discharging
at 80 percent. No settings were changed.

Runs 51 and 52 used the full portrait guest and GL with JIT level 1.
The first commit is a coherent new VKMS sample after injecting input.
It does not prove the app responded. Navigation and content changes
are measured independently. Both guests passed all five round trips
and the exit scan. The times below are medians across three Home taps.

| Run | Worker polling budget | Home visible (s) | First commit (ms) | Navigation (ms) | Content (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| 51 | 50 µs | 33.591 | 109.0 | 358.0 | 851.0 |
| 52 | 1 ms | 28.087 | 106.4 | 355.6 | 864.6 |

The shorter worker polling trial missed the time target. It did not
show a clear latency advantage. The VM retains the normal worker
policy. The visible delay extends well beyond the first observed
display commit, but the samples cannot attribute it to a specific
Android service or rendering operation.

Run 53 reached a visible launcher in 28.163 s. The normal Home tap
first changed content after 950.2 ms. Three additional downward swipes
from the blank middle of the open drawer produced content changes
after 140.9, 144.1 and 146.3 ms. The median large change was 275.4 ms
and the median last change was 691.3 ms. The three swipe cycles
and exit scan passed. Gesture progress is different from Home button
dispatch. This test does not demonstrate a reduction in button latency.

#### Repeated navigation on 2026-12-27

Runs 48 and 50 used GL, the private level 1 CPU driver and a fresh H4
guest. Each completed five drawer swipes and returned to a verified
launcher frame using Home, Home, Back, Home and Back in that order.
Both passed the retained crash scan. Run 49 lacked confirmation of the
requested setting and was excluded. Run 50 used the settings command
as the guest shell user. It read back zero at 22.731 s, confirmed
through a separate init marker before the launcher appeared.

| Run | Home visible (s) | Drawer (ms) | Home (ms) | Back (ms) |
| --- | ---: | ---: | ---: | ---: |
| 48, default | 28.764 | 141.2 | 784.8 | 700.6 |
| 50, zero animator scale | 29.374 | 142.2 | 854.1 | 604.7 |

The last three columns are medians to first sampled content change.
The first Home press took 959.9 and 974.1 ms respectively. Median
large Home changes took 961.1 and 1001.5 ms. Two boots cannot
establish a general speed difference. Zero animator duration did not
resolve the delay, so it remains opt-in. The screen sampler excludes
the navigation bar. These numbers do not time the button highlight
or any physical iPad input.

#### Graphics queue and startup comparison on 2026-12-27

The H4 VM now checks images in parallel with preparing a fresh data
filesystem. Both jobs must succeed before attachment. Android logs still
come from the guest with SELinux enforcing and the console quiet. The
timer starts before launching QEMU, after host staging. Home requires a
Launcher3 display event and sampled AR24 dock and navigation pixels.
Touch is a separate pass condition. These tests ran on the Pi with
two virtual CPUs, 2 GiB RAM and a simulated 1536 × 2048 display.

| Run | Renderer and CPU driver | Boot property (s) | Home (s) | Drawer and Home |
| --- | --- | ---: | ---: | --- |
| 38 | Direct Vulkan, original | 25.707 | — | HWUI queue assertion |
| 39 | GL, original | 22.223 | 29.183 | Passed |
| 40 | GL, original | 21.790 | 28.003 | Passed |
| 41 | Direct Vulkan, two queues for all clients | — | — | No portrait modeset |
| 42 | GL, two queues for all clients | — | — | No portrait modeset |
| 43 | GL, rebuilt one-queue control | 22.308 | 29.445 | Passed |
| 44 | Direct Vulkan, per-instance queues | 22.661 | 38.348 | Striped drawer, failed |
| 45 | GL, per-instance queues and JIT level 1 | 22.087 | 28.885 | Passed |
| 46 | GL, original | 22.016 | 33.514 | Passed, time target missed |
| 47 | GL, per-instance queues and JIT level 1 | 21.860 | 28.997 | Passed |

The working original-driver runs 39, 40 and 46 took 6458, 5664 and
8645 ms respectively in Android's Launcher3 activity timing. Their
first sampled drawer changes took 213.0, 211.4 and 217.4 ms. Home took
959.3, 958.1 and 962.8 ms. Run 45 had a small change after 69.0 ms,
a large change after 251.6 ms and a first Home change after 975.3 ms.
Run 47 took 140.6 ms for the first and large drawer change and 971.0 ms
for the first Home change. The revised check ran live on runs 46 and
47. It flagged two saved samples of the failed drawer and accepted all
20 other saved samples from these comparisons in offline replay.
These are host input to sampled frame changes. They include the input
gesture and can include unrelated motion. They do not measure real
touchscreen latency. The speed target is still inconsistent.

The ARM64 build compiled 1,471 objects. The isolated Bionic test
rejected the original queue count, created simultaneous ANGLE and
framework instances with separate queue counts, submitted different
fills to two independent framework queue handles, waited for both
fences and verified 131,072 bytes. The standalone linker emitted its
expected missing generated linker configuration warning. Repeating the
level 1 link reproduced identical bytes. The test covers transfer work
and queue setup. It cannot establish correct display synchronization.
The two global-queue trials stalled after SurfaceFlinger started. A
retained record in run 42 showed entry into DisplayManagerService
phase 100. The exact cause inside the graphics stack is unresolved.

Direct HWUI remains experimental. Two captures of the same stuck frame
in run 44 showed repeated horizontal stripes. The new check flagged both
captures and accepted the clean samples, including the launcher before
the failed gesture. The default still uses the original CPU driver and
GL. No VM changes were installed on the iPad. This comparison says
nothing about the native PowerVR speed or physical display.

The live board recheck used the H4 trial and its own command line.
The older ADBE trial directory has different arguments and was
correctly rejected by the H4 validator. All six H4 payload checks
passed. The Orchard reader verified the installed entry, both staged
image digests and the unchanged default. No selection or reboot was
performed.

#### H4 panel profile with the physical system graphics properties

The updated allocator probe ran on the physical J72t under the original
Omarchy kernel. The driver advertised only XR24. It accepted all three
1536 × 2048 XR24 controls and rejected native AR24 for the same handles
and pitches three times with EINVAL. The new native-format check failed
as expected on this kernel. The private registrations and handles were
released. The panel stayed enabled and connected. The new H4 kernel
and its actual panel scanout still need a cold test.

Runs 33–37 used the exact system build.prop from the 91d64777 trial,
including the disabled shader warmup. The guest retains its own virtual
hardware, two CPUs, 2 GiB of memory, fresh data and two fps animation.
All five passed the retained-record exit scan. The time budget starts
before QEMU launches and excludes host preparation. Each home time
requires both the Launcher3 activity event and a matching AR24 frame.

| Run | Boot property (s) | Home confirmed (s) | Follow-up |
| --- | ---: | ---: | --- |
| 33 | 23.263 | 29.487 | Independent sample at 29.541 s, Gallery opened and Home returned |
| 34 | 22.944 | 29.451 | Independent sample at 29.371 s, swipe opened the drawer, Settings opened |
| 35 | 23.621 | 35.176 | Independent sample at 35.159 s, Android reported 9260 ms for launcher display |
| 36 | 22.991 | 29.213 | Automated drawer and Home checks passed |
| 37 | 23.695 | 34.772 | Verified archive inputs, automated checks passed, report returned 1 for missing the speed target |

The median home time was 29.487 s. Three of five runs met the target.
The guest reported 5508 ms for launcher display in run 33. Observer
latency cannot explain the entire delay in run 35. The host's literal
event search changed after run 34. A full RAM pass took about 1.0 s
with the new search and 2.5 s with the previous search on the same
guest. Both matched the same two candidate tags.

The automated test confirms the exact app grid and then the reappearance
of the launcher dock on subsequent updates. The first sampled changes
after swiping were 202.9 and 30.5 ms. Home took 1139.0 and 980.8 ms for
the first sampled change. Animation and other updates can influence
these timings. The hardware touchscreen and accelerated rendering remain
unverified. The private three-file H4 extension has SHA-256
`67713f1c628522ec6f333126241fb30bc1c88155dadabea6a83f39dda4d1ff72`.

#### Earlier virtual display comparisons

The new full-size VKMS tests use the staged ADBE allocator, BGRA
compositor and a simulated single-plane display with the H4 timings.
The hardware advertises XR24. The above offscreen test explicitly
registered XR24, while the actual Android composer passes AR24. Run 25
on the XR24-only simulation logged Launcher3 at 39.439 s with no
Android frame. DRM rejected the client layer. Runs 26 and 27 changed
the allocator's output format and crashed in the software renderer.
Those allocator modifications were discarded.

Run 28 added opaque AR24 on the primary, preserving the byte layout
and leaving the allocator unchanged. Samples showed the boot logo at
guest 18.181 s, wallpaper at 30.789 s, launcher at 36.258 s and the
app drawer after a swipe. In run 29 the host observer recorded boot
completion at 28.719 s, Launcher3 at 36.003 s and matching dock and
navigation pixels at 36.112 s. A separate sample at 36.151 s confirmed
the launcher visually. Both guest exit scans passed. Real panel
delivery and actual touchscreen input remain untested with this kernel.

With a small VM-only animation, run 30 at 4 fps reached the completion
property at 24.107 s. Wallpaper and navigation were visible at 29.918 s,
then both launcher signals were confirmed by 31.255 s. Run 31 at 2 fps
reached the property at 22.800 s. A separate frame at guest 30.176 s
showed the launcher, while the host confirmed both signals by 31.097 s.
Neither run met the complete 30 s target. The iPad keeps its original
animation. Its recovery profile uses one CPU and physical devices.

Run 32 repeated the 2 fps test. The completion property appeared at
23.653 s. An independent sampler matched the dock at host 35.017 s.
The observer corroborated the activity event and frame by 37.023 s.
All three retained-record exit scans passed. Timing varies, so keep
the animation experimental until further profiling.

Run 23 used the exact ARM64 BGRA SurfaceFlinger from 02173e7d on a
two-core 2 GiB guest with 16 KiB pages, portrait VKMS at 1536 × 2048,
the virtual allocator and synthetic touch. The host observer logged first
stage at 3.078 s, enforcing mode at 3.702 s, SurfaceFlinger at 8.166 s,
boot completion at 22.840 s and Launcher3 display at 29.242 s. The
preview still showed wallpaper at 28.451 s guest uptime. The next
sample at 32.178 s showed the launcher with icons. This bounds visible
startup without claiming that a complete frame arrived in 30 seconds.
The app drawer, Settings, Display, Back and Home changed the sampled
display. A final capture at 74.352 s showed the launcher again. The
startup and post-exit scans found no matching native or Java crashes in
retained guest records. The scan cannot exclude discarded log records.
This VM uses an AB24 virtual primary plane. The real J72t scanout is
XRGB and requires a separate physical test.

In the reduced 768 × 1024 guest at 160 dpi, run 21 recorded boot
completion at 21.585 s and Launcher3 display at 26.801 s. Median first
pixel change over eight Settings round trips was 156.7 ms for Display
and 217.3 ms for Back. The 1536 × 2048 guest in run 20 recorded
28.622 s to Launcher3 and corresponding medians of 377.2 and 500.8 ms.
The held /dev fixture in run 22 reached Launcher3 in 31.270 s.
Measurements use sampled display changes. The later post-exit crash
check was tested separately on retained and synthetic log data.
These times do not measure the physical iPad.

## J72t physical checks and ARM64 KVM, 2026-12-27

### iPad running Omarchy

The isolated Android image pair now resides in the new directory
`/j72t-android-stage-5a8935f7-b08b039a` on the Omarchy root. The original
images and boot entries remain in place. Both new files are root-owned
and mode 0400. SHA-256 matched the selected native XRGB trial, including
a fresh read of both files. The physical boot-menu preflight checked the
original default, sibling entries, private partition binding, native DTB,
kernel, ramdisk and free space. Only the check operation ran.

The isolated graphics probe on the real device used the staged Android
PowerVR HAL. All 3,145,728 pixels matched at 1536 × 2048 with stride 6144.
Vulkan semaphore import/export, the shared DMA buffer, framebuffer
registration and release passed. The GPU fault counter read zero.
The Vulkan implementation reports itself as nonconformant. The isolated
loader warned about the absent generated linker configuration. No new
frame was presented to the physical panel.

The iPad ran both dalvikvm64 and app_process64 under UID 65534 against
read-only image mounts. Android RuntimeInit, Base64, SparseArray, an open
Binder descriptor and an in-process Parcel exchange passed. Two Binder
thread warnings came after the end-of-main marker. ART data trust, tracing
and priority warnings remain. Android modprobe resolved all 15 requested
drivers to 41 files without inserting them. Three SELinux mappings and
seven firmware files matched. No new loop devices or Binder clients
remained. Omarchy reported an active Wi-Fi interface, configured USB,
a Bluetooth controller and a discharging battery at 87 percent on a
500 mA USB data connection.

The sender and receiver passed separate load-only tests. The kexec slot
returned from 0 to 1 to 0 in each. The host checked 209 Orchard modules,
108 Android modules and 7,438 versioned imports. Both ramdisks rebuilt
identically. Mixed vendor and ramdisk combinations and changed manifests
failed verification. Seven sender VM cases held at the expected point.

**Live handoff remains blocked.** The live J72t storage definitions, 18 MiB
HMB and seven namespaces passed. The running Orchard kernel lacks both
DT opt-ins and five sender functions. Its root and boot partitions are
mounted read-write, PID 1 uses ext4 and the sender excludes three active
drivers. Moving a kernel into RAM cannot replace the running sender.
No switch, cold boot, boot selection change or physical recovery occurred.
The boot-menu trial limits Android to one CPU. The separate experimental
receiver requests two. Neither has shown the Android launcher on the iPad.
Physical Android input, display, charging, wireless, audio, suspend and
return to Omarchy remain unverified.

The existing private XRGB archive SHA-256 matched the earlier record.
All 21 system, vendor, trial, RAM sender and receiver files compared
byte-for-byte by SHA-256 with the host sources. These files remain
experimental. Never use the VM archive as a physical image.

### Raspberry Pi 5 KVM runs with new guest data

The new backend uses two virtual ARM64 CPUs and 2 GiB of memory with
16 KiB pages, 320 dpi, 1536 × 2048 VKMS, synthetic NVMe and SwiftShader.
The virtual machine shares the J72t system image. Its vendor copy uses
a different allocator, a software driver and VM-only resources. The
physical J72t has a separate native vendor image. The Pi timings cannot
estimate a boot on the iPad.

The first touch experiment reached Launcher3 after 35.476 seconds.
There were multiple Bluetooth HAL initialization aborts and a fatal
signal in system_server with SwiftShader on the stack. The subsequent
configuration removes the two Bluetooth feature declarations from the
VM and adds the reviewed task snapshot suppression resource. The next
six guests showed no retained native fatal signal at the end of the
boot observation. This is a bounded log check. Events can expire.

| Run | Android completion (s) | Launcher3 event observed (s) | Visual or input evidence |
| --- | ---: | ---: | --- |
| 9 | 22.020 | 29.664 | Home icons by 29.732 s, tapped Calendar and returned |
| 10 | 22.097 | 29.599 | Home icons by 29.738 s, keyboard opened Settings, Home tap worked |
| 11 | 22.235 | 29.881 | Wallpaper and navigation by 29.732 s, icons by 33.031 s |
| 12 | 22.056 | 30.239 | Archive launcher, icons by 28.532 s, monitor missed deadline |
| 13 | 21.615 | 28.568 | Updated monitor, icons by 28.531 s |
| 14 | 22.337 | 29.400 | Calendar tap finished at 29.705 s, visible Calendar by 37.020 s |

All clocks above start before launching QEMU, after host staging and
verification. Times include the guest kernel, image checks, blank data
restoration, Android startup and observation latency. No saved Android
sessions were used. The monitor requires an actual displayed-window
record and a separate boot completion signal. A Launcher3 process or
FallbackHome window alone fails. Run 12 remains a timing miss under
that test. A full RAM scan took about 2.5 seconds. The updated monitor
rechecks regions neighboring the last display event between batches
while still covering the rest of guest RAM.

Run 11 logged an Android timeout sleep followed by a wake request.
The virtual KEY_WAKEUP pulse restored a visible home screen. A tap
opened Gallery and navigation returned to the launcher. The monitor
observed no native fatal signal after wake. USB EHCI worked with a
virtual keyboard and a QEMU tablet translated to single touch. The
earlier virtual xHCI controller failed allocation. All test guests
were stopped and released their temporary RAM.

Independent builds of the preview VKMS and VM touchscreen modules
matched byte for byte. All 20 private KVM archive inputs were verified
by the ZIP reader and the Pi launcher. Archive SHA-256 is
`2d77bce461245718f9ead73ab4811df960e397e3c647af33f1971dd3171bb1fd`.

## Portrait VM and XRGB recovery pair, 2026-12-27

The running J72t reported apple,s8003, two online cores, 1,997,568 KiB
of usable memory, 16 KiB pages and a 1536 × 2048 panel. The VM uses
two ARM64 virtual CPUs, 2 GiB, the development kernel with 16 KiB pages,
320 dpi, emulated NVMe and SwiftShader. The new guest VKMS module
exposed only the portrait mode. Its active modeset log named busybox
at 4.2 seconds. This confirms the early framebuffer only.

The first portrait run reached image verification at 6.2 seconds, image
mounts at 23.2, first stage at 33.2, enforcing SELinux at 37.2, second
stage at 38.2 and SurfaceFlinger at 134.6. FallbackHome was reported
at 272.2, sys.boot_completed at 281.2 and boot animation stopping at
286.4 seconds. The previous dual-core trial reported completion at
404.1 seconds. Host load and cache state varied. The observer saw pause
and stop timeouts, a Launcher3 HOME request and a sleep timeout before
the guest was stopped. No launcher display was confirmed in that run.

The separate VM inputs ZIP has SHA-256
`dec9b2efafec7a201fe846ffe79b41fc092db87866d8f506829fc6cdeeb37fbf`.
All 12 packaged inputs matched the source digests after extraction
through the ZIP reader. The host launcher passed Bash syntax checks.
The trial used the same inputs directly in WSL. No VM software driver
was installed on the physical iPad.

The second portrait run used the PL061 wake input and three pinned
display overlays. The virtual device tree reported Linux input code
143. The kernel activated portrait mode at 4.3 seconds, first-stage
init appeared at 33.3 seconds, SELinux and second stage at 38.3,
SurfaceFlinger at 135.3, FallbackHome at 271.9, Launcher3 process at
287.2 and sys.boot_completed at 303.4. The framework logged a HOME
request and Launcher3 pause and stop timeouts. QEMU accepted a button
pulse but a framework wake and Launcher3 display remained unconfirmed
at 390 seconds. The allocator rejected format 0x3b (RGBA_10101010).
No causal link between those requests and the timeouts is established.
The VM-specific overlays passed digest checks and readback, without
importing the optional lockscreen overlay. Their runtime effect is
unverified. The 16-input private wake VM ZIP has SHA-256
`c6b72ab36ce18d47841912b8a965c030e1a0b485a3117f444952a620c5325caf`.
Both trials missed the 30-second goal.

The XRGB recovery and receiver are tied to stage
`j72t-android-stage-5a8935f7-b08b039a`. Both vendor combinations rebuilt
reproducibly and refused mixed vendor images, mixed initrds and altered
receiver manifests. The host-only XRGB archive has SHA-256
`cf35af2266ca9ce00fc280b2209017e40bf41b3385a838e9f5aa912670301dc9`.
A separate synthetic data attachment failure returned to the Orchard
kernel and init by 41 seconds. No real storage handoff was tested.
The stock iPad accepted and unloaded the XRGB receiver in RAM
(0 → 1 → 0). It continued to run Omarchy with the NVMe root mounted.

## Physical J72t XRGB framebuffer registration, 2026-12-27

The installed Omarchy kernel refused ARGB8888 registration with EINVAL
but accepted XRGB8888 with the same PowerVR allocation and opaque pixels.
The separate allocator probe and the packaged Android vendor both passed
1536 by 2048 pixel comparison, sync fd exchange, framebuffer registration
and removal. The Apple GPU fault counter stayed at zero. The test never
assigned the framebuffer to a plane. No Android UI was displayed.
The experimental vendor digest is
b08b039adb67ec17082dc88ae8640cdb11ac550eb67e8cf55c7fd07880af7a31.
All 19 probe binaries matched their pinned digests and the default vendor
rebuilt to 5584243c. The on-device vendor and boot entries were unchanged.

## RAM filesystem release and Android trial, 2026-12-27

The updated RAM initrd digest is
f6495e58395b8f78696a544548d7e89b429cbe2941627f541e3d3cbac9b7f6b3.
The physical iPad accepted and unloaded this pair without switching.
All seven RAM VM checks passed. A separate VM kept the boot volume
and root busy in turn. Both refused unmount before the open references
were closed. After the normal unmounts both disk resets succeeded and
the guest booted a second kernel. With the same release helper and
the Android trial, the VM reported recovery armed at 8.5 s, injected
failure at 34.5 s and Orchard init at 40.3 s. The physical PID 1 path
has not run. The installed kernel cannot initiate this handoff.

A separate timed run without the injected fault used the rebuilt
Orchard kernel and the previous guest release sequence. Android reached
first stage at 34.3 s, second stage and enforcing SELinux at 35.3 s,
SurfaceFlinger at 100.4 s and adbd at 110.4 s. SurfaceFlinger terminated
at 122.4 s. RenderEngine reported no Vulkan physical device in QEMU.
The timer returned to Orchard kernel at 306.7 s and init at 307.7 s.
Android boot completion was never observed. These are VM observations only.

## Orchard outgoing kernel rebuild, 2026-12-27

The J72t's 7.3.0-rc1-orchard-apple-16k configuration was rebuilt against
the pinned e136b3f candidate with Clang 20 in place of Debian Clang 19.
The only active configuration differences were compiler metadata and the
CC_CAN_LINK probe. All 209 installed module paths matched. The new
7.3.0-rc1-orchard-j72t-ans-16k kernel contains the handoff functions,
16 KiB pages and unmodified Orchard reboot logic. The PowerVR G10P
missing prototype warning and the existing simple-bus unit address
warning remain. The stock J72t DTB still matches e7a0a0c4 byte for byte.

The compressed kernel SHA-256 is
2e61e0179ae54028ca1c1e1ccc15f0cea7bc113851faf27eefdedb9ab4f778da.
The RAM initrd SHA-256 is
15cbd95ba07a59d4e2004304a09959ef375474de0a7c01ad652a49c31071c9bb.
Both load-only files were accepted on the live iPad. The kexec slot
went from empty to loaded and back to empty. Omarchy remained running.

Seven RAM guest checks passed. The ordinary swap, missing controller
refusal and fallback after unloading the dual-core Android receiver
passed in QEMU. In the separate chained VM, Android preinit appeared
at 6.7 s and its kexec marker and recovery at 8.7 s. The injected data
attachment failure appeared at 33.7 s, followed by Orchard init at
38.1 s. This tests ordinary guest kexec and recovery with virtual disks.
Physical execution, storage handoff and the home screen remain unverified.

## Live receiver load and unload, 2026-12-27

The physical J72t accepted the swap5 Image (489ddba6), initrd (c96a792c)
and receiver arguments (0a5a478b) via kexec_file_load under the running
7.3.0-rc1-orchard-apple-16k kernel. The slot went from 0 to 1 to 0.
The staging files were removed from tmpfs. USB stayed configured and the
NVMe root remained writable under Omarchy. No execution or storage
handoff occurred. The running kernel still lacks the sender checks.

## Kernel storage snapshot and sender modules, 2026-12-27

The experimental kernel now exposes a read-only PID 1 snapshot of its
preflight. The private full5 build verified 108 modules, 7438 versioned
imports and 41 Android vendor modules with 3260 imports. The compressed
kernel digest is 76f7a2a2b8efa0a43662b5a7c38ee3244997b99908a2c2f00ed327bd03768da5.
The swap5 receiver pairs it with the same c96a792c Android initrd.
The ram7 sender initrd digest is
b94f4654ec7331a53d1f04b8ccf2ed6671eabe47538e6f88983d63f9f081ac92.

All seven ARM64 sender cases passed. The VM loaded both NVMe drivers,
rejected a subprocess status read, reported EINVAL with an empty slot,
ENODEV with the receiver loaded, and EINVAL again after release.
The separate refusal, ordinary kexec and fallback trials passed.
The Pi ran the ARM64 BusyBox serial and topology fixtures, including
11 rejected layouts. The live iPad passed the shell topology check
under Omarchy. Its running kernel lacks the new attribute and the
positive kernel path has not been exercised on real storage. The
physical kexec slot remained empty. No boot entries were changed.

## RAM sender USB diagnostics and HMB check, 2026-12-27

The 26,943,586-byte diagnostic initrd SHA-256 was
13e508ad51cd5b4f61a094b45c4089155c2081492aad736f7e37d0ba390213d3.
All seven QEMU cases passed. A valid synthetic HMB allowed load and
release. A mismatched phandle and overlapping RAM each stopped at the
memory check. The corrupt arguments, wrong board and both missing and
malformed flag cases also stopped before loading.

The Pi ran the extracted memory checker on a snapshot of the running
iPad's three RAM ranges, HMB properties and PCIe reference. Only the
BusyBox path was adjusted. This passed for the current Omarchy tree.
The Pi also passed the pseudo-terminal test with the exact ARM64 BusyBox
and the observer fixtures. Its physical USB port still reported Omarchy
and the live kexec slot was empty. USB enumeration by the new sender,
device-tree fixups on a future boot and physical storage handoff remain
untested.

## RAM sender rehearsal, 2026-12-27

Two independent builds produced identical manifests. The 26,942,325-byte
initrd SHA-256 was d609fd9e18ae631a969f0e104e92377335e6e0fb73c86e65b99929e45f4357ce.
The ARM64 guest verified the embedded Android receiver and observed
the kexec slot change from empty to loaded to empty. Wrong board, missing
DART flag, nonempty DART flag and damaged receiver arguments each stopped
before loading. The separate refusal, ordinary swap and fallback tests
passed after sharing the unload helper. No physical switch was tested.

## Receiver refusal and GPU buffer checks, 2026-12-27

The physical J72t still reported Omarchy, no kexec image loaded,
writable NVMe root and boot, both DT flags absent and five missing
sender functions. No physical kernel switch was attempted.

In QEMU the experimental kernel refused the full Android receiver
with ENODEV. PID 1 confirmed the image was still loaded, unloaded
it, verified the empty slot, loaded an ordinary Linux fallback and
reached the second kernel's kexec marker. This covers a refusal before
shutdown. A hang after the switch and recovery of the installed
Omarchy desktop are outside this test.

Read-only system 5a8935f7 and vendor 5584243c on the physical iPad
passed Vulkan device creation with 14 instance and 92 device
extensions and sync fd exchange. Android hardware buffer support
was absent, including the properties entry point. Skia's Android
buffer import remains unresolved. PowerVR-backed RGBA and BGRA
linear images passed CPU and GPU comparisons for 3,145,728 pixels.
Both ADBE scanout allocations (12,582,912 and 12,976,128 bytes)
returned zero GPU samples while the CPU saw the expected first
pixel. Both failed with status 11. No GPU faults were reported.
No physical display mode was changed. The linker configuration
and experimental Vulkan warnings remain.

## Early NVMe handoff checks, 2026-12-27

The live iPad reported namespaces 1 through 7 on a single active
106b:2002 controller, class 018002, with a dedicated DMA group.
Both storage opt-ins and five sender functions were still missing.
The writable root and boot partitions, ext4 PID 1 root and three
active driver modules still prevent the live switch.

The replacement kernel now rejects partial enumeration, split
controllers, dead disks, unavailable hosts, stopped translations and
shared power before device shutdown. The host fixtures also rejected
a late power change. The private incremental build recompiled the
PCIe host. A clean isolated build of all six affected ARM64 objects
matched byte for byte after quoting the Kbuild wrapper search pattern.
The original Orchard USB complex unit-address warning remains. No
USB register address or installed device tree was changed.

The new compressed kernel SHA-256 is
375d737bddb35ad4a41c66bf6970ad430546f30e8318361b0b8f8f54e6a5b3fa.
The 108 modules and versioned vendor imports passed again. The VM
observer now samples the first kernel's log before memory reuse.
Both refusal cases and ordinary kexec after disk release passed.
The separate chained VM armed recovery at 9.1 s, reported the injected
failure at 33.1 s and reached Orchard init at 38.5 s. The host stopped
that guest after collecting the recovery markers. Physical NVMe handoff
and Android boot completion remain unverified.

## Proxy build and NVMe receiver test, 2026-12-27

Two chainloading-enabled ARM64 Pi builds from OrchardLinux/m1n1
b36a3d698ea77b4e14a8ebe89549eed8716e3705 produced identical binaries
with SHA-256 bac6f4346cecf0f19681214534c6ff2e1d1a13863b0fe4895ef704b0d7f23f90.
USB initialization, uartproxy, boot manager, NVMe and kernel boot
symbols were present. The USB observer passed descriptor tests on
both hosts. The physical port still reported Omarchy.

Two identical offline Android receiver builds verified 108 kernel
modules and 3,260 versioned imports from 41 Android vendor modules.
The receiver ramdisk starts with digest c96a792c and its DTB c3df1fe5.
The first receiver VM run timed out without the ordinary ARM64 VM
arguments. Restoring them passed the three guest tests. The ordinary
kernel switch succeeded after both synthetic disks were released.
Both the minimal and full Android receiver requests were refused with
ENODEV on the guest lacking Apple storage. The original kernel remained
alive. This does not test a successful physical storage transition.
The physical J72t still lacks both outgoing DT flags and five required
symbols. No change to its boot selection or running kernel was made.

## PowerVR recovery staged on J72t, 2026-12-27

The single-core timed VM used the pinned 7f0a3c10 ramdisk and 5584243c
vendor with virtual PCI and VKMS support. First stage appeared at 30.2 s,
second stage and enforcing SELinux at 31.2 s. SurfaceFlinger started
at 123.4 s. RenderEngine found no physical Vulkan device and aborted.
The five-minute deadline and kexec start were observed in the guest log.
Orchard kernel appeared at 302.4 s and Orchard init at 303.4 s. No Android
boot completion or installed Omarchy desktop was observed in the VM.

The independent image pair passed on-device checksums, read-only inventory
and hardware mapping checks. Seven firmware files matched the installed
system. Duplicate staging and use of the new manifest with the old USB
entry were rejected. With the new staged files the Android loader rejected
the missing driver control, selected PowerVR and passed the 1536 by 2048
offscreen grid, sync fd, DMA-BUF and two-process RGBA/BGRA transfer checks.
Zero GPU faults were recorded. Mesa nonconformance and missing generated
linker configuration warnings remain.

The additional dev-j72t-android-7f0a3c10 entry is titled Android 16 J72t
PowerVR recovery. The Orchard reader accepted all seven entries and
preserved the original files and Omarchy default. Both USB and PowerVR
profiles passed separate readback. The kernel and ramdisk loaded and
unloaded on the J72t and matched the installed files byte for byte.
No on-device kernel execution, hardware recovery or Android desktop
has been verified. No test loops or temporary payload copies remain.

## Chained Android entry and recovery in QEMU, 2026-12-27

The first trial left two kernel logs in guest memory. The observer
missed Orchard init while following the old Android log. The updated
observer separates the logs. Eleven observer tests passed, including
adjacent and separated logs in both address orders.

The repeat dual-core VM run loaded the PowerVR trial through ordinary
kexec after releasing writable zram filesystems. Android preinit appeared
at 4.8 s and confirmed kexec entry and recovery arming at 6.8 s. The
injected data attachment failure appeared at 32.8 s, return announcement
at 35.8 s and Orchard kernel and init at 37.2 s. The separate refusal
and busy disk tests also passed. The VM does not emulate Apple's storage
handoff or contain an installed Omarchy root. The failure precedes
Android first-stage init. This run cannot establish a working Android UI.

The physical J72t passed the Orchard six-entry readback and staged image
verification for the installed single-core 8e0edbdb USB recovery entry.
Omarchy remained the default. This entry uses vendor 98d32674.

## Live kernel switch inspection and graphics IPC, 2026-12-27

The physical J72t passed the PCIe, DART and 18 MiB HMB layout checks.
Orchard 7.3.0-rc1-orchard-apple-16k lacks both handoff flags and all
five checked sender symbols. PID 1 uses ext4. NVMe root and boot are
writable. The sender excludes loaded powervr, apple_vxd and apple_aop.
No kernel switch was attempted. The kexec slot was empty after testing.

Two physical runs including a clean rebuild passed the private Android
Binder RPC test. Separate processes transferred RGBA and BGRA gralloc
handles and verified 3,145,728 pixels per format before and after
inversion. The GPU fault counter remained zero. The missing generated
linker configuration warning persists. These offscreen tests do not
establish kernel Binder service registration, SurfaceFlinger startup,
physical display output or a native Android boot.

## PowerVR recovery and Orchard framework execution, 2026-12-27

The new offline stage is j72t-android-stage-5a8935f7-5584243c.
Its initrd SHA-256 is
`7f0a3c10d660baef2f337bc3fdccaf28a7248cce2602a3f0564a4bcd2d47206a`.
Rebinding reproduced every trial file. The physical J72t accepted
the package kernel and ramdisk in a load-only test. The slot changed
from empty to loaded and back to empty. No switch occurred. NVMe root
and boot stayed mounted and both storage handoff opt-ins were absent.

The single-core guest saw an injected data attachment failure at 30.2 s
and Orchard kernel and init at 35.8 s. The dual-core guest using the
experimental kernel and paired NVMe modules reached first stage at
29.2 s, second stage and SELinux enforcing at 31.2 s. SurfaceFlinger
and Zygote terminated at 104.3 s. RenderEngine repeatedly reported no
Vulkan physical devices. The timer returned to Orchard kernel at
302.6 s and init at 303.6 s. Neither Android boot completion nor a
physical return to the installed Linux root was demonstrated.

Under Omarchy on the physical iPad the Android 16 interpreter and
app_process64 RuntimeInit executed the pinned DEX. Both framework
checks passed. The driver dry run resolved 15 load entries to 41
modules and all three SELinux mapping files matched. RuntimeInit
logged ART trust, tracing, Binder descriptor and scheduling warnings.
No Android services or launcher were started. Cleanup left no probe
loops, Binder clients or loaded replacement kernel.

## Rebuilt PowerVR vendor image on the physical J72t, 2026-12-27

Three independent builds produced the same 96 MiB ext4 image with
SHA-256 `5584243cb3a261ca2e71c10063d1681e9a9adf1c645f4507d2d05697a2e3238a`.
All five read-only e2fsck passes completed. The two extracted trees had
521 entries each. Only lib64/libminigbm_gralloc.so changed in the content
comparison, including 41 unchanged kernel modules. The unprivileged
extraction could not reproduce ownership. The allocator's inode and
SELinux label were verified directly in the image. Its 159 global and
two weak exports matched by name, binding, type and data object size.

The packaged allocator passed two full 1536 by 2048 Vulkan grid checks
and two C++ gralloc tests under Omarchy. Each gralloc test requested
metadata, allocated RGBA app and BGRA scanout buffers, cloned the
handles, wrote each pixel, released the original, imported the clone
and verified 3,145,728 pixels per format. The GPU fault counter stayed
at zero. The temporary tablet copy was removed after testing.

These results cover private buffers in an isolated Android process.
The generated linker configuration was absent and Mesa warned about
nonconformance. Binder, SurfaceFlinger, panel presentation, Android
SELinux enforcement and boot recovery with this image remain unverified.

## Full-resolution PowerVR and experimental allocator, 2026-12-27

The tablet reported 1536 by 2048. Direct PowerVR allocation and the
experimental minigbm backend both passed twice at this size, including
an independent rebuild. The final ten probe variants matched their
pinned hashes. Each full-grid comparison checked 3,145,728 pixels,
6,144 bytes per row and a 12,599,296-byte backing object. The GPU
copies and CPU views agreed and the GPU fault count stayed at zero.
No probe loop devices or loaded replacement kernel remained.

The layer regression first reproduced six unsupported combinations
in the baseline. All 18 checks passed after the layer patch and again
with the PowerVR changes. Staging tolerated a second opt-in and refused
stock reuse. Android 16 ARM64 and ARM32 backend objects compiled.

The test linked the modified ADBE backend into the probe and selected
it for one driver instance in the packaged library. This exercised real
allocation and mapping under Omarchy. It did not replace vendor.img,
test Binder or Android SELinux access, present a frame on the panel,
or exercise SurfaceFlinger. The experimental Mesa warning remains.

## Physical J72t shared graphics buffers, 2026-12-27

All eight probes rebuilt to the expected hashes. Two runs per sharing
mode under Omarchy, including separately rebuilt binaries, gave the
same results. The staged images passed verification and the PowerVR
fault count remained zero.

| Allocation path | GPU and CPU result |
| --- | --- |
| ADBE creates, Vulkan imports | Failed twice. First direct GPU pixel blue, GPU shared copy zero, both CPU views retained 0x5a at that pixel. |
| Vulkan creates, ADBE imports after rendering | Passed twice via PRIME re-export. The earlier minigbm map attempt failed. |
| PowerVR creates, ADBE imports before rendering and re-exports to Vulkan | Passed twice with CPU userspace access enabled on the object. Without that flag the initial CPU mapping failed. |

Both passing modes matched the direct GPU copy, GPU shared copy and
both CPU views against the expected 4,096 pixels. These use linear
transfer buffers with a 32 KiB allocation for 16 KiB of pixels. The
tests use an isolated Android loader environment. Android gralloc
integration, external image layouts, panel presentation and hardware
composer operation remain unverified. The vendor image is unchanged.

## Live storage comparison and Android loader, 2026-12-27

The physical J72t matched the direct PCIe host and storage DART properties
of both compiled boards. The NVMe host memory buffer was 18 MiB outside
reported RAM. The live check blocked on both missing handoff flags.
The temporary dual-flag DTB comparison passed. The experimental ARM64
kernel passed offline checks with 108 modules and 7,438 versioned imports.
No kernel was loaded or switched. Omarchy retained NVMe root and boot.

All six graphics probe modes rebuilt to their pinned digests. Under
Omarchy, Android 16 libvulkan rejected the missing selector, then selected
the staged PowerVR HAL with the vendor selector j72s on the J72t. The
loader reported API 1.4 and the device reported 1.2. All 4,096 shader
pixels and sync FD transfer passed. The probe used isolated properties,
explicit library paths and the experimental Mesa opt-in. The linker
warned about missing generated configuration and Mesa warned about
nonconformance. Normal Android service startup remains untested here.

The shared-buffer test failed. Vulkan required 32 KiB for 16 KiB of
pixel data. With sufficient backing, explicit ownership barriers and
CPU synchronization, the fence completed but all 4,096 pixels mismatched.
Both CPU views agreed and the first pixel retained 0x5a in all channels,
even after releasing the import. The GPU fault count remained zero.
The cause and effect on Android presentation remain unresolved.

## Physical J72t shader and GPU synchronization tests, 2026-12-27

Two runs each of the sync and shader probes passed on the physical
PowerVR Apple A9 under Omarchy. The second run used separately rebuilt
binaries with identical digests. The original enumeration and attachment
clear probes also rebuilt to their original hashes. The Android images
passed their digest checks on every run and were mounted read-only.

The staged Vulkan HAL reported API 1.2 and external semaphore FD
extension version 1. The export-from-imported and compatible handle
masks were both 0x11, with feature mask 0x3. The graphics queue signalled
a semaphore, exported a nonnegative sync FD and completed the wait
after import into a second semaphore. These checks cover the sync FD
requirements in the unprotected Android 16 VulkanInterface path.

The shader test compiled GLSL to SPIR-V and used vkCmdDraw. All 4,096
RGBA pixels matched in both runs, including 356 red, 357 green and
3,383 blue pixels. The fault counter was zero before and after all four
tests. No probe loop devices remained. The running NVMe mounts stayed
in place and no replacement kernel was loaded.

The probe explicitly set the packaged experimental Mesa opt-in and
opened the vendor HAL directly. The Android linker warned about missing
generated linker configuration and Mesa reported a nonconformant
implementation. The experiment did not launch Android, use Binder,
present to the iPad panel or test the full Skia RenderEngine.

## ARM64 kernel, RAM root and Android recovery tests, 2026-12-27

The final build added PID 1, RAM root and loaded driver checks to the
sender. Image.gz SHA-256 was
`09f24e3de3eb0fdee3c2bf4cafead2c6d3227d97eb5618d04368d68a7e2c3c6d`.
All six host fixtures passed, including refusal of ext4 as the sender
root, a non-init caller and each loaded accelerator or coprocessor
module. The complete link, 108 module files, 7,438 versioned imports,
two-core RAM disk release and ordinary kernel switch passed again.
The module files, config and Module.symvers matched the first build
byte for byte. The staged Android timings below apply to the first
build. Neither kernel was installed on the iPad.

The first complete experimental build produced a 16 KiB page ARM64
kernel, 108 loadable modules and 7,438 matching versioned imports.
Image.gz SHA-256 was
`a2ac83fd1071c267886cc6c243e9653471412f62fcd9ada942eec05c53179015`.
The manifest checker rejected a changed copy of nvme.ko without updating
the manifest. PowerVR compiled with a missing prototype warning for
pvr_apple_g10p_ring_index. Both device trees retain the shared bus warning.

In two-core QEMU, nvme-core and nvme loaded. A requested handoff without
the required device tree returned ENODEV and userspace kept running.
A separate guest loaded the next kernel, switched onto writable ext4
with FAT mounted at /boot, then moved PID 1 into tmpfs. Holding a file
open prevented unmount of the old root. After closing it, the guest
unmounted the old filesystem, reset both disposable zram disks and
reached the second kernel's init with linux,booted-from-kexec present.
This exercised ordinary kexec. QEMU does not model the Apple controller.

The staged Android runs used this first build and both matching NVMe
modules. The source system and vendor images matched the trial digests.
The following times are guest milestones observed from the host.

| Two-core guest | Result |
| --- | --- |
| Injected data attachment failure | Failure at 29.2 s, Orchard kernel and init at 35.1 s |
| Unchanged J72t vendor | First stage at 30.3 s, second stage and SELinux enforcing at 31.3 s, SurfaceFlinger at 114.3 s, Zygote and SurfaceFlinger terminated at 137.4 s, Orchard init at 302.5 s |
| Disposable software graphics vendor | First stage at 30.2 s, second stage and SELinux enforcing at 36.2 s, SurfaceFlinger at 101.3 s, Orchard init at 305.0 s |

Structured logs in the unchanged vendor run showed repeated Vulkan
RenderEngine initialization aborts. The VM exposes a virtual display
without the Apple GPU. The software graphics comparison showed no
observed SurfaceFlinger termination before return. Neither run confirmed
boot completion or a displayed launcher. The recovery endpoint was
Orchard init in a guest without an installed Omarchy filesystem.
The vendor isolation test and five negative controls passed.

Read-only checks on the physical iPad found ext4 on nvme0n1p3, FAT on
nvme0n1p2 and loaded powervr, apple_vxd and apple_aop drivers. No live
driver, mount or kernel was changed.

## Outgoing transfer and callback order, 2026-12-27

The running iPad reported PCI vendor 106b, device 2002, class 018002
under 610000000.pcie. The root was mounted read/write on nvme0n1p3.
The offline ARM64 build compiled the file loader, kexec core, H9P, DART
and NVMe objects. Six host fixtures passed. The module reference check
found matching exports for six handoff dependencies, including the
exported kexec state accessor. A complete kernel and module link remains
untested with these changes.

The generated kernel_kexec and shutdown dispatch ran with mocked devices
and simulated halt and transfer endpoints. An open second namespace
prevented shutdown. Missing child or host, reversed order, duplicate
child, controller failure, isolation failure, shared storage power,
stuck secondary port and lost clock each blocked transfer. The success
case kept port zero powered. Ordinary kexec used its original callbacks.
No physical handoff or recovery was attempted.

## Initial PCIe probe integration, 2026-12-27

The private ARM64 build now calls the receiver from the H9P storage setup
loop. All five host fixtures passed with the undefined-behavior sanitizer.
The new fixture compiles the generated port loop using mocked firmware,
GPIO and link callbacks. It covered ordinary cold startup, invalid and
duplicate requests, malformed flags, board and DART rejection, GPIO and
common readiness errors, one-shot claims, timeout without a cold retry,
and secondary port deferral after storage success. The physical device
tree matched both resource paths and compatible strings. Neither storage
opt-in was present on the running iPad. No kernel was loaded or executed.
The existing shared bus address warning remains in both DTB builds.

## Receiving powered storage, 2026-12-27

Compiled the experimental receiver in the ARM64 H9P object. The host
fixture passed the outgoing simulated register banks to a fresh driver
instance. Missing authorization, outgoing context, active routing,
enabled SART, active link training and outstanding mappings prevented
link startup. Timeout, unexpected reset state, NVMMU allocation error,
missing readiness and invalid SART readback exercised cleanup. The
success case trained once and waited 100 ms in simulated time before
NVMMU setup. GPIO, port state, training and NVMMU operations were mocks.
No live probe callback was installed. The test cannot establish whether
the powered state survives the physical transition or early driver setup.

## Powered storage isolation, 2026-12-27

The ARM64 H9P object includes the experimental port isolation routine.
The host fixture exercised the actual begin and confirm functions with
mocked hardware. Controller and drain errors blocked isolation before
any register write. The success case verified operation order and the
fixture rejected 11 injected isolation failures, invalid phases, busy
storage and repeat requests. These checks cover the outgoing kernel only.
The iPad still runs the installed driver without this experimental path.

## J71t and J72t comparison and controller checks, 2026-12-27

Built both S8003 device trees with symbols from e136b3f. The J72t
output matched the installed trial DTB byte for byte. Both builds
reported the same simple_bus_reg warning for bus@20c000000, which
expects 20c900000. The sorted trees differed only in root compatible,
model, touchscreen firmware and Wi-Fi board type. The PCIe and DART
definitions matched. A scratch J72t copy accepted the two storage
properties on pcie0 and pcie0_dart0 with no other changes. This does
not prove identical runtime configuration or working device handoff.

The isolated build compiled the Apple H9P host, DART and both NVMe PCI
objects and linked the two NVMe objects into a relocatable test object.
The controller fixture used the generated shutdown routines with mocked
registers, queues and callbacks. It passed the expected call order,
24 failure cases and an ordinary sleep regression. The port predicate
passed two expected states and rejected 13 invalid combinations. The
DART fixture still rejected 12 invalid states without simulated writes.
These fixtures do not simulate all register timing or kernel concurrency.
No live callbacks, installed boot files or running storage were changed.

## Isolated DART build, 2026-12-27

Compared Orchard's archived storage proposal at bfb58aa8 with kernel
e136b3f. Sequential application to scratch copies of the storage drivers
left conflicts in the PCIe H9P host, the Apple ANS header and the
NVMe PCI driver. The scratch copies were excluded from the build.

Compiled the separate J72t DART adaptation against the original pinned
driver and saved configuration. The AArch64 object defined
apple_ans_dart_stop. The original source, header and configuration
passed their digest checks again after compilation. The host fixture
ran the same routine with simulated devices under the undefined-behavior
sanitizer. All twelve rejection cases produced zero simulated DMA writes.
The DMA and DMA_FQ success cases visited three and one maps respectively.
No device was quiesced, no live kernel was changed and no driver was
installed. The iPad reported a live NVMe controller and Omarchy root.

## Recovery and faster startup trials, 2026-12-27

Omarchy stayed running on the iPad. Both CPUs were online. The active
root filesystem was mounted read-write on NVMe. The Orchard RAM restart
inventory also found PowerVR, apple_vxd and apple_aop. The installed
75d69a92 kernel payload, initrd and DTB matched their private source.
A file load initially failed because the temporary kernel file was open
for writing. Reopening read-only permitted a load into RAM and immediate
unload. The loaded flag returned to zero. The iPad did not execute the
trial kernel or shut down. A separate non-default USB recovery entry
was installed later in the same session.

On the actual tablet a private tmpfs restore verified both images in
435 and 463 ms around a 5390 ms baseline. The repeatable benchmark
measured 439 ms versus 5338 ms. Including read-only system and vendor
checks took 2317 ms with one task per CPU and 2513 ms sequentially in
that run. Cache state and run order affect timing. The startup archive
uses sequential verification. Both sets of checks remain mandatory.

| Two-CPU VM milestone in seconds | Handoff | Faster restore |
| --- | ---: | ---: |
| First stage | 35.2 | 30.2 |
| SELinux enforcing | 40.2 | 35.2 |
| Second stage | 41.2 | 35.2 |
| SurfaceFlinger | 138.3 | 131.8 |
| Boot-complete action | 288.7 | about 280 |

Both guests used the disposable software renderer. The second guest's
original observer was interrupted. QEMU remained alive and the late
measurements used its open RAM file and elapsed process time. These
samples cannot establish a consistent whole-boot improvement. Android
displayed Settings FallbackHome and requested Launcher3. Both runs
reported a launcher pause timeout. The second also reported a stop
timeout and display sleep. The first recorded a wake and an undrawn
NotificationShade. Neither run confirmed a visible Launcher3 window.
Both were stopped after collecting startup evidence.

The development kernel source at e136b3f and the rebuilt kernel contain
the Apple spin-table CPU stop and kill operations. The running Orchard
kernel also exposes smp_spin_table_cpu_die. Generic kernel trees without
these operations are not representative. No physical two-CPU return
has been demonstrated.

The fast restore archive begins 318e763a. The separate USB recovery
initrd SHA-256 is `8e0edbdb59ce1fda049e01558c0549e33a426f204e760dd6b598d168030b1d63`.
The packaged ARM64 shell passed six simulated storage failures, four
cleanup failures and six USB/recovery-state cases. In the one-CPU VM,
the attach-data failure was observed at 47.9 seconds, return announcement
at 50.9 and Orchard kernel and init at 53.4. These are kernel log
observations in a VM with no physical USB controller or Omarchy root.

The two-CPU recovery kernel built successfully with the saved ABI and
configuration. The compressed test kernel digest was
`b6349d852b9a118b8c6beac782ce84a616cb73eb1ce20efd9f7df8b95511a960`.
In the injected two-CPU run the timer appeared at 1.2 seconds, recovery
armed at 4.2, the failure at 29.2, the return announcement at 32.3,
then Orchard kernel and init at 34.0. The host ended this disposable
guest after collecting all return markers. The single-core comparison
overlapped a kernel build, so the two times are not a scaling benchmark.

In the separate two-CPU timed test with the unchanged vendor and VKMS,
the guest armed recovery at 4.2 seconds. First stage ran at 29.2,
second stage and enforcing SELinux at 30.2. SurfaceFlinger terminated
at 120.3 and logd contained Vulkan RenderEngine initialization aborts.
A separate 10 ms poll of the guest kernel log captured the trial deadline
request. The primary observer detected Orchard kernel at 301.4 and
Orchard init at 303.4 seconds. This guest did not finish Android startup.
The timer is unconditional and the VM has no physical PowerVR device.

On the J72t, Orchard's boot reader verified all six entries after adding
dev-j72t-android-8e0edbdb, including the four prior Android profiles and
the unchanged Omarchy default. This added the one-CPU profile with
j72t.usbtrace=1 and the 300-second trial timer. No injected failure,
virtual graphics overlay or experimental two-core kernel was installed.
The Pi observer identified Omarchy and the SSH check confirmed Orchard.
The new failure reports have not been observed over a physical USB link.

The installed root is a read-write NVMe filesystem. Both the live
device tree and the installed trial DTB lack apple,ans-kexec-handoff
and apple,ans-dart-handoff. Orchard's installed-system restart notes
describe these on J71t. The checked J72t candidate's pcie-apple-h9p.c
documents a warm profile without NVMe. No attempt was made to detach
the live root, force a reset or change the default.

## Physical Android Vulkan offscreen test, 2026-12-27

On J72t in Omarchy, the isolated ARM64 Android probe loaded the fixed
vendor Vulkan HAL and identified PowerVR Apple A9. Two separate runs
completed the render pass, transfer and fence wait and matched every
RGBA channel at all 4,096 pixels. The expected output was 713 opaque
yellow pixels at the specified offset and 3,383 opaque blue pixels.
The GPU fault counter was zero before and after. Omarchy also used
the GPU during the test, so total job counts cannot measure probe speed.

The original enumeration-only binary rebuilt byte for byte and passed
again. The test still needs the explicit library path and the vendor's
experimental Mesa opt-in. The linker warned about the missing generated
configuration and Mesa warned of nonconformance. This establishes a
limited offscreen color attachment and readback path. It does not test
application shaders, Android window surfaces, compositor presentation,
the native Android boot or the physical screen. Omarchy stayed running.

## Init handoff diagnostics, 2026-12-27

The recording of the storage trial showed the first-stage-init checkpoint
at 12.20 seconds. The sampled image at 12.235 seconds had gone dark.
No fatal error could be read. On Omarchy, the packaged BusyBox removed
an unbound test gadget and unmounted private configfs, proc, sysfs and
devtmpfs mounts successfully. Those checks did not disconnect a live
USB controller. A connected gadget remains an untested difference.

The separate 75d69a92 diagnostic trial changed only j72t-preinit in the
unpacked archive. The four simulated cleanup failures and six storage
failures passed, along with the simulated success paths. The live Orchard
reader verified the additional entry and preserved the default and existing
payloads. The handoff trial has not been booted on the physical iPad.

| Timed guest observation, seconds | Baseline | With synthetic root PARTUUID and ro rootflags=noload |
| --- | ---: | ---: |
| First-stage init | 34.2 | 36.2 |
| Second-stage init and SELinux enforcing | 36.2 | 37.2 |
| Orchard kernel | 302.1 | 302.0 |
| Orchard init | 303.1 | 303.0 |

Both guests used one CPU, the same kernel and verified system and vendor
images, virtual NVMe and VKMS. The second guest also reported adbd at
117.3 seconds. Its Vulkan RenderEngine initialization repeatedly aborted.
Both observers passed the return criteria. Neither reached Android boot
completion. The second guest was stopped after observing Orchard init.
The comparison does not reproduce the tablet's immediate return.

## Physical fast trial and follow-up diagnostics, 2026-12-27 UTC

On the second cold start Orchard reported starting Android 16 J72t fast
trial. The Pi saw the diagnostic ACM interface on the physical tablet.
At 03:27:20 the tablet reported recovery armed and storage drivers starting.
At 03:27:21 it reached storage protection, filesystem check and image check.
At 03:27:24 it reached image mounts and temporary storage. The preceding
system and vendor digest checks and read-only loop checks therefore passed.
USB disconnected at 03:27:30 and Omarchy reappeared at 03:27:32. SSH
confirmed the Orchard kernel. No five-minute timeout had elapsed.

The last recorded marker precedes creation of temporary storage. It does
not identify the failing command. No final failure or first-stage marker
was captured, and no pstore record was available. Repeating the packaged
restore operation in a private RAM mount on the iPad took 5.313 seconds
and verified both data and metadata. That test did not run Android init.

The separate storage trace trial retains the fast trial kernel and image
pair. The installed Orchard reader accepted all four entries with the
Omarchy default preserved. The packaged ARM64 shell passed six simulated
failure cases and a simulated success. In a one-CPU guest using the
unmodified vendor image, virtual NVMe and VKMS, first-stage init appeared
at 33.3 seconds and second-stage init and enforcing SELinux at 34.3 seconds.
adbd appeared at 116.4 seconds. Vulkan RenderEngine initialization
aborted in the virtual display environment. SurfaceFlinger and Zygote
terminated at 139.4 seconds. The Orchard kernel and init appeared at
301.6 and 302.6 seconds. Only the timed return passed.

On a subsequent physical storage trace boot Orchard selected
dev-j72t-android-eb48b5ab. USB diagnostics started at 13:08:49 UTC.
At 13:08:54 restore-templates appeared. At 13:08:59 the Pi received
attach-data, attach-metadata, verify-writable, detach-volatile and
first-stage-init. USB disconnected at 13:09:00. Omarchy reappeared at
13:09:02 and the Orchard kernel was confirmed over SSH. The one-time
selection was removed and the original default checked. The last marker
precedes gadget teardown, unmounting proc, sysfs and devtmpfs, and exec
of /init. The log cannot distinguish those steps from an early Android
reboot. The five-minute timer does not explain this short return.

Under Omarchy the pinned Android allocator initialized against the fixed
vendor pair. An isolated Android HAL query without the vendor environment
returned zero devices. Reproducing the experimental Mesa opt-in found in
the actual vendor init file returned one PowerVR Apple A9 device twice.
The test uses an explicit library path in a private namespace. The linker
warned about missing generated configuration and Mesa warned about Vulkan
nonconformance. Neither Binder nor rendering nor presentation was tested.

## Startup comparison and physical staging

Elapsed seconds to first observation in separate QEMU runs using the
same staged images with the disposable software graphics overlay.
Structured log events can lag by a polling interval. Runs overlapped
on the host. Individual timings are observations, not guarantees.

| Observation | One CPU | Two CPUs | Two CPUs with new verifier |
| --- | ---: | ---: | ---: |
| First-stage init | 69.5 | 86.3 | 40.4 |
| SELinux enforcing | 76.5 | 93.3 | 46.4 |
| Second-stage init | 76.5 | 94.3 | 47.4 |
| Launcher3 process | 778.0 | 420.2 | 386.6 |
| Boot animation stopping | 778.0 | 435.9 | 402.1 |
| Init boot-complete action | 789.0 | 434.2 | 404.1 |

The single-CPU observer recorded completion before the host shell lost
access to its script during cleanup. Subsequent runs used private snapshots.
Both dual-CPU harnesses exited successfully. The fast dual guest showed
FallbackHome, a sleep transition, a HOME request and Launcher3 pause
and stop timeouts. The HOME request did not prove display.

With the physical one-CPU constraint and 300-second timer in the separate
VM test, the fast ramdisk reached first-stage init at 44.8 seconds,
SELinux and second-stage init at 51.8 seconds, SurfaceFlinger at 145.9
seconds and adbd at 166.9 seconds. Orchard kernel and init followed at
302.8 and 304.8 seconds. This guest did not reach Android boot completion.
The return ends at Orchard init without a real Omarchy root filesystem.

The original 780-second timeout would have missed the single-CPU
completion by nine seconds. A running Launcher3 process alone does
not establish a displayed or focused home activity.

On the physical J72t under Omarchy the prior BusyBox image check took
18.797 seconds. The new static ARM64 tool took 2.794 and 2.267 seconds,
then 2.729 seconds when extracted from the packaged initrd. These are
cached component tests. A minimal chroot passed good fixtures and
rejected a modified vendor fixture. The Pi rebuild matched byte for byte.
Only j72t-preinit and bin/verify-images changed in the unpacked archive.
The real Orchard reader validated all three entries after the separate
fast trial was added. Omarchy remained the default. Both physical trials
retain the one-CPU requirement and 300-second timer.
During the first physical restart the Pi automatically selected the existing
Omarchy default. That attempt did not select Android. The fast initrd
digest still matched after the tablet returned to Omarchy.

## Extended cold-entry VM test

The first 780-second guest mounted the test partition read-only as
nvme0n3p3. The live checks now resolve namespace ID 1 independently
of the enumeration suffix. The installed entry and original Omarchy
recovery kernel, initrd, command line and filesystem binding matched
in a read-only comparison. On the A9 under Omarchy, the optional CRC32
and CRC32C instruction check passed. Both kernels enable CRC emulation.

Android first stage appeared at 66.3 seconds and second stage at 73.3.
System Server started, processed first-boot verification and started
SystemUI. Android reported displaying Settings FallbackHome. Launcher3
received the home role and its process started for TouchInteractionService.
BootAnimationStopTiming began at 763.313 guest seconds. Neither a displayed
Launcher3 activity nor init boot completion was confirmed. The harness
failed for missing SurfaceFlinger and boot-complete milestones. A separate
structured SurfaceFlinger log showed Enter boot animation from PID 551.
The revised observer checks this event and tracks the temporary screen,
launcher process and displayed activity separately.

The guest retried USB binding without a matching UDC. Android reported
missing USB management and thermal interfaces in the device manifest.
Neither was established as the cause of a startup failure. No physical
Android boot is inferred from this guest.

## Physical panel trial and separate Orchard entry

At 02:33:44 UTC on December 27 the installed system requested kexec.
The Pi lost USB at 02:33:48. No early marker or Android USB appeared.
DFU appeared at 02:37:18, before the five-minute deadline. The next
observations were Recovery, m1n1 and Omarchy at 02:37:45. The previous
journal stopped during shutdown and pstore was empty. This trial does
not establish the last instruction executed or automatic recovery.

Orchard's RAM restart helper refuses a registered NVMe controller.
Its S8003 H9P shutdown code describes no storage handover. The installed
system had nvme0 active. The live audit now returns a failure for
incompatible restart sources even if the files pass verification.

The panel ramdisk passed twenty pixel pattern checks using the packaged
ARM64 BusyBox. The isolated VKMS guest reached first and second stage,
enforcing SELinux, SurfaceFlinger and adbd. Orchard kernel and init
returned after 302.6 and 303.6 seconds. No Android boot completion was
observed. The VM does not expose the physical ADBE panel.

After recovery a separate optional entry was added. The initial
whole-disk reader failed validation and the installer removed its new
files. With direct reads the Orchard reader accepted both entries twice.
The original loader config, entry, kernel, DTB and initrd hashes were
preserved. No fresh boot of the new entry has been verified.

## Live hardware comparison and staged graphics follow-up

On December 27 UTC the J72t running Omarchy passed the expanded
`check-orchard-pair.sh --fixed-composer` checks with the 5a8935f7 and
98d32674 pair. The installed s8003-j72t DTB matched the trial hash.
The live tree had an 18 MiB no-map NVMe reservation at 0x87ee00000.
The trial uses one CPU for recovery on this two-core tablet. The embedded
kernel config passed the built-in and module checks in
`test-orchard-android.py`. No kernel or boot entry changed on the device.

The touch controller reports iPad6,11 Touchscreen. Its sanitized name
selects the supplied IDC. The eDP panel reported 1536 by 2048. ADBE was
on card1 and PowerVR on renderD128. The backlight path matched the HAL.
All six Apple firmware files and the BCM4355 Wi-Fi binary matched
Omarchy. The kernel renamed wlan0 to wld0 under Omarchy. Wi-Fi Direct
firmware setup logged error -52. The speaker codec and sensor checks
verified driver and device presence only. Android audio routing, wireless
connectivity, input, charging and scanout still need physical tests.

For software graphics the guest now requests the same two renderer JIT
permissions as the isolated reference VM. It removes the stale precompiled
policy in the guest copy. Android init rebuilt the policy and enforcing
mode was observed at 73.3 seconds. The tests checked unchanged source
images, patch declarations and the exact policy delta for both vendor
versions. SurfaceFlinger started at 159.3 seconds and entered the boot
animation. Zygote finished preloading. System Server completed phase 100
and Package Manager began processing Launcher3QuickStep and SystemUI.
No repeat of the earlier graphics crash was observed. The timer returned
to Orchard kernel and init at 302.9 and 303.9 seconds. No boot-complete
signal or home screen was verified for this trial.

## Restart investigation and replacement probe

The Pi's last test session ended at 01:52:05 UTC on December 27.
The USB disconnect followed at 01:52:27 and the iPad reappeared at
01:52:56 with product ID 12ab. iPadOS 16.7.16 responded. The cause is
unknown. No USB overcurrent was reported. The host log cannot distinguish
an intentional restart, a watchdog event and a kernel failure.
The next Omarchy session retained a logind request from omarchy-powerd
at 01:52:10 UTC and a final s2idle entry at 01:52:16 with no recorded
resume. The unscoped journal missed the final kernel entry, so the probe
now checks each boot in the same window too. No pstore record remained.
This identifies a suspend attempt but cannot establish the reset cause.

The installed J72t USB guard held a sleep inhibitor during the image
checks. Synthetic tests covered carrier loss, unplug, battery at 25%,
invalid or missing telemetry and a different board. No forced sleep,
reboot or physical disconnect was used to test recovery.

## Updated display service and VM trial

The 5a8935f7 system and 98d32674 vendor pair passed the read-only
`check-orchard-pair.sh --fixed-composer` inventory on the tablet.
The corrected vendor rebuilt identically twice. Of 485 files and
links compared, only the DRM composer service changed. Both images
are staged separately from the previous pair. Neither is activated.

In the disposable VKMS guest, the older composer crashed in
GetDisplayBoundsMm. With the replacement, first-stage init, enforcing
SELinux, second-stage init, adbd and boot animation preload were observed.
SurfaceFlinger repeatedly stopped with SIGSEGV and SwiftShader
vulkan.pastel.so in frame 1. No home screen was confirmed. The virtual
driver is absent from the physical update. The VM returned to the
Orchard kernel and init at 303.1 seconds. Physical fallback remains
unverified.

The four-case abort-based test below was retired. The replacement uses
the vendor library's get_instance and is_initialized methods directly.
It does not start the service, register with Binder or accept an abort.
The ARM64 probe built twice to the same digest and returned NO_DRIVER
with exit 1 under QEMU user mode with DRM hidden. This tests graceful
failure only. The replacement has not run on the tablet.

## Virtual display with the combined Android pair

QEMU loaded an external VKMS module at 4.2 seconds. First stage, SELinux
enforcement and second stage appeared at 56.3, 57.3 and 58.3 seconds.
Logd showed Zygote preload and SurfaceFlinger startup. The compositor
aborted repeatedly because Vulkan RenderEngine initialization failed.
VKMS supplies no PowerVR device. The return reached the Orchard kernel
at 301.4 seconds and init at 303.4 seconds. Android boot completion was
not observed.

## Historical packaged Android allocator test on the physical J72t

The combined pair passed the four cases in the former version of
`boot/test-orchard-allocator.sh` at commit 86afbe6.
The script runs the packaged ARM64 minigbm allocator from the verified
read-only images in private namespaces with Android's runtime APEX and
an explicit library path. Only selected DRM nodes are visible. Neither
Binder device is exposed. The service initializes the driver before
attempting Binder registration in minigbm's `cros_gralloc/aidl/Main.cpp`.

| Visible DRM devices | Observed result |
|---|---|
| None | Failed driver initialization, exit 1 |
| PowerVR renderD128 | Failed driver initialization, exit 1 |
| Apple ADBE card1 | Reached missing Binder driver, abort 134 |
| card0, card1 and renderD128 | Reached missing Binder driver, abort 134 |

The abort is an expected endpoint only in this isolated test. No service
registered. The VM failure is reproducible when the display device is
absent. This does not establish that the display driver survives the
physical kernel transition or that Android successfully presents frames.

The combined vendor's precompiled policy passed `check-graphics-policy.py`
using libsepol on Linux. The basic directory and character-device access
checks passed for the allocator, composer and SurfaceFlinger. The raw
block-device write control was denied. This does not test individual
ioctl filters or the policy and labels actually loaded at runtime.

## Physical minigbm allocation check

The Raspberry Pi compiled `orchard-probes/minigbm-j72t.c` against the
patched Android tree's minigbm C sources and Linux libdrm. On the J72t
under Omarchy the ADBE backend created 1536 by 2048 buffers with 6144-byte
strides in XR24, AR24, XB24 and AB24. The PowerVR render node imported
each PRIME file descriptor. XR24 and AR24 retained scanout eligibility.
XB24 and AB24 resolved to texture use without scanout, as intended for
client composition. No modeset or visible presentation was attempted.
This exercises the Linux backend, leaving Android's binder allocator,
SELinux access to DRM, SurfaceFlinger and actual presentation unverified.

To reproduce on an ARM64 build host, set AOSP to the patched checkout
and PROBE to the absolute C source path. Run the resulting binary as
the active Omarchy desktop user only on the J72t with ADBE on card1 and
PowerVR on renderD128.

    cd "$AOSP/external/minigbm"
    gcc -Wl,-z,max-page-size=16384 -std=gnu11 -D_GNU_SOURCE -D_FILE_OFFSET_BITS=64 \
        -I. -I../libdrm -I../libdrm/include/drm ./*.c "$PROBE" \
        -l:libdrm.so.2 -lpthread -ldl -o /tmp/j72t-minigbm-test

## Combined Orchard development trial, 26 December 2026

The J72t development vendor lacked the software KeyMint and Gatekeeper
APEX packages, J72t fstab and power service found in the startup vendor.
An offline rebuild used the latter as the base. All 41 driver modules
and four index files matched the development vendor, and no extracted
file content differed outside the module directory from the startup base.
All 15 startup modules resolved and the dependency graph had no cycles.
The two early NVMe modules and 41 vendor modules matched 3,638 versioned
imports against the saved development timer kernel symbol table.

The new vendor measured 100,663,296 bytes with SHA-256
`1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d`.
The 1,409,286,144-byte startup system stayed unchanged. The pair was
staged separately under `/j72t-android-stage-5a8935f7-1a98dccd`. Both
digests, read-only mounts, ARM64 executable headers, J72t properties,
USB controller and security package presence passed on the running
tablet. The new preinit passed in inspection mode only. No kernel was
loaded for this test. On Omarchy a 16 KiB display buffer exported by
ADBE was imported by the PowerVR render node. This does not establish
Android composition, scanout or rendering.

In the isolated guest with the combined ramdisk, the observer saw Android
init stages at 56.2 and 57.2 seconds. SELinux entered enforcing mode.
Guest logs showed security service lookups and a running adbd. The
minigbm allocator reported driver initialization failure without the
Apple DRM devices. Its restart cycle terminated SurfaceFlinger and
Zygote. No home screen or boot completion was confirmed. The timed
return reached the Orchard kernel at 302.4 seconds and its init at
303.4 seconds. This guest has no installed Omarchy root. No return on
physical hardware has been demonstrated.

## Follow-up trials, 26 December 2026

Two one-shot handoffs were requested from the running tablet. Both lost
USB and neither produced evidence of Android or automatic recovery.
The second had early serial diagnostics enabled. The Pi recorded USB loss
at 00:57:27 UTC on December 27, DFU at 01:03:47, then a fresh Orchard
startup and Omarchy at 01:05:11. The previous journal stops during
shutdown. There is no persistent panic report. A black display cannot
locate the failure. No default boot entry was changed.

On the recovered tablet the active USB functions were NCM and ACM.
The SSD was bound to the PCI nvme driver. The development pair passed
both on-device SHA-256 checks in its own directory. Its J72t DTB matched
the installed Orchard template byte for byte. The Orchard 0.4.5 reference
reader accepted a synthetic entry and rejected RAM arguments without
a root partition. No Android root partition was created.

The recovered J72t accepted an unbound diagnostic NCM and ACM configuration
and released it with the original USB link still configured. The RAM
restart inventory found nvme0, powervr, apple_vxd and apple_aop active.
This excludes Orchard's RAM-only restart helper in that session. It does
not identify the precise point where the previous kexec attempts stopped.
The development images mounted read-only with journal replay disabled in
a private namespace. ARM64 init, app_process64 and surfaceflinger passed
ELF checks. The checked Android USB controller matched the live UDC.
Package presence does not prove execution or graphics acceleration.

The isolated staged NVMe guest with the original pair reached Android
first and second stage, enforcing SELinux, Zygote and the return kernel.
Graphics allocator failures occurred without a guest GPU. A further run
with the USB retry reached first stage at 53 s, second at 54 s, Zygote
at 145 s and Orchard init at 336 s. Its host log and wrapper failed
during disk pressure and a live script edit. These were observer readings,
not a clean test exit. Neither run demonstrated boot completion or Apple
hardware behavior. The guest had no installed Omarchy root.

## Physical J72t Orchard session, 26 December 2026

The physical tablet was reached over USB from the Pi while already running
Omarchy. Orchard 7.3.0-rc1 apple-16k passed the installed entry, root
binding, boot partition, kernel, initrd and board checks. Arch Linux ARM
signed dtc and kexec-tools were extracted into tmpfs for inspection.
No kernel was loaded during this initial inspection. The original firmware FDT and Linux live tree
matched on the checked properties, including three RAM banks and the
PCIe link to a separate 18 MiB NVMe reservation. The initial host trial
fit the checked bank capacity. This does not establish actual placement.

The kernel registered PowerVR and Apple ADBE. The enabled eDP connector
reported 1536 by 2048. Vulkan instance creation and device enumeration
returned success with one device, PowerVR Apple A9. Mesa warned that
this is a nonconformant testing implementation. The PowerVR debugfs
apple_jobs retired_total counter advanced from 11,212 to 11,954 in
38 seconds. Geometry and fragment counters each advanced by 371.
Both fault samples were zero. The DRM client list included labwc.
This demonstrates Linux GPU activity. Frame correctness, Android
acceleration and GPU compute remain unverified. Linux listed a
touchscreen and an iPad5 Speakers card. Wi-Fi reported carrier with
increasing RX and TX packet counts. Lightning was online with a 500 mA
limit. The battery alternated between charging and discharging at 51%.
These observations do not establish touch events, audio playback,
suspend/resume or sustained charging.

The live recovery capture passed digest and host readback. The two older
Android pairs on the tablet differed from the startup ZIP. The separate
staging experiment uses a new directory and leaves both originals alone.
The system (1,409,286,144 bytes) and vendor (91,463,680 bytes) files
were independently read back on the physical tablet. Both passed the
clean ext4 header and full bound SHA-256 checks. The directory was on the
expected Omarchy partition and both files were root-owned mode 0400.
The staged host trial passed independent CPIO extraction and recovery
file comparison. Its 39,672,190-byte capacity check passed against the
live memory banks. The installed files matched the capture again after
transfer and the kernel reported no pending handoff.
All device-specific captures and assembled trial files remain private.
The later handoff attempts are recorded above.

## Native Android startup on emulated NVMe

### Samsung One UI Home, 26 December

**The signed Samsung launcher still crashes in the offline VM.** The
J72t project still runs Android 16 AOSP. There is no verified Samsung
system for this iPad. No change was made to the iPad, the installed
Omarchy boot path or either original VM image.

The [community Galaxy Tab S9 image](https://github.com/Nekover2/OneUI8-Tablet-GSI)
reported SM-X710, Android 16 and One UI 8.0. The compressed file matched
the published SHA-256. Its Home, desktop launcher and Settings APKs
passed Android's signature verifier. Its SystemUI APK failed the v3
integrity check. The image's init, app_process64, libandroid_runtime.so
and libandroid_servers.so had 4 KiB LOAD alignment. The J72t kernel uses
16 KiB pages. The donor OS was never booted or flashed.

Only the signed Home APK (17.0.11.95) was added to a temporary copy of
the four-core VirtIO tablet guest. The test rejected a different APK from
the same signer. The DEX comparison found 1,157 external class references
in the donor framework. Of these, 74 were absent from the J72t framework
jar. Comparing the donor with itself found zero missing classes.

Android reached the boot-complete action by 202.7 seconds. The chooser
showed One UI Home and Quickstep. Selecting Samsung Home for one launch
started `com.sec.android.app.launcher`. Two processes failed during
initialization with `NoClassDefFoundError` for
`com.samsung.android.feature.SemFloatingFeature`. Quickstep subsequently
displayed a complete home screen. The missing class was the first confirmed
blocker. Other static references may be optional. See the
[offline probe instructions](boot/README.md#tablet-startup-and-third-party-home-testing).

The 600-second test observed one start and no exits for Zygote, the VM
composer, the allocator and SurfaceFlinger. The separate Home check
correctly failed the run. Afterward the unchanged system and vendor
input hashes matched both original profiles.

#### One UI Home compatibility tests

The first compatibility guest included a small Java library implementing
feature lookups, logging and a subset of public Android device information.
The launcher APK matched the original file after staging. The four new
class names occurred in the earlier set of missing framework references.
This does not establish full API coverage for any of them.

The VM observed boot completion by 192.3 seconds. The launcher process
loaded both feature tables with zero device declarations, as expected for
this guest. It advanced past the original error and failed when calling
`android.os.Debug.semIsProductDev()`. The live exception identified the
missing static method. WSL stopped before the scheduled end of the run,
so that run has no final stability verdict.

The second test framework added the missing public method using
`Build.IS_DEBUGGABLE`. The comparison found 35,727 class definitions in
each framework and the same names in both. The only new member in Debug
was the public static boolean query. The VM test checked the replacement
framework and all 45 matching ART files against the local build and read
each file back before booting.

This second guest reached Android boot completion by 205.4 seconds.
Two launcher processes reached device performance setup and failed
to resolve `com.samsung.android.os.SemDvfsManager`. Editing the active
shell script interrupted its final checks after QEMU stopped. This run
has launch evidence and no final stability verdict.

The third guest used the same framework and added the performance
adapter. The Android boot marker appeared by 208.8 seconds. After
selecting One UI Home for a single launch, process 2650 initialized
both feature tables and found Android's performance hint service.
No measurement establishes a successful hint or a speed improvement.
The launcher's Edge panel repository then needed
`com.samsung.android.cocktailbar.CocktailBarManager`. All 25 fatal
exception records, from 25 distinct launcher processes, named this
class. No Samsung Home display event was observed.

The 600-second test reported one start and zero observed exits each for
the graphics allocator, composer, SurfaceFlinger and Zygote. The launcher
test failed independently. The VM showed a storage warning in its
temporary data partition. The three source hashes for the VM system,
VM vendor and Home APK still matched after the run.

The direct member comparison found 117 distinct `sem*` method and four
`SEM_*` field signatures on Android classes. The original platform API
list contained none of those signatures. The test framework listed
`Debug.semIsProductDev()`. The other 120 references are candidates for
investigation, not a count of required fixes. This comparison excludes
the separate Samsung classes and calls made through reflection.

#### Edge panel lookup and display configuration

The next 600-second VM trial provided an empty catalog for the absent
Samsung Edge service. Android reached boot completion by 197.4 seconds.
Each of the four monitored services started once without an observed exit.
The automatic chooser detected the Samsung row but did not verify the
final button state. Guest keyboard input continued during the trial.
The process log independently confirms Samsung startup. PID 2263
queried the Edge catalog and then failed in the display wrapper.
All 11 sampled fatal exceptions named the missing integer field
`android.content.res.Configuration.semDisplayDeviceType`. No working
Edge panel or Samsung Home screen was observed.

The earlier inventory omitted lowercase field names. Including them
found 117 methods and nine fields. The Edge guest's platform API list
matched one of these 126 signatures. A separate display experiment now
matches two. The field uses −1 as a project-defined unknown value.
The build verified 35,727 classes. Rebuilding the stale optimization
profile with the revised framework removed a DEX checksum error.
The compiler still reported 53 field lookup warnings. The new set of
46 files passed the host profile and target metadata checks and was
rejected under the earlier profile as expected.

The 600-second display run then booted Android by 194.5 seconds.
The revised framework retained the same 35,727 classes. The DEX
declaration check found a public final integer display field and the
public static Debug method. The earlier framework failed the display
check as expected. The chooser confirmed a one-time selection. The
graphics allocator, composer, SurfaceFlinger and Zygote each started
once without an observed exit. All 25 recorded launcher failures now
referenced `com.samsung.android.app.SemRoleManager`. No Samsung Home
display event was recorded.

The launcher references the role manager constructor and
`getRoleHolders(String)`. Its role strings include Home, dialer and SMS.
The adapter compiled against API 36 and passed 12 assertions with
simulated services, including missing services, a system chooser,
an existing default, an unavailable role and a denied lookup. These
host checks do not establish the actual Android role assignments.

The role trial reached Android boot completion by 192.3 seconds. Process
2294 logged a default app lookup and failed on UserHandle.semGetIdentifier.
The 600-second run yielded 24 sampled launcher exception records from 21
process IDs. One sequence had two versions. All pointed to the missing
method. Each monitored Android service started once without an observed
exit. The next build delegates five user ID calls to Android's existing
UserHandle functions. The subsequent VM trial is recorded below.

#### Offline scan of the signed launcher

The four Home DEX files define 30,847 classes. All 49 inputs, including
the boot class path, two optional window libraries and the adapter, were
reused on a second scan. Replacing the framework reused 48 inputs.
The scan examined 32,814 distinct class references, 216,581 method
references and 191,461 field references. It resolved 472 through
inheritance and listed 24 duplicate class names.

| Unresolved reference category | Role trial | User ID build |
| --- | ---: | ---: |
| Classes | 162 | 162 |
| Methods on known classes | 220 | 215 |
| Fields on known classes | 14 | 14 |
| Members of absent classes | 422 | 422 |

The five removed findings are the five UserHandle aliases. No other
reference changed status. The new framework retained 35,727 classes,
seven verified public additions and 45 matching ARM64 runtime artifacts.
The compiler still emitted 53 field lookup warnings. The single ARM64
library in Home has 16 KiB load alignment. Its four required global
symbol names were found in the guest's dependency libraries. These are
static checks. They cannot verify runtime linking, permissions, service
availability, optional code paths or a working Samsung home screen.

#### UserHandle trial and platform access checks

The four-core guest with the five aliases reached boot completion by
192.4 seconds. Over 600 seconds the allocator, composer, SurfaceFlinger
and Zygote each started once and had no observed exits. All 16 sampled
launcher exceptions named the no-argument DeviceStateManager constructor.
The guest runtime explicitly denied linking to that blocked platform
constructor from the launcher's classes2.dex. The constructor exists.
The previous UserHandle crash did not recur. No Samsung Home display
was verified. Platform API restrictions and app signatures were unchanged.

The [offline scan](boot/README.md#reuse-the-launcher-scan-between-builds)
now joins each resolved reference to its declaring class and the build's
API flags. It recognized 9,838 SDK references, 343 blocked references,
69 with maximum target SDK flags and 125 other non-SDK references.
Only the device-state denial above was confirmed as this startup failure.
Of 1,350 missing or flagged symbols, the cached disassembly identified
instructions for 1,314. The remaining 36 may include type-only references.
The caller index locates instructions and cannot prove reachability.

The manifest comparison counted 183 distinct permission requests.
Android declared 81, including 57 with signature base protection, and
Home declared nine. The other 93 were absent from these two manifests.
Other packages may declare them. No permission grants were inferred.
All 18 host checks passed, including inherited member flags, manifest
classification, overloaded call sites and rejection of an unrelated APK.

#### Physical boot readiness

The Pi read DFU descriptors matching J72tAP and S8003. The detector
returned its expected status 3. It sent no boot payload. No installed
Orchard capture matching the required six entries was found in the
14 ZIPs checked in the development workspace and local output tree.

The separate native development archive passed kernel, initrd, init,
NVMe module, image digest, filesystem header and mount policy checks.
The offline recovery test rejected 25 invalid inputs and passed the
independent archive readback using a synthetic Orchard installation.
The new `prepare-return.py inspect` command stopped on a host without
the iPad device tree. Nine platform tests, nine Home tests and three DFU
tests passed. These are host results.

The first physical step needs the running Omarchy installation. Verify
the actual boot entry, device tree, 18 MiB NVMe reservation and kernel
handoff support there. Capture and check the installed return files
before attempting a trial. Physical recovery, live storage protections
and an Android boot on the device remain unverified. The VM-only Home
experiment is separate from this archive.

### Unpaired J72t startup bundle

System SHA-256 `bdce1d1861891ec736c928fe2ce54407d29e3125794f2970294a2a97bbabac2e`
with vendor SHA-256 `0768fd8af3745f3cc61ccafb6ee3db2aa2f4d38028a5164d03aa22f202b78638`
passed the tablet overlay and launcher checks, firmware and graphics
input checks, module comparison, policy digest checks and 16 KiB scans.
The bound ramdisk passed two valid RAM layouts, rejection of 13 invalid
layouts, the filesystem header checks and both rebuilt volatile filesystem
checks. This host-only pair contains no One UI APK. The physical boot and
recovery path remains untested.

### J72t tablet home and display checks

The [tablet layout](j72t-ui-product/tablet-home/README.md) uses Android 16
API 36, AOSP android-16.0.0_r1. The retained platform reports a 2025-06-05
security patch. This is a development image for disconnected tests.

The four-core Orchard VM uses synthetic PSCI, 2 GiB of guest RAM and
ARM64 TCG. A one-core run had reported boot completion by 335 seconds.
A four-core trial observed the corresponding init action after 196.8
seconds but entered suspend. A trial with precompiled Launcher3,
SystemUI and Settings observed it at 197.1 seconds. The first full
Settings list appeared by 32.1 seconds and a second list by 8.1 seconds.
That experiment later lost System Server, so the extra 115 MiB of
precompiled app code is omitted from the tablet images. Neither test
demonstrates a one-minute boot or phone-class launch times.

An intermediate trial at the hardware density of 320 dpi selected a
phone layout on the half-resolution virtual panel. It reached the
launcher but restarted Zygote during the Settings test. The kernel
logged denied execmem requests by the System Server render thread.
The crash had the same two SwiftShader frames seen in the precompiled
trial. The VM tablet profile disables recent-task snapshots to avoid
that rendering path. The security policy is unchanged by this setting.

At 160 dpi the virtual panel selected the 6 × 5 tablet layout. Android
reported boot completion after 173.3 seconds. The dock, clock and date,
app drawer and Settings appeared in captured frames. The list was
visible by 26.1 seconds after Meta+I. The screen was off during the
repeat measurement. The allocator, composer, SurfaceFlinger and Zygote
started once each without an observed exit in the ten-minute trial.
The virtual data volume showed a storage warning. The tablet renderer
chose a legacy extra-large search widget and only five dock slots were
visible. The subsequent image supplies an sw600dp search layout and
places Settings beside Calendar.

The final tablet image below reached init's boot-complete action by
184.5 seconds. A complete launcher frame was captured 327 seconds
after starting QEMU, following wake input and dismissal of the storage
screen. The clock advanced, the tablet search pill replaced the old
extra-large widget and all five favorites were visible. Ctrl+A opened
the nine-entry app drawer. Settings showed a readable list by 26.053
seconds on the first launch and by 8.067 seconds after returning home
and reopening it. A later frame showed the home screen again. These
times bound when content was visible in the sampled VM frames.
The final 600-second harness passed. Each of the four monitored
services started once with zero observed exits. The captured kernel
log showed no execmem denial or system suspend in that window.

The native allocator and display tests passed five mocked DRM ownership
cases and three headless display dimension cases. A minimal repack of
the retained vendor tree lacked the widget feature and power service.
The rebuilt host-only reference pair passed the UI file, firmware, GPU
input, module, policy and 16 KiB alignment checks. It uses the PowerVR
HAL and software test credentials. These checks do not establish native
startup, physical graphics acceleration or hardware input.

| Private test artifact | SHA-256 |
| --- | --- |
| Tablet system for host checks | `05e027f497de46c5026981fc812a34e1b9450ed864da3a067bdccfdccf30cbf2` |
| Reference PowerVR vendor | `0768fd8af3745f3cc61ccafb6ee3db2aa2f4d38028a5164d03aa22f202b78638` |
| Tablet system for QEMU | `1918dd36aaefca22bd4c1305b5fdb45a2749aec02d1b1c1a321be7d73213af94` |
| 160 dpi VirtIO vendor | `d45990f2208d12a1163da4760fbaa877887e41a77ec541a61419d7ac0766e02a` |

Do not mix the two pairs. Keep all images, test credentials, firmware
and captures out of version control. Neither pair is a flashable release.

### Visible Orchard VM home screen and Settings

An ARM64 QEMU trial used the Orchard timer kernel, 2 GiB RAM, one
virtual CPU, the paired system image and external VirtIO modules.
The display required CONFIG_DRM_VIRTIO_GPU_KMS and an allocator that
releases DRM master. Without those fixes QEMU showed an inactive output
or the Linux console, respectively. The corrected composer attached
Virtual-1 as primary. SwiftShader provided software rendering.

The animated VM vendor showed the Android logo but did not reach System
Server in 480 seconds. With J72T_VM_SKIP_ANIMATION=1, vendor SHA-256
`d8115f9c66dc4010a268be1a7516d5005fdc74de0e65fa0210cb3c90d3a19459`,
init processed sys.boot_completed=1. The guest displayed the startup
progress bar. Power and wake keys blanked and restored output. After
keyboard and pointer input, ActivityTaskManager reported QuickstepLauncher
RESUMED. A 1024 by 768 QMP capture at about ten minutes showed the search
widget, status bar and launcher icons. Meta+I opened the Settings list.
ActivityTaskManager reported 32.485 seconds to display Settings.

The temporary 780-second harness returned failure because it expected
bootanim to run. The new static profile passed on replay of the full log
and verified the vendor property and both image hashes separately. It
rejected the animated vendor and animated guest log. The integrated
static command has not yet been rerun end to end. Allocator, composer,
SurfaceFlinger and Zygote each started once with zero observed exits.

Private PNG hashes for the home and Settings captures are respectively
`c0919ced948b21e4b6f06a5e50da480574f4204261566e1d36925e93c0d0cd44`
and `759453f00434629b74b22d110aca2438628958fb5587f89eabb16f17d8992afc`.
The trial was slow. Logs showed 35 RCU stall reports, a LatinIME process
death followed by restart, an Android notification assistant restart
request, and launcher pause timeouts. The Gallery tap did
not produce a verified launch. This does not verify native PowerVR,
physical touch, battery reporting, connectivity or iPad startup.

### Android boot completion in the 360-second guest trial

The same paired system and patched SwiftShader vendor reached Android
boot completion. Init processed sys.boot_completed=1 and bootanim exited
with status 0. The allocator, composer, SurfaceFlinger and Zygote each
started once with zero observed exits. The new extended check passed
on the saved log and rejected the earlier 125-second log.

Live logd samples identified Zygote creating system_server (711), phase
600, and Activity Manager launching SystemUI (1146, wallpaper service)
and Launcher3 (1425, Quickstep TouchInteractionService). Both app PIDs
requested graphics services. This does not establish a resumed home
activity, a displayed frame, touch input or a physical iPad boot.
The run used a temporary duration override and separate live sampling.
The integrated sampler was smoke-tested separately on empty guest memory.

### VM display regression

The old SwiftShader composer crashed in GetDisplayBoundsMm while HWC3
enumerated the fallback display. The guest fault address was 0x8. The
matching unstripped build (ba0b5302ce48d7787dbd0234d8d754fc) mapped
PC 0x28238 to the inline GetEdid access and 0x359fc to
getDisplayConfigurations. The staged VM source now returns unknown
dimensions before accessing a missing pipeline. Replaying the earlier
log with four starts and three exits failed the new composer check.

The replacement VM-only vendor SHA-256 is
`8074166ec9d00d29901ca3a686ed9c3b2c232a614039962205166c3eb18e73aa`.
Two 125-second guest logs showed 38 activated APEX packages, bootanim
startup and one start with zero observed exits for each of the allocator,
composer, SurfaceFlinger and Zygote. The first harness encountered a shell
error after saving its log during a script edit. That log passed replay,
and the clean repeat exited 0. Guest memory on the repeat contained
Zygote's end preload and SurfaceFlinger's Enter boot animation messages.
BootAnimation also reported No animation file. No frame was captured.
USB gadget binding failed without an available controller. Launcher,
boot completion and physical GPU operation remain unverified here.

### Earlier comparisons

With an external VKMS module and the same reference pair, the allocator
started once and had zero observed exits during 125 seconds. SurfaceFlinger
and Zygote each started and exited eight times. The guest crash message
identified Vulkan RenderEngine initialization. The kernel display driver
name adbe matches the backend in the packaged minigbm allocator.

With VKMS and a separate SwiftShader VM image using the same 41 modules,
the allocator again had one start and zero exits. Hardware composer
vendor.hwcomposer-3 received SIGSEGV five times. Its restart action
restarted SurfaceFlinger, which in turn restarted Zygote. Both had six
starts and five exits. Neither comparison demonstrates PowerVR operation
or stable UI. The VM-only vendor SHA-256 is
`f1d51ed49e4039e871a03eede50d41ca2a8b91e73cdc21fa5538c1374a36b932`.

The paired system passed the coldboot property wait under enforcing
SELinux. With the base vendor image, keystore2 repeatedly received
signal 6. A separate 125-second VM run used the paired system and a
reference vendor rebuilt with all 41 verified drivers and software
KeyMint and Gatekeeper. It activated 38 APEX packages. The log contained
no repeat of the seeder hang or keystore2 signal, but loop relabel
denials remained. The graphics allocator exited with status 1 thirteen
times and Zygote started thirteen times. No stable Android UI was reached.
The guest had no PowerVR device. This test does not change the base
archive or demonstrate hardware-backed security.

Two runs reached first-stage init, SELinux policy loading and second-stage
init with the development kernel and real system and vendor images. QEMU
assigned the synthetic partitioned namespace different Linux indices.
The revised preinit selects the unique third partition on NSID 1 and
retains the geometry, partition name, UUID and layout checks. This change
was first staged as a VM overlay. The replacement v4 initrd includes
it and waits for all ten storage nodes within the original timeout.

The v4 retest used the packaged preinit directly. It verified all four
loop mount modes, both image digests, first-stage init, policy loading
and second-stage init. Both bootstrap and vendor self-test exited zero.
The hwrng error persisted. Wrong board, empty HMB and missing disk each
triggered recovery in separate VMs. The missing-disk run took 26 seconds.

The isolated run verified read-only system and vendor mounts without
journal replay and writable temporary data and metadata. Coldboot took
0.555 seconds. Both apexd-bootstrap and boringssl_self_test64_vendor
exited with status 0. The guest reported SELinux property and loop device
denials and prng_seeder failed reading hwrng with ENODEV. The observation
ended after 80 seconds. No Zygote, SystemUI or launcher success is claimed.
An earlier diagnostic VM encountered a bus error when its RAM backing
file was reused. The committed harness isolates memory per run.

## ARM64 recovery handoff in QEMU

Two clean runs of `boot/test-return-vm.sh` reached first-stage test init
on the timed Android kernel, observed kexec loaded, and reached a second
test init running the Orchard apple-16k reference kernel. The guest shut
down from that second init. The harness rejected the ordinary kernel
in place of the timed build. Both guests used synthetic initramfs files.
Initial QEMU trials without arm64.nomops stalled or faulted before the
helper ran. The passing configuration uses arm64.nomops on both kernels.
This is a VM setting. No tablet boot arguments changed.

The default test exercises immediate PID 1 recovery via the ARM64 helper.
The separate timer test supplies J72t compatibility strings on a synthetic
virt device tree. Neither test boots installed Omarchy or tests NVMe.
The initial timer using msleep(300000) reached Orchard but failed the
timing check with a final Android uptime of 331 seconds. The development
timer now uses an absolute monotonic high-resolution deadline.
The real-time rerun passed with the last recorded Android uptime at
299 seconds, followed by the Orchard reference init marker and clean
guest shutdown. Sampling once per second does not measure the precise
handoff instant. The replacement also passed immediate return and the
synthetic capture assembly test. An earlier accelerated-clock experiment
stalled at five guest seconds and was discarded.

Three diskless failure trials used the guarded Android initrd with a
test recovery archive appended. All three recorded /j72t-preinit as PID 1,
a kernel transition and the Orchard reference init marker without enabling
the five-minute timer. Cases covered QEMU's incompatible board, synthetic
J72t compatibility with a zero HMB and synthetic J72t compatibility with
an 18 MiB HMB but no disk. The last guest ran for 23 seconds including
both boots, consistent with the 20-second partition wait. These observations
do not identify the exact failing command or verify physical storage.

25 December 2026 · iPad6,12 · J72tAP · S8003 · hardware image snapshot 201ffe9

## Native development kernel · 25 December

Built `7.3.0-rc1-j72t-android-dev16k` from Orchard e136b3f with the
Android patches and ten Netfilter files restored from v0.3.8. The J72t
DTB matched the development reference byte for byte. The compiler warned
about the simple-bus unit address and a missing prototype for
`pvr_apple_g10p_ring_index`. The kernel uses a loadable `powervr.ko`
with Apple support enabled. Hardware acceleration remains untested.

The build produced 108 modules. The host verified 41 selected vendor
modules, two early NVMe modules and 3,638 symbol imports. The first-stage
overlay check passed after adding the missing directory entries. The
earlier 40-driver regression and rejection tests also passed. The timed
copy retained the configuration, release and exported symbol versions.

| Artifact | SHA-256 |
| --- | --- |
| Image.gz | `38633b2a9e311d441ca856f54622e7081e6b03c746d5dce747e3c8cbd7af99c1` |
| Timed Image.gz | `e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8` |
| s8003-j72t.dtb | `e7a0a0c4d77849ea73e15e35b755aec563d57eaa8ba56d6138c898f351189358` |

The new vendor image (77,291,520 bytes, SHA-256
`e2f7e9b6103d11d489d94bb997e3f0954edea4d3cea939b1433c85ad96b2ffa7`)
passed read-only ext4 checks. Readback verified all 41 stripped modules,
their dependency closure and 15 load entries. The 234 regular files outside
the module directory matched the earlier vendor content. Two repacks gave
different filesystem hashes but identical extracted file contents and
symlink targets. The unprivileged extraction did not reproduce ownership.
The first-stage tool accepted the system image, vendor image, init and
storage overlay and marked the staged inputs non-launchable.

Built a separate offline trial initrd with SHA-256
`8ab1dfbf704e6d3489b6535e8e335e5bb2a6b74ac6ffd402c961b66520409533`.
The extracted tree matched the staging tree. Under QEMU user emulation,
ARM64 BusyBox verified both image hashes and accepted their ext4 headers.
It rejected invalid magic, dirty state and journal recovery for each image.
The volatile 384 MiB data and 32 MiB metadata templates reconstructed in
tmpfs and passed digest checks and e2fsck. This trial uses the ordinary
development kernel and has no installed Orchard return image.

The first development ramdisk used mode 0600 for images.sha256.
The revised archive uses 0400 and passed the strict verifier and repeated
ARM64 checks. The private development ZIP SHA-256 is
`183b8f00e6f28f0417a4333e4ea4eeb703660dbeafc2da1e8b1bda0e40552567`
for Startup-Dev-Namespace-HostOnly.zip. This revision supersedes the earlier
development ZIP. Before NVMe module loading, the preinit script now checks
the 18 MiB HMB reservation, empty no-map property and absence of overlap
between the reservation and RAM or between RAM banks. ARM64 BusyBox
accepted two synthetic layouts and rejected 13 malformed ones. The actual
loader allocation still needs verification on the tablet.
Both the original and development profiles passed offline recovery assembly
with a synthetic Orchard capture. The tests rejected cross-profile timers,
incorrect bindings and altered helper bytes. The test discarded its
synthetic recovery ramdisk. No real Orchard return has been attempted.

The development pair passed the 19-file Orchard firmware comparison,
graphics input checks, 15 module startup checks, three policy mapping
comparisons and 16 static SELinux rule checks. The unpacked ELF scan found
1,005 system and 106 vendor executable or shared-library paths. All passed
the ARM64 and 16 KiB load segment checks. Six in-memory alterations of
the Vulkan HAL were rejected. Counts cover regular files directly in ext4,
excluding vendor firmware, relocatable modules and nested APK/APEX payloads.
These checks cannot establish dynamic linking, GPU rendering or service startup.

The nested scan additionally opened 36 APEX payloads (34 system, two
vendor), including 23 inside CAPEX wrappers. All 392 executable and
shared-library paths in the payloads passed ARM64 load checks. Across
118 APKs, all 15 ARM64 native libraries passed both ELF alignment and
uncompressed ZIP data offset checks. Three alternate ABI entries had
same-named ARM64 counterparts and were excluded from the ARM64 count.
The scanner rejected a deliberately misaligned APK library and a package
missing its ARM64 counterpart. This does not test APEX activation.

The previous startup archive still uses its original kernel. The static NVMe host
memory buffer reservation is zero. Verify the live loader allocation and
Orchard return image before any trial. The timer cannot recover an early hang.

**The iPad has not booted Android.** The local images are for private, offline development. They use software-only KeyMint and Gatekeeper, with no demonstrated hardware isolation, reliable fallback or verified boot. Preserve the existing iPadOS and Omarchy installations. Keep the archive private because it contains locally supplied firmware. Do not flash these files or use personal accounts with them.

## Current results

The J72t images and ramdisk passed offline checks. The Android 16 guest
displayed QuickstepLauncher with icons, opened Settings from the keyboard
and returned to Home. App transitions were slow. The VM uses software
graphics and emulated input. No tablet partitions were changed.

### Home screen and keyboard trial on 25 December

The fresh `home-trial` guest used the archived startup system and unpaired
ramdisk, the QEMU kernel and SwiftShader vendor input, five overlays and
simulated audio. It ran with 6 GiB, four emulated CPUs, no host disks and
no guest network. The first run used the default pointer mapping
(`J72T_VM_TABLET=0` in the updated launcher).

| Captured VM image | SHA-256 |
|---|---|
| System after staging SurfaceFlinger | `e0d07ab026bd36ba1ace0379892f54d69277d55461c86e3a3bfaa074b56f247a` |
| Vendor with five overlays | `4836ea05be0dc198726de926368aebfe52c38e9c717b3b857d3c1ddbb63d8927` |

All five resource mappings were present after SystemUI started. The
software KeyMint service registered. Android reported APEX activation,
started Zygote and SystemUI, and delivered BOOT_COMPLETED. The system
server logged 99.762 seconds for 161 packages and 504.360 seconds for
service startup. SurfaceFlinger reported boot completion at 611.580
seconds. These are guest measurements. Host conditions and the guest
configuration changed between runs.

The keyguard transition ended at GONE 31.362 seconds after the Home
request. Taskbar creation followed at 33.790 seconds and the launcher
display event at 57.828 seconds. The saved 1536 × 2048 frame shows the
search widget, icons, status bar and navigation controls. A virtual tap
aimed at Gallery produced a pointer near the center of the screen. Android
reported POINTER mode. Gallery did not open. Meta+I launched Settings,
which reported a 28.485 second display time. Meta+H returned to the
launcher. Full frames confirmed both transitions. Pause and top-resumed
timeouts occurred during the switch to Settings. This run still had
SELinux denials, volume configuration errors and early service lookup
failures. Keep raw logs and frames private.

### Display wake and direct touch on 25 December

The first trial logged a 240,000 ms timeout, then a power-button wake
32.188 seconds after the sleep request. The same system server processed
the wake. Android accepted another Settings shortcut, but the QEMU
display stayed inactive. The second trial added a virtual tablet input
configuration and an atomic display power change in the composer. Both
power commits returned zero and the screen still failed to return.

The MMIO transport uses virtio_device_restore after suspend, which resets
the device. The 2D graphics driver normally restores object backing on
hibernation. The third trial used the same guest ramdisk as the second
with an experimental kernel that also requests this restoration during
normal suspend. It added a local QMP input socket and graphics tracing.

| Third trial component | SHA-256 |
|---|---|
| VM-only kernel | `ac47e38bff5d6a7f8580a6836c622ce3a2d8f34456252de51f64b87b02a38beb` |
| Boot archive | `40cd85d9a803bb4ca965d484614b778b37aa8147a8a5fdb91d3dfa4f117ca16d` |
| System | `8dbf14a048090f39f38fc10cf92e41a5a2dcdf32d8e7b95463276a0b15169b8e` |
| Vendor | `6d3bb4a7b4804a7abd82e880eee6190c71bdcc21bc535a9cabdd1b79ec6f15c6` |
| Composer | `fe165d6980904165ed194e02c13bf771c8da94c14eae3b8c2a99c4d1a086f346` |

InputReader selected DIRECT mode at 1536 × 2048. A QMP touch at (560,
1836) launched Gallery. Android logged its display at 22.735 seconds.
The taskbar tutorial appeared and the guest returned to Home after
dismissing the dialogs. The power key then turned the display off and
the wake request followed 14.803 seconds later. The host trace recorded
28 recreated 2D resources and resumed nonzero scanout. A full frame
showed Home again. A tap at (384, 1836) launched Calendar and its week
grid appeared. System server PID 655 handled both sides of the transition.
The virtual input test covers a single contact. The next trial tested
idle timeout and repeated wake.

Gallery reported no external storage. MediaStore had observed a mounted
primary volume. The log showed vold failing to set the Gallery directory
project ID and ContextImpl failing to create the external cache. The
archived data template had quota support but lacked the ext4 project
feature. The replacement requests project IDs, 256-byte inodes and all
three quota inodes. This change only affects newly generated templates.

### Gallery and idle wake retest on 25 December

The fourth trial used the same VM kernel, composer and vendor image as
the third trial. It booted via the updated launcher with fresh RAM-backed
data and metadata, direct touch and a private QMP socket. The new data
image had a project quota inode. System image timestamps can change
during the SurfaceFlinger staging step.

| Fourth trial component | SHA-256 |
|---|---|
| VM system | `b5d3ac2aa48bacac73b18395815bccd49a4ae9f2f0822fff4202670396831818` |
| Initial empty data filesystem | `6df7bb9d63c665c0675808624090e05a0d960e7dedcab0d58d38bd8985f5fa6e` |

SurfaceFlinger reported boot completion at 610.342 seconds. A saved frame
showed the launcher with icons. The same tap at (560, 1836) opened the
Gallery Albums page. Android logged its display at 24.067 seconds. The
storage dialog was gone and the sampled logs no longer showed the earlier
project-ID or Gallery cache failures. This validates app startup on the
empty test volume. It leaves media persistence and physical NVMe untested.

PowerManagerService logged an idle timeout with screenOffTimeout=240000.
The virtual power key woke the guest 30.326 seconds after the sleep request.
System server PID 657 remained active. The Albums screen returned and a
touch on Home at (1208, 1992) brought back the launcher icons. Both frames
were captured at full resolution. The sampled logs missed the launcher's
display message on this boot, so the launcher result relies on those frames
and the observed response to touch.

A second cycle in the same boot used the power button for both sleep
and wake. The wake request followed 18.233 seconds after the sleep
request. PID 657 continued running. Home returned, and another touch
opened Gallery with the Albums screen visible. Through the second wake
the 15 periodic samples and two extra wake samples contained no fatal
signal, system server executable-memory denial or recurrence of the
Gallery cache error. Other SELinux denials, invalid present fences,
launcher timeouts and skipped frames remain. The three successful
cycles across two boots cover VM screen sleep, wake and interaction.
They cannot establish physical suspend depth, battery drain, device
security, native GPU performance or reliability on an iPad.

## Hardware profile

`J72t-Android16-Startup-HostOnly.zip` contains the Android 16 system and vendor files, SHA-256 manifest, image preflight results, test security service inventory and scope notes. All 35 build files were verified after reading them back from the ZIP. The previous Widgets archive lacks the startup corrections. Use only this newer archive for offline testing. Hardware-specific graphics, Bluetooth declarations and normal framework timeout settings were retained. The emulated graphics library and VM-only patch metadata were excluded from this pair.

| File | Bytes | SHA-256 |
|---|---:|---|
| system.img | 1,409,286,144 | `5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae` |
| vendor.img | 91,463,680 | `c9700ebe1593d5c888fbe0347a6203b5174db5d8af4a951a53c6ba63f201a439` |
| ZIP | 753,569,667 | `697d0fb997e288b045c734b43b6ad783d63c1e5c685286f91ee3be24d564a442` |

The latest pair passed ext4 checks and all 120 required paths and related validations. The preflight now checks the widget feature file against AOSP and rejects an empty feature declaration. Before compiling, DEX contents were checked against the APKs in the image. VDEX files were unchanged. Compiled ARM64 code for SystemUI, Launcher3QuickStep, Settings and TeleService matched across the two test profiles. The binaries support 16 KiB pages. No measurements of real tablet launch time, temperature, battery use or memory pressure are available.

The low-RAM tablet profile now contains the patched second-stage init, seeder configuration and Gatekeeper service mapping. Their digests, SELinux labels, owners and modes were checked in the finished filesystem. There is no paired ADB key. The separate desktop profile is excluded. The loose manifest scan in service-check.json does not inspect the packaged services. The combined services.json report covers the 12 loose manifests and both embedded test APEXes. The checked packages match the Android build and have their expected labels. The combined check found both service declarations and all expected clients. Native service activation remains untested.

The Pi assembled a new first-stage ramdisk with both missing mount directories. Six synthetic filesystem tests passed. The 40 packaged vendor modules and 15 load entries matched the candidate kernel inputs. The kernel, tree, first-stage init and both NVMe modules were checked. The independent archive reader confirmed the two new image hashes inside the bound ramdisk. This is a host-only artifact for offline inspection. The separate timed return kernel is outside this archive. The selected kernel does not provide a tested automatic return path. A bootloader handoff, the live memory and NVMe reservations, a working return to Orchard after failure and native boot remain unproven. The archive deliberately omits an installer and bootloader.

## Previous VM with the backlight fix

- Android handled an absent backlight, completed system service startup, registered input and started the SystemUI process. The first system server timed out and Android restarted its services. A new server unlocked Android user 0. The framework sent BOOT_COMPLETED broadcasts and the display showed the tablet startup message and wallpaper.
- QuickstepLauncher failed during search-widget creation. The stack trace reported a null AppWidgetManager. The vendor image omitted android.software.app_widgets. The new images supply the AOSP declaration that allows SystemServer to start AppWidgetService.
- Other observations included a Bluetooth process abort without a controller, an emulated media volume session timeout, unavailable audio endpoints and an inactivity timeout after 60 seconds. The display turned off. This was a software-rendered VM with no physical iPad devices. No stable home screen was verified in that run.

## VM trials with the widget fix

The isolated QEMU build uses SwiftShader through ANGLE, four virtual CPUs, 6 GiB guest memory, a virtual keyboard and tablet pointer. The virtual keyboard produced a Linux key event in a separate verification guest. The screen monitor uses a brief Shift press in the disposable VM to test input and tries one virtual power button wake only after the Android sleep log and two black frames. The launcher retains the framework watchdog and scales only VM timeouts by 12 to allow for ARM emulation. A successful VM run does not establish native performance. The emulator has no Bluetooth controller and omits those feature declarations.

The booted kernel digest is `8f4b35c13cb29a4141ba1360796276a85b874d7ca87959f0c865ea4d600b3313`. The test system digest is `1708fe15a5b45795ecb2ada3fcacf809a7668b86e93d27bf054e40630d431c08`. The VM vendor digest is `d91efc793f3c301b54b7153c2cb744092a8783fe48d1076f1c43211ebfcdfae9`. Two independent VM vendor repacks matched byte for byte.

The software KeyMint service accepted the matching AOSP test build's metadata and registered. This does not certify the kernel, firmware or device security patch level. The guest remains unverified and has no real accounts. The updated memory detector uses a two-second window with the same stall percentages as before. Separate tests verified all three registrations as UID 1000. Pressure event delivery and recovery under load still need testing.

### Boot and display evidence

The first trial with the widget fix ran system_server PID 677 through Android boot phase 1000. Android started SystemUI, unlocked user 0, delivered BOOT_COMPLETED and allocated Launcher3 widget ID 2. The launcher created the search bar and three shortcut views. The frame capture showed the wallpaper. A 10-second window-manager inactivity timeout then put the display to sleep before the icons could be confirmed. The boot marker alone does not prove a usable, stable home screen.

Android entered sleep with no wake interrupt configured on the emulated GPIO power key. The kernel stayed idle after the power event. A separate test of this same kernel with wakeup-source in the virtual tree confirmed entry into suspend-to-idle, wake after one GPIO power press and an evdev keyboard event. The VM launcher now generates this property for the QEMU power switch only. A further Android trial uses this tree with unchanged image hashes.

### Wake trial on 24 December at 20:18 Eastern

Android finished package updates in 271.6 seconds, displayed FallbackHome, unlocked user 0 and requested QuickstepLauncher. The first wake restored the wallpaper and a status icon. Later virtual power presses produced ON events, but the compositor frames stayed black. Android logged a 10-second window timeout, a delayed NotificationShade and pointer dispatch times over 12 seconds. Keeping the virtual pointer active did not recover the home screen. The private first-wake capture shows no launcher icons.

The trial subsequently recorded three SELinux denials of executable memory for the system server's render thread under enforcing policy. Within 26 ms of the last denial, a system server worker took SIGSEGV with an access error in an anonymous code region. The next five frames were inside vulkan.pastel.so. Zygote exited and a new Zygote began initialization. The evidence points to an incompatibility between the VM software renderer's code generation and the system server's memory policy. Investigate a rendering path that works under enforcing SELinux. No native PowerVR result can be inferred. The Android lock-screen timeout and the renderer fault are separate findings.

#### Sleep and renderer sequence

Offline replay of 20 saved wake-trial samples showed five sleep requests
from system server PID 648. After the fifth request the following events
were recorded. Times use the guest's log timestamps.

| Elapsed | Evidence |
|---|---|
| 2.639 s | First contention record naming the display thread in AbsAppSnapshotController |
| 9.151 s | ANGLE reported SwiftShader in the same process |
| 12.371, 13.187 and 13.909 s | RenderThread reported executable memory denials in enforcing mode |
| 13.935 s | A worker in the same process received SIGSEGV |
| 107.463 s | A wake request was logged after the fatal signal |

Zygote later reported termination of PID 648. The wake request alone
cannot establish recovery. Android 16's TaskSnapshotController checks
whether snapshots are disabled in both screenTurningOff and
snapshotForSleeping. Snapshot activity is a plausible trigger, though
these records do not establish the renderer's calling stack. The later
11 saved display-trial samples contain no sleep request. A live run
through screen off and wake is still required with the snapshot overlay.

### VM trial on 24 December at 20:48 Eastern

The last run used the same VM kernel and system as the earlier widget tests. Three resource overlays disabled task snapshots, set a 180,000 ms lock timeout and set a 240,000 ms display timeout. Android initially logged a SystemUI idmap header warning. Later inspection confirmed all three target and overlay mappings. A mapping alone cannot verify the effective timer or show that the renderer fault is fixed.

| VM vendor version | SHA-256 |
|---|---|
| Input | `d91efc793f3c301b54b7153c2cb744092a8783fe48d1076f1c43211ebfcdfae9` |
| Repack used in this guest | `f5b983b07d448aa8e97b231158565e83df112b196d65a9fc51b07fcaa2709d6b` |
| Normalized repack, built twice with matching bytes | `03a83a23179486d090ff9f37705d224fa0ca79d8ae0e1f47b8e6ec024a9ecdde` |

The three overlay APK digests matched across the guest and normalized versions. The normalized filesystem still needs its own boot test. A separate diagnostic kernel with serial console support produced SHA-256 `387bc9f433f1d7825ba793180a13ad7de103736bd3d7973f9cebcd583588ce5c` in temporary storage. See the [build guide](BUILD-AND-TEST.md) to recreate it.

Android scanned 159 packages in 136.3 seconds. Service startup took 658.2 seconds. Android displayed FallbackHome and requested QuickstepLauncher. SurfaceFlinger reported boot completion after 790.4 seconds. The launcher had pause, stop and service connection timeouts. The last saved frame at 21:04:57 showed wallpaper and a status icon. The operator ended testing around 21:05.

Offline replay found a completed transition from OFF to LOCKSCREEN about 55 seconds after the home request. No QuickstepLauncher display message appeared in the saved samples. No frame confirmed usable launcher icons. The logs do not establish whether the launcher would have drawn given more time. The 10-second window timeout and native renderer crash were recorded in the earlier wake run. Neither event was observed in the available samples of this run.

The two log sets were independently reread in 4 KiB chunks after an initial offline reader crossed a virtual disk allocation boundary incorrectly. The corrected reads matched byte for byte. The wake run contained 21,278 distinct lines and the later run contained 11,961, with zero identical lines across runs. The updated monitor identified the home request, launch delays and lock screen in the later samples, and the server crash in the earlier samples.

## Earlier physical checks under Orchard Linux

| Component | Observed on the tablet | Still open |
|---|---|---|
| PowerVR | Zink on Mesa PowerVR cleared a surface and read back RGBA 64, 128, 191, 255 without a GL error. Mesa marked the driver experimental. | Android acceleration, compatibility and performance |
| Display and touch | ADBE reported 1536 × 2048. The touch interface opened and exposed the matching axis ranges. | Physical tracking and Android input |
| Wi-Fi | Association and gateway replies succeeded, with packet loss and firmware warnings. | Reliability and Android service integration |
| Audio | The PCM playback request completed. | Audibility, recording and routing |
| Battery and sleep | Linux reported battery telemetry and a discharge sample. Suspend-to-idle entered and exited early. | Positive charging, sustained sleep and reliable wake |
| Bluetooth and sensors | Linux enumerated the controller and several sensors. | Pairing and calibrated readings |
| NVMe | Orchard mounted its existing ext4 root. | Android runtime reservations, partition protection and recovery |

## Offline recovery check after shutdown

The private startup archive passed the [guest input test](boot/test-vm-startup.py).
Its unpaired ramdisk enters `j72t-android`. The previous launcher expected
`j72t-android-paired`. The new [recovery profile](boot/README.md#recover-the-guest-from-the-private-startup-archive)
uses the archived folder directly. Both the archived script and a synthetic
paired variant produced valid shell scripts. Five negative cases rejected
the two mismatched folder combinations, writable loop setup, missing hash
verification and an NVMe module load.

Read-only inspection of the system image confirmed the patched init, PSI
library, seeder and service mapping digests and the four compiled app files.
The recovery profile still needs a Linux staging run with the VM graphics
executable and vendor image, followed by a guest boot. This offline test
does not resolve the renderer crash.

## VM screen timeout investigation

The archived APK resource tables matched all four target IDs in the
[overlay list](boot/vm-overlays.list). The framework minimum and SystemUI
lock-screen timeout both default to 10 seconds. The settings provider
defaults to 60 seconds. Task snapshot suppression defaults to false.
[Android 16 SystemUI](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-16.0.0_r1/packages/SystemUI/src/com/android/systemui/shade/NotificationShadeWindowControllerImpl.java#525)
can prevent input from refreshing user activity while the lock screen is
showing. The original Shift taps could obscure the timing experiment.

The archived recovery profile now requests a 180-second framework minimum.
The earlier three-overlay profile is unchanged. The fourth overlay has yet
to be built and checked in Android. Measure the interval between wake or
last activity and timeout, inspect launcher icons and watch for a later
system server restart. Longer display time cannot establish that the
SwiftShader crash is fixed.

## Home screen comparison inputs

The [home screen trial](boot/README.md#optional-home-screen-trial) changes
one more resource in a fresh VM. The archived framework table contains
`config_disableLockscreenByDefault` at `0x0111013d` with a default of
false. The shell profile selection and mapping tests limit its new value
to that trial. All 17 offline display and input tests passed. See the 25 December
trial above for the first live results.

The private VM input ZIP was verified against the retained guest kernel,
SwiftShader vendor image and SurfaceFlinger. Its SHA-256 is
`e0a8a0ea10197dd9b558b85cb85d543f095fc6ecde8be66824977d10eddfe450`.
It complements the startup ZIP. The source tree and host tools are still
needed for staging.

## Storage verification after shutdown

The [read-only checker](boot/README.md#read-only-trial-checks) streamed
both real ext4 images and matched their digests against the manifest
inside the pinned ramdisk. The kernel, first-stage init, two NVMe modules,
loop mount options and reconstructed volatile data and metadata digests
passed. Changing one byte near the end of a temporary in-memory copy of
the real vendor image triggered a digest mismatch. The ZIP was unchanged.

Seven offline test groups passed, including wrong-board, overlapping
memory, mismatched boot and live trees, partition identity, journal and
image corruption cases. The Pi's copy of the archived static DTB matched
SHA-256 `432bb97972e1b954c9c48b58d402fa71aa7db01d7a8ed026e6463162b69d4a9f`.
Reading it with `fdtget` confirmed zero-length RAM and NVMe regions.
The runtime check rejected those values in a simulated device tree.
The iPad's actual bootloader fixups and partition state remain unverified.

## Orchard return preparation

The retained five-minute timer kernel matched the Android kernel
configuration, release and 11,834 exported kernel symbol records. The
return helper is a static ARM64 ELF with two 16 KiB-aligned load
segments. The private return tools ZIP has SHA-256
`521ebcbbfa7461332a2c5f86470301db1c5500a33166c6ba353aa5ba4ed90af9`.

The [packaging test](boot/README.md#preparing-a-return-trial-offline)
used the real Android startup ZIP, timer kernel and return helper with
the published Orchard apple-16k kernel, J72t tree, a synthetic entry
and an inert initrd. It verified that the
original ramdisk contents were preserved, checked the new recovery
manifest and read seven files back with an independent CPIO reader.
All 24 rejection cases passed, including wrong arguments, extra part
padding errors, incorrect boot copies and shadowed mounts. The temporary
output was discarded.

On the Pi, Orchard v0.4.5 generated an entry in a temporary Linux tree.
The [integration test](boot/test-orchard-entry.py) read back the base and
two extra initrd parts with the exact expected padding (380 bytes total)
and rejected a symlink substituted for the base initrd. The published
Orchard board tree differs from the Android static tree. Neither static
file contains evidence of the live bootloader's memory configuration.

The startup ZIP itself contains no original Orchard recovery payload.
Capture of the installed kernel, initrd and boot arguments, verification
of the boot entry and a physical round trip remain outstanding. Neither
automatic return nor a safe native boot is established.

## Orchard driver source candidate

The static tree in the Android archive and the Pi's published J72t
reference both identify S8003. Decoding them with the Pi's `dtc` showed
that only the newer reference contains the GPU operating-point table,
GPU cooling link, passive CPU and GPU trips, D2365 ADC, charger current
table and A9 memory-controller node. The PCIe register description and
ASPM properties also differ. This comparison gives no live clock,
charging, thermal or storage measurements.

The original v0.3.8 primary-plane patch failed on the newer ADBE driver.
The [updated source preparation](BUILD-AND-TEST.md#j72t-driver-update-for-the-next-native-kernel)
applied the storage, services, ashmem and DRM fence changes and a replacement
J72t primary-plane edit to the full pinned December 18 source archive
in a temporary RAM directory on the Pi. A separate comparison confirmed
the existing primary and overlay format lists were unchanged. All 33
required settings were present in the configuration seed. The test rejected
an existing output directory, mismatched archive digest and missing
GPU cooling setting, then removed the workspace.

No configuration resolution, kernel compilation or device test was run
for this candidate. The current startup images and timed kernel are
unchanged. An existing configuration or module from the earlier tree
cannot prove compatibility with the newer driver source.

## Native driver packaging

The Pi tested the [native packaging path](BUILD-AND-TEST.md#package-the-matching-native-drivers)
using the earlier Android kernel, its 106 original unstripped modules,
and the installation indexes from the matching private archive. The
image, tree, configuration, release and symbol table matched the retained
desktop build. The vendor selector read back 40 modules. Together with
the two NVMe modules they passed 3,437 symbol import checks. The test
read every file in the early archive back and rejected the old release
as a new candidate, a changed board tree, a deleted PowerVR dependency
and a modified module. The temporary test package was removed.

The same 15 vendor startup drivers selected 43 modules in the Pi's
published Orchard reference. That build also loads `snd.ko`,
`soundcore.ko` and `videobuf2-dma-sg.ko`. The Android seed builds the
core sound support into the kernel. Use the resolved build's dependency
index for the new Android count. No Orchard reference module was copied
into an Android image. The candidate's configuration, module set and
on-device loading are still unverified.

## Native firmware and policy checks

The [offline image check](BUILD-AND-TEST.md#check-native-firmware-graphics-and-selinux)
read the retained native startup pair. All 19 firmware files (2,024,722
bytes) matched the December 18 Orchard J72t recipe. These cover the
touchscreen, PowerVR, Wi-Fi, Bluetooth, SmartIO, AOP and video decoder.
The system firmware link resolves to the vendor directory. The two
regulatory database files were present and labeled. Their signature
was not independently verified.

The images contained the ARM64 PowerVR HAL, three system ANGLE
libraries, DRM composer, allocator, modprobe service and 15 startup
entries. Platform, system extension and product policy digests matched
the vendor copies. SETools on the Pi found all 16 selected allow-rule
groups in the archived version 30 binary policy with SHA-256
`7567fd9b9e5514c7ef33ad08bb0ce5c7779f5c268da45db23d462efbd6323cce`.

Negative controls rejected a changed recipe, modified PowerVR, touch
and Wi-Fi firmware, a damaged Vulkan ELF header, an altered platform
policy digest and a different binary policy digest. The rule query
also rejected a requirement for kernel write access to the firmware type.
No policy was installed, and no driver was loaded on the iPad.

## VM audio startup

The archived wake and later display logs show J72s endpoint discovery
failing with error -19 and an unreachable default speaker. The VM had no
ALSA card. Across deduplicated samples, 3,228 and 1,212 log records
respectively reported audio-port failures. Several layers can log one
failed call. These counts do not measure elapsed time or establish the
cause of the renderer crash or launcher delay.

The [silent VM stage](boot/README.md#audio-in-the-archive-vm) produced
SHA-256 `cfaff563eac55e84c3b2b95afb6c297174624ffa787a3370988fee774a88294c`
before resource overlays. On the Pi the temporary ext4 copy passed
`e2fsck -fn` and the two changed XML ports read back correctly. The
audio APEX, SELinux policy and file label were unchanged. Restoring
the two address strings reproduced the exact input bytes. Repeated
and truncated inputs were rejected. The VM policy allows the audio HAL
to read the boot properties. Runtime stream startup remains unverified.

## Resume checklist

1. Preserve iPadOS and Orchard. Keep using disposable guest storage for software tests. Treat the last VM shutdown as potentially unclean.
2. Recheck overlay application and inspect the launcher and system server under enforcing SELinux. Confirm stable icons, touch or pointer input and wake across multiple trials. Keep the renderer fix specific to the VM.
3. Before any hardware trial, verify the effective device tree, NVMe reservations and write protections on the tablet. Demonstrate a recoverable return path first. Validate the native graphics stack independently of the VM.


## Validation and limitations

The source checks at 201ffe9 covered 50 Python sources, 44 shell scripts, three XML and three YAML files. Storage checks rejected a mismatched driver and an altered load order. The VM log decoder compiled. All 42 device tests passed. Host checks covered audio, charging, graphics, service inventory, touch parsing, storage, USB detection, module versions, simulated DFU and image validation. GitHub independent validation on 3c379a4 passed. The earlier display and ARM64 Orchard kernel jobs passed on 00dcc2e.

The earlier private j72t-package-scan.json covers the 12 previous image pairs through the panelvm build. It is historical evidence. The ZIP includes the current preflight report and current hashes. Eight service inventory tests passed, including rejection of changed APEX bytes and incorrect labels. Hardware driver tests, physical charging, sleep and recovery remain open.

## PowerVR allocator metadata VM diagnostic 535

On December 31, the isolated ARM64 Android guest ran an instrumented copy of
the same cros-gralloc ADBE allocation test, linked against the experimental
Mesa 25 build's actual u_gralloc library. The guest used the tablet321 system
and vendor images and the H4 virtual DRM fixture. The 23dffd6d... probe was
run as UID 1000, GID 1003 with no capabilities. Binder IPC and the no-physical-
GPU PowerVR HAL smoke checks also passed. The guest has no network and mounts
the images read-only. Full output: [VM 535 log](boot/pvr-gralloc-metadata-vm535.txt).

Seven allocations (RGBA 1536x48, 128x128, 1233x48, 1233x128, and three BGRA
1536x2048) succeeded and were released. Their cros handles reported linear
modifier 0. Mesa auto-selected type 5 (generic fallback), which returned
DRM_FORMAT_MOD_INVALID (0x00ffffffffffffff) for every allocation, although
reported plane-0 fd, fourcc, and stride matched the handle. Thus the current
experimental PVR import check correctly rejects these buffers: unknown layout
is not proof of a linear layout. This test identifies a concrete VM integration
blocker. It does not prove the physical J72t allocator takes the same path or
that a replacement metadata path will fix physical composition.

The [probe patch](boot/pvr-gralloc-metadata-probe.patch) and
[build script](boot/build-pvr-gralloc-probe.sh) require the prepared minigbm
tree (including its generated headers and AOSP library copies), the isolated
Mesa 25 source/build tree, and the matching AOSP clang. The
[VM runner](boot/test-pvr-gralloc-vm.sh) checks pinned fixture, image and probe
hashes and requires its named init/user sources, private Vulkan smoke-test
binaries, a gralloc IPC probe, KVM and qemu. The VM runner's credential check
was corrected to match actual HAL-before-ADBE execution order. Rebuilding the
probe reproduced SHA-256 23dffd6dce812a1086cdec8b716f4cee418b1ef8df0f6c68f72fab50c5f1462a;
the final recorded runner passed. It did not run on the iPad.

Next: evaluate a verified Android mapper metadata API or a strictly validated
allocator-specific metadata reader. Do not interpret INVALID as LINEAR. Keep
the experimental extension disabled until actual allocations and physical
GPU presentation have both been verified.

## Mapper 5 metadata VM diagnostic 536

The same seven Android guest allocations from diagnostic 535 were imported
into the tablet321 vendor image's actual mapper.minigbm.so using its
AIMapper 5 stable-C interface. This isolated diagnostic directly dlopened the
known VM vendor library; it did not test production service discovery.
Mapper import and free succeeded for each allocation. Standard metadata
fourcc, modifier and plane-layout records were decoded with bounds checks and
compared to the allocator's cros handles, including plane count, offset,
stride, size, dimensions, and subsampling. All seven matched, including three
simultaneous full-screen BGRA buffers. Mapper reported modifier zero (linear)
where Mesa's fallback reported INVALID. The final runner separately checks all
seven result lines and the earlier IPC, credentials and HAL smoke results.
[Guest output](boot/pvr-mapper5-metadata-vm536.txt).

The mapper probe in commit 29a8283 was built with --mapper5. Its binary SHA-256 is
ac7b5c3ac29e12b8d01ffb4a2856d91a35ab9b7f1e8036834764e1022b0b445a.
The mapper API requires an imported handle; the probe imports and frees it
without giving ownership of the original buffer to the mapper. The diagnostic
does not integrate Mapper 5 into the Vulkan driver, perform a Vulkan image
import or demonstrate physical presentation. Its fixed direct library lookup
is for this isolated experiment and is not a production discovery design.

Next: integrate a supported mapper-discovery/metadata path into the
experimental driver, account for imported-buffer lifetime and library
dependencies, test rejection and ownership paths, then repeat on physical
J72t. Keep the hardware-buffer extension disabled until this is validated.

## Mapper 5 layout decoder VM diagnostic 537

The diagnostic now uses the shared
[pvr-mapper5-layout.h](boot/pvr-mapper5-layout.h) decoder. It validates
standard metadata headers and exact record lengths, bounds-checks every read,
accepts only ABGR8888, XBGR8888 or ARGB8888, requires a single linear plane
with zero offset, 32-bit samples, matching pitch and dimensions, 1:1
subsampling, and enough plane bytes for the image without integer overflow.
Output is written only after every check passes. This code does not validate a
native handle or replace the driver's fd size checks.

A captured 1536x48 VM metadata fixture passed a host test compiled with
AddressSanitizer and UndefinedBehaviorSanitizer. The test checks every
truncation point and rejects corrupted headers, formats, modifiers, plane and
component counts, lengths, offset, pitch, dimensions, size and subsampling.
The same decoder then passed with seven fresh allocations from the Android
guest's real Mapper 5 library; all seven format, stride and size values
matched the minigbm allocator. [VM output](boot/pvr-mapper5-decoder-vm537.txt).
The --mapper5 probe built from commit 7b6fa4a has SHA-256
b7c40d19b05357c452bde998afb593d069fe48352392030224b8c5b0b2ab3760.
The host test source is [test-pvr-mapper5-layout.c](boot/test-pvr-mapper5-layout.c);
compile it with cc, -std=c11 and -fsanitize=address,undefined.

The decoder is tested in the diagnostic probe, not yet integrated into the
Vulkan driver. A production-quality adapter still needs Android's declared
mapper discovery, imported-handle lifetime and cleanup, fd ownership, and
end-to-end Vulkan and physical GPU verification. The test does not prove the
Android Home screen works or meets the physical 30-second target.

## Mapper 5 adapter VM diagnostic 538

Added [pvr-mapper5-adapter.h](boot/pvr-mapper5-adapter.h), a narrow adapter
with explicit mapper callbacks. It imports the caller-owned native handle,
reads the three standard metadata records, validates them using the bounded
decoder, frees the mapper-imported handle on every path after a successful
non-null import, and only returns a result after successful cleanup. It does
not close, transfer, duplicate or validate the caller's original file
descriptor. The future Vulkan driver must keep its existing dma-buf
ownership and size checks.

The host test
[test-pvr-mapper5-adapter.c](boot/test-pvr-mapper5-adapter.c) passed with
AddressSanitizer and UndefinedBehaviorSanitizer, covering successful import
and release, each metadata request failing, returning too many bytes or
malformed bytes, import errors, null imports and failed releases. Failure
does not write output. VM test 538 used the actual tablet321 Mapper 5 library
and the same adapter for seven real buffer imports and releases; the expected
layout and all existing VM checks passed.
[VM log](boot/pvr-mapper5-adapter-vm538.txt).

The --mapper5 diagnostic in commit 7cb01e2 was built with SHA-256
18e7932a68718ce8749a3ecb7e0e47b6f99c936f29f6eba98f854d1244a59017.
The test probe directly loads the known mapper library and is not a production
HAL discovery implementation. Neither the adapter nor its decoder is yet
connected to the Vulkan driver. No native iPad GPU or Android UI result is
claimed.

## Experimental PowerVR Mapper 5 provider VM diagnostic 539

The [experimental PowerVR patch](boot/pvr-ahb-import-experimental.patch) now
tries an optional provider when Mesa cannot obtain the layout or reports an
unknown modifier. A known non-linear, wrong-format, wrong-stride or otherwise
invalid layout is still rejected without provider override. The provider
separately validates the actual Mapper 5 metadata using the bounded decoder
and imported-handle adapter; the original dma-buf ownership, allocation-size
and later Vulkan binding checks remain in place. A missing or rejecting
provider fails closed.

The Android ARM64 Mesa prototype compiled and linked. Its stripped driver
SHA-256 is b56f65797082458396428ee2b340a1771b1d9a023e1302b3789f0f45e0318c1c.
The simulated-winsys host test exercised accepted unknown metadata with a
mock provider, provider rejection and refusal to override known non-linear
metadata; the existing AHB ownership, format, binding and rollback checks
passed. The pinned Mesa format/usage mapping test passed too.

The separately built [experimental provider](boot/pvr-mapper5-provider.cpp)
has SHA-256 134762cabf8fba91d781ff4a49ceb4c00ddf7ac06166475d6610863fc30de95e.
In the Android VM, the rebuilt ICD loaded and enumerated an instance with no
physical GPU. A separate diagnostic called the real provider on seven real
Mapper 5 buffers and verified that all valid pitches passed and deliberately
wrong pitches failed. [VM output](boot/pvr-provider-vm539.txt). The diagnostic
binary SHA-256 is 33192062b590b1cfb604a7609c6966fde641f73bf1df99d3ebff5e5f1e7cf7e9.
The [provider runner](boot/test-pvr-provider-vm.sh) pins both libraries,
images and test binary. The provider builder and --mapper5 --provider probe
builder reproduced their recorded hashes.

This is not an end-to-end Vulkan image-import test: the VM has no PowerVR
GPU and the host winsys is simulated. The provider deliberately uses a fixed
vendor-library path to test this image; Android declared-HAL discovery,
linker namespace access, production packaging, buffer synchronization and
physical GPU behavior remain unverified. The AHB extension remains
unadvertised. Do not install the provider or experimental driver on the iPad.

## Declared Mapper 5 discovery experiment 540

Built a separate [declared-HAL provider](boot/pvr-mapper5-declared.cpp) against
the tablet321 Android 16 allocator V2 NDK library and Binder NDK library. It
checks that the allocator service is declared and currently available,
obtains its interface version and mapper suffix through generated AIDL, and
asks Android's service manager to open that declared mapper. A missing service,
unsupported allocator version, invalid suffix, missing mapper, failed metadata
or failed cleanup rejects the import. This provider is an experimental
alternative to the fixed-path provider, not installed on the device. Its
builder generates the AIDL headers and verifies the system image digest.
The binary SHA-256 is
55cfa846c148f09efd3a3fac13416ccecea5157f8cf4752e2a76740016b7e10f.

The first service-free VM trial exceeded its 30-second deadline after
introducing service-manager lookup; it did not produce a complete guest
report. [Timeout log](boot/pvr-declared-timeout-vm540.txt). Adding a missing
/dev/binder guard allowed the same VM to complete, rejecting seven buffer
queries when no Binder device was available.
[Passing VM output](boot/pvr-declared-vm540.txt). The test also verified the
separate diagnostic Mapper 5 path, the no-GPU ICD smoke and IPC checks.
The --mapper5 --provider --no-service diagnostic probe was rebuilt with
SHA-256 ad29631f29d61af5a4f13387eaec8598194d02f430f0dcdadfe1afbe88337197.

This test does not establish successful declared discovery: the isolated VM
has no Binder service manager or allocator service. It also does not prove
lookup is bounded if /dev/binder exists but the service manager has not
started. Service-manager startup, service declaration, linker namespace,
positive discovery, synchronization and physical GPU presentation remain
open. Do not deploy the provider or advertise the AHB extension until those
cases have been tested.

## Simulated Android service discovery VM diagnostic 541

A VM-only preloaded [fake allocator/service-manager adapter](boot/pvr-test-allocator.cpp)
provided a local AIDL allocator interface to the declared-HAL provider. The
fake reports allocator version 2 and suffix minigbm, and opens the actual
tablet321 vendor Mapper 5 library. With this controlled substitute, the
provider discovered the allocator, imported and validated seven real
minigbm-allocated buffers, accepted valid pitch, rejected wrong pitch, and
released the imported handles. [Success log](boot/pvr-discovery-vm541-success.txt).

Separate guest runs rejected every query for invalid suffix, undeclared
service, unavailable service, unavailable mapper and allocator suffix error.
[Invalid-suffix log](boot/pvr-discovery-vm541-bad-suffix.txt). The
[discovery VM runner](boot/test-pvr-discovery-vm.sh) accepts the matching
J72_MAPPER_CASE and pins the driver, declared provider, fake service library,
images and test probe. The fake allocator library in commit 23274a3 built with
SHA-256 7870f8b4ca26520b0436d4965d8532d0fb1b120af2a3b2db56af98fabb048f42.

This test intercepts Binder-device and service-manager functions in the
diagnostic process. It does not start Android's actual service manager,
establish VINTF declaration or real linker namespaces, or establish that
lookup is bounded during service startup. No Vulkan buffer import or iPad
GPU display was exercised. The provider and test double are not installed on
the iPad; the AHB extension remains unadvertised.

## Binder-present startup readiness VM diagnostic 544

The declared Mapper 5 provider now checks that the standard Android
servicemanager.ready property equals true before it contacts Binder. Android's
service-manager source sets that property after establishing the Binder
context manager. If the property is missing or not true, the experimental
provider rejects the import instead of initiating discovery. This is a
fail-closed startup gate, not a general timeout.

The private VM mounted BinderFS and exposed a real /dev/binder while leaving
the service manager and its readiness property absent. Seven valid-buffer
queries were rejected and the test completed; it also confirmed the Binder
device existed. [Binder-present VM output](boot/pvr-binder-not-ready-vm544.txt).
The separately simulated allocator tests passed both ready/success and
not-ready/reject cases.
[Not-ready output](boot/pvr-discovery-not-ready-vm544.txt).
The [test runner](boot/test-pvr-binder-not-ready-vm.sh) remains VM-only.

The provider SHA-256 is
c2ec7d13a47fbeb5b864615f077a7b1831124de3bdcd568c2a67b20f46632a44;
the VM test-double library is
4af9ee5dd1f7234f8f6cecb0dd869521ad14277723bc11fbc0f4b76feebedce5.
The actual Android service manager could be started in the diagnostic guest
after creating BinderFS and loading the image's SELinux policy, but a service
lookup stalled in that minimal environment. Actual declared service discovery,
and behavior when the readiness property is stale after a manager failure,
remain unverified. Android production SELinux enforcement was not tested by
the permissive isolated diagnostic. The extension remains unadvertised and
neither the provider nor the diagnostic is installed on the iPad.

## Real Android service-manager VM diagnostic 545

The [isolated VM runner](boot/test-pvr-real-service-vm.sh) now mounts a private
BinderFS instance and loads the tablet321 vendor SELinux policy into the
guest kernel in permissive mode. It starts the image's actual Android
servicemanager and minigbm allocator service. Android's service utility
confirmed that the allocator was registered. The declared-HAL provider then
queried that real Binder service, obtained mapper suffix minigbm, opened the
declared mapper, and accepted valid metadata and rejected incorrect pitches for
seven buffers. The regular no-GPU ICD and Binder-RPC tests also passed.
[VM output](boot/pvr-real-service-vm545.txt).

This guest does not run Android init or the property service. A VM-only
[property shim](boot/pvr-test-property.cpp) supplies servicemanager.ready and
the corresponding libbase wait result; it does not replace the Android
servicemanager, allocator service, Binder driver, or mapper. The guest also
uses permissive SELinux and adds /vendor/lib64/hw to its library search path
because Android's generated linker configuration is absent. Thus the test
does not verify production property startup, enforced SELinux domains, or
Android's configured SP-HAL linker namespace. The property shim is never
installed on the iPad. Its reproducible SHA-256 is
96905ea55251bc8805601ff7833c450c42c0d07e15686f3cc2b94e6795542f59.

The VM has no physical PowerVR GPU. This is not an end-to-end Vulkan image
import or presentation test. The experimental AHB extension remains
unadvertised and the provider has not been installed or verified on the iPad.

## Android shared-property-area VM diagnostic 547

The isolated VM no longer preloads a property interception library for this
test. A VM-only helper creates an actual Android shared property area using
bionic's property-area APIs and an AOSP-serialized minimal property-info
trie, then explicitly seeds servicemanager.ready=true. The guest starts the
image's real Android service manager and minigbm allocator, verifies the
allocator through the service manager, and runs the declared Mapper 5
provider against seven real allocations. It accepted valid layouts and
rejected wrong pitches. The no-GPU ICD and Binder RPC checks passed.
[Guest output](boot/pvr-property-area-vm547.txt).

The [VM runner](boot/test-pvr-property-area-vm.sh) checks the generated
property inputs and all result markers. The [input builder](boot/build-pvr-test-properties.sh)
uses the pinned AOSP serializer and Android bionic libraries; property-info
SHA-256 is b91c140bad30c3b43a576892fae0ab4cdc25ea1c8c163cc36533e18cc8df58a5
and the helper binary SHA-256 is
eb2cb2f9bff01200a780ea3abd27af20aef3940eae03f828568d27c4b3acf027.
No property-interception shim is loaded in the guest.

This is still a deliberately minimal property setup: a test helper, not
Android init's property service, creates the area and pre-seeds the ready
value. The guest uses permissive SELinux and a manually extended library
search path, and has no physical PowerVR GPU. Production property startup,
enforced policy and linker namespaces, stale readiness, Vulkan image import
and physical display remain unverified. Do not deploy the diagnostic helper
or experimental provider to the iPad.

## Cached Mapper 5 discovery and concurrency VM diagnostics 549–550

The experimental provider now retains a reference-counted Mapper 5 state and
allocator Binder after successful declared-HAL discovery. A mutex protects
initialization and cache replacement; each query retains its own state
reference until its imported buffer is freed. The readiness property is
still checked on every query. A Binder reported dead by AIBinder_isAlive
causes cache invalidation and a fresh, fail-closed lookup. The experimental
PowerVR caller uses RTLD_NODELETE so the provider state can survive between
buffer imports. Neither library is installed on the iPad, and the AHB
extension remains unadvertised.

On the same ARM64 VM fixture, the earlier uncached trial had a median of
1,398.85 microseconds for six later valid-buffer queries; the cached trial
had a median of 8.72 microseconds for six later queries. The cached first
query was 1,522 microseconds. These are small single-run VM samples, timed
only around provider calls. They do not measure Android frame rate, app
startup, overall boot time or physical iPad performance.
[Uncached output](boot/pvr-cache-baseline-vm548.txt),
[cached output](boot/pvr-cache-stress-vm549.txt).

The cached Android VM trial used the real Binder service manager, allocator
service, property area and mapper under the same VM-only permissive SELinux
and pre-seeded property conditions documented for diagnostic 547. It passed
seven valid/wrong-pitch pairs plus 672 concurrent valid and invalid queries.
The [stress runner](boot/test-pvr-cache-stress-vm.sh) checks all results and
timing records. Host simulated-winsys AHB ownership and error tests, the
pinned Mesa mapping tests, the real-service regression, and the real Binder
device/not-ready regression also passed.

Two additional VM runs used a fake allocator/service-manager adapter: after
one successful query, a simulated dead Binder plus missing service caused a
second query of the unchanged valid buffer to fail; a separate run did the
same when readiness became false.
[Simulated death](boot/pvr-cache-death-vm550.txt),
[readiness change](boot/pvr-cache-not-ready-vm550.txt).
The [loss runner](boot/test-pvr-cache-loss-vm.sh) reproduces these cases.
This does not prove when Android notices an actual service death, that a stale
ready property cannot cause a wait, or that the real iPad GPU supports this
path. Real service restart, Android enforcing policy, proper linker
namespaces, end-to-end Vulkan import and physical presentation remain open.

The Android provider SHA-256 is
65e66dbc45b336e4bb4476a15175dd6116146f86b99417ba7f33d2bd9b954669;
the stripped experimental ICD is
be8d6f970ecd21fe76638b8c4b56744f1423631a5a0f618890bd7b20e877e1ba.
The builders reproduce both stress and cache-loss probes; their SHA-256
values are 8652669d468bd999ccd768b72ae7022f0c2fb0b20eeeceb319e71b9f006aa79f
and 8002c78df3fe6c2d5c6e4693ddc842e3c9f39feab7f992d43d8badcb39c1e7d7,
respectively.

## Real allocator restart and cache correction VM diagnostic 551

The cached provider from diagnostic 549 had a real lifecycle bug. After the
actual VM allocator service was stopped, AIBinder_isAlive still reported the
cached Binder as alive and a valid buffer was incorrectly accepted:
first=1, dead=1, restarted=1.
[Failing output](boot/pvr-real-restart-bug-vm551.txt). The earlier simulated
death case did not expose this behavior.

The experimental provider now sends a Binder ping before reusing cached
mapper state. A failed ping invalidates the cache, followed by normal
fail-closed rediscovery. In the repeat VM test, Android's service manager
confirmed the actual minigbm allocator was absent after termination and
registered again after restart. The same buffer returned first=1, dead=0,
restarted=1, and cleanup completed.
[Passing output](boot/pvr-real-restart-vm551.txt),
[reproducible VM runner](boot/test-pvr-real-restart-vm.sh).

The 672-query concurrent VM test and the fake-service loss tests still pass.
With the liveness ping, the first valid query in one repeat run took 1,460
microseconds and the median of the following six took 55.52 microseconds.
The prior 8.72-microsecond warm result was for the flawed no-ping cache and
must not be used as the current provider's performance.
[Ping stress output](boot/pvr-cache-ping-stress-vm551.txt). These timings
are small samples of provider calls on a VM, not physical iPad boot or frame
measurements.

Binder ping is synchronous and could itself block if an allocator process
remains alive but becomes unresponsive. The readiness property can also be
stale after service-manager failure. No bounded-time guarantee has been
established. The test uses a VM-created property area, permissive SELinux and
a manually extended library search path; it does not exercise a real PowerVR
GPU or physical display. The extension remains unadvertised and the provider
is not installed on the iPad.

The corrected provider SHA-256 is
b1879240ef86a60dd40934a78c75a423ff6b77a155160c47d08f41b235904d69.
The restart-test probe SHA-256 is
3c01281dbbb14b087754257dd4f31fd869a2f8fb04cac85c4b9e167629253a00.

## Bounded Binder resolver and real hung-allocator VM diagnostic 552

The experimental declared-mapper provider now runs Binder liveness and
service-discovery operations on one process-lifetime resolver thread. A
graphics caller waits up to 50 ms for the resolver result; timed-out requests
are cancelled, the waiting queue is limited to 32 entries, and a hung Binder
operation does not create replacement workers. The provider keeps itself
mapped while its detached worker may execute. A timed-out resolver result
does not retain the caller's native buffer pointer. Subsequent requests fail
closed until the worker can make progress again.

In a private Android VM with a real Binder service manager and minigbm
allocator, the test sent SIGSTOP to the actual allocator and confirmed it was
stopped. Twelve provider lookups of the same valid buffer all failed rather
than waiting for the stopped service. The slowest observed lookup was about
50.1 ms and the test process remained at two threads before and after. After
SIGCONT, the allocator resumed and the next lookup succeeded.
[Hung-service result](boot/pvr-hung-allocator-vm552.txt),
[VM runner](boot/test-pvr-hung-allocator-vm.sh). The real allocator
stop/restart test, seven-buffer/672-concurrent-query test, and simulated
service-loss and success cases also passed.
[Restart](boot/pvr-bounded-resolver-restart-vm552.txt),
[stress](boot/pvr-bounded-resolver-stress-vm552.txt).

The 50-ms wait is a configured timeout, not a hard real-time guarantee:
scheduler delays can make elapsed time longer. It covers Binder liveness and
service discovery only. Calls into the vendor Mapper 5 library, process
library loading, and other Android boot steps are not bounded by it. A hung
Binder worker may remain blocked until the service recovers or the process
exits; the implementation intentionally retains one worker rather than
spawning replacements. The VM uses a test-created ready property, permissive
SELinux and a manually extended library search path. It has no real PowerVR
GPU. The extension remains unadvertised and this code has not been deployed
to the iPad.

Rebuilt experimental provider SHA-256:
db1f052f2829b03f999f6b60b06bf5b7c32abced14af0f1fe961c50174632115.
The reproducible hung-allocator probe SHA-256 is
ccbe24a21d727819dcbe9bb28ac9ba742cf6441cca6741966162ac3e45a3b42e.

## Full Android boot and mapper diagnostic in the VM

An isolated Android VM booted with SELinux enforcing. Android init started a
VM-only probe in the SurfaceFlinger security domain after boot completion. The
probe obtained the declared allocator and mapper through Android's service
manager, allocated a real minigbm buffer, accepted its valid pitch, rejected an
incorrect pitch, released the buffer, and exited successfully. Its Android log
record matched the service process ID. The same boot recorded an
ActivityTaskManager event that Launcher3 was displayed. The host first observed
the boot-complete action at approximately 22 seconds; this is an observation
on virtual hardware, not an iPad boot-time measurement.

[Recorded verification](boot/pvr-full-android-boot-vm553.txt),
[probe](boot/pvr-android-boot-probe.cpp),
[VM-only init service](boot/pvr-android-boot-probe.rc),
[build script](boot/build-pvr-android-boot-probe.sh), and
[verification script](boot/verify-pvr-full-vm.py).
The disposable VM image was modified for the probe; production images and the
iPad were not modified by this test. The probe binary SHA-256 was
ee36c81083b88454f3c7f309eb1dc6208db9d6a16d784cd53aee38dfc405825e.

The test exercises Android allocator and mapper integration, not PowerVR Vulkan
image import. It does not demonstrate a physical iPad home screen, physical
touch input, GPU acceleration, or a boot under 30 seconds on the iPad. The
experimental Android hardware-buffer extension remains unadvertised.

## Mapper color-component validation and full-boot VM retest

The experimental mapper decoder previously checked the component count and
serialized fields, but accepted incorrect component identities, offsets and
sizes. It now requires the correct 8-bit R, G, B and, where applicable, A
components and their byte positions for ABGR8888, XBGR8888 and ARGB8888.
Component order in the metadata may vary. Unknown or repeated components,
incorrect offsets and sizes, and alpha in the RGBX layout are rejected.
The expectations match the local Android minigbm plane-layout definitions.

The captured RGBA metadata, synthetic RGBX and BGRA metadata, malformed
components and existing mapper adapter tests passed on the host with address
and undefined-behavior sanitizers. A rebuilt provider was then tested during a
full Android VM boot with SELinux enforcing. The VM-only probe allocated real
RGBA, RGBX and BGRA buffers, accepted each correct layout, rejected an
incorrect pitch for each, and released them; its service exited successfully.
Android also reported Launcher3 displayed in the same boot.
[Verification record](boot/pvr-component-formats-vm555.txt).

The revised provider SHA-256 is
0d287eff67b15853d754c6b17f064b0c0d63d076b38c0e2d026e547ea253a8d2;
the three-format probe SHA-256 is
835b76a92a0251f4b155b55f449ebd9465b880dfb3c0cd4e2fefea830bed2dab.
The VM used an isolated modified copy of vendor.img, whose SHA-256 was
bd7ca2c7179b57b59ea6846b4a749a1bcbf3292ae48cdf3c97a26b3688e796ea.
It does not test a real PowerVR image import or physical display, and does not
establish that the iPad will boot or render correctly. The change remains
experimental and was not installed on the iPad.

## Mapper plane backing-size validation and full-boot VM retest

The experimental providers now reject buffers whose mapper-reported plane size
exceeds the extent of the first DMA-BUF, or whose extent cannot be obtained.
The supported layouts have one plane at offset zero; this check does not add
support for multi-plane formats. This closes a gap where internally consistent
metadata could describe bytes beyond the supplied backing buffer. The check
uses the same SEEK_END size mechanism already used by the experimental Vulkan
import path. It does not remove the need for an end-to-end GPU import test.

Host sanitizer tests passed the exact-size, larger, undersized, zero and failed
extent cases. Both experimental providers compiled. In a full SELinux-enforcing
Android VM boot, the rebuilt declared provider accepted real RGBA, RGBX and
BGRA allocations and the VM-only probe exited successfully; Launcher3 was also
reported displayed. [Verification record](boot/pvr-backing-bounds-vm556.txt).
The negative extent cases were host tests, not malformed real DMA-BUF imports.
The declared provider SHA-256 is
e7c5e81b6740e36f853d746db9ea070ef95a64e58a8a15da3fa8960288bf7680,
and the disposable test vendor image SHA-256 is
f7e8f715201ad5d238377e1c668bec0bb7f7dac6e29f8e669581732a48c155f6.
No iPad image was modified. Physical PowerVR import and presentation remain
unverified, and the experimental Android hardware-buffer extension remains
unadvertised.

## Tablet321 offline physical-entry preparation

The [offline planner](boot/plan-tablet321-entry.py) now verifies all nine
tablet321 package files against the existing inventory, checks the kernel and
initrd image binding, and generates a proposed J72t entry. Using a synthetic
root PARTUUID, the pinned Orchard reader accepted the candidate and rejected
wrong-board, wrong-root and missing-initrd controls. A synthetic Omarchy default
remained selected. The real package's dual-CPU and 420-second timer checks
passed 17 simulated cases; storage recovery, panel-row, CPU and GPU operating
point tests also passed. [Captured results](boot/tablet321-entry-offline-test.txt).

The root PARTUUID in that record is fictional. No real boot volume, current
default, free space, recovery path, image staging or physical boot was checked
or changed. No live installer or registered entry was created. The timeout
tests do not establish successful recovery from every physical hang. The actual
iPad and its startup and display behavior remain to be verified.

## Tablet321 entry on a disposable FAT filesystem

The [tablet321 FAT test](boot/test-tablet321-fat.py) exercised the existing
entry publisher using the proposed tablet321 entry and the exact, verified
trial kernel, initrd and device tree. It used a new 512 MiB loop-mounted FAT
image under /dev/shm with a synthetic Omarchy entry and synthetic root UUID.
The pinned Orchard reader validated and read back the published entry and all
three payloads. Five injected failure positions left the original synthetic
files unchanged, and a duplicate publication was rejected. The synthetic
default remained Omarchy. [Captured result](boot/tablet321-fat-test.txt).

This test did not read or write the iPad's storage. The FAT image was not a
copy of the current live boot volume and did not model GPT discovery or an
actual reboot. The tablet321 entry remains unregistered and no live installer
was run. A real board, storage, recovery and display trial remains necessary.

## Tablet321 entry writer profile

The existing entry writer now has an explicit tablet321 profile. Before
constructing its entry, the profile checks the full ordered set of trial-file
digests; its stream reader also uses the tablet321 manifest and initrd length.
The previous launch104 profile remains the default. In a disposable FAT test,
the tablet321 reader and writer were used directly, rather than substituting a
test function for entry construction. Readback, synthetic-default retention,
duplicate rejection and all five injected rollback positions passed. The test
also rejected a modified initrd and a tablet321 stream presented as launch104.
Both real trial profiles passed a separate read check, and each rejected the
other profile's stream. [Captured FAT result](boot/tablet321-fat-profile-test.txt).

This adds a callable writer profile for controlled tests; it does not add a
live tablet321 installation command or register an entry on the iPad. The FAT
test used a synthetic volume and does not establish physical boot or recovery.

## Tablet321 read-only live-preflight preparation

The existing Pi-side H4 preflight now accepts the pinned tablet321 package.
It verifies the kernel, initrd, image binding and both local image digests
before connecting. On a reachable J72t it is designed to check the runtime
device tree, storage binding, CPU state, installed H4 entries and default,
available space and proposed entry without writing or rebooting. Missing
tablet321 staged images are reported explicitly. The simulation also rejects
an occupied pending-entry name, matching the writer's collision check.

[Host tests](boot/tablet321-preflight-test.txt) used real local launch104 and
tablet321 inputs with simulated boot state and mocked SSH. Both preflight
profiles passed; collisions, a wrong default, inadequate space, a simulated
device failure and a mismatched profile were rejected. The test also checked
that stdin-loaded remote code constructs the same entry and that the wrong
local package is rejected before SSH. The tablet321 writer and rollback tests
were rerun on disposable FAT after the changes. These are not observations of
the physical iPad: this new live-preflight mode has not been run on it.

## Diagnostic allocator PRIME error preservation

Review of physical trial 82a606a8 found allocator PRIME import failures during
both framebuffer and boot-animation allocations. The retained message did not
include the kernel error number. In the pinned minigbm source, the failure
path also returned `errno` after logging and, for later planes, GEM cleanup;
either operation can change it. The opt-in diagnostic patch saves the error
before those operations, logs its numeric value with the plane, format and
dimensions, and returns the saved value. It uses EIO if a failing ioctl gives
no errno. This is a diagnostic and error-propagation fix; the actual physical
cause of the PRIME failures is still unknown.

The [host test](boot/test-prime-errno.sh) compiled the actual patched function
with address and undefined-behavior sanitizers. It covered failing first and
later planes, cleanup that changes errno, different imported handles, a
successful multi-plane import and a missing errno. The opt-in ARM64 allocator
built with the expected library ABI. In a full Android VM boot with SELinux
enforcing, real RGBA, RGBX and BGRA allocator/mapper queries passed and
Launcher3 was reported displayed. [VM verification](boot/prime-errno-vm560.txt).

Diagnostic allocator SHA-256:
5ceea17f41015df616f62710046476d4402aa5af35383e3f3d12c4188cc6cff9.
The test used an isolated VM vendor image, SHA-256:
1d07bc4416da990768e8f6129a1c0e42705a690f6296c6de18dbda936f8811cc.
The VM did not reproduce the physical PRIME failure. This allocator is not in
the tablet321 release pair and has not been installed or tested on the iPad.

## Controlled PRIME failure inside Android VM

The VM-only boot probe can now intentionally call the diagnostic allocator's
PRIME import against `/dev/null`. Android returned the expected ENOTTY error.
The rebuilt allocator also emitted the corresponding numeric error, plane,
format and dimensions to Android logd. The verifier matched both records to
the same init-service PID and checked their order before the three-format
allocator/mapper success message. SELinux remained enforcing, Android reached
boot completion and Launcher3 was reported displayed.
[Verification](boot/prime-errno-android-vm561.txt).

Removing the controlled-success marker or changing the recorded errno in the
disposable captured memory caused the verifier to reject the trial; restoring
the bytes made it pass again. The optional probe SHA-256 is
694ad515316de1cb357b40589424245017a95756c23503ac9e0f692a4c12578d.
The modified VM vendor image SHA-256 is
0d6488920e78d77e144c4c8ae3dbd99464fd0c252306e842e1f1731b2f444b5f.
The normal probe build still matched its previous digest. The ENOTTY message is
an intentional test failure, not the error observed on the physical iPad.
Neither physical PRIME import nor PowerVR rendering was tested.

## Separate tablet321 PRIME diagnostic package

Built a private host-only candidate containing the diagnostic vendor image and
a matching initrd, with a reference to the unchanged tablet321 system image.
The image builder checks all nine original tablet321 inputs and the allocator
digest, preserves the allocator's mode and SELinux label, verifies the new
vendor filesystem, and binds its digest and a distinct stage path into the
initrd. Every other initrd member matched the original. The output is flushed
and published into a new directory without replacing an existing candidate.

An independent extracted-content comparison checked 522 vendor paths and
found only the allocator content changed. The verifier rejected a changed
system reference, changed initrd and wrong allocator; an existing output was
not overwritten. [Test record](boot/h4-prime-package-test.txt).

Vendor SHA-256: `10f33e860c8816bd68f13cce5e290b1c48d04b546fab98f1b7bb4583bed762e6`.
Initrd SHA-256: `e0e202e8e3f598dc560b75275894fbedc9eba0b233a4d94c29674a837ea41cb2`.
System reference SHA-256: `7158b7019d01b9c8684a20b19664f1162bb77652cc158324b492270d4560a774`.
This is a diagnostic candidate, not a validated physical boot or a fix for
the observed PRIME failure. It has no registered iPad boot entry or installer.

## Diagnostic package and adapted Android VM boot

Compared the exact diagnostic vendor image with the vendor image used in a
fresh full Android VM boot. A read-only extraction compared 522 candidate paths
by name, type, mode and file content; only the 21 explicitly listed VM
adaptation paths differed. The diagnostic allocator's bytes and extracted
permissions matched. The candidate vendor was independently rebuilt on the Pi
to the same digest, and a modified input was rejected.
[Comparison](boot/h4-prime-vm-delta-result.txt),
[comparison tool](boot/test-h4-prime-vm-delta.py).

The subsequent VM used the exact tablet321 system image and the compared,
adapted vendor image. Read-only checks matched both image digests, and the VM
initramfs override pinned the same images. Android reached boot completion
with SELinux enforcing, the real allocator/mapper probe passed, and Android
reported Launcher3 displayed. The host observed the boot-complete action at
about 22.6 seconds. [VM record](boot/h4-prime-vm-boot564.txt).

The VM vendor has simulated display, input, audio and test-probe changes; the
VM also uses a different kernel and adapted initramfs. This was not a boot of
the exact physical candidate, does not verify physical PowerVR import, display,
touch or recovery, and does not establish the iPad's startup time. The
extracted comparison does not cover SELinux labels or all filesystem metadata.

## Diagnostic allocator VM navigation and sampled timing

A fresh two-vCPU KVM trial used the same tablet321 system image and adapted
vendor image compared above, including the diagnostic allocator. The observer
matched a rendered Home frame 23.3 seconds after observation began. It then
used synthetic input to complete 22 checked actions covering the drawer,
Settings, Files, Clock, Search and returns Home. Every action produced its
expected target during sampling. Android boot completion, enforcing SELinux,
the allocator/mapper probe and a Launcher3 displayed event were also retained.
The retained scan reported zero in its six monitored DRM error categories.
[Recorded results](boot/h4-prime-navigation-vm565.txt),
[observer](boot/test-h4-prime-navigation.py).

In this run the first Settings target matched after 3033.8 ms and the second
after 1776.2 ms; Files matched after 2359.7 and 2192.5 ms. These are sampled
VM target-frame timings, not physical touchscreen latency, and can be affected
by scheduling, animation and sampling. They do not establish instant app
opening, 60 FPS or a physical iPad boot under 30 seconds. The VM kernel,
initramfs, display, input and audio were adapted; the physical candidate and
PowerVR display path remain untested. The retained-log scan cannot rule out
events discarded before collection. Detailed synthetic frames and timings
remain private on the build machine.

## PRIME diagnostic entry and read-only preflight

The diagnostic candidate now has a separate pinned entry-writer profile and a
Pi-side read-only preflight mode. The preflight verifies the diagnostic bundle,
the separately referenced original system image and the allocator before SSH.
It is designed to check the same live Orchard, storage, memory, CPU, space and
default-entry conditions as the tablet321 preflight and reports unstaged
images. No live installation or boot command was added.

With simulated device state and mocked SSH, the diagnostic preflight accepted
the verified package, rejected a pending-entry collision and a mixed profile,
and rejected a wrong allocator before SSH. The earlier launch104 and
tablet321 preflights also passed. [Results](boot/h4-prime-preflight-test.txt).
On a separate disposable FAT filesystem, the diagnostic entry and exact trial
payloads passed readback, duplicate and mixed-profile rejection, and five
rollback positions. The synthetic Omarchy default remained unchanged. The
existing tablet321 FAT test was repeated successfully.
[FAT results](boot/h4-prime-entry-fat-test.txt).

These checks did not inspect the real iPad or its current boot volume. The
diagnostic images and entry are not installed; physical recovery and Android
display remain unverified.

## System-path SP-HAL mapper probe and app policy audit

A VM-only probe was installed in a disposable system image with the
SurfaceFlinger executable label and started by Android init in the
SurfaceFlinger domain. It used `AHardwareBuffer_allocate`, confirmed that the
`sphal` linker namespace was exported, loaded the declared mapper provider
through `android_load_sphal_library`, and accepted a real buffer while
rejecting a deliberately wrong pitch. Android reached boot completion with
SELinux enforcing and reported Launcher3 displayed. The probe PID, system
path, executable label and init service were checked; the verifier rejected
the wrong probe mode and a missing success marker.
[VM result](boot/pvr-sphal-boot-vm567.txt).

The optional system-path probe rebuilt to SHA-256
`fd3cdf736acc234ad8131d8b44fe2b15b48c7bcdc2da78f2e7e22cf56a600d0f`
and has no direct `libminigbm_gralloc.so` dependency. The VM-only system and
vendor images used in this test were respectively
`bcbbdfd552f847fa10562877d34bfeacfb1b9ff907cc2f2c1c7ad533bdb296cb` and
`dc08d9081ef0bf845c334c6ae76dc1df500ba26c0436a70df7da4575196d0493`.
This is stronger than the earlier vendor-path probe, but it is not an ordinary
app process, a PowerVR Vulkan image import or an iPad display test. The
experimental AHB extension remains unadvertised.

An independent read-only audit of the pinned Android policy found the selected
GPU-device, allocator-service, Binder, property and same-process HAL decisions
allowed for synthetic `surfaceflinger`, `untrusted_app`, `system_app` and
`priv_app` contexts. The app-domain decisions also passed with one synthetic
pair of app categories. Selected direct GPU and allocator requests were denied for
the synthetic `isolated_app` context; no policy was relaxed. A changed policy
was rejected, and the full transition wrapper passed on the Pi.
[Policy result](boot/app-graphics-policy-test.txt). These are synthetic policy
decisions, not proof of every actual app MLS category, runtime device labels,
ioctl filters, linker namespace access or physical GPU operation.

## Real Android hardware-buffer import through the experimental ICD in a VM

A disposable Android VM boot exercised the experimental PowerVR ICD's actual
`pvr_AllocateMemory` path with a real Android hardware buffer and real
allocator/mapper service. A VM-only hook supplied a simulated winsys in place
of GPU ioctls. The successful import released its test allocation, preserved the
buffer FD, and rejected a wrong pitch and an undersized allocation. Android
reached boot completion with SELinux enforcing and Launcher3 displayed.
The verifier also rejected a removed import-success marker.
[VM verification](boot/pvr-ahb-real-buffer-vm590.txt).

The VM-only system image SHA-256 was
`945134fb93ed06e4e0de1306e626ac4886cf420ac28e05003322b3783a6daefd`
and vendor image was
`eb20e6fa8dd32a9776e83a3a9522ecb9bcc6a22c9a793b29a69c1b5b3a2c2dc0`.
The VM-only ICD SHA-256 was
`5c52773a1d4b48f5a850ea27bb1eeaadd653adde39c7c95bbde04718686356d7`.
The normal non-hook ICD was rebuilt byte-for-byte unchanged at
`8b663ea818a5d9fb392ceb9616f6d20e8d0413c9c11ca69ee4e88ee7bc04df03`.
An earlier VM attempt exposed an uninitialized Vulkan object type in the
test harness; that harness issue was corrected before the passing run.

This does not test a physical GPU, GPU memory import, rendering, touch, or the
iPad. The test-only ICD must not be installed on the iPad; full Android PowerVR
integration remains experimental and the AHB extension remains unadvertised.

## App-domain experimental ICD import with a real Android buffer

An ordinary `untrusted_app` in a disposable full Android VM loaded the
VM-only experimental PowerVR ICD explicitly through the SP-HAL test hook.
The same app allocated a real RGBA Android hardware buffer and called the
ICD's actual AHB memory-import path, with a simulated winsys instead of GPU
ioctls. The test also rejected incorrect pitch and allocation size. The
verifier matched the app UID and PID to allocator and mapper lookups, checked
ordered app log records, and confirmed SELinux enforcing. It rejected a
removed import-success marker.
[Result](boot/app-pvr-import-vm591.txt).

The signed VM-only test APK SHA-256 was
`9ed510c213c10c4c62c0099ce0c3e31ddc2471c10b89850ee246f90837cf6453`.
The VM-only system and vendor images were respectively
`2043d9d7699929de235e86a00139d30a9da0c6b83ed6aaf9a6ab7e080e343e73` and
`17a1bc22e77a044c422fa1e571b45f0651b1567e20a0e2d42176ebc5992bd3dc`.
The VM-only ICD was identical to the prior system-process test. Before
patching, a read/write inspection mount changed the isolated system image's
filesystem metadata; a clean filesystem check was run before and after the
replacement, and the resulting image was rehashed.

This verifies app-process access to the experimental memory-import logic, not
normal Vulkan driver selection, GPU import, rendering, or iPad behavior.
Neither the test app nor test ICD is intended for the iPad.

## Local-display diagnostic entry and preflight preparation

The host-only mode-3 diagnostic package now has a separate pinned Orchard
entry and read-only preflight profile, `display-diagnostic`. It combines
the local dumb-buffer and PRIME import error details needed to distinguish
the last physical trial's unresolved graphics failures. The preflight
verifies the candidate, allocator, original system reference, kernel and
initrd binding before any remote access, then dispatches the read-only
simulator. The entry uses its own trial identifier and stage path.

With simulated device state and mocked SSH, the new profile passed the
preflight and rejected a pending-entry collision, mixed tablet profile and
wrong allocator. The existing PRIME diagnostic profile was retested.
[Preflight result](boot/h4-display-diagnostic-preflight592.txt).
A separate four-profile test accepted each pinned stream only under its own
profile and rejected all twelve cross-profile substitutions.
[Isolation result](boot/h4-diagnostic-profiles592.txt).
A disposable FAT volume test passed readback, changed-initrd rejection,
collision handling, rollback and preservation of the synthetic Omarchy
default. [FAT result](boot/h4-display-diagnostic-fat592.txt).

These checks did not connect to the iPad, inspect its boot volume, install an
entry or demonstrate recovery or Android graphics. The candidate remains
host-only until the device is available and live checks have passed.

## Combined display diagnostic and client-format candidate

Review found that the mode-3 display diagnostic uses the `--adbe-local`
allocator, which does not include the YV12, FP16 and RGB10 client-format
patches tested in earlier VM trials. This can limit app and media compatibility
during a future diagnostic boot; it is not established as the cause of the
physical display failure.

Built a separate `J72T_PRIME_DIAGNOSTIC=3 --adbe-layers` allocator twice.
Both ARM64 libraries matched SHA-256
`486ab6b5c35fb1891bfb5f1c95d96a71e2f062fa832781da25d390fdb6ae8db0`.
The build checked exports, dependencies, 16 KiB alignment and the existing
format, plane, stride and scanout-restriction fixture.
[Build result](boot/h4-layers-build594.txt). A source comparison confirmed that
the combined build is exactly the mode-3 diagnostic source plus the three
pinned format patches; all other source files matched. The local display
ioctl errno fixture also passed.

A separate host-only package was built and independently verified against
the original tablet321 system reference. Its vendor SHA-256 is
`463f4524a1a8f5dbaa959a536b61aaa6644442e09cbb467675aee879f1ba3358`;
its bound initrd SHA-256 is
`45d20036ace89d6c74ae1d4bf9ca1611fabfdfb0a5afcfe4c4cc7f6fbf73e6b0`.
The delta check covered 522 extracted vendor paths and found only the
allocator content changed. A modified allocator was rejected.
[Package test](boot/h4-layers-diagnostic594.txt). The private candidate is
`/home/j72build/android16/private-0e82d1c5/layers-diagnostic-package594`.

The candidate has no prepared boot entry and was not installed or run in
Android or on the iPad. The formats' previous VM tests used earlier
allocators, not this combined binary. No physical display, decoding,
GPU acceleration or recovery claim follows from these host tests.

## Combined allocator under a full Android VM

The exact combined display-diagnostic allocator from the host-only candidate
was placed in a disposable adapted Android VM vendor image. The VM uses a
VKMS virtual display identifying as `adbe`; its kernel and initramfs differ
from the physical candidate. Android reached boot completion with SELinux
enforcing, and Launcher3 was reported displayed. A system-path mapper and
SP-HAL probe passed. An ordinary app allocated and imported RGBA and BGRA
buffers at 1536x48, 1233x48 and 1536x2048 with four-corner ANGLE/SwiftShader
readback. It also exercised the VM-only PowerVR ICD import hook with a real
AHB and simulated winsys.
[System result](boot/h4-layers-system-vm595.txt),
[app result](boot/h4-layers-app-vm595.txt).

A second VM boot used the same allocator and an updated test app. The same
untrusted app allocated FP16 and RGB10 Android hardware buffers, with
matching allocator/mapper service identities and ordered records, while the
other app checks continued to pass. The verifier rejected a removed RGB10
success record. [Result](boot/h4-layers-app-vm596.txt). These two checks only
allocate and describe FP16 and RGB10 buffers; they do not test their pixel
contents. The YV12 format in the combined build has only the host fixture
coverage in this particular test.

The second VM's adapted system and vendor image SHA-256 values were
`528fee582ef0cdebd1bb340466c66d43e0b6887f4606215ce1c06d8cf81b5694`
and `7c9cbf03fc3fdee0ea68dd0c167af474bcb59c912eef92e14b0ee63b2dac293b`.
Read-only extraction verified allocator SHA-256
`486ab6b5c35fb1891bfb5f1c95d96a71e2f062fa832781da25d390fdb6ae8db0`
and VM-only APK SHA-256
`e11c776a0f2ff2b7dd96e67526408f4865923eb9b9502b29ae2dd0772fab6455`.
The final VM initramfs contained the matching image manifest.

These are virtual display and software-rendering results. They do not
establish physical ADBE ioctl behavior, PowerVR GPU rendering, iPad touch,
or the physical boot time. The combined physical diagnostic remains
unstaged and has no prepared boot entry.

## Combined diagnostic entry and preflight

The combined client-format and mode-3 diagnostic candidate now has an
independent `layers-diagnostic` entry and read-only preflight profile. Its
trial manifest, initrd, image binding and private stage path are pinned
separately from the older candidates. The preflight verifies the candidate
and exact allocator before any SSH attempt.

A simulated preflight passed and rejected a wrong allocator, mixed profile,
entry collision and other unsafe conditions. The previous display-diagnostic
preflight still passed. [Result](boot/h4-layers-preflight597.txt). A five-way
trial inventory check rejected all 20 cross-profile substitutions.
[Isolation result](boot/h4-layers-isolation597.txt). On a disposable FAT
volume, the new entry passed payload readback, collision handling, changed
initrd rejection, rollback and preservation of the synthetic Omarchy default.
[FAT result](boot/h4-layers-entry-fat597.txt).

No device was contacted and no real boot entry, image or default was changed.
A live preflight, recovery readiness, actual iPad boot and display still
require physical testing.

## FP16 and RGB10 Android buffer pixel readback

A disposable full Android VM boot used the combined allocator and a test app
that CPU-wrote four distinct corner colors to 128x128 FP16 and RGB10
hardware buffers, imported them into EGL and read them back. The same
untrusted app's allocation, service identity, EGL readback and test-only
PowerVR mapper/import checks passed with enforcing SELinux. RGB10 was checked
as 8-bit RGBA output; FP16 was checked as floating-point output with a
0.001 per-channel tolerance. The verifier rejected a removed FP16 success
record. [VM result](boot/h4-layers-pixels-vm600.txt).

An earlier test incorrectly requested unsigned-byte pixels from an FP16
framebuffer and received `GL_INVALID_OPERATION`; the final check uses
`GL_FLOAT`. The final VM boot also recorded two enforcing SELinux read
denials for the app against `vendor_j72t_mesa_prop`; these did not prevent
the tested operations, but their source and impact remain to be resolved.
The verifier's pass is not a claim of zero SELinux denials.

The adapted VM system and vendor image hashes were respectively
`e07b5541d6a5d3832e85600e383bcd31e205a8606dffa172d1125dea4cbe901d`
and `7c9cbf03fc3fdee0ea68dd0c167af474bcb59c912eef92e14b0ee63b2dac293b`.
The VM-only APK hash was
`f6b613c33e059915001fd2fe395a7bdac17c5496bfbe8972a1b37e005d267934`.
These are software-rendered virtual-display results, not evidence of a
physical iPad display or PowerVR GPU rendering.

## Experimental Mesa app-property guard

The VM denial was traced to Mesa's Android option lookup: it probes
`vendor.mesa.*` even when called in an untrusted app. The J72t SELinux policy
intentionally allows the restricted property type to SurfaceFlinger, not
ordinary apps. A targeted experimental Mesa patch skips only the vendor
prefix for Android application and isolated UIDs, including secondary
users, while retaining debug and unprefixed options and service-UID lookup.
It makes no SELinux policy change. The UID classification is a heuristic:
an app UID that is otherwise authorized to read a vendor Mesa setting also
loses that setting under this patch; integration requires review.

A focused compiled source test checked app, isolated and multi-user UIDs,
debug and unprefixed options and service-UID vendor options.
[Host test](boot/pvr-app-property-host601.txt).
A guarded **VM-only** experimental ICD passed the full app graphics and
four-corner buffer tests. Its retained app log had no vendor Mesa property
denial. [App results](boot/pvr-app-property-vm601.txt),
[audit](boot/pvr-app-property-audit-vm601.txt). An otherwise matching
unguarded VM control produced the denial and the audit rejected it.
[Control](boot/pvr-app-property-control601.txt). The audit was also checked
against a synthetic same-app denial and ignores a different app's record.
It examines retained records and cannot prove there were no discarded or
other-domain denials.

The guarded VM-only ICD was independently reproduced at SHA-256
`d0713ad9734fc96207e8a17345ae5635a5feb9bf2822d46ee21e0ab5a5d84817`.
An experimental non-hook guarded ICD was also linked twice with matching
bytes and unchanged exports, dependencies and 16 KiB alignment, at
`3d37e81d7b278cce59c462adef023f4841344c94065147f3cd76b222aacb5e36`.
[Build result](boot/pvr-app-property-build602.txt). The default unguarded
ICD was rebuilt byte-for-byte unchanged. Neither guarded ICD is installed
on the iPad; the non-hook variant has not run in Android or on the iPad.
The VM has no physical PowerVR GPU and uses an explicit test-only hook.

The guarded app run also logged a Mesa warning that gralloc does not support
`lock_ycbcr`. This run did not validate YUV pixel access; that warning and
the device's YUV behavior remain separate open items.

## CPU-only flexible YUV allocator candidate

Mesa's `lock_ycbcr` warning came from its legacy gralloc fallback. It is
not evidence that the Android Mapper 5 CPU plane API is unavailable, and
the experimental PowerVR ICD still does not support YUV image import.

A direct ordinary-app VM test nevertheless found a separate issue: a
CPU-read/write `Y8Cb8Cr8_420` allocation failed under the combined allocator.
The ADBE backend resolved flexible YUV to NV12, which it did not advertise.
The allocator's new opt-in `--adbe-yuv-cpu` variant resolves only
CPU-only flexible YUV requests to the existing linear Android YV12 layout.
GPU, camera, protected, hardware-codec and empty requests retain their
previous resolution; no new GPU scanout format is advertised.
[Build checks](boot/h4-yuv-build604.txt) and [expanded usage checks](boot/h4-yuv-host-usage604.txt).

With otherwise matching adapted VM system and test-app images, the original
allocator produced the expected allocation-failure control and the patched
allocator let the same app write and read five sample positions in each of
the three Y, Cb and Cr planes.
[Control](boot/h4-yuv-control-vm603.txt),
[patched VM result](boot/h4-yuv-cpu-vm604.txt).
The app's existing RGBA/BGRA and FP16/RGB10 software-rendered checks, plus
the VM-only experimental ICD bridge, also passed.
[Graphics regression](boot/h4-yuv-graphics-vm604.txt). The result checker
rejected the opposite outcome and has synthetic wrong-PID and ordering
controls. Read-only extraction confirmed the two VM allocator digests and
matching system image.

Two builds produced the same ARM64 allocator SHA-256
`39004be8a1b4ae322118236a7a8a516f3048aea8956a9f106e7f1f807261c9a6`.
A separate host-only candidate at
`/home/j72build/android16/private-0e82d1c5/yuv-diagnostic-package604`
has vendor SHA-256
`6164a6b784a962853c785dbb2a1c26cfbd244173b3bfb066d9bd0490c76802ef`
and bound initrd SHA-256
`642b569251f6162553c7cc409533637c3cd53645201872c28b18dc0017d4aa89`.
The package verifier rejected a modified allocator and compared 522 vendor
paths, finding only the allocator content changed.
[Package test](boot/h4-yuv-package-test604.txt). The prior layers diagnostic
allocator rebuilt byte-for-byte unchanged.

These are CPU plane tests using a virtual ADBE device, not GPU YUV import,
camera, video playback or a physical iPad result. The entry was subsequently
prepared offline. The candidate is not installed.

## Mesa legacy buffer descriptor bounds

The legacy YUV fallback now accepts one shared descriptor or one per plane,
with a maximum of three. It checks the count before copying, rejects invalid
plane counts and missing callbacks, and writes only the reported planes.
The compiled host test uses the actual fallback functions and simulated
gralloc callbacks. AddressSanitizer caught an out-of-bounds write in the
original four-descriptor control. The patched code passed the valid and
invalid cases with address and undefined-behavior sanitizers.
[Host results](boot/pvr-fallback-fd-host605.txt).

Both opt-in builds include the existing experimental app property guard.
Two builds each produced matching SHA-256 values. The VM test library
(`--vm-fallback-fd-guard`) was
`c7ad9c73c1d78e7233b2f07394e6e81e1eaae850c8dfeadc21d62efbe1ebb684`.
The build without the test hook (`--fallback-fd-guard`) was
`cdc8e849de103fd43db07bde764da6765f4279936dd6f4eb76e9d2e9b239a3ab`.
The default build still matched revision 584 byte for byte.
[Build checks](boot/pvr-fallback-fd-build606.txt).

Read-only disk inspection confirmed the VM test library and both adapted
images. The system digest was
`0650cc77e6f1903edae6e28bb2897c0a520ec9d7029544ebe606cfd6f1c88cca`
and the vendor digest was
`fe1ef04aba3968fd8824189da69a9cfb3503b24aa1d42d2a57b6d2de78c84899`.
The two-vCPU Android VM reported boot complete at about 23.7 seconds.
Launcher3 displayed with SELinux enforcing. The service and app graphics
probes passed, including RGBA/BGRA, FP16, RGB10 and CPU flexible YUV.
[System](boot/pvr-fallback-fd-system605.txt), [graphics](boot/pvr-fallback-fd-vm605.txt),
[YUV](boot/pvr-fallback-fd-yuv605.txt), [retained app policy check](boot/pvr-fallback-fd-policy605.txt).

The VM used ANGLE/SwiftShader and a simulated PowerVR winsys for the import
probe. The descriptor edge cases were exercised only in the host test.
Physical reachability, native display, GPU YUV import and the iPad boot
time remain unverified. The non-hook build has not run on the iPad.

## YUV diagnostic entry and tablet321 VM

The new `yuv-diagnostic` entry uses the pinned J72t kernel, device tree,
initrd and tablet321 system image. The trial specifies two cores, USB trace
and the existing 420-second return setting. All six profile streams were
accepted under their intended names. All 30 substitutions were rejected.
The mock preflight checked the exact staging path and rejected a mismatched
allocator before any remote call. The disposable FAT test preserved a
synthetic Omarchy default, rejected collisions and restored the original
volume contents after each of five injected failures.
[Profile and preflight checks](boot/h4-yuv-preflight608.txt),
[disposable volume tests](boot/h4-yuv-entry-fat608.txt).

VM trial 608 ran the original tablet321 system image with SHA-256
`7158b7019d01b9c8684a20b19664f1162bb77652cc158324b492270d4560a774`.
The Pi and the Windows PC under WSL both reproduced the disposable VM
vendor from the earlier PRIME VM vendor with the candidate's exact
allocator. Both builds produced SHA-256
`2eb5e5e44f4093b1c46255102a80394e9a63fad043ca5f59791354760f07eb93`.
Comparing 522 candidate paths against 534 VM paths yielded only the 21
expected adaptations. The allocator contents and mode matched. The build
also checked the allocator's SELinux label and owner in the VM image.
[Build and rejection checks](boot/h4-yuv-vm-build608.txt),
[comparison](boot/h4-yuv-vm-delta608.txt).

This two-vCPU, 2 GiB KVM guest omitted the additional graphics app and
PowerVR test hook. Android boot completion and enforcing SELinux were
observed before input. The first sampled Home frame arrived at 23.8497 s,
Launcher3 focus at 24.8985 s, the drawer at 25.6764 s and Home again at
29.6432 s. SystemUI kept the same process and Launcher3 regained focus.
All 22 targets matched. Median first change was 591.6 ms and median
target match was 1608.9 ms. The retained scan found no native fatal signal
or errors in the six monitored DRM categories.
[Timings and checks](boot/h4-yuv-navigation608.txt).

These times start immediately before QEMU launch and exclude host image
preparation. The kernel, initramfs, display and input are adapted for the
VM. This single run cannot establish sustained responsiveness, iPad boot
time, hardware acceleration, physical display or recovery. A different
[instrumented guest](boot/h4-full605-navigation.md) previously logged an
unidentified fatal signal. Its cause remains unresolved.

## Complete physical-candidate archive

The J72t YUV diagnostic now has a complete private archive containing the
unchanged tablet321 system image, candidate vendor image and seven bound
trial files. Package validation checked the kernel, device tree, initramfs
and image bindings. Reading every ZIP member back verified all nine pinned
lengths and SHA-256 values. The archive verifier separately rejected missing,
duplicate, symlink, wrong-sized and modified members.

The archive is located at
`/home/j72build/android16/private-0e82d1c5/j72t-yuv-complete609.zip`.
It is 724,206,904 bytes with SHA-256
`60262c9c8bdb76f1223ba2cb5de4e08755e875fe7ff6ed91afeb2aa3855b5af1`.
It has mode 0600 and remains private. The source and tests are in
[export-h4-yuv.py](boot/export-h4-yuv.py) and
[test-export-h4-yuv.py](boot/test-export-h4-yuv.py).

This archive contains the physical candidate. VM adaptations and extra test
apps are absent. The candidate still requires a physical display, touch and
recovery trial. No physical device was accessed while preparing the archive.

## Full YUV candidate image audit

The package auditor now accepts the pinned YUV diagnostic directly, with
the original tablet321 system image and exact allocator. The existing
tablet and launch profiles keep their previous inputs. The new path
verifies the candidate first and checks the altered preinit stage binding.
Twenty focused auditor tests passed, including rejection before extraction
when the candidate verifier fails.

The full audit passed on the actual candidate files. It verified both image
digests and filesystem checks, the embedded kernel configuration, two CPU
cores, seven CPU and four GPU operating points, 21 firmware files and all
41 indexed modules reachable from 15 load targets. It found the expected
Wi-Fi configuration, 13 service targets and 24 interfaces across 19 vendor
VINTF fragments.

The executable scan checked 11,854 dependency references across 1,637 ARM64
files and 5,848 ELF load segments for 16 KiB compatibility. Direct symbol
checks passed for the six selected Vulkan and ANGLE libraries. All checked
APK, APEX and CAPEX signatures passed without warnings. The Codec2
selector and seven packaged audio XML files matched.
[Recorded audit](boot/h4-yuv-audit610.txt).

This is offline evidence about packaged files and declared dependencies.
It does not establish runtime namespace resolution, hardware-driver behavior,
physical charging, display presentation or successful recovery.

## Allocator and mapper symbol audit

The direct graphics import audit now also checks `mapper.minigbm.so`,
`gralloc.default.so`, `libminigbm_gralloc.so`,
`libminigbm_gralloc4_utils.so` and `libdrm.so`. The preceding audit checked
their dependency filenames as part of the full ELF scan but did not
explicitly resolve their imported symbols.

The actual candidate passed all five added checks, covering respectively
149, 24, 69, 34 and 67 imported symbols. The full image audit passed again.
A focused test confirms that all five libraries are visited and that an
unresolved mapper symbol fails the audit. All 21 auditor tests passed.
[Recorded result](boot/h4-yuv-symbol-audit611.txt).

The resolver checks the selected files against their direct provider
libraries. Runtime Android linker namespace visibility remains unverified
on the physical iPad. This change expands validation and does not alter
the packaged allocator or fix a demonstrated runtime rendering fault.
