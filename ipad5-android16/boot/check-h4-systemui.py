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


def split_focus(mem, pos, fields):
    # SerializedLogEntry spans virtual pages. Physical pages in the guest
    # RAM file need not be adjacent. Only recover a unique Quickstep event
    # with the entire action on page one and an adjacent log entry on two.
    page = 16384
    _, _, _, seq, sec, ns, length = fields
    cut = page - pos % page
    if not 26 <= cut < length or length > 512:
        return None
    head = mem[pos:pos + cut]
    if head[11:25] == b"Focus request ":
        # Some event buffers omit intervening non-event log sequences.
        # Accept only an intact Quickstep channel, the exact remaining
        # request reason and one adjacent launcher draw record.
        end = 11 + struct.unpack_from("<I", head, 7)[0]
        reason = b"reason=UpdateInputWindows"
        expected = head[:end] + struct.pack("<BI", 2, len(reason)) + reason
        if (not end <= cut < length or len(expected) != length or expected[:cut] != head
                or not LAUNCHER.fullmatch(head[25:end])):
            return None
        suffix = expected[cut:]
        draw = (struct.pack("<IBBBI", 60004, 3, 2, 2, 22) + b"VRI[QuickstepLauncher]"
                + struct.pack("<BI", 2, 39) + b"applyTransactionOnDraw applyImmediately")
        matches = []
        for base in range(0, len(mem) - len(suffix) - HEADER.size - len(draw) + 1, page):
            offset = base + len(suffix)
            if mem[base:offset] != suffix:
                continue
            fragment = mem[base:offset+HEADER.size+len(draw)]
            uid, pid, tid, following, s, n, size = HEADER.unpack_from(fragment, len(suffix))
            if (10000 <= uid < 20000 and 0 < pid == tid < 4194304
                    and seq < following <= seq + 4 and n < 10**9
                    and 0 <= (s - sec) * 10**9 + n - ns <= 10**9
                    and size == len(draw) and fragment.startswith(suffix) and fragment.endswith(draw)):
                matches.append((base, fragment))
        if len(matches) != 1:
            return None
        base, fragment = matches[0]
        if (mem[pos:pos+cut] == head and HEADER.unpack_from(mem, pos-HEADER.size) == fields
                and mem[base:base+len(fragment)] == fragment):
            return head + fragment[:len(suffix)]
        return None
    if head[11:26] != b"Focus entering ":
        return None
    end = 11 + struct.unpack_from("<I", head, 7)[0]
    if not cut < end or end + 12 > length:
        return None
    tail = length - cut
    candidates = []
    for base in range(0, len(mem) - tail - HEADER.size + 1, page):
        # The sequence number follows uid, pid and tid.
        if struct.unpack_from("<Q", mem, base + tail + 12)[0] != seq + 1:
            continue
        next_header = HEADER.unpack_from(mem, base + tail)
        _, pid, tid, _, s, n, size = next_header
        if not (0 < pid < 4194304 and 0 < tid < 4194304 and n < 10**9
                and 0 <= (s - sec) * 10**9 + n - ns <= 10**9 and 1 <= size <= 4068
                and base + tail + HEADER.size + size <= len(mem)):
            continue
        record = head + mem[base:base + tail]
        if (LAUNCHER.fullmatch(record[26:end]) and record[end] == 2
                and struct.unpack_from("<I", record, end + 1)[0] == length - end - 5
                and record[end + 5:].startswith(b"reason=")
                and HEADER.unpack_from(mem, base + tail) == next_header
                and record[cut:] == mem[base:base + tail]):
            candidates.append(record)
    if (len(candidates) == 1 and mem[pos:pos + cut] == head
            and HEADER.unpack_from(mem, pos - HEADER.size) == fields):
        return candidates[0]


