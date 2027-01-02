"""Cross-check retained Bionic service properties against Android graphics logs."""
import re
import struct
import time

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


# See Bionic prop_area.cpp and prop_area.h. Each area starts on a guest
# page. Only follow offsets within the same captured 16 KiB page.
PAGE = 16384
SIGNATURE = struct.pack("<II", 0x504f5250, 0xfc6ed0ab)
NODE = struct.Struct("<5I")
SF_KEY = b"init.svc.surfaceflinger"


def sf_offset(page):
    return property_offset(page, SF_KEY, b"running")


def property_offset(page, key, value):
    """Return the offset of an exact, clean, short Bionic property in a single page."""
    if not key or not value or len(value) > 91 or b"\0" in key + value:
        raise ValueError("Invalid short property")
    if len(page) != PAGE or page[8:16] != SIGNATURE or any(page[16:128]):
        return None
    used = struct.unpack_from("<I", page)[0]
    if not 112 <= used <= (1 << 20) - 128 or used % 4:
        return None
    data = page[128:128+used]
    offset = 0
    seen = set()
    for token in key.split(b"."):
        offset = NODE.unpack_from(data, offset)[4]
        while True:
            if (offset < 112 or offset % 4 or offset in seen
                    or offset + NODE.size > len(data)):
                return None
            seen.add(offset)
            size, prop, left, right, _ = NODE.unpack_from(data, offset)
            start = offset + NODE.size
            if not size or start + size >= len(data) or data[start+size]:
                return None
            label = data[start:start+size]
            if label == token:
                break
            # Bionic orders siblings by length before comparing bytes.
            offset = left if (len(token), token) < (size, label) else right
    if prop < 112 or prop % 4 or prop + 97 + len(key) > len(data):
        return None
    if data[prop+96:prop+97+len(key)] != key + b"\0":
        return None
    if data[prop:prop+5+len(value)] != struct.pack("<I", len(value) << 24) + value + b"\0":
        if key == SF_KEY:
            raise ValueError("SurfaceFlinger property changed or not running")
        raise ValueError("Unexpected or updated graphics property")
    return prop + 128


class DuplicateSnapshot(ValueError):
    """Two complete, byte-identical property pages in a live scan."""


class LiveProperty:
    """Carry a duplicate observation across the three navigation checkpoints."""

    def __init__(self):
        self.page = None
        self.attempts = 0

    def sample(self, mem, *, final=False):
        self.attempts += 1
        try:
            return live_sf_area(mem, previous=self.page)
        except DuplicateSnapshot as duplicate:
            if final or self.attempts >= 3:
                raise
            self.page = duplicate.page
            print("VM pending unique SurfaceFlinger tree", flush=True)
            return None


def live_sf_area(mem, *, previous=None):
    # A page migration can overlap the linear RAM scan. Require a
    # subsequent unique, unchanged tree before accepting the observation.
    try:
        return sf_area(mem, previous=previous)
    except DuplicateSnapshot as duplicate:
        print("VM rescanning duplicate SurfaceFlinger snapshot", flush=True)
        for delay in (.025, .075, .15):
            time.sleep(delay)
            try:
                return sf_area(mem, previous=duplicate.page)
            except DuplicateSnapshot:
                continue
        raise


def sf_area(mem, expected=None, *, previous=None):
    found = []
    headers = keyed = same_offset = running = 0
    metadata = []
    first_page = None
    identical = True
    for base in range(0, len(mem) - PAGE + 1, PAGE):
        if mem[base+8:base+16] != SIGNATURE:
            continue
        page = mem[base:base+PAGE]
        headers += 1
        if SF_KEY + b"\0" in page:
            keyed += 1
            if expected is not None and page[expected+96:].startswith(SF_KEY + b"\0"):
                same_offset += 1
                running += int(page[expected:expected+12] == b"\0\0\0\x07running\0")
        offset = sf_offset(page)
        if offset is not None:
            if sf_offset(mem[base:base+PAGE]) != offset:
                raise ValueError("Unstable SurfaceFlinger property location")
            if previous is not None and page != previous:
                raise ValueError("Changed SurfaceFlinger snapshot during rescan")
            found.append(offset)
            # No property values or memory addresses in the diagnostic.
            used, serial = struct.unpack_from("<II", page)
            metadata.append((offset, used, serial))
            if first_page is None:
                first_page = page
            else:
                identical &= page == first_page
    if not found:
        # Diagnostic counts only. Never accept a literal outside a verified tree.
        raise MissingProperty(f"No complete SurfaceFlinger property tree, headers={headers}, "
                              f"keyed={keyed}, expected_offset={same_offset}, running={running}")
    if len(found) != 1:
        detail = (f"Expected one complete SurfaceFlinger property tree, found {len(found)}, "
                  f"offset/used/serial={metadata[:4]}, identical_pages={identical}")
        if len(found) == 2 and identical:
            error = DuplicateSnapshot(detail)
            error.page = first_page
            raise error
        raise ValueError(detail)
    return found[0]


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


