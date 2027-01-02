"""Check the ExtServices boot receiver in a retained H4 VM log."""
import argparse
import mmap
from pathlib import Path
import re
import runpy
import struct

ui = runpy.run_path(str(Path(__file__).with_name("check-h4-systemui.py")))
NAME = b"android.ext.services"
CONTROLLER = b"com.android.healthconnect.controller"
RECEIVER = b"{" + CONTROLLER + b"/" + CONTROLLER + b".safetycenter.SafetySourceBroadcastReceiver}"
STEPS = (
    (4, b"AdServices files cleanup receiver received BOOT_COMPLETED broadcast for user 0"),
    (3, b"AdServices files cleanup receiver data deletion success: true"),
    (3, b"Scheduled AdServicesAppsearchDeleteJobService with job id: 27"),
    (3, b"Disabled AdServices files cleanup receiver"),
)


def check(server, events, manager, receiver):
    history = sorted(set(events))
    if len(history) != 2:
        raise ValueError("Expected one ExtServices process start and bind")
    start, pid, uid, reason, component = history[0]
    bound = history[1][0]
    if (start >= bound or (reason, component) != (b"on-hold", b"")
            or history[1][1:] != (pid, None, None, None) or not 10000 <= uid < 100000):
        raise ValueError("Unexpected ExtServices process history")
    starts = []
    for user, writer, seq, _, msg in set(manager):
        if (user, writer) != (1000, server) or NAME not in msg:
            continue
        match = re.match(rb"Start proc (\d+):android\.ext\.services/u0a(\d+) ", msg)
        if match:
            starts.append((seq, int(match[1]), int(match[2]) + 10000))
        if any(x in msg for x in (b"Killing ", b"has died", b"crashed service",
                                  b"Got obituary", b"ANR in", b"Force stopping")):
            raise ValueError(f"ExtServices restart or fault at sequence {seq}")
    if (len(starts) != 1 or starts[0][1:] != (pid, uid) or not start < starts[0][0] < bound):
        raise ValueError("Conflicting or missing ActivityManager start")
    steps = []
    last = bound
    for user, writer, seq, level, msg in sorted(set(receiver), key=lambda e: e[2]):
        if b"data deletion success: false" in msg:
            raise ValueError("Boot cleanup failed")
        if (level, msg) in STEPS:
            if (user, writer) != (uid, pid) or seq <= last:
                raise ValueError("Wrong ExtServices sender or sequence")
            steps.append((level, msg))
            last = seq
    if tuple(steps) != STEPS:
        raise ValueError("Missing, duplicate or out-of-order cleanup step")
    return pid, start, bound, last