def focus_events(mem, server, after):
    for pos in decoder["literal_offsets"](mem, FOCUS_PREFIX, HEADER.size, pattern=FOCUS):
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
        # The low reason-length byte can be on page one with unrelated
        # zero padding on page two. Length checks alone can accept it.
        crossed = pos % 16384 + length > 16384
        if (end + 5 > length or data[end] != 2
                or end + 5 + struct.unpack_from("<I", data, end + 1)[0] != length
                or (crossed and not data[end+5:].startswith(b"reason="))):
            data = split_focus(mem, pos, fields)
            if data is None:
                continue
        msg = data[11:end]
        for prefix in (b"Focus entering ", b"Focus leaving ", b"Focus request "):
            if msg.startswith(prefix):
                yield seq, prefix, msg[len(prefix):]
                break


def split_focus_prefix(mem, server, after):
    """Recover a grant whose event tag crosses pages in a stopped guest.

    A resident request alone is insufficient. Match the complete Quickstep
    grant, its original server header and the next Taskbar draw, including
    its independently stored sequence and timestamp. Reject duplicate halves.
    """
    page = 16384
    action = b"Focus entering "
    reason = b"reason=Window became focusable. Previous reason: NOT_VISIBLE"
    draw = struct.pack("<IBBBI", 60004, 3, 2, 2, 12) + b"VRI[Taskbar]"
    matches = {}
    for pos in decoder["literal_offsets"](mem, action, 0):
        base = pos - pos % page
        cut = 11 - (pos-base)
        if not 4 <= cut < len(FOCUS_PREFIX):
            continue
        fragment = mem[base:base+512]
        if len(fragment) < 256 or not fragment.startswith(FOCUS_PREFIX[cut:]):
            continue
        length = struct.unpack_from("<I", fragment, 7-cut)[0]
        if not len(action) < length < 128:
            continue
        end = 11-cut+length
        channel = fragment[pos-base+len(action):end]
        suffix = struct.pack("<BI", 2, len(reason))+reason
        if not LAUNCHER.fullmatch(channel) or fragment[end:end+len(suffix)] != suffix:
            continue
        offset = end+len(suffix)
        uid, app, thread, order, sec, ns, size = HEADER.unpack_from(fragment,offset)
        begin = offset+HEADER.size
        body = fragment[begin:begin+size]
        if (not 10000 <= uid < 20000 or not 0 < app == thread < 4194304
                or not after < order-1 < 1 << 48 or not sec or ns >= 10**9
                or not len(draw)+5 < size <= 96 or not body.startswith(draw)
                or struct.unpack_from("<BI", body, len(draw)) != (2,size-len(draw)-5)
                or not re.fullmatch(rb"reportDrawFinished seqId=[0-9]+", body[len(draw)+5:])):
            continue
        for edge in range(page, len(mem)+1, page):
            if edge-page == base or mem[edge-cut:edge] != FOCUS_PREFIX[:cut]:
                continue
            start = edge-cut-HEADER.size
            fields = HEADER.unpack_from(mem,start)
            owner, pid, tid, seq, s, n, width = fields
            if ((owner,pid,seq,width) == (1000,server,order-1,offset+cut)
                    and 0 < tid < 4194304 and s and n < 10**9
                    and 0 <= (sec-s)*10**9+ns-n <= 50_000_000
                    and mem[start:edge] == HEADER.pack(*fields)+FOCUS_PREFIX[:cut]
                    and mem[base:base+begin+size] == fragment[:begin+size]):
                matches.setdefault(seq,[]).append(channel)
    for seq,channels in matches.items():
        if len(channels) == 1:
            yield seq, action, channels[0]