def check_retained(mem, decoder, live_ids, panel, *, sf_start=None):
    """Check every PID and property together after navigation."""
    if sf_start is not None and sf_area(mem, expected=sf_start) != sf_start:
        raise ValueError("Changed SurfaceFlinger property tree after navigation")
    retained = check(mem, decoder, panel=panel)
    if live_ids != {name: pid for name, (pid, _) in retained.items()}:
        raise ValueError("Graphics PID changed during navigation")
    if sf_start is not None:
        print("VM SurfaceFlinger property tree after navigation", sf_start, flush=True)
    if panel is not None:
        print("VM panel AR24 composer verified", panel, flush=True)
    print("VM graphics domains matched init properties and logd", flush=True)


VM_PROBES = {
    b"j72t_vm_mapper_probe": (b"J72Sphal", b"PASS real AHB and declared mapper via SPHAL namespace"),
    b"j72t_vm_pvr_probe": (b"J72PvrBridge", b"PASS ICD mapper lookup real AHB valid and wrong-pitch rejected"),
}


def vm_probe_calls(log, launches, calls, records):
    """Attribute only the two one-shot VM probes, never a second compositor."""
    verified = set()
    for service, (tag, message) in VM_PROBES.items():
        starts = [m for m in launches if m[1] == service]
        if len(starts) != 1:
            raise ValueError("Expected one VM probe start")
        start = starts[0]
        pid = start[2]
        if int(pid) >= 4194304 or sum(m[2] == pid for m in launches) != 1:
            raise ValueError("Reused VM probe PID")
        exited = rb"\xff\xff\?init: Service '" + service + rb"' \(pid (\d+)\) exited with status (\d+) oneshot "
        exits = list(re.finditer(exited, log))
        if len(exits) != 1 or exits[0].groups() != (pid, b"0"):
            raise ValueError("Missing clean VM probe exit")
        rows = [m for m in calls if m[1] == pid]
        if not rows or any(not start.end() <= m.start() < exits[0].start() or
                           m.groups()[1:] != (b"1000", b"surfaceflinger", b"allocator.IAllocator")
                           for m in rows):
            raise ValueError("Unexpected VM probe lifetime or graphics interface")
        retained = set(records(tag))
        if (len(retained) != 1 or not any((uid, source, level, body) == (1000, int(pid), 4, message)
                                          for uid, source, _, level, body in retained)):
            raise ValueError("Unconfirmed VM probe result")
        verified.add(pid)
    return verified


def live_domains(log, *, probe_records=None):
    # Require complete kernel records, not strings from init scripts or binaries.
    started = rb"\xff\xff\?init: \.\.\. started service '([^']+)' has pid ([1-9]\d{0,6})\n"
    caller = (rb"\xff\xff\?servicemanager: Caller\(pid=([1-9]\d{0,6}),uid=(\d+),sid=u:r:([a-z_]+):s0\)"
              rb" Found android\.hardware\.graphics\.(allocator\.IAllocator|composer3\.IComposer)"
              rb"/default in device VINTF manifest\.\n")
    ids = {}
    calls = list(re.finditer(caller, log))
    launches = list(re.finditer(started, log))
    if probe_records is not None:
        probes = vm_probe_calls(log, launches, calls, probe_records)
        calls = [m for m in calls if m[1] not in probes]
    for name, domain, interfaces in (
            (b"vendor.graphics.allocator", b"hal_graphics_allocator_default", {b"allocator.IAllocator"}),
            (b"vendor.hwcomposer-3", b"hal_graphics_composer_default", {b"composer3.IComposer"}),
            (b"surfaceflinger", b"surfaceflinger", {b"allocator.IAllocator", b"composer3.IComposer"})):
        starts = [m for m in launches if m[1] == name]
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

    probe_mode = len(sys.argv) == 3 and sys.argv[1] == "--panel-probes"
    panel_mode = probe_mode or (len(sys.argv) == 3 and sys.argv[1] == "--panel")
    if not panel_mode and len(sys.argv) != 2:
        raise SystemExit("Usage: audit-graphics-services.py [--panel|--panel-probes] /dev/shm/j72t-staged-XXXXXXXX")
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
                records = (lambda tag: decoder["text_entries"](mem, tag)) if probe_mode else None
                ids = live_domains(log, probe_records=records)
            services = check(mem, decoder, panel=pid)
            if panel_mode and ids != {name: row[0] for name, row in services.items()}:
                raise ValueError("Inconsistent panel service identities")
            print(json.dumps(services, sort_keys=True))
