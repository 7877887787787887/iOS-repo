# J72t Android 16 display recovery, trial 634

The test fixture runs on a two-vCPU, 2 GiB ARM64 KVM guest. It uses
a single virtual 1536 × 2048 panel at 60 Hz and synthetic touch. The
physical iPad and its PowerVR hardware were unavailable. The complete
device archive remains [trial 633](h4-panel633.md). The new composer
is a VM candidate. Both fault drivers are exclusively for disposable VMs.

## Findings

The bundled H4 source validates geometry, stride, alignment, the visible
byte range and object size in `h4_plane_atomic_check`. After that test,
`h4_plane_prepare_fb` calls `h4_obj_prepare`, which can still fail when
building the mapping. The VM exercises both error paths. It models the
layout checks using a packed 6144-byte boot stride. It does not model
Apple page tables or reproduce the cause of a prior physical failure.

| Refusal | Composer | Home | Enforcing boot confirmed by | Launcher focus | Matched actions | Median match |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Validation | 633 | 18.80 s | 19.09 s | 20.12 s | 22/22 | 1073.8 ms |
| Frame preparation | 633 | 19.40 s | 19.69 s | 20.79 s | 22/22 | 1121.4 ms |
| Frame preparation | 634 | 19.42 s | 19.71 s | 20.74 s | 22/22 | 1158.8 ms |

* The validation refusal selected client composition. All 714 successful
  presents matched client targets and virtual display submissions.
* In the second run, the test passed and the same framebuffer then
  failed during preparation with ENOMEM. The early log contained an
  additional framebuffer registration failure (-22) and a failed removal.
  Frame two lacked validation timestamps and had no matching submission
  inside its present interval. Later logs lost the early errors. Passing
  the UI test alone missed this fault.
* The new composer marks the display as requiring validation when a
  prepared direct frame fails. The HWC3 response is NOT_VALIDATED. A
  present-only retry cannot reuse the old device layer decisions.
  The forced failure still produced the expected commit and composition
  errors. No further framebuffer registration, import or cleanup errors
  were observed. The kernel cleared the plane once. The following
  submission came 525.04 ms later. All 721 successful presents had a
  validated client target and a matching display submission. The drawer
  matched at 21.99 s. SystemUI stayed in the same process. Launcher
  regained focus. This tests early recovery. A visible interruption is
  possible and the fallback costs more time than direct composition.

The validation run also exposed a split final app import record. Its last
47 bytes were on a different physical 16 KiB page. The reader now requires
the same-thread mapper result immediately before it, an unambiguous
continuation and three following ordered text records. The original
stopped VM passed the graphics audit after that correction. The normal
exit scan and its error thresholds are unchanged.

## Normal boot and video

With the standard timed VKMS driver and the new composer, Home appeared
at 18.65 s. Boot completion with enforcing SELinux was observed by 18.94 s,
Launcher focus at 19.80 s and the drawer at 21.99 s. SystemUI retained its
process and the tour returned to focused Home. The retained logs contained
two background kills, no protected process kills and zero errors in the
six DRM counters. All 18 APEX APK pairs skipped recompilation. The host
passed 523 tests across 34 Python suites and the native checks.

Six measured Settings swipes ran at 59.84, 57.78, 58.14, 59.82, 59.91 and
59.76 changes per second. The longest gap was 30.44 ms. The 12 s H.264
clip includes all 192 motion samples and trims idle time between swipes.
The full 71.65 s video includes boot and navigation. The recorder skipped
one preview outside the measured swipes. Both exports use a constant
60 fps timeline and hold the previous sample between updates.

The first recording attempt lacked the host timeline sampler and ended
after reaching Home. The new run used the complete recorder. Its initial
audit used the older transitions profile, which rejected the compact
Home layout at frame 464. The [trial 632 profile](h4-keyboard632.md)
with `--keyboard` covers that layout and passed on the same stopped guest.

## Reproduction

Use the dock guest and vendor from trial 631. The unmodified trial 633
profile is still available as `--panel`. The new driver and test modules
are independently pinned. Keep the original Android boot files intact.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOC" "$OUT/composer" --revalidate
python3 -IB "$BOOT/h4-vm-pacing.py" taskbar revalidate "$DOCK/vendor.img" \
    "$DOCK/guest.gz" "$OUT/composer/composer" "$OUT/guest"
for point in check prepare
do
    bash "$BOOT/build-vkms-test.sh" "$BASE" "$SAVED" "$OUT/$point" "--j72t-h4-reject-$point"
done
bash "$BOOT/test-h4-host.sh"
```

Run `derive-h4-panel.py`'s `rejection_guest(blob, module, stage)` with
the pinned VM guest bytes, the corresponding module bytes and the stage
`check` or `prepare`. This only replaces the timed VKMS entry in the
second gzip member. Use that temporary guest with its matching VM overlay.
Run the regular `test-h4-prime-navigation.py` observer without
`J72T_VM_HOME_COMPOSER` for these negative tests. During navigation,
save the early evidence before Android rotates the logs. After the guest
stops, check the same memory file with the second command.

```sh
python3 -IB "$BOOT/verify-h4-rejection.py" "$POINT" "$WORK" --capture
python3 -IB "$BOOT/verify-h4-rejection.py" "$POINT" "$WORK"
```

The verifier pins both input hashes, pairs the composer and framebuffer
with the kernel refusal, checks boot and focus, and joins every successful
present to the VKMS timing history. A prepare fault should have exactly
one additional cleanup submission after the first client frame.
