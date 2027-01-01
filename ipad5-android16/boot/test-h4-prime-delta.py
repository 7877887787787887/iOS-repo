#!/usr/bin/env python3
"""Compare extracted original and diagnostic vendor images in temporary RAM."""
import os
from pathlib import Path
import runpy
import shutil
import stat
import sys
import tempfile

HERE = Path(__file__).resolve().parent
pkg = runpy.run_path(str(HERE / 'h4-prime-diagnostic-package.py'))
audit = runpy.run_path(str(HERE / 'audit-h4-package.py'))
snapshot = runpy.run_path(str(HERE / 'check-h4-tablet-delta.py'))['snapshot']


def main(source, candidate):
    old = source / 'pair/vendor.img'
    new = candidate / 'vendor.img'
    pkg['check_file'](old, 128 << 20, pkg['BASE_VENDOR'])
    pkg['check_file'](new, 128 << 20, pkg['VENDOR'])
    pkg['require'](shutil.disk_usage('/dev/shm').free > 512 << 20, 'Need temporary RAM')
    with tempfile.TemporaryDirectory(dir='/dev/shm', prefix='j72t-prime-delta-') as tmp:
        first, second = Path(tmp) / 'before', Path(tmp) / 'after'
        audit['extract'](old, first)
        audit['extract'](new, second)
        before, after = snapshot(first), snapshot(second)
        pkg['require'](before.keys() == after.keys(), 'Vendor path inventory changed')
        changed = {name: after[name] for name in before if before[name] != after[name]}
        expected = {'/lib64/libminigbm_gralloc.so': (stat.S_IFREG, pkg['ALLOCATOR'])}
        pkg['require'](changed == expected, 'Unexpected vendor contents changed')
        print('PASS', len(before), 'vendor paths checked; only the allocator content changed')


if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) != 3:
        raise SystemExit('Expected TABLET321 CANDIDATE')
    main(*(Path(arg).absolute() for arg in sys.argv[1:]))
