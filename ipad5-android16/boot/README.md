# J72t first-stage trial

The [trial 633 panel report](h4-panel633.md) covers the offline J72t
device archive, test-only DRM validation, ARM64 VM measurements, and
the separate read-only preflight. The device archive uses the Apple
kernel and device tree. Its image pair differs from the VM pair.

The [trial 621 VM report](h4-mapper621.md) covers delayed PowerVR imports,
low-memory startup and the untimed VM vendor image.

The [trial 620 report](h4-preopt620.md) covers the updated offline device
archive and independent ARM64 VM results. It includes the cold-boot
timings, package verification, sensor discovery order, graphics checks
and limits of the remaining physical validation.

### Offline J72t tablet app package

The tablet308 candidate combines the original launch104 hardware
package with the tested AOSP tablet layout and software press feedback.
It retains the Apple Z2 driver, NVMe modules, firmware, kernel, physical
device tree, USB reporting, 420-second timer and original vendor image.
It uses the original software Vulkan selection. The input is the
private launch104 package. CANVAS is the extracted app bundle with
bundle, apps and progress subdirectories. CLOCK is the verified software
DeskClock APK. PRESS is the non-immediate press-feedback launcher with
its matching ARM64 ODEX and VDEX. Use an unused private destination.
Run with Python 3.11 or later and the same tools as the launch audit.

    python3 -IB h4-tablet-package.py "$PACKAGE" "$CANVAS" "$CLOCK" "$PRESS" "$TABLET"
    python3 -IB check-h4-tablet-delta.py "$PACKAGE" "$TABLET"
    python3 -IB test-h4-dual.py --tablet "$TABLET/trial"
    python3 -IB test-panel-rows.py "$TABLET/trial/initrd"
    python3 -IB test-storage-trace.py "$TABLET/trial/initrd"
    python3 -IB test-h4-operating-points.py "$TABLET/trial/s8003-j72t.dtb"
    python3 -IB audit-h4-package.py --tablet "$TABLET" "$AOSP/prebuilts"
    python3 -IB audit-h4-versions.py --tablet "$TABLET" "$DUAL_KERNEL_BUILD" "$SAVED_BUILD"
    python3 -IB ../test-j72t-touch.py --launch "$TABLET" --touch-build "$TOUCH_BUILD"

Only six system file contents may change. The comparison also checks
all extracted names, types and link targets, the two complete image
digests and the exact trial payloads. The new initrd changes only the
system digest inside images.sha256 and four stage paths in preinit.
The dedicated tablet pins are separate from live boot authorization.
The candidate has no installer entry. Keep the private package, raw
recordings and recovery material off public services.

On the ARM64 KVM host use the same paired H4 display, responsive
archive and Gen2 classic test inputs as the reduced-motion profile.
The tablet system image passes through unchanged. The VM still adapts
the vendor copy, device setup, recovery environment and volatile data.
The Canvas directory supplies the virtual startup overlay. The Clock
and launcher come from system.img. To record navigation with tablet308,
use --record after --bound-tablet. The tablet321 audio profile uses a
different vendor image and initrd and has its own manifest check.
That mode stores the preview and test screenshots in a private RAM
directory on the host. Copy the desired results before host shutdown.

    bash run-h4-reduced-motion.sh --bound-tablet "$TABLET" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic

For power and sleep tests append the pinned cycle module and
--display-cycle. Use the module with the 450 ms wake event described
below. For silent audio add --pcm and the standby-aware PCM module
with its matching h4-pcm.dex and h4-audio.apex in the same directory.
Run one guest at a time. Recording and the PCM probe are separate modes.

    bash run-h4-reduced-motion.sh --bound-tablet "$TABLET" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle
    bash run-h4-reduced-motion.sh --bound-tablet --pcm "$PCM_DIR/j72t-vm-pcm.ko" "$TABLET" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle

Both modes check the same tablet system digest after guest preparation.
The audio probe uses a temporary vendor APEX and ALSA modules. Camera2
is left untouched because the separate camera trial replaces a system
APK. These tests exercise virtual supply changes, the Android lights
service, suspend-to-idle, a power-button wake, a new Home frame and
post-wake touch. They cannot establish charging current, speaker output
or physical resume on the iPad.

To isolate tap decoding from speaker playback, keep the original audio
APEX. Build the small probe on a Linux x86-64 host with the Android 16
prebuilts. The optional second command uses the original tablet vendor
image as a read-only source. It produces an offline comparison image
with a single additional property, `media.c2.hal.selection=aidl`.

    bash build-h4-tap.sh "$AOSP" "$NEW_DIR/tap.dex"
    python3 -IB h4-codec-candidate.py "$TABLET/pair/vendor.img" "$NEW_DIR/vendor-codec.img"

Transfer the DEX privately to the ARM64 KVM host. Set TAP_DEX to that
copy and run each command separately. Both start from the verified
original package. The aidl run reproduces the offline vendor digest
in the disposable copy before applying the normal VM adaptations.
Neither loads the VM PCM module or the replacement audio APEX.

    bash run-h4-reduced-motion.sh --bound-tablet --tap stock "$TAP_DEX" "$TABLET" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle
    bash run-h4-reduced-motion.sh --bound-tablet --tap aidl "$TAP_DEX" "$TABLET" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle

SoundPool must return a successful callback for the exact sample it
loaded. Missing, mixed or failed evidence rejects the run, including
the stock control. The report records the selector under
`original_audio_apex`. A passing result covers decoding only. The
comparison image has a different digest from the approved input to
the package checker. Keep it separate from boot and recovery files.

The observer sends the first swipe without a fixed half-second pause
only after confirming Quickstep focus and checking the Home frame in
the bound guest. The report splits the time from Home to observed
focus, observed focus to input, and input to a matching drawer frame.
The first two numbers include time spent inspecting guest memory.
The deadline still includes all three intervals and starts at VM
launch after staging.

To reduce that observation time on an ARM64 Linux host, install a C
compiler and the development headers matching python3. From this
directory build the optional host extension and test both readers.

    bash build-h4-scan.sh
    bash test-h4-host.sh
    J72T_VM_NATIVE_SCAN=1 bash test-h4-host.sh
    bash run-h4-reduced-motion.sh --native-scan --bound-tablet --record "$TABLET" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic

Omit --native-scan to use the standard Python search. The launcher
clears inherited test settings. The explicit option runs the search
tests before launch and requires ordered evidence from staging, the
observer and the exit scan. Check native_marker_search in the report.
The extension reads log marker offsets in the host mapping. ARM64
uses NEON to filter candidates before comparing the whole marker.
The same Python code verifies the records and their origin. Keep
_h4scan.so local to the host and rebuild it after changing Python.
Time saved here includes host inspection and does not measure touch
latency or faster Android app execution.

For swipes the guest log includes a swipe_trace array. Each stable
preview has its VKMS sequence, guest timestamp, elapsed host time
and number of updates skipped since the last sample. Compare the
two gap fields within each clock. Subtracting absolute guest time
from host time is invalid. different_samples counts unequal bytes
in the green-channel grid against the first matching frame. It is
null if the target was never observed. This diagnostic runs after
the gesture and does not replace the drawer or Home image checks.

The tablet report separates the 22 measured actions into five swipes,
nine Home taps, four app launches from the drawer and four shortcuts.
`median_response_ms` measures each interval from input injection.
`commit` is the first observed primary-plane update. The first
navigation-strip and content changes are `nav` and `content`. Each
requires at least 32 green-channel samples to change by five levels.
`major` requires 1024 changed content samples. `target` is the first
matching destination sample. A missing navigation result leaves the
group's navigation median unknown. The app checks still require a
matching RGB preview. None of these clocks measures physical touch
or panel latency.

The median_intervals_ms fields subtract timestamps within each gesture
before computing group medians. input_to_commit measures the wait for
the first captured update. commit_to_content measures how long it then
took to cross the 32-sample threshold. content_to_major uses the 1024-
sample threshold. major_to_target ends at the matching destination.
content_to_target combines the last two intervals per gesture. Medians
of individual stages need not add up to the median total.

The H4 timer starts the monotonic guest stopwatch before sampling the
host setup endpoint. Round that endpoint up to a centisecond to pair
with the truncated /proc/uptime entry reading. This allows up to 20 ms
of conservative rounding across both readings. Older logs ended the
setup measurement before starting the Python stopwatch.

The bound tablet display cycle samples system_server power messages
during the existing 2.5 s blank interval, again after Home restores,
and during the exit check. All observations enter the same sequence
and conflict checks. The separate Android sleep audit remains required.
The post-wake sampler also checks that init.svc.surfaceflinger is running
and that pidof returns exactly one compositor. In a prepared graphics
test that PID must match the startup SELinux domain record. The observer
verifies the audit before VM exit and on replay of retained guest RAM.
The original independent property-tree and graphics log checks still
have to pass. The JSON field display_cycle.power_event_counts.compositor_running
is required for new bound display runs. Older saved reports can still
be read but do not establish this additional check.

The per-action primary_through_match report uses body_commits rows
from input to the first target match. Each row records elapsed host
milliseconds, guest commit nanoseconds, kernel sequence and whether any
sampled green byte changed since the preceding observation. This last
test detects smaller differences than the content threshold above.
The report counts repeated samples separately from changing ones.
The longest body gap spans successive changed observations, excluding
the initial input delay. It may include a stationary screen.
Commit rate is the interval count divided by the time between the
first and last guest commits. It includes unchanged samples. Sequence
gaps suppress rates and gap statistics. Older logs without any traces
remain readable. New traces must cover all 22 actions.

To compare hardware composer strategy prediction in the timed Z2
profile, insert --hwc-predict 0 or --hwc-predict 1 immediately before
--timed-touch for every preparation and boot step. Prepare the profiles
separately. Omit the flag for the original Android default. These
variants change debug.sf.predict_hwc_composition_strategy in the VM
vendor copy. Init confirms the selected value while SurfaceFlinger runs.
The option controls whether eligible frames can use a prediction.
An observed value of 1 does not establish that any frame was eligible
or that a particular prediction succeeded. Keep the two reports
separate when checking repeatability.

To compare SurfaceFlinger layer caching, use `--bound-tablet --layer-cache on --reprime-pcm`
or `--bound-tablet --layer-cache off --reprime-pcm` with the same remaining
arguments as the normal tablet display cycle. Prepare a separate fixture
for each mode and repeat its flags for each launch. The default leaves
the property untouched. Each explicit mode changes debug.sf.enable_layer_caching
in the private vendor copy and requires Android init to confirm that
property while SurfaceFlinger is running before Home. The report records
sf_layer_cache as a boolean. This verifies configuration, without
counting actual cache hits. Avoid mixing the modes in a single series.

The optional SurfaceFlinger test adds --sf-overlap before --pcm.
It sets `debug.sf.enable_gl_backpressure=false` in the disposable
vendor copy. Init checks the property when SurfaceFlinger runs.
The property can change scheduling when GPU composition is late.
It does not prove that the relevant compositor path was taken.
Omit the flag to restore normal scheduling on the next fresh boot.

The bound power fixture runs a second check using Android logcat.
After the last battery sample it waits until guest uptime reaches
162 seconds. It reads only system-server PowerManagerService output
from the system buffer for UID 1000. The sampler reports a process
ID, uptime and short result. The host independently checks the two
memory snapshots and rejects conflicts. Keep the entire test running
through its exit scan even after the first drawer frame. The guest stays
live for up to 15 seconds after the wake gestures so Android can finish
the audit. The host checks its identity and sequence number again in
the exit scan.

On the bound tablet cycle the first Home frame after brightness restore
must also match the three settled navigation glyphs. Each region is
15 by 15 pixels at preview resolution. The reference bit mask uses
the same white threshold as audit-h4-taskbar.py. This rejects a frame
where Back or Recents is only partly visible even if the combined
navigation area is bright enough for the ordinary Home check.
`partial_button_frames` counts distinct sampled frames that matched
Home but did not match the button mask. The elapsed wake time includes
waiting for all three buttons. For an independent check run
`python3 -IB audit-h4-taskbar.py "$GUEST_LOG"` during navigation, before
the screen blanks. This companion check tracks pixel counts. Only
the main test checks the precise shape of each button.

Export the nine files for the offline iPadOS checker with the commands
below. The updated checker selects the compiled list of expected hashes
using the folder name. Keep the tablet308 name after extraction.
The original launch104 check remains available without --tablet.

    python3 -IB export-h4-check.py --tablet "$ARCHIVE" --from-package "$TABLET"
    python3 -IB export-h4-check.py --tablet "$ARCHIVE"

### Offline tablet321 package with Codec2

Start from a verified tablet308 directory. Use a fresh CODEC directory
and a new ARCHIVE path. This profile retains the tablet308 system and
the original audio APEX. The vendor image includes the AIDL selector.
The initrd binds the new vendor digest and uses a separate path ending
in `7158b701-2e13bba1`. No live boot profile or installer is registered.

An offline planner can now verify all nine files, inspect the bound initrd,
and print a proposed J72t boot entry. It checks the pinned Orchard boot
reader against a simulated root and payload inventory. For an offline test,
use a synthetic PARTUUID rather than a device identifier:

    python3 -B plan-tablet321-entry.py "$CODEC" "$BOOT_READER" "$(python3 -c 'import uuid; print(uuid.UUID(int=1))')"

The synthetic UUID must never be used to boot the iPad. The planner does not
check the live boot volume, install an entry, stage images, establish recovery,
or demonstrate that the device can boot this package. The earlier statement
that no live profile or installer is registered still applies.

On a Linux test host with loop mounting and FAT tools, the publication test
can be repeated on a new disposable filesystem. Set `BOOT` to this directory,
`CODEC` to the verified package and `BOOT_READER` to the pinned Orchard reader:

    work=$(mktemp -d /dev/shm/j72t-bootcopy-XXXXXXXX)
    mkdir "$work/volume"
    cp "$BOOT_READER" "$work/boot_reader.py"
    truncate -s 512M "$work/copy.fat"
    mkfs.fat -F 32 "$work/copy.fat"
    sudo mount -t vfat -o "loop,uid=$(id -u),gid=$(id -g),umask=077" "$work/copy.fat" "$work/volume"
    (cd "$work" && python3 -B "$BOOT/test-tablet321-fat.py" "$CODEC/trial")
    sudo umount "$work/volume"

If the test is interrupted, unmount `"$work/volume"` before removing the
temporary directory. The test refuses a mount not backed by that workspace's
image and creates only synthetic pre-existing boot files. It checks FAT and
the entry writer, not a physical GPT or installed boot configuration.
The writer now recognizes the pinned tablet321 trial as an explicit callable
profile; the existing live command-line modes do not install that profile.

When the J72t is again reachable through the Pi's `ipad` SSH alias, the
existing read-only H4 preflight also accepts the tablet321 package:

    python3 -B test-h4-live.py --codec-tablet "$CODEC" "$LIVE_H4_TRIAL"

`LIVE_H4_TRIAL` must name the previously installed private H4 validation
workspace matching the script's accepted path. The check verifies the local
package, then reads board, storage and boot state and simulates the proposed
entry. It reports if the tablet321 images have not been staged. It does not
write an entry, stage images, reboot or guarantee physical recovery. This
tablet321 mode has only been tested with simulated device state and mocked
SSH; the actual J72t preflight remains outstanding.

For a separate allocator diagnostic, the `J72T_PRIME_DIAGNOSTIC=1` option
adds the PRIME error-preservation patch to an `--adbe-local` build. The input
is the original fixed pair expected by the build script; use a new private
output directory. The default build remains unchanged.

    bash test-prime-errno.sh "$PREPARED_MINIGBM_SOURCE"
    J72T_PRIME_DIAGNOSTIC=1 bash build-pvr-vendor.sh "$AOSP" "$FIXED_PAIR" "$NEW_OUTPUT" --adbe-local

The diagnostic logs a numeric import error and layout details if the ioctl
fails. It has not been installed or tested on the iPad; building it does not
alter the tablet321 image pair or establish that physical graphics works.

For a VM-only controlled error test, build the Android boot probe against the
diagnostic allocator output and set `J72T_PRIME_PROBE=1`. The optional path
intentionally sends a DRM ioctl to `/dev/null`, expects ENOTTY, then continues
the mapper checks. It must only be staged in a disposable VM image.

    J72T_PRIME_PROBE=1 bash build-pvr-android-boot-probe.sh "$AOSP" "$DIAGNOSTIC_OUTPUT" "$NEW_PROBE_OUTPUT"
    python3 -B verify-pvr-full-vm.py --prime "$VM_RAM_FILE"

The verifier requires both ordered logd records from the probe PID and a
Launcher3 displayed event. This does not exercise a physical GPU failure.

The separate VM-only system-path probe exercises Android's exported SP-HAL
namespace using a real hardware buffer, without a direct link to the vendor
allocator. It must be staged only in a disposable VM system image with the
matching service and SELinux label:

    bash build-pvr-android-boot-probe.sh "$AOSP" "$PREPARED_MINIGBM" "$NEW_PROBE_OUTPUT" --sphal
    python3 -B verify-pvr-full-vm.py --sphal "$VM_RAM_FILE"

`check-graphics-transitions.sh` also audits selected app-domain decisions in
the pinned policy. These checks do not establish real app-process namespace
access, PowerVR rendering or behavior on the physical iPad.

The diagnostic allocator can also be bound into a separate host-only tablet321
candidate. This writes a new vendor image and matching trial initrd; it checks
but does not copy or modify the original tablet321 system image. Use a new
private destination with space for the vendor image and trial files:

    python3 -B h4-prime-diagnostic-package.py build "$CODEC" "$DIAGNOSTIC_OUTPUT/libminigbm_gralloc.so" "$NEW_DIAGNOSTIC_PACKAGE"
    python3 -B h4-prime-diagnostic-package.py verify "$CODEC" "$DIAGNOSTIC_OUTPUT/libminigbm_gralloc.so" "$NEW_DIAGNOSTIC_PACKAGE"
    python3 -B test-h4-prime-delta.py "$CODEC" "$NEW_DIAGNOSTIC_PACKAGE"

The package contains a system-image reference, not system.img itself. It has
no live installer or registered boot entry and has not been booted on the
iPad. Keep the private package and its recovery payloads out of GitHub.

The read-only Pi preflight can validate this separate candidate when the iPad
and the existing H4 validation workspace are available:

    python3 -B test-h4-live.py --prime-diagnostic "$NEW_DIAGNOSTIC_PACKAGE" "$CODEC" "$DIAGNOSTIC_OUTPUT/libminigbm_gralloc.so" "$LIVE_H4_TRIAL"

It verifies the external system and diagnostic vendor before attempting SSH,
then checks the board and existing boot state without installing or rebooting.
This diagnostic mode has only been tested with simulated device state and
mocked SSH; it has not been run on the physical iPad. On a disposable FAT test
volume, pass `--prime-diagnostic` before the candidate's `trial` directory to
`test-tablet321-fat.py` to test the separately pinned entry writer.

The VM adaptation used for the full-boot diagnostic has its own pinned vendor
digest. Compare it with the candidate using the tool below; the tool checks
extracted path names, types, modes and contents against a fixed VM-delta list.
It does not compare SELinux labels or prove physical behavior.

    python3 -B test-h4-prime-vm-delta.py "$NEW_DIAGNOSTIC_PACKAGE/vendor.img" "$PREPARED_VM_VENDOR"

`test-h4-prime-navigation.py` observes an already-running, disposable H4 VM
with the tablet Canvas fixture, 2 GiB shared guest RAM, virtual input, preview
markers and dedicated `state.sock` and `wake.sock` QMP sockets. It validates a
Home frame and uses the existing input test to exercise 22 actions. It quits
that VM when finished and writes screenshots and detailed timing into its
private workspace. The launcher must independently verify image hashes and VM
adaptations; this observer does not do so. Never point it at a physical device.

### YUV diagnostic for J72t

The full image audit accepts the YUV candidate directly alongside its
original tablet321 system image. It verifies the candidate before extraction
and extracts into temporary RAM. It checks firmware, modules, executable
dependencies, graphics symbols, package signatures, hardware services and
the packaged audio and Wi-Fi configuration.

    python3 -B "$BOOT/audit-h4-package.py" --yuv-diagnostic "$YUV" "$CODEC" "$YUV_ALLOCATOR" "$AOSP/prebuilts"

Allow more than 2 GiB of free temporary RAM. The audit reads the source
images and does not connect to the iPad. Passing it does not verify native
Android graphics presentation or the runtime linker namespaces.

A complete private archive can include the verified tablet321 system image,
YUV vendor image and seven trial files. Use a new output path. This command
checks the source package and reads back every archive member before
publishing the archive.

    python3 -B "$BOOT/export-h4-yuv.py" build "$CODEC" "$YUV" "$YUV_ALLOCATOR" "$NEW_PRIVATE_ZIP"
    python3 -B "$BOOT/export-h4-yuv.py" verify "$NEW_PRIVATE_ZIP"

The archive uses the prefix `j72t-yuv-diagnostic/` and includes the two images
under `pair/` and the boot files under `trial/`. It is a diagnostic candidate
for a later physical trial. It does not install files or boot the device.
Keep it private because its kernel and vendor contain device firmware.

The `yuv-diagnostic` profile uses the unchanged tablet321 system image and
the host candidate from `h4-yuv-diagnostic-package.py`. Its trial entry is
`dev-j72t-android-642b5692`. The bound image directory ends in
`7158b701-6164a6b7`. The existing Omarchy entry remains the default in
the disposable boot-volume test.

Run the offline preflight and profile isolation checks from a private
directory containing the pinned Orchard `boot_reader.py`. Use the allocator
file for `YUV_ALLOCATOR` and package directories for the other inputs.

    python3 -B "$BOOT/test-tablet321-preflight.py" --yuv-diagnostic "$CODEC" "$LAUNCH" "$YUV" "$YUV_ALLOCATOR"
    python3 -B "$BOOT/test-h4-profile-isolation.py" "$LAUNCH" "$CODEC" "$PRIME" "$DISPLAY_PACKAGE" "$LAYERS" "$YUV"

For the disposable FAT procedure above, run the following inside the
new workspace after mounting its blank image.

    python3 -B "$BOOT/test-tablet321-fat.py" --yuv-diagnostic "$YUV/trial"

To reproduce the VM adaptation, start with the verified PRIME VM vendor
image from trial 564. Use an unused output path on a filesystem that
supports hard links. Keep all images and board data private.

    python3 -B "$BOOT/build-h4-yuv-vm.py" "$PRIME_VM_VENDOR" "$YUV_ALLOCATOR" "$NEW_VM_VENDOR"
    python3 -B "$BOOT/test-h4-prime-vm-delta.py" --yuv-diagnostic "$YUV/vendor.img" "$NEW_VM_VENDOR"

Only the disposable guest uses `NEW_VM_VENDOR`. The VM uses the exact
tablet321 system image, the adapted vendor, a VM kernel and a VM initramfs
that verifies the adapted image pair. Run the timed observer below, then
`verify-pvr-full-vm.py "$work/ram"` without the PowerVR hook option.
The VM has no extra app probe. Never stage these VM files on the tablet.

### Timed navigation with the full Android graphics probes

For the tablet Canvas VM, take a host monotonic timestamp immediately before
starting the prepared two-vCPU QEMU command. Pass it as the fourth argument.
The clock includes process startup and excludes image preparation. Keep the
same private memory file until all checks finish, including on a failed run.
The input test sends QMP quit when it finishes. Use the launcher's timeout
and cleanup if the observer fails before the input test starts.

    export J72T_VM_NATIVE_SCAN=1  # when _h4scan.so is built beside read-vm-logd.py
    origin=$(python3 -c 'import time; print(time.monotonic_ns())')
    "${qemu_command[@]}" &
    guest=$!
    python3 -B "$tools/test-h4-prime-navigation.py" "$work" "$tools" 65 "$origin"
    wait "$guest"

Timed mode checks the boot property and enforcing SELinux before input,
identifies the SystemUI service start, and waits for Launcher3 to receive
focus. It locates the Home button on the first drawer frame. Both the
drawer icon grid and exactly one recognized set of navigation glyphs must
be present. The normal and raised positions have distinct glyph masks.
The observer requires all 22 sampled targets in order, the same SystemUI
process and Launcher3 focus after returning Home, and a clean exit scan.
The first drawer match must precede 30 seconds even after accounting for
rounding of the two timing components. The three-argument mode still uses
observation time and the original input sequence.

For the adapted full605 guest only, check the retained data from that same
boot with these commands. Run the exit scan even if navigation fails.

    python3 -B "$tools/read-vm-logd.py" --check-exit "$work/ram"
    python3 -B "$tools/verify-pvr-full-vm.py" --pvr-bridge "$work/ram"
    python3 -B "$tools/verify-app-buffer-vm.py" --layers-pixel "$work/ram"
    python3 -B "$tools/verify-app-yuv-vm.py" --success "$work/ram"
    python3 -B "$tools/verify-pvr-app-property-vm.py" "$work/ram"

Run `python3 -IB test-h4-navigation-timing.py` for the synthetic controls.
See [timed VM results](h4-full605-navigation.md) for the measured scope.

### Additional tablet checks

    python3 -IB h4-tablet-codec.py "$TABLET" "$CODEC"
    python3 -IB test-h4-dual.py --codec-tablet "$CODEC/trial"

The package audit pins the H4 kernel firmware table to its compressed
image hash. Update the addresses from the matching System.map for a
new kernel. The audit compares vendor firmware bytes and checks the
J72t Wi-Fi PCI path, module alias, HAL factory, init bindings, VINTF
and both framework JARs. Association still requires an on-device test.

The graphics audit compares strong imports from both Vulkan HALs, the
system loader and three ANGLE libraries with their direct providers.
It checks versioned imports by provider and honors the Bionic global
fallback for libraries without the requested version node. This offline
check cannot reproduce runtime linker namespaces or GPU presentation.

    python3 -IB audit-h4-package.py --codec-tablet "$CODEC" "$AOSP/prebuilts"
    python3 -IB audit-h4-versions.py --codec-tablet "$CODEC" "$DUAL_KERNEL_BUILD" "$SAVED_BUILD"
    python3 -IB test-storage-trace.py "$CODEC/trial/initrd"
    python3 -IB test-panel-rows.py "$CODEC/trial/initrd"
    python3 -IB test-h4-operating-points.py "$CODEC/trial/s8003-j72t.dtb"
    python3 -IB ../test-j72t-touch.py --launch "$CODEC" --touch-build "$TOUCH_BUILD"
    python3 -IB export-h4-check.py --codec-tablet "$ARCHIVE" --from-package "$CODEC"
    python3 -IB export-h4-check.py --codec-tablet "$ARCHIVE"

Keep the extracted folder named tablet321. The updated offline iPadOS
checker uses this name to select its nine expected file hashes. Older
checker builds lack the new profile. The checker only reads files.

On the ARM64 KVM host, use the same TAP_DEX and display-cycle fixtures
as the comparison above. The packaged mode requires tablet321 and
checks its vendor digest and selector before the VM adaptations. It
does not insert the selector at startup. The other tap modes continue
to require tablet308.

    bash run-h4-reduced-motion.sh --bound-tablet --tap packaged "$TAP_DEX" "$CODEC" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle

### Bounded PCM test for tablet321 in ARM64 KVM

This experiment changes the private audio APEX in the disposable vendor
copy. It sets `ro.hardware.audio.tinyalsa.period_size_multiplier=2`
there so that two mixer bursts fit in the device buffer. Keep the
original tablet321 directory intact. The virtual ALSA card has no
physical or host audio output. These tests cannot verify speakers or
microphones.

On the build host, use a fresh WORK directory, the original tablet308
vendor image as BASE_VENDOR and the same Android 16 and kernel trees
used for H4. ALLOCATOR_BUILD supplies the saved vendor link libraries.
SWIFTSHADER_BUILD supplies the matching Soong bionic objects. Build from
the boot directory with the AOSP test keys available.

    mkdir -m 700 "$WORK"
    debugfs -R 'cat /apex/com.android.hardware.audio.apex' "$BASE_VENDOR" >"$WORK/source.apex"
    unzip -p "$WORK/source.apex" apex_payload.img >"$WORK/apex_payload.img"
    python3 -IB test-h4-monopipe.py "$AOSP"
    bash build-h4-monopipe.sh "$AOSP" "$WORK/apex_payload.img" "$ALLOCATOR_BUILD" "$SWIFTSHADER_BUILD" "$WORK/mono"
    bash build-vm-touch.sh "$KERNEL" "$TOUCH_BUILD" "$AOSP" "$WORK/pcm" --pcm-counters
    python3 -IB build-h4-pcm-apex.py "$AOSP" "$BASE_VENDOR" "$WORK/pcm/module/h4-audio.apex" "$WORK/mono/libnbaio_mono.so"

Copy h4-audio.apex, j72t-vm-pcm.ko and h4-pcm.dex from
`$WORK/pcm/module` into a separate COUNTERS directory on the VM host.
Use the tablet321 path for CODEC and the same display fixtures as above.

    bash run-h4-reduced-motion.sh --bound-tablet --bounded-pcm "$COUNTERS/j72t-vm-pcm.ko" "$CODEC" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle

The writer caps its pacing delay at 15/16 of the accepted audio duration
for a completed write. With data outstanding it retries at 1 ms intervals
up to a monotonic deadline of 180 ms plus the duration of at most 8192
requested frames. Scheduling can delay a return. A short
write still fails the retained warning check. The test requires a single
virtual playback interval from the verified HAL process overlapping at
least 350 ms of the AudioTrack test, with at least 24000 frames advanced.
The counters include all mixed frames in that interval. An app playback
head or a successful SoundPool decode alone is insufficient.

For a diagnostic baseline use --packaged-pcm with the ordinary --pcm
module and its adjacent DEX. This leaves the packaged APEX intact and
checks for retained warnings without requiring the new driver counters.

#### Repeated playback and stereo verification

Use the same build and launch commands as above with these paired flags.
Use a separate output and fixture directory for each pair. Place the
matching module and DEX beside the same bounded h4-audio.apex.

| build-vm-touch.sh | run-h4-reduced-motion.sh | Coverage |
| --- | --- | --- |
| --pcm-counters | --bounded-pcm | One silent track with driver counters |
| --pcm-repeat | --repeat-pcm | Three silent tracks with independent counters |
| --pcm-pattern | --pattern-pcm | Three tracks with distinct stereo markers |
| --pcm-stream | --stream-pcm | Three marked tracks followed by 32 seconds of streaming |

The multi-track tests release the 24000-frame track, wait six seconds,
play 48000 frames, release again, wait seven seconds and play 96000
frames. Each 48 kHz track must select the speaker route, report the
requested frame count and match a distinct interval from the same HAL.
All tests keep the boot, navigation, display and tap decoder checks.

In pattern mode the Java probe places three 32-frame stereo sequences
at 1/8, 1/2 and 7/8 of each track. The virtual playback driver inspects
newly queued samples and reports only marker IDs and positions. The
report requires exact channel order and spacing, matching stream start
times and playback counters reaching the last marker. This samples the
path through Android's mixer. It cannot establish bit-perfect playback
between markers or continuous audio in unrelated apps.

On the build host, exercise the patched Java generator and kernel
callback together with a simulated ring using the AOSP JDK and a C
compiler supporting the undefined behavior sanitizer.

    python3 -IB test-h4-stereo.py "$AOSP"

#### Sustained playback during navigation

Use the bounded MonoPipe library built above and a new output directory.

    bash build-vm-touch.sh "$KERNEL" "$TOUCH_BUILD" "$AOSP" "$WORK/stream" --pcm-stream
    python3 -IB build-h4-pcm-apex.py "$AOSP" "$BASE_VENDOR" "$WORK/stream/module/h4-audio.apex" "$WORK/mono/libnbaio_mono.so"

Copy the three files from `$WORK/stream/module` into a fresh COUNTERS
directory as above. Run on the paired ARM64 KVM host.

    bash run-h4-reduced-motion.sh --bound-tablet --stream-pcm "$COUNTERS/j72t-vm-pcm.ko" "$CODEC" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle

This mode retains the 4096-frame mixer burst and sets the tinyalsa
buffer multiplier to four on the guest copy. Eight 2048-frame periods
divide that buffer. The virtual playback driver advertises
SNDRV_PCM_INFO_BATCH and reports completed periods.
Late callbacks account for every elapsed period. The pointer can still
overtake the queued frames, which fails the check. Capture is unchanged.

For each short track, the Java probe saves the first time the playback
head reaches the end and the frame position from getTimestamp at that
point. It keeps the track open until Android reports the final frame
with a presentation timestamp. The observer checks the probe identity,
log sequence, timestamp age and the time and frame budget for the samples
after the final marker. A missing timestamp cannot satisfy these checks.
The playback head can advance before the mixer output reaches the card.

The fourth AudioTrack uses MODE_STREAM. After priming two blocks it
feeds 128 blocks of 12000 stereo frames in total. Each block carries
one numbered 32-frame sequence. A pass requires all 128 markers in
order and at exact spacing within one driver interval. Android must
report 1536000 frames in 31.8 to 32.5 seconds with zero underruns
while feeding and at most one after draining. The VM report compares
the playback head, driver counters and elapsed times independently.
For this track complete_ms is the playback head time. drained_ms is
the first observed final presentation. Both must fall within the time
limit. The 31.75 second minimum overlap with the virtual driver uses
the presentation timestamp (drained_ms minus age_ms) because the
playback head can advance while data is still buffered. The 32-second
test includes navigation load. Its timing measures a virtual route and
cannot establish speaker latency.

#### Measure playback buffer sizes and periods in the VM

To test the smaller virtual buffer, keep the same tablet321 input,
bounded APEX, DEX probe and mixer burst. Build a fresh module with the
DMA patch. Copy the three files from the new module directory into a
private directory named DMA on the KVM host, or use the matching
extracted VM add-on. Keep the original --stream-pcm files separate.

    bash build-vm-touch.sh "$KERNEL" "$TOUCH_BUILD" "$AOSP" "$WORK/dma" --pcm-dma
    python3 -IB build-h4-pcm-apex.py "$AOSP" "$BASE_VENDOR" "$WORK/dma/module/h4-audio.apex" "$WORK/mono/libnbaio_mono.so"
    python3 -IB test-h4-stereo.py "$AOSP"

On the Pi, use the optional native reader after building it locally.

    bash run-h4-reduced-motion.sh --native-scan --bound-tablet --dma-pcm "$DMA/j72t-vm-pcm.ko" "$CODEC" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle

The virtual driver requires forward writes and uses ALSA's
SNDRV_PCM_INFO_NO_REWINDS flag on playback. It records the write
position at start and reports the actual buffer, period and start
threshold when a marked stream stops. The observer requires the
matching audio process and stream start. In silent_pcm.dma, buffer
must be 12288 frames, period 2048, threshold 6144 and primed 8192.
The 48 kHz buffer holds 256 ms. The earlier 16384-frame buffer holds
about 341 ms. Capacity alone cannot establish end-to-end latency.
The same stereo, timing, navigation and sleep checks still apply.
The report records the module digest in silent_pcm.dma_module.
The replay tool recognizes the original measurement module as well.
New DMA trials require the forward-only playback module.

To compare the larger buffer with more frequent interrupts, replace
--dma-pcm with --dma-fine-pcm in the same command. This mode uses the
same module and probe. It requires 16 periods of 1024 frames, a 16384
frame buffer and 8192 frames for both the start threshold and initial
queue. A callback now covers 21.33 ms at 48 kHz. The report requires
the configured period count and matching measured geometry. A restart
in the middle of playback fails even if Android reports every frame.

The optional --clock-pcm experiment keeps the fine DMA geometry and
changes the pacing of blocking writes in the virtual audio package.
Build it in a fresh directory with the same inputs as the bounded
library. Use the forward-only module and continuous stream probe
from the DMA test. Keep all three files together outside the tablet
package. Supply the new directory as CLOCK_PCM.

    mkdir -m 700 "$CLOCK_PCM"
    bash build-h4-monopipe.sh --clocked "$AOSP" "$WORK/apex_payload.img" "$ALLOCATOR_BUILD" "$SWIFTSHADER_BUILD" "$WORK/clock-mono"
    python3 -IB build-h4-pcm-apex.py "$AOSP" "$BASE_VENDOR" "$CLOCK_PCM/h4-audio.apex" "$WORK/clock-mono/libnbaio_mono.so"
    cp "$WORK/dma/module/j72t-vm-pcm.ko" "$WORK/dma/module/h4-pcm.dex" "$CLOCK_PCM/"

