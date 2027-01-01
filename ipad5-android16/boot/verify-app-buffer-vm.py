#!/usr/bin/env python3
"""Check VM RAM for an ordinary app's real HardwareBuffer allocation.

This is a virtual-hardware test, not evidence of iPad GPU presentation.
"""
import mmap
import os
from pathlib import Path
import re
import runpy
import struct
import sys

HEADER = struct.Struct('<IIIQIIH')
MARKER = re.compile(rb'\x04J72AppBuffer\x00PASS real RGBA and RGBX hardware buffers uid=([0-9]+)\x00')

gles = len(sys.argv) == 3 and sys.argv[1] in ('--gles', '--ahb-egl', '--ahb-bgra', '--ahb-panel', '--ahb-gpu', '--pvr-bridge', '--pvr-import', '--layers', '--layers-pixel')
ahb_egl = gles and sys.argv[1] in ('--ahb-egl', '--ahb-bgra', '--ahb-panel', '--ahb-gpu', '--pvr-bridge', '--pvr-import', '--layers', '--layers-pixel')
ahb_bgra = gles and sys.argv[1] in ('--ahb-bgra', '--ahb-panel', '--ahb-gpu', '--pvr-bridge', '--pvr-import', '--layers', '--layers-pixel')
ahb_panel = gles and sys.argv[1] in ('--ahb-panel', '--ahb-gpu', '--pvr-bridge', '--pvr-import', '--layers', '--layers-pixel')
ahb_gpu = gles and sys.argv[1] in ('--ahb-gpu', '--pvr-bridge', '--pvr-import', '--layers', '--layers-pixel')
pvr_bridge = gles and sys.argv[1] in ('--pvr-bridge', '--pvr-import', '--layers', '--layers-pixel')
pvr_import = gles and sys.argv[1] in ('--pvr-import', '--layers', '--layers-pixel')
layers = gles and sys.argv[1] in ('--layers', '--layers-pixel')
layers_pixel = gles and sys.argv[1] == '--layers-pixel'
if len(sys.argv) != 2 and not gles:
    raise SystemExit('Usage: verify-app-buffer-vm.py [--gles|--ahb-egl|--ahb-bgra|--ahb-panel|--ahb-gpu|--pvr-bridge|--pvr-import|--layers|--layers-pixel] RAM')
path = Path(sys.argv[-1]).resolve(strict=True)
if not path.is_relative_to(Path('/dev/shm')) or path.name != 'ram' or not path.is_file():
    raise SystemExit('Expected a VM RAM file under /dev/shm')
info = path.stat()
if info.st_uid != os.getuid() or info.st_size != 2 << 30:
    raise SystemExit("Expected the current user's 2 GiB VM RAM file")
