# J72t compositor comparison, trial 614

The default remains threaded SkiaGL. Moving rendering onto SurfaceFlinger's
own thread shortened the time to most target screens but slowed both
Settings swipes. These are individual Raspberry Pi KVM measurements with
two virtual CPUs, 2 GiB RAM, a 1536 × 2048 virtual display and the
[613 experimental VM graphics stack](h4-vm-pitch613.md).
Android used ANGLE and SwiftShader in both cases. The iPad was untouched.

## Fresh Android boots

The 22-action tests ran on separate cold guests. Time starts at QEMU launch
after disk preparation. Android boot-complete, enforcing SELinux and a
matching Home frame were required before input. Both runs returned to
Launcher3 with the same SystemUI process. All six PowerVR pitch cases
passed with simulated GPU memory registration. Neither run retained a
failure in the six checked DRM error categories.

| From launch | Threaded GL | Inline GL |
| --- | ---: | ---: |
| Home visible | 23.233 s | 23.438 s |
| Launcher focus observed | 24.283 s | 24.493 s |
| Drawer visible | 25.373 s | 25.493 s |
| First return Home | 28.912 s | 28.656 s |

The early RenderEngine logs confirmed threaded and inline SkiaGL
respectively. The test measured each target by matching its expected
pixels, separately from Android's activity display messages.

| From synthetic input to target | Threaded GL | Inline GL |
| --- | ---: | ---: |
| First Settings launch | 2276 ms | 1284 ms |
| First Files launch | 2775 ms | 1397 ms |
| Clock shortcut | 1261 ms | 791 ms |
| Median of 22 actions | 1584 ms | 1220 ms |

21 of 22 targets appeared sooner with inline GL. The median fell by 23%.
Only 10 of 22 showed an earlier first visual response. The median time
to that first change was 603 ms with threaded GL and 572 ms with inline GL.
The data does not establish instant touch feedback or long-term reliability.

## Scrolling and video

Two additional cold guests ran the recorded tour. The timed VKMS module
matched guest timestamps and frame numbers across the swipe intervals.

| Metric | Threaded down / up | Inline down / up |
| --- | ---: | ---: |
| Median time between DRM submissions | 49.36 / 49.63 ms | 56.98 / 57.41 ms |
| Median flip return to next submission | 33.21 / 32.88 ms | 47.90 / 46.86 ms |
| Median submission to flip | 16.73 / 16.44 ms | 6.82 / 6.65 ms |
| Captured content changes per guest second | 18.60 / 20.03 | 17.60 / 17.69 |
| Missed previews during motion | 2 / 1 | 0 / 0 |

Inline GL reduced the wait after submission. The longer gap before
submitting the next frame outweighed that gain. Investigate application
drawing and composition within that gap. The virtual driver timing alone
cannot assign the whole gap to one process. Neither profile reached 60 FPS.

The side-by-side video starts at the beginning of the navigation part
of each recording. Corresponding gestures started within 13 ms. Each
side holds its own last captured frame between updates and shows its own
injected input positions. No sampled navigation frame was black. All
2,348 H.264 frames decoded and the desktop copy matched the Pi's SHA-256.

## Direct Vulkan failure

An isolated control changed only the RenderEngine backend setting to
skiavkthreaded in the timed guest and updated its image bindings.
SurfaceFlinger restarted repeatedly. The retained log identified 11
fatal processes in 60 seconds. RenderEngine reported missing external
semaphore SYNC_FD capabilities before aborting. The Vulkan device reported
zero in all three masks required by Android's VulkanInterface.cpp. A
separate short negative run verified the updated decoder against the
actual messages. A capability warning by itself does not prove an abort.
The older unidentified 605 signal remains unresolved.

The offline diagnostic candidate passed the expanded package audit for the
threaded GL and SwiftShader settings, image binding, package signatures,
kernel, device tree, firmware and module dependencies. This result cannot
establish physical PowerVR support or panel output.

## Reproduce with the private VM fixture

Run on Linux with Python 3.11, qemu-img and the verified private 613
overlay directory. Keep its backing files available. The inline builder
reads the pinned source cluster, preserves the ext4 file size, updates
the initramfs bindings and writes a separate overlay in a new directory.
Its output reproduced the tested disk and initramfs byte for byte at the
same backing path. It rejected the 613 control disk. Keep this test
profile out of hardware packages.

    python3 -IB "$BOOT/derive-h4-gl-vm.py" "$VM613" "$VKMS_TIMING_KO" "$NEW"

Use the existing H4 snapshot launcher with the new disk set and guest.gz.
For a control use the 613 disk and the same timed VKMS module without
changing the system properties. Run the navigation observer and the
recording in separate cold guests. Enable J72T_VM_PANEL_TIMING=1 for the
recording and audit each tour before encoding.

    python3 -IB "$BOOT/audit-h4-tour.py" --clock-canvas --require-clear "$GL/tour"
    python3 -IB "$BOOT/audit-h4-tour.py" --clock-canvas --require-clear "$INLINE/tour"
    python3 -IB "$BOOT/render-h4-comparison.py" "$GL/tour" "$INLINE/tour" "$OUT/comparison.mp4"

FFmpeg requires libx264 and libass. Leave guest RAM, screen captures,
personal paths and private boot assets outside the repository.
