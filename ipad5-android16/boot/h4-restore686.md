# J72t Android 16 VM app response and scrolling, trials 683 to 686

## Decision

Keep 686 available for the follow-up VM test. Reopening Clock improved.
Settings and Files still take over a second on first use, and scroll
gaps still need attention. Keep 677 as the baseline. The new component
is a VM experiment. No iPad access, installation or physical test took
place here.

| Run | Home, s | Launcher focus, s | Drawer, s | Reopen Files, ms | Reopen Clock, ms | Combined audit |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 685 A | 26.37 | 27.54 | 27.70 | 1038 | 548 | Passed, one missing Clock preview |
| 685 B | 26.95 | 27.47 | 28.31 | 947 | 602 | Passed |
| 686 A | 27.14 | 27.52 | 28.45 | 905 | 334 | Passed |
| 686 B | 27.52 | 27.58 | 28.78 | 874 | 321 | ART conflict |
| 686 C | 26.62 | 27.61 | 27.86 | 903 | 349 | Passed |

All times above are measured before encoding. The comparison shows
685 B and 686 A, the first complete captures with faster repeat polling.
The Files timer waits for an exact match across rows 13 to 483 of the
preview. The upper area matched at 766 and 855 ms respectively, so some
details are visible sooner. Clock uses the fixed toolbar above the live
digits. These are different tests. Home focus is the observer's first
confirmation. A frame may already be visible at that point.

The twelve paired frames across the three 686 runs measured 15.39 to
31.44 ms from validation to present entry. None of the 492 submissions
in those repeat captures used a client target. Cold median tap feedback
was 73 ms in Settings, 35 ms in Files and 38 ms in Clock. The corresponding
first layouts took 1,132, 1,171 and 822 ms. Times to reopen are separate.

Median scroll speed was 59.63 changes per second. First motion followed
the input by a median of 65.3 ms. Seven of 18 swipes had a gap over 25 ms
in the preview. The submission records showed ten longer requested
intervals, all with corresponding flip gaps. There were no late
submissions or isolated flip gaps in the 563 intervals.
The next useful trace is the app frame request through buffer submission.

The live observer and the stopped scan of 686 B each validated 18 ART
pairs independently. The combined audit rejected conflicting records
when joining the two sets. It cannot be reconstructed from the saved
logs. The join still rejects conflicts and now reports the first
conflicting sequence, writer identities, payload lengths and which
sample contained each record. No payload text is logged. The memory
monitor recorded zero later kills in A and C and one in B.

## What changed

The 685 B capture showed a 390 ms gap while opening Clock again.
One of those frames used a client target. It took 373.800 ms from the
start of composer validation to entry into present. The six layers
were wallpaper, Home, an XBGR app, an ABGR overlay and two bars. The
two app planes had the same scaled destination, (148,198) to (1388,1850),
with non-unit opacity. The earlier direct path rejected that combination.

The 686 compositor accepts that lower plane with premultiplied blending.
It scales both planes with independent opacity, replaces the unused X
byte with the lower plane's alpha, then composites the result over Home.
It still requires identical destinations, full source crops, the expected
formats and pitch, linear buffers and no transforms. The acquire fences
and fallback for other geometries are unchanged. No PowerVR performance
claim follows from using the direct CPU path inside KVM.

The ARM64 reference test covered the observed rectangle, different
opacities, transparent edges and a full-size pair. Each new case passed
with a maximum channel error of three or less on a 0 to 255 scale.
Guard bytes and output alpha also passed. Two builds produced the same
319,256-byte composer. The change touched 74 blocks of the 685 vendor
image. The 677 system image was unchanged.

## Controls and checks

- 683 changed only Files compilation from verify to speed. Two builds
  produced identical 8,451,880-byte ODEX files. The APK and VDEX were
  unchanged. The four cold Files layout observations had a median of
  1,225.55 ms versus 1,153.25 ms across 677 A to D. Exclude that change.
  A preceded the extra speed check. B had incomplete log evidence.
  C and D needed individual rechecks of saved RAM. These four observations
  do not constitute four complete passes.
- 684 A repeated 677 with the extra reopen route. It took 1,053 ms to
  show Files again and 911 ms for Clock. A split ExtServices broadcast
  required a separate recheck. Only join a unique adjacent record when
  identity, sequence, timing and payload agree.
- 685 A and B used half-duration window and transition animation scales.
  Both passed. A missed one preview in the Clock repeat. From B onward
  the six-second repeat polls more often. The main route is unchanged.
  The motion setting remains the same in 686.
- The optional repeat route begins after the first Settings visit, six
  swipes and the first Files and Clock visits. Each tap holds for about
  40 ms. The activity log check separates the second Files launch and
  task reuse from the original start. Clock can resume without a second
  Displayed log. The visible layout is measured from the input timestamp
  on the host, so it includes sampling delay. It does not establish
  when an app can respond to the next tap.
- The restore audit matches DRM submissions to unique HWC presents,
  checks for a client target separately from geometry and counts each
  matching frame. Empty timing lists mean the case was not observed.
  Original samples use the same matcher on the exported layer records.
  All 620 host tests in 36 groups passed under WSL.

## Reproduction with private inputs

Use fresh output directories. The trial disk and ramdisk are for the
two-vCPU, 2 GiB ARM64 Pi 5 KVM fixture with a 1536 x 2048 virtual panel.
These instructions never write a physical partition.

```sh
tool="$BOOT/derive-h4-motion-vm.py"
bash "$BOOT/build-vm-startup-overlay.sh" "$AOSP" "$SETTINGS_PROVIDER" "$VENDOR677" overlay685 quick
python3 -IB "$tool" pack --quick "$VENDOR677" overlay685/vm-vendor.img quick.blk
python3 -IB "$tool" derive --quick "$VM677/disk1.qcow2" "$VM677/guest.gz" quick.blk trial685
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$PAIR" "$ALLOCATOR" release686 --restore
python3 -IB "$tool" install-direct --restore overlay685/vm-vendor.img release686/composer vendor686.img
python3 -IB "$tool" pack --restore overlay685/vm-vendor.img vendor686.img restore.blk
python3 -IB "$tool" derive --restore trial685/disk1.qcow2 trial685/guest.gz restore.blk trial686
bash "$BOOT/test-h4-host.sh"
# Run the ARM64 tests on the Pi with the matching include directory.
bash "$BOOT/test-h4-direct.sh" release686/src/hwc2_device/h4-direct.inc
```

Use the [677](h4-cadence677.md) launch harness, with the early ART
observer, three scroll pairs, quick contacts and panel timing. Enable
`J72T_VM_REOPEN=1` only for these extended traces. Run the combined
startup audit before releasing guest memory. With intact captures, run

```sh
python3 -IB "$BOOT/audit-h4-reopen.py" trace685b --compare trace686a --output restore.mp4
python3 -IB "$BOOT/render-h4-tour.py" trace686a boot.mp4 --keyguard --paced
```

The comparison aligns the first contact once. Its 60 fps timeline shows
the latest available preview and holds it through pauses. The boot tour
allows up to one refresh of buffering to keep adjacent preview frames.
Neither video generates intermediate motion. All metrics use the raw
records. The long Files hold in the cold tour includes a scheduled
virtual USB insertion and a wait for the ripple to finish.
