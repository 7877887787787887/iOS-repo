#!/usr/bin/env python3
"""Cross-compile the changed experimental PowerVR source without editing a build."""
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

if len(sys.argv) != 4:
    raise SystemExit('Usage: test-pvr-ahb-android-compile.py AOSP PREPARED_MESA MESA_BUILD')
aosp, prepared, build = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
mesa = aosp / 'external/mesa3d'
ninja = aosp / 'prebuilts/build-tools/linux-x86/bin/ninja'
here = Path(__file__).resolve().parent
head = subprocess.check_output(['git', '-C', str(mesa), 'rev-parse', 'HEAD'], text=True).strip()
if head != '1ab807486dbc8cd2a1bb6c10d2ebebc5e545faca':
    raise SystemExit('Unexpected Mesa source revision')
files = ('src/imagination/vulkan/pvr_private.h', 'src/imagination/vulkan/pvr_device.c',
         'src/imagination/vulkan/pvr_image.c', 'src/vulkan/runtime/vk_android.c')
target = 'src/imagination/vulkan/libvulkan_powervr_mesa.so.p/pvr_device.c.o'
with tempfile.TemporaryDirectory(prefix='j72t-pvr-compile-') as tmp:
    root = Path(tmp)
    for name in files:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(mesa / name, root / name)
    with (here / 'pvr-ahb-import-experimental.patch').open('rb') as patch:
        subprocess.run(['patch', '-s', '-d', str(root), '-p1'], stdin=patch, check=True)
    for name in files:
        current = (root / name).read_text()
        if name.endswith('/pvr_device.c'):
            start = current.index('      /* A matching reported allocationSize')
            end = current.index('      ahb_fd.sType = ', start)
            current = current[:start] + current[end:]
            current = current.replace(
                '         bool plane_fd_matches = !layout_result && layout.num_planes == 1 &&\n'
                '                                 layout.fds[0] == handle->data[0];\n'
                '         bool layout_ok = !unknown && plane_fd_matches &&\n',
                '         bool layout_ok = !unknown && layout.num_planes == 1 &&\n')
            current = current.replace('         if (unknown && plane_fd_matches)\n', '         if (unknown)\n')
        if current != (prepared / name).read_text():
            raise SystemExit('Prepared Mesa source differs from the expected prior build: ' + name)
    commands = subprocess.check_output([str(ninja), '-C', str(build), '-t', 'commands', target], text=True)
    args = shlex.split(commands.splitlines()[-1])
    output = root / 'pvr_device.o'
    args[args.index('-o') + 1] = str(output)
    args[args.index('-c') + 1] = str(root / 'src/imagination/vulkan/pvr_device.c')
    for opt in ('-MF', '-MQ', '-MT'):
        if opt in args:
            at = args.index(opt)
            del args[at:at + 2]
    subprocess.run(args, cwd=build, check=True)
    if not output.is_file() or output.stat().st_size == 0:
        raise SystemExit('No cross-compiled object')
print('PASS pinned experimental PowerVR device source cross-compiles for Android ARM64')
print('LIMIT object-only compile; no physical GPU execution or extension advertisement')