with path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as ram:
    anchor = ram.find(b'Run /j72t-preinit as init process')
    if anchor < 0:
        raise SystemExit('Missing VM preinit')
    kernel = ram[max(0, anchor - 200_000):anchor + 1_000_000]
    if b'enforcing=1 old_enforcing=0' not in kernel or b'processing action (sys.boot_completed=1)' not in kernel:
        raise SystemExit('Missing enforcing SELinux or boot-complete evidence')
    if layers and b'Initialized adbe 1.0.0 for vkms on minor ' not in kernel:
        raise SystemExit('Missing virtual ADBE DRM driver initialization')
    reader = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
    for fields, body in reader["app_entries"](ram, b"J72AppBuffer"):
        match = MARKER.fullmatch(body)
        if not match:
            continue
        uid, pid, tid, seq, seconds, nanos, length = fields
        if (uid != int(match.group(1)) or not 10000 <= uid < 100000 or not pid or not tid or
                not seq or not seconds or nanos >= 1_000_000_000 or length != len(match.group())):
            continue
        prefix = rb'Caller\(pid=' + str(pid).encode() + rb',uid=' + str(uid).encode()
        sid = rb',sid=u:r:untrusted_app:s0(?::[a-z0-9_,]+)?\) Found '
        allocator = prefix + sid + rb'android\.hardware\.graphics\.allocator\.IAllocator/default'
        mapper = prefix + sid + rb'mapper/minigbm'
        if re.search(allocator, kernel) and re.search(mapper, kernel):
            if gles:
                uid_bytes = str(uid).encode()
                if layers:
                    layer_records = []
                    for fmt in (22, 43):
                        marker = (b'\x04J72AppLayers\0PASS allocate format=' + str(fmt).encode() +
                                  b' uid=' + uid_bytes + b'\0')
                        candidates = []
                        offset = 0
                        while (offset := ram.find(marker, offset)) >= 0:
                            if offset >= HEADER.size:
                                entry = HEADER.unpack_from(ram, offset - HEADER.size)
                                u, p, t, s, sec, ns, size = entry
                                if u == uid and p == pid and t and s and sec and ns < 1_000_000_000 and size == len(marker):
                                    candidates.append(entry)
                            offset += len(marker)
                        layer_records.append(candidates)
                    if not all(layer_records) or not any(seq < fp[3] < rgb10[3] and abs(seconds-rgb10[4]) < 30
                        for fp in layer_records[0] for rgb10 in layer_records[1]):
                        raise SystemExit('Missing ordered same-app FP16 and RGB10 buffer allocation records')
                patterns = [
                    rb'\x04J72AppGles\x00PASS pbuffer RGBA pixel ext_bgra=true apple_bgra=(?:true|false) uid=' + uid_bytes + rb'\x00',
                    rb'\x04J72AppGles\x00renderer=ANGLE \([^\x00]{0,200}SwiftShader[^\x00]{0,200}\)\x00',
                    rb'\x04J72AppGles\x00PASS BGRA texture RGBA readback uid=' + uid_bytes + rb'\x00',
                ]
                if ahb_egl:
                    patterns.append(rb'\x04J72AppGles\x00PASS HardwareBuffer EGL RGBA readback uid=' + uid_bytes + rb'\x00')
                if ahb_bgra:
                    patterns.append(rb'\x04J72AppGles\x00PASS HardwareBuffer EGL BGRA readback uid=' + uid_bytes + rb'\x00')
                records = []
                for pattern in patterns:
                    found = []
                    for item in re.finditer(pattern, ram):
                        if item.start() < HEADER.size:
                            continue
                        entry = HEADER.unpack_from(ram, item.start() - HEADER.size)
                        u, p, t, s, sec, ns, size = entry
                        if u == uid and p == pid and t and s and sec and ns < 1_000_000_000 and size == len(item.group()):
                            found.append(entry)
                    records.append(found)
                if not all(records) or not any(
                    seq < pixel[3] < renderer[3] < bgra[3] and abs(seconds - bgra[4]) < 120
                    for pixel in records[0] for renderer in records[1] for bgra in records[2]
                ):
                    raise SystemExit('Missing ordered app GLES renderer and BGRA readback records')
                if ahb_egl and not any(
                    bgra[3] < hardware[3] and abs(bgra[4] - hardware[4]) < 10
                    for bgra in records[2] for hardware in records[3]
                ):
                    raise SystemExit('Missing ordered app HardwareBuffer EGL readback')
                if ahb_bgra and not any(
                    rgba[3] < bgra[3] and abs(rgba[4] - bgra[4]) < 10
                    for rgba in records[3] for bgra in records[4]
                ):
                    raise SystemExit('Missing ordered app BGRA HardwareBuffer EGL readback')
                if ahb_panel:
                    pattern = (rb'\x04J72AppGles\x00PASS HardwareBuffer EGL format=(1|5) '
                               rb'size=(1536x48|1233x48|1536x2048) four-corner readback uid='
                               + uid_bytes + rb'\x00')
                    found = {}
                    for item in re.finditer(pattern, ram):
                        if item.start() < HEADER.size:
                            continue
                        entry = HEADER.unpack_from(ram, item.start() - HEADER.size)
                        u, p, t, s, sec, ns, size = entry
                        if u == uid and p == pid and t and s and sec and ns < 1_000_000_000 and size == len(item.group()):
                            found[(item.group(1), item.group(2))] = entry
                    expected = [(fmt, dims) for dims in (b'1536x48', b'1233x48', b'1536x2048')
                                for fmt in (b'1', b'5')]
                    if ahb_gpu and not all(key in found for key in expected):
                        for key, entry in reader["split_panel_readbacks"](ram, uid, pid):
                            if found.setdefault(key, entry) != entry:
                                raise SystemExit("Conflicting split panel readbacks")
                            print("LOG validated split panel readback at sequence", entry[3])
                    if not all(key in found for key in expected):
                        raise SystemExit('Missing panel-size HardwareBuffer EGL records')
                    ordered = [found[key] for key in expected]
                    if not any(base[3] < ordered[0][3] and abs(base[4] - ordered[-1][4]) < 30
                               for base in records[4]) or any(a[3] >= b[3] for a, b in zip(ordered, ordered[1:])):
                        raise SystemExit('Panel-size HardwareBuffer EGL records out of order')
                    if ahb_gpu:
                        gpu_pattern = (rb'\x04J72AppGles\x00PASS GPU-only EGL format=(1|5) '
                                       rb'size=(1536x48|1233x48|1536x2048) four-corner readback uid='
                                       + uid_bytes + rb'\x00')
                        gpu_found = {}
                        for item in re.finditer(gpu_pattern, ram):
                            if item.start() < HEADER.size:
                                continue
                            entry = HEADER.unpack_from(ram, item.start() - HEADER.size)
                            u, p, t, s, sec, ns, size = entry
                            if u == uid and p == pid and t and s and sec and ns < 1_000_000_000 and size == len(item.group()):
                                gpu_found[(item.group(1), item.group(2))] = entry
                        if not all(key in gpu_found for key in expected):
                            for key, entry in reader["split_gpu_readbacks"](ram, uid, pid):
                                if gpu_found.setdefault(key, entry) != entry:
                                    raise SystemExit("Conflicting split GPU readbacks")
                                print("LOG validated split GPU readback at sequence", entry[3])
                        if not all(key in gpu_found for key in expected):
                            raise SystemExit('Missing GPU-only HardwareBuffer EGL records')
                        gpu_ordered = [gpu_found[key] for key in expected]
                        for i, (cpu, gpu) in enumerate(zip(ordered, gpu_ordered)):
                            if (cpu[3] >= gpu[3] or abs(cpu[4] - gpu[4]) >= 30 or
                                    (i + 1 < len(ordered) and gpu[3] >= ordered[i + 1][3])):
                                raise SystemExit('GPU-only HardwareBuffer EGL records out of order')
                        if pvr_bridge:
                            marker = (b'\x04J72AppPvrBridge\0PASS app ICD mapper lookup valid and '
                                      b'wrong-pitch rejected uid=' + uid_bytes + b'\0')
                            bridges = []
                            offset = 0
                            while (offset := ram.find(marker, offset)) >= 0:
                                if offset >= HEADER.size:
                                    entry = HEADER.unpack_from(ram, offset - HEADER.size)
                                    u, p, t, s, sec, ns, size = entry
                                    if u == uid and p == pid and t and s and sec and ns < 1_000_000_000 and size == len(marker):
                                        bridges.append(entry)
                                offset += len(marker)
                            if not bridges:
                                for offset in reader["literal_offsets"](ram, b"\x04J72AppPvrBridge\0", HEADER.size):
                                    entry = HEADER.unpack_from(ram, offset - HEADER.size)
                                    if (entry[:2] == (uid, pid)
                                            and reader["bridge_continuation"](ram, offset, entry) == marker):
                                        bridges.append(entry)
                                        print("LOG validated split mapper message at sequence", entry[3])
                            if not bridges:
                                for entry, payload in reader["split_bridge_headers"](ram):
                                    if entry[:2] == (uid, pid) and payload == marker:
                                        bridges.append(entry)
                                        print("LOG validated split mapper header at sequence", entry[3])
                            if not any(gpu_ordered[-1][3] < bridge[3] and abs(gpu_ordered[-1][4] - bridge[4]) < 30
                                       for bridge in bridges):
                                raise SystemExit('Missing ordered app PowerVR mapper bridge record')
                            if pvr_import:
                                marker = (b'\x04J72AppPvrImport\0PASS app ICD real AHB import with '
                                          b'simulated winsys uid=' + uid_bytes + b'\0')
                                imports = [entry for entry, payload in reader["app_entries"](ram, b"J72AppPvrImport")
                                           if entry[:2] == (uid, pid) and entry[4] and payload == marker]
                                if not any(bridge[3] < imported[3] and abs(bridge[4] - imported[4]) < 30
                                           for bridge in bridges for imported in imports):
                                    raise SystemExit('Missing ordered app PowerVR real AHB import record')
            print('PASS untrusted app allocated RGBA and RGBX HardwareBuffers with SELinux enforcing')
            print('PASS app PID and UID match allocator and mapper service lookups')
            if gles:
                print('PASS same app reported ANGLE/SwiftShader BGRA support and read back RGBA and BGRA texture pixels')
            if ahb_egl:
                print('PASS same app CPU-wrote an RGBA HardwareBuffer, imported it to EGL and read back its pixel')
            if ahb_bgra:
                print('PASS same app imported a BGRA HardwareBuffer and verified its RGBA channel order')
            if ahb_panel:
                print('PASS RGBA and BGRA HardwareBuffers at 1536x48, 1233x48 and 1536x2048 passed four-corner EGL readback')
            if ahb_gpu:
                print('PASS same sizes and formats passed four-corner rendering with GPU-only buffer usage')
            if pvr_bridge:
                print('PASS same untrusted app reached the VM-only ICD mapper hook and rejected wrong pitch')
            if pvr_import:
                print('PASS same untrusted app used real AHB ICD import with a simulated winsys')
            if layers:
                print('PASS virtual ADBE DRM driver initialized and same untrusted app allocated FP16 and RGB10 Android hardware buffers')
            if layers_pixel:
                markers = []
                for fmt in (22, 43):
                    marker = (b'\x04J72AppLayers\0PASS EGL pixels format=' + str(fmt).encode() +
                              b' uid=' + str(uid).encode() + b'\0')
                    entries = []
                    offset = 0
                    while (offset := ram.find(marker, offset)) >= 0:
                        if offset >= HEADER.size:
                            entry = HEADER.unpack_from(ram, offset - HEADER.size)
                            u, p, t, seqno, sec, ns, size = entry
                            if u == uid and p == pid and t and seqno and sec and ns < 1_000_000_000 and size == len(marker):
                                entries.append(entry)
                        offset += len(marker)
                    markers.append(entries)
                if not all(markers) or not any(fp[3] < rgb10[3] and abs(fp[4] - rgb10[4]) < 30
                                               for fp in markers[0] for rgb10 in markers[1]):
                    raise SystemExit('Missing same-app ordered FP16 and RGB10 EGL pixel records')
                print('PASS same app imported FP16 and RGB10 buffers to EGL and checked four corners')
            if pvr_bridge:
                print('LIMIT explicit VM-only SPHAL test hook; no production Vulkan selection or physical GPU presentation')
            else:
                print('LIMIT virtual hardware only; no physical PowerVR presentation or app-side SPHAL driver test')
            break
    else:
        raise SystemExit('No app log record matched an untrusted-app allocator and mapper lookup')
