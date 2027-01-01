#!/usr/bin/env python3
"""Inspect selected graphics decisions in the pinned Android SELinux policy.

This is a read-only host check with synthetic contexts, not a runtime app,
ioctl-filter, linker-namespace, device-label or physical GPU test.
"""
import ctypes as c
import hashlib
import os
from pathlib import Path
import runpy
import sys

POLICY = 'eabf50183ca4932ff491ff3a29deb022a8d056b145cfd0a75d64e12fcf8aef3e'
HERE = Path(__file__).resolve().parent


def main(policy):
    if policy.is_symlink() or not policy.is_file():
        raise ValueError('Expected regular policy file')
    with policy.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != POLICY:
            raise ValueError('Unexpected policy digest')
    common = runpy.run_path(str(HERE / 'check-graphics-policy.py'))
    lib, stdio, checked, sid = (common[key] for key in ('lib', 'stdio', 'checked', 'sid'))
    fp = stdio.fopen(os.fsencode(policy), b'rb')
    if not fp:
        raise ValueError('Cannot open policy')
    try:
        checked(lib.sepol_set_policydb_from_file, fp)
    finally:
        stdio.fclose(fp)

    def decision(source, target, kind, permission, *, process=False, level='s0'):
        security_class = common['u16']()
        checked(lib.sepol_string_to_security_class, kind.encode(), c.byref(security_class))
        bit = common['u32']()
        checked(lib.sepol_string_to_av_perm, security_class, permission.encode(), c.byref(bit))
        out = (common['u32'] * 5)()
        target_context = ('u:r:' if process else 'u:object_r:') + target + ':s0'
        checked(lib.sepol_compute_av, sid('u:r:' + source + ':' + level), sid(target_context),
                security_class, common['u32'](bit.value), out)
        return bool(out[0] & bit.value)

    object_checks = (
        ('gpu_device', 'dir', ('search', 'open', 'getattr')),
        ('gpu_device', 'chr_file', ('open', 'read', 'write', 'ioctl', 'map')),
        ('hal_graphics_allocator_service', 'service_manager', ('find',)),
        ('servicemanager_prop', 'file', ('read', 'open', 'getattr', 'map')),
        ('same_process_hal_file', 'file', ('read', 'open', 'execute', 'map', 'getattr')),
    )
    process_checks = (('servicemanager', 'binder', ('call', 'transfer')),
                      ('hal_graphics_allocator_default', 'binder', ('call', 'transfer')),
                      ('hal_graphics_allocator_default', 'fd', ('use',)))
    for domain in ('surfaceflinger', 'untrusted_app', 'system_app', 'priv_app'):
        for target, kind, permissions in object_checks:
            for permission in permissions:
                if not decision(domain, target, kind, permission):
                    raise ValueError('Unexpected object denial for ' + domain)
        for target, kind, permissions in process_checks:
            for permission in permissions:
                if not decision(domain, target, kind, permission, process=True):
                    raise ValueError('Unexpected process denial for ' + domain)
        print('PASS selected graphics decisions for', domain)
    for domain in ('untrusted_app', 'system_app', 'priv_app'):
        for target, kind, permissions in object_checks:
            for permission in permissions:
                if not decision(domain, target, kind, permission, level='s0:c512,c768'):
                    raise ValueError('Unexpected synthetic-category object denial for ' + domain)
        for target, kind, permissions in process_checks:
            for permission in permissions:
                if not decision(domain, target, kind, permission, process=True, level='s0:c512,c768'):
                    raise ValueError('Unexpected synthetic-category process denial for ' + domain)
        print('PASS selected graphics decisions for', domain, 'with synthetic app categories')
    isolated = 'isolated_app'
    for target, kind, permission, process in (
        ('gpu_device', 'chr_file', 'open', False),
        ('hal_graphics_allocator_service', 'service_manager', 'find', False),
        ('hal_graphics_allocator_default', 'binder', 'call', True),
        ('hal_graphics_allocator_default', 'fd', 'use', True),
    ):
        if decision(isolated, target, kind, permission, process=process):
            raise ValueError('Unexpected isolated-app access')
    print('PASS selected isolated-app graphics requests remain denied')
    print('LIMIT: synthetic contexts only; actual app runtime, other MLS categories, ioctl filters and linker namespaces untested')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Expected extracted pinned Android SELinux policy')
    main(Path(sys.argv[1]))
