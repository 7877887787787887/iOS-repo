"""Correlate KVM cold starts with their recorded screen and services."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent


def load(name):
    return runpy.run_path(str(HERE / (name + ".py")))


policy = load("audit-h4-policy-boot")
cold = load("verify-h4-cold-tour")
decoder = policy["logd"]
keyguard = load("record-h4-keyguard")


def files_speed(records, span):
    """Check ART's Files choice before launch, without inferring executable mappings."""
    target = b"/system/priv-app/DocumentsUI/"
    expected = (b"GetBestInfo: odex next to the dex file (" + target +
                b"oat/arm64/DocumentsUI.odex) is kOatUpToDate with filter 'speed' executable 'false'")
    # The boot audit separately verifies these APEX observations on the same boot.
    daemons = {p for u, p, _, level, msg in records if (u, level) == (1082, 4)
               and msg.startswith(b"GetBestInfo: odex next to the dex file (/system/framework/oat/arm64/apex@")}
    matches = {row for row in records if target in row[-1] and
               row[-1].startswith((b"GetBestInfo: ", b"Running dex2oat: "))}
    if len(matches) != 1 or len(daemons) != 1:
        raise ValueError("Missing or conflicting Files ART selection")
    uid, pid, seq, level, note = matches.pop()
    if ((uid, level, note) != (1082, 4, expected) or pid not in daemons or pid <= 0
            or not 0 < seq < span.get("start_seq", 0) < span.get("display_seq", 0)):
        raise ValueError("Unconfirmed Files speed precompilation before launch")
    return dict(artd_pid=pid, selection_seq=seq, compiler_filter="speed")


def pool_evidence(client, server, refills, system):
    """Require the system server opt-in and the initial two-child Zygote refill."""
    requests = {(uid, pid, seq, level, msg) for uid, pid, seq, level, msg in client
                if msg.startswith(b"usapPoolEnabled = ") or b"USAP pool" in msg}
    statuses = {r for r in server if r[-1].startswith(b"USAP Pool status change: ")}
    if len(requests) != 1 or len(statuses) != 1:
        raise ValueError("Missing or conflicting pool activation")
    uid, pid, seq, level, msg = requests.pop()
    root, writer, enabled, priority, note = statuses.pop()
    if ((uid, pid, level, msg) != (1000, system, 4, b"usapPoolEnabled = true") or
            (root, priority, note) != (0, 4, b"USAP Pool status change: ENABLED") or
            not 0 < writer < system or not 0 < seq < enabled):
        raise ValueError("Inconsistent pool activation")
    entries = sorted(set(r for r in refills if b"USAP Pool refill." in r[-1]), key=lambda r: r[2])
    if not entries or entries[0][-1] != b"Delayed USAP Pool refill. New USAPs: 2":
        raise ValueError("Missing initial pool refill")
    prev = enabled
    for owner, process, n, severity, line in entries:
        if ((owner, process, severity) != (0, writer, 4) or n <= prev or not re.fullmatch(
                rb"(?:Delayed|Priority) USAP Pool refill\. New USAPs: [12]", line)):
            raise ValueError("Unexpected Zygote refill")
        prev = n
    return dict(zygote=writer, enabled=enabled, refills=len(entries))


