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
    """Require a unique following artd record before crossing a guest page."""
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
        if (len(data) == size and data.startswith(b"\x04artd\0GetBestInfo: odex next to the dex file (")
                and data.endswith(b"\0")):
            hits.append((page, mem[page:body+size]))
    if len(hits) != 1:
        return None
    page, fragment = hits[0]
    if mem[page:page+len(fragment)] == fragment and first == mem[start:start+cut]:
        return first + fragment[:tail]
    return None


def verify(mem):
    decoder = ui["decoder"]
    nav["require_boot"](mem, decoder)
    server = ui["service_record"](mem)[0]
    anchor = next(decoder["literal_offsets"](mem, b"Run /j72t-preinit as init process", 0))
    sensor_pid = registration(mem[max(0, anchor - 200000):anchor + 1000000], server)
    entries = decoder["text_entries"]
    count = accepted(server, entries(mem, b"artd"),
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
