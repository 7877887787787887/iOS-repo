# J72t VM display and boot measurements, trial 624

The cached ARM64 compositor brought the second Settings swipe pair to
59.77 and 59.75 visible changes per second. The first downward swipe
remained slower on every cold guest. This is a 60 Hz software display
on a Raspberry Pi 5 running KVM with two ARM64 vCPUs and 2 GiB of guest
RAM. No physical iPad, PowerVR rendering, or panel scanout was tested.

## Cold starts and navigation

Times in seconds start at QEMU launch after disk preparation. The
recorder matches rendered Home pixels and then observes Launcher3 focus.
The VM check also requires Android boot-complete, enforcing SELinux, the
same SystemUI process and final Home focus. That check does not time every
background job. Each row used a fresh guest and the same input sequence
through the first two swipes.

| Profile | Capture | Home | Focus | Down / up changes per second | Missed captures during motion |
| --- | --- | ---: | ---: | ---: | ---: |
| trace | probe | 19.564 | 20.582 | 21.07 / 20.06 | 0 / 0 |
| color | color | 19.653 | 20.684 | 19.50 / 17.87 | 1 / 2 |
| gputime | driver | 18.680 | 19.710 | 15.60 / 18.38 | 0 / 2 |
| lanes | lanes | 19.649 | 20.674 | 18.49 / 19.46 | 1 / 0 |
| layers | layout | 19.601 | 20.639 | 20.03 / 21.18 | 1 / 0 |
| direct | direct | 19.260 | 20.290 | 30.81 / 58.14 | 0 / 0 |
| cached | cached | 18.880 | 19.909 | 37.47 / 57.81 | 0 / 0 |
| cached | cached2 | 18.951 | 19.988 | 36.12 / 57.79 | 0 / 0 |
| cached | repeat | 18.910 | 19.988 | 31.73 / 52.68 | 0 / 0 |

The last guest performed three consecutive pairs without leaving Settings.
The first two inputs came 9.005 and 12.805 seconds into the tour. The
later pairs used the same path, hold times and 3.8 second start intervals.
The recorder injected 120 Hz motion samples. The guest drew at 1536 × 2048.
The capture used the 384 × 512 preview, before video encoding or overlays.

