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
                if len(seen) == 3 and fb == console:
                    continue
            frame = os.pread(ram.fileno(), SIZE, OFFSET)
            if frame[:32] != header or os.pread(ram.fileno(), 32, OFFSET) != header:
                continue
            with open(f"frame-{len(seen)}", "xb") as out:
                out.write(frame)
            print("Observed", seq, hex(magic), w, h, hex(fmt), fb, ns, flush=True)
            seen.add(seq)
            if len(seen) >= 4:
                break
        return vm.wait()


def verify(ids):
    if len(ids) != 3 or len(set(ids)) != 3 or min(ids) <= 0 or os.path.exists("frame-3"):
        raise ValueError("Expected three distinct primary buffers")
    last = stamp = 0
    for i, expected in enumerate(ids):
        with open(f"frame-{i}", "rb") as f:
            data = f.read()
        seq, magic, w, h, fmt, fb, ns = struct.unpack_from("<6IQ", data)
        if (len(data) != SIZE or seq <= last or seq % 2 or ns <= stamp or
                (magic, w, h, fmt, fb) != (0x5632374a, 384, 512, 0x34325241, expected)):
            raise ValueError("Wrong primary plane identity or timing")
        last, stamp = seq, ns
        for j, (pixel,) in enumerate(struct.iter_unpack("<I", data[32:])):
            y, x = divmod(j, w)
            expected_pixel = ((y * 4 * 1536 + x * 4) * 37 + (i + 1) * 0x13579b) & 0xffffff
            if pixel != expected_pixel:
                raise ValueError(f"Wrong RGB sample in frame {i} at {x*4},{y*4}")
        print(f"PASS primary AR24 id {fb} sequence {seq} samples {w*h}")


if __name__ == "__main__":
    if sys.argv[1] == "verify":
        verify(list(map(int, sys.argv[2:])))
    else:
        sys.exit(capture(sys.argv[1:]))
