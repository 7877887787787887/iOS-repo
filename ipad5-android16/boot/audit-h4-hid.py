"""Verify VFS reads by the Android system server in an instrumented H4 VM."""
import json
from pathlib import Path
import re
import runpy
import sys

here = Path(__file__).resolve().parent
reader = runpy.run_path(str(here / "audit-h4-volume.py"))
paths = runpy.run_path(str(here / "h4-wakeup-policy.py"))["HID_NODES"]
PREFIX = b"\xff\xff?hid: J72VM HID "
EVENT = re.compile(rb"read=([01]) pid=([1-9]\d{0,6}) country=([0-9a-f]{2}) path=([a-zA-Z0-9._:/-]{1,180}) end")


def country(server, ram, inputs):
    if not 1 < server < 4194304:
        raise ValueError("Unexpected system server")
    for _, pid, _, _, msg in inputs:
        if pid == server and b"denied" in msg and b'country' in msg:
            raise ValueError("Country read denied")
    registered, reads = {}, {}
    pos = 0
    while (pos := ram.find(PREFIX, pos)) != -1:
        pos += len(PREFIX)
        row = EVENT.match(ram, pos)
        if not row or int(row[2]) >= 4194304:
            raise ValueError("Malformed input trace")
        path = row[4].decode()
        if path not in paths or row[3] != b"00":
            raise ValueError("Wrong QEMU input descriptor")
        if row[1] == b"0":
            if path in registered:
                raise ValueError("Repeated HID registration")
            registered[path] = row[3]
        elif int(row[2]) == server:
            reads[path] = row[3]
    if set(registered) != set(paths) or reads != registered:
        raise ValueError("Missing USB HID registration or Android read")
    return {"system_server": server, "country": {path: reads[path].decode() for path in paths}}


def audit(ram):
    server = reader["service"](ram)[0]
    return country(server, ram, reader["entries"](ram, b"InputReader"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Expected PRIVATE_H4_GUEST_DIR")
    print(json.dumps(reader["inspect"](Path(sys.argv[1]), audit), indent=2))
