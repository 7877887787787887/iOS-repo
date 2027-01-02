"""Cross-check retained CPU monitoring records from a stopped private H4 guest."""
import argparse
import ctypes as c
from pathlib import Path
import runpy
import re
import time


HERE = Path(__file__).resolve().parent
nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
logd = runpy.run_path(str(HERE / "read-vm-logd.py"))
freq = runpy.run_path(str(HERE / "h4-vm-frequency.py"))
HEADER = logd["HEADER"]
TAGS = (b"ActivityManager", b"CpuMonitorService", b"SystemServiceRegistry",
        b"SystemServerTiming", b"DropBoxManagerService", b"SystemUIBootTiming")
LIMIT = 65536


def records(blob):
    """Require a complete SerializedLogChunk. Never salvage a partial prefix."""
    pos = last = 0
    rows = []
    while pos < len(blob):
        if pos + HEADER.size > len(blob):
            raise ValueError("Short log record header")
        fields = HEADER.unpack_from(blob, pos)
        uid, pid, tid, seq, sec, ns, n = fields
        pos += HEADER.size
        if (not 0 < pid < 4194304 or not 0 < tid < 4194304 or not last < seq < 1 << 48
                or ns >= 10**9 or not 0 < n <= 4068 or pos + n > len(blob)):
            raise ValueError("Invalid serialized log chunk")
        body = blob[pos:pos+n]
        tag, sep, tail = body[1:].partition(b"\0")
        if tag in TAGS and sep and 2 <= body[0] <= 7 and tail.endswith(b"\0"):
            rows.append((tag, (uid, pid, seq, body[0], tail[:-1])))
        pos += n
        last = seq
    return rows


def compressed(mem):
    # The userdebug 256 KiB log rings compress complete records in chunks
    # of one quarter of the ring. The next maximum-size record did not fit.
    lib = c.CDLL("libzstd.so.1")
    size = c.c_size_t
    lib.ZSTD_getFrameContentSize.argtypes = [c.c_char_p, size]
    lib.ZSTD_getFrameContentSize.restype = c.c_ulonglong
    lib.ZSTD_findFrameCompressedSize.argtypes = [c.c_char_p, size]
    lib.ZSTD_findFrameCompressedSize.restype = size
    lib.ZSTD_decompress.argtypes = [c.c_void_p, size, c.c_char_p, size]
    lib.ZSTD_decompress.restype = size
    output = c.create_string_buffer(LIMIT)
    candidates = 0
    for count, pos in enumerate(logd["literal_offsets"](mem, b"\x28\xb5\x2f\xfd", 0), 1):
        if count > 131072:
            raise ValueError("Excessive compressed signatures")
        prefix = mem[pos:pos+18]
        expected = lib.ZSTD_getFrameContentSize(prefix, len(prefix))
        if not LIMIT - 4096 < expected <= LIMIT:
            continue
        candidates += 1
        if candidates > 512:
            raise ValueError("Excessive log chunk candidates")
        data = mem[pos:pos+LIMIT+1024]
        n = lib.ZSTD_findFrameCompressedSize(data, len(data))
        if not 0 < n <= len(data) or lib.ZSTD_decompress(output, LIMIT, data, n) != expected:
            continue
        if data[:n] != mem[pos:pos+n]:
            raise ValueError("Guest memory changed")
        try:
            chunk = records(output.raw[:expected])
        except ValueError:
            continue
        yield chunk


def merge(groups):
    by_seq = {}
    tags = {k: set() for k in TAGS}
    for group in groups:
        for tag, row in group:
            if by_seq.setdefault(row[2], (tag, row)) != (tag, row):
                raise ValueError(f"Conflicting retained sequence {row[2]} for {tag!r}")
            tags[tag].add(row)
    return tags


def confirm(server, tags):
    if {r[1] for r in tags[b"ActivityManager"] if r[0] == 1000} != {server}:
        raise ValueError("System server changed")
    cpu = tags[b"CpuMonitorService"]
    end = freq["monitor"](server, cpu, tags[b"SystemServiceRegistry"])
    if any(r[:2] != (1000, server) for r in cpu):
        raise ValueError("Conflicting CPU monitor writers")
    starts = {r[2] for r in cpu if r[-1] == b"Starting debug monitoring"}
    if len(starts) != 1 or min(starts) >= end:
        raise ValueError("Missing CPU monitor startup")
    return min(starts), end


