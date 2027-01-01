#!/usr/bin/env python3
"""Link a private experimental ARM64 ICD from verified existing build objects.

Not a release build or installer. The caller must use an unused output path.
"""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

options = ('--vm-hook', '--vm-app-property', '--app-property', '--vm-fallback-fd-guard',
           '--fallback-fd-guard', '--vm-image-control', '--vm-adbe-pitch', '--adbe-pitch',
           '--vm-bind-control', '--vm-adbe-bind', '--adbe-bind')
if len(sys.argv) not in (5, 6) or (len(sys.argv) == 6 and sys.argv[5] not in options):
    raise SystemExit('Usage: build-pvr-ahb-bounds-icd.py AOSP PREPARED_MESA MESA_BUILD NEW_OUTPUT [' +
                     '|'.join(options) + ']')
option = sys.argv[5] if len(sys.argv) == 6 else ''
bind_test = option in ('--vm-bind-control', '--vm-adbe-bind')
bind_fix = option in ('--vm-adbe-bind', '--adbe-bind')
real_images = bind_test or option in ('--vm-image-control', '--vm-adbe-pitch')
adbe_pitch = bind_test or bind_fix or option in ('--vm-adbe-pitch', '--adbe-pitch')
vm_hook = option.startswith('--vm-')
fallback_guard = real_images or adbe_pitch or option in ('--vm-fallback-fd-guard', '--fallback-fd-guard')
app_property = fallback_guard or option in ('--vm-app-property', '--app-property')
aosp, prepared, build = (Path(arg).resolve(strict=True) for arg in sys.argv[1:4])
output = Path(sys.argv[4]).absolute()
if os.path.lexists(output) or not output.parent.is_dir():
    raise SystemExit('Expected an unused output path in an existing directory')
mesa = aosp / 'external/mesa3d'
ninja = aosp / 'prebuilts/build-tools/linux-x86/bin/ninja'
tc = aosp / 'prebuilts/clang/host/linux-x86/clang-r547379/bin'
here = Path(__file__).resolve().parent
head = subprocess.check_output(['git', '-C', str(mesa), 'rev-parse', 'HEAD'], text=True).strip()
if head != '1ab807486dbc8cd2a1bb6c10d2ebebc5e545faca':
    raise SystemExit('Unexpected Mesa revision')
files = ('src/imagination/vulkan/pvr_private.h', 'src/imagination/vulkan/pvr_device.c',
         'src/imagination/vulkan/pvr_image.c', 'src/vulkan/runtime/vk_android.c')
obj = 'src/imagination/vulkan/libvulkan_powervr_mesa.so.p/pvr_device.c.o'
lib = 'src/imagination/vulkan/libvulkan_powervr_mesa.so'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def command(target):
    lines = subprocess.check_output([str(ninja), '-C', str(build), '-t', 'commands', target], text=True).splitlines()
    return shlex.split(lines[-1])

def compile_to(args, out):
    args = list(args)
    args[args.index('-o') + 1] = str(out)
    for option in ('-MF', '-MQ', '-MT'):
        if option in args:
            index = args.index(option)
            del args[index:index + 2]
    subprocess.run(args, cwd=build, check=True)

def dynamic(path):
    data = subprocess.check_output([str(tc / 'llvm-readelf'), '-d', str(path)], text=True)
    return re.findall(r'\((?:NEEDED|SONAME)\).*?\[([^]]+)\]', data), data

def exports(path):
    lines = subprocess.check_output([str(tc / 'llvm-nm'), '-D', '--defined-only', '--format=posix', str(path)], text=True).splitlines()
    return sorted(tuple(line.split()[:2]) for line in lines)