| Swipe | Visible changes/s | First change (ms) | Longest gap (ms) | DRM submissions | Median validation (ms) | Median previous flip to validation (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Down 1 | 31.73 | 89.9 | 71.29 | 20 | 7.241 | 18.140 |
| Up 1 | 52.68 | 72.2 | 34.10 | 29 | 5.256 | 1.390 |
| Down 2 | 59.77 | 70.5 | 18.87 | 34 | 5.592 | 1.392 |
| Up 2 | 59.75 | 67.8 | 18.98 | 30 | 5.412 | 1.403 |
| Down 3 | 59.64 | 64.6 | 18.36 | 35 | 5.171 | 1.378 |
| Up 3 | 57.53 | 63.7 | 32.67 | 30 | 6.214 | 1.637 |

The rate uses changes in the center of the preview between the first
and last changed frames, divided by the elapsed guest display time.
First change uses host input and capture timestamps. Two previews were
missed elsewhere in the 498-frame tour. All six motion intervals had
complete captures. No black navigation previews were detected. The
Settings content returned to the same pixels after each swipe pair.
There were differences in the system bars on the final return.
The 60 FPS MP4 files retain the latest captured image until the next
one arrives. The 12-second cut trims idle periods between gestures.
There is no frame interpolation.

## Where the time went

In the trace guest the median delay between validation and the arrival
of the client target was 33.212 / 33.455 ms. Present to DRM submission
took 0.076 / 0.074 ms. All 24 timed submissions in the gputime guest
overlapped SwiftShader queue work. Renderer synchronization took
32.133 / 30.092 ms and fence waits took 35.661 / 32.111 ms. These spans
overlap. One incomplete driver record lay outside the swipe windows.

The experimental composer recognizes an opaque 1536 × 2048 XBGR layer
and two premultiplied ABGR bars of heights 48 and 234 at y=0 and y=1814.
It checks the primary display, software backend, geometry, format, stride,
blend, transforms and acquire fences. The ARM64 NEON path combines these
layers in a pool of private scanout buffers. Unsupported inputs take the
existing path. The cached variant keeps mappings with their buffer slots,
retaining DMA-BUF CPU access synchronization for each composition.

The audit matched all 178 submissions across the six gestures to individual
composer records, with the expected three layers and no client target.
The first downward swipe spent a median 18.14 ms between the previous
flip and the next validation. That delay fell to 1.39 ms on the second
downward swipe. A trace of app rendering and SurfaceFlinger scheduling
during first use is still needed to separate these costs. Stable 60 FPS
on first use and across other applications remains open.

## Checks and reproduction

The repeat guest passed all 18 APEX package checks, sensor service startup
ordering, ExtServices and Permission Controller checks, app YUV CPU readback,
and simulated PowerVR buffer registration and teardown. The VM used a real
Android hardware buffer with a simulated GPU memory interface. The six
tracked DRM error counters were zero. One low-priority background kill
was retained. The logs also contained display reconfiguration messages.
The first cached run initially missed PhotoPicker. Rechecking its stopped
memory with the updated consecutive ART result decoder verified all 18.
The decoder requires a unique page continuation, adjacent sequence,
bounded time and a complete record from the expected writer.

Use the private build inputs described in [trial 623](h4-pacing623.md)
and the pinned AOSP tree. Start in this directory. Use fresh output names.

```sh
export J72T_VM_PANEL_TIMING=1
unset J72T_VM_PREFETCH
python3 -IB h4-vm-pacing.py instrument "$GUEST622" "$TIMED_MODULE" timed.gz
bash build-h4-composer.sh "$AOSP" "$FIXED_PAIR" "$ALLOCATOR_BUILD" "$OUTPUT" --cached
python3 -IB h4-vm-pacing.py build cached "$VENDOR621" timed.gz "$VARIANT" --composer "$OUTPUT/composer"
```

The cached composer independently rebuilt byte for byte. Both direct
and cached images reproduced their vendor, manifest and guest checksums.
The builder retains the original default. Select the following options
only for the private timed VM.

| VM profile | Composer option | Additional input |
| --- | --- | --- |
| trace | --frame-timing | Stock renderer |
| layers | --layer-timing | Stock renderer |
| direct | --direct | Stock renderer |
| cached | --cached | Stock renderer |
| color | --frame-timing | --renderer from build-h4-swiftshader.py --jit 1 --swizzle |
| gputime | --frame-timing | Same with --timing |
| lanes | --frame-timing | Same with --two-clusters |

Run the arithmetic and boundary tests on ARM64 with the original
include and the patched copy from the build output. The host suite
passed 482 tests in 34 suites.

```sh
bash test-h4-direct.sh
bash test-h4-direct.sh "$OUTPUT/src/hwc2_device/h4-direct.inc"
bash test-h4-host.sh
```

Use the isolated cold boot tour with the trial 622 system and the
matching vendor and guest from the new variant. Set
`J72T_VM_REPEAT_SCROLL=1` in the recorder environment for three pairs.
Omit it for the original route. Keep the private VM memory after QEMU
exits until the composer audit is complete. Use --driver for gputime
on an unsuspended guest and omit --direct for the other trace builds.

```sh
python3 -IB audit-h4-tour.py "$CAPTURE/tour" --clock-canvas --require-clear
python3 -IB audit-h4-composer.py "$WORK/ram" "$CAPTURE/tour" --direct
python3 -IB render-h4-swipes.py "$CAPTURE/tour" swipes.mp4
python3 -IB render-h4-tour.py "$CAPTURE/tour" tour.mp4 --guided
python3 -IB render-h4-tour.py "$CAPTURE" boot.mp4 --boot
```

The short renderer requires three complete pairs, no missing motion
samples, and no black navigation frames. The saved repeat evidence is
in the private outputs/ipad5-android16/VM-624 directory, including
repeat-logs.zip, repeat-frames.zip and repeat-matched.json. The captures,
VM memory, compiled binaries and Android images are excluded from Git.
