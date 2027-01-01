#!/usr/bin/env python3
"""Build or verify a host-only diagnostic with CPU flexible-YUV support."""
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
module = runpy.run_path(str(HERE / 'h4-prime-diagnostic-package.py'))
config = module['build'].__globals__
config.update({
    'ALLOCATOR': '39004be8a1b4ae322118236a7a8a516f3048aea8956a9f106e7f1f807261c9a6',
    'ALLOCATOR_SIZE': 104928,
    'VENDOR': '6164a6b784a962853c785dbb2a1c26cfbd244173b3bfb066d9bd0490c76802ef',
    'INITRD': '642b569251f6162553c7cc409533637c3cd53645201872c28b18dc0017d4aa89',
    'PREINIT': '356bff293f326ca97a9b6faa78195744a6a99408a42e42d2f18acba124e0f89c',
    'LIST': 'ace95cc644b2bfe8d3372366b9488ae6172eab3fdc575b6f38f0c33b274c2bcb',
})
config['STAGE'] = 'j72t-android-stage-' + config['SYSTEM'][:8] + '-' + config['VENDOR'][:8]

if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) != 5 or sys.argv[1] not in ('build', 'verify'):
        raise SystemExit('Usage: h4-yuv-diagnostic-package.py build|verify TABLET321 ALLOCATOR OUTPUT')
    config[sys.argv[1]](*(Path(arg).absolute() for arg in sys.argv[2:]))
