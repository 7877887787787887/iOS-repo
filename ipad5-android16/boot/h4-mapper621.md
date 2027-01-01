# Trial 621 on the J72t Android 16 guest

The VM used two ARM64 virtual CPUs, 2 GiB of RAM and a virtual 1536 × 2048
display. The system image and all physical artifacts remain at [trial
620](h4-preopt620.md). The VM imports real Android buffers through Mesa
and simulates GPU memory registration. The UI still uses ANGLE and
SwiftShader. These results cannot establish physical GPU acceleration,
display output, touch latency or iPad boot time.

## Import diagnosis

The original stage 13 failure had equal 5120-byte pitches. On trial 621,
injecting a 75 ms delay into the worker for the padded RGBA import
reproduced the timeout and the same Vulkan error. The ordinary app logged
the timeout at sequence 16072 and stage 13 at 16074. Its bridge returned
stage 113. A separate lookup on a different buffer with no injected
delay also timed out during another run. The trial 620 guest had no
timing trace. The evidence demonstrates a way to reproduce the error
and does not establish an exclusive cause for that earlier failure.

The opt-in mapper keeps the first wait at 150 ms. A subsequent lookup
initially waits 50 ms. A lone caller after successful resolution can keep
waiting on the same request up to a total requested deadline of 150 ms.
A one-second cooldown limits extensions. Following a timeout, another
request must succeed before a new extension is possible. Scheduling can
make observed wall time longer. Binder checks, metadata, handle and pitch
checks, the single worker and the queue bound remain in place. No older
result satisfies a new request.

## Memory pressure

In the control guest, lowmemorykiller logged a kill of Permission
Controller at sequence 9066 during direct reclaim. The zygote reported
signal 9. The user-start callback for RoleService took 15,059 ms, and
Home first appeared at 33.26 s. This happened before the app import test.
A separate attempt with zswap disabled still lost Permission Controller.

Android 16 supports delaying userspace pressure monitoring until
`sys.boot_completed`. ActivityManagerService calls
`ProcessList.startPsiMonitoringAfterBoot()` after setting this property.
The guest must record the actual LMKD monitor initialization. A configured
property alone cannot prove that the monitors resumed. The VM keeps
the kernel OOM mechanism and its 768 MiB of RAM-backed zram.

## Trial results

| Guest | Home | Boot completion observed by | Launcher focus | First keyboard confirmed |
| --- | ---: | ---: | ---: | ---: |
| Delay with deferred monitors | 19.39 s | 19.67 s | 20.48 s | 24.99 s |
| Long stall with deferred monitors | 19.77 s | 20.04 s | 20.80 s | 24.94 s |
| Untimed mapper with deferred monitors | 18.92 s | 19.19 s | 19.94 s | 24.03 s |
| Same untimed guest, navigation | 19.53 s | 19.82 s | 20.61 s | — |
| Same untimed guest, repeat navigation | 19.74 s | 20.03 s | 21.08 s | — |

Time starts at the host monotonic QEMU launch marker. Observers check
enforcing SELinux and the init boot-complete action after sampling Home,
before checking input focus. These times include observation overhead.

With the 75 ms injection and deferred monitors, the new mapper resolved
the app request after 76.626 ms. All six image and rollback cases, the
ordinary app import, YUV, keyboard, Clock and 18 package checks passed.
The first system mapper trace at sequence 11222 crossed a 16 KiB page.
Its adjacent timing record on the same thread anchored the exact tail.
The pressure monitor initialized at sequence 10951.

The 225 ms injected stall timed out after 160.151 ms. Both padded images
were rejected. The next lookup used the short limit again. Both full-size
formats subsequently passed. This was a successful negative test, and
the ordinary import and bind checks failed as expected. The separate
package log was incomplete on this boot.

Earlier test runs without deferred monitors included a 195 ms warm timeout,
a missing keyboard acknowledgment, a split timing record, missing Clock
focus evidence and incomplete package logs. A zswap-off experiment recovered
the delayed import in 75.219 ms but also lost Permission Controller. The
final guest retains the original zswap setting. These few boots do not
exclude intermittent failures.

