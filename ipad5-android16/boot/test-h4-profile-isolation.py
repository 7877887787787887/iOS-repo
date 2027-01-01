#!/usr/bin/env python3
"""Offline isolation test for the four pinned Orchard trial profiles."""
import io
from pathlib import Path
import runpy
import sys

if len(sys.argv) != 5:
    raise SystemExit('Expected LAUNCH104 TABLET321 PRIME DISPLAY package directories')
profiles = ('launch104', 'tablet321', 'prime-diagnostic', 'display-diagnostic')
app = runpy.run_path(str(Path(__file__).resolve().parent / 'orchard-panel-entry.py'))
names = app['LAUNCH_NAMES']
root = '00000000-0000-0000-0000-000000000001'
tags = set()
for profile, name in zip(profiles, sys.argv[1:]):
    trial = Path(name).resolve(strict=True) / 'trial'
    data = (trial / 'SHA256SUMS').read_bytes() + b''.join((trial / f).read_bytes() for f in names)
    files = app['read_launch'](io.BytesIO(data), profile)
    tag, blobs, entry = app['launch_files'](files, root, profile)
    if tag in tags or not blobs or root not in entry:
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
print('PASS all four pinned trial streams and unique synthetic entries')
print('PASS all 12 cross-profile substitutions rejected')
print('LIMIT offline payloads only; no physical boot volume or iPad checked')
