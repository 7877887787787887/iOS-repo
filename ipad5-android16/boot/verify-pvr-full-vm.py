#!/usr/bin/env python3
"""Verify the VM-only Android-init mapper probe against captured guest RAM.

This checks log provenance and process identity. It does not validate an iPad,
GPU rendering, input interaction, frame rate or a physical boot deadline.
"""
import mmap
import os
from pathlib import Path
import re
import struct
import sys

HEADER = struct.Struct("<IIIQIIH")
PROBES = (b"\x04J72Mapper\0BOOT PASS real allocator and declared mapper\0",
          b"\x04J72Mapper\0BOOT PASS RGBA RGBX BGRA allocator and declared mapper\0")
SPHAL_PROBE = b"\x04J72Sphal\0PASS real AHB and declared mapper via SPHAL namespace\0"
QUICKSTEP = b"com.android.launcher3/.uioverrides.QuickstepLauncher"
LAUNCHER = re.compile(
    rb"\x04ActivityTaskManager\0Displayed com\.android\.launcher3/"
    rb"[^\x00\r\n]{1,250} for user 0: \+[^\x00\r\n]{1,40}\0"
)
PRIME_MARKER = b"\x04J72Prime\0PASS controlled ioctl returned ENOTTY\0"
PRIME_DIAGNOSTIC = re.compile(
    rb"\x06\[minigbm:drv_prime_bo_import\([0-9]+\)\]\0"
    rb"DRM_IOCTL_PRIME_FD_TO_HANDLE failed \(fd=[0-9]+ errno=25 plane=0 "
    rb"format=34324241 width=128 height=128\)\n\0"
)
PRIME_DEVICE_DIAGNOSTIC = re.compile(
    rb"\x06\[minigbm:drv_prime_bo_import\([0-9]+\)\]\x00"
    rb"DRM_IOCTL_PRIME_FD_TO_HANDLE failed \(fd=[0-9]+ errno=25 plane=0 "
    rb"format=34324241 width=128 height=128 drm_stat=1 drm_dev=1:3 "
    rb"buffer_stat=1 buffer_mode=20666 buffer_size=0\)\n\x00"
)
DUMB_MARKER = b"\x04J72Dumb\0PASS controlled ioctl returned ENOTTY\0"
DUMB_DIAGNOSTIC = re.compile(
    rb"\x06\[minigbm:drv_dumb_bo_create_ex\([0-9]+\)\]\x00"
    rb"DRM_IOCTL_MODE_CREATE_DUMB failed \(fd=[0-9]+ errno=25 format=34324241 "
    rb"width=1536 height=48 aligned=1536x64 bpp=32 drm_stat=1 drm_dev=1:3\)\n\x00"
)
PVR_SPHAL_PROBE = (b"\x04J72PvrSphal\0PASS experimental ICD SPHAL instance "
                   b"extensions=6 physical=0 domain=surfaceflinger linkerconfig=present\0")
PVR_IMPORT_PROBE = b"\x04J72PvrImport\0PASS real AHB ICD memory import simulated winsys and invalid cases rejected\0"
PVR_BRIDGE_PROBE = b"\x04J72PvrBridge\0PASS ICD mapper lookup real AHB valid and wrong-pitch rejected\0"


def log_record(ram, offset, size):
    if offset < HEADER.size:
        return None
    uid, pid, tid, seq, seconds, nanos, length = HEADER.unpack_from(ram, offset - HEADER.size)
    if uid != 1000 or not pid or not tid or not seq or not seconds or nanos >= 1_000_000_000 or length != size:
        return None
    return pid, seq, seconds, nanos


def split_launcher_record(ram, offset, msg):
    """Verify a logd header split across nonadjacent physical guest pages."""
    page = 16384
    tail = offset % page
    cut = HEADER.size - tail
    # Require the complete UID, PID and TID before the break and the
    # timestamp and length after it. The text itself must be intact.
    if not 12 <= cut <= 20 or not LAUNCHER.fullmatch(msg):
        return None
    return verify_launcher_join(ram, offset - tail, cut, msg)


