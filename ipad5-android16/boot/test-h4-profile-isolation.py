#!/usr/bin/env python3
"""Offline isolation test for the pinned Orchard trial profiles."""
import io
from pathlib import Path
import runpy
import sys
import uuid

if not 6 <= len(sys.argv) <= 24:
    raise SystemExit('Expected LAUNCH104 TABLET321 PRIME DISPLAY LAYERS [YUV [SEARCH [STARTUP [PREOPT [PANEL [REVALIDATE [BANDS [SHADE [LIFT [FADE [ROWS [WORKSPACE [OPAQUE [FLAT_FADE [RESTORE [BAR_BLEND [SCROLL_TILES [LAUNCH_ROWS]]]]]]]]]]]]]]]]]] package directories')
expected = {'launch104': '65acc02e', 'tablet321': 'db861783', 'prime-diagnostic': 'e0e202e8',
            'display-diagnostic': 'f11dd516', 'layers-diagnostic': '45d20036',
            'yuv-diagnostic': '642b5692', 'search-diagnostic': '53f868ed',
            'startup-diagnostic': '8fb2d503', 'preopt-diagnostic': 'ac2ad69a',
            'panel-diagnostic': '6e61bb14', 'revalidate-diagnostic': 'bbb83152',
            'bands-diagnostic': '438bfb88', 'shade-diagnostic': '527ba329',
            'lift-diagnostic': '44260bc1', 'fade-diagnostic': 'd159db81', 'rows-diagnostic': 'ee40d88b',
            'workspace-diagnostic': '2168a955', 'opaque-diagnostic': '9f83a61d',
            'flat-fade-diagnostic': '51b0adcf', 'restore-diagnostic': 'a3bfeee3',
            'bar-blend-diagnostic': 'aae2c13d',
            'scroll-tiles-diagnostic': '1c95d6bb',
            'launch-rows-diagnostic': 'b0fac37a'}
profiles = tuple(expected)[:len(sys.argv)-1]
app = runpy.run_path(str(Path(__file__).resolve().parent / 'orchard-panel-entry.py'))
if set(app['LAUNCH_PROFILES']) != set(expected):
    raise SystemExit('Unrecognized launch profile or missing entry')
names = app['LAUNCH_NAMES']
root = str(uuid.UUID(int=1))
tags = set()
for profile, name in zip(profiles, sys.argv[1:]):
    trial = Path(name).resolve(strict=True) / 'trial'
    data = (trial / 'SHA256SUMS').read_bytes() + b''.join((trial / f).read_bytes() for f in names)
    files = app['read_launch'](io.BytesIO(data), profile)
    tag, blobs, entry = app['launch_files'](files, root, profile)
    if tag != 'dev-j72t-android-' + expected[profile] or tag in tags or not blobs or root not in entry:
        raise SystemExit('Profile entry is not unique or correctly bound')
    tags.add(tag)
    for other in profiles:
        if other == profile:
            continue
        try:
            app['read_launch'](io.BytesIO(data), other)
        except (RuntimeError, ValueError):
            continue
        raise SystemExit(f'{profile} was accepted as {other}')
print(f'PASS all {len(profiles)} pinned trial streams and expected unique synthetic entries')
print(f'PASS all {len(profiles) * (len(profiles)-1)} cross-profile substitutions rejected')
print('LIMIT offline payloads only; no physical boot volume or iPad checked')
