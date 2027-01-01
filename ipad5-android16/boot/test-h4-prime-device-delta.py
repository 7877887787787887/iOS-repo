#!/usr/bin/env python3
"""Compare the pinned device-info candidate to the original vendor image."""
from pathlib import Path
import runpy
import sys

here = Path(__file__).resolve().parent
if __name__ == '__main__':
    args = sys.argv[1:]
    dumb = args[:1] == ['--dumb-device']
    args = args[1:] if dumb else args
    if len(args) != 2:
        raise SystemExit('Expected [--dumb-device] TABLET321 CANDIDATE')
    device = runpy.run_path(str(here / ('h4-dumb-device-package.py' if dumb else 'h4-prime-device-package.py')))
    delta = runpy.run_path(str(here / 'test-h4-prime-delta.py'))
    delta['main'].__globals__['pkg'] = device['config']
    delta['main'](*(Path(arg).absolute() for arg in args))
