"""Confirm early sensor registration and ARM64 APEX preopt on a stopped J72t guest."""
import argparse
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
pre = runpy.run_path(str(HERE / "h4-apex-preopt.py"))
ui = runpy.run_path(str(HERE / "check-h4-systemui.py"))
nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
check = pre["check"]


def registration(kernel, server):
    instance = b" Found android.hardware.sensors.ISensors/default in device VINTF manifest."
    prefix = b"servicemanager: Caller(pid="
    started = re.findall(rb"started service 'vendor.sensors-hal-j72s' has pid ([1-9][0-9]*)", kernel)
    check(len(started) == 1 and int(started[0]) < 4194304, "Expected one sensor service start")
    pid = started[0]
    markers = (b"processing action (early-fs) from (/vendor/etc/init/android.hardware.sensors-service.j72s.rc:",
               b"started service 'vendor.sensors-hal-j72s' has pid " + pid,
               b"starting service 'zygote'...",
               prefix + pid + b",uid=1000,sid=u:r:hal_sensors_j72s:s0)" + instance,
               prefix + str(server).encode() + b",uid=1000,sid=u:r:system_server:s0)" + instance)
    offsets = [kernel.find(m) for m in markers]
    check(min(offsets) >= 0 and offsets == sorted(offsets), "Missing or unordered sensor HAL records")
    check(b"Since 'android.hardware.sensors.ISensors/default' could not be found" not in kernel
          and b"Service 'vendor.sensors-hal-j72s' (pid " not in kernel, "Late or failed sensor registration")
    return int(pid)


def accepted(server, artd, results):
    expected = {path.encode(): (pre["OAT"] + pre["encoded"](path) + ".odex").encode()
                for path in pre["locations"]()}
    accepted_paths = {}
    for uid, pid, seq, level, msg in set(artd):
        if uid != 1082:
            continue
        if msg.startswith(b"Running dex2oat: ") and b"--zip-location=/apex/" in msg:
            raise ValueError("APEX APK recompiled during startup")
        match = re.fullmatch(rb"GetBestInfo: odex next to the dex file \(([^)]+)\) "
                             rb"is kOatUpToDate with filter 'verify' executable 'false'", msg)
        if match and match[1] in expected.values() and level == 4:
            accepted_paths.setdefault(match[1], set()).add((pid, seq))
    check(set(accepted_paths) == set(expected.values()), "Incomplete ARM64 preopt evidence")
    check(all(len(v) == 1 for v in accepted_paths.values()) and
          len({pid for rows in accepted_paths.values() for pid, _ in rows}) == 1, "Conflicting ART writers")
    confirmed = {}
    for uid, pid, seq, level, msg in set(results):
        if (uid, pid) != (1000, server):
            continue
        found = re.search(rb"\{dexContainerFile=(/apex/[^,]+), ", msg)
        if not found or found[1] not in expected:
            continue
        path = found[1]
        check(level == 4 and msg.startswith(b"Dexopt result: ") and
              b"primaryAbi=true, abi=arm64-v8a, actualCompilerFilter=verify, status=SKIPPED, "
              b"dex2oatWallTimeMillis=0, dex2oatCpuTimeMillis=0," in msg,
              "Unexpected package result for " + path.decode())
        check(next(iter(accepted_paths[expected[path]]))[1] < seq, "Unordered ART evidence")
        confirmed[path] = seq
    check(set(confirmed) == set(expected), "Missing package results")
    return len(confirmed)


RESULT_PREFIX = b"\x04ArtService\0Dexopt result: "
DEX_TIME = b"\x04dex2oat64\0dex2oat took "
DEX_EXIT = b"\x04artd\0dex2oat returned code 0\0"
ART_SKIP = b"\x04artd\0Should not recompile\0"


