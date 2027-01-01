#!/usr/bin/env python3
"""Verify an ordinary Android app's CPU YUV test in captured VM RAM."""
import mmap
import os
from pathlib import Path
import re
import runpy
import struct
import sys

HEADER = struct.Struct('<IIIQIIH')
APP = re.compile(rb'\x04J72AppBuffer\x00PASS real RGBA and RGBX hardware buffers uid=([0-9]+)\x00')

def entry(data, offset, size):
    if offset < HEADER.size: return None
    uid,pid,tid,seq,sec,ns,length = HEADER.unpack_from(data, offset - HEADER.size)
    if not pid or not tid or not seq or not sec or ns >= 1000000000 or length != size: return None
    return uid,pid,seq

def check(data, mode):
    reader = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
    for fields, body in reader["app_entries"](data, b"J72AppBuffer"):
        match = APP.fullmatch(body)
        uid, pid, _, sequence, sec, _, _ = fields
        if not match or not sec or uid != int(match.group(1)) or not 10000 <= uid < 100000:
            continue
        if mode == '--success':
            needle = b'\x04J72AppYuv\0PASS flexible YUV three-plane CPU readback uid=' + str(uid).encode() + b'\0'
        else:
            needle = b'\x05J72AppYuv\0FAIL flexible YUV stage=1 uid=' + str(uid).encode() + b'\0'
        offset=0
        while (offset := data.find(needle, offset)) >= 0:
            event=entry(data,offset,len(needle))
            if event and event[0] == uid and event[1] == pid and event[2] > sequence:
                return
            offset += len(needle)
    raise ValueError('Missing matching ordered app YUV ' + mode[2:] + ' record')

def selftest():
    def rec(payload, seq=1, uid=10043, pid=42):
        return HEADER.pack(uid,pid,pid,seq,1,1,len(payload))+payload
    app=rec(b'\x04J72AppBuffer\0PASS real RGBA and RGBX hardware buffers uid=10043\0')
    passed=b'\x04J72AppYuv\0PASS flexible YUV three-plane CPU readback uid=10043\0'
    failed=b'\x05J72AppYuv\0FAIL flexible YUV stage=1 uid=10043\0'
    check(app+rec(passed,2),'--success')
    check(app+rec(failed,2),'--allocation-failure')
    for data, mode in ((app+rec(failed,2),'--success'), (app+rec(passed,2,10043,43),'--success'), (app+rec(passed,1),'--success')):
        try: check(data,mode)
        except ValueError: continue
        raise ValueError('Accepted wrong YUV outcome, PID, or ordering')
    print('PASS YUV verifier accepts correct result and rejects wrong outcome, PID and ordering')

if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        selftest()
    elif len(sys.argv) == 3 and sys.argv[1] in ('--success','--allocation-failure'):
        path=Path(sys.argv[2]).resolve(strict=True); info=path.stat()
        if not path.is_relative_to(Path('/dev/shm')) or path.name != 'ram' or info.st_uid != os.getuid() or info.st_size != 2 << 30:
            raise SystemExit('Expected current user VM RAM in /dev/shm')
        with path.open('rb') as stream, mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
            try: check(data,sys.argv[1])
            except ValueError as exc: raise SystemExit(str(exc)) from None
        print('PASS matching ordinary-app YUV ' + ('three-plane CPU readback' if sys.argv[1] == '--success' else 'allocation-failure control'))
        print('LIMIT virtual hardware; no iPad, GPU YUV import or physical video tested')
    else:
        raise SystemExit('Expected --self-test or --success|--allocation-failure VM_RAM')
