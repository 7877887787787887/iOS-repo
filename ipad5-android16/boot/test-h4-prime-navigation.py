#!/usr/bin/env python3
"""Exercise tablet navigation on an already-running, disposable H4 VM.

The VM launcher is responsible for verifying image hashes and VM adaptations.
This observer checks a rendered Home sample and drives the existing isolated
QMP/input test; it does not inspect or control an iPad.
"""
import contextlib
import json
import os
from pathlib import Path
import re
import runpy
import statistics
import sys
import time


def main(work, tools, timeout):
    work = work.resolve(strict=True)
    tools = tools.resolve(strict=True)
    if (work.parent != Path('/dev/shm') or not re.fullmatch(r'j72t-staged-[a-zA-Z0-9]{8}', work.name)
            or work.stat().st_uid != os.getuid() or work.stat().st_mode & 0o077
            or not 1 <= timeout <= 120):
        raise ValueError('Expected a private disposable H4 VM workspace')
    # Fixed settings match the tablet Canvas launcher and app fixture.
    for key in ('J72T_VM_TABLET_STYLE', 'J72T_VM_LAUNCHER_CANVAS', 'J72T_VM_APP_CANVAS',
                'J72T_VM_CLOCK_CANVAS', 'J72T_VM_BOUND_TABLET', 'J72T_VM_NO_ANIM',
                'J72T_VM_SETTINGS_TEST', 'J72T_VM_FILES_TEST', 'J72T_VM_SHORTCUT_TEST'):
        os.environ[key] = '1'
    for key in ('J72T_VM_NAV_TEST', 'J72T_VM_SWIPE_TEST', 'J72T_VM_POWER',
                'J72T_VM_DISPLAY_CYCLE', 'J72T_VM_RECORD_TOUR'):
        os.environ.pop(key, None)
    preview = runpy.run_path(str(tools / 'read-vkms-preview.py'))
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        try:
            _, _, fmt, _, rgb = preview['snapshot'](work)
            if preview['launcher_sample'](fmt, rgb):
                break
        except (FileNotFoundError, OSError, SystemExit):
            pass
        time.sleep(.1)
    else:
        raise TimeoutError('No matching rendered Home frame before deadline')
    print(f'PASS matching Home frame observed within {time.monotonic() - start:.1f} seconds of observation', flush=True)
    runner = runpy.run_path(str(tools / 'h4-input-check.py'))
    output = work / 'navigation'
    # Keep the detailed interaction trace and synthetic screenshots private.
    with (work / 'navigation.log').open('x') as trace, contextlib.redirect_stdout(trace):
        runner['run'](work, output, focus_delivered=False)
    data = json.loads((output / 'input.json').read_text())
    if len(data) != 22 or any(not isinstance(value, dict) for value in data.values()):
        raise ValueError('Expected all 22 interaction results')
    matches = [value['match_ms'] for value in data.values() if value.get('match_ms') is not None]
    print(f'PASS {len(data)} VM navigation actions; {len(matches)} recorded a target match during sampling')
    if matches:
        print(f'VM sampled target-match median {statistics.median(matches):.1f} ms')
    print('LIMIT: VM display and synthetic input; no physical iPad latency or GPU test')


if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) != 4:
        raise SystemExit('Expected VM_WORKSPACE VM_TOOLS HOME_TIMEOUT_SECONDS')
    main(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
