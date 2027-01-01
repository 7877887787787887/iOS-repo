#!/usr/bin/env python3
"""Reproduce the disposable VM vendor from the pinned PRIME VM and YUV allocator."""
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
pins = runpy.run_path(str(HERE / 'test-h4-prime-vm-delta.py'))
images = runpy.run_path(str(HERE / 'responsive-images.py'))
previous = '5ceea17f41015df616f62710046476d4402aa5af35383e3f3d12c4188cc6cff9'


def build(base, allocator, output):
    for path, size, pin in ((base, 128 << 20, pins['VM_IMAGE']),
                            (allocator, 104928, pins['YUV_ALLOCATOR'])):
        if (path.is_symlink() or not path.is_file() or path.stat().st_size != size
                or pins['digest'](path) != pin):
            raise ValueError('Unexpected VM base or allocator')
    if os.path.lexists(output) or not output.parent.is_dir():
        raise ValueError('Expected unused output in existing private directory')
    # Modify only a temporary regular file. Publish the verified result without replacement.
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.j72t-yuv-vm-') as tmp:
        vendor = Path(tmp) / 'vendor.img'
        shutil.copyfile(base, vendor)
        if pins['digest'](vendor) != pins['VM_IMAGE']:
            raise ValueError('Base changed during copy')
        images['update'](vendor, '/lib64/libminigbm_gralloc.so', 'same_process_hal_file',
                         previous, lambda _: allocator.read_bytes())
        if pins['digest'](vendor) != pins['YUV_VM_IMAGE']:
            raise ValueError('VM vendor mismatch')
        os.link(vendor, output)
    print('PASS reproduced VM vendor', pins['YUV_VM_IMAGE'])
    print('LIMIT adapted VM image only. Never install this file on the iPad.')


if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) != 4:
        raise SystemExit('Expected PRIME_VM_VENDOR YUV_ALLOCATOR NEW_VM_VENDOR')
    build(*(Path(arg).absolute() for arg in sys.argv[1:]))