def service_start(mem, pos, name, server):
    """Read an independent ActivityManager text entry during the binary event scan."""
    marker = b"\x04ActivityManager\0Start proc "
    head = mem[max(0, pos-len(marker)-8):pos]
    prefix = re.search(re.escape(marker) + rb"[1-9][0-9]{0,6}:\Z", head)
    if not prefix:
        return None
    begin = pos - len(prefix[0]) - HEADER.size
    if begin < 0:
        return None
    fields = HEADER.unpack_from(mem, begin)
    if fields[:2] != (1000, server) or not 0 < fields[-1] <= 4068:
        return None
    end = begin + HEADER.size + fields[-1]
    block = mem[begin:end]
    if len(block) != end - begin or not block.startswith(prefix[0]+name+b"/", HEADER.size):
        return None
    rows = list(logd["text_entries"](block, b"ActivityManager"))
    if len(rows) != 1 or rows[0][:3] != (1000, server, fields[3]) or mem[begin:end] != block:
        return None
    return rows[0]


def capture(mem, origin, now, sleep, ui):
    def elapsed():
        return now() - origin

    early = set()
    events = set()
    task = b"com.android.systemui"
    server = None
    focus = None

    def sample(tag):
        rows = set(logd["text_entries"](mem, tag))
        # Only keep the records being measured from the rotating live
        # buffers. The stopped read below still checks every retained tag.
        for row in rows:
            if (tag == b"CpuMonitorService"
                    or (tag == b"ActivityManager" and task in row[-1])
                    or (tag == b"SystemUIBootTiming" and row[-1].startswith(b"StartServices took"))):
                early.add((tag, row))
        return rows

    # Scan only until the relevant buffers rotate. The observer runs in
    # a separate process so the recorder can keep up with display commits.
    sleep(max(0, 9.75 - elapsed()))
    while elapsed() < 12:
        rows = sample(b"CpuMonitorService")
        starts = {r[1] for r in rows if r[0] == 1000 and r[-1] == b"Starting debug monitoring"}
        if len(starts) == 1:
            server = starts.pop()
            print("Observed CPU monitor at", round(elapsed(), 3), flush=True)
            break
    def occurrence(pos):
        row = service_start(mem, pos, task, server)
        if row is not None:
            early.add((b"ActivityManager", row))

    sleep(max(0, 10.9 - elapsed()))
    while elapsed() < 16:
        if not server:
            for uid, pid, _, _, _ in sample(b"ActivityManager"):
                if uid == 1000:
                    if server is not None and server != pid:
                        raise ValueError("Multiple live ActivityManager identities")
                    server = pid
        if server:
            events.update(logd["process_events"](mem, server, task, on_occurrence=occurrence))
        if len(events) >= 2:
            print("Observed SystemUI start and bind at", round(elapsed(), 3), flush=True)
            # The binary start may have arrived during the ActivityManager
            # scan. Re-read the text independently before the buffer rotates.
            sample(b"ActivityManager")
            if not any(k == b"ActivityManager" and row[-1].startswith(b"Start proc ")
                       for k, row in early):
                for chunk in compressed(mem):
                    early.update((k, row) for k, row in chunk
                                 if k == b"ActivityManager" and task in row[-1])
            break
    for due in (14.3, 15.7, 16.6, 17.6, 19.2, 21.5):
        sleep(max(0, due - elapsed()))
        rows = sample(b"SystemUIBootTiming")
        if any(r[-1].startswith(b"StartServices took to complete: ") for r in rows):
            print("Observed SystemUI timing at", round(elapsed(), 3), flush=True)
            break
    sleep(max(0, 19.05 - elapsed()))
    sample(b"CpuMonitorService")
    for due in (24.3, 25.8, 27.2, 28.8):
        if not server:
            break
        sleep(max(0, due - elapsed()))
        if ui["launcher_focused"](mem, server, 0):
            focus = elapsed()
            print("Observed Launcher focus at", round(focus, 3), flush=True)
            break
    return early, server, events, focus


