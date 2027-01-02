#!/usr/bin/env python3
"""Exercise the read-only preflight with real trial files and simulated device state."""
import contextlib
import io
import os
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import uuid

HERE = Path(__file__).resolve().parent
NAMES = ('linux', 'initrd', 's8003-j72t.dtb', 'images.sha256', 'required-args.txt', 'HOST-ONLY.txt')


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def stream(trial):
    return (trial / 'SHA256SUMS').read_bytes() + b''.join((trial / name).read_bytes() for name in NAMES)


def main(tablet, launch, prime_package=None, allocator=None, diagnostic_profile='prime-diagnostic'):
    app = runpy.run_path(str(HERE / 'orchard-panel-entry.py'))
    preflight = app['simulate_launch']
    namespace = preflight.__globals__
    reader = app['r']
    root = str(uuid.UUID(int=1))
    data = stream(tablet / 'trial')
    old_data = stream(launch / 'trial')
    files = app['read_launch'](io.BytesIO(data), 'tablet321')
    tag, _, text = app['launch_files'](files, root, 'tablet321')
    # The Pi sends this program to Python via stdin, so __file__ is unavailable.
    injected = {'__name__': 'injected_preflight'}
    exec(compile((HERE / 'orchard-panel-entry.py').read_bytes(), '<injected>', 'exec'), injected)
    injected_files = injected['read_launch'](io.BytesIO(data), 'tablet321')
    require(injected['launch_files'](injected_files, root, 'tablet321')[2] == text,
            'Stdin-loaded entry differs from the tested file')
    original = reader['parse_entry']('omarchy-a-offline', text)
    usage = SimpleNamespace(free=8 << 30)
    marker = []
    mode = {'pattern': 'omarchy-a-*', 'free': usage, 'main_fail': False}
    old_lexists = os.path.lexists
    stage_names = {'launch104': '65f9956e', 'tablet321': '7158b701-2e13bba1',
                   'prime-diagnostic': '7158b701-10f33e86', 'display-diagnostic': '7158b701-f11dd516',
                   'layers-diagnostic': '7158b701-463f4524', 'yuv-diagnostic': '7158b701-6164a6b7',
                   'panel-diagnostic': '38fa239f-0ed6a871',
                   'revalidate-diagnostic': '38fa239f-9f69a6a3',
                   'bands-diagnostic': 'd191ed72-f9d9ca1a', 'shade-diagnostic': 'd191ed72-6ab927ca',
                   'lift-diagnostic': 'd191ed72-e1a6fa3a', 'fade-diagnostic': 'd191ed72-938aff52',
                   'rows-diagnostic': 'd191ed72-b239f383',
                   'workspace-diagnostic': '49fc0969-b239f383',
                   'opaque-diagnostic': '49fc0969-555e3c7f',
                   'flat-fade-diagnostic': '49fc0969-4a1a9588', 'restore-diagnostic': '49fc0969-94df3315',
                   'bar-blend-diagnostic': '49fc0969-a895c436',
                   'scroll-tiles-diagnostic': '49fc0969-14817490',
                   'launch-rows-diagnostic': '49fc0969-f3298813'}
    stages = []

    def exists(path):
        if str(path).startswith('/j72t-android-stage-'):
            stages.append(str(path))
            return False
        return old_lexists(path)

    def checked_main(*args):
        marker.append(args)
        if mode['main_fail']:
            raise RuntimeError('simulated device verification failed')

    def boot_state(*args, **kwargs):
        require(kwargs == {'details': True}, 'Expected detailed boot state')
        return original, [original], {root}, mode['pattern']

    with tempfile.TemporaryDirectory(prefix='j72t-preflight-') as temporary:
        boot = Path(temporary)
        (boot / 'loader/entries').mkdir(parents=True)
        overrides = {'main': checked_main, 'read_boot': boot_state, 'boot': boot}
        with patch.dict(namespace, overrides), \
             patch.object(namespace['subprocess'], 'check_output', return_value='/dev/nvme0n1p3\n'), \
             patch.object(namespace['shutil'], 'disk_usage', side_effect=lambda _: mode['free']), \
             patch.object(os.path, 'lexists', side_effect=exists):
            def run(payload=data, profile='tablet321'):
                stages.clear()
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    preflight(io.BytesIO(payload), profile)
                require(stages == ['/j72t-android-stage-' + stage_names[profile]],
                        'Unexpected stage lookup for ' + profile)
                return output.getvalue()

            output = run()
            require('not staged' in output and 'No install or boot' in output, 'Missing readiness limitation')
            require(marker[-1] == ('--verify', 'h4'), 'Skipped existing H4 device verification')
            for kind in ('pending', 'entry', 'directory', 'default', 'space', 'device', 'profile'):
                mode.update(pattern='omarchy-a-*', free=usage, main_fail=False)
                created = None
                if kind in ('pending', 'entry'):
                    created = boot / 'loader/entries' / (tag + ('.pending' if kind == 'pending' else '.conf'))
                    created.touch()
                elif kind == 'directory':
                    created = boot / tag
                    created.mkdir()
                elif kind == 'default':
                    mode['pattern'] = tag
                elif kind == 'space':
                    mode['free'] = SimpleNamespace(free=0)
                elif kind == 'device':
                    mode['main_fail'] = True
                try:
                    run(old_data if kind == 'profile' else data)
                except RuntimeError:
                    pass
                else:
                    raise AssertionError('Preflight accepted ' + kind)
                if created:
                    created.rmdir() if created.is_dir() else created.unlink()
            mode.update(pattern='omarchy-a-*', free=usage, main_fail=False)
            require('No install or boot' in run(old_data, 'launch104'), 'Legacy preflight failed')
            if prime_package:
                prime_data = stream(prime_package / 'trial')
                require('not staged' in run(prime_data, diagnostic_profile), 'Missing diagnostic stage warning')
                prime_files = injected['read_launch'](io.BytesIO(prime_data), diagnostic_profile)
                prime_tag, _, prime_text = injected['launch_files'](prime_files, root, diagnostic_profile)
                require(prime_tag != tag and prime_text == app['launch_files'](prime_files, root, diagnostic_profile)[2],
                        'Diagnostic stdin-loaded entry differs')
                pending = boot / 'loader/entries' / (prime_tag + '.pending')
                pending.touch()
                try:
                    run(prime_data, diagnostic_profile)
                except RuntimeError:
                    pass
                else:
                    raise AssertionError('Diagnostic pending entry accepted')
                pending.unlink()
                try:
                    run(prime_data, 'tablet321')
                except RuntimeError:
                    pass
                else:
                    raise AssertionError('Diagnostic stream accepted as tablet321')
            require(not list((boot / 'loader/entries').iterdir()), 'Preflight wrote boot entries')
    print('PASS simulated tablet321 and legacy preflight, seven rejection controls and no writes')

    live = runpy.run_path(str(HERE / 'test-h4-live.py'))
    probe = live['probe']
    globals_ = probe.__globals__
    code = globals_['c']
    calls = []
    identity = (root + '\n').encode()
    mock_fdt = b'simulated FDT'

    def remote(command, payload=b''):
        calls.append((command, payload))
        if command == 'cat /proc/sys/kernel/random/boot_id':
            return identity
        if command == 'sudo -n cat /sys/firmware/fdt':
            return mock_fdt
        return b'PASS simulated remote check\n'

    with patch.dict(globals_, {'remote': remote}), patch.dict(code, {'boot_properties': lambda _: {}}):
        with contextlib.redirect_stdout(io.StringIO()):
            probe(tablet, '/run/j72t-display-test/panel7/trial', 'tablet321')
        require(any('--simulate-tablet321' in command for command, _ in calls), 'Wrong remote preflight mode')
        require(calls[0][1] == b'' and calls[-1][1] == b'', 'Unexpected identity payload')
        calls.clear()
        try:
            probe(launch, '/run/j72t-display-test/panel7/trial', 'tablet321')
        except ValueError:
            pass
        else:
            raise AssertionError('Wrong package accepted')
        require(not calls, 'Remote access occurred before rejecting wrong package')
        if prime_package:
            standalone = diagnostic_profile in ('panel-diagnostic', 'revalidate-diagnostic', 'bands-diagnostic', 'shade-diagnostic', 'lift-diagnostic', 'fade-diagnostic', 'rows-diagnostic', 'workspace-diagnostic', 'opaque-diagnostic', 'flat-fade-diagnostic', 'restore-diagnostic', 'bar-blend-diagnostic', 'scroll-tiles-diagnostic', 'launch-rows-diagnostic')
            extra = {} if standalone else dict(source=tablet, allocator=allocator)
            if diagnostic_profile in ("scroll-tiles-diagnostic", "launch-rows-diagnostic"):
                template = prime_package / "trial/s8003-j72t.dtb"
                mock_fdt = template.read_bytes()
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        probe(prime_package, '/run/j72t-display-test/panel7/trial', diagnostic_profile)
                except ValueError as exc:
                    require('enabled boot framebuffer' in str(exc), 'Wrong framebuffer rejection')
                else:
                    raise AssertionError('Accepted template as a live display')
                require([cmd for cmd, _ in calls] == ['cat /proc/sys/kernel/random/boot_id',
                                                       'sudo -n cat /sys/firmware/fdt'],
                        'Preflight continued past missing runtime framebuffer')
                calls.clear()
                fixtures = runpy.run_path(str(HERE / "test-h4-display-tree.py"))
                mock_fdt = fixtures["synthetic"](template)
                print('PASS rejected template as live FDT before simulated storage check or staging')
            with contextlib.redirect_stdout(io.StringIO()):
                probe(prime_package, '/run/j72t-display-test/panel7/trial', diagnostic_profile, **extra)
            require(any(('--simulate-' + diagnostic_profile) in command for command, _ in calls), 'Wrong diagnostic dispatch')
            calls.clear()
            if standalone:
                try:
                    probe(tablet, '/run/j72t-display-test/panel7/trial', diagnostic_profile)
                except ValueError:
                    pass
                else:
                    raise AssertionError('Accepted tablet321 as panel trial')
                require(not calls, 'SSH occurred before rejecting a mixed package')
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    probe(prime_package, '/run/j72t-display-test/panel7/trial', diagnostic_profile,
                          source=tablet, allocator=tablet / 'pair/vendor.img')
            except ValueError:
                pass
            else:
                raise AssertionError('Wrong diagnostic allocator accepted')
            require(not calls, 'SSH occurred before rejecting wrong diagnostic allocator')
    print('PASS local tablet321 package verification and mocked remote dispatch; wrong package rejected before SSH')
    if prime_package:
        print(f'PASS {diagnostic_profile} stage lookup, pending collision and profile isolation; wrong allocator rejected before SSH')
    print('LIMIT: simulated device state and mocked SSH; no physical iPad was checked')