def flat_reports(mem, pid, server):
    """Only join a split report with a unique, consecutive record from a known writer."""
    header = decoder["HEADER"]
    tag = b"\x04drmhwc\0"
    pattern = re.compile(re.escape(tag) + rb"J72Flat frame [1-9]\d{0,6} repeated rows [1-9]\d{0,3}\0")

    def join(ram, start, fields):
        uid, writer, thread, seq, sec, ns, length = fields
        base = start//16384*16384
        first = ram[start:base+16384]
        if not first.startswith(tag+b"J72Flat frame "):
            return None
        tail = length-len(first)
        if ((uid, writer, thread) != (1000, pid, pid) or not 0 < tail < 32 or
                not re.match(re.escape(tag)+rb"J72Flat frame [1-9]\d{0,6} ", first)):
            raise ValueError("Unconfirmed split fade prefix")
        matches = []
        for page in range(0, len(ram)-tail-header.size, 16384):
            if page == base or ram[page+tail-1] != 0:
                continue
            data = first+ram[page:page+tail]
            if not pattern.fullmatch(data):
                continue
            offset = page+tail
            nxt = header.unpack_from(ram, offset)
            body = offset+header.size
            end = body+nxt[-1]
            if (nxt[0] != 1000 or not 0 < nxt[2] < 4194304 or nxt[3] != seq+1
                    or nxt[5] >= 10**9 or not 0 <= (nxt[4]-sec)*10**9+nxt[5]-ns <= 200_000_000
                    or not 0 < nxt[-1] <= 4068 or end > min(len(ram),page+16384)):
                continue
            msg = ram[body:end]
            if not ((nxt[1] == server and msg.startswith(b"\x04ImeTracker\0")) or
                    (nxt[1] == pid and msg.startswith(tag))):
                continue
            if (msg.endswith(b"\0") and msg.count(b"\0") == 2
                    and header.unpack_from(ram, offset) == nxt and ram[body:end] == msg
                    and first+ram[page:page+tail] == data):
                matches.append(data)
        if len(matches) != 1:
            raise ValueError("Ambiguous or missing split fade record")
        return matches[0]

    return repeated_rows(decoder["text_entries"](mem, b"drmhwc", continuation=join), pid)


def repeated_rows(records, pid):
    samples = {}
    for uid, writer, seq, level, msg in set(records):
        if not msg.startswith(b"J72Flat"):
            continue
        match = re.fullmatch(rb"J72Flat frame ([1-9]\d{0,6}) repeated rows ([1-9]\d{0,3})", msg)
        if (not match or (uid, writer, level) != (1000, pid, 4) or seq in samples
                or int(match[1]) % 4 != 1 or int(match[2]) > 1814-48):
            raise ValueError("Invalid repeated-row message")
        samples[seq] = int(match[1]), int(match[2])
    frames = [samples[seq][0] for seq in sorted(samples)]
    if len(frames) < 2 or frames != sorted(set(frames)):
        raise ValueError("Missing or reordered repeated-row frames")
    return dict(frames_min=frames[-1], rows=[samples[seq][1] for seq in sorted(samples)])


def band_work(records, *, marker=b"J72Bands", interval=32):
    """Only count frames for which both the display caller and helper painted."""
    reports = {}
    pids = set()
    for uid, pid, seq, level, message in set(records):
        if not message.startswith(marker):
            continue
        match = re.fullmatch(re.escape(marker) + rb" shared frame ([1-9]\d{0,6}) helper bands ([1-9]\d?)", message)
        if (not match or uid != 1000 or pid <= 0 or level != 4
                or int(match[1]) % interval != 1 or int(match[2]) >= 32):
            raise ValueError("Invalid shared drawing record")
        pids.add(pid)
        if seq in reports:
            raise ValueError("Conflicting worker messages")
        reports[seq] = (int(match[1]), int(match[2]))
    frames = [reports[seq][0] for seq in sorted(reports)]
    if len(pids) != 1 or len(frames) < 2 or frames != sorted(set(frames)):
        raise ValueError("Missing or inconsistent worker history")
    return pids.pop(), frames[-1]


RING = re.compile(rb"(main|events|system): ring buffer is 8 MiB \([^\x00\r\n)]+\), "
                  rb"max entry is 5120 B, max payload is 4068 B\n")


