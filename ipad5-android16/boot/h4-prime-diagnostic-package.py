#!/usr/bin/env python3
"""Build a separate host-only tablet321 PRIME diagnostic package.

The candidate contains a new vendor image and bound trial files. Its system
image is an externally supplied, hash-verified tablet321 image; it is never
modified or copied by this tool. Nothing is installed on the iPad.
"""
import ctypes
import gzip
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TABLET = runpy.run_path(str(HERE / 'h4-tablet-codec.py'))
IMAGES = runpy.run_path(str(HERE / 'responsive-images.py'))
INVENTORY = runpy.run_path(str(HERE / 'export-h4-check.py'))['inventory']('tablet321')
require = TABLET['require']
sha = TABLET['sha']
SYSTEM = TABLET['PAIR']['system.img']
BASE_VENDOR = TABLET['PAIR']['vendor.img']
BASE_ALLOCATOR = '56d08ffbb9427607b9da0586e6e608f5cda6abe6ea918780d2f1fd54d9e555cd'
ALLOCATOR = '5ceea17f41015df616f62710046476d4402aa5af35383e3f3d12c4188cc6cff9'
ALLOCATOR_SIZE = 104920
VENDOR = '10f33e860c8816bd68f13cce5e290b1c48d04b546fab98f1b7bb4583bed762e6'
INITRD = 'e0e202e8e3f598dc560b75275894fbedc9eba0b233a4d94c29674a837ea41cb2'
PREINIT = '1cd24f1ecc2a7f412b6fd01dfbe2b760c60c8c857020601e3b64d181d08aa384'
LIST = '6af9c6a1003631d35ccb3e4e9ccf6dc564e20d3dc4b57c4125b349c58e3ea8ed'
STAGE = 'j72t-android-stage-' + SYSTEM[:8] + '-' + VENDOR[:8]
TRIAL_NAMES = ('linux', 'initrd', 's8003-j72t.dtb', 'images.sha256', 'required-args.txt', 'HOST-ONLY.txt')
REFERENCE = ('Host-only diagnostic; no installer or boot entry.\n'
             'Use the original verified tablet321 system.img with SHA-256:\n' + SYSTEM + '\n').encode()


def check_file(path, size, pin):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == size,
            'Missing or wrong-sized regular file ' + path.name)
    require(IMAGES['digest'](path) == pin, 'Changed file ' + path.name)


def source_files(source):
    require(source.is_dir() and not source.is_symlink(), 'Expected tablet321 directory')
    for rel, (size, pin) in INVENTORY.items():
        path = source / rel
        require(not path.parent.is_symlink(), 'Unexpected package symlink')
        check_file(path, size, pin)
    trial = source / 'trial'
    data = {name: (trial / name).read_bytes() for name in TRIAL_NAMES}
    pair, members, _ = TABLET['c']['verify_inputs'](
        data['linux'], data['initrd'], TABLET['dual']['KERNEL'], TABLET['INITRD'])
    require(pair == TABLET['PAIR'] and members['images.sha256'] == data['images.sha256'],
            'Wrong original binding')
    old_stage = TABLET['image_root'](members['j72t-preinit'], pair).name.encode()
    require(members['j72t-preinit'].count(old_stage) == 4
            and data['images.sha256'].count(BASE_VENDOR.encode()) == 1, 'Unexpected source bindings')
    edits = {'j72t-preinit': members['j72t-preinit'].replace(old_stage, STAGE.encode()),
             'images.sha256': data['images.sha256'].replace(BASE_VENDOR.encode(), VENDOR.encode())}
    require(sha(edits['j72t-preinit']) == PREINIT, 'Unexpected diagnostic preinit')
    data['images.sha256'] = edits['images.sha256']
    data['initrd'] = TABLET['dual']['merge']['replace'](gzip.decompress(data['initrd']), edits)
    require(sha(data['initrd']) == INITRD, 'Unexpected diagnostic initrd')
    bound, actual, _ = TABLET['c']['verify_inputs'](
        data['linux'], data['initrd'], TABLET['dual']['KERNEL'], INITRD)
    require(bound == {'system.img': SYSTEM, 'vendor.img': VENDOR}
            and actual == {**members, **edits}, 'Diagnostic recovery contents differ')
    require(actual['j72t-preinit'].count(STAGE.encode()) == 4, 'Wrong diagnostic stage path')
    listing = ''.join(f'{sha(data[name])}  {name}\n' for name in TRIAL_NAMES).encode()
    require(sha(listing) == LIST, 'Unexpected diagnostic trial inventory')
    return {**data, 'SHA256SUMS': listing}


