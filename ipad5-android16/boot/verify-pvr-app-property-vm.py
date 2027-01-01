#!/usr/bin/env python3
"""Check a retained VM app log for restricted Mesa property read denials."""
import mmap
import os
from pathlib import Path
import re
import struct
import sys

HEADER = struct.Struct('<IIIQIIH')
APP = re.compile(rb'\x04J72AppBuffer\x00PASS real RGBA and RGBX hardware buffers uid=([0-9]+)\x00')
AUDIT = b'\x05vmhardwareprobe\x00type=1400 audit'
CONTEXT = b' tcontext=u:object_r:vendor_j72t_mesa_prop:s0 '
LIMIT = 'LIMIT retained app log records only; not proof of zero denials elsewhere or on the iPad'

def record(data, offset, length):
    if offset < HEADER.size:
        return None
    uid, pid, tid, seq, sec, ns, size = HEADER.unpack_from(data, offset - HEADER.size)
    if not pid or not tid or not seq or not sec or ns >= 1000000000 or size != length:
        return None
    return uid, pid

def check(data):
    apps = set()
    for match in APP.finditer(data):
        entry = record(data, match.start(), len(match.group()))
        if entry and entry[0] == int(match.group(1)) and 10000 <= entry[0] < 100000:
            apps.add(entry)
    if not apps:
        raise ValueError('Missing valid ordinary-app hardware-buffer record')
    pos = 0
    while (pos := data.find(AUDIT, pos)) >= 0:
        end = data.find(b'\0', pos + len(AUDIT))
        if end < 0:
            raise ValueError('Unterminated app audit record')
        payload = data[pos:end+1]
        entry = record(data, pos, len(payload))
        if entry in apps and b'avc:  denied' in payload and CONTEXT in payload:
            raise ValueError('App still received a restricted Mesa property denial')
        pos = end + 1
    return apps

def self_test():
    def item(uid,pid,payload):
        return HEADER.pack(uid,pid,pid,1,1,1,len(payload)) + payload
    app = item(10043,77,b'\x04J72AppBuffer\0PASS real RGBA and RGBX hardware buffers uid=10043\0')
    denial = AUDIT + b'(1): avc:  denied { read } for' + CONTEXT + b'tclass=file\0'
    assert check(app) == {(10043,77)}
    try:
        check(app + item(10043,77,denial))
    except ValueError:
        pass
    else:
        raise SystemExit('Failed to reject same-app denial')
    assert check(app + item(10044,78,denial)) == {(10043,77)}
    print('PASS synthetic same-app denial rejected; other app did not contaminate result')

if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        self_test()
    elif len(sys.argv) == 2:
        path = Path(sys.argv[1]).resolve(strict=True)
        info = path.stat()
        if not path.is_relative_to(Path('/dev/shm')) or path.name != 'ram' or info.st_uid != os.getuid() or info.st_size != 2 << 30:
            raise SystemExit('Expected current user VM RAM in /dev/shm')
        with path.open('rb') as stream, mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
            try:
                check(data)
            except ValueError as exc:
                raise SystemExit(str(exc)) from None
        print('PASS no retained vendor Mesa property denial from the tested app')
        print(LIMIT)
    else:
        raise SystemExit('Expected --self-test or VM_RAM')
