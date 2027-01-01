#!/usr/bin/env python3
"""Build or verify the separate host-only PRIME device-info candidate.

This pins the enhanced diagnostic without changing the earlier candidate's
builder or installing anything. The original system image remains external.
"""
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
module = runpy.run_path(str(HERE / 'h4-prime-diagnostic-package.py'))
config = module['build'].__globals__
config.update({
    'ALLOCATOR': 'ec6f1b32d6a6c9c1d378bebd1013784998727c2eca1f5e8ccab878902832b1af',
    'ALLOCATOR_SIZE': 104928,
    'VENDOR': '1693c8fd6e15f3eb2749c5d9347068e628dee8b34ca31b36ac808a22b76e179d',
    'INITRD': '701649de7cca3b06922294d7336aa366143b6a01fc5a5e34234d2a54a31aafe2',
    'PREINIT': '95d287b8d7cda5d745d3f51430951cdb72a15ffa65abe34b3cd50879f5f5c9d6',
    'LIST': '2d5ef03772f04ac184324771b8278b4d31e512d0d4fc5fd7a9b4ed4df9f3fe4e',
})
config['STAGE'] = 'j72t-android-stage-' + config['SYSTEM'][:8] + '-' + config['VENDOR'][:8]

if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) != 5 or sys.argv[1] not in ('build', 'verify'):
        raise SystemExit('Usage: h4-prime-device-package.py build|verify TABLET321 ALLOCATOR OUTPUT')
    operation = config[sys.argv[1]]
    operation(*(Path(arg).absolute() for arg in sys.argv[2:]))