def split_focus_header(mem, server, after):
    """Join a stopped guest's split grant between two DeskClock stop events.

    The previous page must contain the entire system server identity and
    sequence. The next page must contain the entire grant. Link the pages
    using the same activity token on both sides and ordered guest times.
    """
    page = 16384
    action = b"Focus entering "
    reason = b"reason=Window became focusable. Previous reason: NOT_VISIBLE"
    suffix = struct.pack("<BI", 2, len(reason)) + reason
    before = struct.pack("<IBBBiB", 30048, 3, 3, 0, 0, 0)
    activity = b"com.android.deskclock/.DeskClock"
    before_tail = struct.pack("<BI", 2, len(activity)) + activity
    following = struct.pack("<IBBB", 30049, 3, 4, 0)
    name = b"com.android.deskclock.DeskClock"
    stop = b"STOP_ACTIVITY_ITEM"
    after_body = (struct.pack("<BI", 2, len(name)) + name
                  + struct.pack("<BI", 2, len(stop)) + stop)
    first_size = len(before)+4+len(before_tail)
    second_size = len(following)+4+len(after_body)+9
    matches = {}
    for pos in decoder["literal_offsets"](mem, FOCUS_PREFIX, 0, pattern=FOCUS):
        base = pos - pos % page
        remaining = pos - base
        cut = HEADER.size - remaining
        if not 20 <= cut <= 28:
            continue
        data = mem[base:base+512]
        if len(data) < remaining+11 or data[remaining:remaining+7] != FOCUS_PREFIX:
            continue
        length = struct.unpack_from("<I", data, remaining+7)[0]
        end = remaining+11+length
        msg = data[remaining+11:end]
        channel = msg[len(action):]
        if (not msg.startswith(action) or not LAUNCHER.fullmatch(channel)
                or data[end:end+len(suffix)] != suffix):
            continue
        offset = end+len(suffix)
        if len(data) < offset+HEADER.size+second_size:
            continue
        owner, app, thread, last, sec, ns, width = HEADER.unpack_from(data, offset)
        body = data[offset+HEADER.size:offset+HEADER.size+second_size]
        token = body[len(following):len(following)+4]
        if (not 10000 <= owner < 20000 or not 0 < app == thread < 4194304
                or not after < last < 1 << 48 or not sec or ns >= 10**9
                or width != second_size or token == bytes(4)
                or not body.startswith(following+token+after_body+b"\x01")
                or struct.unpack_from("<q", body, -8)[0] < 0):
            continue
        anchor = before + token + before_tail
        candidates = []
        for edge in range(page, len(mem)+1, page):
            start = edge - cut
            if edge-page == base or mem[start-first_size:start] != anchor:
                continue
            left = mem[start-first_size-HEADER.size:edge]
            uid, pid, tid, first, s, n, size = HEADER.unpack_from(left)
            fields = HEADER.unpack(left[-cut:]+data[:remaining])
            u, p, t, seq, mid, nanos, count = fields
            if ((uid, pid, size) != (1000, server, first_size) or (u, p, count) != (1000, server, offset-remaining)
                    or not 0 < tid < 4194304 or not 0 < t < 4194304 or not s or not mid
                    or n >= 10**9 or nanos >= 10**9 or not after < first < seq < last
                    or last-first > 32 or not (s, n) <= (mid, nanos) <= (sec, ns)
                    or (sec-s)*10**9 + ns-n > 100_000_000
                    or left[HEADER.size:-cut] != anchor):
                continue
            candidates.append(seq)
        if len(candidates) == 1:
            matches.setdefault(candidates[0], []).append(channel)
    for seq, channels in matches.items():
        if len(channels) == 1:
            yield seq, action, channels[0]


def launcher_focused(mem, server, after, *, stopped=False):
    # Collapse duplicate log buffers, reject ambiguous sequence numbers.
    events = {}
    def records():
        yield from focus_events(mem, server, after)
        if stopped:
            yield from split_focus_prefix(mem, server, after)
            yield from split_focus_header(mem, server, after)
    for seq, action, channel in records():
        if events.setdefault(seq, (action, channel)) != (action, channel):
            return False
    if not events:
        return False
    last = max(events)
    action, channel = events[last]
    return (action == b"Focus entering " and LAUNCHER.fullmatch(channel) is not None
            and any(seq < last and event == (b"Focus request ", channel)
                    for seq, event in events.items()))


CAMERA_START = re.compile(rb"\x04ActivityManager\0Start proc ([1-9][0-9]{0,6}):com\.android\.camera2/")
CAMERA_PACKAGE = b"com.android.camera2"


