"""Observe the J72t VM primary plane during the isolated page flip test."""
import os
import struct
import subprocess
import sys
import time

OFFSET = 0x90000000 - 0x40000000
SIZE = 32 + 384 * 512 * 4


def capture(command):
    seen = set()
    target = None
    console = None
    with open("ram", "rb") as ram, subprocess.Popen(command) as vm:
        while vm.poll() is None:
            time.sleep(.01)
            header = os.pread(ram.fileno(), 32, OFFSET)
            if len(header) != 32:
                continue
            seq, magic, w, h, fmt, fb, ns = struct.unpack("<6IQ", header)
            if not fb or seq in seen or seq & 1 or not seq:
                continue
            # fbcon owns XR24 before the test and regains it on DRM close.
            if (magic, w, h, fmt) == (0x5632374a, 384, 512, 0x34325258):
                if not seen:
                    console = fb
                    continue
                if len(seen) >= 3 and fb == console:
                    continue
            # No image reads during the timed burst. Each completed
            # primary update advances the kernel sequence by two.
            if target is not None and seq < target:
                continue
            frame = os.pread(ram.fileno(), SIZE, OFFSET)
            if frame[:32] != header or os.pread(ram.fileno(), 32, OFFSET) != header:
                continue
            index = len(seen)
            with open(f"frame-{index}", "xb") as out:
                out.write(frame)
            seen.add(seq)
            if index == 2:
                target = seq + 181 * 2
            if index == (4 if os.path.exists("hold-request") else 3):
                break
        return vm.wait()


def check_release(times, previous, current, delta):
    start, release = times
    if delta != 2 or not 0 < previous < start < release <= current or release-start < 180000000:
        raise ValueError("Primary did not wait for producer")
    print(f"PASS held {(release-start)/1e6:.3f} ms, update {(current-release)/1e6:.3f} ms after release request")


def verify(ids):
    if len(ids) != 3 or len(set(ids)) != 3 or min(ids) <= 0:
        raise ValueError("Expected three distinct primary buffers")
    last = stamp = 0
    held = os.path.exists("hold-request")
    for i, expected in enumerate(ids + ids[:2 if held else 1]):
        with open(f"frame-{i}", "rb") as f:
            data = f.read()
        seq, magic, w, h, fmt, fb, ns = struct.unpack_from("<6IQ", data)
        if (len(data) != SIZE or seq <= last or seq % 2 or ns <= stamp or
                (magic, w, h, fmt, fb) != (0x5632374a, 384, 512, 0x34325241, expected)):
            raise ValueError("Wrong primary plane identity or timing")
        if i == 3 and seq - last != 181 * 2:
            raise ValueError("Incorrect timed primary update count")
        if i == 4:
            with open("hold-times") as times:
                check_release(list(map(int, times.read().split())), stamp, ns, seq-last)
        last, stamp = seq, ns
        for j, (pixel,) in enumerate(struct.iter_unpack("<I", data[32:])):
            y, x = divmod(j, w)
            expected_pixel = ((y * 4 * 1536 + x * 4) * 37 + (i + 1 if i < 3 else i + 181) * 0x13579b) & 0xffffff
            if pixel != expected_pixel:
                raise ValueError(f"Wrong RGB sample in frame {i} at {x*4},{y*4}")
        print(f"PASS primary AR24 id {fb} sequence {seq} samples {w*h}")


def atomic_evidence(lines):
    expected = ["PASS VKMS atomic missing FB and bad fence rejected valid tested unchanged",
                "PASS VKMS atomic 181 output fences 180 input fences"]
    if [s for s in lines if s.startswith("PASS VKMS atomic")] != expected:
        raise ValueError("Missing or contradictory atomic display evidence")


def cadence(ticks):
    if len(ticks) != 181 or any(len(t) != 2 or min(t) <= 0 for t in ticks):
        raise ValueError("Incomplete display timing")
    gaps = [b[0]-a[0] for a,b in zip(ticks,ticks[1:])]
    intervals = sorted(b[1]-a[1] for a,b in zip(ticks,ticks[1:]))
    if min(gaps) < 1 or min(intervals) < 1:
        raise ValueError("Nonmonotonic page flip")
    elapsed = sum(intervals)
    if abs(elapsed * 60 - sum(gaps) * 1000000) > 500000:
        raise ValueError("Refresh count disagrees with 60 Hz event timestamps")
    print(f"Timed 180 redraws in {elapsed} us, {180e6/elapsed:.3f} fps, "
          f"{sum(gaps)-180} skipped refreshes, p95 {intervals[170]} us, max {intervals[-1]} us")


if __name__ == "__main__":
    if sys.argv[1] == "verify":
        verify(list(map(int, sys.argv[2:])))
        with open("ticks") as source:
            cadence([tuple(map(int, row.split())) for row in source])
    else:
        sys.exit(capture(sys.argv[1:]))
