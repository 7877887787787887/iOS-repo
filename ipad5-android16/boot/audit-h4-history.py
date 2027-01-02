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


def band_work(records):
    """Only count frames for which both the display caller and helper painted."""
    reports = {}
    pids = set()
    for uid, pid, seq, level, message in set(records):
        if not message.startswith(b"J72Bands"):
            continue
        match = re.fullmatch(rb"J72Bands shared frame ([1-9]\d{0,6}) helper bands ([1-9]\d?)", message)
        if (not match or uid != 1000 or pid <= 0 or level != 4
                or int(match[1]) % 32 != 1 or int(match[2]) >= 32):
            raise ValueError("Invalid shared drawing record")
        pids.add(pid)
        if seq in reports:
            raise ValueError("Conflicting worker messages")
        reports[seq] = (int(match[1]), int(match[2]))
    frames = [reports[seq][0] for seq in sorted(reports)]
    if len(pids) != 1 or len(frames) < 2 or frames != sorted(set(frames)):
        raise ValueError("Missing or inconsistent worker history")
    return pids.pop(), frames[-1]


def ring_writer(records):
    sizes = {}
    for uid, pid, seq, level, message in set(records):
        if uid != 2000 or pid <= 0 or level != 4:
            raise ValueError("Unexpected logcat identity or resize error")
        if message in (b"", b"resized"):
            continue
        match = re.fullmatch(rb"(main|events|system): ring buffer is 8 MiB \([^)]+\), "
                             rb"max entry is 5120 B, max payload is 4068 B\n", message)
        if not match or match[1] in sizes:
            raise ValueError("Unexpected logcat buffer size or duplicate report")
        sizes[match[1]] = (pid, seq)
    if len(sizes) != 3 or len({v[0] for v in sizes.values()}) != 1 or len({v[1] for v in sizes.values()}) != 3:
        raise ValueError("Missing or ambiguous logcat report")
    return sizes[b"main"][0]


def observe(origin, *, retain=False):
    """Collect early records before log rotation. Defer full scans until exit."""
    def elapsed():
        return time.monotonic() - origin

    ui = load("check-h4-systemui")
    if not 0 <= elapsed() < 5:
        raise ValueError("Expected a new KVM run")
    early, events, controller = set(), set(), set()
    art = None
    initial = None
    with policy["nav"]["guest_memory"](Path.cwd()) as mem:
        if retain:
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
            early.update((b"ActivityManager", r) for r in activity if task in r[-1] or name in r[-1])
            events.update(decoder["process_events"](mem, initial, task))
            controller.update(decoder["process_events"](mem, initial, name))
            early.update((b"SystemUIBootTiming", r)
                         for r in decoder["text_entries"](mem, b"SystemUIBootTiming")
                         if r[-1].startswith(b"StartServices took"))
            preopt = load("verify-preopt-vm")
            art = preopt["observe_art"](mem, initial)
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
        ids = {r[1] for r in decoder["text_entries"](mem, b"ActivityManager") if r[0] == 1000}
        if len(ids) != 1:
            raise ValueError("No unique system server")
        server = ids.pop()
        if retain and server != initial:
            raise ValueError("System server changed before unlock")
        for due in (24.4, 25.7, 27.25, 28.8):
            time.sleep(max(0, due - elapsed()))
            if ui["launcher_focused"](mem, server, 0):
                focus = elapsed()
                if focus < 30:
                    print("Launcher focus observed", server, focus, flush=True)
                    return early, server, events, focus, controller, art
                break
    raise ValueError("No focus seen before 30 seconds")


def timing(boot, data, rows, focus):
    if boot["trial"] in ("651", "652", "654", "656", "658", "659"):
        targets = [points for name, points, _ in data["events"] if name == "Settings"]
        if len(targets) != 1 or len(targets[0]) != 1 or targets[0][0][1:] != [118, 168]:
            raise ValueError("Settings shifted in the system keyboard grid")
    if (boot["trial"] not in ("642", "646", "647", "648", "649", "650", "651", "652", "654", "656", "658", "659") or not 0 < boot["policy_registered"] < 10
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
        evidence = set(), int(match[1]), set(), float(match[2]), set(), None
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
         "--require-clear", *(["--launch-composer"] if trial in ("648", "649", "650", "651", "652", "654", "656", "658", "659") else []), sub],
        env=dict(os.environ, J72T_VM_PANEL_TIMING="1")))
    report = timing(boot, data, rows, focus)
    comp = load("audit-h4-composer")
    with policy["nav"]["guest_memory"](work) as mem:
        print("Verified three 8 MiB log rings from shell PID", ring_writer(decoder["text_entries"](mem, b"J72VmRings")))
        policy["verify"](mem, evidence[:4])
        # Keep the same strict binary/text matching and LMKD checks when
        # Android rotates the first events chunk during a cold app launch.
        early, server, _, _, controller, art = evidence
        pressure = load("verify-h4-pressure-vm")
        final, manager = decoder["controller_records"](mem, server, pressure["CONTROLLER"])
        manager.extend(row for tag, row in early if tag == b"ActivityManager")
        info = pressure["check"](server, controller.union(final), manager,
                                 decoder["text_entries"](mem, b"lowmemorykiller"))
        print("PASS Permission Controller PID, bind, LMKD PID, monitors and later kills", *info)
        entries, layers = comp["entries"](mem), comp["layouts"](mem)
        if trial in ("654", "656", "658", "659"):
            report["shade"] = comp["shade_frames"](entries, history, layers, boot)
        if trial in ("652", "654", "656", "658", "659"):
            pid, total = band_work(decoder["text_entries"](mem,b"drmhwc"))
            load("h4-vm-pacing")["confirm"](mem, b"init.svc_debug_pid.vendor.hwcomposer-3", str(pid).encode())
            report["shared_draws_min"] = total
        if trial in ("648", "649", "650", "651", "652", "654", "656", "658", "659"):
            report["launch"] = comp["launch_frames"](entries, history, layers, data,
                                                    require_scale=trial in ("649", "650", "651", "652", "654", "656", "658", "659"))
        pairs = data.get("scroll_pairs", 1)
        if type(pairs) is not int or pairs not in (1, 3):
            raise ValueError("Unexpected scroll count")
        if trial in ("658", "659"):
            if trial == "659":
                load("h4-vm-pacing")["confirm_properties"](mem, "shift")
                report["sf_offset_ns"] = 4_000_000
            canvas = load("audit-h4-canvas-map")
            settings = load("audit-h4-timeline")["settings_process"](load("check-h4-systemui"), mem)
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
                                     refresh_gaps=stats["refresh_gaps"],
                                     first_change_ms=row["first_change_ms"],
                                     longest_gap_ms=row["max_gap_without_capture_loss_ms"])
            if trial in ("658", "659"):
                report[direction]["canvas"] = canvas["window_draws"](draws, history, row["drm"])
        load("verify-preopt-vm")["verify"](mem, art)
    for script, *args in (("audit-graphics-services.py", "--panel", work),
                          ("verify-extservices-vm.py", path),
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
    if trial not in ("642", "646", "647", "648", "649", "650", "651", "652", "654", "656", "658", "659"):
        raise ValueError("Expected trial 642, 646, 647, 648, 649, 650, 651, 652, 654, 656, 658 or 659")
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
        if trial in ("648", "649", "650", "651", "652", "654", "656", "658", "659"):
            os.environ["J72T_VM_HOME_COMPOSER"] = "1"
        os.environ.update(J72T_VM_TABLET_STYLE="1", J72T_VM_LAUNCHER_CANVAS="1")
        audit(work/"ram", args.check or args.follow, trial, evidence)
