#!/usr/bin/env python3
"""Check VM RAM for an ordinary app's real HardwareBuffer allocation.

This is a virtual-hardware test, not evidence of iPad GPU presentation.
"""
import mmap
import os
from pathlib import Path
import re
import struct
import sys

HEADER = struct.Struct('<IIIQIIH')
MARKER = re.compile(rb'\x04J72AppBuffer\x00PASS real RGBA and RGBX hardware buffers uid=([0-9]+)\x00')

if len(sys.argv) != 2:
    raise SystemExit('Usage: verify-app-buffer-vm.py RAM')
path = Path(sys.argv[1]).resolve(strict=True)
if not path.is_relative_to(Path('/dev/shm')) or path.name != 'ram' or not path.is_file():
    raise SystemExit('Expected a VM RAM file under /dev/shm')
info = path.stat()
if info.st_uid != os.getuid() or info.st_size != 2 << 30:
    raise SystemExit("Expected the current user's 2 GiB VM RAM file")
with path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as ram:
    anchor = ram.find(b'Run /j72t-preinit as init process')
    if anchor < 0:
        raise SystemExit('Missing VM preinit')
    kernel = ram[max(0, anchor - 200_000):anchor + 1_000_000]
    if b'enforcing=1 old_enforcing=0' not in kernel or b'processing action (sys.boot_completed=1)' not in kernel:
        raise SystemExit('Missing enforcing SELinux or boot-complete evidence')
    for match in MARKER.finditer(ram):
        if match.start() < HEADER.size:
            continue
        uid, pid, tid, seq, seconds, nanos, length = HEADER.unpack_from(ram, match.start() - HEADER.size)
        if (uid != int(match.group(1)) or not 10000 <= uid < 100000 or not pid or not tid or
                not seq or not seconds or nanos >= 1_000_000_000 or length != len(match.group())):
            continue
        prefix = rb'Caller\(pid=' + str(pid).encode() + rb',uid=' + str(uid).encode()
        sid = rb',sid=u:r:untrusted_app:s0(?::[a-z0-9_,]+)?\) Found '
        allocator = prefix + sid + rb'android\.hardware\.graphics\.allocator\.IAllocator/default'
        mapper = prefix + sid + rb'mapper/minigbm'
        if re.search(allocator, kernel) and re.search(mapper, kernel):
            print('PASS untrusted app allocated RGBA and RGBX HardwareBuffers with SELinux enforcing')
            print('PASS app PID and UID match allocator and mapper service lookups')
            print('LIMIT virtual hardware only; no physical PowerVR presentation or app-side SPHAL driver test')
            break
    else:
        raise SystemExit('No app log record matched an untrusted-app allocator and mapper lookup')
