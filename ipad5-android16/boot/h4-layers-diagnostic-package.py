#!/usr/bin/env python3
"""Build or verify a separate host-only display diagnostic with client formats."""
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
module = runpy.run_path(str(HERE / 'h4-prime-diagnostic-package.py'))
config = module['build'].__globals__
config.update({
    'ALLOCATOR': '486ab6b5c35fb1891bfb5f1c95d96a71e2f062fa832781da25d390fdb6ae8db0',
    'ALLOCATOR_SIZE': 104928,
    'VENDOR': '463f4524a1a8f5dbaa959a536b61aaa6644442e09cbb467675aee879f1ba3358',
    'INITRD': '45d20036ace89d6c74ae1d4bf9ca1611fabfdfb0a5afcfe4c4cc7f6fbf73e6b0',
    'PREINIT': 'ff949ce9dfe0573557232f99154a3fe7700a46a8ea281dc71e6e88b829c7296d',
    'LIST': '03f0fc6c8010538d4efcaa671b590f3df8109aef7d74ea53ea98123d5460223a',
})
config['STAGE'] = 'j72t-android-stage-' + config['SYSTEM'][:8] + '-' + config['VENDOR'][:8]

if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) != 5 or sys.argv[1] not in ('build', 'verify'):
        raise SystemExit('Usage: h4-layers-diagnostic-package.py build|verify TABLET321 ALLOCATOR OUTPUT')
    config[sys.argv[1]](*(Path(arg).absolute() for arg in sys.argv[2:]))