The untimed guest completed the search, delete, retype, launch and Home
sequence. Clock opened in 3.59 s. Permission Controller bound at sequence
7266. LMKD confirmed pressure monitoring at 10420. Its retained records
showed six background kills and no protected foreground kill. All six
graphics cases, YUV and all 18 package checks passed on this boot.

## Navigation and retained logs

The first long run sampled all 22 target states with a 1569.2 ms median
and confirmed the drawer by 21.52 s. The terminal check failed because
ActivityManager text began at 7960, after the SystemUI start at 7470
and bind at 7563. The separate event buffer retained both records for
PID 1071. The boot timing record at 10230 had the same UID and PID.
Final Launcher input focus was confirmed in the stopped guest. The
original observer did not record the early binary identity for comparison.

The repeat uses the binary start sequence for both live observations.
The verifier checks the text start against it if present, rejects restarts
and requires the service timing to come from the same process. It accepts
missing start text only when the earliest retained ActivityManager entry
is later than bind. The pressure check additionally requires a later
matching controller freeze if it lost start text. To retain package and
ExtServices evidence, also run their verifiers on the live VM at about
31 s and keep the stopped guest checks. Report incomplete observations
individually. A run can outlast the startup log records.

The repeat matched all 22 targets, observed the drawer at 22.03 s and
returned to Home at 25.46 s. The median first sampled change was 581 ms
and the median target match took 1549 ms. Opening Settings from the drawer
took 4105 ms in that test. The early observer saw 18 up-to-date packages
and the completed ExtServices action. The stopped package check lacked
complete records. All six graphics cases and the independent app and YUV
checks passed. SystemUI identity and final Launcher focus matched.
Permission Controller bound at sequence 7350, and monitors started at
10616. Three later background kills were retained. The host suite passed
462 Python tests across 33 suites and both native tests.

The guest still logs an unavailable optional vendor kill tracepoint and
display reconfiguration warnings. Smooth UI, sustained driver stability,
and physical testing remain open.

## Reproduction

Use the exact private VM images from trial 620. The output is only a VM
vendor image. It contains the simulated graphics probes. Keep it separate
from the device archive.

| Item | SHA-256 |
| --- | --- |
| VM system | `7e43f644ad3ab362b8fb21ddcd0b60152c0c70e0c8436cac3cdf80e655c8c5fa` |
| Input VM vendor | `4ac22f5d852f4b865cbfcd54b5f648e8a8123a182c95bdb6f2024265e9de5b8c` |
| Untimed ARM64 mapper | `ab1874bddf46f14b5e62ff27a033936c9c43b68dfa77a1d1631028693e51c6b1` |
| Output VM vendor | `9c65b4ea0ae41d32c6df3980c9222f4be0bcbd533d354985c699219b9ffd334b` |

From the boot directory on Linux, use the [trial 616 build
inputs](h4-vm-keyboard616.md), Python 3.11 or later, e2fsprogs and an
unused private output folder.

    bash build-pvr-mapper5-declared.sh "$AOSP" "$MINIGBM" "$TABLET321" "$OUT/lib" --warm-grace
    python3 -IB prepare-h4-mapper-vm.py "$VM620_VENDOR" "$OUT/lib/libj72t_mapper5.so" "$OUT/vendor.img"
    bash test-h4-host.sh

Use a fresh disposable overlay. Update the guest image manifest and
active initramfs vendor hash. Re-read and check both filesystems after
copying. Run the [trial 620 tests](h4-preopt620.md) and also run
`python3 -IB verify-h4-pressure-vm.py "$RAM"` before releasing stopped
guest memory. Keep the full boot and app tests enabled.

The diagnostic variants use the same VM vendor, replacing the mapper
in separate scratch copies before refreshing hashes. The regular builder
rejects these libraries. Use --vm-warm-control to inject 75 ms without
the grace policy, --vm-warm-delay for the matching extended wait, and
--vm-warm-stall for the 225 ms negative case. For the timing checks run
`python3 -IB verify-pvr-warm-vm.py "$MODE" "$RAM"` with control, delay or
stall respectively. A build with --vm-warm only logs timing. The default
and --cold-start binaries still reproduce their prior hashes.