def adjacent_art_skip(mem, start, fields, after):
    """Require the same artd worker to bracket this system_server result."""
    header = ui["decoder"]["HEADER"]
    stop = start-header.size
    prefix = b"\x04artd\0GetBestInfo: odex next to the dex file ("
    begin = mem.rfind(prefix, max(start//16384*16384+header.size, stop-512), stop)
    if begin < 0 or after[0] != 1082 or after[3] != fields[3]+1:
        return False
    before = header.unpack_from(mem, begin-header.size)
    delta = (after[4]-before[4])*10**9+after[5]-before[5]
    return (before[:3] == after[:3] and before[3]+1 == fields[3]
            and before[5] < 10**9 and 0 <= delta <= 200000000
            and (before[4], before[5]) <= (fields[4], fields[5])
            and before[6] == stop-begin and mem[stop-1] == 0
            and b"\0" not in mem[begin+len(prefix):stop-1]
            and mem[begin:stop].endswith(
                b".odex) is kOatUpToDate with filter 'verify' executable 'false'\0"))


def preceding_dex_time(mem, start, fields, daemon):
    """A dexopt result can land between the compiler timing and its daemon exit."""
    header = ui["decoder"]["HEADER"]
    end = start-header.size
    low = max(start//16384*16384+header.size, end-512)
    pos = mem.rfind(DEX_TIME, low, end)
    if pos < 0:
        return False
    uid, pid, tid, seq, sec, ns, length = header.unpack_from(mem, pos-header.size)
    return (uid == 1082 and 0 < pid == tid < 4194304 and pid != daemon
            and seq+1 == fields[3] and ns < 10**9 and 80 < length == end-pos <= 512
            and 0 <= (fields[4]-sec)*10**9+fields[5]-ns <= 200000000
            and mem[end-1] == 0 and b"\0" not in mem[pos+len(DEX_TIME):end-1])


def final_art_tail(mem, start, fields, first):
    """The final ART entry can be followed by system startup in logd's main buffer."""
    header = ui["decoder"]["HEADER"]
    uid, server, worker, seq, _, ns, size = fields
    tail = size-len(first)
    if (uid != 1000 or not 0 < server < 4194304 or not 0 < worker < 4194304
            or not 2 < seq < 1 << 48 or ns >= 10**9 or not 0 < tail < size <= 640
            or not (RESULT_PREFIX.startswith(first) or first.startswith(RESULT_PREFIX))):
        return None
    # Demand the ODEX verdict and skip from the same artd thread just before
    # the result. Use their exact path to constrain the noncontiguous tail.
    stop = start-header.size
    skip = stop-len(ART_SKIP)-header.size
    prefix = b"\x04artd\0GetBestInfo: odex next to the dex file ("
    low = start//16384*16384
    if skip <= low+header.size or mem[skip+header.size:stop] != ART_SKIP:
        return None
    # A second system_server worker can finish an unrelated system APK
    # between the daemon's verdict and its skip. Account for that slot
    # only with the entire intervening record on this same page.
    decision = header.unpack_from(mem, skip)
    verdict_end = skip
    sibling = None
    if previous_art_result(mem, skip, server, decision):
        pos = mem.rfind(RESULT_PREFIX, max(low+header.size, skip-640), skip)
        if pos < 0:
            return None
        verdict_end = pos-header.size
        sibling = header.unpack_from(mem, verdict_end)
        if (sibling[2] in (server, worker) or not re.fullmatch(
                rb"\[packageName = [a-zA-Z0-9_.]+\] DexContainerFileDexoptResult\{"
                rb"dexContainerFile=/system/(?:priv-)?app/([A-Za-z0-9_]+?)/\1\.apk, "
                rb"primaryAbi=true, abi=arm64-v8a, actualCompilerFilter=verify, status=SKIPPED, "
                rb"dex2oatWallTimeMillis=0, dex2oatCpuTimeMillis=0, sizeBytes=0, "
                rb"sizeBeforeBytes=0, extendedStatusFlags=\[\]\}\0", mem[pos+len(RESULT_PREFIX):skip])):
            return None
    begin = mem.rfind(prefix, max(low+header.size, verdict_end-512), verdict_end)
    if begin < 0:
        return None
    anchor = begin-header.size
    before = mem[anchor:start+len(first)]
    info = header.unpack_from(mem, anchor)
    def stamp(row):
        return row[4]*10**9 + row[5]
    if (info[0] != 1082 or not 0 < info[1] < 4194304 or not 0 < info[2] < 4194304
            or info[:3] != decision[:3] or (info[3], decision[3]) != (seq-2-int(sibling is not None), seq-1)
            or (sibling is not None and not stamp(info) <= stamp(sibling) <= stamp(decision))
            or info[5] >= 10**9 or decision[5] >= 10**9
            or not stamp(info) <= stamp(decision) <= stamp(fields)
            or info[6] != verdict_end-begin or decision[6] != len(ART_SKIP)
            or header.unpack_from(mem, stop) != fields):
        return None
    expected = {prefix + (pre["OAT"] + pre["encoded"](path) + ".odex").encode()
                + b") is kOatUpToDate with filter 'verify' executable 'false'\0": path.encode()
                for path in pre["locations"]()}
    path = expected.get(bytes(mem[begin:verdict_end]))
    if not path:
        return None
    # logd sequence numbers are global across buffers. Match three complete
    # adjacent messages from this server's main thread, in order, on one page.
    markers = (b"\x04HidlServiceManagement\0Trying to get transport of android.hardware.oemlock@1.0::"
               b"IOemLock/default without hwservicemanager\0",
               b"\x03ConnectivityModuleConnector\0Network stack init\0",
               b"\x03NetworkStackClient\0Network stack init\0")
    def after_gc(pos, previous):
        if pos+header.size > len(mem):
            return pos, previous
        gc = header.unpack_from(mem, pos)
        if (gc[:2] == (1000, server) and 0 < gc[2] < 4194304 and gc[2] != server
                and previous[3] < gc[3] < seq+128 and gc[5] < 10**9
                and stamp(previous) <= stamp(gc) <= stamp(info)+200000000 and 100 < gc[6] < 400):
            end = pos + header.size + gc[6]
            if re.fullmatch(rb"\x04system_server\0Background concurrent mark compact GC freed "
                            rb"[0-9]+[KM]?B AllocSpace bytes, [0-9]+\([0-9]+[KM]?B\) LOS objects, "
                            rb"[0-9]+% free, [0-9]+[KM]?B/[0-9]+[KM]?B, paused [0-9.,ums]+ "
                            rb"total [0-9]+(?:\.[0-9]+)?ms\0", mem[pos+header.size:end]):
                return end, gc
        return pos, previous

    matches = []
    for page in range(0, len(mem)-tail-header.size, 16384):
        if page == low or mem[page+tail-1] != 0:
            continue
        pos, prev = page+tail, fields
        # One known GC or graphics log may interleave. Neither is an ART
        # verdict. Keep all three main-thread anchors and the same clock bound.
        gc = header.unpack_from(mem, pos)
        warning = b"\x05HWUI\0Image decoding logging dropped!\0"
        pos, prev = after_gc(pos, fields)
        if (pos == page+tail and gc[0] == 1003 and 0 < gc[1] < 4194304 and 0 < gc[2] < 4194304
              and gc[1] not in (server, info[1]) and gc[2] != gc[1]
              and seq < gc[3] < seq+128 and gc[5] < 10**9
              and stamp(fields) <= stamp(gc) <= stamp(info)+200000000
              and gc[6] == len(warning)
              and mem[pos+header.size:pos+header.size+len(warning)] == warning):
            pos, prev = pos+header.size+len(warning), gc
        for index, marker in enumerate(markers):
            # On a busy boot a system_server GC can also finish between
            # the OEM lock lookup and the first network startup record.
            # Still require one interruption at most and all three anchors.
            if index == 1 and pos == page+tail+header.size+len(markers[0]):
                pos, prev = after_gc(pos, prev)
            end = pos+header.size+len(marker)
            if end > len(mem) or mem[pos+header.size:end] != marker:
                break
            nxt = header.unpack_from(mem, pos)
            if (nxt[:3] != (1000, server, server) or nxt[6] != len(marker)
                    or not prev[3] < nxt[3] <= seq+128 or nxt[5] >= 10**9
                    or not stamp(prev) <= stamp(nxt) <= stamp(info)+200000000):
                break
            pos, prev = end, nxt
        else:
            matches.append((page, mem[page:pos]))
    if len(matches) != 1:
        return None
    page, fragment = matches[0]
    payload = first+fragment[:tail]
    if (before != mem[anchor:start+len(first)] or fragment != mem[page:page+len(fragment)]
            or not payload.startswith(RESULT_PREFIX + b"[packageName = ")
            or not payload.endswith(b"}\0") or payload.count(b"\0") != 2
            or b"] DexContainerFileDexoptResult{dexContainerFile="+path+b", primaryAbi=" not in payload):
        return None
    return payload


def art_continuation(mem, start, fields, *, split_prefix=False):
    """Require unique adjacent ART evidence before crossing a guest page."""
    header = ui["decoder"]["HEADER"]
    uid, _, _, seq, sec, ns, length = fields
    cut = 16384 - start % 16384
    first = mem[start:start+cut]
    if not (uid == 1000 and cut < length <= 640 and
            (first.startswith(RESULT_PREFIX) or (split_prefix and RESULT_PREFIX.startswith(first)))):
        return None
    tail = length - cut
    hits = []
    for page in range(0, len(mem) - tail - header.size, 16384):
        if page == start - start % 16384:
            continue
        following = header.unpack_from(mem, page+tail)
        u, pid, tid, n, s, nanos, size = following
        sibling = u == 1000 and pid == fields[1]
        if ((u != 1082 and not sibling) or not 0 < pid < 4194304 or not 0 < tid < 4194304 or n != seq + 1 or
                nanos >= 10**9 or not 0 <= (s-sec)*10**9+nanos-ns <= 200000000 or
                not (80 < size <= 512 or size in (len(DEX_EXIT), len(ART_SKIP)))):
            continue
        body = page + tail + header.size
        data = mem[body:body+size]
        # The following record can also describe a resource-only package.
        # It anchors the page boundary and never counts as an accepted ODEX.
        adjacent = (data.startswith(b"\x04artd\0GetBestInfo: odex next to the dex file (")
                    or data == (b"\x04artd\0GetBestInfo: /apex/com.android.permission/priv-app/"
                                b"SafetyCenterResources@BP2A.250605.031.A2/"
                                b"SafetyCenterResources.apk has no usable artifacts\0"))
        end = body+size
        # A concurrent compilation can interleave with the verification
        # results. Require BOTH its timing record and artd's exit status.
        if sibling:
            # Parallel system_server workers may post consecutive dexopt
            # results. The second record must be complete in this page.
            adjacent = (data.startswith(b"\x04ArtService\0Dexopt result: [packageName = ")
                        and b"] DexContainerFileDexoptResult{dexContainerFile=/" in data
                        and b"primaryAbi=true, abi=arm64-v8a," in data
                        and mem[page+tail-1:page+tail] == b"\0")
        elif size == len(DEX_EXIT):
            adjacent = data == DEX_EXIT and preceding_dex_time(mem, start, fields, pid)
        elif size == len(ART_SKIP):
            adjacent = data == ART_SKIP and adjacent_art_skip(mem, start, fields, following)
        elif (pid == tid and data.startswith(DEX_TIME) and
                end+header.size <= len(mem)):
            user, proc, thread, order, sec2, ns2, length2 = header.unpack_from(mem, end)
            last = end + header.size + length2
            if (user == 1082 and 0 < proc < 4194304 and proc != pid and 0 < thread < 4194304
                    and order == n+1 and ns2 < 10**9 and 0 <= (sec2-s)*10**9+ns2-nanos <= 200000000
                    and mem[end+header.size:last] == DEX_EXIT and length2 == len(DEX_EXIT)):
                adjacent, end = True, last
        if (len(data) == size and adjacent and data.endswith(b"\0") and
                (not split_prefix or (first+mem[page:page+tail]).startswith(RESULT_PREFIX)) and
                b"\0" not in data.split(b"\0", 1)[1][:-1]):
            hits.append((page, mem[page:end]))
    # A final result can split in its tag too. Require the same complete
    # ODEX, skip and startup anchors and check the APEX path after joining.
    if not hits:
        return final_art_tail(mem, start, fields, first)
    if len(hits) != 1:
        return None
    page, fragment = hits[0]
    if mem[page:page+len(fragment)] == fragment and first == mem[start:start+cut]:
        return first + fragment[:tail]
    return None


def split_result_prefixes(mem, server):
    """Recover split ArtService tags from the intact header and adjacent log records."""
    header = ui["decoder"]["HEADER"]
    for edge in range(16384, len(mem)+1, 16384):
        pos = mem.rfind(b"\x04", edge-len(RESULT_PREFIX)+1, edge)
        if pos < 0 or not RESULT_PREFIX.startswith(mem[pos:edge]):
            continue
        fields = header.unpack_from(mem, pos-header.size)
        uid, pid, tid, seq, sec, ns, length = fields
        if ((uid, pid) != (1000, server) or not 0 < tid < 4194304 or not 0 < seq < 1 << 48
                or not sec or ns >= 10**9 or not 80 < length <= 640):
            continue
        data = art_continuation(mem, pos, fields, split_prefix=True)
        if (data and data.endswith(b"\0") and b"\0" not in data[len(RESULT_PREFIX):-1]
                and header.unpack_from(mem, pos-header.size) == fields):
            yield uid, pid, seq, data[0], data[len(b"\x04ArtService\0"):-1]


def previous_art_result(mem, stop, server, record):
    """Anchor short daemon header fragments to the system server's preceding record."""
    header = ui["decoder"]["HEADER"]
    begin = mem.rfind(RESULT_PREFIX, stop-640, stop)
    if server is None or begin < header.size:
        return False
    fields = header.unpack_from(mem, begin-header.size)
    uid, pid, tid, seq, sec, ns, length = fields
    return ((uid, pid) == (1000, server) and 0 < tid < 4194304 and 0 < seq == record[3]-1
            and ns < 10**9 and 0 <= (record[4]-sec)*10**9 + record[5]-ns <= 200000000
            and 80 < length == stop-begin <= 640 and mem[stop-1] == 0
            and b"\0" not in mem[begin+len(RESULT_PREFIX):stop-1]
            and b"] DexContainerFileDexoptResult{dexContainerFile=/" in mem[begin:stop]
            and header.unpack_from(mem, begin-header.size) == fields)


def paired_daemon_results(mem, stop, fields, following):
    """Two threads can report two ODEX states then both skip decisions in reverse order."""
    header = ui["decoder"]["HEADER"]
    prefix = b"\x04artd\0GetBestInfo: odex next to the dex file ("
    end = b"\x04artd\0Should not recompile\0"
    begin = mem.rfind(prefix, stop-512, stop)
    limit = following + header.size + len(end)
    if (begin < header.size or limit > len(mem) or (limit-1)//16384 != following//16384
            or mem[following+header.size:limit] != end):
        return False
    first = header.unpack_from(mem, begin-header.size)
    last = header.unpack_from(mem, following)
    def ns(f):
        return f[4]*10**9 + f[5]

    return (first[:2] == fields[:2] and 0 < first[2] < 4194304 and first[2] != fields[2]
            and first[3]+1 == fields[3] and first[5] < 10**9 and first[6] == stop-begin
            and mem[stop-1] == 0 and b"\0" not in mem[begin+len(prefix):stop-1]
            and last[:3] == first[:3] and last[3] == fields[3]+2 and last[5] < 10**9
            and last[6] == len(end) and ns(first) <= ns(fields) <= ns(last) <= ns(first)+200000000)


def preceding_server_gc(mem, start, fields, server):
    """Identify a complete same-boot GC immediately before a split ART message."""
    header = ui["decoder"]["HEADER"]
    end = start - header.size
    prefix = b"\x04system_server\0Background concurrent mark compact GC freed "
    pos = mem.rfind(prefix, max(header.size, end-512), end)
    if pos < header.size or (pos-header.size)//16384 != start//16384:
        return False
    uid, pid, tid, seq, s, n, length = header.unpack_from(mem, pos-header.size)
    return ((uid, pid) == (1000, server) and 0 < tid < 4194304 and 0 < seq == fields[3]-1
            and n < 10**9 and 0 <= (fields[4]-s)*10**9+fields[5]-n <= 200000000
            and length == end-pos and mem[end-1] == 0 and mem[pos:end].count(b"\0") == 2)


def interleaved_artd(mem, start, fields, server):
    """Require both neighbors and an unbroken ART sequence up to the original thread."""
    header = ui["decoder"]["HEADER"]
    uid, daemon, thread, seq, sec, ns, length = fields
    edge = (start // 16384 + 1) * 16384
    first = mem[start:edge]
    tail = length-len(first)
    after_gc = preceding_server_gc(mem, start, fields, server)
    if (not 0 < tail < 512 or uid != 1082 or not 0 < seq < 1 << 48
            or not 0 < daemon < 4194304 or not 0 < thread < 4194304
            or not sec or ns >= 10**9 or not first.startswith(b"\x04artd\0GetBestInfo: odex next to ")
            or not (after_gc or previous_art_result(mem, start-header.size, server, fields)
                    or preceding_dex_time(mem, start, fields, daemon))):
        return
    paths = {(b"\x04artd\0GetBestInfo: odex next to the dex file (" +
              (pre["OAT"] + pre["encoded"](path) + ".odex").encode() +
              b") is kOatUpToDate with filter 'verify' executable 'false'\0"): path.encode()
             for path in pre["locations"]()} if after_gc else {}
    hits = []
    for page in range(0, len(mem)-16383, 16384):
        pos = page + tail
        if page == edge-16384 or mem[pos-1] != 0:
            continue
        last = 0
        verify_result = False
        for delta in range(1, 11 if after_gc else 5):
            if pos + header.size > page + 16384:
                break
            u, pid, tid, order, s, n, size = header.unpack_from(mem, pos)
            pos += header.size
            elapsed = (s-sec)*10**9+n-ns
            if (order != seq+delta or not 0 < tid < 4194304
                    or n >= 10**9 or not last <= elapsed <= 200000000
                    or not 7 <= size <= 4068 or pos+size > page+16384):
                break
            last = elapsed
            body = mem[pos:pos+size]
            pos += size
            if after_gc and (u, pid) == (1000, server):
                if (not body.startswith(RESULT_PREFIX) or body.count(b"\0") != 2 or not body.endswith(b"}\0")
                        or b"status=SKIPPED, dex2oatWallTimeMillis=0, dex2oatCpuTimeMillis=0," not in body):
                    break
                if verify_result:
                    path = paths.get(bytes(first + mem[page:page+tail]))
                    if path and b"{dexContainerFile=" + path + b", primaryAbi=true, abi=arm64-v8a," in body:
                        hits.append((page, mem[page:pos]))
                    break
                continue
            if (u, pid) != (1082, daemon) or verify_result:
                break
            if tid == thread:
                if delta > 1 and body == ART_SKIP:
                    if after_gc:
                        verify_result = True
                        continue
                    hits.append((page, mem[page:pos]))
                break
            if after_gc and body == b"\x04artd\0Should not recompile: current filter is better\0":
                continue
            if (not body.startswith((b"\x04artd\0Running dex2oat: ", b"\x04artd\0GetBestInfo: ",
                                     DEX_EXIT, b"\x04artd\0Should not recompile\0"))
                    or not body.endswith(b"\0") or body.count(b"\0") != 2):
                break
    if len(hits) == 1:
        page, fragment = hits[0]
        data = first + fragment[:tail]
        if ((not after_gc or preceding_server_gc(mem, start, fields, server))
                and mem[start:edge] == first and header.unpack_from(mem, start-header.size) == fields
                and mem[page:page+len(fragment)] == fragment and b"\0" not in data[6:-1]):
            return data


def first_daemon_verdict(mem, server):
    """First daemon worker header split six bytes into a new log page.

    Require the entire daemon registration immediately before the split,
    and a complete burst of three parallel workers and their results after
    it. No substituted bytes, even for the split UID and PID.
    """
    if not server:
        return
    header = ui["decoder"]["HEADER"]
    prefix = b"\x04artd\0GetBestInfo: odex next to the dex file ("
    suffix = b") is kOatUpToDate with filter 'verify' executable 'false'\0"
    paths = {prefix + (pre["OAT"] + pre["encoded"](p) + ".odex").encode() + suffix:
             p.encode() for p in pre["locations"]()}
    markers = (b"\x04artd\0Starting artd\0",
               b"\x04AidlLazyServiceRegistrar\0Registering service artd\0",
               b"\x04AidlLazyServiceRegistrar\0Process has 1 (of 1 available) client(s) "
               b"in use after notification artd has clients: 1\0",
               b"\x04RolesPersistenceImpl\0roles.xml not found\0")
    size = sum(len(x)+header.size for x in markers)+6
    heads, tails = [], []
    for edge in range(0, len(mem), PAGE):
        end = edge+PAGE
        if mem[end-6-len(markers[-1]):end-6] == markers[-1]:
            heads.append(end-size)
        off = edge+header.size-6
        if mem[off:off+len(prefix)] == prefix:
            tails.append(edge)
    if len(heads) != 1 or len(tails) != 1 or heads[0]//PAGE == tails[0]//PAGE:
        return
    start, page = heads[0], tails[0]
    first = mem[start:start+size]
    last = mem[page:page+PAGE]
    data = bytes(first + last)
    pos, prev = 0, 0
    rows = []
    for i in range(13):
        uid, pid, tid, seq, sec, ns, n = header.unpack_from(data, pos)
        pos += header.size
        stamp = sec*10**9+ns
        if (not 0 < tid < 4194304 or not 0 < pid < 4194304 or not 0 < seq < 1 << 48
                or ns >= 10**9 or not 0 < n <= 640 or stamp < prev):
            return
        if i == 0:
            daemon, base, origin = pid, seq, stamp
        if seq != base+i+int(i >= 4) or stamp-origin > 200000000:
            return
        body = data[pos:pos+n]
        pos += n
        if not body.endswith(b"\0") or body.count(b"\0") != 2:
            return
        if i in (3, 9, 11, 12):
            if (uid, pid) != (1000, server):
                return
        elif (uid, pid) != (1082, daemon):
            return
        if i < 4 and (body != markers[i] or (i < 3 and tid != daemon)):
            return
        rows.append((tid, body))
        prev = stamp
    workers = rows[4:7]
    if (len({tid for tid, _ in workers}) != 3 or daemon in {tid for tid, _ in workers}
            or workers[0][1] not in paths or workers[1][1] not in paths
            or not workers[2][1].startswith(prefix) or not workers[2][1].endswith(suffix)):
        return
    for worker, skip, result in ((4, 10, 12), (5, 8, 9), (6, 7, 11)):
        tid, verdict = rows[worker]
        report = rows[result][1]
        path = paths.get(verdict)
        if path is None:
            match = re.fullmatch(rb"(/system/priv-app/([a-zA-Z0-9]+))/oat/arm64/\2[.]odex",
                                 verdict[len(prefix):-len(suffix)])
            if not match:
                return
            path = match[1] + b"/" + match[2] + b".apk"
        if (rows[skip] != (tid, ART_SKIP) or not report.startswith(RESULT_PREFIX)
                or b"{dexContainerFile=" + path + b", " not in report):
            return
    if first == mem[start:start+size] and last[:pos-size] == mem[page:page+pos-size]:
        yield 1082, daemon, base+5, 4, workers[0][1][6:-1]


def split_artd(mem, server=None):
    """Rejoin a page-split GetBestInfo only with its adjacent same-thread follow-up."""
    header = ui["decoder"]["HEADER"]
    prefix = b"\x04artd\0GetBestInfo: odex next to the dex file ("
    after = b"\x04artd\0Should not recompile\0"
    size = 16384
    yield from first_daemon_verdict(mem, server)
    # The tag itself can straddle pages. Start with the intact next entry
    # rather than relying on a contiguous tag for the first entry.
    followers = {}
    for pos in ui["decoder"]["literal_offsets"](mem, after, header.size):
        start = pos - header.size
        tail = start % size
        if not 0 < tail < 512 or pos + len(after) > len(mem):
            continue
        uid, pid, tid, seq, sec, ns, length = header.unpack_from(mem, start)
        if (uid == 1082 and 0 < pid < 4194304 and 0 < tid < 4194304 and
                1 < seq < 1 << 48 and ns < 10**9 and length == len(after)):
            frag = mem[start-tail:pos+length]
            followers.setdefault((pid, tid, seq-1), []).append((start-tail, tail, sec, ns, frag))
            # A page break inside the preceding header can leave the whole
            # ODEX message in this page. Match its exact size and both IDs.
            offset = frag.find(prefix, 0, tail)
            if not 0 < offset <= header.size-4:
                continue
            payload = frag[offset:tail]
            if not (payload.endswith(b"\0") and b"\0" not in payload[6:-1] and len(payload) <= 512):
                continue
            cut = header.size-offset
            hits = []
            for edge in range(size, len(mem)+1, size):
                if edge-size == start-tail:
                    continue
                part = mem[edge-cut:edge]
                record = header.unpack(part + frag[:offset])
                if (record[:4] == (1082, pid, tid, seq-1) and record[6] == len(payload)
                        and record[5] < 10**9 and 0 <= (sec-record[4])*10**9+ns-record[5] <= 200000000
                        and (offset <= 10 or previous_art_result(mem, edge-cut, server, record)
                             or (cut >= 12 and paired_daemon_results(
                                 mem, edge-cut, record, pos+length)))):
                    hits.append((edge, part))
            if len(hits) == 1 and mem[start-tail:pos+length] == frag:
                edge, part = hits[0]
                if mem[edge-cut:edge] == part:
                    yield uid, pid, seq-1, 4, payload[6:-1]
    for boundary in range(size, len(mem)+1, size):
        # Match even a one-byte prefix at the end of the first page.
        window = mem[boundary-512:boundary]
        idx = window.rfind(b"\x04")
        if idx < 0:
            continue
        cut = len(window) - idx
        if not window[idx:].startswith(prefix[:cut]):
            continue
        start = boundary - cut
        cursor = start - header.size
        fields = header.unpack_from(mem, cursor)
        uid, pid, tid, seq, sec, ns, length = fields
        if not (uid == 1082 and cut < length <= 512 and ns < 10**9):
            continue
        hits = followers.get((pid, tid, seq), ())
        if not hits:
            data = interleaved_artd(mem, start, fields, server)
            if data:
                yield uid, pid, seq, data[0], data[6:-1]
            continue
        if len(hits) != 1:
            continue
        page, tail, seconds, nanos, fragment = hits[0]
        if (page == boundary-size or tail+cut != length or
                not 0 <= (seconds-sec)*10**9+nanos-ns <= 200000000):
            continue
        data = window[-cut:] + fragment[:tail]
        if (data.startswith(prefix) and data.endswith(b"\0") and b"\0" not in data[6:-1]
                and mem[cursor:boundary] == header.pack(*fields) + window[-cut:]
                and mem[page:page+len(fragment)] == fragment):
            yield uid, pid, seq, data[0], data[6:-1]


def artd_entries(mem, server=None):
    entries = ui["decoder"]["text_entries"](mem, b"artd")
    # The same decoded log can remain in more than one page. Collapse
    # only exact copies including level and payload. Continue to reject
    # different results under the same writer and sequence number.
    recovered = {}
    for row in split_artd(mem, server):
        check(recovered.setdefault(row[:3], row) == row, "Conflicting split ART records")
    # Ignore a contiguous misread of the same header only when the page
    # boundary and the complete following record were independently checked.
    yield from (row for row in entries if row[:3] not in recovered)
    yield from recovered.values()


def split_result_headers(mem, server):
    """Join a split logd header only between two matching ART daemon entries."""
    decoder = ui["decoder"]
    header = decoder["HEADER"]
    tag = b"\x04ArtService\0"
    skipped = b"\x04artd\0Should not recompile\0"
    prefix = b"\x04artd\0GetBestInfo: odex next to the dex file ("
    expected = {path.encode(): (pre["OAT"] + pre["encoded"](path) + ".odex").encode()
                for path in pre["locations"]()}
    for pos in decoder["literal_offsets"](mem, tag + b"Dexopt result: ", 0):
        # UID, PID and TID must precede the split. The complete timestamp
        # and length must follow it, along with the entire result payload.
        tail = pos % 16384
        cut = header.size - tail
        if not 12 <= cut <= 20:
            continue
        length = int.from_bytes(mem[pos-2:pos], "little")
        end = pos + length
        if not 80 < length <= 640 or end+header.size > len(mem):
            continue
        payload = mem[pos:end]
        path = re.search(rb"\{dexContainerFile=(/apex/[^,]+), ", payload)
        if (not path or path[1] not in expected or not payload.endswith(b"\0")
                or b"\0" in payload[len(tag):-1]):
            continue
        u, daemon, tid, seq, s, ns, size = header.unpack_from(mem, end)
        limit = end + header.size + size
        following = mem[end+header.size:limit]
        if not (u == 1082 and 0 < daemon < 4194304 and 0 < tid < 4194304
                and 3 < seq < 1 << 48 and ns < 10**9 and 80 < size <= 512
                and len(following) == size and following.startswith(prefix)
                and following.endswith(b"\0") and b"\0" not in following[6:-1]):
            continue
        after = mem[pos-tail:limit]
        odex = prefix + expected[path[1]] + b") is kOatUpToDate with filter 'verify' executable 'false'\0"
        hits = []
        for edge in range(16384, len(mem)+1, 16384):
            start = edge-cut-header.size*2-len(skipped)-len(odex)
            if edge-16384 == pos-tail or mem[edge-cut-len(skipped):edge-cut] != skipped:
                continue
            before = mem[start:edge]
            if before[header.size:header.size+len(odex)] != odex:
                continue
            first = header.unpack_from(before)
            second = header.unpack_from(before, header.size+len(odex))
            result = header.unpack(before[-cut:] + after[:tail])
            stamps = [sec*10**9+nano for _, _, _, _, sec, nano, _ in (first, second, result)] + [s*10**9+ns]
            if (first[:2] == (1082, daemon) and 0 < first[2] < 4194304 and first[:3] == second[:3]
                    and first[-1] == len(odex) and second[-1] == len(skipped)
                    and result[:2] == (1000, server) and 0 < result[2] < 4194304
                    and (first[3], second[3], result[3]) == (seq-3, seq-2, seq-1)
                    and all(row[5] < 10**9 for row in (first, second, result))
                    and stamps == sorted(stamps) and stamps[-1]-stamps[0] <= 200000000):
                hits.append((start, before))
        if len(hits) == 1:
            start, before = hits[0]
            if mem[start:start+len(before)] == before and mem[pos-tail:limit] == after:
                yield 1000, server, seq-1, 4, payload[len(tag):-1]


PAGE = 16384
FIRST_BOOT = re.compile(rb"\x04ArtService\0Dexopting [1-9]\d{0,3} packages with reason=first-boot\0")


def compressed_art_pages(mem):
    """Read only complete 16 KiB Zstd frames in the stopped guest. Never write page data."""
    import ctypes as c
    lib = c.CDLL("libzstd.so.1")
    size = c.c_size_t
    lib.ZSTD_getFrameContentSize.argtypes = [c.c_char_p, size]
    lib.ZSTD_getFrameContentSize.restype = c.c_ulonglong
    lib.ZSTD_findFrameCompressedSize.argtypes = [c.c_char_p, size]
    lib.ZSTD_findFrameCompressedSize.restype = size
    lib.ZSTD_decompress.argtypes = [c.c_void_p, size, c.c_char_p, size]
    lib.ZSTD_decompress.restype = size
    out = c.create_string_buffer(PAGE)
    offsets = ui["decoder"]["literal_offsets"](mem, b"\x28\xb5\x2f\xfd", 0)
    for index, pos in enumerate(offsets):
        check(index < 131072, "Excessive Zstd frame candidates")
        prefix = mem[pos:pos+18]
        if lib.ZSTD_getFrameContentSize(prefix, len(prefix)) != PAGE:
            continue
        blob = mem[pos:pos+PAGE]
        n = lib.ZSTD_findFrameCompressedSize(blob, len(blob))
        if not 0 < n <= len(blob) or lib.ZSTD_decompress(out, PAGE, blob, n) != PAGE:
            continue
        if b"\x04artd\0" in out.raw and b"\x04ArtService\0" in out.raw:
            check(mem[pos:pos+n] == blob[:n], "Changing compressed ART page")
            yield out.raw


def recover_art_prefix(mem, server, daemon, pages):
    """Require a complete first-boot log stream up to a matching resident skip record."""
    decoder = ui["decoder"]
    header = decoder["HEADER"]
    chunks = {}
    for data in pages:
        check(len(data) == PAGE, "Short compressed ART page")
        seqs = [row[2] for row in decoder["text_entries"](data, b"artd")
                if row[:2] == (1082, daemon)]
        if not seqs:
            continue
        key = min(seqs)
        check(key not in chunks and len(chunks) < 16, "Ambiguous compressed ART pages")
        chunks[key] = data
    prefix = b"".join(chunks[k] for k in sorted(chunks))
    starts = list(FIRST_BOOT.finditer(prefix))
    check(len(starts) == 1, "Missing or ambiguous first-boot record")
    first = starts[0].start() - header.size
    check(0 <= first < PAGE, "Unexpected first-boot log position")

    # Match an intact live artd skip immediately following the split ODEX
    # decision. Never assume the next physical page is its continuation.
    matches = []
    for pos in decoder["literal_offsets"](mem, ART_SKIP, header.size):
        anchor = pos - header.size
        tail = anchor % PAGE
        if not 0 < tail < 512:
            continue
        end = pos + len(ART_SKIP)
        chunk = mem[anchor-tail:end]
        uid, pid, tid, seq, sec, ns, length = header.unpack_from(chunk, tail)
        if ((uid, pid) != (1082, daemon) or seq <= max(chunks) or length != len(ART_SKIP)
                or not 0 < tid < 4194304 or ns >= 10**9 or not sec):
            continue
        stream = prefix + chunk
        tag = b"\x04artd\0GetBestInfo: odex next to the dex file ("
        begin = stream.rfind(tag, len(prefix)-512, len(prefix))
        if begin < header.size:
            continue
        decision = header.unpack_from(stream, begin-header.size)
        payload = stream[begin:len(prefix)+tail]
        if (decision[:4] != (1082, daemon, tid, seq-1) or decision[6] != len(payload)
                or not payload.endswith(b".odex) is kOatUpToDate with filter 'verify' executable 'false'\0")
                or payload.count(b"\0") != 2 or decision[5] >= 10**9
                or not 0 <= (sec-decision[4])*10**9+ns-decision[5] <= 200000000):
            continue
        check(chunk == mem[anchor-tail:end], "Changing resident ART anchor")
        matches.append((stream, begin-header.size))
    check(len(matches) == 1, "Missing or ambiguous resident ART anchor")
    stream, decision = matches[0]
    # Decode sequentially. Logd shares sequence numbers with other buffers,
    # and timestamps on different threads can be slightly out of order.
    cursor, prev, high = first, 0, 0
    seen = set()
    art, results = set(), set()
    while cursor < len(stream):
        check(cursor+header.size <= len(stream), "Partial ART stream header")
        uid, pid, tid, seq, sec, ns, n = header.unpack_from(stream, cursor)
        stamp = sec*10**9+ns
        start = cursor+header.size
        body = stream[start:start+n]
        check(0 < pid < 4194304 and 0 < tid < 4194304 and 0 < seq < 1 << 48
              and (not prev or prev < seq <= prev+16) and sec and ns < 10**9
              and (not high or high-1000000 <= stamp <= high+200000000)
              and 4 <= n <= 4068 and len(body) == n and 2 <= body[0] <= 7
              and body.endswith(b"\0") and body.count(b"\0") == 2, "Invalid ART log stream")
        if cursor == first:
            check((uid, pid, tid) == (1000, server, server) and FIRST_BOOT.fullmatch(body),
                  "Foreign first-boot log")
        if cursor == starts[0].end():
            check((uid, pid, tid) == (1082, daemon, daemon) and body == b"\x04artd\0Starting artd\0"
                  and seq == prev+1, "Missing same-boot ART daemon")
        tag, msg = body[1:-1].split(b"\0", 1)
        if tag in (b"artd", b"ArtService"):
            target = art if tag == b"artd" else results
            expected = (1082, daemon) if tag == b"artd" else (1000, server)
            check((uid, pid) == expected, "Mixed ART process identities")
            target.add((uid, pid, seq, body[0], msg))
        seen.add(cursor)
        prev, high, cursor = seq, max(high, stamp), start+n
    check(decision in seen and starts[0].end() in seen, "Broken ART record chain")
    return art, results


def complete_evidence(mem, server, art, results):
    try:
        return accepted(server, art, results)
    except ValueError as exc:
        if str(exc) not in ("Incomplete ARM64 preopt evidence", "Missing package results"):
            raise
    daemons = {p for uid, p, _, _, msg in art if uid == 1082 and msg.startswith(b"GetBestInfo: ")}
    check(len(daemons) == 1, "Missing or conflicting resident ART process")
    early, reports = recover_art_prefix(mem, server, daemons.pop(), compressed_art_pages(mem))
    check(bool(early & art), "No shared ART anchor")
    merged = art | early | results | reports
    check(len({row[2] for row in merged}) == len(merged), "Conflicting compressed ART records")
    count = accepted(server, art | early, results | reports)
    print(f"Verified earlier compressed log records against resident ART evidence for server {server}")
    return count


def observe_art(mem, server, *, intact_only=False):
    """Keep intact startup records before log compression. Never infer missing results."""
    read = ui["decoder"]["text_entries"]
    art = {r for r in read(mem, b"artd") if r[0] == 1082 and b"\0" not in r[-1]
           and r[-1].startswith((b"GetBestInfo: ", b"Running dex2oat: "))}
    results = {r for r in read(mem, b"ArtService") if r[:2] == (1000, server)
               and b"\0" not in r[-1] and r[-1].startswith(b"Dexopt result: ")
               and r[-1].endswith(b"}") and b"{dexContainerFile=/apex/" in r[-1]}
    if intact_only:
        return server, art, results
    # The live pages can be compressed before the end of the UI tour.
    # Use the same checked fragment joins as the stopped audit while they
    # are still present. Never replace evidence of actual recompilation.
    try:
        accepted(server, art, results)
    except ValueError as exc:
        if str(exc) not in ("Incomplete ARM64 preopt evidence", "Missing package results"):
            raise
        art.update(r for r in split_artd(mem, server) if r[0] == 1082)
        for source in (read(mem, b"ArtService", continuation=art_continuation),
                       split_result_headers(mem, server), split_result_prefixes(mem, server)):
            results.update(r for r in source if r[:2] == (1000, server)
                           and b"\0" not in r[-1] and r[-1].startswith(b"Dexopt result: ")
                           and r[-1].endswith(b"}") and b"{dexContainerFile=/apex/" in r[-1])
    return server, art, results


def join_art(server, early, art, results):
    initial, daemon, reports = early
    check(server == initial, "ART server changed")
    check(bool(art & daemon) and bool(results & reports), "No shared live ART anchors")
    combined = daemon | art | results | reports
    if len(combined) != len({r[2] for r in combined}):
        # Live pages can disappear before the stopped audit. Retain writer
        # identity and payload lengths for the first conflict, never app text.
        by_sequence = {}
        for row in combined:
            by_sequence.setdefault(row[2], []).append(row)
        seq = min(i for i, group in by_sequence.items() if len(group) > 1)
        evidence = sorted((r[0], r[1], r[3], len(r[-1]), r in daemon or r in reports,
                           r in art or r in results) for r in by_sequence[seq])
        raise ValueError(f"Conflicting live ART records at sequence {seq} "
                         f"(uid,pid,level,bytes,earlier,later) {evidence}")
    return art | daemon, results | reports


def retain_complete_art(first, second):
    """Use an earlier complete pass only with independent shared records."""
    initial, daemon, reports = first
    if initial != second[0]:
        raise ValueError("ART server changed")
    try:
        accepted(initial, daemon, reports)
    except ValueError as exc:
        if str(exc) not in ("Incomplete ARM64 preopt evidence", "Missing package results"):
            raise
        return second
    joined = join_art(initial, first, *second[1:])
    accepted(initial, *joined)
    return initial, *joined


def compressed_anchors(server, early, pages):
    """Require both kinds of exact live records on one intact stopped page.

    This path only corroborates an already complete live observation. Never
    use it to piece together missing results or infer an APK's status.
    """
    initial, daemon, reports = early
    check(initial == server, "ART server changed")
    accepted(server, daemon, reports)
    read = ui["decoder"]["text_entries"]
    retained, results = set(), set()
    paired = False
    for page in pages:
        check(len(page) == PAGE, "Short compressed ART page")
        art = {r for r in read(page, b"artd") if r[0] == 1082
               and r[-1].startswith((b"GetBestInfo: ", b"Running dex2oat: "))}
        done = {r for r in read(page, b"ArtService") if r[:2] == (1000,server)
                and r[-1].startswith(b"Dexopt result: ") and b"{dexContainerFile=/apex/" in r[-1]}
        if len(art & daemon) >= 2 and len(done & reports) >= 2:
            paired = True
        retained.update(art)
        results.update(done)
    check(paired, "Missing paired compressed ART anchors")
    # Include any contradictions found on other pages in the usual checks.
    combined = join_art(server, early, retained, results)
    accepted(server, *combined)
    return retained, results


def verify(mem, early=None, *, verified_server=None):
    decoder = ui["decoder"]
    kernel = nav["require_boot"](mem, decoder)
    # The combined boot audit verifies SystemUI from the same guest before
    # this call. A standalone audit must establish that identity itself.
    server = ui["service_record"](mem)[0] if verified_server is None else verified_server
    sensor_pid = registration(kernel, server)
    entries = decoder["text_entries"]
    results = set(entries(mem, b"ArtService", continuation=art_continuation))
    results.update(split_result_headers(mem, server))
    results.update(split_result_prefixes(mem, server))
    art = set(artd_entries(mem, server))
    if early is not None and early[1] and early[2]:
        if not (art & early[1] and results & early[2]):
            retained, done = compressed_anchors(server, early, compressed_art_pages(mem))
            art.update(retained)
            results.update(done)
            print("Matched live ART records to compressed pages in the stopped guest")
        art, results = join_art(server, early, art, results)
    count = complete_evidence(mem, server, art, results)
    print(f"PASS sensor HAL pid={sensor_pid} registered before system server lookup")
    print(f"PASS {count} up-to-date APEX APK pairs, Android skipped recompilation for all {count}")
    print("LIMIT no physical sensors or panel in this VM")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ram", type=Path)
    path = parser.parse_args().ram.absolute()
    if (path.name != "ram" or path.parent.parent != Path("/dev/shm") or path.resolve() != path
            or not re.fullmatch(r"j72t-staged-[a-zA-Z0-9]{8}", path.parent.name)):
        raise ValueError("Expected staged VM RAM")
    with nav["guest_memory"](path.parent) as mem:
        verify(mem)