def camera_continuation(mem, start, fields):
    # ProcessList writes binary AM_PROC_START before the ActivityManager text.
    # Only use it to identify an actual, unique second page of a torn UID.
    page = 16384
    uid, server, tid, seq, sec, ns, length = fields
    cut = page - start % page
    if uid != 1000 or not 48 <= cut < length <= 256:
        return None
    head = mem[start:start + cut]
    match = CAMERA_START.match(head)
    if not match or not re.fullmatch(rb"(?:u(?:0(?:a[0-9]{0,5})?)?)?", head[match.end():]):
        return None
    # A complete physical continuation needs no repair. The existing
    # Camera2 guard still verifies its owner against the app event.
    if re.match(rb"u0a[0-9]{1,4} for ", mem[start+match.end():start+length]):
        return None
    camera = int(match[1])
    if camera >= 4194304 or camera == server:
        raise ValueError("Unexpected Camera2 PID at page boundary")

    # Android event list, six fields. Pin user 0, PID, type tags and package.
    prefix = struct.pack("<IBBBiBiB", 30014, 3, 6, 0, 0, 0, camera, 0)
    def string(value):
        return struct.pack("<BI", 2, len(value)) + value
    candidates = set()
    for hit in re.finditer(re.escape(prefix), mem):
        pos = hit.start()
        if pos < HEADER.size:
            continue
        h = HEADER.unpack_from(mem, pos - HEADER.size)
        u, p, t, n, s, sub, size = h
        if ((u, p, t) != (uid, server, tid) or not 0 < n < seq or seq-n > 64
                or sub >= 10**9 or not 0 <= (sec-s)*10**9 + ns-sub <= 500000000
                or not 26 <= size <= 256 or pos + size > len(mem)
                or (pos-HEADER.size)//page != (pos+size-1)//page):
            continue
        body = mem[pos:pos+size]
        owner = struct.unpack_from("<i", body, len(prefix))[0]
        if not 10000 <= owner <= 19999:
            continue
        base = prefix + struct.pack("<i", owner) + string(CAMERA_PACKAGE)
        for kind in (b"top-activity", b"activity", b"next-top-activity", b"next-activity"):
            for cls in (b"CameraLauncher", b"CameraActivity"):
                component = b"{com.android.camera2/com.android.camera." + cls + b"}"
                if body != base + string(kind) + string(component):
                    continue
                text = (head[:match.end()] + f"u0a{owner-10000} for ".encode()
                        + kind + b" " + component + b"\0")
                if (mem[pos:pos+size] == body and HEADER.unpack_from(mem, pos-HEADER.size) == h):
                    candidates.add((n, text))
    if len(candidates) != 1:
        raise ValueError("Missing or conflicting Camera2 process event at page boundary")
    _, text = candidates.pop()
    if len(text) != length or not text.startswith(head):
        raise ValueError("Camera2 start conflicts with process event")
    tail = text[cut:]
    matches = [off for off in range(0, len(mem)-len(tail)+1, page)
               if off != start//page*page and mem[off:off+len(tail)] == tail]
    if (len(matches) != 1 or mem[start:start+cut] != head
            or mem[matches[0]:matches[0]+len(tail)] != tail
            or HEADER.unpack_from(mem, start-HEADER.size) != fields):
        raise ValueError("Missing or ambiguous Camera2 log continuation")
    return text


def camera_sample(mem, server, after):
    # Keep only complete, attributable records from this guest. A camera
    # returning to the drawer alone does not prove the guard executed.
    starts = set()
    for uid, pid, seq, _, msg in entries(mem, b"ActivityManager", continuation=camera_continuation):
        if uid != 1000 or pid != server or seq <= after:
            continue
        match = re.match(rb"Start proc ([1-9][0-9]{0,6}):com\.android\.camera2/", msg)
        if match:
            owner = re.match(rb"u0a([0-9]{1,5})(?: |$)", msg[match.end():])
            if not owner or int(match[1]) >= 4194304:
                raise ValueError("Unexpected Camera2 process identity")
            starts.add((10000 + int(owner[1]), int(match[1]), seq))
        if b"com.android.camera2" in msg and (b"has died" in msg or b"ANR in" in msg):
            raise ValueError("Camera2 died or stopped responding")
    handled = {(uid, pid, seq) for uid, pid, seq, level, msg in entries(mem, b"J72Camera")
               if uid >= 10000 and level == 4 and msg == b"no camera devices"}
    return frozenset(starts), frozenset(handled)


def camera_guard(mem, server, after, early=None):
    current = camera_sample(mem, server, after)
    starts, handled = current
    if early is not None:
        starts = starts | early[0]
        handled = handled | early[1]
    counts = f"starts={len(starts)} events={len(handled)}"
    if len(starts) != 1 or len(handled) != 1:
        raise ValueError("Missing unique Camera2 start and zero-device event " + counts)
    # Never splice two incomplete observations together. Require both
    # records in a single scan and reject contradictions in either scan.
    if not all(current) and (early is None or not all(early)):
        raise ValueError("No complete Camera2 sample")
    (owner, camera, start), = starts
    (uid, pid, end), = handled
    if owner != uid or camera != pid or pid == server or end <= start:
        raise ValueError("Wrong Camera2 process or log sequence")
    return dict(uid=uid, pid=pid, start=start, handled=end,
                final_starts=len(current[0]), final_events=len(current[1]))


def split_service(mem, server, ui, start, expected_uid=None):
    """Recover one split StartServices total between two intact logd headers."""
    page = 16384
    tag = b"\x02SystemUIBootTiming\0"
    key = tag + b"StartServices "
    total = re.compile(re.escape(key) + rb"took to complete: ([0-9]{1,5})ms\0")
    previous = re.compile(re.escape(key) + rb"[A-Za-z0-9_.$]+ took to complete: [0-9]+ms\0")
    matches = set()
    for edge in range(page, len(mem), page):
        # Find a complete preceding service entry in the same virtual page.
        # A short tag prefix on its own cannot identify a split record.
        pos = mem.rfind(key, edge - 512, edge - 60)
        if pos < 0:
            continue
        base = pos - HEADER.size
        owner, pid, tid, seq, sec, ns, length = HEADER.unpack_from(mem, base)
        now = pos + length
        cut = edge - now - HEADER.size
        if (pid != ui or tid != ui or owner < 10000 or not start < seq < 1 << 48
                or (expected_uid is not None and owner != expected_uid)
                or ns >= 10**9 or not 9 <= cut < 60 or not previous.fullmatch(mem[pos:now])):
            continue
        uid, p, t, n, s, sub, size = HEADER.unpack_from(mem, now)
        remaining = size - cut
        if ((uid, p, t) != (owner, ui, ui) or not seq < n <= seq + 64 or sub >= 10**9
                or not 0 <= (s-sec)*10**9 + sub-ns <= 10**9
                or not 56 <= size <= 60 or remaining <= 0):
            continue
        first = mem[base:edge]
        head = mem[now+HEADER.size:edge]
        if not head.startswith(tag[:min(len(tag), cut)]):
            continue
        tails = []
        for offset in range(0, len(mem)-remaining-HEADER.size, page):
            end = offset + remaining
            if mem[end-1] or struct.unpack_from("<I", mem, end)[0] != 1000:
                continue
            u, pid2, tid2, num, when, nanos, count = HEADER.unpack_from(mem, end)
            if (u != 1000 or pid2 != server or not 0 < tid2 < 4194304 or not n < num <= n + 64
                    or nanos >= 10**9 or not 0 <= (when-s)*10**9 + nanos-sub <= 10**9
                    or not 4 <= count <= 4068 or end + HEADER.size + count > len(mem)):
                continue
            second = mem[offset:end+HEADER.size+min(64, count)]
            body = second[remaining+HEADER.size:]
            match = total.fullmatch(head + second[:remaining])
            if match and re.match(rb"[\x02-\x07][ -~]+\0", body):
                tails.append((offset, second, int(match[1])))
        if len(tails) > 1:
            raise ValueError("Ambiguous split SystemUI timing")
        if tails:
            offset, second, ms = tails[0]
            if mem[base:edge] != first or mem[offset:offset+len(second)] != second:
                raise ValueError("Changed split SystemUI timing")
            matches.add((n, ms))
    return matches


def service_record(mem, *, stable=False):
    starts = set()
    first = {}
    for uid, pid, seq, _, msg in entries(mem, b"ActivityManager"):
        if uid != 1000:
            continue
        first[pid] = min(first.get(pid, seq), seq)
        match = re.match(rb"Start proc ([1-9][0-9]{0,6}):com\.android\.systemui/", msg)
        if match:
            starts.add((pid, seq, int(match[1])))
        if b"com.android.systemui" in msg and (b"has died" in msg or b"ANR in" in msg):
            raise ValueError("SystemUI crash or unresponsive process")
    # Long navigation can rotate the ActivityManager text ring after the
    # first observation. The event ring has independent start and bind
    # records. Use the same event sequence at both ends of a long test.
    owner = None
    if (stable or not starts) and len(first) == 1:
        server = next(iter(first))
        events = sorted(set(decoder["process_events"](mem, server, b"com.android.systemui")))
        if (len(events) != 2 or events[0][0] >= events[1][0]
                or events[0][1] != events[1][1] or events[1][2:] != (None, None, None)
                or events[0][3] != b"service" or not events[0][4].startswith(b"{com.android.systemui/")):
            raise ValueError("Missing or conflicting SystemUI start and bind events")
        start, ui, owner = events[0][:3]
        bound = events[1][0]
        if starts:
            if len(starts) != 1 or not all(
                    proc == ui and start < seq < bound for _, seq, proc in starts):
                raise ValueError("Conflicting SystemUI text and event history")
        elif first[server] <= bound:
            raise ValueError("Missing SystemUI start inside retained ActivityManager history")
    elif stable or len(starts) != 1:
        raise ValueError("Expected one retained SystemUI process start")
    else:
        server, start, ui = starts.pop()
    if server == ui or ui >= 4194304:
        raise ValueError("Invalid SystemUI process")
    finishes = set()
    for uid, pid, seq, _, msg in entries(mem, b"SystemUIBootTiming"):
        if pid != ui or seq <= start:
            continue
        match = re.fullmatch(rb"StartServices took to complete: ([0-9]+)ms", msg)
        if match:
            if owner is not None and (uid != owner or seq <= bound):
                raise ValueError("SystemUI timing disagrees with event history")
            finishes.add((seq, int(match[1])))
    if not finishes:
        finishes = split_service(mem, server, ui, start if owner is None else bound, owner)
    if len(finishes) != 1:
        raise ValueError("Expected one retained SystemUI StartServices result")
    return (server, start, ui, *finishes.pop())


def geometry(identity, rows):
    records = set(rows)
    if (len(records) != 2 or {r[4] for r in records} != {b"vertex", b"setup"}
            or len({r[2] for r in records}) != 2 or len({r[0] for r in records}) != 1):
        raise ValueError("Expected both geometry compiler markers")
    for uid, pid, seq, level, _ in records:
        if not 10000 <= uid < 20000 or pid != identity[2] or seq <= identity[1] or level != 4:
            raise ValueError("Unexpected geometry compiler process")


def codegen(identity, rows):
    records = set(rows)
    if len(records) != 1:
        raise ValueError("Missing or duplicate SystemUI JIT evidence")
    uid, pid, seq, level, msg = records.pop()
    if (uid < 10000 or pid != identity[2] or seq <= identity[1]
            or level != 4 or msg != b"local codegen none"):
        raise ValueError("Unexpected SystemUI JIT process or setting")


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
