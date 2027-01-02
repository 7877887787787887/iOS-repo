# J72t Android 16 VM launch rendering and host scheduling

## Test configuration

Trial 697 uses the same system, kernel, heap and two 4 ms phase offsets
as [696](h4-copy696.md). Every run starts a new snapshot on Pi 5 ARM64
KVM with two guest CPUs, 2 GiB of RAM, a 1536 by 2048 virtual panel,
software composition and synthetic touch. The test preserves the lock
screen, the swipe, the 13 rapid gestures and the later app reopens.
The timer includes QEMU startup. The physical iPad and
[device diagnostic 694](h4-blend694.md) remain unchanged.

## Results

| Run | Boot confirmed, s | Home, s | Focus, s | Drawer, s | Drag estimate, ms | Swipes over 25 ms | Combined audit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 697 A | 19.83 | 26.25 | 27.52 | 27.59 | 51.01 | 2 of 6 | Passed |
| 697 B | 19.82 | 27.16 | 27.49 | 28.47 | 47.81 | 5 of 6 | Passed |
| 697 C | 19.97 | 26.54 | 27.57 | 27.82 | 48.88 | 2 of 6 | Missing Clock restore |
| 697 D | 19.78 | 27.45 | 27.57 | 28.80 | 39.74 | 2 of 6 | Missing one Files start |

A and B confirmed SELinux enforcement and boot completion, SystemUI,
launcher focus before 30 s and at exit, all 18 APEX preopt pairs, the
reopen checks and zero retained DRM errors in six categories. Neither
capture missed a preview on either route. The
two incomplete startup checks still yielded independent navigation
measurements. One preview was missing during the Files opening in C.
Omit that layout, center hold and rendering window. The feedback
sample before the loss and all six scroll windows were intact.

| Median from tap, ms | Settings | Files | Clock |
| --- | ---: | ---: | ---: |
| 696 first layout, A/B/D/F | 1195 | 1072 | 786 |
| 697 first layout, A/B/C/D | 1062 | 1151 | 766 |
| 696 longest unchanged center after icon feedback | 671 | 249 | 365 |
| 697 longest unchanged center after icon feedback | 481 | 247 | 338 |
| 697 first icon feedback | 70 | 57 | 35 |

First layout means a recognizable preview before scanout. It does
not measure whether all controls respond. The median validation start
to present entry for three-plane premultiplied expanded frames fell
from 3.238 ms over 201 frames to 2.063 ms over 175 frames. This is
a 36 percent reduction in this specific interval. It excludes other
layouts and time spent by the application. The new driver recorded
252,444 skipped row writes across all four runs.

Keep 697 experimental. The median of the four per-run drag estimates
went from 51.73 to 48.35 ms. Long flip intervals were nearly identical
at 18 of 740 and 18 of 739. Swipes with at least one content gap above
25 ms went from 10 of 24 to 11 of 24. Files regressed in this small
series. These results do not establish a smoother overall experience.

A took 1,244 ms to show Files. The low-memory killer had reclaimed
DocumentsUI PID 1487 at sequence 13052. Android started a new process
at sequence 14883. The redirect took 245 ms from the first START log,
compared with 34 ms on B, where Files appeared in 1,001 ms. Three
later background kills were observed on A and two on B. These timings
do not establish that row reuse caused memory pressure. Keep the
existing low-memory protections. Separate cold process starts from
launches with a resident process in the next comparison.

## How the driver saves work

On premultiplied three-plane frames, the two bars can change while
the app background remains a single color across large areas. Each
private output target now remembers which of its rows were uniform.
For rows 48 through 1779 the ARM64 path checks every 32-bit pixel
against the first one before reusing an existing row. It requires the
same opaque output color on that target. A mixed row always takes the
original path. Status and taskbar regions are always redrawn. Other
layouts invalidate the keys on the target they overwrite. Acquire,
CPU access, release, scanout ownership and fallback checks remain
in place. The 697-only H4COPY02 record binds the actual retained
row count to the presentation. The audit rejects a positive count
on a different layout or a count over 1,732.

