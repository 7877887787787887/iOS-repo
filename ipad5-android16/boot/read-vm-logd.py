"""Summarize selected Android logd messages in a disposable J72t VM."""
import importlib.util
import mmap
import os
from pathlib import Path
import re
import struct
import sys


def load_scanner():
    if os.environ.get("J72T_VM_NATIVE_SCAN", "0") == "0":
        return None
    if os.environ["J72T_VM_NATIVE_SCAN"] != "1":
        raise ValueError("Unknown VM scanner setting")
    path = Path(__file__).resolve().with_name("_h4scan.so")
    if path.is_symlink() or not path.is_file():
        raise ValueError("Build the optional VM host scanner first")
    spec = importlib.util.spec_from_file_location("_h4scan", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.find


native_find = load_scanner()


def literal_offsets(mem, key, start, end=None, *, pattern=None):
    """Preserve overlapping find searches and nonoverlapping regex searches."""
    if not key or start < 0:
        raise ValueError("Expected a nonempty key and nonnegative offset")
    end = len(mem) if end is None else min(end, len(mem))
    if start >= end:
        return
    if native_find is None and pattern is not None:
        for match in pattern.finditer(mem, start, end):
            yield match.start()
        return
    step = 1 if pattern is None else len(key)
    while start < end:
        pos = (mem.find(key, start, end) if native_find is None else
               native_find(mem, key, start, end))
        if pos < 0:
            return
        yield pos
        start = pos + step


HEADER = struct.Struct("<IIIQIIH")


def boot_kernel(mem):
    """Identify the kernel ring, excluding logd's timestamped preinit copy."""
    # The 16 KiB J72t fixture uses the same printk record header suffix
    # as its panel and frequency markers. A copy in logd may sort first
    # in physical memory and live far from the rest of the boot records.
    prefix = b"\xff\xff?"
    marker = prefix + b"Run /j72t-preinit as init process"
    anchors = literal_offsets(mem, marker, 0)
    anchor = next(anchors, None)
    if anchor is None or next(anchors, None) is not None:
        raise ValueError("Expected one J72t kernel preinit record")
    start = max(0, anchor - 200_000)
    data = mem[start:anchor + 1_000_000]
    if not data.startswith(marker, anchor-start):
        raise ValueError("Unstable kernel preinit record")
    enforcing = re.search(rb"\xff\xff\?audit: type=1404 audit\([^)]+\): enforcing=1 old_enforcing=0 ",
                          data[anchor-start:])
    if (enforcing is None or data.find(prefix + b"init: processing action (sys.boot_completed=1)",
                                       anchor-start + enforcing.end()) < 0):
        raise ValueError("Missing enforcing SELinux or Android boot completion before input")
    return data


TAGS = (b"DEBUG", b"RenderEngine", b"J72tHome", b"ArtService", b"SystemServer", b"AndroidRuntime", b"ActivityManager", b"ActivityTaskManager",
        b"android.hardware.graphics.allocator-service.minigbm", b"SurfaceFlinger", b"Zygote", b"BootAnimation", b"PackageManager", b"WindowManager",
        b"Watchdog", b"SystemUI", b"Launcher", b"SystemServerTiming", b"SystemServiceManager", b"PackageManagerService")
FILTER = re.compile(rb"boot|fatal|exception|failed|failure|crash|launcher|systemui|system server|preload|system_server|watchdog|displayed|start services|animation file|startingsystem|ready|StartSystem", re.I)


# Searching a zero-heavy mmap for a tag ending in zero costs several seconds
# per pass on the Pi. A literal regular expression can skip by its first byte.
WINDOW_TAG = struct.pack("<IBBBiB", 30009, 3, 4, 0, 0, 0)
WINDOW_RECORD = re.compile(re.escape(WINDOW_TAG))


def split_display(mem, offset, components):
    # logd uses virtual memory. A payload starting at a 16K boundary
    # can be far from its header in the guest physical RAM snapshot.
    page = 16384
    if offset % page or offset + 128 + HEADER.size > len(mem):
        return
    body = mem[offset:offset+128]
    length = 26 + struct.unpack_from("<I", body, 17)[0]
    name = body[21:length-5]
    if (name not in components or length != len(name) + 26 or body[16] != 2
            or body[length-5] or not body.startswith(WINDOW_TAG)):
        return
    ms = struct.unpack_from("<i", body, length-4)[0]
    if not 0 < ms < 60000:
        return
    following = HEADER.unpack_from(mem, offset+length)
    uid, pid, tid, seq, sec, ns, size = following
    if not (uid == 1000 and 0 < pid < 4194304 and 0 < tid < 4194304
            and 1 < seq < 1 << 48 and ns < 10**9 and 0 < size <= 4068):
        return
    matches = []
    for edge in range(page, len(mem)+1, page):
        fields = HEADER.unpack_from(mem, edge-HEADER.size)
        u, p, t, n, s, sub, count = fields
        if ((u, p, count) == (uid, pid, length) and 0 < t < 4194304 and sub < 10**9
                and n and 0 < seq-n <= 64 and 0 <= (sec-s)*10**9 + ns-sub <= 200000000):
            matches.append((edge-HEADER.size, fields))
    if len(matches) != 1:
        return
    start, fields = matches[0]
    # Require the independent ActivityTaskManager log with the same thread,
    # measured duration and component. A bare payload never proves Home.
    duration = (f"{ms//1000}s" if ms >= 1000 else "") + (f"{ms%1000}ms" if ms%1000 else "")
    msg = b"\x04ActivityTaskManager\0Displayed " + name + b" for user 0: +" + duration.encode() + b"\0"
    for hit in re.finditer(re.escape(msg), mem):
        if hit.start() < HEADER.size:
            continue
        h = HEADER.unpack_from(mem, hit.start()-HEADER.size)
        if (h[:3] == fields[:3] and h[6] == len(msg) and 0 < h[3]-fields[3] <= 128
                and h[5] < 10**9 and 0 <= (h[4]-fields[4])*10**9+h[5]-fields[5] <= 500000000
                and HEADER.unpack_from(mem, start) == fields and mem[offset:offset+length] == body[:length]
                and HEADER.unpack_from(mem, offset+length) == following):
            yield name.decode(), ms
            return


def window_timings(mem, begin=0, end=None):
    # Android 16 ActivityMetricsLogger.logAppDisplayed writes event 30009
    # before the text log. Read only user 0 and the two known components.
    prefix = WINDOW_TAG
    components = (b"com.android.settings/.FallbackHome",
                  b"com.android.launcher3/.uioverrides.QuickstepLauncher")
    if end is None:
        end = len(mem)
    for pos in literal_offsets(mem, prefix, max(HEADER.size, begin), end, pattern=WINDOW_RECORD):
        start = pos - HEADER.size
        fields = HEADER.unpack_from(mem, start)
        uid, pid, tid, seq, _, nsec, length = fields
        if not (uid == 1000 and 0 < pid < 4194304 and 0 < tid < 4194304
                and 0 < seq < 1 << 48 and nsec < 10**9 and 26 < length <= 128):
            yield from split_display(mem, pos, components)
            continue
        payload = mem[start + HEADER.size:start + HEADER.size + length]
        if (len(payload) != length or HEADER.unpack_from(mem, start) != fields
                or not payload.startswith(prefix) or payload[16] != 2 or payload[-5] != 0):
            continue
        component = payload[21:-5]
        if (component in components and struct.unpack_from("<I", payload, 17)[0] == len(component)
                and struct.unpack_from("<i", payload, length - 4)[0] >= 0):
            yield component.decode(), struct.unpack_from("<i", payload, length - 4)[0]


def displayed_windows(mem, begin=0, end=None):
    for component, duration in window_timings(mem, begin, end):
        yield component


def native_crash_processes(mem):
    # Bionic's fatal signal report identifies the crashed process. Match
    # complete logd entries only, never libc's format strings in guest RAM.
    key = b"libc\0Fatal signal "
    for pos in literal_offsets(mem, key, HEADER.size + 1):
        start = pos - 1
        if mem[start] != 7:
            continue
        fields = HEADER.unpack_from(mem, start - HEADER.size)
        uid, pid, tid, seq, _, nsec, length = fields
        if not (0 < pid < 4194304 and 0 < tid < 4194304 and 0 < seq < 1 << 48
                and nsec < 10**9 and 30 < length <= 4068):
            continue
        line = mem[pos:start + length]
        if (len(line) + 1 != length or not line.startswith(key)
                or HEADER.unpack_from(mem, start - HEADER.size) != fields):
            continue
        match = re.search(rb", pid (\d+) \(([^()\0]+)\)\0$", line)
        if match and match[1] == str(pid).encode():
            yield uid, pid, match[2]


def native_faults(mem):
    for uid, pid, name in native_crash_processes(mem):
        if uid == 1000 and name == b"system_server":
            yield "system_server fatal signal"
        elif name in (b"droid.bluetooth", b"com.android.bluetooth"):
            yield "Bluetooth fatal signal"
        else:
            yield "native process fatal signal"


def codec_continuation(mem, start, fields):
    return tagged_continuation(mem, start, fields, b"\x03J72Codec\0", (b"\x03J72Codec\0",))


def presentation_continuation(mem, start, fields):
    # Require a unique next record from the same thread. Never substitute
    # the other copy's payload, even if the two samples disagree.
    if fields[0] != 2000:
        return None
    primary, backup = b"\x04J72Present\0", b"\x04J72Backup\0"
    if mem[start:start+len(primary)] == primary:
        return tagged_continuation(mem, start, fields, primary, (backup,))
    return tagged_continuation(mem, start, fields, backup, (b"\x04J72TrackClock\0", b"\x04J72Repeat\0"))


def tagged_continuation(mem, start, fields, tag, successors, *, paired=False, max_length=160):
    # Consecutive records can span nonadjacent guest pages.
    # Match the next complete entry before reading any continuation bytes.
    uid, pid, tid, seq, seconds, ns, length = fields
    edge = (start // 16384 + 1) * 16384
    remaining = start + length - edge
    if remaining <= 0 or edge - start < len(tag) or length > max_length:
        return None
    prefix = mem[start:edge]
    if not prefix.startswith(tag):
        return None
    matches = []
    for page in range(0, len(mem)-remaining-HEADER.size, 16384):
        pos = page + remaining
        following = HEADER.unpack_from(mem, pos)
        if following[:4] != (uid, pid, tid, seq+1):
            continue
        _, _, _, _, s, n, size = following
        body = pos + HEADER.size
        if not (n < 10**9 and 0 <= (s-seconds)*10**9+n-ns <= 200000000
                and 11 <= size <= 160 and body+size <= len(mem)):
            continue
        other = mem[body:body+size]
        if other.startswith(successors) and other.endswith(b"\0") and other.count(b"\0") == 2:
            matches.append((pos, following, other, mem[page:pos]))
    if len(matches) != 1:
        return None
    pos, following, other, tail = matches[0]
    if (mem[start:edge] != prefix or mem[pos-remaining:pos] != tail
            or HEADER.unpack_from(mem, pos) != following
            or mem[pos+HEADER.size:pos+HEADER.size+len(other)] != other):
        return None
    return (prefix + tail, other) if paired else prefix + tail


def bridge_continuation(mem, start, fields):
    """Require the immediately following import from the same app thread."""
    uid, pid, tid, seq, sec, ns, _ = fields
    if (not 10000 <= uid < 100000 or not 0 < pid == tid < 4194304
            or not 0 < seq < 1 << 48 or not sec or ns >= 10**9
            or start % 16384 < HEADER.size):
        return b""
    marker = b"\x04J72AppPvrBridge\0"
    result = tagged_continuation(mem, start, fields, marker, (b"\x04J72AppPvrImport\0",), paired=True)
    if not result:
        return b""
    body, following = result
    suffix = b" uid=" + str(uid).encode() + b"\0"
    if (body.count(b"\0") != 2 or not body.endswith(suffix) or not following.endswith(suffix)
            or HEADER.unpack_from(mem, start-HEADER.size) != fields):
        return b""
    return body


def split_bridge_headers(mem):
    """Join a split header only between consecutive Pitch and Import records."""
    page = 16384
    bridge = b"\x04J72AppPvrBridge\0"
    pitch = b"\x04J72PvrPitch\0"
    for pos in literal_offsets(mem, bridge, 0):
        edge = pos - pos % page
        if not 0 < pos-edge < HEADER.size:
            continue
        end = mem.find(b"\0", pos+len(bridge), pos+160) + 1
        if not end or end + HEADER.size > len(mem):
            continue
        after = HEADER.unpack_from(mem, end)
        uid, pid, tid, seq, sec, ns, size = after
        if not (10000 <= uid < 100000 and 0 < pid == tid < 4194304 and 2 < seq < 1 << 48
                and sec and ns < 10**9 and 20 < size <= 160):
            continue
        following = mem[end+HEADER.size:end+HEADER.size+size]
        if not (len(following) == size and following.startswith(b"\x04J72AppPvrImport\0")
                and following.endswith(b" uid=" + str(uid).encode() + b"\0")):
            continue
        missing = HEADER.size - (pos-edge)
        tail = mem[edge:pos]
        choices = []
        for off in literal_offsets(mem, pitch, HEADER.size):
            prior = HEADER.unpack_from(mem, off-HEADER.size)
            start = off + prior[6]
            if (prior[:4] != (uid, pid, tid, seq-2) or prior[5] >= 10**9
                    or not len(pitch) < prior[6] <= 160 or (start+missing) % page
                    or start+missing > len(mem) or mem[start-1] != 0 or start // page == edge // page):
                continue
            fields = HEADER.unpack(mem[start:start+missing] + tail)
            if (fields[:4] != (uid, pid, tid, seq-1) or fields[6] != end-pos or fields[5] >= 10**9
                    or not 0 <= (fields[4]-prior[4])*10**9+fields[5]-prior[5] <= 250000000
                    or not 0 <= (sec-fields[4])*10**9+ns-fields[5] <= 250000000):
                continue
            choices.append(fields)
        if len(choices) > 1:
            raise ValueError("Ambiguous split mapper header")
        if choices:
            yield choices[0], mem[pos:end]


def buffer_header(mem, edge, length, end, suffix, following):
    """Require complete matching system and app records around a split Buffer header."""
    uid, pid, tid, seq, sec, ns, size = following
    after = b"\x04J72AppLayers\0PASS allocate format=22 uid=" + str(uid).encode() + b"\0"
    cut = HEADER.size-length
    if (not 10000 <= uid < 100000 or pid != tid or seq < 3 or cut < 12 or
            suffix[end-edge+HEADER.size:] != after or size != len(after)):
        return
    for start in literal_offsets(mem, struct.pack("<III", uid, pid, tid), HEADER.size):
        if (start+cut) % 16384 or start+cut > len(mem) or start//16384 == edge//16384:
            continue
        first = mem[start:start+cut]
        fields = HEADER.unpack(first + suffix[:length])
        if (fields[3] != seq-1 or fields[5] >= 10**9 or fields[6] != end-edge-length
                or not 0 <= (sec-fields[4])*10**9+ns-fields[5] <= 250000000):
            continue
        # The preceding system_server log must end at the exact byte of the split header.
        for off in literal_offsets(mem, struct.pack("<Q", seq-2), max(12, start-4096), start):
            pos = off-12
            if pos//16384 != start//16384 or pos+HEADER.size >= start:
                continue
            user, proc, thread, _, s, n, width = HEADER.unpack_from(mem, pos)
            prior = mem[pos+HEADER.size:start]
            if (user == 1000 and 0 < proc < 4194304 and 0 < thread < 4194304 and n < 10**9
                    and 0 <= (fields[4]-s)*10**9+fields[5]-n <= 250000000
                    and 4 <= width == len(prior) <= 4068 and 2 <= prior[0] <= 7
                    and b"\0" in prior[2:-1] and prior[-1] == 0 and mem[start:start+cut] == first):
                yield fields


def split_import_payload(mem, pos, fields):
    """The final app import can end on a different physical page than its tag."""
    page = 16384
    uid, pid, tid, seq, sec, ns, size = fields
    edge = pos - pos % page + page
    remaining = pos + size - edge
    suffix = b" uid=" + str(uid).encode() + b"\0"
    marker = b"\x04J72AppPvrImport\0"
    prior = b"\x04J72AppPvrBridge\0PASS app ICD mapper lookup valid and wrong-pitch rejected" + suffix
    before = pos - 2*HEADER.size - len(prior)
    if (not 10000 <= uid < 100000 or not 0 < pid == tid < 4194304 or not sec
            or not 0 < remaining < size <= 160 or before < edge-page
            or not mem[pos:edge].startswith(marker)):
        raise ValueError("Invalid split import payload")
    previous = HEADER.unpack_from(mem, before)
    delta = (sec-previous[4])*10**9 + ns-previous[5]
    head = mem[before:edge]
    if (previous[:4] != (uid, pid, tid, seq-1) or previous[5] >= 10**9
            or not 0 <= delta <= 250_000_000 or previous[6] != len(prior)
            or not head.startswith(HEADER.pack(*previous) + prior + HEADER.pack(*fields))):
        raise ValueError("Missing mapper before split import payload")
    matches = []
    for base in range(0, len(mem)-remaining-HEADER.size, page):
        end = base + remaining
        if base == edge-page or mem[end-1] != 0:
            continue
        # logd can skip sequence numbers between buffers. Require three
        # successive text records with plausible timestamps at this offset.
        cursor = end
        last, stamp = seq, sec*10**9 + ns
        limit = min(base+page, len(mem))
        for i in range(3):
            if cursor + HEADER.size > limit:
                break
            _, p, t, order, s, n, width = HEADER.unpack_from(mem, cursor)
            cursor += HEADER.size
            now = s*10**9 + n
            if (not 0 < p < 4194304 or not 0 < t < 4194304 or n >= 10**9
                    or not 0 < order-last <= (64 if i == 0 else 1)
                    or not 0 <= now-stamp <= 250_000_000
                    or not 4 <= width <= 4068 or cursor + width > limit):
                break
            other = mem[cursor:cursor+width]
            if not (2 <= other[0] <= 7 and b"\0" in other[2:-1] and other[-1] == 0):
                break
            cursor += width
            last, stamp = order, now
        else:
            matches.append((base, mem[base:cursor]))
    if len(matches) != 1:
        raise ValueError("Unconfirmed split import payload")
    base, tail = matches[0]
    body = head[pos-before:] + tail[:remaining]
    if (body.count(b"\0") != 2 or not body.isascii() or not body.endswith(suffix)
            or mem[before:edge] != head or mem[base:base+len(tail)] != tail):
        raise ValueError("Invalid split import payload")
    return body


def app_entries(mem, name):
    """Read ordinary app buffer and import results, including split logd headers."""
    page = 16384
    if name not in (b"J72AppBuffer", b"J72AppPvrImport"):
        raise ValueError("Unknown app probe")
    tag = name+b"\0"
    bridge = b"\x04J72AppPvrBridge\0PASS app ICD mapper lookup valid and wrong-pitch rejected uid="
    for off in literal_offsets(mem, tag, HEADER.size + 1):
        pos = off - 1
        if not 2 <= mem[pos] <= 7:
            continue
        edge = pos - pos % page
        length = pos - edge
        if length >= HEADER.size or length == 0:
            fields = HEADER.unpack_from(mem, pos-HEADER.size)
            _, pid, tid, seq, _, ns, n = fields
            if (0 < pid < 4194304 and 0 < tid < 4194304 and 0 < seq < 1 << 48
                    and ns < 10**9 and len(tag)+2 <= n <= 4068):
                if name == b"J72AppPvrImport" and pos+n > edge+page:
                    body = split_import_payload(mem, pos, fields)
                else:
                    body = mem[pos:pos+n]
                if len(body) == n and body.endswith(b"\0") and HEADER.unpack_from(mem, pos-HEADER.size) == fields:
                    yield fields, body
            continue
        # Never take missing bytes from an unrelated preceding physical page.
        end = mem.find(b"\0", off+len(tag), pos+161) + 1
        if not end or end + HEADER.size > len(mem):
            continue
        following = HEADER.unpack_from(mem, end)
        _, p, t, order, sec, ns, size = following
        last = end + HEADER.size + size
        if not (0 < p < 4194304 and 0 < t < 4194304 and 0 < order < 1 << 48
                and ns < 10**9 and 4 <= size <= 4068 and last <= len(mem)):
            continue
        neighbor = mem[end+HEADER.size:last]
        if not (2 <= neighbor[0] <= 7 and b"\0" in neighbor[2:-1] and neighbor[-1] == 0):
            continue
        suffix = mem[edge:last]
        if name == b"J72AppBuffer":
            choices = list(buffer_header(mem, edge, length, end, suffix, following))
            if len(choices) != 1 or suffix != mem[edge:last] or HEADER.unpack_from(mem, end) != following:
                raise ValueError("Unconfirmed split app buffer header")
            yield choices[0], suffix[length:end-edge]
            continue
        # The import header must start immediately after a same-thread mapper record.
        candidates = []
        for start in literal_offsets(mem, bridge, HEADER.size):
            prior = HEADER.unpack_from(mem, start-HEADER.size)
            uid, pid, tid, seq, s, n, width = prior
            cut = start + width
            boundary = cut + HEADER.size - length
            if (not 10000 <= uid < 100000 or not 0 < pid == tid < 4194304 or n >= 10**9 or not s
                    or not 0 < seq < order-1 or boundary % page or boundary > len(mem)
                    or boundary-page == edge or mem[start:cut] != bridge + str(uid).encode()+b"\0"):
                continue
            fields = HEADER.unpack(mem[cut:boundary] + suffix[:length])
            if (fields[:4] == (uid, pid, tid, seq+1) and fields[6] == end-pos and fields[5] < 10**9
                    and 0 <= (fields[4]-s)*10**9+fields[5]-n <= 250000000
                    and 0 < order-fields[3] <= 64 and 0 <= (sec-fields[4])*10**9+ns-fields[5] <= 250000000
                    and mem[start-HEADER.size:boundary] == HEADER.pack(*prior) + bridge
                    + str(uid).encode()+b"\0" + HEADER.pack(*fields)[:HEADER.size-length]):
                candidates.append(fields)
        if len(candidates) != 1 or suffix != mem[edge:last] or HEADER.unpack_from(mem, end) != following:
            raise ValueError("Unconfirmed split import header")
        yield candidates[0], suffix[length:end-edge]


def split_panel_readbacks(mem, uid, pid):
    """Require the matching GPU-only probe immediately after a split panel readback."""
    if not (10000 <= uid < 100000 and 0 < pid < 4194304):
        return
    prefix = b"\x04J72AppGles\0PASS Hardware"
    gpu = b"\x04J72AppGles\0PASS GPU-only EGL format="
    expected = re.compile(re.escape(prefix) + rb"Buffer EGL format=((1|5) size=(1536x48|1233x48|1536x2048)"
                          + rb" four-corner readback uid=" + str(uid).encode() + rb"\x00)")
    for start in literal_offsets(mem, prefix, HEADER.size):
        offset = start - HEADER.size
        fields = HEADER.unpack_from(mem, offset)
        if (fields[:3] != (uid, pid, pid) or not 0 < fields[3] < 1 << 48
                or not fields[4] or fields[5] >= 10**9 or offset // 16384 != start // 16384):
            continue
        pair = tagged_continuation(mem, start, fields, prefix, (gpu,), paired=True)
        if (pair and (match := expected.fullmatch(pair[0])) and pair[1] == gpu + match[1]
                and HEADER.unpack_from(mem, offset) == fields):
            yield (match[2], match[3]), fields


def split_gpu_readbacks(mem, uid, pid):
    """Recover readbacks split across guest pages, tied to the app's next log."""
    if not (10000 <= uid < 100000 and 0 < pid < 4194304):
        return
    tag = b"\x04J72AppGles\0"
    prefix = tag + b"PASS GPU-only EGL format="
    expected = re.compile(re.escape(prefix) + rb"(1|5) size=(1536x48|1233x48|1536x2048)"
                          + rb" four-corner readback uid=" + str(uid).encode() + rb"\x00")
    after = (tag + b"PASS HardwareBuffer EGL format=",
             b"\x04J72AppLayers\0PASS EGL pixels format=22 uid=" + str(uid).encode() + b"\0")
    for start in literal_offsets(mem, prefix, HEADER.size):
        offset = start - HEADER.size
        fields = HEADER.unpack_from(mem, offset)
        if (fields[:3] != (uid, pid, pid) or not 0 < fields[3] < 1 << 48
                or not fields[4] or fields[5] >= 10**9 or offset // 16384 != start // 16384):
            continue
        payload = tagged_continuation(mem, start, fields, prefix, after)
        if payload and (match := expected.fullmatch(payload)) and HEADER.unpack_from(mem, offset) == fields:
            yield match.groups(), fields


POWER_PREFIX = b"\x04PowerManagerService\0"
POWER_EVENT = re.compile(
    rb"(?:Waking up from [A-Za-z]+ \(uid=\d+, reason=[A-Z_]+, details=[ -~]{1,128}"
    rb"|Going to sleep due to [a-z_]+ \(uid \d+, screenOffTimeout=-?\d+, "
    rb"activityTimeoutWM=-?\d+, maxDimRatio=[0-9.]+, maxDimDur=\d+)\)\.\.\.\x00")


def power_entries(mem, server):
    """Recover split transitions only with a unique following system record."""
    def continuation(buf, start, fields, *, partial=False):
        uid, pid, _, seq, seconds, ns, length = fields
        edge = (start // 16384 + 1) * 16384
        head = buf[start:edge]
        remaining = length - len(head)
        if uid != 1000 or pid != server or length > 320 or remaining <= 0:
            return None
        if len(head) < len(POWER_PREFIX):
            # A matching tag on an adjacent physical page might be unrelated.
            # Only the page-edge pass below can establish a unique continuation.
            if not partial or not POWER_PREFIX.startswith(head):
                return b""
        elif not head.startswith(POWER_PREFIX):
            return None
        body = head[len(POWER_PREFIX):]
        if not any(body.startswith(word) or word.startswith(body)
                   for word in (b"Waking up from ", b"Going to sleep due to ")):
            return None
        # Do not join to the next physical page by default. The next
        # serialized log header must corroborate the end of the event.
        candidates = []
        for page in range(0, len(buf) - remaining - HEADER.size, 16384):
            end = page + remaining
            if buf[end-1] != 0:
                continue
            following = HEADER.unpack_from(buf, end)
            u, p, t, n, s, frac, size = following
            if (u != 1000 or p != server or not 0 < t < 4194304 or not 0 < n - seq <= 64
                    or frac >= 10**9 or not 0 <= (s-seconds)*10**9+frac-ns <= 500000000
                    or not 4 <= size <= 4068 or end + HEADER.size + size > page + 16384):
                continue
            other = buf[end+HEADER.size:end+HEADER.size+size]
            tail = buf[page:end]
            payload = head + tail
            if (len(other) == size and 2 <= other[0] <= 7 and other.endswith(b"\0") and b"\0" in other[2:-1]
                    and payload.startswith(POWER_PREFIX) and POWER_EVENT.fullmatch(payload[len(POWER_PREFIX):])):
                candidates.append((page, tail, following, other))
        if len(candidates) != 1:
            return b""
        page, tail, following, other = candidates[0]
        end = page + remaining
        if (buf[start:edge] != head or buf[page:end] != tail or HEADER.unpack_from(buf, end) != following
                or buf[end+HEADER.size:end+HEADER.size+len(other)] != other):
            return b""
        return head + tail

    # A literal search cannot see a tag split across distant physical pages.
    # Look only in the final prefix-sized region of each complete guest page.
    for edge in range(16384, len(mem)+1, 16384):
        pos = mem.rfind(b"\x04", edge - len(POWER_PREFIX) + 1, edge)
        if pos == -1 or not POWER_PREFIX.startswith(mem[pos:edge]):
            continue
        fields = HEADER.unpack_from(mem, pos - HEADER.size)
        uid, pid, tid, seq, _, ns, length = fields
        if (uid != 1000 or pid != server or not 0 < tid < 4194304 or not 0 < seq < 1 << 48
                or ns >= 10**9 or not len(POWER_PREFIX)+1 <= length <= 320):
            continue
        payload = continuation(mem, pos, fields, partial=True)
        if payload and HEADER.unpack_from(mem, pos - HEADER.size) == fields:
            yield uid, pid, seq, 4, payload[len(POWER_PREFIX):-1]

    for row in text_entries(mem, b"PowerManagerService", continuation=continuation):
        if row[:2] == (1000, server):
            yield row


def text_entries(mem, tag, *, continuation=None, with_time=False, split_uid=None):
    # logd/SerializedLogEntry.h in the paired AOSP tree. Records can disappear
    # or cross non-contiguous guest pages. Absence cannot rule out an event.
    key = tag + b"\0"
    for pos in literal_offsets(mem, key, HEADER.size + 1):
        start = pos - 1
        if not 2 <= mem[start] <= 7:
            continue
        fields = HEADER.unpack_from(mem, start - HEADER.size)
        uid, pid, tid, seq, _, nsec, length = fields
        if not (0 < pid < 4194304 and 0 < tid < 4194304 and 0 < seq < 1 << 48 and nsec < 10**9
                and len(key) + 2 <= length <= 4068 and start + length <= len(mem)):
            continue
        payload = mem[start:start + length]
        # A split header can borrow its UID and part of the PID from an
        # unrelated physical page. SystemServerTiming comes from Android's
        # system UID. Do not turn a damaged header into a second writer.
        if tag == b"SystemServerTiming" and start % 16384 < HEADER.size and uid != 1000:
            continue
        # A split artd header can borrow both UID and PID from a
        # different physical page. Keep intact conflicting records.
        # Never substitute a writer for the missing bytes.
        if tag == b"artd" and start % 16384 < HEADER.size and uid != 1082:
            continue
        repair = codec_continuation if tag == b"J72Codec" else continuation
        if tag == b"J72AppPvrBridge" and payload[:1] == b"\x04" and continuation is None:
            repair = bridge_continuation
        if tag in (b"J72Present", b"J72Backup") and continuation is None:
            repair = presentation_continuation
        if repair is not None and start // 16384 != (start+length-1) // 16384:
            recovered = repair(mem, start, fields)
            if recovered is not None:
                payload = recovered
        if (len(payload) != length or HEADER.unpack_from(mem, start - HEADER.size) != fields or
                payload[1:1 + len(key)] != key or not payload.endswith(b"\0")):
            continue
        if split_uid is not None and start % 16384 < HEADER.size and not with_time:
            uid = split_uid(mem, start, fields, payload)
        message = payload[1 + len(key):-1]
        # A stale copy can contain kernel pointers inside the text even
        # on one page. An impossible Android UID and embedded NULs cannot
        # identify a second timing writer. Keep valid conflicting entries.
        if tag == b"SystemServerTiming" and uid > 0x7fffffff and b"\0" in message:
            continue
        # Logd text has one terminal NUL. At a 16 KiB crossing a physical
        # scan can concatenate an unrelated page and end on a stray zero.
        # Reject the broken candidate. Keep all complete copies for merge.
        if (tag in (b"SystemServerTiming", b"ArtService") and start // 16384 != (start+length-1) // 16384
                and b"\0" in message):
            continue
        if with_time:
            # Timed observations require intact logd entries. A torn header
            # can otherwise turn unrelated page contents into a timestamp.
            if ((start-HEADER.size)//16384 != (start+length-1)//16384 or
                    b"\0" in message or not fields[4]):
                continue
            yield uid, pid, seq, payload[0], message, fields[4]*10**9+nsec
        else:
            yield uid, pid, seq, payload[0], message


def service_start_tail(mem, start, fields, name):
    """Join am_proc_start only when the split is inside a service component."""
    page = 16384
    edge = start - start % page + page
    uid, server, _, seq, sec, ns, size = fields
    head = mem[start:edge]
    code = struct.pack("<BI", 2, len(name)) + name + struct.pack("<BI", 2, 7) + b"service"
    cursor = 21 + len(code)
    if (start % page < HEADER.size or not sec or not 0 < size <= 512
            or head[21:cursor] != code or len(head) <= cursor+5
            or head[cursor:cursor+5] != struct.pack("<BI", 2, size-cursor-5)):
        raise ValueError("Unsupported split service start")
    remaining = size - len(head)
    matches = []
    for base in range(0, len(mem)-remaining-HEADER.size, page):
        pos = base + remaining
        if base == edge-page or mem[pos-1] != ord("}"):
            continue
        u, p, tid, order, s, n, width = HEADER.unpack_from(mem, pos)
        data = pos + HEADER.size
        if ((u, p) != (uid, server) or not 0 < tid < 4194304 or not 0 < order-seq <= 64
                or n >= 10**9 or not 0 <= (s-sec)*10**9+n-ns <= 200_000_000
                or not 6 <= width <= 4068 or data+width > len(mem)
                or mem[data+4] != 3 or not 0 < mem[data+5] <= 64):
            continue
        matches.append((base, mem[base:data+width]))
    if len(matches) != 1:
        raise ValueError("Unconfirmed split service start")
    base, tail = matches[0]
    payload = head + tail[:remaining]
    if (not re.fullmatch(rb"\{" + re.escape(name) + rb"/[a-zA-Z0-9_.$]+\}", payload[cursor+5:])
            or mem[start:edge] != head or HEADER.unpack_from(mem, start-HEADER.size) != fields
            or mem[base:base+len(tail)] != tail):
        raise ValueError("Invalid split service component")
    return payload


def controller_records(mem, server, name):
    """Recover binary and text records independently. Callers must compare both."""
    split = []

    def repair(buf, start, fields, key):
        result = service_start_tail(buf, start, fields, key)
        split.append(fields)
        return result

    def continuation(buf, start, fields):
        tag = b"\x04ActivityManager\0Start proc "
        edge = start - start % 16384 + 16384
        head = buf[start:edge]
        if fields[:2] != (1000, server) or not head.startswith(tag) or b":"+name+b"/" not in head:
            return None
        successors = (b"\x04ActivityManager\0", b"\x05ActivityManager\0")
        result = tagged_continuation(buf, start, fields, tag, successors, max_length=512)
        if (not result or result.count(b"\0") != 2 or not result.endswith(b"}\0")
                or not result.isascii() or start % 16384 < HEADER.size):
            raise ValueError("Unconfirmed split controller launch")
        return result

    events = list(process_events(mem, server, name, split_service=repair))
    manager = list(text_entries(mem, b"ActivityManager", continuation=continuation))
    for _, _, thread, order, s, n, _ in split:
        # A later freeze alone cannot confirm an event spanning two pages.
        # Require the system server's own text start from the same thread.
        corroborated = False
        for u, p, seq, level, msg in manager:
            if ((u, p, level) != (1000, server, 4) or not order < seq <= order + 16
                    or not msg.startswith(b"Start proc ") or b":" + name + b"/" not in msg):
                continue
            tag = b"\x04ActivityManager\0"
            prefix = tag + msg.split(b" for ")[0]
            for pos in literal_offsets(mem, prefix, HEADER.size):
                head = HEADER.unpack_from(mem, pos-HEADER.size)
                if (head[:4] == (1000, server, thread, seq) and head[6] == len(tag)+len(msg)+1
                        and 0 <= (head[4]-s)*10**9 + head[5]-n <= 200_000_000):
                    corroborated = True
        if not corroborated:
            raise ValueError("Missing text evidence for split service start")
    return events, manager


def process_events(mem, server, name, *, split_service=None, on_occurrence=None):
    """Read user-zero am_proc_start and am_proc_bound from the actual system server."""
    if not re.fullmatch(rb"[a-z][a-z0-9_.]+", name) or not 0 < server < 4194304:
        raise ValueError("Invalid service identity")
    started = set()
    bound = set()
    for pos in literal_offsets(mem, name, HEADER.size + 21):
        if on_occurrence is not None:
            on_occurrence(pos)
        for tag, prefix in ((30010, 21), (30014, 26)):
            start = pos - prefix
            if start < HEADER.size:
                continue
            fields = HEADER.unpack_from(mem, start - HEADER.size)
            uid, pid, tid, seq, _, ns, size = fields
            if ((uid, pid) != (1000, server) or not 0 < tid < 4194304 or not 0 < seq < 1 << 48
                    or ns >= 10**9 or not prefix + len(name) <= size <= 4068):
                continue
            data = mem[start:start + size]
            if (len(data) != size or data[:12] != struct.pack("<IBBBiB", tag, 3, 3 if tag == 30010 else 6, 0, 0, 0)
                    or data[prefix:prefix+len(name)] != name
                    or HEADER.unpack_from(mem, start - HEADER.size) != fields):
                continue
            proc = struct.unpack_from("<i", data, 12)[0]
            if not 0 < proc < 4194304:
                continue
            if tag == 30010:
                if data[16:] == struct.pack("<BI", 2, len(name)) + name:
                    bound.add(proc)
                    yield seq, proc, None, None, None
                continue
            if data[16] != 0:
                continue
            if split_service and start // 16384 != (start+size-1) // 16384:
                data = split_service(mem, start, fields, name)
            app = struct.unpack_from("<i", data, 17)[0]
            offset, values = 21, []
            while len(values) < 3 and offset + 5 <= size and data[offset] == 2:
                n = struct.unpack_from("<I", data, offset+1)[0]
                values.append(data[offset+5:offset+5+n])
                offset += 5 + n
            if offset == size and len(values) == 3 and values[0] == name and 10000 <= app < 100000:
                started.add(proc)
                yield seq, proc, app, values[1], values[2]
    for proc in started - bound:
        yield from split_proc_bound(mem, server, name, proc)


def service_history(mem, server, name, reason, component):
    """Require a matching text launch and bind for a split am_proc_start event."""
    events = sorted(set(process_events(mem, server, name)))
    if len(events) != 1 or events[0][2:] != (None, None, None):
        return events
    bound, pid = events[0][:2]
    header, page = HEADER, 16384
    detail = reason + (b" " + component if component else b"")
    tag = struct.pack("<I", 30014)
    matches = []
    # Require an independent, intact text start with the same thread, PID,
    # service and app UID, followed by the previously validated bind.
    prefix = b"\x04ActivityManager\0Start proc %d:" % pid + name + b"/u0a"
    for pos in literal_offsets(mem, prefix, header.size):
        text = header.unpack_from(mem, pos-header.size)
        uid, source, thread, seq, sec, ns, size = text
        if ((uid, source) != (1000, server) or not 0 < thread < 4194304 or not 0 < seq < bound
                or not sec or ns >= 10**9 or not len(prefix) < size <= 4068
                or (pos-header.size)//page != (pos+size-1)//page):
            continue
        body = mem[pos:pos+size]
        match = re.fullmatch(rb"([0-9]{1,5}) for " + re.escape(detail) + rb"\0",
                             body[len(prefix):])
        if not match or int(match[1]) >= 90000:
            continue
        app = 10000 + int(match[1])
        binary = tag + struct.pack("<BBBiBiBi", 3, 6, 0, 0, 0, pid, 0, app)
        for item in (name, reason, component):
            binary += struct.pack("<BI", 2, len(item)) + item
        for edge in range(page, len(mem)+1, page):
            for cut in range(1, 13):
                if mem[edge-cut:edge] != binary[:cut]:
                    continue
                start = edge-cut-header.size
                fields = header.unpack_from(mem, start)
                u, p, tid, n, s, frac, width = fields
                if ((u, p, tid) != text[:3] or width != len(binary) or not 0 < n < seq <= n+16
                        or frac >= 10**9 or not 0 <= (sec-s)*10**9 + ns-frac <= 200000000):
                    continue
                tail = binary[cut:]
                for base in range(0, len(mem)-len(tail)-header.size, page):
                    if base == edge-page or mem[base:base+len(tail)] != tail:
                        continue
                    following = header.unpack_from(mem, base+len(tail))
                    a, b, t, index, stamp, nanos, length = following
                    if ((a, b) == (1000, server) and 0 < t < 4194304 and seq < index <= n+64
                            and nanos < 10**9 and 0 <= (stamp-sec)*10**9+nanos-ns <= 200000000
                            and 0 < length <= 4068 and base+len(tail)+header.size+length <= len(mem)
                            and mem[start:edge] == header.pack(*fields)+binary[:cut]
                            and mem[pos-header.size:pos+size] == header.pack(*text)+body
                            and mem[base:base+len(tail)+header.size] == tail+header.pack(*following)):
                        matches.append((n, pid, app, reason, component))
    return matches + events if len(matches) == 1 else events


def split_proc_bound(mem, server, name, proc):
    """A process name can cross a page. Require a unique adjacent system event."""
    page = 16384
    prefix = struct.pack("<IBBBiBiBI", 30010, 3, 3, 0, 0, 0, proc, 2, len(name))
    for start in literal_offsets(mem, prefix, HEADER.size):
        edge = (start // page + 1) * page
        head = mem[start:edge]
        count = len(head)-len(prefix)
        if not (0 < count < len(name) and head == prefix + name[:count]):
            continue
        fields = HEADER.unpack_from(mem, start-HEADER.size)
        uid, pid, tid, seq, sec, ns, length = fields
        if ((uid, pid) != (1000, server) or not 0 < tid < 4194304 or not 0 < seq < 1 << 48
                or not sec or ns >= 10**9 or length != len(prefix)+len(name)):
            continue
        suffix = name[count:]
        matches = []
        for pos in range(0, len(mem)-len(suffix)-HEADER.size, page):
            if pos == edge-page or mem[pos:pos+len(suffix)] != suffix:
                continue
            next_pos = pos+len(suffix)
            u, p, t, n, s, frac, width = HEADER.unpack_from(mem, next_pos)
            body = next_pos+HEADER.size
            if ((u, p) != (1000, server) or not 0 < t < 4194304 or not 0 < n-seq <= 64
                    or frac >= 10**9 or not 0 <= (s-sec)*10**9+frac-ns <= 200000000
                    or not 6 <= width <= 4068 or body+width > len(mem)
                    or mem[body+4] != 3 or not 0 < mem[body+5] <= 64):
                continue
            matches.append((pos, mem[pos:body+width]))
        if len(matches) == 1 and HEADER.unpack_from(mem, start-HEADER.size) == fields and mem[start:edge] == head:
            pos, data = matches[0]
            if mem[pos:pos+len(data)] == data:
                yield seq, proc, None, None, None


def slow_dispatch(mem):
    """Retained Android main-thread event times. Do not print message data."""
    rows = set()
    for uid, _, seq, priority, msg in text_entries(mem, b"Looper"):
        if uid < 1000 or priority != 5:
            continue
        m = re.fullmatch(rb"Slow (dispatch|delivery) took (\d+)ms main app=com\.android\."
                         rb"(launcher3|settings|documentsui|systemui) main=true group=[^ ]+ "
                         rb"h=([\w.$]+) c=[^\x00\n]* m=(-?\d+)", msg)
        if m and 150 <= int(m[2]) <= 120000:
            rows.add((seq, m[3].decode(), m[1].decode(), int(m[2]), m[4].decode(), int(m[5])))
    yield from sorted(rows)


def worker_samples(mem):
    # Keep only known VM threads. RAM can hold duplicate or partial
    # log chunks, so don't add these samples or treat gaps as zero load.
    rows = set()
    for uid, _, seq, priority, msg in text_entries(mem, b"J72VMCPU"):
        if uid != 2000 or priority != 4:
            continue
        match = re.fullmatch(
            rb"(\d{1,3}(?:\.\d)?)\s+(-?\d{1,2})\s+"
            rb"(J72tSFWorker|Thread<0[01]>|RenderThread|launcher-loader|surfaceflinger|kswapd0)\s+"
            rb"(surfaceflinger|com\.android\.(?:launcher3|settings|systemui)|\[kswapd0\])", msg.strip())
        if not match:
            continue
        cpu, nice, thread, process = match.groups()
        if 0 <= float(cpu) <= 200 and -20 <= int(nice) <= 19:
            rows.add((seq, process.decode(), thread.decode(), float(cpu), int(nice)))
    yield from sorted(rows)


def java_faults(mem):
    # RuntimeInit.logUncaught emits the thread and process in a single crash
    # record. Never join fragments from unrelated pages or expose a stack.
    labels = {b"com.android.systemui": "SystemUI", b"com.android.settings": "Settings",
              b"com.android.documentsui": "Files", b"com.android.deskclock": "Clock",
              b"com.android.launcher3": "Launcher3", b"com.android.bluetooth": "Bluetooth",
              b"com.android.camera2": "Camera2"}
    for uid, pid, _, priority, msg in text_entries(mem, b"AndroidRuntime"):
        if priority != 6 or b"\0" in msg:
            continue
        if uid == 1000 and msg.startswith(b"*** FATAL EXCEPTION IN SYSTEM PROCESS: "):
            yield "system_server crash"
            continue
        match = re.match(rb"FATAL EXCEPTION: [^\n]+\nProcess: ([\w.:]+), PID: (\d+)(?:\n|$)", msg)
        if match and match[2] == str(pid).encode():
            yield labels.get(match[1].split(b":", 1)[0], "Android process") + " crash"


def camera_gesture_intervals(mem):
    # Report just the recognized interval from the framework, never a raw log line.
    found = set()
    for uid, _, seq, priority, msg in text_entries(mem, b"GestureLauncherService"):
        if uid != 1000 or priority != 4:
            continue
        match = re.fullmatch(rb"Power button double tap gesture detected, launching camera\. Interval=(\d{1,3})ms", msg)
        if match and int(match[1]) < 300:
            found.add((seq, int(match[1])))
    return [ms for _, ms in sorted(found)]


def last_display_event(mem):
    # Report only the known framework milestone, never raw guest messages.
    prefix = b"OnBootPhase_100_com.android.server.display.DisplayManagerService"
    events = []
    for uid, pid, seq, priority, msg in text_entries(mem, b"SystemServerTiming"):
        if uid != 1000:
            continue
        if msg == prefix:
            events.append((seq, "entered"))
        elif msg.startswith(prefix) and re.fullmatch(rb" took to complete: [0-9]+ms", msg[len(prefix):]):
            events.append((seq, "finished"))
    return max(events)[1] if events else None


# Match the paired drm_hwcomposer's messages, including errors before the
# existing client-layer check. Several implementations probe an unsupported
# format once. Count distinct serialized errors, not copies of logd pages.
DRM_ERRORS = {
    "client layer": re.compile(rb".*Client layer must be always usable by DRM/KMS.*"),
    "PRIME import": re.compile(rb"(?:Failed to import prime fd -?\d+ ret=-?\d+|failed to import prime fd -?\d+ errno=\d+)"),
    "framebuffer registration": re.compile(rb"could not create drm fb -?\d+"),
    "atomic commit": re.compile(rb"Failed to commit pset ret=-?\d+"),
    "composition": re.compile(rb"Composite failed for pipeline .+"),
    "composition cleanup": re.compile(rb"Failed to clean-up active composition for pipeline .+"),
}


def drm_counts(mem):
    seen = {label: set() for label in DRM_ERRORS}
    for uid, pid, seq, priority, msg in text_entries(mem, b"drmhwc"):
        if uid not in (1000, 1003) or priority < 6 or b"\0" in msg:
            continue
        for label, pattern in DRM_ERRORS.items():
            if pattern.fullmatch(msg.rstrip(b"\r\n")):
                seen[label].add((pid, seq))
                break
    return {label: len(rows) for label, rows in seen.items()}


APP_WINDOWS = {b"com.android.settings/.Settings": "Settings",
               b"com.android.documentsui/.files.FilesActivity": "Files",
               b"com.android.deskclock/.DeskClock": "Clock"}
DISPLAYED = re.compile(rb"Displayed (\S+) for user 0: \+(?:([1-9]\d?)s)?(?:([1-9]\d{0,2})ms)?")


def split_launch_display(mem, server):
    """Recover a Displayed header split inside the writer IDs, in a stopped VM.

    Require the independent wm_activity_launch_time entry immediately before
    it in sequence, plus both neighboring text records. Neither a plausible
    writer on the adjacent physical page nor a lone event proves a launch.
    """
    page = 16384
    tag = b"\x04ActivityTaskManager\0"
    def neighbor(start, seq, stamp, before):
        uid, pid, tid, order, sec, ns, size = HEADER.unpack_from(mem, start)
        gap = stamp - (sec*10**9+ns) if before else sec*10**9+ns - stamp
        if (order != seq or not 0 <= gap <= 50_000_000 or not 0 < sec or ns >= 10**9
                or not 0 < pid < 4194304 or not 0 < tid < 4194304 or not 4 <= size <= 4068):
            return False
        pos = start+HEADER.size
        body = mem[pos:pos+size]
        return (len(body) == size and start//page == (pos+size-1)//page
                and 2 <= body[0] <= 7 and body.count(b"\0") == 2
                and b"\0" in body[2:-1] and body.endswith(b"\0"))

    # Look only at page starts. All bytes from the sequence number onwards
    # must be on the same page as the text.
    for edge in range(page, len(mem)-page+1, page):
        pos = mem.find(tag+b"Displayed ", edge+HEADER.size-12, edge+HEADER.size+len(tag)+9)
        if pos < 0 or pos >= edge+HEADER.size:
            continue
        missing = HEADER.size-(pos-edge)
        suffix = mem[edge:pos]
        _, _, _, seq, sec, ns, size = HEADER.unpack(bytes(missing)+suffix)
        if not (2 < seq < 1 << 48 and sec and ns < 10**9 and len(tag)+2 <= size <= 256):
            continue
        payload = mem[pos:pos+size]
        msg = payload[len(tag):-1]
        parsed = DISPLAYED.fullmatch(msg)
        if not parsed or payload[-1] or parsed[1] not in APP_WINDOWS:
            continue
        ms = 1000*int(parsed[2] or 0)+int(parsed[3] or 0)
        stamp = sec*10**9+ns
        if not 0 < ms < 60000 or not neighbor(pos+size, seq+1, stamp, False):
            continue
        name = parsed[1]
        events = []
        for hit in literal_offsets(mem, WINDOW_TAG, HEADER.size):
            start = hit-HEADER.size
            uid, pid, tid, order, s, n, width = HEADER.unpack_from(mem, start)
            if ((uid, pid, order, width) != (1000, server, seq-1, 26+len(name))
                    or not 0 < tid < 4194304 or n >= 10**9
                    or not 0 <= stamp-(s*10**9+n) <= 5_000_000
                    or start//page != (hit+width-1)//page):
                continue
            data = mem[hit:hit+width]
            if data[16:] == b"\x02"+struct.pack("<I", len(name))+name+b"\0"+struct.pack("<i", ms):
                events.append((uid,pid,tid))
        if len(events) != 1:
            continue
        header = HEADER.pack(*events[0], seq, sec, ns, size)
        if header[missing:] != suffix:
            continue
        candidates = [k-missing for k in range(page,len(mem)+1,page)
                      if k-page != edge and mem[k-missing:k] == header[:missing]]
        if len(candidates) != 1:
            continue
        end, = candidates
        prior = [i for i in range(max(end//page*page, end-4068-HEADER.size), end-HEADER.size)
                 if i+HEADER.size+HEADER.unpack_from(mem,i)[6] == end
                 and neighbor(i,seq-2,stamp,True)]
        if len(prior) == 1 and mem[end:end+missing]+mem[edge:pos+size] == header+payload:
            yield 1000, server, seq, 4, msg, stamp


def launch_spans(mem, server, *, reopen=False):
    """Interval between this boot's launcher START and first matching Displayed log.

    The server logs the launch after processing the request. Its timestamp
    is distinct from touch-down and Android's internal launch timer.
    """
    windows = {**APP_WINDOWS, b"com.android.documentsui/.LauncherActivity": "Files"}
    route = {name: {} for name in APP_WINDOWS.values()}
    seen = {}
    def entries(tag):
        yield from text_entries(mem, tag, with_time=True)
        if tag == b"ActivityTaskManager":
            yield from split_launch_display(mem, server)

    for tag in (b"ActivityTaskManager", b"ActivityManager"):
        for uid, pid, seq, level, msg, stamp in entries(tag):
            if (uid, pid, level) != (1000, server, 4):
                continue
            kind = name = None
            if tag == b"ActivityTaskManager":
                displayed = DISPLAYED.fullmatch(msg)
                if displayed and (displayed[2] or displayed[3]):
                    kind, name = "display", APP_WINDOWS.get(displayed[1])
                elif msg.startswith(b"START u0 {") and (msg.endswith(b" result code=0") or
                        (reopen and msg.endswith(b" result code=2"))):
                    cmp = re.findall(rb"[{ ]cmp=([^ }]+)(?=[ }])", msg)
                    if len(cmp) != 1:
                        continue
                    name = windows.get(cmp[0])
                    if msg.endswith(b" result code=2"):
                        if cmp[0] == b"com.android.documentsui/.files.FilesActivity" or (
                                name == "Clock" and b"cat=[android.intent.category.LAUNCHER]" in msg):
                            kind = "restore"
                    elif b"cat=[android.intent.category.LAUNCHER]" in msg:
                        if name != "Files" or cmp[0].endswith(b"/.LauncherActivity"):
                            kind = "start"
                    elif cmp[0] == b"com.android.documentsui/.files.FilesActivity":
                        kind = "redirect"
            else:
                proc = re.fullmatch(rb"Start proc [1-9]\d*:([a-z0-9.]+)/\S+ for (?:next-)?top-activity \{[^}]+\}", msg)
                if proc:
                    kind = "proc"
                    name = next((n for key, n in APP_WINDOWS.items() if key.split(b"/")[0] == proc[1]), None)
            if name and kind:
                row = (tag, stamp, msg)
                if seen.setdefault(seq, row) != row:
                    raise ValueError("Conflicting launch log sequence")
                route[name].setdefault(kind, set()).add((seq, stamp))
    if reopen:
        # A second tap on Files starts its launcher again, then brings the
        # existing task to front. Clock is singleTask and can resume with
        # no second Displayed event. Do not count either as a fresh launch.
        files, clock = route["Files"], route["Clock"]
        missing = []
        for app, expected in (("Files", dict(start=2, display=2, redirect=1, restore=1)),
                              ("Clock", dict(start=1, restore=1, display=1))):
            for kind, required in expected.items():
                count = len(route[app].get(kind, ()))
                if count != required:
                    missing.append(f"{app} {kind} {count}/{required}")
        if missing:
            raise ValueError("Incomplete recent activity sequence ("+", ".join(missing)+")")
        f1, f2 = sorted(files["start"])
        d1, d2 = sorted(files["display"])
        c1, c2 = next(iter(clock["start"])), next(iter(clock["restore"]))
        chain = (f1, next(iter(files["redirect"])), d1, c1, next(iter(clock["display"])),
                 f2, next(iter(files["restore"])), d2, c2)
        if not all(a < b and t < u for (a, t), (b, u) in zip(chain, chain[1:])):
            raise ValueError("Reordered recent activity sequence")
        files.update(start={f1}, display={d1})
        route["Reopen Files"] = dict(start={f2}, display={d2}, redirect=files["restore"])
    result = {}
    for name, rows in route.items():
        if len(rows.get("start", ())) != 1 or len(rows.get("display", ())) != 1:
            continue
        begin, first = next(iter(rows["start"]))
        end, last = next(iter(rows["display"]))
        if not (begin < end and 0 < last-first < 10_000_000_000):
            continue
        info = dict(start_seq=begin, display_seq=end, start_to_display_ms=round((last-first)/1e6, 3))
        for key in ("proc", "redirect"):
            inside = [t for n, t in rows.get(key, ()) if begin < n < end]
            if len(inside) == 1 and first < inside[0] < last:
                info["start_to_"+key+"_ms"] = round((inside[0]-first)/1e6, 3)
        result[name] = info
    return result


def app_display_times(mem):
    # ActivityTaskManager measures activity launch. It cannot establish
    # when the touch arrived or when the final pixels reached the guest.
    records = {}
    for uid, pid, seq, priority, msg in text_entries(mem, b"ActivityTaskManager"):
        if uid != 1000 or priority != 4:
            continue
        match = DISPLAYED.fullmatch(msg)
        if not match or match[1] not in APP_WINDOWS or not (match[2] or match[3]):
            continue
        ms = int(match[2] or 0)*1000 + int(match[3] or 0)
        records.setdefault(seq, set()).add((pid, APP_WINDOWS[match[1]], ms))
    for seq, group in sorted(records.items()):
        if len(group) == 1:
            _, name, ms = next(iter(group))
            yield seq, name, ms


SYNC_FD_ERROR = re.compile(
    rb"init: Vulkan device does not support sufficient external semaphore sync fd features\. "
    rb"exportFromImportedHandleTypes 0x[0-9a-f]+ \(needed 0x10\) "
    rb"compatibleHandleTypes 0x[0-9a-f]+ \(needed 0x10\) "
    rb"externalSemaphoreFeatures 0x[0-9a-f]+ \(needed 0x3\) ?(?:, bailing)?")
RE_ABORT = b"Could not initialize Vulkan RenderEngine!"


def renderer_faults(mem):
    # A capability check can legitimately fail during backend selection.
    # Only associate it with an abort in the same system process, in order.
    errors = {}
    aborts = set()
    for uid, pid, seq, priority, msg in text_entries(mem, b"RenderEngine"):
        if uid != 1000:
            continue
        if priority == 6 and SYNC_FD_ERROR.fullmatch(msg):
            errors[pid] = min(seq, errors.get(pid, seq))
        if priority == 7 and msg == RE_ABORT:
            aborts.add((pid, seq))
    for pid, seq in aborts:
        if errors.get(pid, seq) < seq:
            yield "Vulkan RenderEngine initialization aborted after missing SYNC_FD support"
        else:
            yield "Vulkan RenderEngine initialization aborted"


def check_exit(mem):
    # The earlier observer stops when Home appears. Check the retained guest
    # records again after input tests, before the temporary RAM file is removed.
    faults = set(native_faults(mem))
    faults.update(renderer_faults(mem))
    for uid, pid, name in sorted(set(native_crash_processes(mem))):
        print(f"VM native crash process uid={uid} pid={pid} name={ascii(name.decode(errors='replace'))}")
    faults.update(java_faults(mem))
    for seq, name, ms in app_display_times(mem):
        print(f"VM retained activity display {name} {ms}ms sequence {seq}")
    counts = drm_counts(mem)
    print("VM retained DRM error counts", ", ".join(f"{k}={v}" for k, v in counts.items()))
    for label, n in counts.items():
        if n >= 3 or (label == "composition cleanup" and n):
            faults.add("DRM repeatedly rejected the client layer" if label == "client layer"
                       else f"DRM {label} errors ({n})")
    if not faults and not any(uid == 1000 for uid, *_ in text_entries(mem, b"ActivityManager")):
        print("No retained ActivityManager records for VM exit scan")
        return 2
    for name in sorted(faults):
        print("VM runtime failure: " + name)
    print("VM exit scan finished")
    return int(bool(faults))


def records(mem, tags=None):
    seen = set()
    for tag in TAGS if tags is None else tags:
        for _, pid, seq, _, msg in text_entries(mem, tag):
            if (seq, pid) in seen:
                continue
            if tag == b"DEBUG":
                if msg.startswith(b"Abort message: 'Could not initialize Vulkan RenderEngine!'"):
                    msg = b"Vulkan RenderEngine initialization aborted"
                elif (msg.lstrip().startswith(b"#00 pc ") and
                      b"/vendor/bin/hw/android.hardware.composer.hwc3-service.drm " in msg and
                      b"android::HwcDisplay::GetDisplayBoundsMm()" in msg):
                    msg = b"Hardware composer fault in GetDisplayBoundsMm"
                elif (msg.lstrip().startswith(b"#01 pc ") and
                      b"/vendor/lib64/hw/vulkan.pastel.so " in msg):
                    msg = b"SwiftShader Vulkan driver in crash stack at frame 1"
                else:
                    continue
            elif tag == b"RenderEngine":
                if SYNC_FD_ERROR.fullmatch(msg):
                    msg = b"Vulkan external semaphore SYNC_FD support insufficient"
                elif msg not in (b"init: Could not find any physical devices, bailing", RE_ABORT):
                    continue
            elif tag == b"ArtService" and b"Dexopt result" in msg:
                msg = b" ".join(re.findall(rb"(?:packageName|actualCompilerFilter|status|dex2oatWallTimeMillis)\s*=\s*[\w.]+", msg))
            elif tag == b"WindowManager" and msg.startswith(b"Timeout waiting for drawn: undrawn="):
                if b" u0 NotificationShade}" not in msg:
                    continue
            elif tag == b"PowerManagerService":
                if not msg.startswith((b"Going to sleep due to timeout ", b"Waking up from Asleep ")):
                    continue
            elif tag != b"J72tHome" and not FILTER.search(msg) and b"dexopt" not in msg.lower() and b"UpdatePackagesIfNeeded" not in msg:
                continue
            seen.add((seq, pid))
            # Some Home process crashes wrap the actual exception in a cause.
            limit = 180
            if (tag == b"AndroidRuntime" and b"FATAL EXCEPTION" in msg
                    and b"Process: com.sec.android.app.launcher," in msg):
                limit = 4068
            yield seq, pid, tag.decode(), ascii(msg.decode(errors="replace")[:limit])


if __name__ == "__main__":
    scan = sys.argv[1:2] in (["--check-exit"], ["--failed-boot"])
    if len(sys.argv) != 2 + int(scan):
        sys.exit("Usage: read-vm-logd.py [--check-exit|--failed-boot] RAM")
    path = Path(sys.argv[-1]).resolve()
    regular = path.parent == Path("/dev/shm") and path.name.startswith("j72-ram-")
    staged = (path.name == "ram" and path.parent.parent == Path("/dev/shm")
              and re.fullmatch(r"j72t-staged-[A-Za-z0-9]{8}", path.parent.name)
              and path.parent.stat().st_uid == os.getuid() and not path.parent.stat().st_mode & 0o077)
    if (not (staged or (regular and not scan))
            or not path.is_file() or path.stat().st_uid != os.getuid()
            or path.stat().st_size != 2 << 30):
        sys.exit("Expected the current user's 2 GiB J72t VM memory file")
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mem:
        if scan:
            if native_find is not None:
                print("VM native log marker search exit scan", flush=True)
            if sys.argv[1] == "--failed-boot":
                if os.getenv("J72T_VM_DISPLAY_CYCLE") == "1":
                    for delay in camera_gesture_intervals(mem):
                        print(f"Android measured a camera double press at {delay} ms")
                phase = last_display_event(mem)
                if phase:
                    print("Last retained DisplayManagerService phase 100 event:", phase)
            sys.exit(check_exit(mem))
        for entry in sorted(records(mem)):
            print(*entry)
