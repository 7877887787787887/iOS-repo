"""Cross-check retained Bionic service properties against Android graphics logs."""
import re

SERVICES = {
    b"vendor.graphics.allocator": b"android.hardware.graphics.allocator-service.minigbm",
    b"vendor.hwcomposer-3": b"drmhwc",
    b"surfaceflinger": b"SurfaceFlinger",
}


def check(mem, decoder):
    # bionic/libc/system_properties/include/system_properties/prop_info.h
    # Four-byte serial, 92-byte value area, then the NUL-terminated name.
    states = {}
    for name, tag in SERVICES.items():
        fields = []
        for prefix in (b"init.svc.", b"init.svc_debug_pid.", b"ro.boottime."):
            key = prefix + name + b"\0"
            values = set()
            for pos in decoder["literal_offsets"](mem, key, 96):
                start = pos - 96
                record = mem[start:pos+len(key)]
                size = record[3]
                if (start % 4 or size >= 92 or record[96:] != key or
                        record[4+size] or b"\0" in record[4:4+size]):
                    continue
                # Low bits are the write counter. Require a clean first value.
                if record[:3] != bytes(3) or mem[start:pos+len(key)] != record:
                    raise ValueError(f"Updated or unstable {key!r}")
                values.add(record[4:4+size])
            if len(values) != 1:
                raise ValueError(f"Missing or conflicting {key!r}")
            fields.append(values.pop())
        state, pid, started = fields
        if (state != b"running" or not re.fullmatch(rb"[1-9][0-9]{0,6}", pid)
                or not 1 < int(pid) < 4194304 or not re.fullmatch(rb"[1-9][0-9]{0,12}", started)):
            raise ValueError(f"Invalid service state {name!r}")
        rows = {(uid, proc) for uid, proc, _, _, _ in decoder["text_entries"](mem, tag)}
        if (1000, int(pid)) not in rows:
            raise ValueError(f"No matching UID 1000 service log for {name!r}")
        states[name.decode()] = (int(pid), int(started))
    if len({pid for pid, _ in states.values()}) != 3:
        raise ValueError("Duplicated graphics service PID")
    return states


if __name__ == "__main__":
    import json
    import mmap
    import os
    from pathlib import Path
    import runpy
    import stat
    import sys

    if len(sys.argv) != 2:
        raise SystemExit("Usage: audit-graphics-services.py /dev/shm/j72t-staged-XXXXXXXX")
    folder = Path(sys.argv[1])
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
            print(json.dumps(check(mem, decoder), sort_keys=True))