def ring_continuation(mem, start, fields):
    """Join a split main report only to the following events and system records."""
    uid, pid, tid, seq, seconds, nsec, length = fields
    tag = b"\x04J72VmRings\0"
    prefix = mem[start:(start//16384+1)*16384]
    tail = length-len(prefix)
    if (uid != 2000 or pid != tid or not prefix.startswith(tag+b"main: ring buffer is 8 MiB (")
            or not 0 < tail < 120):
        raise ValueError("Unrecognized split logcat report")
    header = decoder["HEADER"]
    candidates = []
    for pos in decoder["literal_offsets"](mem, tag+b"events: ", header.size+tail):
        page = pos-header.size-tail
        if page % 16384:
            continue
        payload = prefix+mem[page:page+tail]
        if not payload.endswith(b"\n\0") or not RING.fullmatch(payload[len(tag):-1]):
            continue
        offset = page+tail
        previous = seconds*10**9+nsec
        for index, name in enumerate((b"events", b"system"), 1):
            if offset+header.size > len(mem):
                break
            record = header.unpack_from(mem, offset)
            stamp = record[4]*10**9+record[5]
            offset += header.size
            end = offset+record[6]
            if (record[:4] != (uid, pid, tid, seq+index) or record[5] >= 10**9
                    or not previous <= stamp <= seconds*10**9+nsec+100_000_000
                    or not 0 < record[6] <= 4068 or end > min(len(mem),page+16384)
                    or not mem[offset:end].startswith(tag+name+b": ") or mem[end-1] != 0
                    or not RING.fullmatch(mem[offset+len(tag):end-1])):
                break
            previous, offset = stamp, end
        else:
            candidates.append(payload)
    if len(candidates) != 1:
        raise ValueError("Missing or ambiguous logcat continuation")
    return candidates[0]


def window_scales(mem, trial):
    """Read the two SettingsProvider ABX values and their Android defaults."""
    result = {}
    # 708 keeps the original SettingsProvider defaults. Its vendor image
    # does not contain the VM half-duration motion overlay. Trial 714
    # starts from 704 and retains its motion overlay.
    value = b"1.0" if trial in ("709", "710", "711", "712") else b"0.5"
    for idx, key in ((12, b"window_animation_scale"), (13, b"transition_animation_scale")):
        marker = b"/\0\x03\0\x02"+str(idx).encode()+b"/\0\x04\0"+bytes([len(key)])+key
        expected = b"/\0\x05\0\x03"+value+b"/\0\x06\0\x07android/\0\x07\0\x03"+value+b"\xcf\0\x083\0\x02"
        values = {mem[p+len(marker):p+len(marker)+len(expected)]
                  for p in decoder["literal_offsets"](mem, marker, 0)}
        if values != {expected}:
            raise ValueError("Missing or conflicting window scale " + key.decode())
        result[key.decode()] = float(value)
    return result


def ring_trailer_uid(mem, start, fields, payload):
    """Recover the empty last line only after three contiguous size reports.

    The only split field allowed here is UID. Never copy it from the writer
    of another entry. Join the actual bytes and let ring_writer check them.
    """
    page = 16384
    header = decoder["HEADER"]
    cut = header.size - start % page
    tag = b"\x04J72VmRings\0"
    uid, pid, tid, seq, sec, ns, size = fields
    if not 1 <= cut <= 4 or payload != tag+b"\0":
        return uid
    if pid != tid or not sec or size != len(payload):
        raise ValueError("Invalid logcat trailer")
    base = start - start % page
    matches = []
    for pos in decoder["literal_offsets"](mem, tag+b"main: ", header.size):
        offset = pos-header.size
        edge = (offset//page+1)*page
        if edge-page == base or not 0 < edge-offset <= 3*(header.size+4068)+cut:
            continue
        first = previous = None
        for index, name in enumerate((b"main", b"events", b"system")):
            if offset+header.size > min(len(mem),edge):
                break
            row = header.unpack_from(mem,offset)
            offset += header.size
            end = offset+row[-1]
            stamp = row[4]*10**9+row[5]
            if (row[:4] != (2000,pid,tid,seq-3+index) or not row[4] or row[5] >= 10**9
                    or (previous is not None and stamp < previous)
                    or not 0 < row[-1] <= 4068 or end > min(len(mem),edge-cut)
                    or mem[end-1] != 0 or not mem[offset:end].startswith(tag+name+b": ")
                    or not RING.fullmatch(mem[offset+len(tag):end-1])):
                break
            if first is None:
                first = stamp
            previous, offset = stamp, end
        else:
            if offset+cut == edge and previous <= sec*10**9+ns <= first+100_000_000:
                original = header.unpack(mem[offset:edge] + mem[base:start])
                if original[1:] == fields[1:]:
                    matches.append(original[0])
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous logcat trailer")
    return matches[0]


def ring_records(mem):
    return decoder["text_entries"](mem, b"J72VmRings", continuation=ring_continuation,
                                   split_uid=ring_trailer_uid)


def ring_writer(records):
    sizes = {}
    for uid, pid, seq, level, message in set(records):
        if uid != 2000 or pid <= 0 or level != 4:
            raise ValueError("Unexpected logcat identity or resize error")
        if message in (b"", b"resized"):
            continue
        match = RING.fullmatch(message)
        if not match or match[1] in sizes:
            raise ValueError("Unexpected logcat buffer size or duplicate report")
        sizes[match[1]] = (pid, seq)
    if len(sizes) != 3 or len({v[0] for v in sizes.values()}) != 1 or len({v[1] for v in sizes.values()}) != 3:
        raise ValueError("Missing or ambiguous logcat report")
    return sizes[b"main"][0]


def log_profile(trial, records, work):
    # Device pair 708 has no h4-history.rc. Require its exact VM overlay
    # and guest, and reject evidence of the VM-only log resize hook.
    if trial != "709":
        return ring_writer(records)
    if list(records):
        raise ValueError("Unexpected VM log hook on the device image pair")
    vm = load("derive-h4-motion-vm")
    vm["check"]((work/"disk1.qcow2").read_bytes(),
                "eed6fcccf37736c5610c6cd6a83313278b113a5a6eb70f6f30176bbac2ab2c78")
    with (work/"guest.gz").open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != vm["DEVICE_PAIR"].ramdisk:
            raise ValueError("Unexpected device pair guest")
    return None


def observe(origin, *, retain=False):
    """Collect early records before log rotation. Defer full scans until exit."""
    def elapsed():
        return time.monotonic() - origin

    ui = load("check-h4-systemui")
    if not 0 <= elapsed() < 5:
        raise ValueError("Expected a new KVM run")
    early, events, controller, settings = set(), set(), set(), set()
    live_pressure = set()
    art = None
    initial = None
    with policy["nav"]["guest_memory"](Path.cwd()) as mem:
        if retain:
            preopt = load("verify-preopt-vm")
            first_art = None
            if os.getenv("J72T_VM_EARLY_ART") == "1":
                # Some complete log pages are no longer resident at 16.5 s.
                # Read intact records only. Still require the later live and
                # stopped checks, including their own independent anchors.
                time.sleep(max(0, 11.5 - elapsed()))
                ids = {r[1] for r in decoder["text_entries"](mem, b"ActivityManager") if r[0] == 1000}
                if len(ids) > 1:
                    raise ValueError("Conflicting initial system servers")
                if ids:
                    first_art = preopt["observe_art"](mem, ids.pop(), intact_only=True)
                    print("Initial intact ART records", len(first_art[1]), len(first_art[2]), flush=True)
            time.sleep(max(0, 14.5 - elapsed()))
            cpu = set(decoder["text_entries"](mem, b"CpuMonitorService"))
            early.update((b"CpuMonitorService", row) for row in cpu)
            time.sleep(max(0, 16.5 - elapsed()))
            activity = set(decoder["text_entries"](mem, b"ActivityManager"))
            servers = {r[1] for r in activity if r[0] == 1000}
            if len(servers) != 1:
                raise ValueError("Missing or conflicting early system server")
            initial = servers.pop()
            task = b"com.android.systemui"
            name = b"com.android.permissioncontroller"
            early.update((b"ActivityManager", r) for r in activity
                         if task in r[-1] or name in r[-1] or b":com.android.settings/" in r[-1])
            events.update(decoder["process_events"](mem, initial, task))
            controller.update(decoder["process_events"](mem, initial, name))
            settings.update(decoder["process_events"](mem, initial, b"com.android.settings"))
            early.update((b"SystemUIBootTiming", r)
                         for r in decoder["text_entries"](mem, b"SystemUIBootTiming")
                         if r[-1].startswith(b"StartServices took"))
            art = preopt["observe_art"](mem, initial)
            if first_art is not None:
                sizes = len(art[1]), len(art[2])
                art = preopt["retain_complete_art"](first_art, art)
                print("Second ART sample before join", *sizes, flush=True)
            print("Early ART daemon and APEX records", len(art[1]), len(art[2]), flush=True)
            try:
                count = preopt["accepted"](*art)
                print("Live ART pairs verified", count, flush=True)
            except ValueError as exc:
                if str(exc) not in ("Incomplete ARM64 preopt evidence", "Missing package results"):
                    raise
                # Record which evidence needs recovery at exit. Keep the
                # same strict joined-record check even on a live pass.
                print("Live ART observation", exc, flush=True)
                pre = preopt["pre"]
                for name in pre["locations"]():
                    path = (pre["OAT"]+pre["encoded"](name)+".odex").encode()
                    codes = [r[2] for r in art[1] if path in r[-1]]
                    results = [r[2] for r in art[2] if name.encode() in r[-1]]
                    if not codes or not results:
                        print("Incomplete live pair", name, codes, results, flush=True)
        time.sleep(max(0, 21.1 - elapsed()))
        manager = set(decoder["text_entries"](mem, b"ActivityManager"))
        ids = {r[1] for r in manager if r[0] == 1000}
        if len(ids) != 1:
            raise ValueError("No unique system server")
        server = ids.pop()
        if retain and server != initial:
            raise ValueError("System server changed before unlock")
        if retain:
            # Preserve the same-boot start record before it leaves the log.
            ext = load("verify-extservices-vm")
            early.update((b"ActivityManager", r) for r in ext["retained_manager"](manager, server))
            # Keep the early monitor messages in this observer only. Verify
            # an identical record in the stopped guest before using a join.
            live_pressure = set(decoder["text_entries"](mem, b"lowmemorykiller"))
            print("Live memory monitor records", len(live_pressure), flush=True)
        for due in (24.4, 25.7, 27.25, 28.8):
            time.sleep(max(0, due - elapsed()))
            if ui["launcher_focused"](mem, server, 0):
                focus = elapsed()
                if focus < 30:
                    print("Launcher focus observed", server, focus, flush=True)
                    return early, server, events, focus, controller, art, settings, live_pressure
                break
    raise ValueError("No focus seen before 30 seconds")


def timing(boot, data, rows, focus):
    if boot["trial"] in ("651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
        targets = [points for name, points, _ in data["events"] if name == "Settings"]
        if len(targets) != 1 or len(targets[0]) != 1 or targets[0][0][1:] != [118, 168]:
            raise ValueError("Settings shifted in the system keyboard grid")
    if (boot["trial"] not in ("642", "646", "647", "648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715") or not 0 < boot["policy_registered"] < 10
            or not 0 < boot["boot_checked"] < boot["home"] < 30
            or not boot["events"][-1][2] < focus < 30):
        raise ValueError("Incomplete sub-30-second boot or focus evidence")
    if any(row["black_frames"] for row in rows.values()):
        raise ValueError("Black frame during navigation")
    retry = "retry_home" in rows
    drawer = boot["duration"] + data["events"][int(retry)][1][0][0] + rows["drawer"]["first_ms"]/1000
    # first_ms is rounded to tenths of a millisecond.
    if not boot["home"] < drawer < 30 - .00005:
        raise ValueError("Drawer did not prove a sub-30-second boot")
    return dict(boot_s=boot["boot_checked"], home_s=boot["home"], focus_s=focus, drawer_s=drawer,
                drawer_attempts=1 + int(retry))


def residency(first, line, expected, duration):
    match = re.fullmatch(r"CPU policy kHz (\d+) verified residency seconds ([\d.]+) "
                         r"samples (\[[^\]]+\]) (\[[^\]]+\])\n", line)
    if not match or json.loads(match[3]) != first or not int(match[1]) == expected == first[0]:
        raise ValueError("Missing matching CPU frequency baseline")
    seconds = policy["freq"]["verify"](first, json.loads(match[4]))
    if seconds != float(match[2]) or not seconds >= duration:
        raise ValueError("CPU frequency log does not cover the tour")


def audit(path, folder, trial, evidence=None):
    cold["stopped"](path)
    work = path.parent
    if evidence is None:
        match = re.fullmatch(r"Launcher focus observed ([1-9]\d*) (\d+\.\d+)\n", (work/"history.log").read_text())
        if not match:
            raise ValueError("Missing early focus observation")
        evidence = set(), int(match[1]), set(), float(match[2]), set(), None, set(), set()
    focus = evidence[3]
    boot = json.loads((folder/"tour.json").read_text())
    if boot["trial"] != trial:
        raise ValueError("Capture does not match guest")
    sub = folder/"tour"
    data = json.loads((sub/"tour.json").read_text())
    history = json.loads((sub/"commits.json").read_text())
    load("render-h4-tour")["keyguard_timeline"](boot)
    cold["link_frames"](boot, data, history)
    def prompt(fmt, rgb):
        return keyguard["lock_screen"](fmt, rgb, trial)

    for key, test in (("locked", prompt), ("home", keyguard["vk"]["launcher_sample"])):
        seq, = [s for t, s in boot["frames"] if t == boot[key]]
        pixel = folder / f"{seq}.rgb"
        if (pixel.is_symlink() or not pixel.is_file() or pixel.stat().st_size != 384*512*3
                or not test("AR24", pixel.read_bytes())):
            raise ValueError("Missing timed screen " + key)
    first = json.loads((work/"frequency.json").read_text())
    residency(first, (work/"residency.log").read_text(), boot["policy_khz"], boot["duration"] + data["duration"])
    # The stock 635-based system has no diagnostic PowerVR probe APKs.
    rows = json.loads(subprocess.check_output(
        [sys.executable, "-IB", HERE/"audit-h4-tour.py", "--stock-drawer", "--clock-canvas",
         "--require-clear", *(["--launch-composer"] if trial in ("648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715") else []), sub],
        env=dict(os.environ, J72T_VM_PANEL_TIMING="1")))
    report = timing(boot, data, rows, focus)
    if trial in ("709", "710", "711", "712", "714", "715"):
        print("VM boot timing", json.dumps(report), flush=True)
    comp = load("audit-h4-composer")
    with policy["nav"]["guest_memory"](work) as mem:
        rings = ring_records(mem)
        writer = log_profile(trial, rings, work)
        if writer is None:
            print("Device pair VM overlay and guest verified. Default Android log buffers.")
        else:
            print("Verified three 8 MiB log rings from shell PID", writer)
        if trial in ("660", "661", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
            report["window_scales"] = window_scales(mem, trial)
            if trial in ("709", "710", "711", "712", "714", "715"):
                print("VM window scales", report["window_scales"], flush=True)
        policy["verify"](mem, evidence[:4])
        # Keep the same strict binary/text matching and LMKD checks when
        # Android rotates the first events chunk during a cold app launch.
        early, server, _, _, controller, art, settings_events, live_pressure = evidence
        reopen = (folder / "reopen").is_dir()
        if reopen:
            report["reopen"] = json.loads(subprocess.check_output(
                [sys.executable, "-IB", HERE/"audit-h4-reopen.py", folder]))
        report["app_launch"] = decoder["launch_spans"](mem, server, reopen=reopen)
        pressure = load("verify-h4-pressure-vm")
        final, manager = decoder["controller_records"](mem, server, pressure["CONTROLLER"])
        manager.extend(row for tag, row in early if tag == b"ActivityManager")
        pressure_rows = set(decoder["text_entries"](mem, b"lowmemorykiller"))
        pressure_rows = pressure["join_pressure"](live_pressure, pressure_rows)
        info = pressure["check"](server, controller.union(final), manager, pressure_rows)
        report["background_kills"] = pressure["pressure_report"](pressure_rows, info)
        print("PASS Permission Controller PID, bind, LMKD PID, monitors and later kills", *info)
        entries, layers = comp["entries"](mem), comp["layouts"](mem)
        if trial in ("696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
            saved = {} if trial in ("697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715") else None
            tiles = {} if trial in ("699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715") else None
            records = comp["copy_entries"](mem, entries, saved=saved, tiles=tiles)
            if saved is not None:
                report["still"] = comp["still_report"](saved, layers)
            report["copy_release"] = comp["copy_report"](
                records, entries, history, rows, tiles=tiles, layers=layers)
        if reopen and trial in ("686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
            report["restore"] = comp["restore_frames"](
                entries, json.loads((folder / "reopen/commits.json").read_text()),
                layers, json.loads((folder / "reopen/tour.json").read_text()))
        if trial in ("654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
            report["shade"] = comp["shade_frames"](entries, history, layers, boot)
        if trial in ("652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
            pid, total = band_work(decoder["text_entries"](mem,b"drmhwc"))
            load("h4-vm-pacing")["confirm"](mem, b"init.svc_debug_pid.vendor.hwcomposer-3", str(pid).encode())
            report["shared_draws_min"] = total
            if trial == "681":
                report["flat_fades"] = flat_reports(mem, pid, server)
            if trial == "679":
                worker, fades = band_work(decoder["text_entries"](mem, b"drmhwc"),
                                          marker=b"J72Fade", interval=4)
                if worker != pid:
                    raise ValueError("Different fade and Home composers")
                report["shared_fades_min"] = fades
        if trial in ("648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
            report["launch"] = comp["launch_frames"](entries, history, layers, data,
                                                    require_scale=trial in ("649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"))
        pairs = data.get("scroll_pairs", 1)
        if type(pairs) is not int or pairs not in (1, 3):
            raise ValueError("Unexpected scroll count")
        if trial in ("659", "660", "661", "675"):
            load("h4-vm-pacing")["confirm_properties"](mem, "shift")
            report["sf_offset_ns"] = 4_000_000
        if trial in ("691", "705", "707", "714", "715"):
            mode = "earlier" if trial in ("707", "714", "715") else "work"
            pacing = load("h4-vm-pacing")
            pacing["confirm_properties"](mem, mode)
            report["work_properties"] = pacing["OFFSETS"][mode]
        phase_tests = {"687": "sync", "688": "budget", "693": "sync", "695": "headroom", "696": "headroom", "697": "headroom", "698": "headroom", "699": "headroom", "700": "headroom", "701": "headroom", "702": "headroom", "703": "headroom", "704": "headroom"}
        if trial in phase_tests:
            mode = phase_tests[trial]
            pacing = load("h4-vm-pacing")
            pacing["confirm_properties"](mem, mode)
            offsets = pacing["OFFSETS"][mode]
            report["sf_offset_ns"] = int(offsets["ro.surface_flinger.vsync_sf_event_phase_offset_ns"])
            report["app_offset_ns"] = int(offsets["ro.surface_flinger.vsync_event_phase_offset_ns"])
        if trial == "676":
            load("h4-vm-pacing")["confirm_properties"](mem, "lead")
            report["app_offset_ns"] = -2_000_000
        if trial in ("677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "711", "712", "714", "715"):
            confirm = load("h4-vm-pacing")["confirm"]
            group = {"678": "POOL_PROPS", "698": "RESERVE_PROPS", "711": "RESERVE_PROPS", "712": "RESERVE_PROPS"}.get(trial, "HEAP_PROPS")
            props = load("derive-h4-motion-vm")[group]
            for key, value in props.items():
                confirm(mem, key.encode(), value.encode())
            report["heap_properties"] = props
        if trial == "683":
            selection = set(decoder["text_entries"](mem, b"artd"))
            if art:
                selection.update(art[1])
            report["files_art"] = files_speed(selection, report["app_launch"].get("Files", {}))
        if trial == "678":
            def intact(tag):
                return (row[:5] for row in decoder["text_entries"](mem, tag, with_time=True))
            report["pool"] = pool_evidence(intact(b"ZygoteProcess"), intact(b"ZygoteServer"),
                                           intact(b"zygote"), server)
        if data.get("short_trace"):
            timeline = load("audit-h4-timeline")
            settings_events.update(decoder["process_events"](mem, server, b"com.android.settings"))
            pid = timeline["settings_identity"](server, manager, settings_events)
            report["timeline"] = timeline["join"](
                data, rows, history, ("down","up","down2","up2","down3","up3"), entries, pid)
        if trial in ("658", "659", "660", "661"):
            canvas = load("audit-h4-canvas-map")
            # policy.verify has already joined this boot's early and final
            # SystemUI events. Rotated pages may be gone from the final scan.
            settings_events.update(decoder["process_events"](mem, server, b"com.android.settings"))
            settings = load("audit-h4-timeline")["settings_identity"](server, manager, settings_events)
            samples = (canvas["snapshot_rows"](data["timeline"], settings)
                       if data.get("timeline") and "canvas" in data["timeline"][-1] else
                       canvas["entries"](mem, settings, decoder["literal_offsets"]))
            draws, partial = canvas["pair"](samples, settings)
            report["mapper"] = dict(settings_pid=settings, draws=len(draws), incomplete=partial)
        for direction in [d + suffix for suffix in ("", "2", "3")[:pairs] for d in ("down", "up")]:
            row = rows[direction]
            stats = comp["match_swipe"](entries, history, row["drm"], None, layers)
            if row["missed_captures"] or row["changes"] < 3 or stats["commits"] != row["drm"]["commits"]:
                raise ValueError("Unconfirmed direct motion for " + direction)
            report[direction] = dict(changes_per_s=row["guest_changes_per_s"], commits=stats["commits"],
                                     refresh_gaps=stats["refresh_gaps"], spacing=stats["spacing"],
                                     first_change_ms=row["first_change_ms"],
                                     longest_gap_ms=row["max_gap_without_capture_loss_ms"])
            if trial in ("658", "659", "660", "661"):
                report[direction]["canvas"] = canvas["window_draws"](draws, history, row["drm"])
        load("verify-preopt-vm")["verify"](mem, art, verified_server=server)
        ext = load("verify-extservices-vm")
        retained = ext["retained_manager"]((row for tag, row in early if tag == b"ActivityManager"), server)
        evidence_ext = ext["verify"](
            mem, live_server=server, live_manager=retained)
        print("PASS ExtServices pid, start, bind and cleanup", *evidence_ext,
              "live manager rows", len(retained))
    for script, *args in (("audit-graphics-services.py", "--panel", work),
                          ("read-vm-logd.py", "--check-exit", path)):
        cold["stopped"](path)
        subprocess.run([sys.executable, "-IB", HERE/script, *args], check=True)
    print("PASS standard KVM tour", json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--observe-ns", type=int, help="Launch timestamp from the recorder, stdout to history.log")
    mode.add_argument("--residency", action="store_true", help="Sample host CPU policy at exit, stdout to residency.log")
    mode.add_argument("--check", type=Path, help="Completed keyguard capture directory")
    parser.add_argument("--follow", type=Path, help="With --observe-ns, retain early evidence and check after exit")
    args = parser.parse_args()
    if args.follow and args.observe_ns is None:
        parser.error("--follow needs a live observation")
    work = Path.cwd()
    if (work.parent != Path("/dev/shm") or not re.fullmatch("j72t-staged-[a-zA-Z0-9]{8}", work.name)
            or work.stat().st_mode & 0o077 or work.stat().st_uid != os.getuid()
            or not (work/"h4-selftest").is_file()):
        raise ValueError("Expected private VM")
    trial = keyguard["GUESTS"].get(hashlib.sha256((work/"guest.gz").read_bytes()).hexdigest())
    if trial not in ("642", "646", "647", "648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
        raise ValueError("Expected trial 642, 646, 647, 648, 649, 650, 651, 652, 654, 656, 658, 659, 660, 661, 662, 664, 665, 667, 668, 669, 670, 671, 673, 675, 676, 677, 678, 679, 681, 683, 685, 686, 687, 688, 691, 693, 695, 696, 697, 698, 699, 700, 701, 702, 703, 704, 705, 707, 709, 710, 711, 712, 714 or 715")
    evidence = None
    if args.observe_ns is not None:
        origin = args.observe_ns / 1e9
        evidence = observe(origin, retain=bool(args.follow))
        if args.follow:
            while time.monotonic() - origin < 105:
                if ((work/"residency.log").is_file() and (work/"residency.log").stat().st_size
                        and not (work/"state.sock").exists() and not (work/"wake.sock").exists()):
                    break
                time.sleep(.25)
            else:
                raise ValueError("Missing guest exit or residency log")
    elif args.residency:
        cold["stopped"](work/"ram")
        first = json.loads((work/"frequency.json").read_text())
        last = policy["freq"]["snapshot"]()
        seconds = policy["freq"]["verify"](first, last)
        print("CPU policy kHz", first[0], "verified residency seconds", seconds, "samples", first, last)
    if args.check or args.follow:
        os.environ.pop("J72T_VM_HOME_COMPOSER", None)
        if trial in ("648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
            os.environ["J72T_VM_HOME_COMPOSER"] = "1"
        os.environ.update(J72T_VM_TABLET_STYLE="1", J72T_VM_LAUNCHER_CANVAS="1")
        audit(work/"ram", args.check or args.follow, trial, evidence)
