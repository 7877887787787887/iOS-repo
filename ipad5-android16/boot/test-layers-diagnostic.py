#!/usr/bin/env python3
"""Compare diagnostics sources and validate the bound host-only candidate."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def main(base, combined, tablet, candidate):
    first, second = base / 'src', combined / 'src'
    a = {p.relative_to(first) for p in first.rglob('*') if p.is_file()}
    b = {p.relative_to(second) for p in second.rglob('*') if p.is_file()}
    require(a == b and Path('dumb_driver.c') in a, 'Source inventories differ')
    for path in a - {Path('dumb_driver.c')}:
        require((first / path).read_bytes() == (second / path).read_bytes(), 'Unexpected source change ' + str(path))
    with tempfile.TemporaryDirectory(prefix='j72t-layers-check-') as temp:
        root = Path(temp)
        (root / 'dumb_driver.c').write_bytes((first / 'dumb_driver.c').read_bytes())
        for patch in ('h4-adbe-yv12.patch', 'h4-adbe-fp16.patch', 'h4-adbe-rgb10.patch'):
            subprocess.run(['git', 'apply', '--no-index', str(HERE / patch)], cwd=root, check=True)
        require((root / 'dumb_driver.c').read_bytes() == (second / 'dumb_driver.c').read_bytes(),
                'Layer patches do not reproduce combined source')
        package = runpy.run_path(str(HERE / 'h4-layers-diagnostic-package.py'))['config']
        allocator = combined / 'libminigbm_gralloc.so'
        package['verify'](tablet, allocator, candidate)
        bad = root / 'bad-allocator.so'
        modified = bytearray(allocator.read_bytes())
        modified[-1] ^= 1
        bad.write_bytes(modified)
        try:
            package['verify'](tablet, bad, candidate)
        except ValueError:
            pass
        else:
            raise ValueError('Changed allocator accepted')
    delta = runpy.run_path(str(HERE / 'test-h4-prime-delta.py'))
    delta['main'].__globals__['pkg'] = package
    delta['main'](tablet, candidate)
    print('PASS combined source equals the mode-3 diagnostic plus the three pinned format patches')
    print('PASS bound host-only candidate verified and changed allocator rejected')
    print('LIMIT host tests only; no Android ADBE device, physical display or boot tested')

if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) != 5:
        raise SystemExit('Expected BASE_DIAGNOSTIC COMBINED_BUILD TABLET321 CANDIDATE')
    main(*(Path(arg).resolve(strict=True) for arg in sys.argv[1:]))