os.umask(0o077)
with tempfile.TemporaryDirectory(prefix='.j72t-pvr-icd-', dir=output.parent) as tmp:
    root = Path(tmp)
    for name in files:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(mesa / name, root / name)
    with (here / 'pvr-ahb-import-experimental.patch').open('rb') as patch:
        subprocess.run(['patch', '-s', '-d', str(root), '-p1'], stdin=patch, check=True)
    for name in files:
        actual = (root / name).read_text()
        if name.endswith('/pvr_device.c'):
            start = actual.index('      /* A matching reported allocationSize')
            end = actual.index('      ahb_fd.sType = ', start)
            actual = actual[:start] + actual[end:]
            actual = actual.replace(
                '         bool plane_fd_matches = !layout_result && layout.num_planes == 1 &&\n'
                '                                 layout.fds[0] == handle->data[0];\n'
                '         bool layout_ok = !unknown && plane_fd_matches &&\n',
                '         bool layout_ok = !unknown && layout.num_planes == 1 &&\n')
            actual = actual.replace('         if (unknown && plane_fd_matches)\n', '         if (unknown)\n')
        if actual != (prepared / name).read_text():
            raise SystemExit('Prepared source differs from expected prior source: ' + name)
    old_object = root / 'previous.o'
    compile_args = command(obj)
    compile_to(compile_args, old_object)
    if sha(old_object) != sha(build / obj):
        raise SystemExit('Existing PowerVR object does not match its prepared source')
    if vm_hook:
        device_source = root / 'src/imagination/vulkan/pvr_device.c'
        text = device_source.read_text()
        anchor = '   dlclose(lib);\n   return valid;\n}\n#endif\n'
        hook = (here / 'pvr-ahb-vm-mapper-hook.inc').read_text()
        if real_images:
            # Keep the legacy hook byte-for-byte reproducible, including the
            # source line numbers used in the ICD's error messages.
            compile_args.extend(['-DJ72_VM_REAL_IMAGES', '-I' + str(here)])
            if bind_test:
                compile_args.append('-DJ72_VM_BIND')
            declaration = ('__attribute__((visibility("default")))\n'
                           'int j72_pvr_vm_probe_import(struct AHardwareBuffer *buffer);')
            tail = '   return 0;\n}\n'
            if hook.count(declaration) != 1 or not hook.endswith(tail):
                raise SystemExit('Unexpected VM buffer import probe')
            hook = hook.replace(declaration, '''#ifdef J72_VM_REAL_IMAGES
#include "pvr-ahb-vm-image.inc"
#endif

''' + declaration)
            hook = hook[:-len(tail)] + '''#ifdef J72_VM_REAL_IMAGES
   return j72_vm_images(&device);
#else
   return 0;
#endif
}
'''
        if text.count(anchor) != 1:
            raise SystemExit('Unexpected PowerVR mapper bridge')
        device_source.write_text(text.replace(anchor, anchor[:-len('#endif\n')] + hook + '#endif\n'))
    compile_args[compile_args.index('-c') + 1] = str(root / 'src/imagination/vulkan/pvr_device.c')
    compile_args.append('-ffile-prefix-map=' + str(root) + '=/j72t-source')
    new_object = root / 'bounds.o'
    compile_to(compile_args, new_object)
    link = command(lib)
    if adbe_pitch or real_images:
        image_obj = obj.replace('pvr_device.c.o', 'pvr_image.c.o')
        image_args = command(image_obj)
        old_image = root / 'previous-image.o'
        compile_to(image_args, old_image)
        if sha(old_image) != sha(build / image_obj) or link.count(image_obj) != 1:
            raise SystemExit('Unexpected prior PowerVR image object or link inputs')
        if adbe_pitch:
            with (here / 'pvr-adbe-pitch.patch').open('rb') as patch:
                subprocess.run(['patch', '-s', '--fuzz=0', '-d', str(root), '-p1'], stdin=patch, check=True)
        if bind_fix:
            with (here / 'pvr-bind-rollback.patch').open('rb') as patch:
                subprocess.run(['patch', '-s', '--fuzz=0', '-d', str(root), '-p1'], stdin=patch, check=True)
        image_args[image_args.index('-c') + 1] = str(root / 'src/imagination/vulkan/pvr_image.c')
        image_args.append('-ffile-prefix-map=' + str(root) + '=/j72t-source')
        new_image = root / 'image.o'
        compile_to(image_args, new_image)
        link[link.index(image_obj)] = str(new_image)
    if app_property:
        util_obj = 'src/util/libmesa_util.a.p/os_misc.c.o'
        util_archive = 'src/util/libmesa_util.a'
        original_util = root / 'original-os-misc.o'
        util_args = command(util_obj)
        compile_to(util_args, original_util)
        if sha(original_util) != sha(build / util_obj):
            raise SystemExit('Existing Mesa option object does not match prepared source')
        util_source = root / 'src/util/os_misc.c'
        util_source.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(prepared / 'src/util/os_misc.c', util_source)
        if util_source.read_bytes() != (mesa / 'src/util/os_misc.c').read_bytes():
            raise SystemExit('Unexpected Mesa option source')
        with (here / 'pvr-mesa-app-property.patch').open('rb') as patch:
            subprocess.run(['patch', '-s', '-d', str(root), '-p1'], stdin=patch, check=True)
        util_args[util_args.index('-c') + 1] = str(util_source)
        util_args.append('-ffile-prefix-map=' + str(root) + '=/j72t-source')
        patched_util = root / 'os_misc.c.o'
        compile_to(util_args, patched_util)
        ar = tc / 'llvm-ar'
        members = subprocess.check_output([str(ar), 't', str(build / util_archive)], text=True).splitlines()
        original_path = (build / util_obj).resolve()
        if sum(Path(member).resolve() == original_path for member in members) != 1:
            raise SystemExit('Unexpected Mesa utility archive members')
        members = [str(patched_util) if Path(member).resolve() == original_path else member for member in members]
        replacement_archive = root / 'libmesa_util.a'
        subprocess.run([str(ar), 'crsT', str(replacement_archive), *members], check=True)
        if link.count(util_archive) != 1:
            raise SystemExit('Unexpected Mesa utility archive in linker command')
        link[link.index(util_archive)] = str(replacement_archive)
    if fallback_guard:
        fallback_obj = 'src/util/u_gralloc/lib_mesa_u_gralloc.a.p/u_gralloc_fallback.c.o'
        fallback_archive = 'src/util/u_gralloc/lib_mesa_u_gralloc.a'
        old_fallback = root / 'original-fallback.o'
        fallback_args = command(fallback_obj)
        compile_to(fallback_args, old_fallback)
        if sha(old_fallback) != sha(build / fallback_obj):
            raise SystemExit('Existing fallback object does not match prepared source')
        fallback_source = root / 'src/util/u_gralloc/u_gralloc_fallback.c'
        fallback_source.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(prepared / 'src/util/u_gralloc/u_gralloc_fallback.c', fallback_source)
        if fallback_source.read_bytes() != (mesa / 'src/util/u_gralloc/u_gralloc_fallback.c').read_bytes():
            raise SystemExit('Unexpected Mesa fallback source')
        with (here / 'pvr-fallback-fd-bounds.patch').open('rb') as patch:
            subprocess.run(['patch', '-s', '-d', str(root), '-p1'], stdin=patch, check=True)
        fallback_args[fallback_args.index('-c') + 1] = str(fallback_source)
        fallback_args.append('-ffile-prefix-map=' + str(root) + '=/j72t-source')
        patched_fallback = root / 'u_gralloc_fallback.c.o'
        compile_to(fallback_args, patched_fallback)
        ar = tc / 'llvm-ar'
        members = subprocess.check_output([str(ar), 't', str(build / fallback_archive)], text=True).splitlines()
        original_path = (build / fallback_obj).resolve()
        if sum(Path(member).resolve() == original_path for member in members) != 1:
            raise SystemExit('Unexpected gralloc fallback archive members')
        members = [str(patched_fallback) if Path(member).resolve() == original_path else member for member in members]
        replacement_archive = root / 'lib_mesa_u_gralloc.a'
        subprocess.run([str(ar), 'crsT', str(replacement_archive), *members], check=True)
        if link.count(fallback_archive) != 1:
            raise SystemExit('Unexpected gralloc fallback archive in linker command')
        link[link.index(fallback_archive)] = str(replacement_archive)
    if link.count(obj) != 1:
        raise SystemExit('Unexpected PowerVR link inputs')
    link[link.index(obj)] = str(new_object)
    candidate = root / 'candidate'
    candidate.mkdir(mode=0o700)
    built = candidate / 'libvulkan_powervr_mesa.so'
    link[link.index('-o') + 1] = str(built)
    # Build-tree RUNPATHs include host-private paths; Android resolves vendor
    # dependencies through its linker namespace instead.
    link = [arg for arg in link if not arg.startswith('-Wl,-rpath,')]
    subprocess.run(link, cwd=build, check=True)
    subprocess.run([str(tc / 'llvm-strip'), '--strip-unneeded', str(built)], check=True)
    if os.fsencode(root) in built.read_bytes() or b'/home/j72build/' in built.read_bytes():
        raise SystemExit('Private build path embedded in ICD')
    previous = build / lib
    old_dynamic, _ = dynamic(previous)
    new_dynamic, new_dump = dynamic(built)
    if old_dynamic != new_dynamic or 'RUNPATH' in new_dump or 'RPATH' in new_dump:
        raise SystemExit('Unexpected dynamic dependencies or host runtime path')
    expected_exports = exports(previous)
    if vm_hook:
        expected_exports = sorted(expected_exports + [('j72_pvr_vm_probe_layout', 'T'),
                                                       ('j72_pvr_vm_probe_import', 'T')])
    if expected_exports != exports(built):
        raise SystemExit('Exported ICD symbols changed unexpectedly')
    header = subprocess.check_output([str(tc / 'llvm-readelf'), '-h', str(built)], text=True)
    segments = subprocess.check_output([str(tc / 'llvm-readelf'), '-lW', str(built)], text=True)
    loads = [line.split() for line in segments.splitlines() if line.strip().startswith('LOAD ')]
    if 'AArch64' not in header or not loads or any(int(line[-1], 16) < 16384 for line in loads):
        raise SystemExit('Expected an ARM64 library with 16 KiB aligned segments')
    manifest = {'mesa_revision': head, 'patch_sha256': sha(here / 'pvr-ahb-import-experimental.patch'),
                'prior_object_sha256': sha(old_object), 'new_object_sha256': sha(new_object),
                'icd_sha256': sha(built), 'vm_only_hook': vm_hook,
                'app_property_guard': app_property,
                'fallback_fd_guard': fallback_guard,
                'image_test_sha256': sha(here / 'pvr-ahb-vm-image.inc') if real_images else None,
                'adbe_pitch_sha256': sha(here / 'pvr-adbe-pitch.patch') if adbe_pitch else None,
                'bind_test_sha256': sha(here / 'pvr-ahb-vm-bind.inc') if bind_test else None,
                'bind_fix_sha256': sha(here / 'pvr-bind-rollback.patch') if bind_fix else None,
                'image_object_sha256': sha(new_image) if real_images or adbe_pitch else None,
                'fallback_patch_sha256': sha(here / 'pvr-fallback-fd-bounds.patch') if fallback_guard else None,
                'property_patch_sha256': sha(here / 'pvr-mesa-app-property.patch') if app_property else None,
                'hook_sha256': sha(here / 'pvr-ahb-vm-mapper-hook.inc') if vm_hook else None,
                'note': 'Experimental; reused private build objects; no iPad install.'}
    (candidate / 'manifest.json').write_text(json.dumps(manifest, indent=2, sort_keys=True) + '\n')
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(-100, os.fsencode(candidate), -100, os.fsencode(output), 1):
        raise OSError(ctypes.get_errno(), 'Cannot publish new ICD directory')
    print('PASS previous object reproduced; patched ARM64 ICD linked with matching dependencies and expected exports')
    if vm_hook:
        print('PASS VM-only mapper probe hook exported; never use this ICD on the iPad')
    if app_property:
        print('PASS experimental app property guard linked; not installed or hardware verified')
    if fallback_guard:
        print('PASS experimental fallback FD bounds guard linked')
    print('PASS 16 KiB ELF alignment; host build RUNPATH and private source paths removed')
    print('ICD SHA256', manifest['icd_sha256'])
    print('LIMIT experimental linked ICD; reused existing build objects; no physical GPU test')
