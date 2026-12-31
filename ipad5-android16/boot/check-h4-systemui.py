"""Confirm SystemUI service startup in the running disposable H4 VM."""
import mmap
import re
import runpy
import sys
import struct
from pathlib import Path

decoder = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
entries, HEADER = decoder["text_entries"], decoder["HEADER"]


# InputDispatcher::dispatchFocusLocked and InputMonitor both use event
# 62001. A focus request does not establish delivery to that channel.
FOCUS_PREFIX = struct.pack("<IBBB", 62001, 3, 2, 2)
FOCUS = re.compile(re.escape(FOCUS_PREFIX))
LAUNCHER = re.compile(rb"[0-9a-f]+ com\.android\.launcher3/com\.android\.launcher3"
                      rb"\.uioverrides\.QuickstepLauncher")


def focus_events(mem, server, after):
    for match in FOCUS.finditer(mem, HEADER.size):
        pos = match.start()
        fields = HEADER.unpack_from(mem, pos - HEADER.size)
        uid, pid, tid, seq, _, nsec, length = fields
        if (uid != 1000 or pid != server or not 0 < tid < 4194304
                or not after < seq < 1 << 48 or nsec >= 10**9 or not 16 < length <= 4068):
            continue
        data = mem[pos:pos + length]
        if (len(data) != length or not data.startswith(FOCUS_PREFIX)
                or HEADER.unpack_from(mem, pos - HEADER.size) != fields):
            continue
        end = 11 + struct.unpack_from("<I", data, 7)[0]
        if (end + 5 > length or data[end] != 2
                or end + 5 + struct.unpack_from("<I", data, end + 1)[0] != length):
            continue
        msg = data[11:end]
        for prefix in (b"Focus entering ", b"Focus leaving ", b"Focus request "):
            if msg.startswith(prefix):
                yield seq, prefix, msg[len(prefix):]
                break


def launcher_focused(mem, server, after):
    # Collapse duplicate log buffers, reject ambiguous sequence numbers.
    events = {}
    for seq, action, channel in focus_events(mem, server, after):
        if events.setdefault(seq, (action, channel)) != (action, channel):
            return False
    if not events:
        return False
    last = max(events)
    action, channel = events[last]
    return (action == b"Focus entering " and LAUNCHER.fullmatch(channel) is not None
            and any(seq < last and event == (b"Focus request ", channel)
                    for seq, event in events.items()))


def camera_guard(mem, server, after):
    starts = set()
    for uid, pid, seq, _, msg in entries(mem, b"ActivityManager"):
        if uid != 1000 or pid != server or seq <= after:
            continue
        match = re.match(rb"Start proc ([1-9][0-9]{0,6}):com\.android\.camera2/", msg)
        if match:
            starts.add((int(match[1]), seq))
        if b"com.android.camera2" in msg and (b"has died" in msg or b"ANR in" in msg):
            raise ValueError("Camera2 died or stopped responding")
    handled = {(uid, pid, seq) for uid, pid, seq, level, msg in entries(mem, b"J72Camera")
               if uid >= 10000 and level == 4 and msg == b"no camera devices"}
    if len(starts) != 1 or len(handled) != 1:
        raise ValueError("Missing unique Camera2 start and zero-device event")
    camera, start = starts.pop()
    _, pid, end = handled.pop()
    if camera != pid or pid == server or end <= start:
        raise ValueError("Wrong Camera2 process or log sequence")


def service_record(mem):
    starts = set()
    for uid, pid, seq, _, msg in entries(mem, b"ActivityManager"):
        if uid != 1000:
            continue
        match = re.match(rb"Start proc ([1-9][0-9]{0,6}):com\.android\.systemui/", msg)
        if match:
            starts.add((pid, seq, int(match[1])))
        if b"com.android.systemui" in msg and (b"has died" in msg or b"ANR in" in msg):
            raise ValueError("SystemUI crash or unresponsive process")
    if len(starts) != 1:
        raise ValueError("Expected one retained SystemUI process start")
    server, start, ui = starts.pop()
    if server == ui or ui >= 4194304:
        raise ValueError("Invalid SystemUI process")
    finishes = set()
    for _, pid, seq, _, msg in entries(mem, b"SystemUIBootTiming"):
        if pid != ui or seq <= start:
            continue
        match = re.fullmatch(rb"StartServices took to complete: ([0-9]+)ms", msg)
        if match:
            finishes.add((seq, int(match[1])))
    if len(finishes) != 1:
        raise ValueError("Expected one retained SystemUI StartServices result")
    return (server, start, ui, *finishes.pop())


def confirm(mem):
    return service_record(mem)[-1]


def inspect(root):
    if (root.parent != Path("/dev/shm") or not re.fullmatch("j72t-staged-[a-zA-Z0-9]{8}", root.name)
            or root.is_symlink()):
        raise ValueError("Expected a disposable guest")
    ram = root / "ram"
    if (ram.is_symlink() or not ram.is_file() or ram.stat().st_size != 2 << 30):
        raise ValueError("Expected the H4 guest RAM file")
    with ram.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mem:
        return confirm(mem)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected the running H4 private guest directory")
    print("SystemUI process and StartServices verified", inspect(Path(sys.argv[1])), "ms")