if __name__ == '__main__':
    args = sys.argv[1:]
    if args[:1] in (['--panel-diagnostic'], ['--revalidate-diagnostic'], ['--bands-diagnostic'], ['--shade-diagnostic'], ['--lift-diagnostic'], ['--fade-diagnostic'], ['--rows-diagnostic'], ['--workspace-diagnostic'], ['--opaque-diagnostic'], ['--flat-fade-diagnostic'], ['--restore-diagnostic'], ['--bar-blend-diagnostic'], ['--scroll-tiles-diagnostic'], ['--launch-rows-diagnostic']):
        if len(args) != 4:
            raise SystemExit(f'Expected {args[0]} TABLET321 LAUNCH104 PANEL_PACKAGE')
        main(*(Path(arg).resolve(strict=True) for arg in args[1:]), diagnostic_profile=args[0][2:])
        sys.exit(0)
    diagnostic_profile = ('yuv-diagnostic' if args[:1] == ['--yuv-diagnostic'] else
                          'layers-diagnostic' if args[:1] == ['--layers-diagnostic'] else
                          'display-diagnostic' if args[:1] == ['--display-diagnostic'] else 'prime-diagnostic')
    if diagnostic_profile != 'prime-diagnostic':
        args = args[1:]
    if len(args) != 4 and (diagnostic_profile != 'prime-diagnostic' or len(args) != 2):
        raise SystemExit('Expected [--yuv-diagnostic|--layers-diagnostic|--display-diagnostic] TABLET321 LAUNCH104 [PACKAGE ALLOCATOR]')
    main(*(Path(arg).resolve(strict=True) for arg in args), diagnostic_profile=diagnostic_profile)
