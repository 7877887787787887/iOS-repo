# J72t Android 16 VM recording and PowerVR image binding

On January 1, 2027 a fresh two-vCPU, 2 GiB ARM64 KVM guest on the Pi
reached boot-complete with SELinux enforcing. The virtual display was
1536 × 2048. The Android UI used ANGLE and SwiftShader with the default
threaded GL compositor. The physical iPad and its diagnostic archive
were unchanged.

## Recorded run

| Event | Seconds after QEMU launch |
| --- | ---: |
| First sampled display frame | 8.05 |
| Home visible | 24.13 |
| Launcher focus observed | 25.15 |
| First synthetic swipe | 26.85 |
| Drawer visible | 28.05 |

The tour opened Settings, dismissed the first-run taskbar tip, scrolled
in both directions, opened Files and Clock, and returned to a focused
Home with the same SystemUI process. All six retained DRM error counters
were zero. The capture contained 336 navigation samples with nine missed
updates and no black navigation frame. The Settings scrolls showed 20.08
and 19.50 distinct changes per second. The 60 Hz video holds the last
sample between updates. It preserves elapsed time and marks synthetic
touches. See [capture instructions](h4-vm-pitch613.md).

Both local MP4s passed a complete FFmpeg decode and SHA-256 comparison
after transfer. The full file starts at the launch marker. The shorter
file begins at the focused launcher.

| Private recording | Duration | SHA-256 |
| --- | ---: | --- |
| J72t-Android16-VM-615-boot.mp4 | 64.28 s | `91be7830e2d41db459b2343d5e8c6b264d2628224f824abb3dcef567a549a921` |
| J72t-Android16-VM-615-tour.mp4 | 39.13 s | `a9a791b3aae7c082e3a3d58d2ce11f8456fa8c1e60651a1e162539efc1af3877` |

Zygote reported that the LatinIME process received SIGKILL. ActivityManager
started a new process. The sender and cause remain unknown. The notification
assistant restarted after a package change and Android rescheduled that
restart during memory pressure. The tour did not test typing.

## Driver experiment

The previous experimental Mesa driver released earlier mappings when the
second image failed to bind. It left the first image pointing at its old
mapping. Destroying that image repeated the unmap and free operations.
The patch clears the pointer and device address immediately after rollback.

An ordinary Android app allocated two real hardware buffers per case.
The test called Mesa's image creation, dedicated memory import, batch
binding, Android hardware buffer export and destruction paths. The VM
simulated GPU memory registration and mapping. Both test slots stayed
allocated on the stack so that repeated callbacks could be counted safely.

Each case first rejected an incorrect image and a nonzero dedicated
offset without allocating a mapping. The successful pair returned the
same buffers through export only after binding. A separate pair simulated
failure on the second map. Both exports had to remain unavailable and the
driver had to release the two reservations exactly once each.

| Two images per batch | Map attempts | Unmaps | Frees | Cases |
| --- | ---: | ---: | ---: | ---: |
| Successful batch, either driver | 2 | 2 | 2 | 6 of 6 |
| Second map fails, control | 2 | 2 | 3 | 6 repeated cleanups |
| Second map fails, patched | 2 | 1 | 2 | 6 clean rollbacks |

The six cases covered RGBA8 and BGRA8 at 1536 × 48, 1233 × 48 and
1536 × 2048. The initial long control missed the first app log record.
A fixed 35-second trial captured no app probe. A fresh control waited
for the final app result, then verified all 20 records from that boot.
The patched recording retained all 21 expected records. The verifier
requires one app UID and PID, exact messages and unambiguous ordering.
It rejects incomplete logs. The control and patched runs also passed
four-corner EGL and three-plane CPU YUV readback on virtual hardware.

## Reproduction

Use the private Mesa checkout and object tree described in the
[pitch experiment](h4-vm-pitch613.md). Supply a new output directory
for each build. The VM options expose test hooks and must stay in
disposable guests.

    python3 -B build-pvr-ahb-bounds-icd.py "$AOSP" "$PREPARED" "$BUILD" "$CONTROL" --vm-bind-control
    python3 -B build-pvr-ahb-bounds-icd.py "$AOSP" "$PREPARED" "$BUILD" "$PATCHED" --vm-adbe-bind
    python3 -B build-pvr-ahb-bounds-icd.py "$AOSP" "$PREPARED" "$BUILD" "$PLAIN" --adbe-bind

Each guest used a fresh overlay of the trial 613 disk and the matching
updated vendor digest in the initramfs. The system digest stayed unchanged.
The patched vendor SHA-256 was
`3a80525cbcb5bdb6ae63518e2707c4fbabeb7de2696048f71c8746f1c95a2d84`.
The vendor and outer ext4 filesystems and the qcow2 overlays passed checks.
Run the following verifiers with the matching stopped guest's private
2 GiB RAM file still present in /dev/shm.

    python3 -IB verify-pvr-full-vm.py --pvr-bridge "$RAM"
    python3 -IB verify-pvr-pitch-vm.py --bind-control "$CONTROL_RAM"
    python3 -IB verify-pvr-pitch-vm.py --bind "$PATCHED_RAM"

| ARM64 driver | SHA-256 |
| --- | --- |
| Trial 613 pitch mode reproduced | `09f022708cc5165c872ffba5f959d467012b0901aeab34450ac9b989880f18f5` |
| VM control | `f24d4ef0db7f9bce551cfe08f4339fb031eeb5cc3d6e5b050b29617d7d6ac0a2` |
| VM patched | `9fdce81abb4c62646654240f54b49a364d3da3632bc867cb98fba0fd4baa05c8` |
| Experimental patched build without hooks | `c4b5888fb47c179be4b5f680fc3a1c5141bb7a3d62a7a8f5ae92cd04fdff89d4` |

The physical PowerVR mapping, panel, input and native boot time remain
unverified. The experimental driver stays opt-in.