def split_launcher_payload(ram):
    """Recover a displayed message split after the tag and before the duration."""
    page = 16384
    marker = b"\x04ActivityTaskManager\0Displayed "
    matches = []
    for match in re.finditer(re.escape(marker), ram):
        offset = match.start()
        edge = (offset // page + 1) * page
        size = edge - offset
        if not len(marker) <= size <= len(marker) + len(QUICKSTEP) or edge > len(ram):
            continue
        length = HEADER.unpack_from(ram, offset-HEADER.size)[-1]
        if not size + 12 <= length <= 160 or not log_record(ram, offset, length):
            continue
        head = ram[offset:edge]
        if not (marker + QUICKSTEP).startswith(head):
            continue
        for start in range(0, len(ram)-length+size+1, page):
            if start == edge-page:
                continue
            msg = head + ram[start:start+length-size]
            if not LAUNCHER.fullmatch(msg):
                continue
            result = verify_launcher_join(ram, start, HEADER.size+size, msg)
            if result:
                matches.append((result, msg))
                if len(matches) > 1:
                    return None
    return matches[0] if matches else None


def verify_launcher_join(ram, start, cut, msg):
    page = 16384
    end = start + HEADER.size + len(msg) - cut
    if end + HEADER.size > len(ram):
        return None
    suffix = ram[start:end]
    following = HEADER.unpack_from(ram, end)
    _, pid, tid, seq, sec, ns, length = following
    if not (0 < pid < 4194304 and 0 < tid < 4194304 and 0 < seq < 1 << 48
            and ns < 10**9 and 0 < length <= 4068 and end + HEADER.size + length <= len(ram)):
        return None

    # Android writes event 30009 before the text. Require user 0, the exact
    # component, the same duration and thread, and ordered nearby timestamps.
    name = QUICKSTEP
    event = struct.pack("<IBBBiB", 30009, 3, 4, 0, 0, 0)
    component = struct.pack("<BI", 2, len(name)) + name
    found = []
    for match in re.finditer(re.escape(component), ram):
        pos = match.start() - 16
        limit = match.end() + 5
        if (pos < HEADER.size or limit > len(ram) or ram[pos:pos+12] != event
                or ram[match.end()] or (pos-HEADER.size)//page != (limit-1)//page):
            continue
        ms = struct.unpack_from("<i", ram, limit-4)[0]
        record = log_record(ram, pos, limit-pos)
        if not record or not 0 < ms < 60000:
            continue
        duration = (f"{ms//1000}s" if ms >= 1000 else "") + (f"{ms%1000}ms" if ms%1000 else "")
        if msg != (b"\x04ActivityTaskManager\0Displayed " + name
                   + b" for user 0: +" + duration.encode() + b"\0"):
            continue
        found.append((pos-HEADER.size, bytes(ram[pos-HEADER.size:limit]), record))
    if len(found) != 1:
        return None
    base, binary, (source, count, seconds, nanos) = found[0]
    thread = HEADER.unpack_from(binary)[2]
    if not (0 < source < 4194304 and 0 < thread < 4194304):
        return None
    prefix = binary[:12]
    matches = []
    for edge in range(page, len(ram)+1, page):
        if edge-page == start or ram[edge-cut:edge-cut+12] != prefix:
            continue
        head = ram[edge-cut:edge]
        if (head + suffix)[HEADER.size:] != msg:
            continue
        record = log_record(head + suffix, HEADER.size, len(msg))
        if not record:
            continue
        _, n, s, sub = record
        if (0 < n-count <= 128 and 0 < seq-n <= 64
                and 0 <= (s-seconds)*10**9 + sub-nanos <= 500000000
                and 0 <= (sec-s)*10**9 + ns-sub <= 200000000):
            matches.append((edge, head, record))
    if len(matches) != 1:
        return None
    edge, head, record = matches[0]
    if (ram[edge-cut:edge] == head and ram[start:end] == suffix
            and ram[base:base+len(binary)] == binary and HEADER.unpack_from(ram, end) == following):
        return record


def main():
    option = sys.argv[1] if len(sys.argv) == 3 else ''
    if len(sys.argv) != 2 and option not in ('--prime', '--prime-device', '--dumb-device', '--sphal', '--pvr-sphal', '--pvr-bridge', '--pvr-import'):
        raise SystemExit("Usage: verify-pvr-full-vm.py [--prime|--prime-device|--dumb-device|--sphal|--pvr-sphal|--pvr-bridge|--pvr-import] RAM")
    prime, sphal = option in ('--prime', '--prime-device', '--dumb-device'), option in ('--sphal', '--pvr-sphal', '--pvr-bridge', '--pvr-import')
    path = Path(sys.argv[-1]).resolve(strict=True)
    if not path.is_relative_to(Path("/dev/shm")) or path.name != "ram" or not path.is_file():
        raise SystemExit("Expected a VM RAM file under /dev/shm")
    info = path.stat()
    if info.st_uid != os.getuid() or info.st_size != 2 << 30:
        raise SystemExit("Expected the current user's 2 GiB VM RAM file")
    with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as ram:
        anchor = ram.find(b"Run /j72t-preinit as init process")
        if anchor < 0:
            raise SystemExit("Missing VM preinit")
        log = ram[max(0, anchor - 200_000):anchor + 1_000_000]
        if (b"J72t Android: image-mounts" not in log or
            b"enforcing=1 old_enforcing=0" not in log or
            b"processing action (sys.boot_completed=1)" not in log):
            raise SystemExit("Missing enforcing SELinux or Android boot-complete evidence")
        start = log.find(b"init: starting service 'j72t_vm_mapper_probe'")
        if start < 0:
            raise SystemExit("Probe service did not start")
        end = log.find(b"init: Sending signal 9 to service 'j72t_vm_mapper_probe'", start)
        if end < 0:
            raise SystemExit("Probe service did not exit")
        service = log[start:end]
        started = re.search(rb"started service 'j72t_vm_mapper_probe' has pid ([0-9]+)", service)
        exited = re.search(rb"Service 'j72t_vm_mapper_probe' \(pid ([0-9]+)\) exited with status ([0-9]+)", service)
        if not started or not exited or started.group(1) != exited.group(1) or exited.group(2) != b"0":
            raise SystemExit("Probe did not exit successfully")
        pid = started.group(1)
        caller = b"Caller(pid=" + pid + b",uid=1000,sid=u:r:surfaceflinger:s0) Found "
        if caller + b"android.hardware.graphics.allocator.IAllocator/default" not in service:
            raise SystemExit("Missing declared allocator evidence")
        if caller + b"mapper/minigbm" not in service:
            raise SystemExit("Missing declared mapper evidence")
        denials = re.findall(rb"[^\x00\n]*avc:  denied[^\x00\n]*", service)
        if any(b"j72t-mapper-pro" in denial or b"j72t-sphal-pro" in denial for denial in denials):
            raise SystemExit("Probe received an SELinux denial")
        probe_records = []
        for probe in ((SPHAL_PROBE,) if sphal else PROBES):
            offset = 0
            while (offset := ram.find(probe, offset)) >= 0:
                record = log_record(ram, offset, len(probe))
                if record and record[0] == int(pid):
                    probe_records.append((record, probe))
                offset += len(probe)
        if not probe_records:
            raise SystemExit("Missing matching Android logd probe result")
        if option in ('--pvr-sphal', '--pvr-bridge', '--pvr-import'):
            start = log.find(b"init: starting service 'j72t_vm_pvr_probe'")
            if start < 0:
                raise SystemExit('PowerVR SPHAL probe did not start')
            end = log.find(b"init: Sending signal 9 to service 'j72t_vm_pvr_probe'", start)
            if end < 0:
                raise SystemExit('PowerVR SPHAL probe did not exit')
            service = log[start:end]
            started = re.search(rb"started service 'j72t_vm_pvr_probe' has pid ([0-9]+)", service)
            exited = re.search(rb"Service 'j72t_vm_pvr_probe' \(pid ([0-9]+)\) exited with status ([0-9]+)", service)
            if not started or not exited or started.group(1) != exited.group(1) or exited.group(2) != b'0':
                raise SystemExit('PowerVR SPHAL probe did not exit successfully')
            pvr_pid = int(started.group(1))
            if any(b'j72t-pvr-sphal' in line for line in re.findall(rb'[^\x00\n]*avc:  denied[^\x00\n]*', service)):
                raise SystemExit('PowerVR SPHAL probe received an SELinux denial')
            matches = []
            offset = 0
            while (offset := ram.find(PVR_SPHAL_PROBE, offset)) >= 0:
                record = log_record(ram, offset, len(PVR_SPHAL_PROBE))
                if record and record[0] == pvr_pid:
                    matches.append(record)
                offset += len(PVR_SPHAL_PROBE)
            if not matches:
                raise SystemExit('Missing matching PowerVR SPHAL probe log record')
            if option in ('--pvr-bridge', '--pvr-import'):
                caller = b'Caller(pid=' + str(pvr_pid).encode() + b',uid=1000,sid=u:r:surfaceflinger:s0) Found '
                if (caller + b'android.hardware.graphics.allocator.IAllocator/default' not in service or
                        caller + b'mapper/minigbm' not in service):
                    raise SystemExit('Missing PowerVR probe allocator or mapper lookup')
                bridge_records = []
                offset = 0
                while (offset := ram.find(PVR_BRIDGE_PROBE, offset)) >= 0:
                    record = log_record(ram, offset, len(PVR_BRIDGE_PROBE))
                    if record and record[0] == pvr_pid:
                        bridge_records.append(record)
                    offset += len(PVR_BRIDGE_PROBE)
                if not any(bridge[1] < done[1] and abs(bridge[2] - done[2]) < 10
                           for bridge in bridge_records for done in matches):
                    raise SystemExit('Missing ordered PowerVR ICD mapper bridge record')
                if option == '--pvr-import':
                    import_records = []
                    offset = 0
                    while (offset := ram.find(PVR_IMPORT_PROBE, offset)) >= 0:
                        record = log_record(ram, offset, len(PVR_IMPORT_PROBE))
                        if record and record[0] == pvr_pid:
                            import_records.append(record)
                        offset += len(PVR_IMPORT_PROBE)
                    if not any(bridge[1] < imported[1] < done[1] and
                               abs(bridge[2] - done[2]) < 10
                               for bridge in bridge_records for imported in import_records for done in matches):
                        raise SystemExit('Missing ordered PowerVR real AHB simulated import record')
        if prime:
            controlled = []
            offset = 0
            while (offset := ram.find(PRIME_MARKER, offset)) >= 0:
                record = log_record(ram, offset, len(PRIME_MARKER))
                if record and record[0] == int(pid):
                    controlled.append(record)
                offset += len(PRIME_MARKER)
            errors = []
            diagnostic = PRIME_DEVICE_DIAGNOSTIC if option in ('--prime-device', '--dumb-device') else PRIME_DIAGNOSTIC
            for match in diagnostic.finditer(ram):
                record = log_record(ram, match.start(), len(match.group()))
                if record and record[0] == int(pid):
                    errors.append(record)
            if not controlled or not errors or not any(
                error[1] < marker[1] < probe_records[0][0][1] and
                abs(error[2] - marker[2]) < 5
                for error in errors for marker in controlled
            ):
                raise SystemExit("Missing ordered PRIME diagnostic and controlled failure records")
        if option == '--dumb-device':
            dumb_errors = [record for match in DUMB_DIAGNOSTIC.finditer(ram)
                           if (record := log_record(ram, match.start(), len(match.group()))) and record[0] == int(pid)]
            dumb_markers = []
            offset = 0
            while (offset := ram.find(DUMB_MARKER, offset)) >= 0:
                record = log_record(ram, offset, len(DUMB_MARKER))
                if record and record[0] == int(pid):
                    dumb_markers.append(record)
                offset += len(DUMB_MARKER)
            if not any(error[1] < marker[1] < probe_records[0][0][1] and
                       abs(error[2] - marker[2]) < 5
                       for error in dumb_errors for marker in dumb_markers):
                raise SystemExit("Missing ordered dumb-buffer diagnostic and controlled failure records")
        homes = []
        for match in LAUNCHER.finditer(ram):
            if match.start() % 16384 < HEADER.size:
                record = split_launcher_record(ram, match.start(), match.group())
            else:
                record = log_record(ram, match.start(), len(match.group()))
            if record and abs(record[2] - probe_records[0][0][2]) < 120:
                homes.append((record, match.group()[1:].replace(b"\0", b" ").decode().strip()))
                break
        if not homes:
            split = split_launcher_payload(ram)
            if split and abs(split[0][2] - probe_records[0][0][2]) < 120:
                homes.append((split[0], split[1][1:].replace(b"\0", b" ").decode().strip()))
        if not homes:
            raise SystemExit("Missing Launcher3 displayed event")
        print("PASS Android init reached boot-complete with SELinux enforcing")
        print("PASS VM-only probe used surfaceflinger domain and declared allocator/mapper")
        print(f"PASS probe pid={pid.decode()} exited 0 and emitted a matching logd record")
        print("LOG " + probe_records[0][1][1:].replace(b"\0", b" ").decode().strip())
        if sphal:
            print("PASS system-path probe opened declared provider through exported SPHAL namespace")
        if option in ('--pvr-sphal', '--pvr-bridge', '--pvr-import'):
            print('PASS PowerVR ICD loaded in SPHAL with enforcing SELinux, SurfaceFlinger domain and generated linker configuration')
            print('PASS PowerVR probe created a Vulkan instance and found no physical GPU')
        if option in ('--pvr-bridge', '--pvr-import'):
            print('PASS VM-only ICD hook resolved the real mapper for an AHB and rejected a wrong pitch')
        if option == '--pvr-import':
            print('PASS actual ICD memory-import path used a real AHB with a simulated winsys and rejected invalid cases')
        if prime:
            print("PASS same process logged expected ENOTTY and numeric PRIME failure details")
        if option in ('--prime-device', '--dumb-device'):
            print("PASS diagnostic recorded /dev/null device and buffer stat details")
        if option == '--dumb-device':
            print("PASS same process recorded expected dumb-buffer error, device and geometry")
        print("PASS Launcher3 displayed event was recorded in the same VM boot")
        print("LOG " + homes[0][1])
        print("LIMIT: virtual hardware; no physical GPU import or touch interaction tested")


if __name__ == "__main__":
    main()