On the VM host use the matching CLOCK_PCM directory.

    bash run-h4-reduced-motion.sh --bound-tablet --clock-pcm "$CLOCK_PCM/j72t-vm-pcm.ko" "$CODEC" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle

The first 98304 frames use 15/16 of nominal duration to build a
128 ms reserve at 48 kHz. Later writes use cumulative sample time.
A pause exceeding one 4096-frame burst resets the time origin. The
stall deadline still bounds partial writes. Check silent_pcm for
clocked_writer and clocked_apex_sha256. The stager rejects an archive
from the other pacing mode. Both modes use the same timing and
continuity checks. The virtual sound card has no audible output.

The --timing-pcm diagnostic uses the same clocked APEX and DEX
with an instrumented playback module. It measures each new ALSA
commit against the sample clock. Use --resume-pcm to compare an
alternative writer that queues the first burst after a long pause
without sleeping for another full burst. The deadline still bounds
partial transfers. Both options require the 16-period configuration.

    bash build-vm-touch.sh "$KERNEL" "$TOUCH_BUILD" "$AOSP" "$WORK/timing" --pcm-timing
    bash build-h4-monopipe.sh --resume "$AOSP" "$WORK/apex_payload.img" "$ALLOCATOR_BUILD" "$SWIFTSHADER_BUILD" "$WORK/resume-mono"
    mkdir -m 700 "$WORK/resume"
    cp "$WORK/timing/module/j72t-vm-pcm.ko" "$WORK/timing/module/h4-pcm.dex" "$WORK/resume/"
    python3 -IB build-h4-pcm-apex.py "$AOSP" "$BASE_VENDOR" "$WORK/resume/h4-audio.apex" "$WORK/resume-mono/libnbaio_mono.so"

Copy that resume directory to the VM host. For the timing control,
use a second copy with the --clocked APEX in place of h4-audio.apex.

    bash run-h4-reduced-motion.sh --native-scan --bound-tablet --resume-pcm "$RESUME/j72t-vm-pcm.ko" "$CODEC" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle

For the three-burst startup trial, substitute --reserve-pcm for
--resume-pcm with the same directory. This changes only the virtual
ring geometry. Twenty periods of 1024 frames put the start threshold
at 10240 frames. Three 4096-frame writes must be queued at start.
The buffer can hold 426.67 ms at 48 kHz. The extra initial write can
cost a burst of startup latency. The 32-second stream and all timing
checks still apply.

In silent_pcm.refill_timing, longest_gap_us is the longest interval
between nonempty refills including the first one from DMA start.
min_lead_frames compares the previous application pointer with the
continuous 48 kHz sample clock just before each refill. The reported
ALSA cursor advances in whole periods. gap_end_us and min_lead_at_us
are offsets from DMA start. stop_gap_us is the time from the last
refill to stop. These figures describe the silent virtual device.
A restart still fails the single-interval check.

To test playback position using only frames accepted by tinyalsa,
use the same 20-period setup with a second private library. Build
against the original payload and the same resume MonoPipe.

    bash build-h4-output.sh "$AOSP" "$WORK/apex_payload.img" "$ALLOCATOR_BUILD" "$SWIFTSHADER_BUILD" "$WORK/output"
    mkdir -m 700 "$WORK/submitted"
    cp "$WORK/resume/j72t-vm-pcm.ko" "$WORK/resume/h4-pcm.dex" "$WORK/submitted/"
    python3 -IB build-h4-pcm-apex.py "$AOSP" "$BASE_VENDOR" "$WORK/submitted/h4-audio.apex" "$WORK/resume-mono/libnbaio_mono.so" "$WORK/output/libalsautilsv2.so"

Copy submitted to the VM host. Set SUBMITTED to the copied directory.
Use --record only when there is space in /dev/shm for the capture.
Omit it to run just the driver and navigation checks.

    bash run-h4-reduced-motion.sh --native-scan --bound-tablet --submitted-pcm --record "$SUBMITTED/j72t-vm-pcm.ko" "$CODEC" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle

This library assumes one virtual playback stream. The initial status
call anchors the framework frame count on each open. The writer counts
completed writes, including partial ones, without updating the framework
counter. A lock serializes each write with the queue depth measurement.
A full ring may delay a query. Check silent_pcm.submitted_frames and
output_library_sha256 along with the playback results. This option is
specific to the disposable VM vendor copy. It leaves the tablet package
unchanged. The host tests use a C compiler and pthreads for the mock PCM.

The optional --steady-pcm configuration uses the same driver and
submission tracking with a different MonoPipe. The three-write ALSA
start gate stays in place. The new writer gradually adds 1024 frames
of lead over eight full writes and pays for every write after idle.
Build the private directory as follows.

    bash build-h4-monopipe.sh --steady "$AOSP" "$WORK/apex_payload.img" "$ALLOCATOR_BUILD" "$SWIFTSHADER_BUILD" "$WORK/steady-mono"
    mkdir -m 700 "$WORK/steady"
    cp "$WORK/resume/j72t-vm-pcm.ko" "$WORK/resume/h4-pcm.dex" "$WORK/steady/"
    python3 -IB build-h4-pcm-apex.py "$AOSP" "$BASE_VENDOR" "$WORK/steady/h4-audio.apex" "$WORK/steady-mono/libnbaio_mono.so" "$WORK/output/libalsautilsv2.so"
    python3 -IB test-h4-monopipe.py "$AOSP"

Copy steady to the VM host. Substitute --steady-pcm and the module
from this directory in the submitted command above. Expect 1024
priming_frames, zero resume_credit_frames and the pinned MonoPipe hash.
For the earlier profile use --submitted-pcm with its matching archive.

To exercise a route that is already playing audio, build the second
probe and copy the steady APEX into the same private directory.

    bash build-vm-touch.sh "$KERNEL" "$TOUCH_BUILD" "$AOSP" "$WORK/active-build" --pcm-active
    mkdir -m 700 "$WORK/active"
    cp "$WORK/active-build/module/j72t-vm-pcm.ko" "$WORK/active-build/module/h4-pcm.dex" "$WORK/steady/h4-audio.apex" "$WORK/active/"

Copy active to the VM host and set ACTIVE to its path.

    bash run-h4-reduced-motion.sh --native-scan --bound-tablet --active-pcm "$ACTIVE/j72t-vm-pcm.ko" "$CODEC" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle

For repeated cold boots, optionally prefix the same command's arguments
with --prepare-boot. This builds the disk once and prints a digest without
starting QEMU. Use Python 3.11 or later and a private account on Linux with
tmpfs space for both staging and the guest. For example, in Bash

    args=(--native-scan --bound-tablet --active-pcm "$ACTIVE/j72t-vm-pcm.ko" "$CODEC" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle)
    bash run-h4-reduced-motion.sh --prepare-boot "${args[@]}"
    # Set DIGEST to the 64 hex digits printed by the successful preparation.
    bash run-h4-reduced-motion.sh --boot-prepared "$DIGEST" "${args[@]}"

The active PCM example above runs without video recording. To record
a prepared panel tour, use the six-burst PCM module and classic touch
profile with --native-scan --bound-tablet --six-burst-pcm --record.
Keep those flags in the same order for --prepare-boot, --prepare-init-log,
--prepare-panel, --prepare-sync and --boot-panel. Use the digest from
each preceding stage. Recording changes the digest. Leave --timed-touch
off because the additional gestures change its expected contact count.
The runner still enforces the end-to-end 30 second limit when recording.
For a VM-only comparison, insert --sf-transaction-trace 0 or
--sf-transaction-trace 1 after --native-scan and before --bound-tablet.
Apply the same arguments at every stage and generate a fresh digest.
The experiment sets debug.sf.enable_transaction_tracing only in the
temporary vendor image. The report requires init to observe the selected
property while SurfaceFlinger runs, before the first Home frame. It
rejects mixed settings within a repeated series. This is a property
check. The older standalone H4 probe also queries SurfaceFlinger itself.
Omitting this option keeps the packaged setting.
Report preparation separately when the fixture is created from scratch.

It pins the prepared bytes, including the sparse disk layout, kernel,
initramfs, command line and input checks. Each launch verifies the digest,
creates new guest RAM and writes to temporary QEMU overlays. The marked
input checks come from preparation. All runtime observations are new.
The report includes per-launch verification time in runner_to_ready_s.
Budget separately for the initial preparation and about 1.42 GiB of
resident tmpfs storage under /dev/shm/h4-boot-DIGEST until reboot.
Rebuild after changing inputs, including files replaced at the same
paths. The digest identifies the saved copy and cannot establish that
it reflects subsequent edits. Omit both options for fresh staging.

For service diagnostics, derive a second verified profile from this
same prepared fixture once. Keep all arguments and paths identical.

    bash run-h4-reduced-motion.sh --prepare-init-log "$DIGEST" "${args[@]}"
    # Save the new digest as LOG_DIGEST. Use it for subsequent runs.
    bash run-h4-reduced-motion.sh --boot-init-log "$LOG_DIGEST" "${args[@]}"

This verifies the baseline digest before sharing immutable files and
writing separate arguments and preparation metadata. Only this VM
gets log_buf_len=512K and printk.devkmsg=on. The observer requires
the expanded ring and an explicit normal bootanim exit. It matches
each init PID with UID 1000 and its SELinux caller domain in service
manager records before input, then checks the same PIDs against
retained init properties and logd after navigation. A missing record
fails verification. The regular prepared boot retains its original
log settings. Neither profile changes the tablet images.

Prepared launches check the pinned archive and the saved disk concurrently.
The disk reader maps only allocated ranges, hashing each extent in order
with its starting and ending byte offsets. The archive reader schedules
the largest file first and checks up to two entries at a time. It maps
files of at least 1 MiB read-only and streams smaller files. All checks
still use SHA-256 over every populated byte. Keep the archive unchanged
while verifying it. Replacing or truncating a mapped file invalidates
the run. Recreate earlier fixtures because prepared-h4.py is itself
covered by the fixture digest.
The launcher waits for both checks to succeed before starting QEMU.
The early boot observer searches allocated ranges of the tmpfs memory
file for the kernel banner. This avoids allocating every unwritten
page just to look for a message. It checks newly populated regions on
the next pass and falls back to the full search if the file system
does not support sparse extent queries. The time origin is unchanged.
The host_phases_s field archive_and_fixture measures their combined wall
time. To check repeatability, pass at least two complete guest logs in
launch order from the same preparation and host session.

    python3 -IB report-h4-apps.py --prepared-series "$FIRST_LOG" "$SECOND_LOG"

This command checks each full trial, rejects duplicate guest directories
or start times, and counts a launch at exactly 30 seconds as a miss.
It includes host preparation on every launch. The single-run field
verified_startup_under_30_seconds still measures guest startup alone.
Prepared runs must also pass runner_to_ready_under_30_seconds. The
runner overlaps the native scanner self-test with tablet verification
and waits for both before staging. The series report lists setup times
in launch order and the smallest margin across all launches. A series
cannot mix virtual panel evidence with missing panel evidence.

The exit scan also prints retained Android ActivityTaskManager display
durations for Settings and Files. These start inside Android, while
actions_ms starts at input and ends at a matching guest screen. Do not
subtract the two to infer driver latency. Records may disappear before
the exit scan and a warm activity may not emit a new display event.

The new probe waits six seconds after the first clip before playing
the background track. It then waits 2.8 seconds before the marked
one-second clip. This leaves time for the previous driver interval
to close while still testing a clip played over an active background.
The silent virtual stream uses signed samples of magnitude 24576 for
its 32-frame numbered markers. This gives the sign decoder more room
for concurrent UI sounds. The number, spacing, IDs and acceptance
thresholds are unchanged. Keep this test on the silent VM sink.
Rebuild the probe and disk together. Older active probe logs remain
readable for comparisons.
Its head must advance both before and during the one-second probe.
The report checks that the same virtual device interval started at
least two seconds before that request, extended through confirmation
and contained the expected stereo positions. Both log tags carry
the same three timestamps. The reader requires all three from one
tag, at least two from the other, matching payloads, the same
sender and consistent event ordering. It never combines two
incomplete sequences. The original three clip limits, stream checks
and startup deadline still apply.

For a timestamp spanning two 16 KiB pages the log reader can recover
the tail using a unique following record from the same UID, PID and
thread with the next sequence number, expected tag and a timestamp
within 200 ms. It rechecks the bytes before using them. The tail
comes from the original record. The other copy remains an independent
check. On disagreement the observer records both sets of sender IDs,
sequence numbers, priorities, lengths, format checks and payload hashes
before failing the trial.

For a failed timing run, inspect the original guest log with

    python3 -IB diagnose-h4-pcm.py "$LOG"

This reads the short-track stereo positions, driver counters and
Android timestamps. A negative driver_start_offset_ms means the
driver was already running. estimated_first_frame_ms uses the
first stereo marker and the sample rate to estimate when the new
track reached that output. The value presentation_minus_estimated_tail_ms
compares the Android timestamp against the estimated end. A negative
difference means the timestamp was early. Missing, malformed or
duplicate inputs fail, as do timing violations. This diagnostic
cannot certify the boot, app, power or continuous stream checks.

The power reader also checks for a split PowerManagerService tag
at 16 KiB page boundaries. It accepts a reconstructed transition
only with an intact header, a complete event, stable bytes and a
unique continuation followed by another matching server record.

When a SystemUI total is missing, check-h4-systemui.py also checks
16 KiB page boundaries. It requires a prior component timing from the
same main thread, a unique continuation followed by a system server
record, consistent sequence numbers and times, and stable bytes.
Missing or ambiguous evidence still fails the run.

### Offline verification of the two-core H4 launch package

Run from this directory in the Linux build environment. Use the trusted
Android 16 checkout and the saved output of build-j72t-touch.sh. The
package contains trial/ and pair/ as described below. Keep the package
and raw test results private. No connected iPad is required.

    python3 -I -B test-audit-h4.py
    python3 -IB test-h4-operating-points.py "$PACKAGE/trial/s8003-j72t.dtb"
    python3 -IB audit-h4-versions.py "$PACKAGE" "$DUAL_KERNEL_BUILD" "$SAVED_BUILD"
    python3 -I -B audit-h4-package.py "$PACKAGE" "$AOSP/prebuilts"
    python3 -B ../test-j72t-touch.py --launch "$PACKAGE" --touch-build "$TOUCH_BUILD"

For the symbol version check, use the dual kernel build directory
containing the packaged Image.gz and vmlinux.symvers. The saved module
build must contain the paired Module.symvers and .config. All imported
symbol CRCs are compared with the table for this build. A match cannot
guarantee probe success on the tablet.

The operating point test modifies temporary copies and rejects incorrect
CPU and GPU tables, disabled cores, incorrect firmware references and
VM policy markers. The audit checks the embedded Apple frequency driver,
statistics configuration and both CPU references. The saved spin-table
release addresses are zero. A physical boot must still supply the correct
runtime configuration. This offline audit cannot establish driver binding,
CPU bring-up or acceleration.

Include /usr/sbin on PATH. The audit uses Linux e2fsprogs, fdtget,
modinfo, readelf, OpenSSL, the AOSP JDK 21, apksigner and external/avb.
Allow several GiB of free /dev/shm. It reads the pinned ext4 images
without mounting or repairing them. Temporary extraction as a normal
user does not reproduce filesystem ownership or SELinux labels. The
AVB checks bind each payload to its packaged public key. Platform key
trust, link namespaces and device behavior require independent checks.
The host parser fixture needs a C compiler with ASan and UBSan.

For repeated full-resolution Android tests on the ARM64 KVM host,
configure QEMU on PATH as for test-h4-kvm.sh. Choose a new directory.

    bash repeat-h4-kvm.sh 3 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$NEW_LOG_DIR"
    python3 -I -B report-h4-series.py "$NEW_LOG_DIR"/guest-*.log

The loop uses the bound direct-init guest with virtual devices, split
host affinity and two Settings launches. It stops on invalid evidence.
A complete late run counts against the final result even if later runs
are fast. Exit zero requires all Home frames strictly before 30 seconds.
Use J72T_VM_PIN_WORKERS=1 only for a separate experiment assigning KVM
workers to host CPUs 2 and 3. This changes host scheduling only. The
series report rejects mixed worker or fallback style configurations.

For a separate timing diagnostic, run the following on the KVM host
after the Android boot property appears in the current guest log. Use
the private guest directory printed by the same test.

    nice -n 18 taskset -c 0 python3 -B profile-h4-launch.py "$GUEST/ram" --collect

The read-only probe searches the disposable VM's Android event records
for Launcher3 through display or a 16-second sampling window. Omit
--collect for one pass. Keep the guest alive during sampling. Collecting
on the observer CPU may affect timings, so separate these runs from
unprobed benchmarks. Run test-profile-h4.py for decoder fixtures.

Time zero is estimated from the display record and Android's reported
activity duration. The breakdown uses the actual creation request and
onCreate callback records. Missing or compressed log chunks can leave
the breakdown unavailable. The delay before onCreate may include main
thread work, framework dispatch and scheduling. The interval after the
callback includes more than drawing. These intervals cannot identify
individual blocking calls or establish physical display latency.

### J72t ADBE and USB service trials

The latest **experimental** one-time entry is `dev-j72t-android-91d64777`.
Its ID comes from the kernel because the ramdisk is identical to the
02173e7d trial. The latter uses an XR24-only kernel and should remain
unselected. The H4 entry uses `console=null` to keep kernel messages
off the panel. Linux logs, USB trace, preinit progress markers and the
seven-minute recovery path remain enabled. Firmware or bootloader text
can still appear. The physical home screen has yet to be confirmed.

The physical profile targets the cellular J72t on S8003 only. Keep the
private images, AOSP test binaries, device firmware, logs and recovery
contents local. The Android system and vendor live in a separate directory
on the Omarchy Linux filesystem. The real Android tests have temporary
data and metadata. Do not use the device for sensitive accounts.
Keep the installed Omarchy default intact. Early failures can require
manual recovery even with the timer.

The trial chain and the inputs to each builder are pinned in the scripts.
Run the builders in Linux with fresh private output directories. The
firmware kernel builder expects the saved single-core configuration,
its original reboot source and the earlier verified vendor image. It
uses a private mount namespace. The service kernel adds a real USB
gadget state reader and a 420-second recovery deadline.

    bash build-builtin-firmware.sh --service CANDIDATE SAVED_BUILD AOSP SINGLE_CPU_REBOOT_C FW_VENDOR_IMG KERNEL_OUTPUT
    python3 -B trial-policy.py --service RESPONSIVE_PAIR QEMU_AARCH64 LINKER64 BIONIC_LIB64 POLICY
    python3 -B service-images.py FIRMWARE_PAIR ARM64_SWIFTSHADER POLICY SERVICE_PAIR
    bash build-pvr-vendor.sh AOSP FIXED_PAIR LOCAL_GRAPHICS --adbe-local
    python3 -B adbe-images.py SERVICE_PAIR BGRA_SURFACEFLINGER LOCAL_GRAPHICS/libminigbm_gralloc.so ADBE_PAIR
    python3 -B bind-service.py --adbe BUILTIN_TRIAL KERNEL_OUTPUT/build/arch/arm64/boot/Image.gz ADBE_PAIR ADBE_TRIAL
    python3 -B stage-responsive.py --adbe export SERVICE_PAIR ADBE_PAIR DELTA

For the H4 entry, start with the verified service build and the same
ADBE image pair. WORKSPACE contains native-e136b3f and aosp. The kernel
builder restricts the opaque AR24 interpretation to the J72t S8003
primary. Keep older entries intact. With the reviewed Orchard reader,
validate the new trial first on the host and then on the tablet.

    bash build-h4-panel.sh WORKSPACE KERNEL_OUTPUT H4_OUTPUT
    python3 -B bind-service.py --h4 BUILTIN_TRIAL H4_OUTPUT/build/arch/arm64/boot/Image.gz ADBE_PAIR H4_TRIAL
    python3 -B test-orchard-android.py BOOT_READER H4_TRIAL 02173e7d92348100ad81f11d0e43a26e018467a6d89055623c945d2170bc6396

From the private H4 trial directory on the tablet, with boot_reader.py
beside the verified payloads, use `orchard-panel-entry.py --h4 --check`
before `--h4 --add`. Use `--h4 --verify` to recheck an existing installation.
These checks protect the previous entries and do not arm the selector.

For isolated recovery tests only, rebuild the H4 kernel with two
possible and online CPUs. Use a fresh directory and the original
pinned USB service build. Keep this firmware-bearing image private.
The normal H4 installer and one-core command line remain unchanged.

    bash build-h4-panel.sh --vm-dual WORKSPACE KERNEL_OUTPUT NEW_DUAL_OUTPUT

Use the verified USB recovery initrd, its original system and vendor
pair and the development PCI and VKMS modules in the VM. The harness
checks the candidate image hash, sets nr_cpus=2 and j72t_return=420-dual
in the guest only and adjusts the copied CPU guard. Supply the absolute
path to the newly built Image.gz as DUAL and its SHA-256 as SHA.

    bash test-staged-nvme.sh --vm-dual-service-failure "$DUAL" "$SHA" "$TRIAL" "$PAIR" "$PCI" "$INITRD_SHA" "$VKMS"
    bash test-staged-nvme.sh --vm-dual-service-timed "$DUAL" "$SHA" "$TRIAL" "$PAIR" "$PCI" "$INITRD_SHA" "$VKMS"

The first test injects a failure at data attachment. The second
requires both init stages and the explicit deadline message. Both
require the two-CPU and 420-second kernel messages, armed recovery,
and Orchard kernel and init. These runs use a synthetic disk without
an installed Omarchy root and do not test the Apple CPU stop sequence.

For the separate full-resolution two-core H4 KVM launch test,
set `J72T_VM_SERVICE_KERNEL` to the absolute private path of the
same pinned dual Image.gz. This adds the 420-dual guest argument.
The report requires explicit evidence of timer startup and recovery
arming in addition to the normal Home and interaction checks. The
KVM input run ends before expiry. Use the separate timed test above
for expiry evidence.

To package the two-core candidate offline, use the original one-core
H4 trial directory, dual Image.gz, the physical ADBE image pair and
an unused private directory. The output contains device-specific
recovery files and stays off GitHub.

    python3 -B bind-h4-dual.py "$H4_TRIAL" "$DUAL" "$ADBE_PAIR" "$NEW_TRIAL"
    python3 -B test-h4-dual.py "$NEW_TRIAL"
    python3 -B test-storage-trace.py "$NEW_TRIAL/initrd"
    python3 -B test-panel-rows.py "$NEW_TRIAL/initrd"

Run the packaged recovery check with the development PCI and VKMS
modules. The guest keeps the packaged CPU checks, timer readback
and original Android images. The harness supplies virtual storage
and display drivers and injects a failure at data attachment.

    bash test-staged-nvme.sh --vm-dual-service-failure "$NEW_TRIAL/linux" \
        7325b5681056368d4bbca65af459992f832ad65a77fd30cc8516c45f9393c0b1 \
        "$NEW_TRIAL" "$ADBE_PAIR" "$PCI" \
        ea703e58237a08a473065a8c194cfe35e2b49a1d1d61d53c1730de595e138495 "$VKMS"

This package has no physical installer entry. The one-core selector
still targets its original profile. Renewal defaults to one core.

For a separate offline candidate, pass `--direct-init` before the
four arguments to `bind-h4-dual.py`. That variant drops the fixed
two-second pause after the last cleanup message. It preserves the
return image, CPU checks, failure handlers and USB reporting delays.
Use the same three tests above on the new directory. For the VM
failure test, set `J72T_VM_DIRECT_INIT=1` and replace the initrd hash
with `39fdd299bd62e59d804f946e6bca2e365794951a633b37c27663a2bf4cf4c350`.
The default command still requires the original initrd.

To bind the two-fps startup animation and early GL request into their
own offline package, use that verified direct trial as the first input.
The builder needs debugfs, e2fsck and free temporary RAM storage. It
retains the original physical vendor image, kernel, device tree, recovery
helpers, USB tracing and timer. It changes the system digest and the
four matching stage paths in preinit. No synthetic device overlays
or experimental CPU driver are included in the output.

    python3 -B build-h4-launch.py "$DIRECT_TRIAL" "$ADBE_PAIR" "$LAUNCH"
    python3 -B test-h4-dual.py "$LAUNCH/trial"
    python3 -B test-storage-trace.py "$LAUNCH/trial/initrd"
    python3 -B test-panel-rows.py "$LAUNCH/trial/initrd"

For the failure test above use `$LAUNCH/trial` and `$LAUNCH/pair`,
export `J72T_VM_DIRECT_INIT=1 J72T_VM_BOUND_LAUNCH=1` and supply
`65acc02e1d3533b42a787e50c2f33a06d51082d126c306d4b316eaa97a44986c`
as the initrd digest. For the virtual navigation profile below set
the same two flags and `J72T_VM_PACKAGE="$LAUNCH"`. Omit the dots,
preload and driver overrides. The VM still needs virtual devices and
the virtual vendor adaptations. Keep the launch package private and
offline. Neither a physical return nor panel presentation is verified.

Check the actual two-core kernel configuration and Orchard parser with
the pinned reference reader. Then, on the Pi with the trusted boot
scripts, SSH alias `ipad`, libfdt and fdtget available, compare the
candidate to an already running Omarchy session.

    python3 -B test-orchard-android.py "$READER" "$LAUNCH/trial" 65acc02e1d3533b42a787e50c2f33a06d51082d126c306d4b316eaa97a44986c
    python3 -I -B test-h4-live.py "$LAUNCH" "$LIVE_H4_VALIDATION_DIRECTORY"

The second argument to the live test points at the existing private
single-core H4 validation directory on the tablet, including its pinned
boot_reader.py. The preflight uses noninteractive sudo for read-only
inspection. It verifies the Android images on the Pi and checks the
launch archive's filesystem binding against the tablet root. It
compares boot and live memory properties and validates the installed
H4 entry. It streams the launch payloads to RAM and models an extra
entry against the current root partitions and default selection.
The simulated file lookups cover presence and size only. The check
does not allocate FAT extents, stage the Android pair, select an
entry, load a kernel or reboot. Run it again after a session change.
If the independent launch stage already exists, the check requires
exactly the two expected files and validates their digests, owner,
mode, link count and filesystem.

To reproduce the separate image stage after a successful preflight,
export the delta on the Pi. Run the second command only on the
verified running J72t with the transferred private delta and trusted
scripts in a private RAM directory.

    python3 -I -B stage-responsive.py --launch export "$ADBE_PAIR" "$LAUNCH/pair" "$DELTA"
    python3 -I -B stage-responsive.py --launch stage "$DELTA"

The unchanged vendor image requires an empty patch. Both images are
independently copied and checked before publication. The procedure
refuses an occupied destination and leaves the boot volume unchanged.
Recheck both files with the live preflight after staging.

To exercise the two-core package on the KVM host, put the verified
offline files under `trial` and the bound ADBE images under `pair`
in a private directory. Set `J72T_VM_PACKAGE` to its absolute path.
Use the original extracted responsive archive for the checked virtual
PCI, touch and button modules and the H4 directory for VKMS.

    J72T_VM_PACKAGE="$PACKAGE" J72T_VM_SPLIT_CPUS=1 J72T_VM_SETTINGS_TEST=1 \
        bash "$BOOT/test-h4-kvm.sh" "$RESPONSIVE_VM" "$H4_FILES"

With those flags the system and vendor images remain byte-identical.
The harness supplies a virtual tree, disk identity, PCI, input and
VKMS modules, shortens namespace polling and drops the physical USB
trace argument. A fresh guest can stop at the Android lock screen.
The profile has no virtual Bluetooth controller.

Add `J72T_VM_PACKAGE_DEVICES=1 J72T_VM_RETAIN_SYSTEM=1` for automated
navigation on a credential-free guest. This removes Bluetooth feature
declarations in the disposable vendor copy, installs virtual input
configuration, startup markers and the reviewed launcher and display
overlays, and expands the blank data template to 768 MiB. The test
checks the packaged graphics binaries, properties and compiled policy
before and after editing. The system image remains unchanged unless
`J72T_VM_PACKAGE_DOTS=1` selects a two-frame-per-second boot animation.
That option also permits `J72T_VM_PRELOAD_GL=1` to request earlier
GL context creation. Each edit is confined to a disposable copy.
Use a clean shell without driver or Settings overrides from other tests.

The full packaged VM timing run uses the following flags.

    J72T_VM_PACKAGE="$PACKAGE" J72T_VM_PACKAGE_DEVICES=1 J72T_VM_PACKAGE_DOTS=1 \
    J72T_VM_PRELOAD_GL=1 J72T_VM_RETAIN_SYSTEM=1 J72T_VM_SPLIT_CPUS=1 \
    J72T_VM_SETTINGS_TEST=1 bash "$BOOT/test-h4-kvm.sh" "$RESPONSIVE_VM" "$H4_FILES"

Reproduce the two system edits in a temporary RAM filesystem and
compare with the tested ARM64 guest digest using the original ADBE
system image as input.

    python3 -B test-h4-launch-image.py "$PACKAGE/pair/system.img"

For the separate temporary Home style trial, build the overlay from
the packaged Settings APK or the guarded APK as described below.
Add `J72T_VM_FALLBACK_APK` with its absolute path to the timing run.
The packaged profile keeps Settings unchanged and checks its prebuilt
ART status and the active overlay at runtime. To compare dispatch
without the diagnostic pause, point `J72T_VM_PACKAGE` at the package
with the direct initrd and add `J72T_VM_DIRECT_INIT=1`.

For an opt-in driver comparison only, use that direct profile with
the fallback overlay and set `J72T_VM_DUAL_DRIVER` to the absolute
path of the reviewed SWIZZLE binary. The disposable vendor copy
replaces only the active pastel library among the protected graphics
and policy files. The original driver digest and selection property
must match before the edit. Readback requires the SWIZZLE digest,
the original SELinux label and unchanged companion digests. Leave
the variable unset for baseline timings. The comparison driver also
changes queue handling and JIT settings, so a timing difference
cannot be attributed to pixel conversion alone.

Exercise the rejection paths using a reviewed all-client queue driver
as the disallowed candidate. Run from the ARM64 KVM host with debugfs
on PATH and the original inputs.

    python3 -B "$BOOT/test-h4-conversion-guard.py" "$PACKAGE" "$RESPONSIVE_VM/vm-vendor.img" "$ALL_QUEUES_DRIVER"

Use the previously verified ARM64 compositor from
`build-vm-surfaceflinger.py` in the parent directory. This reuses its
Skia BGRA hardware-buffer mapping. The J72t build retains its display
controller, touch firmware, real DRM composer, and physical device tree.
The compositor and boot animation use the service profile's explicit
JIT permissions with SELinux enforcing. SwiftShader uses the CPU for
rendering. A PowerVR render node alone does not demonstrate accelerated
Android composition.

To check graphics queue support in the running Omarchy session, use
`python3 -IB probe-orchard-queues.py` as the unprivileged tablet user
with render node access. The probe checks the J72t S8003 board identity
and uses the installed PowerVR Mesa driver. It creates a Vulkan device,
checks two queue handles and releases the device without presenting a
frame or submitting work. The Linux result cannot attest to Android's
Vulkan HAL.

For an offscreen transfer check, compile the shared C probe on an
ARM64 glibc host with Vulkan headers and the loader development package.

    gcc -O2 -std=c11 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -Werror -Wl,-z,max-page-size=16384 -o check test-h4-queues.c -lvulkan

Check the binary digest after transfer. Run `timeout -k 2 12 ./check`
as the unprivileged tablet user on the J72t. The probe submits two
independent fills and verifies both buffers. It then writes fresh
patterns and exchanges halves across two queues using two binary
semaphores and a final fence. No surface or display is acquired.

Add `-DJ72T_BLIT` to the C build for a 1536 × 2048 RGBA to BGRA
conversion. Add both `-DJ72T_BLIT` and `-DJ72T_BLIT_ODD` for a reverse
1535 × 2047 blit that exercises the scalar remainder. The pitches in
both host buffers are 6336 bytes. The test verifies alpha, color
ordering, every visible pixel and every output padding byte. Timing
starts before queue submission and stops after the fence. It includes
upload, conversion and readback. The test does not measure scanout.

For the Android software HAL, run the same `test-h4-queues.sh` with
`J72T_BLIT=1` or `J72T_BLIT=reverse`. Use `--jit 1 --swizzle` on
`build-h4-swiftshader.py` for the optimized per-instance queue
configuration. The extra source is applied only to the private build.
The fast path accepts full-size nearest, single-layer, single-sample
2D UNORM copies between RGBA8 and BGRA8. Other blits still use the
original routine. The VM checks the new library hash before use.

To check the existing staged pair under Omarchy, run
`check-orchard-pair.sh --adbe` as root, then use the project allocator
harness with the pinned ARM64 probes. Each invocation uses a private
mount namespace, read-only images and a short-lived low-privilege process.

    J72T_TEST_VENDOR=staged-adbe bash test-orchard-allocator.sh --gralloc-roundtrip GRALLOC_ROUNDTRIP
    J72T_TEST_VENDOR=staged-adbe bash test-orchard-allocator.sh --gralloc-ipc LOCAL_GRAPHICS/gralloc-ipc
    J72T_TEST_VENDOR=staged-adbe bash test-orchard-allocator.sh --adbe-buffers LOCAL_GRAPHICS/adbe-buffers

Rebuild LOCAL_GRAPHICS with build-pvr-vendor.sh --adbe-local before
using the updated probe. The pinned test binary imports private RGBA
buffers at 1536 by 48, 128 by 128, 1233 by 48 and 1233 by 128. The
last two heights are test cases for a previously observed width. The
test checks visible dimensions, byte pitch, pixel stride, plane size
and backing storage separately. Run ../test-adbe-layers.sh with the
AOSP root for a host test with simulated DRM allocation and release.

The staged-adbe IPC check requires the gralloc-ipc binary from this
same --adbe-local build. It transfers the two original full-screen
formats and seven more RGBA textures over private Android Binder RPC.
The sender keeps the first 1536x2048 texture live while transferring
the BGRA target, 2048x1536 landscape, 2047x1535 and 1535x2047 resized
textures and four smaller UI surfaces. It checks the original inverted
pixels after each transfer and again after releasing the last replacement.
This tests concurrent buffer lifetime and stride changes. It does not
rotate the panel or issue a hardware plane rotation request. For
each texture the sender writes row-specific guards after the last
visible pixel. The receiver checks those guards and inverts visible
pixels only. The sender checks both on return. Standard PowerVR builds
still use a separate full-screen-only IPC probe. Use the matching test-orchard-allocator.sh and freshly
built binaries together.

The host layout test also runs six two-process imports. It transfers
an actual file descriptor over a private Unix socket and uses shared
memory through minigbm. The DRM ioctls are simulated. The host test
does not exercise Android Binder or allocate physical display buffers.

The last test compares XR24 and the allocator's native AR24 on the same
three private buffers. It fails if any native registration is rejected.
The stock XR24-only Omarchy kernel is expected to fail this check.
The probe leaves plane selection to the running system. A successful
registration still needs a physical presentation test. Validate the independent
Orchard entry and its original default with the reviewed boot reader
before a one-time test. The Pi selector consumes a short-lived request
once. The default remains Omarchy.

For a separate test of the running Linux driver, use Python 3 with
libdrm and ordinary video group access on the J72t S8003. Run
`python3 -I -B test-adbe-transfer.py --xr24-control` on the original
XR24-only kernel. Omit the switch to require native AR24 as well.
The test uses DRM dumb allocations and two independent card opens.
It transfers DMA-BUF descriptors, releases the originals, checks every
pixel through the receiver's re-export and registers private framebuffers.
It never selects a framebuffer. This isolates PRIME lifetime from
gralloc, Binder and the Android composer. A control pass cannot qualify
the Android display driver.

Use `watch-j72t.py 3-1 --early` on the Pi for read-only observation.
A completion property can remain set after a crash. Confirm launcher
focus, inspect an actual frame, check for restarts and verify touch.
If an operator asks to keep a live debug trial running, `renew-j72t.py`
supports a single guarded renewal with `--once`, a foreground SSH client
with `--host`, or an explicit single-session Pi monitor with `--hold`
and the boot ID from that renewal. Run only one monitor. Each renewal
requires a verified J72t userdebug ADB connection with the return kernel
loaded, USB configured, SELinux enforcing and battery above 30 percent.
The Pi monitor also checks the USB device number and stops on disconnect
or a changed boot. Stopping it leaves the deadline from the last renewal.
No start-on-boot service is installed by the client. The default requires
one CPU and the exact 420 timer argument. For an explicitly selected
two-core session, pass `--dual` to the same client. Both probes require
the exact CPU limit and timer arguments once each, with possible and
online masks matching. The Pi helper in /run must be deployed again
after a Pi reboot. These modes do not arm or select a boot.