def verify(source, allocator, output):
    expected = source_files(source)
    check_file(allocator, ALLOCATOR_SIZE, ALLOCATOR)
    require(output.is_dir() and not output.is_symlink(), 'Expected candidate directory')
    require({p.name for p in output.iterdir()} == {'trial', 'vendor.img', 'SYSTEM-REFERENCE.txt'},
            'Unexpected candidate contents')
    reference, trial = output / 'SYSTEM-REFERENCE.txt', output / 'trial'
    require(reference.is_file() and not reference.is_symlink() and reference.read_bytes() == REFERENCE,
            'Wrong system reference')
    require(trial.is_dir() and not trial.is_symlink() and
            {p.name for p in trial.iterdir()} == set(expected), 'Wrong trial inventory')
    for name, body in expected.items():
        path = output / 'trial' / name
        require(path.is_file() and not path.is_symlink() and path.read_bytes() == body,
                'Changed trial file ' + name)
    vendor = output / 'vendor.img'
    check_file(vendor, 128 << 20, VENDOR)
    result = subprocess.run(['debugfs', '-R', 'cat /lib64/libminigbm_gralloc.so', vendor],
                            check=True, capture_output=True).stdout
    require(sha(result) == ALLOCATOR, 'Diagnostic allocator missing')
    subprocess.run(['e2fsck', '-fn', vendor], check=True, capture_output=True)
    print('PASS candidate vendor, initrd binding, recovery contents and external system reference')


def build(source, allocator, output):
    require(not os.path.lexists(output), 'Use an unused private output path')
    data = source_files(source)
    check_file(allocator, ALLOCATOR_SIZE, ALLOCATOR)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.j72t-prime-') as temporary:
        work = Path(temporary) / 'candidate'
        work.mkdir(mode=0o700)
        vendor = work / 'vendor.img'
        shutil.copyfile(source / 'pair/vendor.img', vendor)
        require(IMAGES['digest'](vendor) == BASE_VENDOR, 'Wrong vendor copy')
        replacement = allocator.read_bytes()
        IMAGES['update'](vendor, '/lib64/libminigbm_gralloc.so', 'same_process_hal_file',
                         BASE_ALLOCATOR, lambda _: replacement)
        require(IMAGES['digest'](vendor) == VENDOR, 'Unexpected vendor output')
        trial = work / 'trial'
        trial.mkdir(mode=0o700)
        for name, body in data.items():
            path = trial / name
            path.write_bytes(body)
            path.chmod(0o400)
        (work / 'SYSTEM-REFERENCE.txt').write_bytes(REFERENCE)
        (work / 'SYSTEM-REFERENCE.txt').chmod(0o400)
        verify(source, allocator, work)
        # Flush the candidate before publishing its directory atomically.
        for path in [vendor, work / 'SYSTEM-REFERENCE.txt', *(trial / name for name in data)]:
            with path.open('rb') as stream:
                os.fsync(stream.fileno())
        for directory in (trial, work):
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        rename = ctypes.CDLL(None, use_errno=True).renameat2
        if rename(-100, os.fsencode(work), -100, os.fsencode(output), 1):
            raise OSError(ctypes.get_errno(), 'Cannot publish new candidate')
        parent = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    print('PASS private host-only diagnostic package created; original system image unchanged')


if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv) != 5 or sys.argv[1] not in ('build', 'verify'):
        raise SystemExit('Usage: h4-prime-diagnostic-package.py build|verify TABLET321 ALLOCATOR OUTPUT')
    operation = build if sys.argv[1] == 'build' else verify
    operation(*(Path(arg).absolute() for arg in sys.argv[2:]))
