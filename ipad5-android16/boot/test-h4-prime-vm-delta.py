#!/usr/bin/env python3
"""Compare the exact diagnostic vendor with its disposable VM adaptation.

This checks extracted names, types, modes and regular-file contents. SELinux
labels, filesystem metadata, device behavior and physical boot are outside
the comparison. Inputs are read-only; extraction is into temporary RAM.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

CANDIDATE = '10f33e860c8816bd68f13cce5e290b1c48d04b546fab98f1b7bb4583bed762e6'
VM_IMAGE = '1d07bc4416da990768e8f6129a1c0e42705a690f6296c6de18dbda936f8811cc'
YUV_CANDIDATE = '6164a6b784a962853c785dbb2a1c26cfbd244173b3bfb066d9bd0490c76802ef'
YUV_VM_IMAGE = '2eb5e5e44f4093b1c46255102a80394e9a63fad043ca5f59791354760f07eb93'
YUV_ALLOCATOR = '39004be8a1b4ae322118236a7a8a516f3048aea8956a9f106e7f1f807261c9a6'
EXPECTED = {
    'apex/com.android.hardware.audio.apex': 'changed',
    'bin/j72t-mapper-probe': 'added',
    'build.prop': 'changed',
    'etc/fs_config_dirs': 'removed',
    'etc/init/allocator.rc': 'changed',
    'etc/init/j72vm-clock.rc': 'added',
    'etc/j72vm-lights.sh': 'added',
    'etc/j72vm-pcm.dex': 'added',
    'etc/j72vm-power.sh': 'added',
    'etc/permissions/android.hardware.bluetooth.xml': 'removed',
    'etc/permissions/android.hardware.bluetooth_le.xml': 'removed',
    'lib64/libj72t_mapper5.so': 'added',
    'overlay': 'added',
    'overlay/J72tVmdisplay.apk': 'added',
    'overlay/J72tVmfallback.apk': 'added',
    'overlay/J72tVmhome.apk': 'added',
    'overlay/J72tVmidle.apk': 'added',
    'overlay/J72tVmminimum.apk': 'added',
    'overlay/J72tVmmotion.apk': 'added',
    'overlay/J72tVmpreviews.apk': 'added',
    'usr/idc/J72t_VM_Touchscreen.idc': 'added',
}


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def snapshot(root):
    result = {}
    for path in root.rglob('*'):
        mode = path.lstat().st_mode
        kind, permissions = stat.S_IFMT(mode), stat.S_IMODE(mode)
        content = digest(path) if stat.S_ISREG(mode) else os.readlink(path) if stat.S_ISLNK(mode) else None
        result[path.relative_to(root).as_posix()] = (kind, permissions, content)
    return result


def main(candidate, vm_image, *, yuv=False):
    pins = (YUV_CANDIDATE, YUV_VM_IMAGE) if yuv else (CANDIDATE, VM_IMAGE)
    for path, expected in zip((candidate, vm_image), pins):
        if path.is_symlink() or not path.is_file() or path.stat().st_size != 128 << 20 or digest(path) != expected:
            raise ValueError('Unexpected input image')
    if shutil.disk_usage('/dev/shm').free < 512 << 20:
        raise ValueError('Insufficient temporary RAM')
    debugfs = shutil.which('debugfs') or '/usr/sbin/debugfs'
    with tempfile.TemporaryDirectory(dir='/dev/shm', prefix='j72t-prime-vm-delta-') as tmp:
        trees = []
        for name, path in (('candidate', candidate), ('vm', vm_image)):
            target = Path(tmp) / name
            target.mkdir()
            process = subprocess.run([debugfs, '-R', f'rdump / {target}', path],
                                     check=True, capture_output=True, text=True,
                                     env={**os.environ, 'LC_ALL': 'C'})
            for line in (process.stdout + process.stderr).splitlines():
                if not (line.startswith('debugfs ') or re.match(
                    r'^(rdump|dump_file): Operation not permitted while changing ownership of ', line
                )):
                    raise ValueError('Incomplete debugfs extraction')
            trees.append(snapshot(target))
        before, after = trees
        if len(before) != 522 or len(after) != 534:
            raise ValueError('Incomplete or unexpected extraction')
        differences = {}
        for name in before.keys() | after.keys():
            if before.get(name) != after.get(name):
                differences[name] = 'added' if name not in before else 'removed' if name not in after else 'changed'
        if differences != EXPECTED:
            raise ValueError('Unexpected VM adaptation')
        if before['lib64/libminigbm_gralloc.so'] != after['lib64/libminigbm_gralloc.so']:
            raise ValueError('Diagnostic allocator differs')
        if yuv and before['lib64/libminigbm_gralloc.so'][2] != YUV_ALLOCATOR:
            raise ValueError('Unexpected YUV allocator')
    if yuv:
        print('PASS both images contain the pinned CPU flexible-YUV allocator')
    print('PASS exact candidate and VM vendor images verified')
    print('PASS 522 candidate paths compared; only 21 known VM adaptation paths differ')
    print('PASS diagnostic allocator bytes and extracted permissions match')
    print('LIMIT: labels, filesystem metadata and physical GPU behavior not tested')


if __name__ == '__main__':
    os.umask(0o077)
    yuv = sys.argv[1:2] == ['--yuv-diagnostic']
    args = sys.argv[2:] if yuv else sys.argv[1:]
    if len(args) != 2:
        raise SystemExit('Expected [--yuv-diagnostic] DIAGNOSTIC_VENDOR VM_VENDOR')
    main(*(Path(arg).absolute() for arg in args), yuv=yuv)