Use `audit-j72t-logs.py ONE_BOOT_DIRECTORY NEW_PRIVATE_REPORT` for a
line-by-line index. Keep one boot per input directory. Double-counting
is possible if matching reports use different timestamps or formatting.
Never publish the raw report or a device identifier.

For the two-core portrait VM below, the optional `J72T_VM_BGRA`
environment variable accepts the pinned compositor path with the motion
and KMS allocator options. This replaces one file in a disposable VM
copy. The guest still uses VKMS, its virtual allocator and synthetic
input. The post-exit scan requires retained ActivityManager evidence.

### Two-core portrait VM

Use the J72t development kernel, the fixed Android pair, and the VM Vulkan
donor for this isolated test. Build the display module on the host first.
Keep the original kernel source and the native vendor image unchanged.

    bash build-vkms-test.sh WORKSPACE SAVED_KERNEL NEW_MODULE_DIR --j72t
    set -o pipefail
    bash test-staged-nvme.sh --vm-j72t FAST_TRIAL FIXED_PAIR PCI_MODULE \
        40e0d80b9fcfad1133544820d26e2f2ac60abb7d6cc5d5d8285616934709fa47 \
        NEW_MODULE_DIR/vkms.ko VM_VENDOR 2>&1 | tee NEW_LOG
    python3 -B report-j72t-vm.py NEW_LOG

The profile requires the reviewed portrait VKMS module, 16 KiB ARM64
kernel pages and 320 dpi. It supplies 2 GiB of RAM and two virtual cores.
The display exposes a single 1536 × 2048 mode with a nominal 60 Hz
refresh. The observer checks the active mode separately from module
initialization. An early framebuffer can be active before Android draws.
The long guest keeps running after boot to permit inspection.

The report reads a single log, including while QEMU runs. Exit 2 means
milestones are missing. Exit 1 indicates an observed service failure or
a completed run outside the time target. Exit 0 requires all milestones
before 30 seconds, including Android's Launcher3 display event.
The timer excludes host packaging and includes detection latency.
The timed home profile starts just before launching the observer and
QEMU. The translation profile starts in the observer by default. A framework display event does not verify the contents
of a rendered frame. The default TCG profile uses Neoverse N1, synthetic storage, VKMS
and SwiftShader. The virtual devices cannot validate Apple hardware.

The optional wake-enabled test sets VM_PL061 to the absolute path of
the reviewed gpio-pl061.ko and VM_DISPLAY_DONOR to the retained VM
vendor image or to the directory containing J72tVmdisplay.apk,
J72tVmidle.apk and J72tVmminimum.apk. The loader verifies each digest
and imports only those three resources into the disposable vendor copy.
The intended lock screen, idle and minimum timeouts are 180, 240 and 180
seconds respectively. Check actual sleep events independently. For an
asleep VM use `python3 wake-staged.py PRIVATE_GUEST_DIRECTORY`.
This requires the mapped GPIO wake key, and never targets the tablet.

### ARM64 KVM and interactive home test

For the automated H4 test, extract the private responsive VM archive
and the H4 extension to separate user-only directories. Use an ARM64 KVM
host with the QEMU environment below. From this source directory run

    bash test-h4-kvm.sh RESPONSIVE_VM H4_FILES

The H4 script now verifies the images while restoring blank data in
tmpfs. Both paths must complete successfully before image attachment.
Set `J72T_VM_OVERLAP=0` to repeat the original sequential run.
The Android activity duration comes from the framework's display event.
It is separate from the host's time since launching QEMU. If a boot
fails, the exit scan reports a retained phase 100 DisplayManagerService
record if available. The last retained event alone cannot establish the
cause of a hang.

#### Private CPU Vulkan experiment

The default runs through ANGLE using the original VM software driver.
A separate test uses the Android 16 compiler record, matching AOSP tree
and extracted ARM64 runtime. Use the source directory as BOOT and a
private output path without spaces as BUILD. From the AOSP root, with
qemu-aarch64 on PATH, run

    umask 077
    python3 -B "$BOOT/build-h4-swiftshader.py" "$COMMANDS" "$BUILD" --jit 1
    prebuilts/build-tools/linux-x86/bin/ninja -j10 -f "$BUILD/driver.ninja"
    python3 -B "$BOOT/link-h4-swiftshader.py" "$BUILD" "$RUNTIME"
    bash "$BOOT/test-h4-queues.sh" "$BUILD" "$RUNTIME" "$ORIGINAL" "$BUILD/vulkan.pastel.so"

COMMANDS is the original private Ninja compiler record. RUNTIME must
contain linker64, runtime/lib64/bionic and the corresponding system
and vendor libraries. ORIGINAL is the original BGRA software HAL. The
generator works on private copies with a Clang header overlay. By default only
instances with the Android framework's exact app and engine names
request the two-queue profile. ANGLE retains a single queue. Each
instance owns its own settings. The builder pins the queue source,
the Android BGRA conversion, and the command inventory. The link step
checks the expected shared libraries, four public symbols, architecture
and 16 KiB alignment.

#### Geometry compilation and queue timing

Use separate private build directories for the following variants. Use
`--jit 1 --swizzle` as the control. Append `--geometry` for a trial
that changes only LLVM machine-code optimization for vertex and triangle
setup routines. The pixel program, compiler IR passes, queue ordering
and frame release wait remain unchanged. Append `--timing` to the control
instead for an instrumented driver. Do not reuse a previously generated
HAL for another profile.

Exercise actual graphics pipelines with this additional test from the
AOSP root. The test uses the bundled Linux glslangValidator. Its shaders
render a rectangle from two triangles, including four interpolated color
regions. The test checks each of 16,384 pixels on three submissions,
including the cleared area. Timings start after pipeline creation and
include the draw, transfer and wait for completion. The Android driver
can compile routines on the first draw.

    J72T_BLIT=draw bash "$BOOT/test-h4-queues.sh" "$BUILD" "$RUNTIME" "$ORIGINAL" "$BUILD/vulkan.pastel.so"

After building the geometry variant, prepare the pinned libraries and probe
on the Linux build host. Keep the resulting directory and drivers private.
Use absolute paths for the test. On an unprivileged ARM64 Linux test host
with 16 KiB pages, run the second command outside the VM in an idle session.

    python3 -IB "$BOOT/h4-draw-test.py" prepare "$RUNTIME" "$BUILD/queue-probe" "$GEOMETRY_HAL" "$NEW_DRAW_DIR"
    python3 -IB "$BOOT/h4-draw-test.py" compare "$DRAW_DIR" "$GEOMETRY_HAL" "$SWIZZLE_HAL"

The comparison starts eight fresh processes with the same probe binary.
Android's standalone loader uses the private library path. Each process
must verify all three draws. These host measurements exclude Android
services, the display and physical iPad graphics.

For the full Android comparison on the Pi use the balanced four-guest
test with the same control driver.

    bash repeat-h4-kvm.sh 4 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$NEW_LOG_DIR" --geometry "$GEOMETRY_HAL" "$SWIZZLE_HAL"

#### Small render targets

Use `--jit 1 --swizzle --small` for a separate test build. It includes
the geometry optimization. On a pixel program cache miss with a
single-sampled first color attachment at most 192 by 192 pixels, LLVM
uses its faster compilation mode. The decision uses the mip extent
of the view. The viewport and scissor can be much smaller. The driver
looks up the regular program first. It keeps the small version under a
separate cache key so a later large image can still compile the normal
version. The threshold is experimental.

Run the extent test on the build host after preparing the original
draw probe directory. It rebuilds the probe in the specified build
directory. Keep using the original pinned draw probe on the ARM64 host.
The extent test checks the same 128 by 128 viewport inside each backing
image using one pipeline. It exercises widths and heights on both sides
of 192 pixels and the transition back to a small image.

    J72T_BLIT=extents bash "$BOOT/test-h4-queues.sh" "$BUILD" "$RUNTIME" "$ORIGINAL" "$SMALL_HAL"

On the ARM64 host, use the geometry HAL as the control for both comparisons.

    taskset -c 2,3 python3 -IB "$BOOT/h4-draw-test.py" compare-small "$DRAW_DIR" "$SMALL_HAL" "$GEOMETRY_HAL"
    bash repeat-h4-kvm.sh 4 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$NEW_LOG_DIR" --small "$SMALL_HAL" "$GEOMETRY_HAL"

The app report gives the per-guest intervals from the boot property
to the first Home frame and from Launcher3's display log to that
frame. It summarizes those intervals separately from the activity
duration reported by Android. The latter can overlap the host
observations. The target still requires a visible Home frame.

#### Driver diagnostics

For a diagnostic run, use the bound H4 app profile with
`J72T_VM_PACING=trace`, `J72T_VM_FILES_TEST=1` and
`J72T_VM_DUAL_DRIVER` set to the absolute timing HAL path. The driver
reports calls lasting at least 8 ms using boot and thread CPU clocks.
The observer retains matching launcher records and measures the union
of overlapping optimization and compilation spans during the longest
observed image release. Calls on different threads can overlap. The
reported wall times include scheduling delays. Missing records, short
calls and log rotation limit coverage. Diagnostic runs are excluded
from timing comparisons.

On the KVM host, set `J72T_VM_DUAL_DRIVER` to the absolute path of that
private library to exercise it on a disposable copy. The stager checks
the original driver and the replacement digest. The staged VM allows
four reviewed JIT level 1 builds with the binary semaphore fix.
These include per-instance, optimized color conversion, optimized
conversion with normal-priority compositor workers and all-client
variants.
Use `--all-queues` on both the generator and the queue test to exercise
two queues for every client. The earlier JIT level 2 direct Vulkan
trial produced a striped drawer. Its driver is no longer accepted.
Keep direct Vulkan off for normal runs. The checker saves the last
sample when the expected screen is missing and flags the periodic
horizontal stripes observed on this guest. Never export these guest
libraries or relaxed JIT rules as a physical GPU driver.

The extension holds three VM inputs. Use the H4 VKMS module as
`vkms.ko`, the BGRA SurfaceFlinger as `j72t-bgra-engine` and the local
ADBE allocator as `j72t-adbe-local.so`. The launcher checks their hashes,
the responsive archive manifest and all inputs. It mirrors the physical
trial's system graphics properties and uses the VM-only two fps animation.
The stopwatch starts just before launching QEMU. Host preparation is
excluded. Each run restores blank data and starts the kernel.

The automatic run saves a log, touch timings and three PNGs inside a
new private result directory. It swipes up from the launcher, checks
the app icon grid and taps Home. The host closes only the disposable
QEMU guest through its local control socket and scans retained crash
records. A nonzero exit can mean the time target was missed even when
both touch checks passed. Read the report for details.

Set `J72T_VM_NAV_TEST=1` for five consecutive drawer round trips.
The first two returns use Home, followed by Back, Home and Back.
Each gesture requires a fresh matching screen sample. Use the private
touch/input.json for the raw timings. First change measures the main
content area, excluding the navigation bar. The first change can be
unrelated motion. Compare major change and final frame evidence too.

The optional `J72T_VM_NO_ANIM=1` experiment requests zero animator
duration from Android Settings at boot completion in the disposable H4
guest. The report requires a separate confirmation marker after reading
the setting back. A missing or failed confirmation invalidates the
comparison. Neither option changes the tablet.

Set `J72T_VM_PRELOAD_GL=1` to request early GL context creation in
the disposable H4 GL guest. The stager checks the property file before
and after the change and rejects direct Vulkan with this option.
The property alone cannot confirm when a context was created.

Set `J72T_VM_SETTINGS_TEST=1` to reopen the drawer, tap Settings and
return Home twice. This uses the pinned portrait launcher layout. The tap
report includes `match_ms` for the first sampled Settings list within
nine seconds, or null when the sample was missed. The timer measures
the host interval from injected touch down. A separate full-color
region check verifies the list, followed by another Home frame check.
The list excludes the lower tutorial area. A pass does not establish
that a tutorial was dismissed or that every control responds.

For a Pi with CPUs 0 through 3 available, `J72T_VM_SPLIT_CPUS=1`
pins the observer to host CPU 0 and restricts QEMU to host CPUs 1–3.
This is an optional H4 KVM experiment. Android still gets two vCPUs.
The affinity applies only to the test processes.

To profile the H4 guest, set `J72T_VM_CPU_TRACE=1`. Android's shell
runs seven thread samples starting at the boot property, at two-second
intervals. Only this diagnostic command receives the readproc group
normally used by Android's shell. No kernel or SELinux rules change.
The observer reads retained log records once after the Home frame
and prints selected compositor, launcher, Settings, SystemUI and
reclaim threads. Old records can disappear before collection. Never
sum rows across samples or infer that missing threads were idle.
The reporter returns status 2 for this diagnostic profile even
when Home appears before 30 seconds.

For the compositor scheduling trial, build with
`--jit 1 --swizzle --fair-workers`. The driver only requests nice 0
for negatively niced Marl workers inside surfaceflinger. It names a
worker J72tSFWorker when the readback is zero. The main compositor
thread and other processes retain their own priorities. Use the
matching private driver via `J72T_VM_DUAL_DRIVER`. For a separate
layer reuse trial use `J72T_VM_CACHE_LAYERS=1` together with
`J72T_VM_PRELOAD_GL=1`. Both experiments are optional.

For the temporary Settings home window, build the code-free overlay
on the development host with either pinned Settings APK and an
unused output directory.

    bash "$BOOT/build-vm-fallback.sh" "$AOSP" "$SETTINGS_APK" "$PRIVATE/fallback"

Copy J72tVmfallback.apk to the private test directory. Set
`J72T_VM_FALLBACK_APK` to the absolute path on the Pi alongside
`J72T_VM_SETTINGS_TEST=1`. Only the separate guarded Settings
profile requires `J72T_VM_SETTINGS_ART`. The overlay
contains a single style for Settings FallbackHome. It uses a dark
opaque background without requesting wallpaper while the temporary
window exists. The regular launcher theme, boot animation and Android
unlock decision remain unchanged. The VM checks the digest, vendor
file label and Android overlay manager status for user 0. A missing
or negative status prevents a pass. Home timing still requires the
real QuickstepLauncher display record and corresponding AR24 frame.

For automated H4 runs, set `J72T_VM_RETAIN_SYSTEM=1` to resize the
guest system log to 4 MiB when SurfaceFlinger starts. The guest
checks the size through logcat. A missing readback makes the run
incomplete and a negative readback fails it. This only changes the
volatile test guest. The final scan still needs a retained system UID
ActivityManager entry and checks for crash and display failures.
It cannot prove that every earlier log entry survived compression.

To reproduce the portrait trial from a fresh shell with KVM access
and QEMU configured, use absolute paths. DRIVER points to the
per-instance queue build with semaphore relay and JIT level 1.
ART_DIR contains the matching Settings artifacts. OVERLAY points
to the signed APK above. Use the original extracted archive and
the matching H4 directory.

    J72T_VM_OVERLAP=1 J72T_VM_DIRECT_VK=0 J72T_VM_DUAL_DRIVER="$DRIVER" \
    J72T_VM_SETTINGS_TEST=1 J72T_VM_PRELOAD_GL=1 J72T_VM_SPLIT_CPUS=1 \
    J72T_VM_SETTINGS_ART="$ART_DIR" J72T_VM_FALLBACK_APK="$OVERLAY" \
    J72T_VM_RETAIN_SYSTEM=1 bash "$BOOT/test-h4-kvm.sh" "$RESPONSIVE_VM" "$H4_FILES"

Measure from guest start through the verified launcher frame.
Host preparation and the later tap and exit checks are timed separately.

For comparison with the physical trial's CPU limit, add
`J72T_VM_SINGLE_CPU=1` to that command. This mode gives QEMU one
virtual processor, preserves nr_cpus=1 and the original preinit
CPU guard, and requires a one-processor activation record. It keeps
the same full resolution, RAM, virtual button and touch drivers.
A contradictory kernel count fails the report. The 170-second host
deadline allows time for input tests after a slow boot. The pass
threshold remains strictly below 30 seconds through the Home frame.
This comparison changes CPU count only. Virtual display, storage,
interrupts and timing still differ from the physical iPad.

The guarded Settings APK differs from the original, so the default
VM preparation removes its stale odex and vdex. To rebuild both for
that exact APK, use the paired Android 16 host compiler, extracted
system tree and the audit directory containing one
`*/javalib/<name>.jar` match per APEX boot jar. Extract the original
speed odex from the fixed system image into a new private directory.
Run on Linux with absolute paths and a new output directory.

    debugfs -R "dump /system_ext/priv-app/Settings/oat/arm64/Settings.odex $PRIVATE/ref.odex" "$PAIR/system.img"
    python3 -B "$BOOT/build-vm-settings-art.py" \
        "$AOSP/prebuilts/module_sdk/art/current/host-exports/x86_64/bin/dex2oat64" \
        "$SYSTEM_TREE" "$AUDIT/payloads" "$PRIVATE/ref.odex" \
        "$OVERLAYS/Settings.apk" "$PRIVATE/settings-art"

The compiler uses CMC, the original class loader context and the
two matching boot images. The builder rejects an imageless fallback
and checks both output digests. Copy only the pair to a private
directory on the Pi and set `J72T_VM_SETTINGS_ART` to its absolute
path for the H4 test. The stager checks the original files, reads
back both replacements, checks filesystem labels and verifies the
resulting image before installing the boot animation. This changes
only the disposable guest. When the compiled pair and Settings test
are both selected, a guest shell queries the Settings compiler status
25 seconds after the boot property. The report requires a separate
kernel marker for ARM64 primary ABI with speed and prebuilt status.
This verifies package compilation status. Individual executed methods
are outside the scope of the check.

The H4 input timing files record three separate host intervals from
the start of the injected gesture. `first_commit_ms` is the first new
coherent VKMS sample seen by the observer. It may be unrelated to the
gesture. `nav_ms` measures the first change of at least 32 sampled
green values by at least five levels in the bottom 28 preview rows.
`first_ms` keeps the original main content measurement. The areas
are sampled from the same committed frame. Only the full screen checks
establish that the action reached the requested destination.

Set `J72T_VM_SWIPE_TEST=1` to add three app drawer open and close
cycles with vertical swipes. This leaves the regular Home tap in place.
The report requires a new matching frame after each action. The
optional `--jit 1 --short-spin` builder variant limits Marl's
idle worker polling loop to a nominal 50 microseconds per invocation.
That old experimental driver is excluded from the current VM allowlist.

For the H4 regression test use the same full-resolution interactive
inputs below, with the new module built using `--j72t-h4` in place of
`--j72t-preview`. The `--j72t-xrgb` module models the older, failing
XR24-only restriction. Set the existing home profile options plus

    export J72T_VM_MOTION=1 J72T_VM_SETTINGS=1 J72T_VM_DIAG=1
    export J72T_VM_ADBE=/absolute/path/to/LOCAL_GRAPHICS/libminigbm_gralloc.so
    export J72T_VM_BGRA=/absolute/path/to/BGRA_SURFACEFLINGER

The observer checks for a matching dock and navigation controls in a
coherent AR24 sample after the activity event. This heuristic is specific
to the default portrait VM image. A theme or layout change requires fresh
review. The report includes the visual check in the 30 s budget. The
exit scan rejects repeated client layer import failures. Keep the test
under observation until the native scan finishes, then exit through QMP.

Optionally set `J72T_VM_DOTS=4` or `J72T_VM_DOTS=2` for a low-cost
startup animation in this guest. The helper accepts only the known
disposable system image after the Settings and BGRA changes. It checks
the resulting ZIP, mode and SELinux context. This leaves the original
iPad trial unchanged.

The private KVM archive contains the inputs for this configuration.
Keep it off the tablet. Extract to a private Linux directory, load the
QEMU environment and run `bash start.sh /path/to/ipad5-android16/boot`
from that directory. The launcher verifies all 20 inputs against the
archive inventory. Compare the archive digest with TEST-RESULTS.md first.
The SSH session and guest remain open while the UI is available.
The default guest timeout is 2400 seconds. The log can be scored while
it runs. Each boot uses a new blank data image. Keep guest RAM, logs
and captures private.

The tested host is an ARM64 Raspberry Pi 5 using QEMU 7.2.22 with KVM,
GICv2 and the host CPU. It needs access to /dev/kvm, Python 3.11 or newer,
the device tree compiler tools, e2fsprogs, util-linux, cpio, gzip and
several GiB of free tmpfs. Include /usr/sbin on PATH. The guest has
no external network. A VM cannot verify the Apple storage controller,
a physical panel, charging or any part of the Orchard kernel transfer.

To rebuild the two VM-specific modules from the pinned sources use

    bash build-vkms-test.sh WORKSPACE SAVED_KERNEL DISPLAY_DIR --j72t-preview
    bash build-vm-touch.sh CANDIDATE SAVED_KERNEL AOSP TOUCH_DIR

Use the same VM invocation as the two-core profile with the preview
module, plus these environment variables set in the extracted directory.

    export J72T_VM_ACCEL=kvm J72T_VM_KMS_ALLOCATOR=1 J72T_VM_HOME=1
    export VM_DISPLAY_DONOR="$PWD/overlays" VM_PL061="$PWD/gpio-pl061.ko"
    export J72T_VM_RESTORE="$PWD/verify-images" J72T_VM_INPUT=1
    export J72T_VM_TOUCH="$PWD/j72t-vm-touch.ko"

The home profile includes the three timeout resources, a home default
for a new credential-free guest and the task snapshot suppression overlay.
The virtual vendor omits both Bluetooth feature declarations because the
guest has no Bluetooth controller. The native pair retains its declarations.
The renderers use the VM allocator and software Vulkan. The data template
grows from 384 to 768 MiB with project quotas, sparse storage and full
digest verification on restore. Its temporary filesystem limit is 832 MiB.
The observer checks init property notifications and structured Android
window events, then looks for native fatal signals retained in logd.
Missing or overwritten events limit this scan. Use a visual check as well.

Substitute the logged private guest directory for GUEST below. The preview
samples the VKMS primary plane at quarter scale into a dedicated 1 MiB
window. It excludes overlay planes. Tap coordinates refer to this 384 by
512 preview. The input bridge requires QEMU virt, a virtual DT flag and
a matching QEMU USB tablet. It translates single contact only. The keyboard
shortcut opens Settings. Inspect a fresh frame after each action.

    python3 -B read-vkms-preview.py GUEST home.png
    python3 -B test-vm-input.py GUEST --settings
    python3 -B read-vkms-preview.py GUEST settings.png
    python3 -B test-vm-input.py GUEST --tap 302 498

The separate --vm-six experiment is for host throughput comparison only.
To test parallel verification there, build the helper on ARM64 with
`bash build-vm-chunks.sh NEW_BINARY` and set VM_CHUNK_CHECK to the
absolute path of the reviewed binary on the VM host. The host verifies
the pinned images and rechecks the complete digests while generating
32 MiB range hashes. Six guest workers verify all ranges before mounting.
This option is rejected in the two-core tablet profile and recovery runs.

### Opaque PowerVR recovery files

Use `bind-pvr-recovery.py --opaque-scanout` with the base recovery trial,
system image, XRGB vendor and a new private output directory. Run
`prepare-ans-pair.py` with the receiver build, that output and a fresh
destination. Keep the separate stage name and both embedded digests.
The classic vendor and XRGB ramdisks are incompatible. Use
`test-ans-binding.py BASE_TRIAL OLD_BUNDLE XRGB_BUNDLE OLD_PAIR XRGB_PAIR`
to test both directions. The physical RAM rehearsal accepts
`--opaque-scanout` with either `--receiver` or `--sender`. It unloads
the image without executing it. The VM software vendor is never a
substitute for the physical PowerVR image.

On the matching J72t, `stage-orchard-pvr.sh --opaque-scanout` creates
a separate image directory with verified copies. It refuses an existing
destination. The read-only inventory command is
`bash check-orchard-pair.sh --opaque-scanout`. Use the trusted Orchard
reader and trial inputs with `python3 -B orchard-panel-entry.py
--opaque-scanout --check` for the boot menu preflight. The check leaves
the boot volume unchanged. See ART.md for the app process smoke test.
The matching isolated allocator test accepts `J72T_TEST_VENDOR=staged-xrgb`
with `--linear-vendor` and the pinned probe. For the independent handoff
assessment use `python3 -B check-ans-boards.py --live-switch` with
read access to the live kernel state. An image load alone cannot establish
an executable transition.

### Orchard proxy and experimental Android receiver

On the ARM64 Pi, `bash build-orchard-proxy.sh M1N1_CHECKOUT NEW_OUTPUT`
builds a standalone proxy from OrchardLinux/m1n1 revision b36a3d69.
Use native GCC, binutils, Rust with aarch64-unknown-none-softfloat and
the locked Cargo dependencies in the local cache. The build uses the
local source revision, which differs from the launcher's cached recipe.
It does not append a kernel or autoboot directive. The output stays on
the host. A running Omarchy USB gadget cannot become the bootloader
by copying this binary. The Pi observer recognizes the m1n1 USB product
string and IDs but cannot establish board identity from them.

Use `python3 -B prepare-ans-pair.py FULL_KERNEL_BUILD PVR_BUNDLE NEW_OUTPUT`
to assemble the offline receiver. The builder checks the pinned kernel
manifest, vendor module imports and initial recovery files. It creates
a J72t DTB enabling both storage handoff properties, replaces both
storage modules in the ramdisk and adjusts its CPU guard and timer
arguments for the experimental dual-core kernel. The static DTB still
needs bootloader memory fixups. No installed entries are changed.

Pass that output as the optional fifth argument to test-ans-kernel-vm.sh.
In addition to the ordinary switch and refusal tests, it loads the
actual receiver via kexec_file_load. QEMU retains its own virtual DTB
and must reject the Apple handoff before shutting devices down.
After ENODEV the guest now checks the loaded state, unloads the
receiver, checks for an empty slot and loads an ordinary test kernel.
The observer requires its second-kernel marker. This cannot exercise
Apple storage shutdown or prove recovery on the tablet. Keep
this pair offline. The outgoing kernel needs the same handoff support,
an independent RAM root and clean release of storage and active drivers.

### Orchard outgoing kernel

Use a separate private input directory containing the uncompressed
/proc/config.gz from the matching live J72t release and its modules.order
and initrd from /usr/lib/modules/7.3.0-rc1-orchard-apple-16k. Name the
uncompressed config .config. Checksums bind these inputs to this device
build. Use the same pinned candidate and AOSP Clang bin as below.

```bash
bash build-ans-dart.sh "$candidate" "$input" "$aosp" "$sender" --orchard
python3 -B check-orchard-sender.py "$sender"
bash package-orchard-sender.sh "$sender" "$input/initrd" "$clang" "$work/normal"
bash build-ans-ram.sh "$sender" "$pair" "$busybox" "$clang" "$work/ram"
python3 -B test-ans-ram.py "$work/ram"
bash test-ans-kernel-vm.sh "$sender" "$helper" "$busybox" "$clang" "$pair"
```

The Orchard profile leaves the original reboot code in place. It has its
own release and rebuilds all 209 modules because the installed configuration
has no module version CRCs. The normal bundle uses the stock board tree
and original Orchard init with matching storage modules. The RAM diagnostic
uses the experimental DTB with both opt-ins and an embedded Android receiver
with its own kernel and drivers. The diagnostic checks and releases the
receiver without executing it. Keep both bundles on the host. Neither
changes a running kernel. The physical load-only test accepts --sender
and a verified RAM directory for this exact build.

For the chained dual failure test set ORCHARD_VM_SENDER to the Orchard
output, leaving ANS_VM_BUILD pointing to the Android receiver. The guest
starts with the Orchard kernel, releases synthetic storage, then uses
ordinary kexec for the Android VM. No Apple DMA transition is simulated.

### Releasing the old filesystems

The RAM diagnostic has an optional --after-pivot path for a final PID 1
already running from RAM on the Orchard sender. The caller must have
moved proc, dev and sys, stopped services, released excluded drivers,
and remounted the old filesystems read-only. The helper checks mount
device numbers and refuses aliases, nested mounts or a busy filesystem.
It unmounts the old boot volume before the old root. It never forces or
lazily detaches a filesystem. This path does not initiate a pivot, change
a desktop session, install a shutdown hook or execute the receiver.

The guest mounts writable ext4 and FAT on two disposable zram devices.
It pivots into tmpfs, keeps one open reference on each device, verifies
both individual refusals and closes the references in sequence. The same
release helper must succeed before both zram resets and guest kexec.
This exercises release logic only. It cannot certify a physical transfer.

### RAM-only sender rehearsal

Use the same full kernel, verified receiver directory, ARM64 BusyBox
and Clang bin directory as the transfer tests. Build in private storage.

```bash
bash build-ans-ram.sh "$build" "$pair" "$busybox" "$clang" "$work/ram"
python3 -B test-ans-ram.py "$work/ram"
```

PID 1 runs from the initramfs and checks the board, storage properties,
the runtime HMB size, RAM overlap, no-map and phandle binding,
module exclusions and empty kexec slot. It verifies the embedded files,
loads both NVMe modules and loads the receiver. PID 1 reads
`/sys/kernel/kexec/j72t_ans_status` using the shell builtin. A subprocess
cannot perform this read. The kernel holds the kexec lock and calls the
same preflight used at execution. The snapshot cannot prevent later disk
opens or prove that shutdown will succeed. The sender retries ENODEV for
up to 30 sleeps of 100 ms while namespaces appear. A zero result also
requires the independent namespace, PCI identity and DMA checks. The
sender unloads the receiver and checks the empty slot again. Every path ends in a
diagnostic hold. Serial status uses the same CDC ACM functions as the
Android preinit and repeats the hold reason for a late Pi connection.
There is no storage mount, USB command service or kernel execution step. Keep this artifact off physical boot menus.

QEMU uses temporary RAM and a virtual device tree with synthetic identity
and property nodes. A fresh tag per run distinguishes runtime output
from unexecuted script text. No physical DMA, NVMe or HMB validation
occurs in this rehearsal. The test modifies only temporary copies for
negative cases. The guest tests include a mismatched HMB reference
and a reservation overlapping guest RAM. With a valid synthetic tree
the absent Apple endpoint must produce ENODEV and the slot must clear.
Run `python3 -B test-ans-ram-storage.py ./busybox` on the ARM64 Pi for
the independent topology fixtures.

On the Pi run `python3 -B test-ans-serial.py ./busybox` with the pinned
ARM64 BusyBox and `python3 -B test-watch-j72t.py`. The first test uses
a pseudo-terminal to feed the sender's fragmented messages into the Pi
reader. For a future trial use `python3 -B watch-j72t.py 3-1 --early --seconds 600`
after confirming the paired USB path. The message `ram-hold-sampled` means the snapshot passed and the slot
was cleared. `ram-hold-absent` means the Apple storage check returned
ENODEV and the slot was cleared. Neither message indicates Android ran.

### Offscreen Android graphics checks

Use the same flag for build-vulkan-init.sh and test-orchard-allocator.sh
with J72T_TEST_VENDOR=staged-pvr on the tablet. The --renderengine
probe models unprotected device creation and reports AHB availability
separately. Its success does not imply SurfaceFlinger can import buffers.
Use --linear-image and --linear-bgra for PowerVR-backed RGBA and BGRA.
Compare --linear-scanout and --linear-padded for display allocations
with identical logical BGRA extents. None presents a frame to the panel.

### PowerVR opaque display buffers

Use --linear-fb with the staged PowerVR vendor to register a private
PowerVR-backed BGRA frame as opaque XRGB8888. The --linear-xrgb probe
uses the experimental allocator compiled into the probe instead. Both
use ADDFB2 and RMFB without touching a plane or changing the display.
The opaque path applies only to rendering with XRGB scanout. Alpha
layers retain their existing format and allocation behavior.

For a separate host-only vendor image build, append --opaque-scanout to
the three normal build-pvr-vendor.sh arguments. Use --linear-vendor
for both build-vulkan-init.sh and test-orchard-allocator.sh and point
J72T_TEST_VENDOR to a temporary copy of the new vendor.img in tmpfs.
The test requires the staged 5a8935f7 and 98d32674 baseline. It checks
the alternate vendor and library hashes before running the Android probe.
It cannot establish Android hardware-buffer support or plane presentation.

### Experimental NVMe handoff component

