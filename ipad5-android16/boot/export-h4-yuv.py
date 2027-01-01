#!/usr/bin/env python3
"""Build or verify the private, complete J72t YUV diagnostic archive."""
import hashlib
import os
from pathlib import Path
import runpy
import stat
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
package = runpy.run_path(str(HERE / 'h4-yuv-diagnostic-package.py'))['config']
base = package['INVENTORY']
PREFIX = 'j72t-yuv-diagnostic/'


def inventory():
    specs = dict(base)
    specs['pair/vendor.img'] = (128 << 20, package['VENDOR'])
    specs['trial/initrd'] = (14934848, package['INITRD'])
    specs['trial/images.sha256'] = (154, '62aae5e32e42ecdb0ce78f97181436dbb9a73eda2a3204bfa3a11330c04598fa')
    specs['trial/SHA256SUMS'] = (470, package['LIST'])
    return specs


def verify(archive):
    with zipfile.ZipFile(archive) as source:
        specs = inventory()
        if source.namelist() != [PREFIX + name for name in specs]:
            raise ValueError('Unexpected archive inventory')
        for name, (size, pin) in specs.items():
            info = source.getinfo(PREFIX + name)
            if info.file_size != size or not stat.S_ISREG(info.external_attr >> 16):
                raise ValueError('Unexpected member type or size')
            with source.open(info) as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != pin:
                    raise ValueError('Archive member checksum mismatch')
    print('PASS all nine J72t archive members match pinned images and boot files')
    print('LIMIT diagnostic candidate. Physical Android display and recovery remain unverified.')


def build(tablet, candidate, allocator, output):
    package['verify'](tablet, allocator, candidate)
    if os.path.lexists(output) or not output.parent.is_dir():
        raise ValueError('Expected unused archive path')
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.j72t-yuv-export-') as temporary:
        target = Path(temporary) / 'candidate.zip'
        with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED,
                             compresslevel=1, allowZip64=True) as archive:
            for name in inventory():
                path = (tablet / name if name == 'pair/system.img' else
                        candidate / 'vendor.img' if name == 'pair/vendor.img' else candidate / name)
                if not path.is_file() or path.is_symlink():
                    raise ValueError('Expected regular source file')
                info = zipfile.ZipInfo(PREFIX + name, date_time=(2027, 1, 1, 0, 0, 0))
                info.external_attr = (stat.S_IFREG | 0o400) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                with path.open('rb') as source, archive.open(info, 'w', force_zip64=True) as dest:
                    while data := source.read(4 << 20):
                        dest.write(data)
        verify(target)
        with target.open('rb') as stream:
            os.fsync(stream.fileno())
        os.link(target, output)
    print('PASS complete private diagnostic archive created')


if __name__ == '__main__':
    os.umask(0o077)
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == 'verify':
        verify(Path(args[1]))
    elif len(args) == 5 and args[0] == 'build':
        build(*(Path(value).absolute() for value in args[1:]))
    else:
        raise SystemExit('Expected build TABLET321 CANDIDATE ALLOCATOR NEW_ZIP or verify ZIP')
