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


def art_continuation(mem, start, fields):
    """Require unique adjacent ART evidence before crossing a guest page."""
    header = ui["decoder"]["HEADER"]
    uid, _, _, seq, sec, ns, length = fields
    cut = 16384 - start % 16384
    first = mem[start:start+cut]
    if not (uid == 1000 and cut < length <= 640 and
            first.startswith(b"\x04ArtService\0Dexopt result: ")):
        return None
    tail = length - cut
    hits = []
    for page in range(0, len(mem) - tail - header.size, 16384):
        if page == start - start % 16384:
            continue
        following = header.unpack_from(mem, page+tail)
        u, pid, tid, n, s, nanos, size = following
        if (u != 1082 or not 0 < pid < 4194304 or not 0 < tid < 4194304 or n != seq + 1 or
                nanos >= 10**9 or not 0 <= (s-sec)*10**9+nanos-ns <= 200000000 or not 80 < size <= 512):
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
        if (pid == tid and data.startswith(b"\x04dex2oat64\0dex2oat took ") and
                end+header.size <= len(mem)):
            user, proc, thread, order, sec2, ns2, length2 = header.unpack_from(mem, end)
            result = b"\x04artd\0dex2oat returned code 0\0"
            last = end + header.size + length2
            if (user == 1082 and 0 < proc < 4194304 and proc != pid and 0 < thread < 4194304
                    and order == n+1 and ns2 < 10**9 and 0 <= (sec2-s)*10**9+ns2-nanos <= 200000000
                    and mem[end+header.size:last] == result and length2 == len(result)):
                adjacent, end = True, last
        if (len(data) == size and adjacent and data.endswith(b"\0") and
                b"\0" not in data.split(b"\0", 1)[1][:-1]):
            hits.append((page, mem[page:end]))
    if len(hits) != 1:
        return None
    page, fragment = hits[0]
    if mem[page:page+len(fragment)] == fragment and first == mem[start:start+cut]:
        return first + fragment[:tail]
    return None


def split_artd(mem):
    """Rejoin a page-split GetBestInfo only with its adjacent same-thread follow-up."""
    header = ui["decoder"]["HEADER"]
    prefix = b"\x04artd\0GetBestInfo: odex next to the dex file ("
    after = b"\x04artd\0Should not recompile\0"
    size = 16384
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
    if not followers:
        return
    for boundary in range(size, len(mem), size):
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


def artd_entries(mem):
    entries = ui["decoder"]["text_entries"](mem, b"artd")
    split = list(split_artd(mem))
    # Ignore a contiguous misread of the same header only when the page
    # boundary and the complete following record were independently checked.
    recovered = {row[:3] for row in split}
    check(len(recovered) == len(split), "Conflicting split ART records")
    yield from (row for row in entries if row[:3] not in recovered)
    yield from split


def verify(mem):
    decoder = ui["decoder"]
    nav["require_boot"](mem, decoder)
    server = ui["service_record"](mem)[0]
    anchor = next(decoder["literal_offsets"](mem, b"Run /j72t-preinit as init process", 0))
    sensor_pid = registration(mem[max(0, anchor - 200000):anchor + 1000000], server)
    entries = decoder["text_entries"]
    count = accepted(server, artd_entries(mem),
                     entries(mem, b"ArtService", continuation=art_continuation))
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