The offline DART test targets the e136b3f Orchard source. It follows
the storage interface described in [Orchard's archived storage work](https://github.com/OrchardLinux/orchard/pull/105).
The archived board changes target J71t. Keep them out of the J72t
device tree. The test builds ARM64 kexec, DART, PCIe and NVMe objects and two
unmodified board descriptions. It never starts a storage transition.

Run the isolated kernel build from this directory. It runs the six
host fixtures with the undefined-behavior sanitizer before compilation.
Use the saved J72t configuration and an empty output path that does not
exist yet. The build requires private Linux user and mount namespaces.

```bash
work=$(mktemp -d)
bash build-ans-dart.sh "$candidate" "$saved_build" "$aosp" "$work/build"
```

For a complete private kernel and module build, use the saved dual recovery
build directory containing its pinned reboot.c and .config. Use the same
ARM64 BusyBox and Orchard helper as test-return-vm.sh. The host needs
QEMU for ARM64, kmod, e2fsprogs, cpio and device-tree tools.

```bash
work=$(mktemp -d)
build="$work/build"
bash build-ans-dart.sh "$candidate" "$dual_recovery_build" "$aosp" "$build" --full
python3 -B check-ans-kernel.py "$build"
bash test-ans-kernel-vm.sh "$build" "$helper" "$busybox" "$aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin"
```

The full build writes ans-kernel.sha256 to the private output. Verification
checks the kernel page size, symbols, compression, release, module list,
import CRCs and file digests. The release string alone cannot distinguish
these modules from earlier development builds. Keep each set together.
The RAM test uses disposable guest zram devices for ext4 and FAT. Its
reset operations apply only to those synthetic disks. Never use this
test initrd on physical hardware. For staged dual recovery VM tests,
set ANS_VM_BUILD to this output and supply its Image.gz and pinned
digest. The extra guest archive replaces both NVMe modules. An optional
sixth input to the dual timed test supplies the verified software
graphics donor. It modifies only the VM copy of vendor.img.

For a chained VM trial, set `ANS_VM_BUILD` as above and export
`VM_SWITCH_CLANG` pointing to the Clang bin directory and
`VM_SWITCH_INPUTS` pointing to a directory containing the pinned
`bin/busybox` and `orchard/return` executables. Run the dual failure
or dual timed profile of test-staged-nvme.sh. The first VM kernel
loads the staged Android guest, switches to writable zram root and boot
filesystems, then pivots back to RAM and releases both before kexec.
The observer requires the second kernel's device-tree kexec marker
before counting the switch. The guest uses ordinary kexec without
Apple storage handoff and only the Android guest attaches virtual
PCI storage. These generated sender files are for QEMU only.

The first pass requires a kernel transition in progress, a DMA domain,
contiguous stream maps, compatible hardware, valid stream masks and the
board opt-in on every participating DART. The second pass disables DMA.
The experimental controller function invokes the host preflight, reuses
the existing freeze, queue sync, controller shutdown and readback code,
then retires translations and drains the FIFO again before disabling DMA.
The final host check verifies the still-active port and FIFO. The normal
sleep path retains its own callback. The private NVMe PCI shutdown
callback reports the result to the transfer code.
The separate host isolation routine requires a successful controller
report and an empty mapping bitmap. It disables routing on port zero,
keeps the reference clock enabled, asserts reset, stops link training
and checks the resulting state. Failed transitions block further attempts.
The private H9P shutdown callback cancels deferred port work, isolates
storage, shuts down secondary ports and rechecks storage power.

The private ARM64 file loader records a canonical trial request at the
start of the command line on the loaded image. Before shutting devices
down, kernel_kexec checks both DT opt-ins and requires seven live disks
on a single matching Apple endpoint with no openers. It checks host
availability, NVMMU readiness and shared power before shutdown. Power
is checked again at the host callback. It requires PID 1 on tmpfs or ramfs and
rejects loaded powervr, apple_vxd and apple_aop modules. Their shutdown
callbacks cannot certify completion to this gate. These checks are
snapshots and cannot exclude later opens or new module loads.
The transfer needs an independent RAM environment with all NVMe users
stopped and filesystems cleanly unmounted. The ordinary live root is
ineligible. After device shutdown, missing, failed, repeated or reversed
controller and host reports halt the trial before machine_kexec. This
late halt would require manual recovery. There is no automatic fallback.

The private H9P build wires the receiver into initial probe. The built-in
driver recognizes a single j72t.ans=receive-v1 request. It requires the
kernel loader's linux,booted-from-kexec flag, the J72t host and DART
opt-ins and a single claim per boot. These identify intent only. The
driver requests the reset GPIO unchanged, verifies asserted output and
common readiness and skips the normal common initialization. It checks
port zero, reset, routing, link training and SART before calling the
existing link startup once. It waits for link settling and requires
NVMMU setup, readiness and SART readback. This replaces both cold storage
setup and the later optional NVMMU call. Secondary ports follow successful
storage setup. Without a request the normal probe runs. Do not deploy this
experimental kernel. Pin control, clock retention and secondary port behavior across
the transition remain unverified on hardware.

The comparison requires dtc, fdtget, fdtput and private scratch space
under /dev/shm. It checks the J72t hash against the installed DTB and
compares both sorted trees, permitting just four known property changes.
It tests the two archived storage opt-ins in a temporary copy only.

Run `python3 -B check-ans-boards.py --live` on the J72t for a read-only
check. It compares direct properties of the PCIe host and storage DART
against a digest verified on both compiled boards, skipping the synthetic
name and checking the two flags separately. It checks the NVMe host
memory buffer link, size and separation from reported RAM. Missing flags
return a nonzero status. A pass cannot establish driver support, release
mounted filesystems or validate controller state during a transition.

Use `python3 -B check-ans-boards.py --live-switch` on the iPad to include
outgoing kernel symbols, namespace IDs 1 through 7, Apple PCI identity,
DMA group isolation, loaded driver exclusions, PID 1's root filesystem,
direct NVMe mounts and the kernel loading restriction. This read-only
snapshot reports multiple blockers even when both device-tree flags are
missing. It cannot see every open device or predict recovery. It never
loads or executes a kernel. Run `python3 -B test-ans-switch.py` offline
to check simulated RAM and NVMe roots.

### Fast restore and USB recovery experiment

The following creates private offline test artifacts. Keep the installed
Omarchy default. The Linux root filesystem on this tablet uses the active
NVMe controller, which Orchard's RAM restart helper cannot hand over.
Loading a kernel into memory alone does not establish a safe transition.

1. On the same ARM64 build host as the original verifier, run
   `bash build-verify-images.sh --volatile /private/verify-images`.
   This retains system and vendor verification and adds separate checks
   for the reconstructed data and metadata images. Both must pass before
   either writable loop device is attached.
2. Run `python3 build-fast-restore.py HANDOFF_TRIAL VERIFIER NEW_TRIAL`
   on the private build host. It accepts only the reviewed handoff
   manifest. Compare the two manifests. Only initrd should change.
3. To repeat the benchmark, use a private directory and extract just
   `bin/busybox`, `bin/verify-images`, `restore-volatile` and `templates/*`
   from that verified fast initrd. Include the original restore-volatile
   under the name `baseline`. Run `bash test-orchard-restore.sh` in that
   directory on J72t under Omarchy. It uses a private mount namespace,
   temporary RAM files and read-only views of the existing pair. Parallel
   mode is a benchmark only. The new preinit still verifies the source
   images before preparing temporary storage.
4. For the recovery variant copy NEW_TRIAL into another private directory
   without initrd or SHA256SUMS. Run
   `python3 prepare-usb-recovery.py NEW_TRIAL/initrd RECOVERY_TRIAL/initrd`.
   Regenerate SHA256SUMS in that directory and check the independent
   initrd digest in the test results. Run
   `python3 test-storage-trace.py RECOVERY_TRIAL/initrd` with qemu-aarch64.
   Use the existing Pi observer. The diagnostic ACM port is output-only.
   It can repeat a failed checkpoint and announce return-orchard or
   recovery-unavailable. A return announcement is a request. Check that
   the Orchard kernel and Linux userspace actually respond.

For an isolated failure test use
`bash test-staged-nvme.sh --vm-failure RECOVERY_TRIAL PAIR PCI INITRD_SHA VKMS`.
The guest overlay deliberately fails at attach-data. The observer requires
the recovery markers and both Orchard kernel and init. No failure injection
belongs in an installed trial.

For the separate two-core experiment run
`bash build-dual-timer.sh CANDIDATE SAVED_BUILD AOSP NEW_BUILD`. This
checks the development revision, saved configuration and kernel exports.
Record the verified Image.gz digest. Replace `--vm-failure` with
`--vm-dual-failure IMAGE_GZ IMAGE_SHA` in the previous command. Use
`--vm-dual-timed IMAGE_GZ IMAGE_SHA` to exercise the five-minute timer
without injecting a storage failure. Both modes retain the real vendor
image and substitute the two-core kernel and CPU guard in QEMU only.
The experimental timer needs j72t_return=300-dual and two online CPUs.
The one-core installed profiles still use j72t_return=300. A virtual
CPU return cannot verify the physical Apple secondary-core parking
sequence, USB enumeration or an NVMe transition.

Only the original single-core kernel is accepted by the physical
`orchard-panel-entry.py --usb-recovery` profile. Use `--check` before
installation and `--verify` for readback with the existing private reader.
The optional `--add` operation creates dev-j72t-android-8e0edbdb alongside
the four earlier entries. It does not select a boot target. To retire
this profile, remove its matching entry first, then only that profile's
three payloads and directory. Keep the original Omarchy entry and default.
The trial timer requests a return even if Android finishes starting.
The USB failure handler runs only while the preinit shell controls PID 1.
After exec of Android init the timer depends on a functioning kernel and
loaded recovery image. Neither mechanism can recover every hardware hang.

### Diagnosing the transition to Android init

The `--handoff` build option includes the storage trace and requires the
same pinned `--verifier`. The optional boot entry is
`dev-j72t-android-75d69a92`. Use the handoff profile of
`orchard-panel-entry.py` with the three prior trials present. As with
the other trials, `--check` and `--verify` are read-only and `--add` is
the separate installation action. The default remains Omarchy.

The Pi can lose its USB connection normally at first-stage-init. Watch
the tablet console after this point. A cleanup error reports usb-cleanup,
proc-unmount, sys-unmount or dev-unmount. The failure trap attempts to
restore the mounts it removed, reports the failure on serial if possible,
and pauses five seconds before requesting the existing Orchard recovery.
USB reconnection is best effort, especially during a failed gadget teardown.
Successful cleanup prints a console message and pauses two seconds before
executing /init. Confirmation of Android itself still requires a later event.

For the timed comparison use
`bash test-staged-nvme.sh --vm-timed-entry TRIAL PAIR PCI_MODULE INITRD_SHA VKMS_MODULE`.
This uses a synthetic root PARTUUID and the physical trial's read-only
options, one CPU, recovery timer and unmodified vendor image. VKMS has
no PowerVR GPU. A successful test here means Android init ran and the
guest later reached Orchard init. It does not establish a working UI.

### Physical graphics probes

Use `--loader` on both scripts below in place of the offscreen option
to exercise Android libvulkan with a missing selector and then the
packaged selector. The isolated probe supplies one Bionic property and
explicit library paths. Use `--shared` to test importing a private ADBE
minigbm allocation into Vulkan. The test fills the visible bytes with
0x5a, copies the rendered image, waits for the fence, releases the import
and checks both DMA-BUF and minigbm CPU views. A mismatch fails the test.
Two more options use PowerVR memory. With `--export`, Vulkan creates
the buffer and ADBE imports it after rendering. With `--pvr-bo`, a
separate PowerVR render file creates a CPU-accessible object before
rendering. ADBE imports it and supplies a PRIME descriptor for Vulkan.
Both modes map the re-exported descriptor instead of using the ADBE
dumb mapping on an imported handle.

All three sharing tests compare a direct image copy and a GPU copy
through the shared buffer in the same submission. Both CPU mappings
must agree with the GPU and the expected RGBA grid. These are transfer
buffers. No test changes scanout, starts Android services or exercises
the hardware composer.

The two full-size modes render a 1536 by 2048 checkerboard offscreen.
Use `--panel-size` to allocate directly on PowerVR, or `--allocator-size`
to compile the patched Android minigbm ADBE backend and select it for
one private driver instance. The second mode exercises drv_bo_create
and drv_bo_map through the existing vendor library. Both use the
layer-patched Android checkout before applying the PowerVR change.

For a separate experimental UI or desktop checkout, set
`J72T_PVR_ALLOCATOR=1` when running the vendor build script with
`--ui` or `--desktop`. The default remains off. The staging script
rejects an experimental backend left in a stock build. Keep these
outputs separate. The new allocation path targets unprotected RGBA
and RGBX render layers without scanout. It requires access to the
PowerVR render node and does not change the native panel formats.
Run the layer test on the AOSP checkout to check both ARM ABIs.

### Private PowerVR vendor image

From this directory on Linux, use the pinned AOSP checkout with the
J72t port and the fixed system and vendor pair. The output directory
must be new. Keep it private because it contains extracted device files.

```bash
bash build-pvr-vendor.sh "$aosp" "$pair" "$new_output"
bash build-vulkan-init.sh --packaged-size "$aosp" "$pair" "$new_output/grid"
```

This path generates the version 6 graphics AIDL headers, compiles
the ARM64 allocator and links against the libraries from the images.
It replaces one file in a copy of the fixed ext4 vendor image. The
library export list, dependencies, alignment, mode, owner, SELinux
label, file contents and image checksums must pass. It requires
e2fsprogs, Git, Python 3 and standard Linux build utilities.

On the J72t under Omarchy, use the existing verified fixed pair and a
temporary copy of the candidate vendor image on tmpfs. Allow space for
an additional 96 MiB private copy. Supply the grid, gralloc-roundtrip
and gralloc-ipc binaries built above.

```bash
export J72T_TEST_VENDOR="$temporary_vendor"
bash test-orchard-allocator.sh --packaged-size "$grid"
bash test-orchard-allocator.sh --gralloc-roundtrip "$roundtrip"
bash test-orchard-allocator.sh --gralloc-ipc "$ipc"
```

The first mode uses the packaged allocator without substituting a
backend in the process. The second uses the C++ allocation interface
to release and reimport cloned app and compositor handles. The third
passes handles between two processes over a private Binder RPC socket
and checks every pixel in both directions. It does not register a
system service or exercise the display. All mount the candidate
read-only. Keep the fixed boot pair unchanged.

For the separate offline USB recovery bundle, use
`python3 -B bind-pvr-recovery.py ORIGINAL_USB_TRIAL SYSTEM_IMG PVR_VENDOR_IMG NEW_DIRECTORY`.
Keep this output private. It contains the original device-specific
recovery payload. The tool verifies the original list, preserves the
Orchard payloads and changes only the manifest and four staging paths
inside the ramdisk. Use the resulting trial and pair directories in
the staged VM recovery tests without a graphics donor. The original
single-core trial kernel stays in the bundle. The dual-core VM test
substitutes its own kernel and matching storage modules in the guest.

### Separate J72t PowerVR recovery entry

The host archive is private and cannot be used directly as a boot
volume. The physical profile is limited to the single-core kernel,
the 7f0a3c10 ramdisk and the 5584243c vendor. Never use VM overlays,
the synthetic disk, guest boot arguments or the experimental sender
kernel here. The recovery timer requests a return after 300 seconds.
An early hang can still require manual recovery.

On the matching Omarchy system use a new root-owned mode 0700 tmpfs
directory containing the pinned reader, vendor.img, images.sha256,
required-args.txt, linux, initrd and s8003-j72t.dtb. From there run
the following scripts as root, with `src` pointing to this directory
of repository scripts.

```bash
bash "$src/stage-orchard-pvr.sh"
bash "$src/check-orchard-pair.sh" --pvr-recovery
python3 -B "$src/orchard-panel-entry.py" --pvr-recovery --check
```

Staging copies the existing system image and new vendor independently
and refuses an existing destination. It requires more than 3 GiB free.
For offscreen graphics checks set `J72T_TEST_VENDOR=staged-pvr` for
the packaged-size and gralloc-ipc probes. The explicit entry operation
`--pvr-recovery --add` adds dev-j72t-android-7f0a3c10 alongside the
prior profiles. Use `--pvr-recovery --verify` for direct readback.
Neither selects the entry. To retire it remove only its own loader
entry first, then its three payload files and empty boot directory.
Only after retiring the entry can the independent image pair under
/j72t-android-stage-5a8935f7-5584243c be removed.

The separate test-j72t-load.py rehearsal loads and immediately unloads
the pinned kernel and initrd on the matching running Orchard release.
Pass --receiver with the swap5 directory to test the uncompressed
Image, initrd and receiver.args instead of the older PowerVR trial.
The running kernel supplies its own device tree. The receiver DTB is
not installed by this command. It temporarily occupies the kexec slot. It refuses a preloaded slot
and never requests execution. A successful load cannot establish
storage handoff or automatic recovery on the tablet.

Use `bash build-vulkan-init.sh AOSP FIXED_PAIR NEW_BINARY` to cross-build
the Android 16 query from the pinned runtime libraries. On the paired
Omarchy tablet run `bash test-orchard-allocator.sh --vulkan NEW_BINARY`.
This reads the staged fixed images and exposes the display and render
nodes to a non-root process in an isolated namespace. It checks the
packaged Mesa opt-in before reproducing it locally for enumeration.
No persistent GPU setting changes. To test the allocator separately use
`bash test-orchard-allocator.sh --fixed-composer ALLOCATOR_PROBE`.
Both programs require the corresponding pinned probe binary.

For the optional offscreen test, use
`bash build-vulkan-init.sh --offscreen AOSP FIXED_PAIR NEW_BINARY`
and `bash test-orchard-allocator.sh --offscreen NEW_BINARY` on the
corresponding machines. This variant submits one graphics command buffer
to the experimental driver. Run it when the tablet is idle. It clears a
64 by 64 RGBA8 attachment blue and a 31 by 23 rectangle at (7, 13)
yellow, copies it into a coherent buffer and checks every channel.
It waits at most two seconds for the fence. The outer process timeout
also bounds driver initialization. It does not present to a screen,
change display modes or run SurfaceFlinger.

Use `--sync` in both commands for the Android 16 RenderEngine sync-fd
checks. The probe requests Vulkan 1.1, checks the device version and
external semaphore capabilities, signals a semaphore on a graphics
queue, exports a real sync file descriptor, imports it temporarily
and waits for a second submission. A signalled sentinel alone cannot
pass the descriptor test.

Use `--shader` in both commands for the offscreen graphics pipeline.
The build uses the checked-out Linux glslangValidator to compile
vulkan-grid.vert and vulkan-grid.frag. The probe draws a triangle
through a 31 by 23 scissor rectangle and checks the resulting 8-pixel
checkerboard against an independent CPU calculation. Use an idle tablet
and compare the fault count in /sys/kernel/debug/dri/0/apple_jobs
before and after each run. All four modes directly open the vendor HAL.
Android loader selection, gralloc interoperability and display
presentation require separate tests.

### Storage diagnostics

Add `--storage-trace` alongside `--verifier` when building the private
ramdisk with merge-orchard-trial.py. Run `python3 test-storage-trace.py INITRD`
with qemu-aarch64 on PATH. The test substitutes simulated storage commands.
The optional diagnostic trial uses `orchard-panel-entry.py --storage`
with the same check, add and verify modes as the fast trial. It checks
the existing panel and fast entries before adding a separate entry,
dev-j72t-android-eb48b5ab. It leaves the default unchanged.

Run `watch-j72t.py PORT --early --seconds 600` on the Pi with the current
USB topology. The USB port can change between sessions. The extra markers
precede template restore, data attachment, metadata attachment, writable
loop verification and temporary mount detachment. The final marker and
failure markers get a 600 ms delivery window when ACM is configured.
The first-stage-init marker precedes USB teardown and execution of /init.
Only a later Android event can establish that /init actually ran.

### Faster startup experiment

On an ARM64 build host with gcc 12, Python 3 and Debian libssl-dev
3.0.22, run `bash build-verify-images.sh /private/work/verify-images`
from this directory. The build runs positive and negative tests and
compares the executable against the reviewed digest. Toolchain or library
changes can alter the digest. Review and retest before accepting a new pin.
Pass `--verifier /private/work/verify-images` to merge-orchard-trial.py
with a fresh output directory. The optional executable checks both files
against the same manifest on every boot. Recovery hashes still use BusyBox.

For the disposable extended VM only, substitute `--vm-dual` for
`--vm-entry` below. It enables both virtual CPUs and checks their
expected topology in the guest overlay. The physical timer requires one
possible CPU. Never copy the VM overlay or VM arguments to the tablet.

To test virtual display sleep, run `bash build-vm-button.sh CANDIDATE SAVED_BUILD AOSP NEW_OUTPUT`
with the pinned development source, matching saved .config and Module.symvers,
and local AOSP compiler. Set VM_PL061 to the absolute path of the resulting
module/gpio-pl061.ko for the dual VM. This enables a private QMP socket
inside the guest work directory. The VM remaps the QEMU virt GPIO button
to KEY_WAKEUP. Run `python3 wake-staged.py PRIVATE_GUEST_DIRECTORY` to
pulse it. QMP acknowledgement alone does not prove a framework wake.
The CLI observer checks for a Launcher3 display event for up to ten
minutes after the required boot milestones, ending five seconds before
its own timeout at the latest. Screen sleep, wake requests and launcher
pause or stop timeouts are reported separately. They cannot establish
that a home screen was drawn. A short-lived log record can be missed.

With the original trial already installed, run orchard-panel-entry.py
from the fast trial directory with the pinned reader and `--fast --check`.
The separate `--fast --add` operation adds dev-j72t-android-40e0d80b.
Use `--fast --verify` to verify both trials and the Omarchy default.
To retire only the fast trial, remove its matching .conf first, then
its own three payload files and directory. Neither variant selects
itself. Use a clean shutdown before a cold trial. A live NVMe handoff
can hang and automatic return remains unverified on this hardware.

For a disposable graphics test, pass VKMS and then a reference vendor
image as the last two arguments to `test-staged-nvme.sh`. The helper
checks the software driver digest and changes the guest copy and guest
manifest only. Keep that copy out of physical trials.

To exercise Android startup past the normal recovery window, use
`bash test-staged-nvme.sh --vm-entry TRIAL PAIR PCI_MODULE INITRD_SHA VKMS_MODULE VM_VENDOR`.
This offline mode creates a synthetic ARM64 root partition, uses its
PARTUUID with `ro rootflags=noload`, and omits the return timer in the
temporary QEMU command line only. The host limits both extended VM modes
to 2400 seconds (40 minutes), including home observation. The physical
recovery timer and the separate timed return test are unchanged.
The observer requires Android init's boot-complete action, enforcing SELinux,
both init stages, virtual display and renderer startup. Renderer activity can
be confirmed from its logd record when init's PID message is rate-limited.
This test cannot verify physical display output or recovery. The ordinary
timed test still checks the transition to Orchard init independently.

The live tools identify NVMe namespace ID 1 before looking up the boot
and root partitions. A Linux enumeration suffix such as n3 can change
between boots. The on-device audit still checks the full partition layout,
device numbers, filesystem identity and the paired image digests.

On J72t Omarchy, install `../orchard-probes/j72t-usb-awake` as
`/usr/local/libexec/j72t-usb-awake` with mode 0755 and its matching
service in `/etc/systemd/system/`. Run `systemctl daemon-reload` and
`systemctl enable --now j72t-usb-awake.service` as root. Verify with
`systemd-inhibit --list`. This holds a sleep lock while USB is configured,
usb0 has carrier and battery exceeds 25%, even when SSH is idle.
It polls every two seconds. Screen locking and shutdown remain available.
To restore normal sleep policy run
`systemctl disable --now j72t-usb-awake.service`.

This experiment targets one S8003 iPad. Keep storage identifiers, firmware and
artifacts private. Preserve Omarchy, the Apple filesystem and the default entry.

### Optional panel trial

The approved trial uses a separate entry named `dev-j72t-android-6f10b115`.
The installed ARM64 root identifies the volume holding the two staged images.
The arguments request read-only access without journal replay. Android init
uses loop images and volatile data. A clean Omarchy shutdown is required.
Do not force a reset with the root filesystem mounted read-write.

`orchard-panel-entry.py` takes a private working directory containing the
screen trial, its manifests and the pinned Orchard test reader. Its default
mode checks before installation. The explicit `--add` mode writes only a
new directory and entry, syncs, validates through direct disk reads and
checks the original files and selection. Use `--verify` after installation.
The script does not select the trial or initiate a reboot. To retire the
trial, remove only its .conf file from /boot/loader/entries first and then
its three files under /boot/dev-j72t-android-6f10b115 and that directory.

The early indicator requires the J72t ADBE framebuffer. Cyan segments
indicate recovery check, recovery armed, storage drivers, NVMe wait,
storage protection, filesystem check, image checks, image mounts,
volatile storage and handoff to init. Red denotes a failed stage.
Ten segments do not mean Android has finished starting. No indicator
can be drawn before the kernel exposes the framebuffer.

On the ARM64 Pi, run `bash build-trial.sh INPUTS NEW_OUTPUT` for an assembly test.
The inputs are the local kernel Image.gz, s8003-j72t.dtb, j72t-internal-nvme-overlay.tar.gz,
the AOSP product's ramdisk/init copied as init, and the Debian bookworm ARM64
busybox-static executable at pkg/bin/busybox. The local omarchy.uuid.sha256
contains the SHA-256 of the 16 binary ext4 UUID bytes of the verified Linux
partition. This check identifies the partition and does not authenticate the device.
The two-argument build deliberately omits the image manifest and marks the
result INCOMPLETE. The preinit script stops before loading modules in that case.

A third argument selects a verified local Android export containing the kernel,
init, system.img, vendor.img and first-stage-inputs metadata. The builder checks
these against the manifest and the pinned kernel inputs before embedding image
digests. Android image files would need to reside in the j72t-android directory
at the root of the Linux filesystem. The builder does not put them there.

The desktop builder also accepts the tested e136b3f development kernel,
matching DTB and NVMe overlay. It pins the specific December 25 system,
vendor and init bytes. A fresh vendor repack can have a different digest.
Revalidate before changing any pins. This profile always writes INCOMPLETE
while live storage checks and recovery are outstanding. The marker is
host metadata and does not prevent a manual launch. Keep this trial offline.

On x86-64 Linux put qemu-aarch64 from qemu-user on PATH. To test the
trusted local output, use absolute paths for BOOT, TRIAL and EXPORT.

```sh
readback=$(mktemp -d)
(cd "$TRIAL" && sha256sum -c SHA256SUMS)
(cd "$readback" && gzip -dc "$TRIAL/initrd" | cpio -id --no-absolute-filenames &&
    bash "$BOOT/test-native-ramdisk.sh" "$EXPORT")
```

The test uses the packaged ARM64 BusyBox for both real image checksums,
clean ext4 checks and damaged header controls. It reconstructs temporary
data and metadata files in /dev/shm and runs read-only filesystem checks.
No partition is mounted. It does not execute the PID 1 boot path.

For the December 25 private development ZIP, add `--development` to
`test-prepare-return.py` or to `prepare-return.py assemble`. Use the matching
development timer. Both commands retain the original profile by default.
The development test exercises a synthetic capture and discards its output.
Actual assembly requires a separate verified capture of the installed entry.
The development ZIP contains the ordinary kernel and no captured recovery files.

For an isolated immediate recovery test, run
`bash test-return-vm.sh TIMER.gz ORCHARD.gz HELPER BUSYBOX` with the
December 25 development timer, compressed Orchard reference Image, static
return executable and ARM64 BusyBox. Use QEMU system AArch64, GNU cpio,
Python 3 and a private temporary filesystem with at least 1 GiB available.
The diskless guest uses test init scripts and a synthetic root argument.
The harness checks both kernel release markers and the loaded state in
guest RAM after shutdown. The timer remains inactive in the default test.

For automatic return, pass `--timer` before the four paths. This needs
fdtget and fdtput. The harness adds the two board compatibility strings
to a temporary QEMU virt device tree, leaving all hardware virtual. Test
init loads the Orchard reference image and logs uptime once per second.
It never requests a reboot. The harness expects the last guest uptime
between 295 and 315 seconds and the second kernel's init marker.
Allow 390 seconds. This tests kernel control flow without tablet devices,
installed startup files or a real suspend cycle. A monotonic deadline
cannot guarantee recovery if the kernel hangs or enters suspend.

Use `--startup` as the first option to test the separately pinned
7.3.0-rc1 startup timer. Its 300-second sleep returned at a last sampled
uptime of 331 seconds, outside the same 295–315 second acceptance window.
For guarded failures with this profile, supply the private startup ZIP
in place of INITRD. The harness derives the staged guard from the pinned
ramdisk and uses only synthetic recovery data. `--trace-stage` in place
of `--startup` exercises the diagnostic guard. Neither profile needs a
physical device or the installed Orchard capture for these tests.

To exercise the packaged PID 1 failure handler, prepend one of
`--wrong-board INITRD`, `--empty-hmb INITRD` or `--missing-disk INITRD`
to the four paths. Use the pinned guarded development initrd. These modes
append a test-only recovery archive, run the original /j72t-preinit and
omit the automatic timer. No disk is attached. The third mode supplies a
synthetic 18 MiB reservation just beyond guest RAM and checks that the
guest runs for at least the partition wait interval. Elapsed host time
alone cannot verify successful NVMe module loading.

### Tablet startup and third-party Home testing

Keep the two outputs separate. The unpaired J72t profile uses the native
display stack and the development credentials described above. The VM uses
a different pair of images, a virtual display and disposable data.

From the AOSP root, set `project` to the absolute path of the
`ipad5-android16` directory and run the following for the unpaired profile.
The validation directory is the base port's `validation` folder with its
sibling `scripts` directory. Use the kernel folder containing `Image.gz`,
the validated first-stage binary and the separately built second-stage
binary. The destination must be new.

```bash
python3 -B "$project/build-tools/build-tablet-startup.py" \
    "$host_tablet" "$second_stage" "$first_stage" "$kernel" "$validation" "$destination"
bash "$project/boot/build-trial.sh" --tablet-host \
    "$ram_inputs" "$destination/trial" "$destination"
```

The packager works on copies. It adds the namespace fix, random source
and Gatekeeper service label. It applies a patch to a temporary copy of
the base validator. Only the J72t vendor `/etc/fstab.j72t` matching the
pinned four-loop ramdisk file is accepted there. The generic validator
and physical loader are unchanged. Keep `HOST-ONLY.txt` and `INCOMPLETE`.

To check a previously obtained tablet application, compare the DEX class
references with the two `/system/framework/framework.jar` files. The jar
files must contain their DEX entries.

```bash
python3 -B "$project/build-tools/check-tablet-framework.py" \
    "$apk" "$donor_jar" "$j72t_jar"
```

For the separate, disconnected launcher experiment, use the original
four-core VirtIO tablet system and VM-only vendor. The probe takes one
specific signed APK. It checks the file and signer before adding a copy to
the ordinary app directory on a private RAM-backed clone. It does not
replace SystemUI, the framework or Launcher3. A successful VM boot alone
cannot confirm that the requested Home activity ran. Inspect the actual
launcher selection, log records and captured frames.

```bash
bash "$project/boot/test-nvme-vm.sh" --probe-home \
    "$apk" "$workspace" "$timer" "$vm_system" "$vm_vendor"
```

For the compatibility run, substitute `--probe-home-compat`. This option
builds a small project-owned Java library with the API 36 SDK, JDK 21
and the Android 16 host build's D8. It supplies feature lookup, a subset
of public build information and logging. Feature lookup uses local XML
and the caller's defaults when values are missing. It never sets an OEM
identity, sales code or hardware feature flag.

The library is a dependency of the VM's existing optional Window
Extensions library. Other guest apps using that extension can also see
it. This dependency is confined to the temporary test image. The script
checks the installed APK against the original again after staging.

To try the launcher, wake the guest, dismiss the lock screen and choose
One UI Home for one launch. The log reader checks the process that
loaded the library against the launcher's process ID. A crash fails the
probe even when Android boots. A missing display event or missing
compatibility evidence gives an inconclusive result. Confirm the actual
frame and interactions before claiming that Home works.

```bash
python3 -B "$project/boot/test-home-launch.py"
python3 -B "$project/boot/check-home-launch.py" observed-logd.txt --compat
```

The separate `--probe-home-framework` test adds the public platform
method `android.os.Debug.semIsProductDev()`. It returns the actual
`Build.IS_DEBUGGABLE` value. A shared library alone cannot extend an
existing Android boot class. The build script compiles a private copy of
AOSP Debug.java and reuses the J72t build's framework inputs. It preserves
all existing API policy entries and adds one for the new method. It
rebuilds both sets of ARM64 ART boot images using the original J72t
compiler recipes and separate output directories.

Run from the AOSP root with the saved Soong intermediates present. The
framework output directory must be new. The VM probe accepts the tested
46-file set only. If the local compiler output differs, inspect the
manifest and the ART inputs before considering a new test set.

```bash
python3 -B "$project/boot/home-compat/build-framework.py" "$framework_output"
bash "$project/boot/test-nvme-vm.sh" --probe-home-framework \
    "$framework_output" "$apk" "$workspace" "$timer" "$vm_system" "$vm_vendor"
```

Use `--probe-home-performance` with the same arguments to add the two
performance classes. These accept paired requests through Android's
[PerformanceHintManager](https://developer.android.com/reference/android/os/PerformanceHintManager)
when available. Only completed intervals on the original thread within
one second are eligible for reporting. Scroll events produce trace
markers. The guest has no Samsung clock list or Samsung resource manager.
The library reports vendor hints as unsupported and leaves clock control
to Android. An initialization message establishes only that the launcher
created the adapter. It says nothing about speed or hint acceptance.

Use `--probe-home-edge` with the same arguments for a guest without
Samsung's Edge panel service. It also includes the performance adapter.
The Edge library returns an empty catalog and declines requests to
update a panel. It cannot display Samsung panels. The Home log check
requires the Edge lookup, performance initialization and feature reads
from one launcher process, plus a display event and no recorded crash.

When the guest shows the Home chooser, the optional command below runs
from its private `/dev/shm/nvme-vm-*` directory. It checks the QEMU
socket and the saved signer report. It compares two successive RGB
frames with the known English 1024 × 768 chooser before each keypress.
Only a highlighted One UI Home row with focus on **Just once** permits
confirmation. A different layout or theme can give an inconclusive
result. Inspect the saved frame and actual launch logs afterward.

```bash
python3 -B "$project/boot/select-home-once.py"
python3 -B "$project/boot/check-home-launch.py" observed-logd.txt --edge
```

The optional display experiment uses the same arguments with a separate
framework bundle. Build that bundle in a new directory with
`build-framework.py --display "$display_output"`, then select
`--probe-home-display` and use that directory as the first argument.
It adds a read-only `Configuration.semDisplayDeviceType` field with a
project-defined unknown value of −1. This value is an experiment. The
guest cannot detect Samsung display roles. The build regenerates the
system boot profile with the new framework DEX. The original profile and
the display profile have distinct file set checksums. No physical trial
uses either library.

Use `--probe-home-roles` with the same display bundle for the next
launcher test. It supplies two methods used by the signed APK, the
constructor taking a Context and the default-app lookup. The guest
queries the current user's public Home, Phone and SMS defaults. It
discards the chooser unless the resolved component actually matches a
visible Home candidate. Missing services and denied or unavailable
lookups return an empty list. The test grants no privileges and does
not request or assign roles. A lookup message records a call only.
Confirm the selected Home activity and the guest frame separately.

```bash
bash "$project/boot/test-nvme-vm.sh" --probe-home-roles \
    "$display_output" "$apk" "$workspace" "$timer" "$vm_system" "$vm_vendor"
python3 -B "$project/boot/check-home-launch.py" observed-logd.txt --roles
```

### Check the signed One UI Home candidate before switching

Run from the boot directory with the private Samsung Home APK, unmodified
H4 system image and Android 16 source tree. This performs an offline
test. It does not install the package or change the default Home app.

    python3 -IB home-compat/check-h4-home.py "$PACKAGE/pair/system.img" "$HOME_APK" "$AOSP" --check-swap --verify-adapter

The tested pair exits 2 because the constructor invoked at startup is
blocked. Errors in signature, input or framework checks also preclude a
switch. The check also counts blocked members declared directly on
the referenced classes in the packaged `framework.jar` and looks for
corresponding instructions. This count excludes inherited members,
reflection and other JARs. Only a runtime trace can confirm which
instructions execute. Omitting `--check-swap` asks whether the audit reproduced the
expected findings, which include the incompatibility. A Home APK alone
cannot supply Samsung SystemUI, Settings or the Samsung framework.

### Tablet home style on H4

This optional AOSP Launcher3 variant uses an original blue and violet
background, a live clock and date, a rounded search control and a
matching icon set for the nine bundled apps. The clock and search
controls launch the installed apps. Four ordinary movable app shortcuts
appear on the bottom row of a fresh six-column workspace. Existing
launcher databases are preserved. Other apps retain their icons.

The style runs inside Launcher3 without an additional service. Its
background is drawn once per workspace aspect change. The clock uses
the system TextClock view. The original classes.dex, package identity,
manifest, permission set, signing identity and all apps outside the
launcher are unchanged. The build compiles a second DEX against the
pinned interfaces. The compile-only Java declarations stay out of the
APK. The generated ARM64 speed code and VDEX belong to this exact APK.

Build from the boot directory on the x86-64 AOSP host into a new private
directory. Keep the three output files together. These are VM inputs
for this particular test image. Do not install the APK separately.

    python3 -IB h4-tablet-style.py "$PACKAGE/pair/system.img" "$AOSP" "$STYLE_BUNDLE"

Use absolute paths on the ARM64 KVM host. Start with a clean environment
and the same QEMU environment as the bound H4 app test.

```bash
export J72T_VM_PACKAGE="$PACKAGE"
export J72T_VM_SPLIT_CPUS=1 J72T_VM_SETTINGS_TEST=1 J72T_VM_FILES_TEST=1
export J72T_VM_PACKAGE_DEVICES=1 J72T_VM_RETAIN_SYSTEM=1 J72T_VM_PACING=check
export J72T_VM_BOUND_LAUNCH=1 J72T_VM_DIRECT_INIT=1
export J72T_VM_TABLET_STYLE="$STYLE_BUNDLE"
bash "$BOOT/test-h4-kvm.sh" "$RESPONSIVE_VM" "$H4_FILES"
```

Use `report-h4-apps.py` for the timing log. The style test checks the
search field, dock, shortcut row and drawer separately from the standard
launcher. Keep diagnostic captures separate from timed runs. To return
to the original VM, unset `J72T_VM_TABLET_STYLE` and start a fresh guest.
The system image changes apply only to a private scratch copy.

### Compare graphics drivers with the same tablet style

Run from a fresh shell with the QEMU environment configured. Use a new
log directory. The runner pins the three launcher files and the geometry
driver. Both paths use the same styled launcher, input windows and full
portrait resolution. The order for four boots is experimental, packaged,
packaged, experimental. A missed deadline does not skip the remaining
boots. The report separates the first matched Home frame from the first
observed open drawer, which also includes test setup and the swipe.

    bash "$BOOT/repeat-h4-kvm.sh" 4 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$NEW_LOG_DIR" --tablet-geometry "$STYLE_BUNDLE" "$GEOMETRY_HAL"

For a separate diagnostic, use the single-guest style example above
with `J72T_VM_PACING=trace`. To include graphics timings, set
`J72T_VM_DUAL_DRIVER` to the pinned timing driver. The timing driver is
for diagnosis only. Exclude trace runs from every performance comparison.

The guest samples CPU counters about every 400 ms. Each process must
appear in consecutive samples with the same name, start time and ID.
Only numeric totals by category enter the log. The host aligns those
intervals to the launcher unlock event. Values are CPU milliseconds
summed across threads on two virtual cores. Short-lived or inaccessible
processes can be missed. Names can be truncated and groupings are
approximate. Thread-level runtime is already part of launcher CPU.
Queued time can overlap across threads. Do not add it to elapsed time.
Missing counters, malformed rows or a missing clock reference can leave
a diagnostic unavailable.

### Measure the complete first swipe on tablet Home

Run the app report on the saved boot logs with the stricter deadline
when measuring interaction. It requires all existing checks plus
a matched first app drawer strictly before 30 seconds on every guest.
Missing swipe timestamps fail that check. The normal report retains
the existing visible Home deadline for earlier comparisons.

    python3 -IB "$BOOT/report-h4-apps.py" --require-drawer "$NEW_LOG_DIR"/guest-*.log

Both reports show the gap from visible Home to the start of the first
test swipe, separately from the time to the matched drawer pixels.
The first interval includes host preparation. The second includes app
animation. Neither the first changed pixel nor an Android boot property
demonstrates a complete interaction.

Two independent experiments use the same packaged graphics driver.
Build on the AOSP host from the boot directory. Use an existing empty private WORK directory without spaces.
Extract the packaged
Settings and framework resources from a read-only copy of H4. Use new
output paths. Keep the APK and both compiled launcher files together.

```bash
debugfs -R "dump /system/system_ext/priv-app/Settings/Settings.apk $WORK/Settings.apk" "$PACKAGE/pair/system.img"
debugfs -R "dump /system/framework/framework-res.apk $WORK/framework-res.apk" "$PACKAGE/pair/system.img"
bash build-vm-fallback.sh "$AOSP" "$WORK/Settings.apk" "$WORK/progress" --static-progress "$WORK/framework-res.apk"
python3 -IB h4-tablet-style.py --cpu-icons "$PACKAGE/pair/system.img" "$AOSP" "$WORK/icons"
```

The startup overlay keeps the system translation and fade in Settings.
It removes only the indeterminate bar in the temporary startup screen.
The VM requires an enabled overlay readback. The boot animation, unlock
path and Home checks stay in place. The other experiment changes only
the white icon shadow and the notification dot shadow in Launcher3.
Both use existing AOSP bitmap drawing paths. The optional launcher
has its own pinned APK, precompiled code and resulting system image.

On the ARM64 KVM host set LAYOUT_APK to the copied J72tVmfallback.apk
from the progress directory, CPU_BUNDLE to the copied icons directory
and STYLE_BUNDLE to the original styled launcher directory. Start each
comparison from a fresh shell with the same QEMU settings. Use separate
new log directories.

```bash
bash "$BOOT/repeat-h4-kvm.sh" 4 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$LAYOUT_LOGS" --tablet-static "$STYLE_BUNDLE" "$LAYOUT_APK"
bash "$BOOT/repeat-h4-kvm.sh" 4 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$SHADOW_LOGS" --tablet-shadows "$CPU_BUNDLE" "$STYLE_BUNDLE"
```

For one shadow trial use the single-guest example above with
`J72T_VM_TABLET_STYLE="$CPU_BUNDLE"` and `J72T_VM_CPU_ICONS=1`.
For one startup layout trial keep the standard styled launcher and
set `J72T_VM_STATIC_PROGRESS="$LAYOUT_APK"`. The options are mutually
exclusive. Remove these settings and use a new scratch guest to revert.

### Repeat the H4 launcher Canvas trial

Use the same H4 ARM64 VM, packaged graphics driver, app tests and
portrait resolution. Launcher3 requests software window drawing in
this experiment. The two software bitmap changes remain enabled.
The manifest change is scoped to Launcher3. Never reuse the original
launcher APK with this package. The ODEX and VDEX match the CPU icon
trial because both DEX files are identical.

Build in the boot directory on the x86-64 AOSP host and transfer the
three files privately to a new directory on the ARM64 KVM host.

    python3 -IB h4-tablet-style.py --canvas "$PACKAGE/pair/system.img" "$AOSP" "$CANVAS_BUNDLE"

Run a series on the KVM host from a clean QEMU shell. Use a fresh log
directory for each series. Supplying the optional static startup layout
selects it on every guest in that series. Without it the runner uses the
original animated progress bar. The Android boot animation stays on
in both series.

```bash
bash "$BOOT/repeat-h4-kvm.sh" 3 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$ANIMATED_LOGS" --tablet-canvas "$CANVAS_BUNDLE"
bash "$BOOT/repeat-h4-kvm.sh" 3 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$STATIC_LOGS" --tablet-canvas "$CANVAS_BUNDLE" "$LAYOUT_APK"
```

The runner always requires the first matched drawer within 30 seconds.
The final report can fail even if each individual Home check succeeds.
The host checks the same icon, search and drawer regions in both
renderers using separate reference hashes. The first matching frame
is followed by the unchanged input and exit checks.

To create a private VM add-on, use a complete repeat directory with at
least three distinct guests. Every guest must use the requested variant,
reach Home and the first drawer before 30 seconds, match all 14 action
windows and pass the ordinary H4 checks. The packer includes launcher
bytes, the optional layout, numeric results, instructions and hashes.
The original Android images, raw logs and VM previews stay separate.

    python3 -IB "$BOOT/pack-h4-canvas.py" "$CANVAS_BUNDLE" "$NEW_ZIP" "$STATIC_LOGS" --static-progress "$LAYOUT_APK"

For a series with the animated bar, omit `--static-progress` and its
argument and use ANIMATED_LOGS. For a separate test of Home controls,
follow the [single-guest instructions](tablet-style/CANVAS.md) with
`J72T_VM_SHORTCUT_TEST=1`. This checks taps on Settings, Files, Clock
and Search with a return to Home after each. The longer diagnostic
timeout only allows extra gestures after startup. It does not alter
the timing target. This extended run is excluded from packaging.

### H4 Settings and DocumentsUI software Canvas

This is an optional app-rendering comparison for the styled launcher.
It requires the same private H4 image, static startup title and launcher
Canvas files as above. The two additional APKs request software window
drawing. The driver and compositor remain active, as do normal window
policies in other apps. The regular H4 and launcher-only paths are
unchanged. These are AOSP test builds for the disposable ARM64 guest.

Build in the boot directory on the x86-64 AOSP host. APP_BUNDLE must
be a new directory path. The build checks the original and new APK
signers, alignment, the entire decoded manifest and all other entries.
Transfer the two output files in a private directory to the KVM host.

    python3 -IB h4-app-canvas.py "$PACKAGE/pair/system.img" "$AOSP" "$APP_BUNDLE"

Use a new log directory on the KVM host. Run the static launcher series
above without the app bundle for a control. Use this command for the
candidate.

    bash "$BOOT/repeat-h4-kvm.sh" 3 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$APP_LOGS" --tablet-apps "$CANVAS_BUNDLE" "$LAYOUT_APK" "$APP_BUNDLE"

To bundle a qualifying series, run the following on a host with all
three private inputs and the complete log directory.

    python3 -IB "$BOOT/pack-h4-canvas.py" "$CANVAS_BUNDLE" "$NEW_ZIP" "$APP_LOGS" --static-progress "$LAYOUT_APK" --apps "$APP_BUNDLE"

The new profile requires separate reference hashes for Settings and
Files. Repeated app opens count independently of initial launches.
The single-guest equivalent sets J72T_VM_APP_CANVAS to the absolute
app directory in the static launcher profile. Leave this variable
unset to restore the original Settings and Files packages. All changes
to Android images are confined to private guest copies.

The exit scan checks retained Android logs for repeated display
buffer import, registration, commit and composition errors. Counts
are per category after removing duplicate records. Three errors of
one type or a single failure to clean up active composition fail the
run. The counters describe records still readable at exit. They cannot
rule out earlier events lost from the log buffer.

### Measure the classic Z2 decoder in the disposable guest

Build with the same input paths as the classic module below. Choose a
new empty output path that does not exist yet.

    bash build-vm-touch.sh "$CANDIDATE" "$SAVED_BUILD" "$AOSP" "$NEW_OUTPUT" --classic-timing "$TOUCH_BUILD"

Use the module directory containing j72t-vm-touch.ko as TOUCH_DIR.
For the six-burst prepared panel cycle place --timed-touch immediately
before --bound-tablet --six-burst-pcm, after --native-scan if used.
Repeat these flags for all preparation and boot commands. Prepare a
fresh fixture. This diagnostic profile excludes pinch, camera and
recording to keep the event sequence unambiguous.

The module measures SYN_REPORT processing through the synthetic
Gen2 packet generator, validator, contact parser and input reporting.
It writes one timing record after release with no coordinates. The
offline report requires 22 navigation contacts followed by two wake
gestures. It compares the first 22 to the captured body updates and
destination matches on the guest boottime clock. Press and release
durations in z2_timing are in microseconds. The remaining intervals
are in milliseconds. sent_to_content_ms starts when press processing
returns. It can include the hold period for actions triggered on
release. released_to_content_ms and released_to_target_ms measure
from release processing completion. A negative value indicates a
sampled update during the gesture. content_to_target_ms measures
the remaining interval from the first changed sample to the target.
These measurements exclude host input delivery before the
guest callback, physical SPI, panel scanout and pixel response.

### Run the H4 classic multitouch decoder in the VM

The H4 J72t device tree selects apple,j71t-touchscreen. This uses the
iPad6,11 Touchscreen input configuration and the N1 interrupt handler.
The adaptive 8 and 16 ms delays in the other J72 polling branch
are not a measurement or setting of this board's interrupt rate.

This optional ARM64 guest module runs the pinned vendor source's Gen2
packet validator, coordinate scaling and classic contact parser. It
uses Linux multitouch slots, the touchscreen position helper, portrait
1536 x 2048 coordinates and inverted Y. The QEMU tablet provides a
single stream of gestures. A separate initramfs test generates a pair
of simultaneous contacts and checks tracking IDs, corner coordinates,
motion, reversed record order, removal of one contact and final
release. It also rejects a truncated packet, trailing byte, header
error and payload error before attaching USB. The swipe marker requires
one tracked contact to move upward across the screen and release.

The signed sensor endpoints and packet source are synthetic. This
checks the input path from a generated packet to Android and the
rendered screen. Physical SPI, touch firmware, interrupt timing,
calibration, palm rejection and pinch behavior inside apps still need
hardware tests. Never install this QEMU-only module in vendor.img or
on a physical system. Keep the base VM module unchanged.

From the boot directory on the Linux build host, use the pinned kernel
checkout, saved module build, AOSP checkout, H4 package and output
from build-j72t-touch.sh. Use a new output directory.

    python3 -IB ../test-j72t-touch.py --launch "$PACKAGE" --touch-build "$TOUCH_BUILD"
    bash build-vm-touch.sh "$CANDIDATE" "$SAVED_BUILD" "$AOSP" "$NEW_OUTPUT" --classic "$TOUCH_BUILD"

Transfer only NEW_OUTPUT/module/j72t-vm-touch.ko to a separate private
directory on the KVM host. It must match SHA256
`34e614274d39466d726b9185af044d256608a8690331cac8162323fc4378fc0f`.
Set J72T_VM_CLASSIC_TOUCH to its absolute path. Use the existing
H4 environment and a static Canvas launcher. The optional app variant
can be included as in the following example. Use a new log directory.

    export J72T_VM_CLASSIC_TOUCH="$PRIVATE_DIR/j72t-vm-touch.ko"
    bash "$BOOT/repeat-h4-kvm.sh" 3 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$NEW_LOG_DIR" --tablet-apps "$CANVAS_BUNDLE" "$LAYOUT_APK" "$APP_BUNDLE"

To check Home shortcuts as well, follow the single-guest setup in
tablet-style/CANVAS.md. Export J72T_VM_CLASSIC_TOUCH as above and
J72T_VM_SHORTCUT_TEST=1. Capture the complete output in a new log.

    bash "$BOOT/test-h4-kvm.sh" "$RESPONSIVE_VM" "$H4_FILES" > "$NEW_LOG" 2>&1
    python3 -IB "$BOOT/report-h4-apps.py" --classic-shortcuts "$NEW_LOG"

The extended result requires 22 timed gestures, the ordinary boot
checks, touch attachment, a traced swipe and the exit scan. The Home
and open drawer deadlines are both strictly below 30 seconds. Unset
both extra variables in a fresh guest to restore ordinary input.
Classic results are kept separate from the original Canvas archives.

### Exercise a two-finger gesture in Launcher3

This optional diagnostic wraps the existing Android clock and search
widget in a FrameLayout. The Android ScaleGestureDetector checks
two touchscreen pointers, their IDs, finger tool types, multiple
scale callbacks, span change and the final finger release. The search field
switches to 1.25 times its original size after spreading and restores
its original scale after pinching. This is a test of two contacts in
an app. It does not enable system magnification or change pinch
behavior in other applications.

Use the same pinned build inputs as the [classic decoder](#run-the-h4-classic-multitouch-decoder-in-the-vm).
Build the launcher and the module in new private directories on the
Linux build machine. Keep the regular files intact.

    python3 -IB h4-tablet-style.py --pinch "$PACKAGE/pair/system.img" "$AOSP" "$PINCH_BUNDLE"
    bash build-vm-touch.sh "$CANDIDATE" "$SAVED_BUILD" "$AOSP" "$NEW_OUTPUT" --pinch "$TOUCH_BUILD"

Only the diagnostic module maps the second QEMU button to a mirrored
contact. Two simultaneous records go through the same Gen2 validation,
classic parser, coordinate transform and Linux slots as the prior test.
The two tips cannot move independently. No physical input is needed.

On the ARM64 KVM host, start a clean shell configured for the private
H4 guest. Use the three launcher files as PINCH_BUNDLE and keep
the separate module as PINCH_MODULE. LAYOUT_APK is the existing
static startup resource. Use absolute paths. This example leaves J72T_VM_APP_CANVAS unset
so the original Settings and Files stay in place. The reduced-motion
runner below supports the separate Canvas versions of both apps.

    export J72T_VM_PACKAGE="$PACKAGE" J72T_VM_SPLIT_CPUS=1 J72T_VM_SETTINGS_TEST=1
    export J72T_VM_PACKAGE_DEVICES=1 J72T_VM_RETAIN_SYSTEM=1 J72T_VM_BOUND_LAUNCH=1
    export J72T_VM_DIRECT_INIT=1 J72T_VM_PACING=check J72T_VM_FILES_TEST=1
    export J72T_VM_TABLET_STYLE="$PINCH_BUNDLE" J72T_VM_CPU_ICONS=1
    export J72T_VM_LAUNCHER_CANVAS=1 J72T_VM_STATIC_PROGRESS="$LAYOUT_APK"
    export J72T_VM_CLASSIC_TOUCH="$PINCH_MODULE" J72T_VM_PINCH_TEST=1 J72T_VM_SHORTCUT_TEST=1
    unset J72T_VM_APP_CANVAS
    bash "$BOOT/test-h4-kvm.sh" "$RESPONSIVE_VM" "$H4_FILES" > "$NEW_LOG" 2>&1
    python3 -IB "$BOOT/report-h4-apps.py" --classic-shortcuts "$NEW_LOG"

The extra gestures start after the first drawer round trip. Verify
the two images in the private results directory under touch/spread.png
and touch/pinch.png. The automatic checks require a new frame, the
enlarged search field, an unchanged application row and a return to
the original Home screen. Settings, Files, Clock and Search are then
exercised. The ordinary timing series excludes diagnostic guests.
Use a fresh shell and the original launcher and module to revert.

### Run a reduced-motion tablet VM

This opt-in test uses the same two CPUs, 2 GiB, graphics driver,
launcher, panel and Canvas apps as the regular classic shortcut
profile. At sys.boot_completed the guest sets animator_duration_scale
to zero. The observer must see exactly one successful readback
before the Home frame. The Android boot animation stays enabled.
The setting is local to disposable guest data. It does not set
window or transition scale and cannot eliminate all motion.

To verify the two additional SettingsProvider values, place
`--check-motion` immediately after `--bound-tablet` before the audio
option. Use the same flags for each preparation step and boot.
The optional check reads window_animation_scale and
transition_animation_scale in the guest without changing either.
It requires numeric zero from both, in addition to the existing
animator_duration_scale write and readback. The report requires
separate confirmation between boot completion and Home and records
`window_and_transition_zero`. This measures saved Android settings.
An app may still draw its own transitions or spend time loading data.

Use the ARM64 KVM host and exported QEMU environment described above.
Use absolute paths for the boot scripts and the three H4 base inputs.
Extract the private J72t-Canvas-Apps-H4-VM.zip into CANVAS_APPS_DIR
and J72t-Classic-Touch-VM.zip into CLASSIC_DIR. To exercise the
two-contact header as well, extract J72t-Pinch-VM.zip into PINCH_DIR.
Keep each extraction separate. Run these sequentially.

    bash "$BOOT/run-h4-reduced-motion.sh" "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS_APPS_DIR" "$CLASSIC_DIR" classic
    bash "$BOOT/run-h4-reduced-motion.sh" "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS_APPS_DIR" "$PINCH_DIR" pinch

Each invocation prints the new private guest.log location. A successful
run also saves report.json next to it with 22 matched actions, the
profile and the two strict deadlines. The pinch variant uses the
instrumented launcher and module together with the same two apps.
It must show enlargement and restoration before continuing. The
stager checks the intermediate launcher and final system image
against separate pinned digests for each combination.

The regions profile times Home against the search field, app row
and dock in the same sampled frame. Only a Home return from Search
can also match the reviewed alternate Gallery rasterization. All
three hashes must match. A separate full RGB check still follows.
Old single-region logs retain a separate profile. Never infer a
missing timing from a later screenshot. To revert, start a fresh
guest with the original test-h4-kvm.sh settings and J72T_VM_NO_ANIM
unset. Keep these guest-only files away from physical devices.

To combine the reviewed add-ons locally, put the three original ZIPs
in INPUTS and choose an unused output filename. The packer checks
the three archive hashes before copying any modules or app files.
It includes the launch helper. The helper still requires this checkout
and the H4 base. From the QEMU shell use

    python3 -IB "$BOOT/pack-h4-reduced-motion.py" "$INPUTS" "$NEW_ZIP"
    mkdir -m 700 "$NEW_DIRECTORY"
    unzip -q "$NEW_ZIP" -d "$NEW_DIRECTORY"
    bash "$NEW_DIRECTORY/launch.sh" "$BOOT" "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" classic

Choose pinch for the last argument to use the diagnostic launcher.
The helper verifies the extracted files before starting the test.
The private add-on contains no guest logs or data partitions.

The runner exports J72T_VM_SERVICE_CHECK=1. The test verifies
Android init's successful boot animation exit with positive duration.
A guest init action requires sys.boot_completed and both Zygote and
SurfaceFlinger running at the same time. It avoids the private
bootanim service property. The VM sets and verifies a 16 MiB limit on
each of the main and system log buffers, retaining more startup
records for the final check. The observer pairs the SystemUI process
start with its service completion and checks that the same record
remains after navigation. Retained SystemUI death and ANR messages
fail this check.

After a full Home frame, the observer reads the Android input
dispatcher's event 62001 records before the first simulated swipe.
It checks the same system_server PID used for SystemUI startup. A
QuickstepLauncher focus request and a subsequent delivered focus
event must name the same window. A later departure or focus on another
window does not count. The report includes the cost of collecting this
evidence. Missing log records leave readiness unconfirmed.

The startup_services object in report.json includes host elapsed
seconds from the VM launch clock. Its two duration fields in ms come
from Android. They describe work that can overlap other startup and
must not be added to the elapsed measurements. The new runner needs
a numeric input_focus_s. For older logs with no focus probe, that
field is absent or null. The first verified input response remains
the timed drawer frame, strictly before 30 seconds. The remaining
navigation checks and final exit scan run after this deadline.

For an independent SystemUI check on a live guest, wait until the
first drawer appears, then use its guest.log in a second host shell.
The optional scan takes CPU time. Record its use with the measurements.

    root=$(sed -n 's/^Private guest: //p' "$LOG")
    taskset -c 0 nice -n 15 python3 -IB "$BOOT/check-h4-systemui.py" "$root"

The scan reads serialized Android logs in the disposable VM's RAM
without writing to it. It requires a single SystemUI process launch
from ActivityManager and a later StartServices completion from that
PID. It rejects retained death or ANR messages. The reported value
is the service startup duration in Android. Missing or overwritten
records prevent confirmation. The scan cannot prove every service
stayed healthy or establish the host timestamp of the completion.

### Check the H4 battery icon and Android power reporting in QEMU

This optional diagnostic is for the reduced-motion Canvas trial above.
It creates busless parents for two simulated Linux power supplies so
ueventd can use the unchanged vendor file contexts. It uses no I2C,
HDQ or Lightning hardware. The test module requires both QEMU and
J72t compatible strings plus the guest-only j72t-vm-power flag. It
rejects pre-existing battery or lightning supplies. Never install it
in an iPad image or use these synthetic readings for charge decisions.

On the build host, use the same pinned candidate, saved kernel build
and AOSP checkout as the virtual touch module. Choose a new directory.

    bash "$BOOT/build-vm-touch.sh" "$CANDIDATE" "$SAVED_BUILD" "$AOSP" "$NEW_OUTPUT" --power
    sha256sum "$NEW_OUTPUT/module/j72t-vm-power.ko"

The expected module SHA256 is
12052411058446c7540e9f0a3527f89a041b5077b15e94ca9af31dd7eda9d661.
Copy just that file to a private VM host directory and set POWER_MODULE
to its absolute path there. Use the verified extracted reduced-motion
bundle as REDUCED. In the same ARM64 KVM environment as above run

    (cd "$REDUCED" && sha256sum -c SHA256SUMS)
    bash "$BOOT/run-h4-reduced-motion.sh" "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$REDUCED/canvas" "$REDUCED/classic" classic "$POWER_MODULE"

The VM kernel emits change events. Android reads through the packaged
Health HAL with SELinux enforcing. Read-only dumpsys battery samples at
guest uptime 34, 60, 90 and 120 seconds must match the scripted states
in order. Values are test inputs, independent of real charging rates.

| Source | Level | Reported grant | Expected status |
|---|---|---|---|
| Offline | 62% | 0 | Discharging |
| USB SDP | 62% | 500 mA at 5 V | Charging |
| Dedicated DCP | 63% | 2100 mA at 5 V | Charging on AC |
| Unplugged | 63% | 0 | Discharging |

The Home status icon is compared at four navigation checkpoints
against two reviewed 6 by 9 pixel regions of the fixed preview.
This check depends on the wallpaper, scale and navigation timing.
Inspect the saved screen if a new layout or slower run fails it.
Missing, frozen or conflicting BatteryService samples must fail.
The report includes synthetic_power only for this diagnostic.
Omit the module argument to return to the ordinary guest. The
original disk images and reduced-motion archive remain unchanged.

### Exercise Android display brightness with the virtual J72t backlight

Use the combined module for this optional VM diagnostic. Keep the
original battery-only module available for comparisons. From the
same kernel build environment as the previous section run

    bash "$BOOT/build-vm-touch.sh" "$CANDIDATE" "$SAVED_BUILD" "$AOSP" "$NEW_OUTPUT" --power-lights
    sha256sum "$NEW_OUTPUT/module/j72t-vm-power.ko"

The combined module has SHA256
25ceb5b5b238375dfbef584d73cd1575608f8b908db0da3e1b10bfc305e3b47a.
On the KVM host, copy this module into a separate directory and set
LIGHTS_MODULE to the absolute path of the copy. Verify the extracted
reduced-motion bundle. Run from the H4 shell with the classic touch
module and an idle VM host.

    (cd "$REDUCED" && sha256sum -c SHA256SUMS)
    bash "$BOOT/run-h4-reduced-motion.sh" "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$REDUCED/canvas" "$REDUCED/classic" classic "$LIGHTS_MODULE" --lights

Before staging, the runner checks max-brightness in the packaged
s8003-j72t.dtb at /soc/backlight@20e200080. The module also requires
a separate j72t-vm-lights flag on the virtual tree. It registers a
Linux backlight class device with the expected name and range. The
H4 guest uses its own ueventd permissions, SELinux labels, Android
Lights service and display framework. No HAL or policy is replaced.

At 95 s the guest saves the current display setting. At 102 and
118 s it asks Android for brightness 0.2 and 0.8. At 134 s it restores
the saved value. A shell exit trap attempts restoration on early
script failure. The runner discards the temporary guest on exit.
The helper samples Android's readback and the PID of the packaged
light service. The kernel records the last write in each time window
and emits four diagnostic records near 140 s. check-h4-lights.py
compares the UID, PID, time and brightness of each write. The light
service must have made all four writes as system. The final write
must match the initial one. Reported levels use the device tree
range of 0 to 1973 after Android rounds to 8-bit grayscale.

Each readback is logged with two different tags, J72VMLight and
J72VMDwiCopy. The observer requires a complete sequence of four in
at least one tag. It permits one missing copy and rejects conflicting,
misordered or duplicate samples. It never combines two incomplete
sets. All four kernel records are still mandatory. The script issues
the same brightness requests regardless of logging.

Require virtual_backlight in report.json along with synthetic_power,
startup_services, all 22 gesture times and verified_startup_under_30_seconds.
The combined runner requires this last field to be true. It requires
the complete service checks, Launcher3 focus, Home pixels and an open
drawer before 30 seconds from guest launch. Exactly 30 seconds fails.
The signed startup_margin_ms shows how much time remained. Older logs
without focus verification retain the under_30_seconds timing result
but have a null margin and cannot pass the verified startup check.
The brightness cycle is a separate post-boot check. Use a fresh guest
with neither optional argument to return to the normal VM.
The virtual sink has no DWI register access. Tests do not measure
actual screen luminance, power draw, panel wake or hardware flicker.
Never load the module on a physical device.

### Exercise the virtual power button and touch after screen wake

Use the reduced-motion H4 guest and private kernel inputs described
above. Choose a fresh output directory. This optional module includes
the battery and brightness exercises. Keep earlier binaries separate.

    bash "$BOOT/build-vm-touch.sh" "$CANDIDATE" "$SAVED_BUILD" "$AOSP" "$NEW_OUTPUT" --display-cycle
    sha256sum "$NEW_OUTPUT/module/j72t-vm-power.ko"

The tested SHA256 is
4649c5f0617bcf98d9be2be8c9f05b74e53917da8fd8c00027bd256a54d044ae.
Set CYCLE_MODULE to the absolute path of this module on the KVM host.
Run from an idle H4 VM shell using the verified reduced-motion bundle.

    (cd "$REDUCED" && sha256sum -c SHA256SUMS)
    bash "$BOOT/run-h4-reduced-motion.sh" "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$REDUCED/canvas" "$REDUCED/classic" classic "$CYCLE_MODULE" --display-cycle

The normal test retains a wake-only key. The dedicated cycle guest
uses the QEMU virt GPIO button as KEY_POWER (116) with debounce disabled.
The test checks the guest tree and private QMP endpoint before sending
each virtual button cycle. The QEMU system_powerdown command generates
a short GPIO pulse on this machine. The experiment is confined to
temporary VM disks. Never try it on the physical tablet.

The first blank after brightness restoration starts a 450 ms
kernel wakeup event in this fixture. This lets Android's 300 ms
double-press window expire before the VM suspends. The Android
camera gesture setting and device suspend policy stay unchanged.
The wakeup source expires independently of the observer.

After startup and the normal 22 actions, the virtual backlight must
receive a zero from the same Android Lights writer that restored the
initial level. The observer waits 2.5 seconds before a second pulse,
checks that brightness remained off, then waits for the original level.
The kernel records both times. The host requires a new primary-plane
Home frame, a timed drawer swipe and a timed return to Home. The two
gestures are recorded separately in display_cycle. The host also
requires the Android power-button sleep and wake reasons from the same
system_server used to validate SystemUI. The checker requires exactly
one suspend-to-idle entry and exit between the two backlight events,
at least 300 ms of active kernel time and at least 1000 ms of suspended
time. This rejects screen blanking with the CPU permanently awake.
Missing evidence fails the test.

The display_cycle timings use milliseconds. blank_ms and restore_ms
measure host time from each pulse to observation of the corresponding
kernel write. off_interval_ms is the difference between the two guest
kernel timestamps. active_ms measures the same interval on the
monotonic clock excluding suspend. suspend_ms is the difference
between these readings. home_ms runs from the second pulse until
an observed Home frame. wakeDrawer_ms and wakeReturn_ms run from input to matched
content. A visible change is measured with the VM preview. These
results cannot establish physical suspend depth, power use, actual
backlight output, or time to the first illuminated physical pixel.
Return to the ordinary guest by omitting both optional arguments.

### Record a real-time navigation video

Use the six standard reduced-motion arguments with classic touch.
The timing report for new shortcut runs includes host_phases_s,
host_preparation_s and runner_to_ready_s. The first two measure host
work with /proc/uptime at centisecond resolution. The last adds the
guest time to the latest of Home, launcher input focus and the open
drawer. It is absent from older reports and null when the guest lacks
readiness evidence. The guest timer begins just before the observer
and QEMU launch. Its 30 s result covers the guest only. Host timing
starts inside run-h4-reduced-motion.sh and excludes SSH connection
time, downloads and the delay before Bash begins.

Keep verify-h4-archive.py beside test-h4-kvm.sh. The verifier uses
Python 3.11 or newer and the same pinned SHA256SUMS file. Every
listed file is checked, including the original archive image pair
when the test uses a separate tablet package. No previous digest
result is cached.

The optional tour starts after the 22 timed actions. It adds a drawer
swipe, a Settings launch, two opposing list swipes, Files, Clock and
Home presses. Keep the result private. The capture stores only the
384 by 512 preview and the tour's input coordinates and times.
It never reads the physical display. Frames are buffered in host RAM
until the last gesture (up to 1600 frames or 900 MiB of RGB). The recorder
reports skipped preview updates from sequence gaps and publishes the
index after writing the raw frames. A sequence gap is not an app timing.

    bash "$BOOT/run-h4-reduced-motion.sh" --record "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$REDUCED/canvas" "$REDUCED/classic" classic

Use the directory printed after Recording as TOUR. Encode after the
guest exits with FFmpeg including libx264 and libass.

    python3 -IB "$BOOT/render-h4-tour.py" "$TOUR" "$OUTPUT/gestures.mp4"
    python3 -IB "$BOOT/render-h4-tour.py" "$TOUR" "$OUTPUT/clean.mp4" --clean
    python3 -IB "$BOOT/render-h4-tour.py" "$TOUR" "$OUTPUT/guided.mp4" --guided
    python3 -IB "$BOOT/render-h4-tour.py" "$TOUR" "$OUTPUT/widescreen.mp4" --wide

The widescreen version places the same portrait capture on the right
of a 1920 by 1080 frame. The left panel follows the recorded input
with the current gesture, a five-section index and a progress bar.
The MP4 keeps all ten chapter boundaries. Times in the index are
rounded to the nearest second. Blue marks follow the recorded input.

The guided version places the VM label, gesture captions and progress
outside the preview in a 768 by 1200 frame. It follows the nine actions
in the saved event log. During a swipe the guide connects consecutive
touch points as they arrive. Each segment fades after 240 ms. A tap
uses only the dot. The guided MP4 also has ten chapters, starting
with Home and then each gesture at its caption time. The clean export
keeps the screen alone. Use a fresh filename for each render.

The recorder schedules Settings movement at approximately 120 Hz
and leaves tap and app drawer timing unchanged. The audit also accepts
the earlier 12-step recordings. Compare distinct list views and gaps
between observed changes when evaluating motion. An input sample may
arrive between refreshes and Android may combine several events.
New recordings store the VKMS commit clock in guest_ns. The tour audit
uses the first and last changed list frames to estimate visible changes
per guest second. It reports skipped captures separately and excludes
intervals containing them from the maximum gap without capture loss.
A missing capture can hide an update. Neither clock measures the
physical iPad display.

All files preserve the monotonic capture timeline. The 60 fps encoder
holds each captured frame until the next one. The 768 by 1024 video is
a 2x enlargement. Neither the encoded rate nor the dimensions measure
physical iPad display performance. The first version draws a small
marker over each input and briefly fades it after release.

### Camera2 on the styled VM without a camera

The private H4 image has Camera2 installed. When Android reports zero cameras,
the VM add-on uses Camera2's translated connection error and finishes the
activity before module setup. In the VM, Camera2's boot receiver leaves the
launcher alias available for retries. A positive count continues into normal setup.
This is a check of the unavailable-device path only.

For the pinned H4 APK, build on the x86-64 host with the same Android 16 tree.
The builder checks the input hash and signer, inserts the guard at the
controller initialization site, re-signs with the AOSP test key, and
recompiles matching ARM64 ODEX and VDEX files. For a separate AOSP source
build the equivalent change is in camera2-empty.patch, relative to the
platform root. Only the pinned APK build is tested in this VM.

    python3 -IB "$BOOT/h4-camera.py" "$PACKAGE/pair/system.img" "$AOSP" "$NEW_CAMERA_DIR"
    patch --dry-run -p1 -d "$AOSP" < "$BOOT/camera2-empty.patch"

Copy the new directory privately to the KVM host. Run the display cycle above
with classic touch and append that directory as the ninth argument.

    bash "$BOOT/run-h4-reduced-motion.sh" "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$REDUCED/canvas" "$REDUCED/classic" classic "$CYCLE_MODULE" --display-cycle "$CAMERA_DIR"

After wake, the test opens the drawer and selects Camera. It requires the
same drawer layout, a working return to Home and a zero-device event from the Camera2 process started by
the verified system server. The report records camera_guard. Omit the last
directory to use the original Camera2. All staging is on disposable H4 copies.

### Silent ALSA playback on the combined guest

This optional VM fixture adds a stereo sink and zero-filled capture source
to the virtual board. The original iPad primary route looks for the
exact ALSA short name and mixer controls. No data goes to a host speaker
or microphone. The module requires the J72t and dummy-virt compatible
strings and a dedicated j72t-vm-pcm property. The loader takes the
original snd-timer and snd-pcm from the validated H4 vendor, checks their
hashes, then loads the fixture before Android starts.

Build in the same x86-64 Linux environment as the display cycle. Use
fresh private output paths and the original H4 vendor image. The DEX,
kernel module and APEX must be in the same directory on the Pi.

    bash "$BOOT/build-vm-touch.sh" "$CANDIDATE" "$SAVED_BUILD" "$AOSP" "$PCM_BUILD" --pcm
    python3 -IB "$BOOT/build-h4-pcm-apex.py" "$AOSP" "$PACKAGE/pair/vendor.img" "$PCM_BUILD/module/h4-audio.apex"
    patch --dry-run --fuzz=0 -p1 -d "$AOSP" < "$BOOT/h4-pcm-paced.patch"

The equivalent source change enables the existing blocking MonoPipe
writer in StreamAlsa. This affects ALSA outputs in this test service.
The VM builder changes the corresponding ARM64 argument and compiles
the standby-aware position method described below. It then verifies the
readback, regenerates the signed hashtree and signs the outer archive
with the original AOSP development keys. It
checks both signatures, alignment, and all other archive members. Use
only with the matched test service. Keep this experiment off physical
hardware. An unresponsive downstream device could stall the writer.

Run on the KVM host using the same variables as the Camera2 test and
the new private module directory as PCM_DIR.

    bash "$BOOT/run-h4-reduced-motion.sh" --pcm "$PCM_DIR/j72t-vm-pcm.ko" "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$REDUCED/canvas" "$REDUCED/classic" classic "$CYCLE_MODULE" --display-cycle "$CAMERA_DIR"

The probe sends 24,000 silent stereo frames through AudioTrack after
startup. The observer checks mixer selection and PCM start from the
same audio process, a full playback position on the built-in speaker
route, an ALSA close record, and retained AudioSystem errors and ALSA
transfer warnings. Omitting the --pcm option and module path restores
the standard Camera2 test.

The pinned vendor targets framework compatibility level 202504. Its
software Codec2 service uses AIDL, while the unconfigured client probes
HIDL. The VM adds media.c2.hal.selection=aidl to the private vendor copy.
The J72t UI product makefile supplies the same property for new builds.
The VM validates the original property file digest and checks its updated
contents, mode and label. It leaves the original pair unchanged.

The probe also loads the stock Effect_Tick.ogg with SoundPool. A matching
callback must return success in the same probe process after AudioTrack
finishes. The observer checks for the software Codec2 service and rejects
retained sound effect load failures. The tap is decoded without calling
SoundPool.play. These checks cannot establish audible output, microphone
performance, sample fidelity or glitch-free long playback.

### Measure the Clock transition on the H4 software renderer

The unmodified Android 16 DeskClock uses the default renderer. To test
software drawing on its main activity, either apply h4-deskclock-canvas.patch
to a separate source checkout or use the pinned H4 builder below. The
builder uses the original AOSP test certificate and compares every APK
entry and the decoded manifest. Only the main activity gets the new
attribute. The launcher shortcut and widget stay unchanged.

    python3 -IB "$BOOT/h4-clock-canvas.py" "$H4_SYSTEM_IMG" "$AOSP" "$OUTPUT/DeskClockCanvas.apk"

Transfer the private APK to the Pi. Set CLOCK_APK to its absolute path.
Start with a fresh VM. The first command records a tour on the basic
Canvas image. The second uses the combined audio, power, display cycle
and Camera2 test and then records the same interactions.

    bash "$BOOT/run-h4-reduced-motion.sh" --clock-canvas "$CLOCK_APK" --record \
        "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$REDUCED/canvas" "$REDUCED/classic" classic
    bash "$BOOT/run-h4-reduced-motion.sh" --clock-canvas "$CLOCK_APK" --record \
        --audio-wake "$WAKE" --pcm "$PCM" "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" \
        "$REDUCED/canvas" "$REDUCED/classic" classic "$POWER" --display-cycle "$CAMERA"

The combined recording has a 265 s host limit for the post-boot
tests. Keep the 30 s Home, focus and drawer target. Omit --record on
the combined run to leave out the tour and retain the 220 s limit.

The per-tap test checks the toolbar against separate renderer hashes and
rejects dark green-channel grids. The recorded version also writes
tour-report.json alongside report.json. The tour audit reads raw previews
before encoding and overlay drawing. It checks the nine touch paths,
screen identities, Settings list changes, return to the original content
and Home. It flags an update if at least 99 percent of RGB channel values
in the central 420 rows are below 16. The measurements only cover
captured updates. For a replay on an original rendering, omit --clock-canvas.
Omit --require-clear to inspect timings even if a dark frame is present.

    python3 -IB "$BOOT/audit-h4-tour.py" --clock-canvas --require-clear "$TOUR"

For a cold start, see the [J72t VM recording and PowerVR import checks](h4-vm-pitch613.md).
The cold recorder runs in place of the normal navigation observer.
It owns the disposable guest's input and exits QEMU after recording.
With the timed VKMS driver, set J72T_VM_PANEL_TIMING=1 to collect the
display commit history during a cold recording. The [compositor comparison](h4-renderengine614.md)
describes the optional inline SkiaGL overlay and simultaneous video playback.

### Check the optional audio picture-profile source patch

The AOSP tree starts MediaQualityService on TV devices. The pinned
MediaCodec configure path asks for default picture profiles even for audio
when the feature is enabled. h4-audio-picture-profile.patch skips the
default for audio and preserves explicit profile handles and IDs.
The following test applies the patch on a scratch copy and compiles
the actual branch and guard in isolation with a service lookup counter.

    python3 -IB "$BOOT/test-h4-picture-profile.py" "$AOSP" "$OUTPUT/profile-fixtures"

It writes original.cpp and patched.cpp for independent C++17 execution.
This test does not build or replace libstagefright in the VM.

### Try the audio picture-profile change in the H4 ARM64 VM

Use the original system image and the paired Linux x86-64 AOSP checkout
with Clang r547379, LLD and debugfs. Choose new output paths.

    python3 -IB "$BOOT/h4-media-profile.py" "$H4_SYSTEM_IMG" "$AOSP" "$OUTPUT/media256.so"
    python3 -IB "$BOOT/test-h4-media-profile.py" "$AOSP" "$OUTPUT/media256.so" "$OUTPUT/replay256"

On the ARM64 Linux host, run ./replay256 and require exit status zero.
This fixture executes the exact linked call and 16-byte C++ helper for
four domains and four combinations of explicit profile fields. A counting
function stands in for the profile handler. The fixture checks arguments
and the default flag. It cannot validate the actual service.

For the guest run, prepend --media-profile /absolute/path/to/media256.so
to the combined Clock canvas, audio wake, PCM and display-cycle command.
Keep --record between --clock-canvas APK and --audio-wake DIR to capture
the nine post-wake gestures. For example, from the prepared VM workspace:

    bash "$BOOT/run-h4-reduced-motion.sh" --media-profile "$OUTPUT/media256.so" \
        --clock-canvas "$CLOCK_APK" --record --audio-wake "$WAKE" --pcm "$PCM" \
        "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS_APPS" "$TOUCH" classic \
        "$POWER_MODULE" --display-cycle "$CAMERA_DIR"

This optional experiment compiles one configure helper and links it
into the exact H4 libstagefright layout. It retains the existing picture
profile handler and skips the default only for audio. It checks the
original library, call, domain field references, available alignment
space, linked instructions, output library and staged image hashes.
The build ID changes. The 16 KiB page layout, permissions and library
label stay intact. Only the disposable system copy receives the library.
Use the source patch for a full AOSP rebuild. Other layouts are rejected.

The guest observer requires ordered Vorbis creation and buffer binding
in the same UID and PID between the PCM probe and the SoundPool result.
A missing picture service fails the check unless a separate process has
a matching HEVC creation followed by the warning immediately before
its HEVC buffer binding. The JSON report counts those video warnings
separately. These checks cover only the retained log entries.

### Trace and test H4 Vorbis capabilities

Run the combined command above with --codec-trace before --media-profile
to retain the output usage request while logging its index and return
status in CCodecBufferChannel. The status is the client's return value
from config(). In the paired C2 headers, status 6 means C2_BAD_INDEX.
The diagnostic still submits the unsupported request.

Build the alternative on Linux using the same original system and AOSP
tree. Run the paired source test in a new directory.

    python3 -IB "$BOOT/h4-codec-usage.py" "$H4_SYSTEM_IMG" "$AOSP" "$OUTPUT/codec260.so"
    python3 -IB "$BOOT/test-h4-codec-usage.py" "$AOSP" "$OUTPUT/codec-cases"
    (cd "$OUTPUT/codec-cases" && g++ -std=c++17 -O2 -Wall -Werror test-h4-codec-usage.cpp -o check && ./check)

The fixture applies h4-vorbis-capabilities.patch to scratch source
files and compares its decision method with the VM helper under 128
combinations. It exercises advertised, absent and unknown capabilities
for several components. Repeat on ARM64 Linux with the same fixture
directory. A full Android rebuild would use the source patch in the
paired AOSP tree. The fixture does not compile that entire tree.

For the ARM64 guest, supply --codec-guard "$OUTPUT/codec260.so" before
--media-profile instead of --codec-trace. The runner checks the original
library hash, replacement and final system copy. Neither mode modifies
the original disk. Omit both options to return to the previous profile.

The optional VM build compiles h4-codec-usage.cpp and links the adapter
from h4-codec-calls.inc for this single libsfplugin_ccodec build. The
paired initialize() stores the reflector only after querySupportedParams
succeeds. The adapter reads the same descriptors under the existing
configuration lock, using the exact Vorbis component name and a bounded
numeric instance ID. It retains the two original calls on unknown or
advertised capabilities. On this internal start path the low bit still
carries buffer binding. An upper-bit marker carries the output decision
to the non-surface path. The surface path stays intact. The software
Vorbis decoder already asks for CPU read/write access in fetchLinearBlock.

The guard reports unadvertised output usage and resource requests. The
observer requires the usage decision in the playback probe plus a
resource decision, positive Vorbis configuration, successful SoundPool
decoding and no retained component interface or media server resource
errors. The counters describe log entries and can miss entries that
cross noncontiguous pages. They are independent of boot deadlines.

### Test H4 video configuration with the audio changes

The combined pair checks the software HEVC decoder's advertised parameters
before requesting optional resources. It keeps HEVC buffer usage negotiation
intact. The default TV picture profile is skipped for audio and for video
configured without a surface and with zero flags. Explicit profile IDs and
handles still reach the original handler. Video with a surface or any flags,
including detached-surface mode, keeps the previous behavior.

Build the pair and test the exact linked MediaCodec call on Linux.

    python3 -IB "$BOOT/h4-video-codecs.py" "$H4_SYSTEM_IMG" "$AOSP" "$OUTPUT/video"
    python3 -IB "$BOOT/test-h4-media-profile.py" "$AOSP" "$OUTPUT/video/media.so" "$OUTPUT/replay-video"

Run ./replay-video on ARM64 Linux and require exit zero. It checks 512
combinations of domains, explicit fields, flags and surface presence. Its
handler records the arguments in place of IPC. For source tests use the
following commands with new paths.

    python3 -IB "$BOOT/test-h4-picture-profile.py" --video "$AOSP" "$OUTPUT/profile-video"
    python3 -IB "$BOOT/test-h4-codec-usage.py" --video "$AOSP" "$OUTPUT/cases-video"
    (cd "$OUTPUT/cases-video" && g++ -std=c++17 -Wall -Werror -O2 test-h4-codec-usage.cpp -o check && ./check)

The two h4-video-*.patch files apply to the original paired AOSP tree.
They include the audio changes. Apply each once on fresh sources. The
isolated tests only extract the decision code and use a service counter.

Use --video-codecs "$OUTPUT/video" directly before --clock-canvas in
the combined command. This option replaces --codec-guard and --media-profile.
The runner verifies both libraries and the two staged system digests.
The observer requires the same Vorbis and PCM checks, an ordered HEVC
creation, binding, ByteBuffer choice and resource decision in the same
process, and no retained missing picture service or resource errors.
The resource check searches complete logd records by message across
process names, including FuseDaemon. It cannot exclude records that
were lost or split across noncontiguous pages. This tests decoder
configuration only. Decoded video pixels and physical acceleration need
separate checks.

### Decode a short HEVC sample in the guest

The optional H4VideoProbe test uses Android MediaCodec with the software
HEVC decoder, no surface, default flags and flexible 4:2:0 output.
Build with the matching SDK 36, JDK 21 and bundled D8. Independently
check the Java samples on a host with FFmpeg.

    bash "$BOOT/build-h4-video-probe.sh" "$AOSP" "$OUTPUT/h4-video.dex"
    python3 -IB "$BOOT/test-h4-video-reference.py"

Prepend --decode-hevc "$OUTPUT/h4-video.dex" to the --video-codecs
command. Staging verifies the DEX hash and uses the same shell context
as the silent audio test. The probe starts 65 seconds after Android's
boot-complete signal, outside the 30 second startup measurement.
No internet connection or external video is needed.

The three 64x64 IDR pictures are original constant-color test frames
encoded with libx265, preset ultrafast, keyint 20, QP 4, no B frames and
no information SEI. Their shared VPS/SPS/PPS are supplied in csd-0.
The probe checks every sample using the Android plane strides, with
Y values 32, 128 and 224 in order, Cb 96 and Cr 160. Presentation
timestamps start at 1,000,000 microseconds and advance by 40,000.
The check requires an end-of-stream buffer, return from the Java
release call and matching software codec logs in the probe process.
This AOSP build releases MediaCodec asynchronously. The shell probe
captures its one new MediaCodec_looper thread, calls release and waits
up to three seconds for that thread to exit. The JNI handler stops it
on kWhatAsyncReleaseComplete. The deadline applies only to the media
test, well after startup. Never stop the Android thread manually.

Use the rebuilt DEX. Old logs still report their pixel results without
the new looper evidence. The stricter observer requires a matching
software service record and checks all retained Codec2Client entries
from the probe process, including those after the Java result. A release
failure or error from that process fails the check. This does not detect
lost records or prove that every native allocation has been freed.
The independent system HEVC configuration and audio checks remain required.
This covers pixel accuracy for three intra frames. It does not measure
sustained frame rate, screen presentation, GPU decoding or inter frames.

### Allow CPU-only YV12 in the disposable H4 decoder test

The original H4 ADBE backend accepts RGB display buffers. Codec2 also
needs a linear YV12 buffer for software HEVC output. Build the opt-in
allocator from the pinned fixed pair with the same AOSP tree. Use a new
private output directory. The builder checks both images, exports,
dependencies and 16 KiB load alignment.

    bash "$BOOT/build-pvr-vendor.sh" "$AOSP" "$FIXED_PAIR" "$OUTPUT/yv12" --adbe-yv12

Start the combined invocation above with these arguments in order,
then continue with --clock-canvas and the remaining H4 options.

    --yv12 "$OUTPUT/yv12/libminigbm_gralloc.so" --decode-hevc "$OUTPUT/h4-video.dex" --video-codecs "$OUTPUT/video"

The guest stager checks the source and replacement hashes, reads the
new bytes and SELinux label back and verifies the other protected
files. This option adds only a linear software read/write format.
YV12 stays unavailable for scanout, hardware video and GPU rendering.
Omit --yv12 to reproduce the original allocator. Keep both original
images unchanged. The preview is simulated by a VKMS module.

The VM log reader also handles a display event with its payload at
the beginning of a noncontiguous 16 KiB page. It requires a unique
header at a page end, a compatible following header, and a separate
ActivityTaskManager record matching the component, measured duration,
thread and time window. The observed Home timestamp still comes from
the live monitor. No timestamp is backdated from a recovered record.

### Identify H4 format queries and allocation requests

The optional --adbe-formats build adds the AIDL allocator executable to
the --adbe-yv12 output. Use the same private fixed Android pair and
paired AOSP checkout in a fresh output directory. This uses the bundled
aidl, hidl-gen and Android Clang. The sourced build-h4-allocator.sh
helper shares the allocator compiler flags and linker inputs.

    bash "$BOOT/build-pvr-vendor.sh" "$AOSP" "$FIXED_PAIR" "$OUTPUT/formats" --adbe-formats
    (cd "$OUTPUT/formats" && sha256sum -c SHA256SUMS)

Use these options in order before --decode-hevc in the combined test.

    --format-service "$OUTPUT/formats/allocator" --yv12 "$OUTPUT/formats/libminigbm_gralloc.so"

The builder checks the pinned incoming executable, inherited dependencies,
new converter import and its export, and 16 KiB ELF alignment. The VM
checks the old and new digests, mode 0755, UID 0, GID 2000 and original
SELinux label on the disposable copy. The base H4 images remain unchanged.

For single-layer 10-bit RGBA and P210 queries with no minigbm mapping,
isSupported returns false using the same format converter as Gralloc4.
These queries produce informational records with format and dimensions.
The two allocation entry points log their own requests and still run
normal descriptor validation. No new display or HDR capability is advertised.

In a separate shell after the Camera2 launcher returns and before VM
exit, run the optional strict check on the directory printed as Private guest.

    python3 -IB "$BOOT/audit-h4-gralloc.py" --queries-only "$GUEST"

This requires at least one negative capability response for each format,
no retained allocation attempts for either, no malformed probe records,
and no unexpected allocator warnings or errors at the scanned tags.
The report separates counts by API and size. A missing or damaged record
can make the evidence incomplete. Keep the JSON with the guest log.
Use the command below for older services or to inspect other results.

### Check VM graphics allocation diagnostics

Use the live private guest directory after Camera2 returns to Home.
Run before the VM exits. The report counts retained service descriptor
rejections, incomplete or unfamiliar format names and errors at three
client tags. Android's isSupported and allocate paths share a descriptor
converter. The service message alone cannot distinguish the callers.
Missing records do not prove that a format works.

    python3 -IB "$BOOT/audit-h4-gralloc.py" "$GUEST"

### Check the H4 virtual CPU policy and Android monitor

The optional fixed policy test is for a four-core Pi KVM host with one
shared cpufreq-dt policy, performance governor and working time_in_state.
It reads the active Linux frequency policy and does not write any host
setting. Power and thermal controls remain with the host. Readings describe
the host policy. They cannot establish an iPad clock or instantaneous
silicon frequency.

    bash "$BOOT/build-vm-touch.sh" "$CANDIDATE" "$SAVED_BUILD" "$AOSP" "$NEW_OUTPUT" --freq

Transfer the private module to the KVM host, then insert the following
option immediately before --dropbox in the combined input test below.

    --frequency "$NEW_OUTPUT/module/j72t-vm-freq.ko"

The VM checks the module digest and passes the host policy in its temporary
device tree. The driver requires the J72t, dummy-virt and VM touch markers,
two present vCPUs and an explicit frequency. Its single operating point
lets Linux account for CPU residency. The test fails if the host transition
counter changes, lower frequencies accrue time or residency does not cover
the run. The final guest check also requires CPU monitor boot completion
in the Android process that launched SystemUI. Omit --frequency and its
argument to restore the no-policy guest. Use audit-h4-dropbox.py only in
that control guest since it specifically requires a CPU startup failure.

The display cycle now takes a Camera2 log sample when the drawer returns,
then checks it against a second sample after navigation. A single sample
must include both the app launch and no-device event in the right order.
ActivityManager's app UID and PID must match the event. A contradictory
record, crash or ANR in either sample fails the run.

### Test USB input labels and early error reporting on the H4 VM

Use the same original inputs as the dual H4 build and wakeup policy
below. Choose new empty output paths. The USB variant retains suspend
statistics and labels exactly two QEMU HID country files. The guest
policy grants system_server open, read and getattr on their dedicated
type. It retains enforcing mode. The kernel records registration and
reads only on this QEMU profile.

    bash "$BOOT/build-h4-panel.sh" --vm-input "$BASE" "$ORIGINAL_SERVICE" "$NEW_OUTPUT"
    python3 -IB "$BOOT/h4-wakeup-policy.py" --vm-input "$SERVICE_POLICY" "$QEMU_AARCH64" "$LINKER64" "$BIONIC_LIB64" "$NEW_POLICY"
    python3 -IB "$BOOT/h4-audio-wake.py" --dropbox "$H4_SYSTEM_IMG" "$AOSP" "$NEW_SERVICES"

The last command optionally rebuilds the five ARM64 services files from
the original H4 system. ActivityManager normally skips an error report
if DropBox is absent. An attempted lookup before publication can raise
another error through the same reporting path. The optional guard first
calls ServiceManager.checkService and logs a warning if unavailable.
Early submissions are skipped, with no retry. The initial error stays
in logd. When available, the original submission code runs. This leaves
the guest's missing CPU frequency statistics unresolved.

Copy the new Image.gz, compiled.input and optional services folder to
the ARM64 VM host. For the full display-cycle test, keep the existing
audio wake and codec inputs. Insert these options before --format-service
on the run-h4-reduced-motion.sh command.

    --dropbox "$NEW_SERVICES" --wake-policy "$NEW_POLICY/compiled.input" --scheduler "$NEW_OUTPUT/build/arch/arm64/boot/Image.gz"

Omit --dropbox and its directory for the input-only test. To revert,
omit all three pairs. The wrapper checks the original package and stages
changes only in its temporary guest. During the recorded tour, use
the private guest directory printed in guest.log for these checks.

    python3 -IB "$BOOT/audit-h4-hid.py" "$GUEST_DIR"
    python3 -IB "$BOOT/audit-h4-dropbox.py" "$GUEST_DIR"

Run the second audit only with the guard and after the display pacing
check. It needs the original CPU monitor error, a readiness warning,
the service startup markers and a later enabled submission. Retained
records can disappear. A missing record makes the evidence incomplete.
These files are VM test inputs and must never be flashed to an iPad.

### Test Android process placement on the dual H4 VM

Build a separate private variant with the same inputs as the dual timer.
The pinned Orchard source stays unmodified. Keep the original package,
and use this alternative kernel only in the disposable QEMU guest.

    bash "$BOOT/build-h4-panel.sh" --vm-scheduling "$BASE" "$ORIGINAL_SERVICE" "$NEW_OUTPUT"

Copy `$NEW_OUTPUT/build/arch/arm64/boot/Image.gz` to the VM host as
`$PRIVATE_KERNEL`. The current compressed digest is
`aee29c8d811224a75d48012c44c612913eb46d6dc6292eb7751ed787a4db6973`.
Use the wakeup policy below with this build. The original scheduler-only
kernel `6cc665d2b00e6a77dd1daa7b6195aad537031289bc7875387ec4994f2ea415c7`
still accepts just `--scheduler "$PRIVATE_KERNEL"` before `--format-service`.
Omit both new options to revert. The wrapper always verifies the original
package before changing the disposable guest.

#### Wakeup sources and Android suspend statistics

Use the private split policy directory from the service build. This runs
the paired ARM64 Android compiler twice. The first compilation must
reproduce the packaged policy exactly. The second adds exactly four sysfs
labels for the measured VM paths and must match the reviewed binary hash.

    python3 -IB "$BOOT/h4-wakeup-policy.py" "$SERVICE_POLICY" "$QEMU_AARCH64" "$LINKER64" "$BIONIC_LIB64" "$NEW_POLICY"

Copy `$NEW_POLICY/compiled.wake` to the guest host as `$WAKE_POLICY`.
Prepend these arguments to the recorded format-service and display-cycle run.

    --wake-policy "$WAKE_POLICY" --scheduler "$PRIVATE_KERNEL"

The guest builder verifies both original policy files, changes only the
VM copies, checks the new digests and reads back the data and file labels.
The four paths use Android's existing sysfs_wakeup type. No allow rule
is added. Keep the policy and kernel private. Never install them on a tablet.

In another shell, set GUEST_LOG to the runner's guest log and GUEST to the
directory after Private guest. As soon as the log contains
`VM classic Z2 swipe verified`, run this alongside the placement audit.

    python3 -IB "$BOOT/audit-h4-wakeup.py" --sleep "$GUEST" "$GUEST_LOG"

Keep the reader open through the Camera2 return. It preserves early kernel
records in memory before they wrap. It checks the paths, Android process
identity, all five name callbacks and both statistics reads. The guest-only
sysfs attributes expose a measured time pair and Linux's first reported
wake IRQ. An unavailable IRQ remains unknown and fails the positive check.
The sleep duration must agree within 5 ms with the separate backlight clocks.
The statistics interface requires the VM display-cycle property. For the
labels-only control kernel `5cd0c1de28efa01db3d69b5c7b6a2bd1f40b697a82b6676950b8d032ee008545`
omit `--sleep`. That control does not implement the statistics interface.

#### Process placement

[Android's v1 write path](https://android.googlesource.com/kernel/common/+/refs/heads/android16-6.12/kernel/cgroup/cgroup-v1.c)
checks CAP_SYS_NICE for scheduling across UIDs. The experimental path
requires both QEMU and J72t compatible strings, the initial user namespace
and that capability on the writer and the opener. It only extends process
writes to the CPU (optionally with cpuacct), cpuset and blkio roots or
their foreground, background, top-app and restricted children. The thread
path, other controllers, existing UID checks and SELinux policy are unchanged.

Run the following in a second shell when the guest log first reports
`VM classic Z2 swipe verified`. Capture this early because the kernel ring
can overwrite the initial moves before the Camera2 check. Repeat the
aggregate audit without `--placements` after Camera2 to count late errors.

    python3 -IB "$BOOT/audit-h4-scheduling.py" --placements "$GUEST"

The kernel records the first change, exiting target and failure separately
per controller and destination. This is bounded evidence.
The audit requires the same system_server target across the CPU and cpuset
top-app moves, and a matching set across all three background moves.
It fails on retained process-group errors, invalid records or unconfirmed
membership. A zero return with the target absent remains unconfirmed
unless PF_EXITING was observed before the attempted move. Such requests
are reported separately and never count as a successful move. Use the
aggregate report below for earlier kernels.

### Count process-group scheduling errors

While the private VM is running after navigation, use the retained
SystemUI start record to identify the system server and collect
libprocessgroup errors. This reads the guest RAM file without modifying it.

    python3 -IB "$BOOT/audit-h4-scheduling.py" "$GUEST"

Complete permission failures are grouped by target path and by writer.
The root path is shown as /. Generic follow-up messages and incomplete
records have separate counters. A low count alone cannot verify successful
process placement. The logs omit the controller and may lose records.

### Test FP16 client layers in the disposable H4 VM

Android's surfaceless Vulkan query tests three usage bits together
for the FP16 window format. It requests texture sampling, rendering
and compositor access. Minigbm can satisfy this for client composition
without registering FP16 as a display plane. The optional build keeps
the CPU YV12 change and adds a linear eight-byte RGBA half-float pixel
to the render formats. Only texture requests eligible for client
composition lose the scanout bit. The screen still uses 8-bit output.

    bash "$BOOT/build-pvr-vendor.sh" "$AOSP" "$FIXED_PAIR" "$OUTPUT/fp16" --adbe-fp16

Use a new output directory and a Linux host C compiler. The build runs
test-h4-fp16 against the same patched backend and minigbm lookup code.
It checks 1- and 1536-pixel strides, protected and camera usage, hardware
decode, scanout rejection, 8-bit layer behavior and CPU YV12 access.
It never opens a display device. Use the existing H4 video test with
the following allocator options in place of the previous pair.

    --format-service "$OUTPUT/formats/allocator" --yv12 "$OUTPUT/fp16/libminigbm_gralloc.so"

Keep the original source and vendor hashes. Check the guest log for
`VM H4 FP16 client allocator verified` and the normal YV12 confirmation.
The optional library is pinned separately. Use the original YV12 library
to repeat the baseline. Compare HWUI messages across the full tour.
An EGL configuration match alone cannot establish physical display
gamut, HDR support or hardware acceleration.

### Render and verify RGBA8, RGB10_A2 and FP16 in H4

Build both private files against the same AOSP checkout as the FP16
experiment. The layer build includes YV12 and FP16. It adds linear
ABGR2101010 for Android RGBA_1010102 client layers only. The separate
RGBA_10101010 format remains unsupported.

    bash "$BOOT/build-pvr-vendor.sh" "$AOSP" "$FIXED_PAIR" "$OUTPUT/layers" --adbe-layers
    bash "$BOOT/build-h4-video-probe.sh" "$AOSP" "$OUTPUT/layers.dex" --layers

Replace the allocator and HEVC arguments together in the full
run-h4-reduced-motion.sh command. Keep the same format service, video
codec files and remaining options in their previous order.

    --format-service "$OUTPUT/formats/allocator" --yv12 "$OUTPUT/layers/libminigbm_gralloc.so" --decode-layers "$OUTPUT/layers.dex" --video-codecs "$OUTPUT/video"

The disposable vendor copy requires the matching binary hashes.
To undo the experiment, use the original allocator with --decode-hevc
and the earlier DEX in a fresh guest. The test runs as the shell user
after the existing HEVC pixel and codec teardown checks. Each window
must have the exact native visual. The FP16 query selects floating-point
components explicitly. A scissored second clear makes two colors on a
64 by 32 surface. Read back a pixel on each side before swapping, then
acquire the queued frame through ImageReader. Check its HardwareBuffer
format, dimensions, layer count and requested usage bits. The host
requires the three results and final release from the same process as
the HEVC check. Look for egl_windows in report.json.

These windows are offscreen. Reading pixels before the swap and checking
the queued buffer metadata exercises the software graphics path. It does
not measure the contents of a physical panel or an Apple GPU.

### Measure overlapping slow SystemUI frames

Use the private guest path printed by the runner. Run after the direct
shortcuts check while the guest RAM file is present.

    python3 -IB "$BOOT/audit-h4-frames.py" "$GUEST" > "$OUTPUT/frames.json"

This optional report matches Android HWUI timing records to the
SystemUI process identified by ActivityManager and SystemUIBootTiming.
It measures elapsed guest time from intended vsync to completion and
reports overlapping swap and traversal intervals. Each aggregate counts
overlapping time once. The report only covers retained, complete slow
frame records. It cannot establish an average frame rate, the cause
of a scheduling delay or physical input latency. Inspect the individual
phase durations before choosing a performance change.

### Rebuild the J72t display composer for the H4 guest

Use the same private AOSP root and image pair as the allocator test.
Choose new private directories with simple names and no spaces. The
second build reuses the generated allocator headers, libraries and
startup objects. It keeps the ADBE backend, BGRA client target and
headless EDID guards. The candidate reports no display decoration and
zero layer picture profiles for a valid display. It still rejects
invalid displays. It leaves overlay, HDR conversion, metadata and
identification queries alone.

    bash "$BOOT/build-pvr-vendor.sh" "$AOSP" "$PAIR" "$ALLOC" --adbe-formats
    bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$OUT"
    python3 -IB "$BOOT/test-h4-composer.py" "$OUT"

The last check uses a host C++ compiler and simulated display handles.
Test the resulting ARM64 service in a fresh guest using the volume
groups, press feedback, format service and --decode-layers command.
Prepend --composer "$OUT/composer" before --init-log. The runner verifies
the original and replacement digests, label, ownership, permissions
and readback in a disposable vendor copy. Check experimental_composer
and egl_windows in report.json. Leave the shader and trace options
off. Omit --composer to restore the packaged driver on the next run.

For new display-cycle runs, home_commit_after_restore_us measures the
guest VKMS commit relative to the guest brightness callback, using
boottime for both. A frame from the same truncated millisecond cannot
prove ordering. home_ms includes host observation and image validation
from the wake pulse. Older reports without this evidence remain readable.
The camera checkpoint requires a matching start and no-device event.
If the Camera2 UID crosses a guest page boundary the reader requires
corroboration from the binary process start and a unique exact tail
page. A failed identity check still fails the run.

### Test taskbar visibility after wake

The optional launcher experiment targets the existing classic Canvas
VM with the HWC3 candidate. It changes the 250 ms wait in Launcher3
TaskbarLauncherStateController's show branch to zero. It keeps the
existing visibility checks, animation duration and touch feedback.
Build from the original H4 system image with the same AOSP checkout
as the other press feedback tests. Choose a new private output path.

    python3 -IB "$BOOT/h4-press.py" --immediate-taskbar "$SYSTEM" "$AOSP" "$OUT"

Use --composer as above. Replace --press DIR with --immediate-taskbar
"$OUT" in the full classic display-cycle run. Check immediate_taskbar
in report.json. Use --press with the original bundle to revert.
Leave this change out of standard timing series.

For either launcher, start the following optional read-only observer
on the Pi after the guest has entered Android and before the power
button test. Pass the private guest.log printed by the runner.

    taskset -c 0 nice -n 17 python3 -IB "$BOOT/audit-h4-taskbar.py" "$LOG"

The observer samples a five-second window starting at display blank.
It checks the suspend interval, then compares each of the three white
button glyphs with its reference count and verifies the full launcher.
It reports the first matching sampled frame after the brightness
callback. A skipped sequence means some updates were unobserved.
Absent samples are counts of observed frames without bright glyphs.
They cannot establish reachability, continuous absence, or a display
refresh rate. Use the subsequent drawer and Home gestures to test
navigation independently.

### Verify error reporting during the H4 startup test

Use the VM-only observer with the display-cycle composer and immediate
taskbar options above. Build against the saved kernel configuration and
symbol table used for the virtual CPU policy module. Use a fresh output
directory and transfer only the module to the private KVM workspace.

    bash "$BOOT/build-vm-touch.sh" "$CANDIDATE" "$SAVED_BUILD" "$AOSP" "$NEW_OUTPUT" --event

Insert one of these argument groups immediately after --composer EXE.
Keep the remaining combined options including --volume-groups and
--frequency. EVENT_KO is the path to module/j72t-vm-event.ko on the Pi.

    --boot-event "$EVENT_KO" --init-log --immediate-taskbar "$OUT"
    --event-control "$EVENT_KO" --init-log --immediate-taskbar "$OUT"

The first option stages a bounded 50 ms wait for the existing tracefs
enable file before the original write. The second keeps the original
init script. Neither changes SELinux policy. Omit the event option and
its module to drop the observer on the next VM launch. Both experiments
require an initially inactive kernel tracepoint and five consecutive
active samples, taken 200 ms apart. The observer registers no callback.
It measures global activation. It cannot identify the subscriber or
prove delivery of a real kernel error to system_server.

Check bootreceiver_event in the report for lookup or control. A retained
directory denial on the control sets bootreceiver_control_denial. If the
lookup was requested, missing wait evidence, timeouts and observed
denials on that directory fail verification. Check the retained logs
separately for other denials. The kernel log is a finite ring.

The frame audit now reports last_window_ms per slow frame when both
HWUI counters are present. Queue and dequeue are the most recent
native-window durations. They do not partition the whole swap interval.
A zero can mean that HWUI ignored an earlier dequeue. Missing or
ambiguous measurements are null.

### Measure SystemUI startup on the H4 VM

Use a fresh guest for each run. Start from the classic press feedback
command with --volume-groups, --init-log and --decode-layers. For a
scheduler trace prepend --ui-sample before --init-log. While the guest
is still running, after direct shortcuts have been verified, use its
private working directory (the parent of guest.log).

    python3 -IB "$BOOT/audit-h4-ui.py" "$GUEST"
    python3 -IB "$BOOT/audit-h4-frames.py" "$GUEST"

The first audit verifies the SystemUI process and log writers and
selects the longest complete render swap. It sums thread counters
only between consecutive scans inside that swap. Runnable wait is
summed over threads, so it can exceed wall time. The second audit
uses retained frame timings. Do not add overlapping frame times.
Tracing can slow startup. Keep diagnostics separate from timing runs.

To compare software shader compilation without tracing, follow
**Private CPU Vulkan experiment** in two different BUILD directories.
Use --jit 1 --swizzle for the control and --jit 1 --swizzle --ui-codegen
for the experiment. Both use the same queue and color conversion
changes. The experiment changes LLVM target optimization only for the
exact SystemUI process. Other processes retain the control setting.
Run these checks on each linked ARM64 library from the AOSP root.

    for t in 0 1 reverse draw; do
        J72T_BLIT="$t" bash "$BOOT/test-h4-queues.sh" "$BUILD" "$RUNTIME" \
            "$ORIGINAL" "$BUILD/vulkan.pastel.so" || exit 1
    done

Prepend either --ui-control "$CONTROL/vulkan.pastel.so" or
--ui-driver "$EXPERIMENT/vulkan.pastel.so" before --init-log.
The runner accepts only pinned inputs for the selected mode. Check
systemui_driver_control or systemui_fast_codegen in report.json.
Omit both flags for the original software driver. These experiments
do not select a native PowerVR driver or change the tablet image.

### Match SystemUI startup frames to software driver calls

Use the private CPU Vulkan build instructions with a fresh build
directory per variant and the classic press-feedback combined run.
Keep the packaged composer. Choose one row and put its runner option
before --init-log. Use the corresponding vulkan.pastel.so as DRIVER.

| Purpose | Build flags | Runner option |
|---|---|---|
| SystemUI driver timings | --jit 1 --swizzle --ui-timing | --ui-timing DRIVER |
| SystemUI vertex and setup code generation | --jit 1 --swizzle --ui-geometry | --ui-geometry DRIVER |
| Shorter SwiftShader worker polling | --jit 1 --swizzle --short-spin | --short-spin DRIVER |
| Uninstrumented reference | --jit 1 --swizzle | --ui-control DRIVER |

The timing variant uses CLOCK_MONOTONIC for direct comparison with
HWUI. It retains calls taking at least 8 ms in the exact SystemUI
process. It records a fixed label and three times in microseconds.
The runner checks the process, writer UID and ordering, then reports
systemui_driver_calls for the longest complete SystemUI swap in
retained slow frames starting before 30 seconds of guest uptime.

To repeat the read-only analysis before the guest exits, run this on
the KVM host after the initial drawer round trip.

    python3 -IB "$BOOT/audit-h4-ui-driver.py" "$GUEST"

The interval union clips calls to the swap window. It counts nested
and concurrent intervals once. compiler_us covers the optimizer and
JIT entry points. Per-label CPU time includes only calls completely
inside that window. Avoid summing CPU time across nested scopes.
Incomplete records and the threshold can leave work unobserved.
Elapsed time includes scheduling delays and waits. This diagnostic
is excluded from performance comparisons.

The timing build also takes per-thread scheduler snapshots immediately
outside each SystemUI JIT and optimizer call. To audit them in a running
guest with the new timing build, run the following after returning Home.

    python3 -IB "$BOOT/audit-h4-ui-scheduler.py" "$GUEST"

J72UiSched entries include monotonic boundaries, differences in runnable
wait and scheduler timeslice counters from /proc/thread-self/schedstat,
combined snapshot overhead and nice values at both ends. The monitor
pairs these records to the exact J72UiGpu interval, process, UID and
label in the same retained swap. Nice is null when unavailable. Ignore
samples crossing a swap boundary, missing or reversed counters, and
snapshots with over 1 ms of bracketing time. The audit also drops samples
where CPU and queue wait exceed wall time plus the bracket and 1 ms.
It reports totals only for non-overlapping accepted calls. Wall time
minus those two counters is not a direct measurement of lock waits.
The previous pinned timing build still supports the driver audit alone.

The short polling experiment uses the existing --short-spin source change
with the swizzle conversion enabled. It reduces the nominal busy-poll
period for all SwiftShader Marl workers from 1 ms to 50 microseconds.
The same change applies across clients. The runner checks the driver
digest and the ordinary H4 queue and pixel tests. The shortspin marker
identifies the loaded test profile. It does not measure actual spin time.
Use the single-guest report and compare with the --ui-control profile.
Omit the test selector and its argument to use the packaged driver.

The separate geometry build selects LLVM CodeGenOpt::None for local
copies of the target builder for VertexRoutine_ and SetupRoutine only
in SystemUI. It keeps the original IR passes and pixel policy. Both
geometry markers must come from the same SystemUI process. Verify
systemui_geometry_codegen and verified_startup_under_30_seconds in
the resulting report. Remove the driver option to restore the packaged
driver. Neither variant is for a physical device.

### Check press feedback and retain early VM diagnostics

The optional H4 Canvas build replaces the patterned taskbar button
ripple with a rounded selector and the search pill ripple with a
stateful fill. Both include pressed, keyboard focus, mouse hover and
resting states. AOSP Launcher3 still handles the clicks. Only the
disposable guest uses this build. The original launcher bundle remains
required for verifying the exact base image before the final update.

On the x86-64 AOSP build host, give the output an unused path.

    python3 -IB "$BOOT/h4-press.py" "$PACKAGE/pair/system.img" "$AOSP" "$PRESS"

Transfer the three private files in PRESS together. On the KVM host
prepend the following options to the combined command, immediately before
`--volume-groups --frequency`. Set PRESS to the guest test bundle directory
on this host.

    --init-log --press "$PRESS"

Either option can be omitted independently. The first option adds
`log_buf_len=512K printk.devkmsg=on` to the ephemeral QEMU command line.
The observer checks the active log after buffer expansion. This prevents
selecting the stale copy of the early boot banner. The combined check
continues to require init's normal animation exit record before Home.
The unmodified tablet boot arguments and host kernel settings stay intact.

The synthetic BatteryService sampler emits the same timestamped reading
under two log tags. One entire stream must contain all four states.
The other must confirm at least three. Both must agree byte for byte on
overlapping readings, in sequence order. The observer cannot reconstruct
a missing measurement from two incomplete streams. The timing report
includes both retained counts and the four guest uptimes.

### Preload the H4 VM audio curves

For the combined frequency, DropBox, HID and silent PCM trial, put
`--volume-groups` immediately before `--frequency` in the
`run-h4-reduced-motion.sh` command. The option applies to the disposable
vendor copy only. It derives the engine configuration from three pinned
H4 XML files. It preserves the five device curves per original stream,
gives CALL_ASSISTANT the PATCH curves used by the fallback, and supplies
the initial Android 16 ranges before AudioService runs. The HAL still
uses the default product strategies. No speaker calibration is inferred.

This image has twelve spare inodes. To keep its 128 MiB geometry the
power and backlight readers share one file. Init starts each branch
separately with its original groups and schedule. The run checks every
staged payload and SELinux label, the engine digest, parsing of all
fifteen groups before volume setup, eleven effective stream ranges and
step factors, absence of retained invalid curves, and silent playback.
The step factors are 3.5 for voice after aliasing and 1.0 for the rest.
The observer saves relevant HAL, curve and effect messages after the
first drawer round trip and merges them with the final scan. A late
standalone scan can miss the HAL message as the log rotates. For a
read-only check after the PCM result and before guest exit, run

    python3 -IB "$BOOT/audit-h4-volume.py" --groups "$PRIVATE_GUEST"

### Audit retained H4 volume setup

During the combined run, after the audio probe has completed, use the
directory printed as Private guest. The Pi owner can run this read-only
diagnostic until the VM releases its memory file.

    python3 -IB "$BOOT/audit-h4-volume.py" "$PRIVATE_GUEST"

The checker requires the SystemUI process record, eleven expected
system-server volume ranges before playback and the 24,000-frame
silent stereo probe. It rejects a failed native initStreamVolume and
reports retained invalid-curve and effect-move messages before and
after range setup begins. The log may wrap. These counts cannot verify
the physical volume curve, loudness or speaker output.

### Check AudioService startup with the combined H4 VM

The paired Android tree imports android.view.Display. To apply the
source change on a development copy, use h4-audio-wake.patch at the
root of that tree. For the pinned H4 image, use the following alternative
build on x86-64 Linux with debugfs, the paired AOSP prebuilts and over
2 GiB of free space on /dev/shm. The output directory must be new.

    python3 -IB "$BOOT/h4-audio-wake.py" "$H4_SYSTEM_IMG" "$AOSP" "$OUTPUT/wake"

The builder changes one partial wake lock, preserves the original ART
profile entries and verifies five output files. It uses the unmodified
H4 system as input. Transfer the private wake directory to the Pi. Use
the PCM standby module and the Camera2 retry bundle on a disposable VM.

    bash "$BOOT/run-h4-reduced-motion.sh" --audio-wake "$WAKE" --pcm "$PCM" \
        "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$REDUCED/canvas" "$REDUCED/classic" classic \
        "$POWER" --display-cycle "$CAMERA"

The observer requires the AudioService start and end records before
the power service phase 500 callback for the same system server. Missing
timing boundaries or retained invalid-display warnings fail the check.
The RAM scan can miss records. This add-on has no device install step.

### Check primary audio standby in the J72t source

After the J72s ALSA route changes have been applied, run the following
against the paired Android tree. The host test uses scratch copies and
a C++17 compiler. It compiles the actual primary stream methods before
and after the patch with an ALSA test double.

    python3 -IB "$BOOT/test-h4-pcm-standby.py" "$AOSP"
    patch --dry-run --fuzz=0 -p1 -d "$AOSP" < "$BOOT/h4-pcm-standby.patch"

The source patch consults the worker's actual open device list. When
the J72s route persists after standby but its proxies have been closed,
a position request returns NO_INIT. The stream worker then reports an
unknown timestamp. When PCM is active it still asks ALSA and propagates
errors. The code does not add fields to either class.

For this specific prebuilt H4 service, the builder compiles the equivalent
60-byte ARM64 method from h4-pcm-position.cpp using AOSP Clang r547379.
The service digest pins the object layout and the code checks the exact
method digest and the adjusting entry. The rest of the executable is
reused, including the existing ALSA implementation. The APEX is limited
to this disposable VM. For a full source build use h4-pcm-standby.patch
on the paired J72s sources. Do not reuse the pinned method for any
other service.

To verify the ARM64 method separately, build the test on Linux with
a new output path. Copy the resulting file to the Pi and run it there.

    bash "$BOOT/test-h4-pcm-position.sh" "$AOSP" "$NEW_TEST"

The test compares the linked method bytes with the guest method before
export. It checks both entries, inactive routes, empty and cleared
device lists, restart and error propagation using a counting ALSA stub.
A successful ARM64 run exits with code zero.

### Compare taskbar shadow drawing on the packaged launcher

On the x86-64 build host, use the pinned Android 16 tree and a fresh
private destination. The experiment is confined to the AOSP test-signed
Launcher3QuickStep in the bound system image.

    python3 -IB h4-launcher-shadow.py "$PACKAGE/pair/system.img" "$AOSP" "$NEW_BUNDLE"

This reproduces a change from MODE_HARDWARE_WITH_SHADOW to MODE_WITH_SHADOW
inside BaseIconFactory.getWhiteShadowLayer. The experiment updates that
single constant in the digest-pinned DEX, verifies the rebuilt APK and
compiles matching ARM64 speed code. Keep all three files together in a
private directory on the ARM64 KVM host. Leave the original images intact.

    bash repeat-h4-kvm.sh 4 "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" "$NEW_LOG_DIR" --launcher-shadow "$BUNDLE"
    python3 -IB report-h4-apps.py "$NEW_LOG_DIR"/guest-*.log

The first and last guests use the experiment. The middle two use the
original package. The report separates visible Home from the first
matched app drawer. The second time includes the native fault scan,
the initial half-second settling interval, and the test swipe. A late
or absent match remains unmeasured even if a later screenshot passes.
Older logs omit the input clock. They cannot prove a boot-to-drawer time.

With J72T_VM_PACING=trace the disposable guest runs a ten-second atrace
capture during launcher startup using the shell trace group. The report
contains fixed labels and durations for the launcher threads. Wake names
describe the context observed at wakeup. Spans can nest and their
durations must not be added. The timestamps are approximate relative to
the unlock callback. Missing or incomplete trace data cannot exclude a
wait. Instrumented runs stay outside the speed comparison.

### Reuse the launcher scan between builds

Run the following from the local AOSP root with a private cache outside
the repository. The script reads all four Home DEX files, the 45 local
boot class path inputs, the Window Extensions and Sidecar libraries and
the project compatibility library. The framework directory selects which
platform build to compare. The `--users` framework build includes the
display experiment and five UserHandle aliases. For the separate VM test,
use `--probe-home-users` with this build directory and the same four
guest inputs and signed APK as the role trial.

Append `--window` to the scanner command below to compile the optional
J72t window adapter. The corresponding isolated VM option is
`--probe-home-window`. It includes the UserHandle trial changes.
The adapter tracks the default display density through public Android
resources. This tablet has no hinge, so it reports unfolded and emits no
posture changes. Key interception and screenshots remain unsupported.
The adapter does not change the separate DeviceStateManager restriction.
Run `bash "$project/boot/home-compat/test-window.sh"` from the AOSP root
for the host test using simulated Android resources.

Use `--blur` instead of `--window` for the cumulative widget filter
experiment, or `--probe-home-blur` for a separate isolated guest. The
CPU filter uses two alpha-weighted box passes per axis and limits the
two working arrays to 2 MiB combined. Input, output and platform bitmap
allocations are extra. Presets 106 and 121 use a local 24-pixel default.
The launcher's explicit radius overrides it. Run
`bash "$project/boot/home-compat/test-blur.sh"` from the AOSP root to
test the pixel math. This does not exercise Android Bitmap handling,
GPU rendering, the separate View filter API or launcher startup.

```bash
mkdir -p "$private_cache"
bash "$project/boot/home-compat/scan-j72t.sh" "$apk" "$framework_output" \
    "$private_cache" > "$private_cache/scan.json"
```

Each input has a content hash. Repeated runs reuse the unchanged DEX
indexes. The report lists unresolved classes, methods and fields, plus
members belonging to missing classes. It searches parent classes and
interfaces and treats constructors as local. Duplicate classes are
listed separately. For a comparison, save each output with a unique
name and compare the missing lists. Keep raw indexes and reports local.

The scanner checks symbolic references, including optional paths.
The report also joins resolved declarations with the selected build's
`api.csv`. It separates blocked entries, maximum target SDK restrictions
and other non-SDK flags from references that could not be located.
For inherited methods, the declaration and the caller's symbolic
reference may have different owners. These flags describe the build.
They cannot establish runtime access, permission grants, reflection,
service availability or actual execution. Verify framework changes
with a fresh guest boot. A memory snapshot retains the previous Zygote
and loaded boot classes. Keep the recorded crash evidence and cache
across boots and use them to group related fixes before a runtime test.

For caller locations and permissions, run from the same AOSP root using
the matching unmodified VM system image. These commands require the
SDK dexdump binary, Android host aapt2 and debugfs. Use a private output
directory with new filenames.

```bash
umask 077
tools="$project/boot/home-compat"
python3 -B "$tools/trace-references.py" "$apk" "$private_cache/scan.json" \
    "$private_cache" --csv "$private_cache/callers.csv" > "$private_cache/sites.json"
debugfs -R 'cat /system/framework/framework-res.apk' "$vm_system" \
    > "$private_cache/framework-res.apk"
python3 -B "$tools/scan-permissions.py" "$apk" "$private_cache/framework-res.apk" \
    "$private_cache/permissions.csv"
```

The caller index stores the launcher hash, requested class owners,
caller descriptors and instruction counts. It expands if a new scan
includes other owners. A class entry includes instructions on its members,
so adding class and member counts would double count. An empty row means
the parser found no matching instruction. A type can occur only in a
signature, annotation, superclass or data table. Reflection and native
calls are outside this index. The permission comparison covers two
manifests and does not query installed package grants.

The additional static check looks for direct `sem*` methods and `SEM_*` or `sem*`
fields on Android classes. Run the first two checks from the AOSP root
and the last in the private guest output directory.

```bash
members="$project/boot/home-compat/check-members.py"
python3 -B "$members" "$apk" out-j72t/soong/hiddenapi/hiddenapi-flags.csv
python3 -B "$members" "$apk" "$framework_output/api.csv"
python3 -B "$project/boot/check-home-launch.py" observed-logd.txt --performance
```

The list excludes external libraries and reflection. A matching method
signature cannot establish that Android will allow the call or that the
method behaves correctly. Use the startup exception and process ID to
identify a dependency that the launcher actually attempted to use.

### Desktop NVMe startup test

For a desktop NVMe startup test run
`bash test-nvme-vm.sh WORKSPACE TIMER.gz`. WORKSPACE contains candidate/src,
candidate/build, export/{system,vendor}.img and ramdisk-v4/initrd. Its
parent contains aosp. Put qemu-system-aarch64 and cpio on PATH and install
sgdisk, e2fsprogs, dtc tools and kmod. The private workspace must support
sparse files and hard links. Allow several GiB of free space and 2 GiB
of tmpfs for guest RAM. The test creates a synthetic GPT with a smaller
ext4 filesystem inside the matching partition boundaries. It uses seven
QEMU namespaces with snapshot writes, a VM-only PCI module and a fresh
UUID. The startup script comes directly from the pinned v4 initrd. No real
disk or physical Apple controller is used. Inspect the private observed.log
for failures after second-stage init. This test does not exercise recovery.

To compare the retained paired system, append its absolute system.img path
as argument three. Its second-stage init sets up mount namespaces before
property workers start. It also selects /dev/random for the seeder.
For a disposable reference VM, set J72T_REFERENCE_MODULES to the verified
native staging directory vendor/lib/modules, set the kernel and validation
variables used by verify-vendor-drivers.sh and run build-reference-vendor.sh.
Pass that pinned vendor.img as argument four. The VM overlay binds the
selected pair's digests without changing the original export. Keep software
KeyMint and Gatekeeper isolated from real credentials and persistent data.
This test observes 125 seconds. The base checks cover second-stage entry
and mount modes. Check observed.log for APEX, Zygote and service crashes.

Prepend `--vkms` to build and load an external virtual display module
from the matching kernel source. PCI and VKMS are only in the guest overlay.
The optional fourth image can then be the pinned VM-ONLY.txt build from
build-reference-vendor.sh with both J72T_REFERENCE_MODULES and
J72T_VM_SWIFTSHADER=1. Keep this software profile off the iPad.
VKMS supplies a display controller and cannot emulate the Apple GPU.
For this pinned SwiftShader profile the test also requires one start and
zero observed exits for vendor.hwcomposer-3. The VM composer reports
unknown physical dimensions when the display has no pipeline. A composer
pass alone cannot establish that a frame was presented or the launcher ran.

Use `--extended --vkms` before the same four arguments for a 360-second
trial. The extended check requires one start and zero observed exits for
all four tracked services, clean bootanim exit and an init action for
sys.boot_completed=1. Slower hosts may exceed this window. The reader
samples selected logd records from the temporary guest RAM file. Keep
logd.samples and observed-logd.txt private. Records can rotate or cross
guest pages, so missing entries are inconclusive. The logd samples are
diagnostic and do not determine the boot check.

### Orchard kernel with a virtual screen

For the Galaxy Tab style desktop use `--virtio-tablet`. The
[tablet home guide](../j72t-ui-product/tablet-home/README.md) covers the
matching system and vendor copies. The 1024 × 768 virtual panel uses
160 dpi to match the J72t's 2048 × 1536 panel at 320 dpi. Passing the
hardware density to this smaller virtual screen selects the phone layout.

The four-core profiles exercise the virtual board's PSCI implementation.
They use multi-threaded TCG with SVE off, a 512 MiB translation cache,
2 GiB of guest RAM and a ten-minute observation period. Keep at least
4 GiB of shared memory free before starting. The VM holds a temporary
kernel wake lock because this virtual board cannot wake from system
suspend. Android can still turn its screen off. The harness checks for
four online CPUs, unexpected suspend and service restarts. This does
not change the physical board's CPU or power configuration.

* `--virtio-smp` uses the original paired system with the static vendor.
* `--virtio-aot` selects the experimental system from
  `python3 build-fast-ui.py PAIRED_SYSTEM NEW_PRIVATE_DIRECTORY` run from
  the AOSP root using the full path to the script. It precompiles
  Launcher3QuickStep, Settings and SystemUI. This trial restarted
  Android during a Settings test and remains experimental.
* `--virtio-tablet` uses the separate paired tablet images. Its framework
  overlay disables task previews only in this VM. The native build
  retains its normal snapshot and GPU configuration.

To time startup, run `python3 /path/to/boot/observe-vm-boot.py QEMU_PID`
in the same Linux environment as soon as the J72t NVMe VM starts.
The observer only prints milestones. It reads the local virtual board's
boot log and reports seconds from the start of QEMU. Attaching after
an event gives an upper bound for that event.

From the private QEMU run directory, with the launcher visible, run
`python3 /path/to/boot/benchmark-settings.py NEW_PRIVATE_DIRECTORY`.
It sends Meta+I through the QEMU monitor and captures successive frames.
Use the first frame showing a readable Settings list as an upper bound.
Do not count the splash as an open app or count a blank display as a
successful launch. Keep captures and logs private.

For the first visible home screen test, use `--virtio-static` in place of
`--extended --virtio` below. This 780-second guest uses the vendor built
with J72T_VM_SKIP_ANIMATION=1 alongside J72T_VM_SWIFTSHADER=1. It checks
the vendor hash and debug.sf.nobootanimation property and rejects an
unexpected animation start. The display remains interactive. The boot
completion and service stability requirements still apply.

Use `bash test-nvme-vm.sh --extended --virtio WORKSPACE TIMER.gz SYSTEM/system.img VENDOR/vendor.img`
for a 480-second comparison with boot animation enabled. This comparison
showed a logo but timed out before system_server on the first run.
The harness builds eight guest modules in its scratch tree.
It exposes a 1024 by 768 virtual screen, tablet and keyboard. Firmware
and modules for the physical iPad stay unchanged. Keep this software
renderer and the nonsecure reference services off real devices.

During the trial, change to the printed private nvme-vm directory and run
`python3 /absolute/path/to/boot/capture-vm-frame.py screen.png`.
The script connects to control.sock in the working directory and asks
QEMU for the current pixels. Choose a new output name for each frame.
The socket is local and the guest has no network adapter. Keep frames
and guest logs private. Inspect each frame because a Linux console or
inactive display can also produce a valid PNG.

The VirtIO allocator must release primary-node ownership so the composer
can control the display. Rebuild it with build-vm-minigbm.py when reusing
older VM inputs. The vendor builder checks both DRM imports. A successful
boot check does not imply ownership was transferred or a frame was drawn.

For an already assembled two-argument trial, the desktop can do the final step
without transferring the images to the Pi. Run the following with Python 3.11+
from this directory. Use the independently recorded initrd SHA-256 from the
original Pi build. The test uses the local kernel directory containing the
matching NVMe overlay, temporary synthetic images and a libarchive tar reader.

    python3 test-bind-export.py TRIAL KERNEL_DIRECTORY TRUSTED_INITRD_SHA256
    python3 bind-export.py TRIAL TRUSTED_INITRD_SHA256 VERIFIED_EXPORT NEW_OUTPUT

The binder relies on the build pipeline's completed filesystem and UI checks.
It verifies the exported checksums and board, requires the identical init and
storage inputs, then inserts the image digests into the newc archive. If the
init changed, rebuild the trial. The output remains host-only. Keep the image
files in the verified export. The manifest proves consistency, not authenticity.

### Read-only trial checks

Run these from the boot source directory with Python 3.11 or later. The
archive check reads the private startup ZIP directly. The tests use
synthetic files and never open a physical device.

    python3 -B test-ram-boot.py
    python3 -B check-ram-boot.py --archive "$archive"

The archive check verifies the retained kernel and ramdisk digests, the
exported first-stage init and NVMe modules, the exact loop mount options,
both raw ext4 images and the reconstructed volatile templates. The static
device tree is a template with zero-length RAM and NVMe reservations.
Passing the archive check does not make that tree suitable for booting.

On the running J72t Linux system the same checker without `--archive`
reads `linux` and `initrd` in its working directory and the two image files
under `/j72t-android`. Keep `bind-export.py` alongside the checker. Live
mode needs `fdtget`, the kexec utility and read access to the Omarchy
partition superblock. It compares the original boot FDT with the live
device tree, checks the 18 MiB NVMe reservation and verifies the expected
partition layout and filesystem binding. It neither mounts filesystems
nor loads a kernel. The default digests select the archived startup
candidate. Use `--linux-sha256` and `--initrd-sha256` only with independently
recorded digests for a different verified trial.

These are prerequisite checks. They cannot verify the future kernel's
effective device tree, block write protection or physical recovery path.

### Optional software service experiment

For disposable startup testing only, AOSP includes software Gatekeeper and
KeyMint reference packages. They lack hardware isolation. Keep this trial
separate from the base vendor image. Never use real credentials, accounts,
production keys or persistent user data. No install or activation is performed.

With the J72t userdebug build configured and its original images exported,
use the existing AOSP build environment and the same OUT_DIR. Build only the
two intermediate targets so they stay out of the product vendor directory.
From the AOSP root, with project pointing to this repository's ipad5-android16
directory and J72T_WORK set to the AOSP parent directory, run

    targets=()
    for module in com.android.hardware.gatekeeper.nonsecure com.android.hardware.keymint.rust_nonsecure; do
        targets+=("$OUT_DIR/target/product/j72t-port/obj/ETC/${module}_intermediates/$module.apex")
    done
    m -j6 "${targets[@]}"
    bash "$project/build-reference-vendor.sh"

The builder copies the vendor staging directory and uses AOSP build_image
with the existing file list plus the two packages. It verifies the embedded
APEX digests, SELinux labels and filesystem. The reference checker also reads
the service manifests inside those packages. For a reference image pair, run

    python3 -B "$project/check-j72t-services.py" --images "$pair" --reference-out "$OUT_DIR"

This checks each embedded package against the audited APEX and requires
the vendor SELinux label before counting its interfaces. Without the
reference output directory the checker only examines loose VINTF files.
Repeat the image checks and first-stage preparation on this new pair before
binding a separate host-only candidate. Runtime APEX activation, service
registration and Android boot remain unverified.

The intended path uses rdinit to check the live board and a nonzero NVMe HMB,
load both storage modules, check the Linux partition, require a clean filesystem,
set read-only block flags and bind the images to read-only loop devices. The
inspect mode stops after identity checks. It does not exercise loading modules,
mounting, write protection or Android startup.

The first-stage trial uses a fresh 384 MiB ext4 data filesystem on loop2
and a 32 MiB metadata filesystem on loop3. Both use sparse RAM backing.
All changes disappear on reboot. The 432 MiB tmpfs ceiling limits their combined
backing storage, and actual memory use grows with writes. Do not use this
experimental build for real accounts or personal data.

The builder needs Python 3.11+, e2fsprogs, cpio, binutils and fdtget on the Pi.
For a hardware storage test, use the extracted templates and restore-volatile
script alongside pkg/bin/busybox in a private directory on the J72t under
Orchard. Run test-orchard-loop.sh there as root with loops 0–3 and 7 free.
The test uses a private mount namespace and temporary images under /tmp on
tmpfs. It checks synthetic system/vendor markers and real template writes
after remount. It does not run Android init or use the NVMe partition.

Still required before use are validation of the loader's runtime DT fixups,
verification of storage protections, Android first-stage device discovery,
Android access to the temporary filesystems, security providers and a recovery path.
The arguments file contains only the trial-specific additions. It is not a complete
boot configuration. No successful Android boot has been demonstrated.

### Paired USB trial

The J72t trial uses a separate second-stage init. Apply `j72t-init.patch`
with `patch -p1` in a private copy of AOSP system/core before compiling
init_second_stage. Check the hashes of init/init.cpp around this zero-context
patch. The input is 41d2d534a6faf23fa8a00e6eb32ce71996b01ab2f28719b618aab54d94d0ff63
and the result is e6fc99b57c23b5c0a08381ef269b5003657798bc62e279714a376d89f08b3972.
This creates bootstrap namespaces before starting property workers and gives
the main thread a private filesystem context for its later setns call.

Run `bash build-paired-system.sh /private/path/adbkey.pub /path/to/patched/init`
from the Android source tree with the existing J72t userdebug output.
Use the second-stage executable installed at system/bin/init. The ramdisk
first-stage init is a different executable. This produces a separate
system image. Keep the resulting image private. Verify its filesystem, key
label and contents, then bind its new digest to a separate trial ramdisk.
Keep the Pi's private key on the Pi. Authentication stays enabled.

On the Pi, `python3 watch-j72t.py 3-1 --seconds 300` observes the physical
USB port. Confirm the port first. The simulated cases in test-watch-j72t.py
exercise USB identity, transport selection and Android readiness reporting.
The boot report requires API 36, the J72t vendor and platform, Zygote,
SurfaceFlinger, SystemUI, a stopped boot animation and sys.boot_completed.
Launcher3 tracks the launcher process separately. HomeFocused=yes requires
QuickstepLauncher to hold window focus on the primary display while it is
the top focused display. A missing or incomplete dump reports unknown.
Use a screen capture or physical observation to confirm the actual pixels.

Over SSH to the Pi, `bash paired-usb.sh 3-1 shell id` requests userdebug ADB
root on the identified device and checks UID 0. The helper also accepts
`pull` and `push`. Android SELinux and read-only mounts still apply. No SSH
daemon runs inside the Android image.

### Experimental early return

The optional orchard-return.c helper requires an ARM64 static build supporting
16 KiB pages and a private /orchard directory inside the trial initrd.
The directory contains the helper named return, the original uncompressed
Orchard Image, original initrd, original cmdline and SHA256SUMS covering
those four files. Never distribute these device-specific files.
The trial requires nr_cpus=1 for the candidate's spin-table CPU implementation.
The helper loads the return image before the storage checks. An EXIT trap
can request a return only after arming and before exec of Android init.
It cannot handle early kernel failures, hangs or later Android failures.
Loading and unloading the images does not prove a successful round trip.

### Preparing a return trial offline

The private `J72t-Android16-Return-Tools-Private.zip` holds the previously
compiled `timed-v2.gz` and `orchard-return`. It does not contain the
installed Orchard kernel or initrd. Keep the tool archive, the captured
system files and the resulting trial private. These tools never change a
boot menu, issue a reboot or load a kernel.

Use Python 3.11 or later and GNU cpio or libarchive tar for the packaging
test. From the boot source directory, set `archive` to the private
startup ZIP and `tools` to the extracted return tools directory. Set
`reference` to a private folder containing Orchard's published apple-16k
`Image.gz` and `s8003-j72t.dtb` side by side. The test checks their
uncompressed kernel and board tree against the pins in the reader.

    python3 -B test-prepare-return.py --archive "$archive" \
        --timer "$tools/timed-v2.gz" --helper "$tools/orchard-return" \
        --reference "$reference"

The test uses an inert initrd and a synthetic entry, checks the Android
files in the new ramdisk and discards the result. It never reads the tablet.
On Linux, a second test runs the trusted Orchard entry generator under
a temporary root. Point `published` at the original published kernel
directory with its `dtbs` subdirectory and `orchard` at the Orchard checkout.

    python3 -B test-orchard-entry.py --published "$published" \
        --boot-entries "$orchard/boot/initramfs/install/boot-entries"

Before copying any Android images, run `python3 -B prepare-return.py inspect`
on the running J72t Orchard installation with the same access and files as
the capture command below. This checks the installed boot entry, compares
the running tree with the original boot FDT using `libfdt.so.1` and `fdtget`, checks the
18 MiB NVMe reservation and looks for kernel handoff support. Both trees
must use 64-bit addresses and sizes. The active S8003 PCIe controller's
`apple,nvme-hmb` reference must match the non-reusable reservation's
phandle. Check the parser offline with `python3 -B test-j72t-fdt.py
"$reference/s8003-j72t.dtb"` using fdtget and fdtput. This uses simulated
memory ranges on a temporary copy of the published tree. The checker
validates the original FDT before walking its direct children with
libfdt. On the physical tablet, fdtget 1.8.1 stopped listing children
at /chosen and omitted the memory nodes. The offline test cannot
establish which addresses Orchard assigned on the device.
The live inspection emits a
text report and leaves the boot selection unchanged. DFU, iPadOS and the
Pi's own Linux session cannot supply the installed tablet's live state.
The separate archive, image placement and recovery checks still apply.

The `capture` mode of `prepare-return.py` reads the running J72t Orchard
installation. It needs `check-ram-boot.py` and `bind-export.py` alongside
it and read access to the root partition superblock. It checks the board,
kernel release, version banner, 16 KiB pages, partition layout and root
device. This profile assumes the boot partition is `nvme0n1p2`, already
mounted as vfat at `/boot`, and the root partition is `nvme0n1p3`.
It checks the configured partition and the mount table before reading
the entry. It issues no mount command. Stop and investigate if the installed
layout, published kernel or board tree differs from this profile.

The reader compares the running arguments to the entry, verifies the
versioned kernel, initrd and board tree against their module directory
copies and concatenates each listed extra initrd in entry order. It
checks the padding against each original in `/etc/orchard/initrd.d`.
The capture retains the entry and board tree for host checks only.
Older four-file captures cannot establish the entry match and are rejected.
These checks cannot prove which bytes were loaded on a previous boot.

Capture repeats the live memory, NVMe controller and kernel handoff checks
even if inspection previously passed. A failed check produces no ZIP or
digest. Discard any empty file created by shell redirection on failure.
The capture emits a private ZIP on binary stdout and a digest on stderr.
Keep these streams separate and use a fresh private destination on the
host. A missing file or mismatch requires investigation. Do not substitute
the Pi's diagnostic ramdisk or the QEMU kernel.

After capture, the following host command assembles a separate offline
directory. Set `capture` to the ZIP, `pin` to the recorded capture digest
and `trial` to a new path.

    python3 -B prepare-return.py assemble --archive "$archive" \
        --timer "$tools/timed-v2.gz" --helper "$tools/orchard-return" \
        --capture "$capture" --capture-sha256 "$pin" --output "$trial"

For the original pinned startup archive, add `--staged-pair` to the
assembly command to prepare a second, separate trial. The input script
must match the pinned preinit hash. The output looks under
`/j72t-android-stage-<first eight hex digits of the system image SHA-256>`.
This short suffix selects a directory only. Both complete image digests
are still mandatory. The checker derives the same path from the verified
ramdisk and rejects a staged script that differs elsewhere. The assembler
does not copy images, change a boot entry or activate the result.

For a separate host diagnostic build, add `--trace-stage` alongside
`--staged-pair`. This replaces the fixed-index preinit with the pinned
namespace-aware script, retains the full image digest checks, and requests
a foreground framebuffer console. It reports the current stage to the
console and kernel log when available. A display driver that never takes
over the framebuffer can still leave a black panel. Console output does
not provide persistent logs or prove that a physical handoff will work.

The trace profile attempts output-only USB serial before storage discovery.
After the protected mount, an unconfigured link gets a second chance using
Orchard's composite NCM and ACM ordering. A connected reader is preserved.
There is no login service, IP setup or disk export. Run the Pi observer
with `--early` to collect framed stage names. All temporary functions
must be released before Android first-stage init.

Combining `--development --staged-pair --trace-stage` also verifies and
exports the matching Orchard J72t DTB template. It still needs live memory
and device fixups. Test the entry format offline with
`python3 -B test-orchard-android.py READER TRIAL INITRD_SHA256` using a
trusted Orchard tests/boot_reader.py. This uses a synthetic partition
identifier only. A staged directory does not satisfy the installed root
partition contract.

`bash test-staged-nvme.sh TRIAL PAIR PCI_MODULE INITRD_SHA256` uses a
disposable QEMU virt guest with seven synthetic namespaces, an additional
matching PCI host module, a temporary filesystem identity and no network.
Allow at least 6 GiB free in /dev/shm. The observer requires both Android
init stages and the return to Orchard init. This test does not emulate
Apple USB, the physical display or the initial Orchard-to-Android switch.

For a guest-only virtual display use `bash build-vkms-test.sh WORKSPACE SAVED_KERNEL NEW_DIR`.
The saved directory needs the development timer's pinned .config, Image.gz
and Module.symvers. Supply the resulting vkms.ko as the fifth argument
to test-staged-nvme.sh. This leaves the original Android partition files
unchanged. VKMS does not implement the Apple GPU or Vulkan.

The previous physical allocator experiment deliberately reached a missing
Binder device and aborted. It has been removed. The replacement builds
with `J72T_TEST_NO_DRIVER=1 bash build-allocator-init.sh AOSP PAIR NEW_EXECUTABLE`
on Linux with QEMU user mode and private mount namespaces. The no-device
case must exit normally with code 1. The physical script now requires a
pinned executable and expects a successful exit. Do not infer a safe
hardware restart from either offline test.

The assembler checks the archived Android pair and compares the partition
binding before adding the four recovery files and a checksum list. It
leaves the armed marker absent. The running first stage must successfully
load the return image before it can arm the fallback. This output has
no boot entry. Only the staged development trace includes a static template.
A failed or hung handoff can still
require physical recovery.

For an already running J72t Omarchy session, `bash check-orchard-pair.sh`
as root verifies the specific development pair in a private mount namespace.
It needs two free loop devices. It never executes files from the images.
The module and USB script filenames retain the port's j72s naming. Check
the actual vendor properties and controller inside them.

`python3 -B check-ram-boot.py --orchard-ram-status` is a separate
read-only check of the prerequisites in Orchard 0.4.5's
`boot/initramfs/recovery/orchard-warm-restart.c`. Exit 1 indicates active
controllers or modules. The RAM-session helper refuses an active NVMe
controller. Do not unload the installed system's root storage to satisfy
that check. The installed-system restart experiment described in Orchard's
`docs/bring-up/fast-restart.md` was tested on J71t. It does not establish
that this J72t installation supports the same transition.

### Combined vendor experiment

The original development pair lacks the software KeyMint and Gatekeeper
APEX packages. Keep it as a diagnostic input. The separate, offline
`build-tools/merge-orchard-vendor.py BASE_VENDOR DEV_VENDOR NEW_VENDOR`
starts from the security-enabled image, replaces its module set and checks
the resulting filesystem. It needs e2fsprogs and a new private output path.
The inputs are pinned by digest. Rebuilding the filesystem can change its
timestamps and digest. Never substitute a new digest without revalidation.

`merge-orchard-trial.py STARTUP_TRACE DEV_TRACE STARTUP_ZIP NEW_VENDOR OUTPUT`
combines the two specific private trial directories with the verified pair.
It retains the startup init, templates and recovery, replaces both NVMe
modules, and rebinds the digest manifest and stage path. A different
vendor for the same system gets a separate directory using both prefixes.
Keep the full digests for validation. The original on-device pair must
stay intact. The tool does not install or boot anything.
Use `bash check-orchard-pair.sh --combined` on the running J72t for
read-only verification of the separately staged combined pair.

### Timed kernel and VM fixture

`bash build-timed-kernel.sh /path/to/android16` uses the matching
kernel-android-source and kernel-android-v2 build output in a private
mount namespace. It checks config, release and exported symbol versions
against the original build. The standalone trial kernel requires the
J72t/S8003 compatible strings, one possible CPU and `j72t_return=300`.
It requests a kexec return on an ordinary restart or after approximately
five minutes, even if Android starts successfully. The kernel must still be
running, with an Orchard image already loaded. A failed return, failed
image load, kernel panic, power loss or hardware lockup can require physical
recovery. The timer is experimental and does not change any boot defaults.

For local VM work, use a trusted paired ramdisk and images, GNU cpio,
device-tree-compiler and QEMU for AArch64. Run the following from this
directory in Linux.

    bash run-j72t-vm.sh Image paired-initrd system.img vendor.img new-private-vm-dir vm-surfaceflinger

From the AOSP root, run `python3 /path/to/ipad5-android16/build-vm-surfaceflinger.py /new/private/output`
and use the resulting surfaceflinger executable for the final argument.
The launcher pins the test system, SwiftShader vendor image and VM display
service by SHA-256. The optional seventh argument is the rebuilt
`libandroid_servers.so` described below. Only the private copy receives the
Skia BGRA texture change. The original system image stays untouched.
The VM kernel needs CONFIG_VIRTIO_INPUT=y and CONFIG_GPIO_PL061=y for the
keyboard, absolute pointing device and GPIO power button. The launcher runs
four emulated cores with a shared 512 MiB translation cache. These settings
are specific to QEMU. Monitor input tests do not verify the iPad touchscreen.
The launcher generates a fresh virtual device tree and marks the virtual
GPIO power button as a wake source after checking its Linux key code.
In this ARM virt guest, the private monitor command `system_powerdown`
sends a short GPIO power key press. Use it once after confirming the guest
is asleep. An isolated ARM64 test verified suspend-to-idle, wake and a
subsequent keyboard event. This procedure applies only to this VM.
The trial ramdisk and vendor image share j72t-ui-product/fstab.j72t.
All four loop mounts are first-stage only. The vendor late-fs action runs
mount_all with --late so Android init starts the main and late_start classes.
Check the init log for the nonencrypted event and the installd process.
Neither confirms that a launcher frame was drawn.

Apply `kernel/j72t-drm-fence-names.patch` to the Orchard Android source
before compiling. The patch stores the display driver and timeline names
on the fence so SurfaceFlinger can query them during completion.
The VM kernel needs CONFIG_VIRTIO_MENU, CONFIG_VIRTIO_MMIO,
CONFIG_DRM_VIRTIO_GPU and CONFIG_RTC_DRV_PL031 built in. Keep this separate
from the tablet kernel. Use a QEMU installation with virtio-gpu-device support.
For an unpacked Ubuntu x86-64 QEMU installation, put its `usr/bin` on
`PATH` and its `usr/lib/x86_64-linux-gnu` on `LD_LIBRARY_PATH` for the
launcher process. The launcher detects the display module alongside this
binary in `usr/lib/x86_64-linux-gnu/qemu`. It respects an explicit
`QEMU_MODULE_DIR` and checks the device before staging a boot. A stage-only
run skips the QEMU check.

The VM uses a 6 GiB ARM64 virt machine, a 1536 × 2048 portrait VirtIO
display and a temporary backing directory. The guest needs room for both
the initial archive and the unpacked images. For software Vulkan, build the
ARM64 vendor variants of `vulkan.pastel` and
`android.hardware.power-service.example` in AOSP. The latter pulls in
`android.hardware.power-V6-ndk`. The retained J72t Ninja graph can build
the service from the AOSP root with

    prebuilts/build-tools/linux-x86/bin/ninja -f out-j72t/combined-j72t_ui.ninja -d keeprsp out-j72t/soong/.intermediates/hardware/interfaces/power/aidl/default/android.hardware.power-service.example/android_vendor_arm64_armv8-a/android.hardware.power-service.example

Run `build-reference-vendor.sh` with `J72T_VM_SWIFTSHADER=1`.
The host builder uses the AOSP example's library list to cross-link the
J72t service. It excludes all example objects. A full product build uses
the board's Android.bp. Both profiles now supply IPower/default to Android
16 HintManagerService. The service advertises no optional boosts, modes
or headroom measurements. Clock and charging policies stay in the kernel.
For an isolated test of the service, run
`bash "$project/build-j72t-power.sh" --test /path/to/new-probe` in the AOSP
root. Run the resulting ARM64 test inside a disposable guest with the matching
Android runtime, vendor power AIDL and common AIDL libraries. It checks the
local Binder interface and a SupportInfo parcel round trip. It cannot verify
registration in the system service manager or control charging.

Use `bash "$project/build-j72t-power.sh" --lights --test /path/to/new-probe`
to exercise the lights interface in a QEMU guest with the light V2 AIDL library.
The test refuses physical hardware. Missing backlight support and invalid IDs
must return the exception handled by Android's LightsService. Physical panel
brightness still requires a tablet test.

The vendor image builder uses the retained vendor build date for ext4
timestamps, including the label updates. Repack the same inputs twice and
compare the image hashes before changing the pinned VM image.

The zram fstab uses LF endings and skips the removed max_comp_streams sysfs setting.
Label only /dev/block/zram0 as swap_block_device for Android's mkswap.
Check the guest's /proc/swaps before assuming compressed RAM is active.

### Memory pressure detection

For the dedicated J72t Android 16 source tree, apply `boot/j72t-psi.patch`
in `frameworks/base` before rebuilding `libandroid_servers` and the system
image. The Orchard kernel requires a two-second pressure window for readers
without CAP_SYS_RESOURCE. The patch doubles the three stall thresholds along
with the window to keep the same stall percentages. It also changes the
pressure level expiry to two seconds. This may delay detection and recovery.
It leaves the separate low-memory killer and kernel permissions unchanged.

With the Android init permissions on `/proc/pressure/memory`, an isolated
ARM64 test using UID 1000 reproduced EINVAL for the original one-second
window. The patched LowMemDetector initializer registered all three
listeners. Verify registration again in the rebuilt system server, then
check event delivery and recovery under controlled memory pressure.

For the retained J72t Android 16 build, the commands below reuse the trusted
Soong object files and linker response files. Run them from the AOSP root
with `project` pointing to this repository's `ipad5-android16` directory.
Choose a new output directory for each command.

    python3 -B "$project/build-j72t-psi.py" "$J72T_WORK/new-psi"
    python3 -B "$project/build-j72t-startup.py" "$J72T_WORK/new-psi/libandroid_servers.so" "$J72T_WORK/new-system" --second-stage /path/to/patched/init

The second command creates a separate device-profile system image. It
requires the retained second-stage executable built with `j72t-init.patch`.
It verifies the executable digest, preserves its init_exec label and
executable mode, and checks the seeder and software Gatekeeper service
mapping against the files exercised in QEMU. The device profile keeps
its own graphics stack and does not add an ADB key. The first-stage
ramdisk still needs separate validation and binding to the new hashes.
The builder matches the retained input by SHA-256, compares the DEX files in each
installed APK with the compiler inputs and checks that the VDEX is unchanged.
It rebuilds just SystemUI, Launcher3QuickStep, TeleService and Settings with
the ART speed filter. Fresh product builds also select LatinIME and DeskClock
through PRODUCT_DEXPREOPT_SPEED_APPS. See the [startup trial](h4-startup619.md)
for the tested ARM64 files and separate module changes. The device-profile image must be paired with
a J72t vendor image that declares android.software.app_widgets. Android
skips AppWidgetService without this feature and Launcher3 crashes while
creating the search widget. Recheck the pair with `check-j72t-ui.py --images`.
The modified system is a development artifact without verified boot.

### Disposable guest settings

The optional `J72T_VM_PROFILE=previews-off` experiment uses the retained
precompiled VM system, the original SwiftShader vendor image, and the
matching SurfaceFlinger. Run from the AOSP root with the same six arguments
as the baseline. Omit the optional PSI library since it is already embedded.
Set `J72T_VM_STAGE_ONLY=1` to verify both final image hashes and stop before
packaging or starting QEMU. The generated VM init checks the new manifest
before setting up read-only loop devices.

The experiment installs three static resource overlays in a separate
VM vendor copy. It requests that Android skip task and activity preview
snapshots, gives the lock screen 180 seconds and sets a 240-second
default idle timeout. This tests a suspected SwiftShader crash during
screen-off rendering. It preserves SELinux enforcement. Verify overlay
activation, screen contents and suspend and resume in the running guest.
The overlay builder rejects the tablet vendor image.

### Recover the guest from the private startup archive

If the earlier precompiled guest system is unavailable, the
`startup-previews-off` profile reuses the compiled apps, second-stage init
and PSI library from the low-RAM tablet system. It has no paired ADB key.
It stages the VM SurfaceFlinger in a separate copy. The resulting system
will have a different digest from the historical paired guest.

This recovery profile also requests a 180-second minimum idle interval
through a fourth VM-only overlay. Android 16 applies the framework
minimum after the window timeout in
[PowerManagerService](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-16.0.0_r1/services/core/java/com/android/server/power/PowerManagerService.java#3314).
Other policies or explicit sleep requests can still turn off the display.
The timeout printed for a window is an input to the calculation. Measure
actual elapsed time in a passive trial before drawing conclusions.

Use Python 3.11+ and Bash for the offline input test. Set `project` to the
absolute path of this source directory's parent and `archive` to the private
`J72t-Android16-Startup-HostOnly.zip`. Check the archive against the ZIP
digest in [the test report](../TEST-RESULTS.md) before extracting.

    python3 -B "$project/boot/test-vm-startup.py" --archive "$archive"

The separate private `J72t-Android16-VM-Inputs-Private.zip` contains the
matching guest kernel, SwiftShader vendor image and VM SurfaceFlinger.
Set `vm_archive` to its absolute path to check the three files against
the expected digests before extraction. The following commands only
verify and extract inputs.

    python3 -B "$project/boot/test-vm-startup.py" --archive "$archive" --vm-archive "$vm_archive"
    inputs=$(mktemp -d)
    unzip -q "$vm_archive" Image vm-vendor.img vm-surfaceflinger -d "$inputs"
    vm_kernel="$inputs/Image"
    vm_vendor="$inputs/vm-vendor.img"
    vm_surfaceflinger="$inputs/vm-surfaceflinger"

The test reads the system directly from the ZIP and generates temporary
init scripts. It never launches a guest. To prepare a separate staging
directory later, use the J72t AOSP root, the VM kernel, the original
SwiftShader vendor image and the VM display executable described above.
Use absolute paths for those three inputs. The hardware kernel and vendor
image inside the ZIP are unsuitable for the VM. Staging builds resource
overlays and requires the Android host tools.

    private=$(mktemp -d)
    unzip -q "$archive" bound/initrd pair/system.img -d "$private"
    J72T_VM_PROFILE=startup-previews-off J72T_VM_STAGE_ONLY=1 \
      bash "$project/boot/run-j72t-vm.sh" "$vm_kernel" "$private/bound/initrd" \
      "$private/pair/system.img" "$vm_vendor" "$private/guest" "$vm_surfaceflinger"

The launcher checks the archived ramdisk before extraction and removes
the NVMe modules, local storage identifier and hardware preinit from the
staged guest. It regenerates the system and vendor hashes after staging.
The original ZIP and extracted inputs stay private. For a later boot use a
new work directory and omit the stage-only flag.

### Audio in the archive VM

The `startup-previews-off` and `home-trial` profiles use silent output and
simulated microphone input. The QEMU kernel has no virtual sound card.
The J72s HAL recognizes the physical speaker and microphone by address
and tries to find the iPad's ALSA endpoints before it checks its
simulation properties. In a copy of the pinned VM vendor image,
`stage-vm-audio.py` changes just these two addresses to `qemu-speaker`
and `qemu-mic`. The launcher passes the corresponding tinyalsa boot
properties. The overlays and image manifest are generated after the edit.
Baseline, `previews-off` and physical tablet inputs remain unchanged.

During a trial, inspect the watcher for `audio-route-error` and
`audio-port-error`. Confirm the primary stream opens and the repeated
audio-port failures stop. This path cannot test speaker sound or
microphone capture on the tablet.

### Optional home screen trial

Select `J72T_VM_PROFILE=home-trial` in the archive workflow to change one
additional resource in the disposable VM vendor image. It requests
`config_disableLockscreenByDefault=true` for a fresh Android user without a
credential. The purpose is to distinguish a normal lock screen covering
the launcher from a launcher that never draws. The standard Android
[credential check](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-16.0.0_r1/core/java/com/android/internal/widget/LockPatternUtils.java#750)
remains in effect. This profile uses the pinned unpaired ramdisk with
empty volatile user storage, the pinned QEMU kernel and no host disks.
Never transfer this VM vendor image to a tablet.

By default `home-trial` also installs `QEMU_Virtio_Tablet.idc` in the VM's
vendor copy to request absolute single-touch input. Android otherwise
interprets the emulated tablet as a relative pointer. Use
`J72T_VM_TABLET=0` to repeat the first keyboard trial or to compare the
lock screen with `startup-previews-off` under the same pointer mapping.
The physical touchscreen has a separate configuration file. Check the
InputReader log for the mode of the QEMU device after display activation.
Verify the target app actually opens after a tap. For keyboard testing,
Meta+I should launch Settings and Meta+H should return to Home.

### Experimental VirtIO display wake

The initial Home trial lost the QEMU display after a screen timeout
despite an Android wake event. To try atomic display power transitions
with a fresh guest, use a trusted local AOSP tree with the retained
composer link response file. Set `project` and the input paths as for the
archive trial. Run from the AOSP root.

```sh
work=$(mktemp -d)
J72T_VM_ATOMIC_WAKE=1 python3 -B "$project/build-vm-composer.py" "$work/atomic"
J72T_VM_PROFILE=home-trial \
J72T_VM_WAKE_BINARY="$work/atomic/android.hardware.composer.hwc3-service.drm" \
  bash "$project/boot/run-j72t-vm.sh" "$vm_kernel" "$private/bound/initrd" \
  "$private/pair/system.img" "$vm_vendor" "$work/guest" "$vm_surfaceflinger"
```

This uses private copies of three composer source files. On the
`virtio_gpu` path it clears the primary plane on blank and submits the
current mode with the active state on wake. The change is opt-in.
Omit `J72T_VM_WAKE_BINARY` for the archived composer. Verify both the
Android power events and a responsive screen after wake. A successful
atomic commit alone cannot prove the guest is displaying frames.

### VirtIO resource restore and absolute touch tests

Use a copy of the VM kernel build directory, the same Android-patched
Orchard 7.3.0-rc1 source, and Clang r547379. Keep the original VM
`Image` and its private archive. The script checks the exact configuration
from the archived kernel and the original VirtIO KMS source. It uses
Clang's virtual filesystem overlay for one object. The source file on disk
stays unchanged. The test uses the driver's 2D object restore path on
normal suspend with the MMIO transport. No tablet GPU code uses this path.

```sh
"$src/scripts/extract-ikconfig" "$vm_kernel" > "$vm_build/.config"
bash "$project/boot/build-vm-resume.sh" "$src" "$vm_build"
J72T_VM_PROFILE=home-trial J72T_VM_QMP=1 \
J72T_VM_FRESH_DATA=1 \
J72T_VM_RESUME_IMAGE="$vm_build/arch/arm64/boot/Image" \
J72T_VM_WAKE_BINARY="$work/atomic/android.hardware.composer.hwc3-service.drm" \
  bash "$project/boot/run-j72t-vm.sh" "$vm_kernel" "$private/bound/initrd" \
  "$private/pair/system.img" "$vm_vendor" "$work/resume" "$vm_surfaceflinger"
```

Only select a locally built, trusted kernel. The launcher checks the
original archive kernel, then checks the candidate's ARM64 header,
marker and embedded configuration. These checks cannot authenticate code.
The optional QMP socket stays inside the private guest directory. Run
`python3 -B "$project/vm/tablet.py"` there between monitor samples to
check the active input device. After inspecting the current screen,
add `--tap X Y` using full-resolution pixels. Multiply both coordinates
by four for a 384 × 512 preview. The command sends absolute positions
and a touch press and release. Confirm the app launch separately.

`J72T_VM_FRESH_DATA=1` generates empty RAM-backed templates for the
disposable guest after verifying its archived ramdisk. The original
templates are retained outside the boot archive in the new trial folder.
The generated data filesystem has 256-byte inodes and ext4 user, group
and project quotas. The launcher never reformats an existing volume.
Omit this flag to reproduce the earlier Gallery storage error.

Compare with `startup-previews-off` in a different fresh directory using
the same four other overlays. Record the keyguard transition, the
QuickstepLauncher display event and frames with usable icons. A launcher
request or a transition away from the lock screen alone is inconclusive.

### VM vendor and rendering requirements

For the VM only, the vendor builder uses the platform security patch date
from the matching AOSP test build for both software KeyMint properties.
It rejects mismatched builds and existing patch metadata. This date does
not certify the iPad firmware or the Orchard kernel.

The VM sets `ro.hw_timeout_multiplier=12` for slow ARM64 emulation. Android
applies this to the default system_server watchdog deadline. A longer
deadline can mask a slow startup. Check service timings and the launcher
frame before declaring success. Keep normal deadlines on the tablet.
The VM omits the two Bluetooth feature declarations because it has no
controller. The J72t device profile retains both declarations.
Keep the original
SwiftShader, minigbm and DRM composer linker response files from Ninja
(-d keeprsp). The VM build compiles private copies of these components. The
2D VirtIO driver needs a primary DRM node to create dumb buffers. The
allocator releases DRM master so that the composer can control the screen.
J72T_VM_MINIGBM may point to the resulting library for repeated VM builds.
J72T_VM_COMPOSER may point to the resulting composer executable.
J72T_VM_PASTEL may point to the rebuilt VM vulkan.pastel.so. The unmodified
library lacks the platform BGRA buffer mapping used by this composer.
VirtIO 2D exposes an XRGB8888 primary plane. The VM composer requests a
BGRA client target and ignores alpha only on that fully composited frame.
The VM also defers optional shader cache work until effects are used.
Only the staged VM copy selects SwiftShader through ANGLE and permits
SurfaceFlinger and bootanim to execute JIT code. Keep the VM-ONLY image
offline, off the iPad and free of real accounts or private data.
It exercises Android init, the real framework, SELinux policy and vendor files.
It cannot establish that Apple NVMe, graphics, USB or other hardware works.
The direct VM init script and its kernel arguments are for emulation only.
Use the private QEMU monitor socket android.sock in the output directory for
diagnostics and issue quit to stop the VM. Treat memory dumps as sensitive.

### Test the Tablet321 allocator on the physical J72t

The Orchard allocator probe accepts J72T_TEST_VENDOR=staged-tablet321
with --adbe-buffers. It expects root-owned mode 0700 directory
/j72t-android-stage-7158b701-2e13bba1 containing mode 0400 root-owned
system.img and vendor.img from the verified Tablet321 pair. It verifies
both complete image digests, the allocator digest, J72t device tree and
the Apple ADBE and PowerVR driver bindings before running the isolated
probe. Supplying this option does not stage or install the images.

Use the diagnostic probe built by build-pvr-vendor.sh --adbe-local.
The probe is isolated and its output is not proof of Android display
composition or boot. This Tablet321 runner path has not yet been run
on the physical iPad.

### Experimental PowerVR Android HAL bridge

pvr-icd-hal.c exposes the Android HMI object and delegates instance
entry points to a separately built Mesa 25 PowerVR ICD. It deliberately
does not advertise or add Android hardware-buffer support. It is
experimental and has not been installed in an Android image.

Build in a new private directory with:

    bash build-pvr-icd-hal.sh AOSP NDK_SYSROOT ICD_DIRECTORY NEW_OUTPUT

The supplied ICD directory must contain libvulkan_powervr_mesa.so.
The script checks the ARM64 architecture, HMI object size and 16 KiB
segment alignment. The resulting bridge needs that ICD and its
libpowervr_rogue.so dependency at runtime. The private guest smoke test
in result 516 loaded and opened it and enumerated instance extensions.
It did not create a Vulkan device or render a frame. The physical J72t
kernel and display have not been tested with this experimental build.

### Experimental Android hardware-buffer import path

pvr-ahb-import-experimental.patch applies to the local AOSP Mesa
25.0.0-devel checkout at 1ab807486dbc8cd2a1bb6c10d2ebebc5e545faca.
It is a prototype for importing an Android hardware buffer through the
existing PowerVR DMA-buffer path. It preserves the borrowed descriptor
and retains the buffer until memory is released. Apply only to a separate
source checkout. The patch does not advertise the Android hardware-buffer
extension or complete format, export, dedicated-allocation and
synchronization support.

The Android ARM64 build and the non-Android Linux build compiled.
The Android no-GPU VM test loaded the modified ICD and completed its
instance lifecycle. No test exercised the new buffer-import branch.
The patch also adds the missing Mesa 25 Android BGRA format mapping
using the same format constant present in Mesa's Android stub. Verify
the actual Mesa mapping and usage helpers using:

    bash test-mesa-ahb-mapping.sh MESA25_SOURCE NDK_SYSROOT VULKAN_HEADERS

The test applies the patch to temporary source files. A mapping does
not verify buffer layout or rendering. The patch and libraries must
not be installed on the iPad.

To exercise the actual patched memory allocation functions with a
simulated winsys, run:

    bash test-pvr-ahb-prototype.sh MESA25_SOURCE

The test copies two pinned source files to temporary storage, applies
the experimental patch there and runs under address and undefined
behavior sanitizers. It checks borrowed AHB descriptors, reference
release, FD ownership and error cleanup. It does not emulate a GPU,
validate Android pixel formats or exercise buffer synchronization.

### H4 virtual panel metadata

The optional J72t VM panel uses Orchard's 148 by 197 mm dimensions,
portrait orientation and a 1536 by 2048 mode. Its 60 Hz timing and
EDID are synthetic. The driver advertises the premultiplied blend
operation implemented by VKMS. It does not change physical ADBE.

    bash build-vkms-test.sh "$BASE" "$SAVED" "$NEW" --j72t-h4-panel

On the KVM host put the resulting vkms.ko beside derive-h4-panel.py as
vkms-panel.ko. Keep the original H4 files intact. With the expanded
logging fixture and args from the preparation example above, run

    bash run-h4-reduced-motion.sh --prepare-panel "$LOG_DIGEST" "${args[@]}"
    # Set PANEL_DIGEST to the new digest from preparation.
    bash run-h4-reduced-motion.sh --boot-panel "$PANEL_DIGEST" "${args[@]}"

The derived fixture shares the original disk and kernel. The overlay
builder verifies both driver hashes and replaces one vkms.ko entry.
The observer checks the guest panel marker and matches the UID 1000
AR24 plane preparation PID against init, service manager and Android
properties. This avoids requiring a warning from a quiet composer.
Retained drmhwc warnings or errors fail this profile. The standalone
audit-graphics-services.py accepts --panel before the staging path.
The older profiles still require their original logd evidence.

### Measure the virtual display driver during the Settings tour

Build a separate module with the same source tree, toolchain and saved
kernel used for the panel profile.

    bash build-vkms-test.sh "$BASE" "$SAVED" "$NEW_DIRECTORY" --j72t-h4-panel-timing

Place its vkms.ko beside derive-h4-panel.py as vkms-timing.ko. Keep
the standard panel module in place. For all four preparation stages
and the final --boot-panel run use the recorded six-burst profile
with --native-scan --panel-timing --bound-tablet --six-burst-pcm --record.
To compare compositor timing, optionally put --sf-phase-ms 1 or
--sf-phase-ms 6 immediately before --panel-timing on every command.
Use a new fixture per setting. This writes the corresponding value
in nanoseconds to ro.surface_flinger.vsync_sf_event_phase_offset_ns
only in the temporary VM vendor copy. Init must observe that value
while SurfaceFlinger is running before Home. The default leaves the
property alone. Compare submission intervals, gaps between flips
and submissions, and input latency as well as startup. A property
observation does not establish that a frame met its deadline.

For the optional VM copy experiment use --j72t-h4-prefetch in the
build command instead of --j72t-h4-panel-timing. Install that output
beside the other modules as vkms-prefetch.ko. Add --panel-prefetch
immediately before --panel-timing in each preparation and launch step.
When setting the phase, put --sf-phase-ms 6 before --panel-prefetch.
The variant samples four pixels per loop and prefetches 256 bytes ahead
in the source row. It records scheduling counters around each sample.

For offline replay set J72T_VM_PREFETCH=1 when running audit-h4-tour.py
to require both commits.json and switches.json. The audit matches every
swipe commit including missed previews and separates samples by guest
task switches. Elapsed time can also include guest interrupts and host
vCPU pauses. Zero run delay may mean scheduler accounting was inactive.
The captured preview is a sampled view of the virtual display.

The overlay builder checks the timing module digest. No physical module
is modified or installed.

The driver writes a rolling history of 2048 commits at offset 0xd0000
in the reserved VM preview window. Each entry contains a sequence,
format marker and five boottime stamps. The recorder takes two snapshots
after the tour and saves matching rows in commits.json. To replay, use

    J72T_VM_PANEL_TIMING=1 python3 -IB audit-h4-tour.py --clock-canvas --require-clear "$RECORDING"

The audit matches the preview sequence and timestamp for every sampled
frame between the first and last list changes. Each intervening commit
must be present even if its pixels escaped capture. The display wait
ends when the driver returns from drm_atomic_helper_wait_for_flip_done.
The next submission can overlap this wait. A positive gap includes
all time before the next DRM submission, including application drawing,
composition and scheduling. This trace cannot separate those costs
or measure physical panel latency.

### Read the first Home frame timing

On a bound tablet launch the observer checks the preview sequence
every 4 ms while waiting for a new image. It copies a frame only after
the sequence has advanced to a committed value. The normal coherent
copy check still compares headers before and after reading the plane.
This polling interval describes the host observer. It does not measure
the touch controller, panel refresh or frame throughput.

The initial_home field in the classic shortcut report records distinct
rejected samples before the first swipe. launcher_pending counts frames
without the expected launcher. status_pending counts matching launcher
frames that still have the known bare wallpaper in the status bar.
The counts describe sampled frames and can miss intermediate updates.
elapsed_ms ends at the first suitable sample. duration_ms includes
saving the image and checking the power icon. focus_to_check_ms includes
the native signal scan. check_to_input_ms ends at input injection.
Earlier logs lack the sample breakdown. Their existing timestamps and
under-30-second checks remain usable.

### Build the experimental one-period restart reserve

The VM-only MonoPipe candidate keeps the steady startup ramp and
restores up to 1024 frames of lead after more than three burst times
idle. It pays for at least three quarters of the accepted frames
immediately. The following write uses the normal clock. For a full
4096-frame write at 48 kHz the maximum change is 21.33 ms. The
change is limited to reused routes after 32768 submitted frames.
The steady profile and its acceptance criteria remain unchanged.

    bash build-h4-monopipe.sh --reprime "$AOSP" "$WORK/apex_payload.img" "$ALLOCATOR_BUILD" "$SWIFTSHADER_BUILD" "$WORK/reprime"
    python3 -IB test-h4-monopipe.py "$AOSP"
    python3 -IB build-h4-pcm-apex.py "$AOSP" "$BASE_VENDOR" "$WORK/reprime/h4-audio.apex" "$WORK/reprime/libnbaio_mono.so" "$WORK/output/libalsautilsv2.so"

On the Pi, use a fresh directory for the candidate. Copy the original
active PCM module and probe there with the newly built h4-audio.apex.
The active profile still pins the steady package. The new flag verifies
the candidate digest and requires the same active probe and full stream.
The following Bash sequence uses a new disk and the instrumented driver
described below. Run it with the same KVM and kernel prerequisites as
the active profile. Keep the existing disk available for comparison.

    set -eo pipefail
    args=(--native-scan --bound-tablet --reprime-pcm "$REPRIME/j72t-vm-pcm.ko" "$CODEC" "$RESPONSIVE_VM" "$H4_FILES" "$CANVAS" "$CLASSIC" classic "$CYCLE_MODULE" --display-cycle)
    results=$(mktemp -d "$RESPONSIVE_VM/reprime-XXXXXXXX")
    token=
    for step in boot init-log panel sync; do
        bash run-h4-reduced-motion.sh --prepare-"$step" ${token:+"$token"} "${args[@]}" | tee "$results/$step.log"
        token=$(awk '/^Prepared H4 digest / {print $4}' "$results/$step.log")
        [[ $token =~ ^[0-9a-f]{64}$ ]] || exit 1
    done
    logs=()
    for trial in 1 2; do
        bash run-h4-reduced-motion.sh --boot-panel "$token" "${args[@]}" | tee "$results/runner-$trial.log"
        logs+=("$(sed -n '1s/^Guest log //p' "$results/runner-$trial.log")")
    done
    python3 -IB report-h4-apps.py --prepared-series "${logs[@]}" | tee "$results/series.json"

The report keeps the candidate and baseline series separate. It lists
minimum queued audio at refill, maximum refill gap and an estimate of
the one-second clip's start based on its first stereo marker. These
are virtual audio timings. The 1024-frame limit is the maximum allowed
credit on an eligible write. The timing report cannot establish how
often the writer actually took credit.

The staging scripts participate in the fixture hash. Prepare fresh
digests after this update even for the previous active configuration.
Keep earlier scripts with their own fixtures for historical retests.

### Compare a larger virtual playback buffer

For an independent trial change only --reprime-pcm in the args above
to --six-burst-pcm. Prepare a fresh fixture through all four stages.
This profile uses 24 periods of 1024 frames, with a 12288-frame start
threshold. Both profiles initially queue three 4096-frame writes. The
extra space can hold another 85.33 ms at 48 kHz if the writer uses it.
Compare active_clip_start_ms and minimum_refill_lead_ms separately.
The series report rejects a mixture of the two buffer sizes.

For a failed stream with multiple DMA starts and complete driver records
use the following offline diagnostic.

    python3 -IB report-h4-apps.py --drained-restarts "$GUEST_LOG"

This matches each drained stop to the next DMA start. A gesture label
requires both ends of the millisecond containing the stop to fall
between adjacent samples in that gesture. Both streams use guest
boottime. sample_gap_ms describes sampled display updates and gap_ms
describes audio downtime. Neither proves the cause. An empty result
provides no assurance of healthy playback. Run the full verifier.

### Trace a virtual PCM stop after ALSA has updated its state

Use the same prepared virtual panel inputs and args above. Build the
diagnostic module in a fresh directory and copy the resulting
j72t-vm-pcm.ko to sync-pcm.ko beside the scripts on the VM host.

    bash build-vm-touch.sh "$CANDIDATE" "$SAVED_BUILD" "$AOSP" "$WORK/sync" --pcm-sync
    bash run-h4-reduced-motion.sh --prepare-sync "$PANEL_DIGEST" "${args[@]}"
    # Use the new digest printed by --prepare-sync.
    bash run-h4-reduced-motion.sh --boot-panel "$SYNC_DIGEST" "${args[@]}"

Keep the original --active-pcm input path in args. Preparation checks
the previous digest and replaces only the pinned virtual PCM module
inside the second cpio archive. The derived fixture keeps the same
read-only disk, kernel, panel and Android package. It updates the module
digest in its private preparation log.

The driver measures callbacks delayed by more than one 1024-frame
period and reports peak callback lateness in ns. It reads ALSA state
in sync_stop after cancelling the timer. State 4 indicates XRUN at
synchronization. An XRUN after the final sample and an interruption
during playback have different implications. Compare the driver stop
time with the presentation time and all 128 markers. Android's
underrun count alone cannot establish continuity. The new profile
requires a unique record matching the driver PID and interval.

### Graphics service identity and policy

For prepared panel runs the observer now also follows the Bionic
property tree for init.svc.surfaceflinger. It checks the Android 16
property area header, traverses init, svc and surfaceflinger in order
and verifies the full running record. It requires a clean serial and
a unique stable record within the first 16 KiB page. This check is
specific to the small service status area. It cannot handle a tree
that requires another virtual page. See bionic/libc/system_properties
in the Android source tree for the node and property layouts.

The observer records the byte offset within the area after the first
drawer round trip and verifies the same offset after navigation and
wake. It never saves a guest memory address. The result field
surfaceflinger_property_offset is independent of the existing graphics
log, PID, service state and boot time checks. Older logs without tree
markers retain their original coverage.

An absent Bionic property at the first post-navigation check triggers
one complete read after the independent audio and wake checks. The
observer reports how many copies of the name it saw, how many aligned
to four bytes and how many candidate records crossed a 16 KiB boundary.
The boundary count is diagnostic. It cannot establish whether the
adjacent physical pages belong to the same mapping. No fragments are
joined. The observer rejects conflicting values, unstable records,
a changed PID and missing evidence on the final read. The report
retains graphics_property_retry when the second check succeeds.

    bash check-graphics-transitions.sh TABLET321_PAIR
    J72T_VM_NATIVE_SCAN=1 python3 -IB audit-graphics-services.py /dev/shm/j72t-staged-XXXXXXXX

The first command reads the pinned images with debugfs. Use a Linux
compiler and the libsepol development package with libsepol.a. It
checks the policy mapping metadata and executable xattrs, computes
init transitions and verifies Binder and file descriptor permissions
in the packaged policy. It never loads a policy into the host kernel.

The second command is optional during a private H4 run after Home.
Pass its actual staging directory and build the native scanner first.
The scan reads the RAM file and adds host load, so keep diagnostic
runs separate from uninstrumented timing comparisons. Output is
a map from service name to PID and init boot timestamp in nanoseconds.
It requires consistent first-write Bionic properties and matching
UID 1000 logd records. Missing records are inconclusive because the
guest can discard logs. Neither command reads a live SELinux task
label. A policy transition is a prediction about a particular image.

### Isolated Android Binder graphics check

For a display update test in the private VM, build with
build-pvr-vendor.sh --adbe-local and use all five inputs.

    bash test-android-ipc.sh FIXTURE IMAGE_PAIR PROBE ADBE_BUFFERS IPC_FLIP

Pass gralloc-ipc, adbe-buffers and ipc-flip from the same output.
Keep ipc-preview.py next to the runner. Only ipc-flip changes the
virtual display. Never install it on the tablet. It requires a VM
boot flag, VKMS and the isolated guest credentials. The original
adbe-buffers executable remains registration-only.

The test sets the 1536x2048 mode and requests two page flips with
completion events. The host matches three AR24 buffer IDs and checks
RGB at every fourth pixel in both axes. The guest then enables atomic DRM on the same file,
queries the active plane and discovers FB_ID, IN_FENCE_FD and
OUT_FENCE_PTR. Test-only requests must reject a missing framebuffer
and an invalid fence with EINVAL. A valid test must leave the old
framebuffer active and return no fence.

The timed burst submits 181 nonblocking atomic changes. The client
waits for each output fence, checks successful sync_file status and
passes the signaled fence into the next submission. This exercises
descriptor handoff. To add an unsignaled producer after that burst,
build the separate guest module and pass it as the sixth argument.

    bash build-vm-fence.sh CANDIDATE SAVED_BUILD AOSP NEW_OUTPUT
    bash test-android-ipc.sh FIXTURE IMAGE_PAIR PROBE ADBE_BUFFERS IPC_FLIP NEW_OUTPUT/module/j72t-vm-fence.ko

Use the same pinned development kernel configuration and Module.symvers
as the VM button fixture. Only the isolated guest receives the extra
device-tree compatible string. Keep this module out of native images.
The module creates one software fence per open. The test submits the
next framebuffer with the unsignaled fence and waits 180 ms. Readiness
of the acquire fence, output fence or DRM event during this wait fails
the test. After release, the host verifies the next primary sequence,
the new RGB sample and its guest boot timestamp against the release
request. That interval measures kernel sampling, excluding physical
panel latency. The software fence substitutes for a GPU producer.
Each redraw rewrites all 3145728 pixels of a rotating set of three
buffers. The client verifies each DRM completion cookie, CRTC and
active framebuffer. The host computes throughput from 181 consecutive
completion timestamps spanning 180 intervals. Sequence gaps count
missed refreshes. The result includes CPU pattern generation, mapping
and display updates. It excludes app rendering and Android UI services.

The 350 ms holds surround the timed burst. The observer reads only
headers during the burst and verifies the last pattern after the
expected 181 primary updates. This catches stale output at the end.
The middle frames have event evidence only. The XR24 console can
appear before and after the test.
The preview is taken inside VKMS before physical output. This check
does not exercise hardware composition, panel timing or alpha blending.


On an ARM64 KVM host with the staged NVMe test dependencies, run

    bash test-android-ipc.sh FIXTURE IMAGE_PAIR PROBE

Use the prepared H4 Image and guest.gz directory, tablet321/pair and
the padded Android gralloc-ipc binary from the current --adbe-local build. The runner checks
all four input files and the probe by SHA-256. Allow 3 GiB free in
/dev/shm. Keep ipc-init.sh and ipc-user.c beside the runner. Use an ARM64
C compiler with static libc on the KVM host. The init script runs as
guest PID 1 only.

The guest mounts the images and runtime APEX payload read-only with
journal replay disabled. QEMU uses temporary overlays. A private chroot
uses explicit library paths. The test checks allocator.rc, hwc3-drm.rc
and the system and vendor ueventd rules before running each Android
probe as system (1000), graphics (1003), supplementary drmrpc (1026).
The helper verifies empty capability sets and no_new_privs. The actual
services request SYS_NICE, which these probes do not require. The guest
requires EACCES opening its root-only virtual device before applying
the packaged 0666 mode to that private card. Android does not
generate linkerconfig in this isolated test, so the linker warns about
the missing configuration. This exercises Android Binder RPC over a
socket pair and the virtual DRM driver. It skips framework startup,
service startup by Android init, SELinux integration and physical scanout.

For H4 framebuffer registration add the pinned adbe-buffers binary
from build 385 as the fourth argument. The private guest aliases its
single virtual card0 to the physical probe's card1 path. It checks four
UI imports, three simultaneous full-size XR24 registrations, matching
AR24 registrations on those handles and clean release. Acceptance
requires every expected pitch and size. Registration does not page
flip or measure panel refresh.
