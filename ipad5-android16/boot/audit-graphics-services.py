"""Cross-check retained Bionic service properties against Android graphics logs."""
import re

SERVICES = {
    b"vendor.graphics.allocator": b"android.hardware.graphics.allocator-service.minigbm",
    b"vendor.hwcomposer-3": b"drmhwc",
    b"surfaceflinger": b"SurfaceFlinger",
}


def panel_pid(log):
    if (log.count(b"\xff\xff?J72VM panel EDID 148x197 mm normal 60 Hz") != 1 or
            b"pixel format with alpha exposed but blend mode not setup" in log or
            b"J72VM panel metadata error" in log):
        raise ValueError("Missing or invalid panel metadata")
    rows = re.findall(rb"\xff\xff\?J72VM H4 AR24 prepared uid=1000 pid=([1-9]\d{0,6}) end", log)
    if len(rows) != 1 or int(rows[0]) >= 4194304:
        raise ValueError("Missing or duplicate AR24 plane preparation")
    return int(rows[0])


class MissingProperty(ValueError):
    """No usable copy was retained. A conflicting value is a hard failure."""


def check(mem, decoder, *, panel=None):
    # bionic/libc/system_properties/include/system_properties/prop_info.h
    # Four-byte serial, 92-byte value area, then the NUL-terminated name.
    states = {}
    for name, tag in SERVICES.items():
        fields = []
        for prefix in (b"init.svc.", b"init.svc_debug_pid.", b"ro.boottime."):
            key = prefix + name + b"\0"
            values = set()
            matches = page_edges = aligned = 0
            for pos in decoder["literal_offsets"](mem, key, 96):
                start = pos - 96
                matches += 1
                aligned += int(start % 4 == 0)
                page_edges += int(start // 16384 != (pos + len(key) - 1) // 16384)
                record = mem[start:pos+len(key)]
                size = record[3]
                # Bare init property names also occur in zero-filled buffers.
                # No empty property can establish a PID, start time or state.
                if (start % 4 or not 0 < size < 92 or record[96:] != key or
                        record[4+size] or b"\0" in record[4:4+size]):
                    continue
                # Low bits are the write counter. Require a clean first value.
                if record[:3] != bytes(3) or mem[start:pos+len(key)] != record:
                    raise ValueError(f"Updated or unstable {key!r}")
                values.add(record[4:4+size])
            if not values:
                raise MissingProperty(f"No complete {key!r} value, names={matches}, "
                                      f"aligned={aligned}, crossing_16k={page_edges}")
            if len(values) != 1:
                raise ValueError(f"Expected one {key!r} value, got {len(values)}")
            fields.append(values.pop())
        state, pid, started = fields
        if (state != b"running" or not re.fullmatch(rb"[1-9][0-9]{0,6}", pid)
                or not 1 < int(pid) < 4194304 or not re.fullmatch(rb"[1-9][0-9]{0,12}", started)):
            raise ValueError(f"Invalid service state {name!r}")
        entries = list(decoder["text_entries"](mem, tag))
        rows = {(uid, proc) for uid, proc, _, _, _ in entries}
        if panel is not None and tag == b"drmhwc":
            # A healthy composer may produce no logd entries. Require the
            # kernel to identify this process preparing an AR24 framebuffer.
            if panel != int(pid) or any(record[3] >= 5 for record in entries):
                raise ValueError("Composer PID mismatch or DRM warning")
        elif (1000, int(pid)) not in rows:
            raise ValueError(f"No matching UID 1000 service log for {name!r}")
        states[name.decode()] = (int(pid), int(started))
    if len({pid for pid, _ in states.values()}) != 3:
        raise ValueError("Duplicated graphics service PID")
    return states


def check_retained(mem, decoder, live_ids, panel):
    """Check every PID and property together after navigation."""
    retained = check(mem, decoder, panel=panel)
    if live_ids != {name: pid for name, (pid, _) in retained.items()}:
        raise ValueError("Graphics PID changed during navigation")
    if panel is not None:
        print("VM panel AR24 composer verified", panel, flush=True)
    print("VM graphics domains matched init properties and logd", flush=True)


def live_domains(log):
    # Require complete kernel records, not strings from init scripts or binaries.
    started = rb"\xff\xff\?init: \.\.\. started service '([^']+)' has pid ([1-9]\d{0,6})\n"
    caller = (rb"\xff\xff\?servicemanager: Caller\(pid=([1-9]\d{0,6}),uid=(\d+),sid=u:r:([a-z_]+):s0\)"
              rb" Found android\.hardware\.graphics\.(allocator\.IAllocator|composer3\.IComposer)"
              rb"/default in device VINTF manifest\.\n")
    ids = {}
    calls = list(re.finditer(caller, log))
    for name, domain, interfaces in (
            (b"vendor.graphics.allocator", b"hal_graphics_allocator_default", {b"allocator.IAllocator"}),
            (b"vendor.hwcomposer-3", b"hal_graphics_composer_default", {b"composer3.IComposer"}),
            (b"surfaceflinger", b"surfaceflinger", {b"allocator.IAllocator", b"composer3.IComposer"})):
        starts = [m for m in re.finditer(started, log) if m[1] == name]
        if len(starts) != 1 or int(starts[0][2]) >= 4194304:
            raise ValueError(f"Missing or repeated init record for {name!r}")
        pid = starts[0][2]
        rows = [m for m in calls if m[1] == pid or m[3] == domain]
        if (not interfaces.issubset({m[4] for m in rows}) or
                any(m.start() <= starts[0].start() or m[1] != pid or m[2] != b"1000" or m[3] != domain
                    for m in rows)):
            raise ValueError(f"Inconsistent live graphics domain for {name!r}")
        ids[name.decode()] = int(pid)
    if len(set(ids.values())) != 3:
        raise ValueError("Duplicate graphics PID")
    return ids

if __name__ == "__main__":
    import json
    import mmap
    import os
    from pathlib import Path
    import runpy
    import stat
    import sys

    panel_mode = len(sys.argv) == 3 and sys.argv[1] == "--panel"
    if not panel_mode and len(sys.argv) != 2:
        raise SystemExit("Usage: audit-graphics-services.py [--panel] /dev/shm/j72t-staged-XXXXXXXX")
    folder = Path(sys.argv[-1])
    info = folder.lstat()
    if (not re.fullmatch(r"/dev/shm/j72t-staged-[A-Za-z0-9]{8}", str(folder))
            or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or not (folder / "h4-selftest").is_file()):
        raise SystemExit("Expected an isolated H4 guest")
    decoder = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
    with os.fdopen(os.open(folder / "ram", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_size != 2 << 30):
            raise SystemExit("Unexpected H4 RAM file")
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mem:
            pid = None
            if panel_mode:
                observer = runpy.run_path(str(Path(__file__).with_name("observe-staged.py")))
                offset = observer["find_boot_log"](mem, False, True, f.fileno())
                if offset < 0:
                    raise ValueError("No expanded Android boot log")
                end = mem.find(observer["START"], offset + 1, offset + 524288)
                log = mem[offset:end if end >= 0 else offset + 524288]
                pid = panel_pid(log)
                ids = live_domains(log)
            services = check(mem, decoder, panel=pid)
            if panel_mode and ids != {name: row[0] for name, row in services.items()}:
                raise ValueError("Inconsistent panel service identities")
            print(json.dumps(services, sort_keys=True))