def cleanup_broadcast(mem, start, fields):
    """Join a split BOOT_COMPLETED payload to a unique adjacent deletion result."""
    uid, pid, tid, seq, sec, ns, length = fields
    first = b"\x04extservices\0" + STEPS[0][1] + b"\0"
    following = b"\x03extservices\0" + STEPS[1][1] + b"\0"
    edge = (start//16384+1)*16384
    head = mem[start:edge]
    if (not 10000 <= uid < 100000 or tid != pid or length != len(first)
            or not len(first)-32 <= len(head) < len(first) or head != first[:len(head)]):
        return None
    h = ui["decoder"]["HEADER"]
    tail = length-len(head)
    candidates = []
    for pos in ui["decoder"]["literal_offsets"](mem, following, tail+h.size):
        page = pos-tail-h.size
        if page % 16384 or page == edge-16384:
            continue
        entry = h.unpack_from(mem, page+tail)
        payload = head + mem[page:page+tail]
        if (entry[:4] == (uid, pid, tid, seq+1) and entry[5] < 10**9
                and 0 <= (entry[4]-sec)*10**9+entry[5]-ns <= 100_000_000
                and entry[-1] == len(following) and payload == first
                and mem[start:edge] == head and mem[page:pos+len(following)] ==
                payload[-tail:]+h.pack(*entry)+following):
            candidates.append(payload)
    return candidates[0] if len(candidates) == 1 else None


def cleanup_entries(mem):
    """Read an intact receiver payload even when its log header crosses a 16K page."""
    decoder = ui["decoder"]
    header = decoder["HEADER"]
    rows = list(decoder["text_entries"](mem, b"extservices", continuation=cleanup_broadcast))
    # Use only the page containing the matching BOOT_COMPLETED log. Walk
    # actual serialized entries up to the cut, then require the next record
    # after a split result to corroborate its sequence and time.
    first = b"\x04extservices\0" + STEPS[0][1] + b"\0"
    start_rows = {r for r in rows if r[3:] == STEPS[0]}
    if len(start_rows) != 1:
        return rows
    uid, pid, seq, _, _ = start_rows.pop()
    pages = []
    for pos in decoder["literal_offsets"](mem, first, header.size):
        begin = pos - header.size
        fields = header.unpack_from(mem, begin)
        if (fields[:4] != (uid, pid, pid, seq) or fields[-1] != len(first)
                or begin // 16384 != pos // 16384):
            continue
        boundary = (begin // 16384 + 1) * 16384
        if boundary > len(mem):
            continue
        prev, stamp, p = seq-1, 0, begin
        while p + header.size <= boundary:
            _, writer, tid, n, sec, ns, length = header.unpack_from(mem, p)
            now = sec * 10**9 + ns
            end = p + header.size + length
            if (not 0 < writer < 4194304 or not 0 < tid < 4194304 or
                    not prev < n < 1 << 48 or ns >= 10**9 or now < stamp or
                    not 1 <= length <= 4068 or end > boundary or mem[end-1] != 0):
                break
            p, prev, stamp = end, n, now
        if 16 <= boundary-p < header.size:
            pages.append((p, boundary, prev, stamp))
    if len(pages) != 1:
        return rows
    p, boundary, prev, stamp = pages[0]
    head = mem[p:boundary]
    hits = []
    key = b"\x03extservices\0"
    deleted = key + STEPS[1][1] + b"\0"
    failed = deleted.replace(b"true\0", b"false\0")
    scheduled = key + STEPS[2][1] + b"\0"
    for pos in decoder["literal_offsets"](mem, key, 0):
        tail = pos % 16384
        if tail + len(head) != header.size or pos-tail == boundary-16384:
            continue
        user, writer, thread, n, sec, ns, length = header.unpack(head + mem[pos-tail:pos])
        now = sec * 10**9 + ns
        if ((user, writer, thread) != (uid, pid, pid) or not prev < n < 1 << 48 or
                ns >= 10**9 or not 0 <= now-stamp <= 200000000 or
                length not in (len(deleted), len(failed), len(scheduled))
                or pos+length+header.size > len(mem)):
            continue
        payload = mem[pos:pos+length]
        _, w, t, following, s, nanos, size = header.unpack_from(mem, pos+length)
        end = pos+length+header.size+size
        if (payload not in (deleted, failed, scheduled) or
                not 0 < w < 4194304 or not 0 < t < 4194304 or
                nanos >= 10**9 or not 0 <= s*10**9+nanos-now <= 200000000 or
                not 0 < size <= 4068 or end > len(mem) or mem[end-1] != 0):
            continue
        if payload == scheduled:
            # The system and main log buffers share sequence numbers. Require
            # the original process's independently decoded disable record and
            # account for any intervening PackageManager entries in system.
            if (not n < following <= n+3 or (w, t) != (pid, pid)
                    or mem[pos+length+header.size:end] != key + STEPS[3][1] + b"\0"
                    or (uid, pid, following, *STEPS[3]) not in rows):
                continue
            if following > n+1:
                gap = set(range(n+1, following))
                other = {r for r in decoder["text_entries"](mem, b"PackageManager")
                         if r[0] == 1000 and r[2] in gap}
                if (len(other) != len(gap) or {r[2] for r in other} != gap
                        or len({r[1] for r in other}) != 1):
                    continue
        elif following != n+1:
            continue
        hits.append((uid, pid, n, payload[0], payload[len(key):-1]))
    if len(hits) > 1:
        raise ValueError("Ambiguous ExtServices page continuation")
    return rows + hits


def split_manager_start(mem, server):
    """Recover a split length or split sequence number with both bracketing log records."""
    h = ui["decoder"]["HEADER"]
    tag = b"\x04ActivityManager\0"
    warn = rb"\x05ActivityManager\0Slow operation: [0-9]{1,6}ms so far, now at startProcess: "
    before = re.compile(warn + rb"building log message\0")
    after = re.compile(warn + rb"starting to update pids map\0")
    body = re.compile(rb"Start proc [1-9][0-9]{0,6}:android\.ext\.services/u0a[0-9]{1,5} for on-hold\0")
    # The second observed split leaves the high two sequence bytes, both
    # time fields and the length on the payload page. Match by the exact
    # boundary and require a unique pair before reconstructing the header.
    lengths = (2, 12)
    tails = [(page, n) for page in range(0, len(mem), 16384) for n in lengths
             if mem[page+n:page+n+len(tag)] == tag
             and body.match(mem[page+n+len(tag):page+170])]
    if len(tails) != 1:
        return
    page, n = tails[0]
    heads = []
    for edge in range(16384, len(mem)+1, 16384):
        end = edge-h.size+n
        i = mem.rfind(b"\x05ActivityManager\0", end-180, end)
        if i >= edge-16384+h.size and before.fullmatch(mem[i:end]):
            heads.append((i-h.size, end, edge))
    if len(heads) != 1:
        return
    start, end, edge = heads[0]
    if page == edge-16384 or edge > len(mem) or page+384 > len(mem):
        return
    left, right = mem[start:edge], mem[page:page+384]
    first = h.unpack_from(left)
    entry = h.unpack(left[end-start:]+right[:n])
    if n+entry[-1]+h.size > len(right):
        return
    data = right[n:n+entry[-1]]
    if (first[-1] != end-start-h.size or not before.fullmatch(left[h.size:end-start])
            or not data.startswith(tag) or not body.fullmatch(data[len(tag):])):
        return
    nxt = n+len(data)
    last = h.unpack_from(right, nxt)
    offset = nxt+h.size
    if (offset+last[-1] > len(right) or not after.fullmatch(right[offset:offset+last[-1]])
            or first[:3] != entry[:3] or last[:3] != entry[:3] or entry[:2] != (1000, server)
            or not 0 < entry[2] < 4194304 or not 1 < entry[3] < 1 << 48
            or first[3]+1 != entry[3] or last[3] != entry[3]+1):
        return
    chain = (first, entry, last)
    times = [r[4]*10**9+r[5] for r in chain]
    if (any(r[5] >= 10**9 for r in chain) or times != sorted(times)
            or times[-1]-times[0] > 200000000 or left != mem[start:edge]
            or right[:offset+last[-1]] != mem[page:page+offset+last[-1]]):
        return
    yield 1000, server, entry[3], 4, data[len(tag):-1]


def retained_manager(entries, server):
    """Keep only complete records from the observed ActivityManager."""
    return {row for row in entries if row[:2] == (1000, server) and NAME in row[-1]}


def verify(mem, *, live_server=None, live_manager=()):
    server = ui["service_record"](mem)[0]
    decoder = ui["decoder"]
    if live_server is not None and live_server != server:
        raise ValueError("ExtServices system server changed")
    manager = retained_manager(decoder["text_entries"](mem, b"ActivityManager"), server)
    if not any(r[-1].startswith(b"Start proc ") and b":android.ext.services/" in r[-1] for r in manager):
        manager.update(split_manager_start(mem, server))
    if live_manager:
        if live_server is None or set(live_manager) != retained_manager(live_manager, server):
            raise ValueError("Unverified live ExtServices messages")
        manager.update(live_manager)
    return check(server, decoder["service_history"](mem, server, NAME, b"on-hold", b""),
                 manager, cleanup_entries(mem))


def cached_events(mem, server):
    """Decode complete user-space am_freeze events from the system server."""
    decoder = ui["decoder"]
    header = decoder["HEADER"]
    for pos in decoder["literal_offsets"](mem, CONTROLLER, header.size + 16):
        start = pos - 16
        fields = header.unpack_from(mem, start - header.size)
        uid, writer, tid, seq, _, ns, size = fields
        if ((uid, writer) != (1000, server) or not 0 < tid < 4194304 or ns >= 10**9
                or not 0 < seq < 1 << 48 or size != 16 + len(CONTROLLER)):
            continue
        body = mem[start:start + size]
        pid = struct.unpack_from("<i", body, 7)[0]
        if (0 < pid < 4194304 and body == struct.pack(
                "<IBBBiBI", 30068, 3, 2, 0, pid, 2, len(CONTROLLER)) + CONTROLLER
                and header.unpack_from(mem, start - header.size) == fields):
            yield seq, pid


def check_controller(server, events, manager, cached):
    """Require a later freeze of the very same process that started the receiver."""
    history = sorted(set(events))
    if len(history) != 2:
        raise ValueError("Expected a single controller start and bind")
    start, pid, uid, reason, component = history[0]
    bound = history[1][0]
    if ((reason, component) != (b"broadcast", RECEIVER) or start >= bound
            or history[1][1:] != (pid, None, None, None) or not 10000 <= uid < 100000):
        raise ValueError("Incorrect controller receiver or process")
    token = str(pid).encode()
    expected = (b"Start proc " + token + b":" + CONTROLLER + b"/u0a" + str(uid-10000).encode()
                + b" for broadcast " + RECEIVER)
    starts, attempts = set(), set()
    for user, writer, seq, _, msg in manager:
        if (user, writer) != (1000, server):
            continue
        if msg.startswith(b"Start proc ") and b":" + CONTROLLER + b"/" in msg:
            starts.add((seq, msg))
        if msg == b"freezing " + token + b" " + CONTROLLER:
            attempts.add(seq)
        if (msg.startswith(b"Unable to freeze binder for " + token + b":")
                or (CONTROLLER in msg and any(x in msg for x in (
                    b"Killing ", b"has died", b"Got obituary", b"ANR in", b"Force stopping")))):
            raise ValueError(f"Controller freeze failure or termination at sequence {seq}")
    if len(starts) != 1 or not any(start < seq < bound and msg == expected for seq, msg in starts):
        raise ValueError("Controller launch not corroborated by ActivityManager")
    freezes = sorted({seq for seq, target in cached if target == pid and seq > bound
                      and any(bound < attempt < seq for attempt in attempts)})
    if not freezes:
        raise ValueError("Missing successful controller freeze after bind")
    return pid, start, bound, freezes[0]


def verify_controller(mem):
    server = ui["service_record"](mem)[0]
    decoder = ui["decoder"]
    return check_controller(server, decoder["process_events"](mem, server, CONTROLLER),
                            decoder["text_entries"](mem, b"ActivityManager"), cached_events(mem, server))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--health-connect", action="store_true",
                        help="Also require the Health Connect receiver's successful cached freeze")
    parser.add_argument("ram", type=Path)
    args = parser.parse_args()
    with args.ram.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        pid, start, bound, disabled = verify(m)
        if args.health_connect:
            controller, launch, bind, freeze = verify_controller(m)
            print(f"PASS Health Connect pid={controller} start={launch} bound={bind} cached freeze={freeze}")
    print(f"PASS ExtServices pid={pid} start={start} bound={bound} cleanup and disable={disabled}")
    print("No restart found in retained events. Later liveness and notification delivery untested.")