def identity(server, events, tags):
    rows = sorted(set(events))
    if (len(rows) != 2 or rows[0][2] is None or rows[1][2:] != (None, None, None)
            or rows[0][1] != rows[1][1] or rows[0][3] != b"service"
            or not rows[0][4].startswith(b"{com.android.systemui/")):
        raise ValueError("Missing or repeated SystemUI start and bind")
    start, pid, owner, _, component = rows[0]
    bound = rows[1][0]
    expected = (f"Start proc {pid}:com.android.systemui/u0a{owner - 10000} for service ".encode()
                + component)
    starts = set()
    for uid, writer, seq, _, msg in tags[b"ActivityManager"]:
        if (uid, writer) != (1000, server) or b"com.android.systemui" not in msg:
            continue
        if msg.startswith(b"Start proc ") and b":com.android.systemui/" in msg:
            if msg != expected:
                raise ValueError("Conflicting SystemUI text start")
            starts.add(seq)
        if any(s in msg for s in (b"has died", b"ANR in", b"Killing ", b"crashed service")):
            raise ValueError("SystemUI failure")
    if len(starts) != 1 or not start < min(starts) < bound:
        raise ValueError("Missing independent SystemUI start")
    timings = set()
    for uid, writer, seq, _, msg in tags[b"SystemUIBootTiming"]:
        if msg.startswith(b"StartServices took to complete: "):
            match = re.fullmatch(rb"StartServices took to complete: ([0-9]+)ms", msg)
            if not match or (uid, writer) != (owner, pid) or seq <= bound:
                raise ValueError("Conflicting SystemUI timing")
            timings.add((seq, int(match[1])))
    if len(timings) != 1:
        raise ValueError("Expected a unique SystemUI startup duration")
    return pid, start, bound, *timings.pop()


def verify(mem, observed=None):
    nav["require_boot"](mem, logd)
    live = [(k, entry) for k in TAGS for entry in logd["text_entries"](mem, k)]
    servers = {row[1] for tag, row in live if tag == b"ActivityManager" and row[0] == 1000}
    if len(servers) != 1:
        raise ValueError("Expected one resident ActivityManager server")
    server = servers.pop()
    groups = list(compressed(mem))
    tags = merge([live, *groups, observed[0] if observed else []])
    print("Complete compressed chunks", len(groups), "resident server", server)
    print("Retained DropBox lookup errors", sum(
        uid == 1000 and pid == server and level >= 5 and b"dropbox" in msg.lower()
        for uid, pid, _, level, msg in tags[b"SystemServiceRegistry"]))
    print("Retained later DropBox submissions", sum(
        uid == 1000 and pid == server and msg.startswith(b"add tag=")
        for uid, pid, _, _, msg in tags[b"DropBoxManagerService"]))
    start, end = confirm(server, tags)
    print("PASS CPU monitor startup and boot completion", start, end)
    if observed:
        _, initial, events, focus = observed
        if initial != server:
            raise ValueError("Missing or changed early server")
        events.update(logd["process_events"](mem, server, b"com.android.systemui"))
        print("PASS SystemUI PID, start, bind, completion sequence and ms", *identity(server, events, tags))
        if focus is None or not 0 < focus < 30:
            raise ValueError("Missing early Launcher focus")
        ui = runpy.run_path(str(HERE / "check-h4-systemui.py"))
        if not ui["launcher_focused"](mem, server, 0, stopped=True):
            raise ValueError("No final focus")
        print("PASS Launcher focus before 30 seconds and at exit")
    print("LIMIT Retained messages only. Missing chunks cannot exclude other failures.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ram", type=Path)
    parser.add_argument("--observe-ns", type=int)
    args = parser.parse_args()
    path = args.ram.absolute()
    stopped = runpy.run_path(str(HERE / "verify-h4-cold-tour.py"))["stopped"]
    if args.observe_ns is None:
        stopped(path)
    else:
        origin = args.observe_ns / 1e9
        if not (path == Path.cwd() / "ram" and path.resolve(strict=True) == path
                and path.parent.parent == Path("/dev/shm")
                and re.fullmatch(r"j72t-staged-[a-zA-Z0-9]{8}", path.parent.name)
                and not path.parent.stat().st_mode & 0o077 and (path.parent / "h4-selftest").is_file()
                and 0 <= time.monotonic() - origin < 5):
            raise ValueError("Expected a freshly launched private H4 VM")
    with nav["guest_memory"](path.parent) as memory:
        evidence = None
        if args.observe_ns is not None:
            ui = runpy.run_path(str(HERE / "check-h4-systemui.py"))
            evidence = capture(memory, origin, time.monotonic, time.sleep, ui)
            while (path.parent / "state.sock").exists() and time.monotonic() - origin < 100:
                time.sleep(.25)
        stopped(path)
        verify(memory, evidence)
