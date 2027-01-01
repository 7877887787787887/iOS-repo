#!/usr/bin/env python3
"""Build or verify the host-only local-display and PRIME diagnostic candidate."""
import os
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
module = runpy.run_path(str(HERE / 'h4-prime-diagnostic-package.py'))
config = module['build'].__globals__
config.update({
    'ALLOCATOR': '7ae35a3b66fbc64ede09610461d2b91dededc348021b9e68b6f42dd3abdd5308',
    'ALLOCATOR_SIZE': 104928,
    'VENDOR': 'f11dd516abee5ed7b12cd54766975ab361fe152e0be8367c501541b4b0f99f54',
    'INITRD': '8ac038be49b7ed6d393288b5f368b3b40240c12e613627653119869d393776cd',
    'PREINIT': 'd264ef457c459109b7eba74e9bf9e567dff5030af3443c94dcfb28c769201a83',
    'LIST': '4c10ce1e97143931bb1de869e11ff8f0bd803155a86bf51fdb19995c2aa2efaa',
})
config['STAGE'] = 'j72t-android-stage-' + config['SYSTEM'][:8] + '-' + config['VENDOR'][:8]

if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) != 5 or sys.argv[1] not in ('build', 'verify'):
        raise SystemExit('Usage: h4-dumb-device-package.py build|verify TABLET321 ALLOCATOR OUTPUT')
    config[sys.argv[1]](*(Path(arg).absolute() for arg in sys.argv[2:]))
