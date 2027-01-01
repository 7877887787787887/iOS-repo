#!/usr/bin/env python3
"""Compare the pinned device-info candidate to the original vendor image."""
from pathlib import Path
import runpy
import sys

here = Path(__file__).resolve().parent
device = runpy.run_path(str(here / 'h4-prime-device-package.py'))
delta = runpy.run_path(str(here / 'test-h4-prime-delta.py'))
delta['main'].__globals__['pkg'] = device['config']
if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Expected TABLET321 CANDIDATE')
    delta['main'](*(Path(arg).absolute() for arg in sys.argv[1:]))
