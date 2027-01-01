#!/usr/bin/env python3
"""Exercise tablet navigation on an already-running, disposable H4 VM.

The VM launcher is responsible for verifying image hashes and VM adaptations.
This observer checks a rendered Home sample and drives the existing isolated
QMP/input test; it does not inspect or control an iPad.
"""
import contextlib
import json
import math
import mmap
import os
from pathlib import Path
import re
import runpy
import stat
import statistics
import sys
import time


@contextlib.contextmanager
def guest_memory(work):
    with os.fdopen(os.open(work / 'ram', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size != 2 << 30:
            raise ValueError('Unexpected guest memory file')
        with mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as ram:
            yield ram


def require_boot(ram, decoder):
    anchor = next(decoder['literal_offsets'](ram, b'Run /j72t-preinit as init process', 0), None)
    if anchor is None:
        raise ValueError('No J72t preinit record')
    kernel = ram[max(0, anchor - 200_000):anchor + 1_000_000]
    if b'enforcing=1 old_enforcing=0' not in kernel or b'processing action (sys.boot_completed=1)' not in kernel:
        raise ValueError('Missing enforcing SELinux or Android boot completion before input')


def timed_results(data, home_ms, focus_ms):
    actions = ('drawer return apps settings leave apps2 settings2 leave2 '
               'filemenu files fileexit filemenu2 files2 fileexit2 '
               'tapSettings homeSettings tapFiles homeFiles tapClock homeClock tapSearch homeSearch').split()
    if list(data) != actions or not 0 < home_ms <= focus_ms:
        raise ValueError('Missing or unordered Home, focus or navigation evidence')
    previous = focus_ms
    targets = {}
    for name in actions:
        row = data[name]
        start, match = row.get('input_since_boot_ms'), row.get('match_ms')
        if (any(type(v) not in (float, int) or not math.isfinite(v) for v in (start, match))
                or start < previous or match <= 0):
            raise ValueError('Missing or unordered target timing for ' + name)
        previous = targets[name] = round(start + match, 1)
    # The sampler rounds both times independently to 0.1 ms.
    if targets['drawer'] + 0.1 >= 30000:
        raise ValueError(f"Drawer target at {targets['drawer']} ms did not prove a sub-30-second boot")
    return targets


def main(work, tools, timeout, launch_ns=None):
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
    origin = None
    if launch_ns is not None:
        origin = launch_ns / 1e9
        if not 0 <= start - origin < timeout:
            raise ValueError('Invalid host monotonic launch timestamp')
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
    home = time.monotonic()
    print(f'PASS matching Home frame observed after {home - start:.3f} seconds of observation', flush=True)
    if origin is not None:
        home_ms = round((home - origin) * 1000, 1)
        print(f'VM launch to rendered Home {home_ms} ms', flush=True)
        check = runpy.run_path(str(tools / 'check-h4-systemui.py'))
        with guest_memory(work) as ram:
            require_boot(ram, check['decoder'])
            print(f'SELinux enforcing and boot completion observed by {time.monotonic() - origin:.4f} s',
                  flush=True)
            record = check['service_record'](ram, stable=True)
            while not check['launcher_focused'](ram, *record[:2]):
                if time.monotonic() - home > 5:
                    raise ValueError('No confirmed Launcher3 input focus')
                time.sleep(.05)
        focus_ms = round((time.monotonic() - origin) * 1000, 1)
        print(f'VM launch to observed Launcher3 focus {focus_ms} ms', flush=True)
    runner = runpy.run_path(str(tools / 'h4-input-check.py'))
    output = work / 'navigation'
    # Keep the detailed interaction trace and synthetic screenshots private.
    with (work / 'navigation.log').open('x') as trace, contextlib.redirect_stdout(trace):
        runner['run'](work, output, origin=origin, focus_delivered=origin is not None,
                      locate_drawer_home=origin is not None)
    data = json.loads((output / 'input.json').read_text())
    if len(data) != 22 or any(not isinstance(value, dict) for value in data.values()):
        raise ValueError('Expected all 22 interaction results')
    matches = [value['match_ms'] for value in data.values() if value.get('match_ms') is not None]
    print(f'PASS {len(data)} VM navigation actions; {len(matches)} recorded a target match during sampling')
    if matches:
        print(f'VM sampled target-match median {statistics.median(matches):.1f} ms')
    print('LIMIT: VM display and synthetic input; no physical iPad latency or GPU test')
    if origin is not None:
        targets = timed_results(data, home_ms, focus_ms)
        for name in ('drawer', 'return'):
            print(f'VM launch to first sampled {name} target {targets[name]} ms')
        with guest_memory(work) as ram:
            if check['decoder']['check_exit'](ram):
                raise ValueError('VM exit scan failed')
            if check['service_record'](ram, stable=True) != record:
                raise ValueError('SystemUI process changed during navigation')
            if not check['launcher_focused'](ram, *record[:2]):
                raise ValueError('No confirmed Launcher3 focus after final return')
        print('PASS rendered Home, confirmed focus and sampled drawer target before 30 seconds')


if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) not in (4, 5):
        raise SystemExit('Expected VM_WORKSPACE VM_TOOLS HOME_TIMEOUT_SECONDS [LAUNCH_MONOTONIC_NS]')
    main(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]),
         int(sys.argv[4]) if len(sys.argv) == 5 else None)