A and B retained 52,620 and 56,856 rows respectively across all
measured driver presentations. The ARM64 reference comparison tested
each possible single-byte mutation of a 6,144-byte row, target reset,
all three taskbar positions, changed status pixels and mixed content.
Two builds of the composer matched. The new vendor delta covers 70
blocks. The disposable disk and filesystem checks passed. The host
suite passed 645 tests in 37 groups.

## Host scheduling control

696 H and I used the same two-vCPU guest with scheduling measurement
enabled. The probe checks a dedicated QMP connection against the
private directory, process owner, executable, timeout parent and
the two live KVM worker identities. A suspended start allows measuring
both workers before the guest runs. The original launch time includes
that setup. No other host process or system-wide affinity is changed.

In H all four CPUs were available. In I, host CPUs 2 and 3 each ran
one of the two VM CPU threads, QEMU's main loop used 0 and 1, and the
observer and audit ran on 0 and 1 respectively. The summed runnable
delay around the Settings launch fell from 14.82 to 0.90 ms. The first
layout took 1,107 ms on H and 1,229 ms on I. The waits can overlap and
the sample windows extend slightly beyond each action. They cannot
be subtracted from user-visible delays. H passed the combined audit.
I missed the final launcher grant in the stopped log. Its payload
crossed a page and the next retained sequence was three higher. Keep
the incomplete verdict. These two probes are excluded from the
driver comparison. The default remains the normal host scheduler.

## Reproduction

Use the private 696 artifacts and the H4 ARM64 toolchain.

```sh
bash "$BOOT/build-h4-composer.sh" "$AOSP" "$FIXED_PAIR" "$ALLOCATOR" release697 --still-rows
tool="$BOOT/derive-h4-motion-vm.py"
python3 -IB "$tool" install-direct --still-rows "$VENDOR696" release697/composer vendor697.img
python3 -IB "$tool" pack --still-rows "$VENDOR696" vendor697.img still.blk
python3 -IB "$tool" derive --still-rows "$VM696/disk1.qcow2" "$VM696/guest.gz" still.blk trial697
bash "$BOOT/test-h4-host.sh"
# On ARM64 with the generated includes
bash "$BOOT/test-h4-direct.sh" release697/src/hwc2_device/h4-direct.inc
```

Use the [same rapid capture options](h4-copy696.md#reproduction).
For a separate scheduling probe only, add `-S -name debug-threads=on
-qmp unix:placement.sock,server=on,wait=off` to the QEMU command.
Run the monitoring script in the private stage in place of the
observer invocation. It starts the original observer itself.

```sh
python3 -IBu host-h4-kvm.py "$mode" "$pid" "$origin"
# Store placement.json with the same boot and audited tour in the private logs ZIP.
python3 -IB "$BOOT/host-h4-kvm.py" report trace696h-logs.zip
```

The mode is `shared` or `split`. For split, put `taskset -c 0,1` before
QEMU inside timeout and `taskset -c 1` before the live audit command.
Leave the monitoring script on all four CPUs at launch. The script
runs without root and applies its worker mask only to its private VM.

## Comparing recordings

```sh
python3 -IB "$BOOT/replay-h4-spacing.py" --launches trace697{a,b,c,d}-logs.zip
python3 -IB "$BOOT/compare-h4-taps.py" --compare launches.mp4 --holds trace696f-frames.zip trace697a-frames.zip
python3 -IB "$BOOT/render-h4-tour.py" trace697a/tour full.mp4 --guided --paced --contact-only
```

The two videos use the first complete 697 run. Its Settings and Files
screens appeared later than on the individual 696 F recording, even
though the Settings median improved. The split-screen video aligns
each contact at frame 30 of a 126-frame real-time excerpt. Its
378 frames span 6.3 s at 60 fps. The navigation video includes the
first 900 frames of the continuous guided recording. There is no
interpolation. The exporter can buffer a preview by one refresh.
Both clips decoded without errors. Capture archives stay private.

- Comparison SHA-256 `16c729a05847bb7255d1d4c0f866450c71bcae6b4dfafbc2800ca5d901c78f4e`
- Navigation SHA-256 `91c82951e4f3a8063d5328c0a3fd90b10220458b580873e4a4ab68a0f9eeab27`
