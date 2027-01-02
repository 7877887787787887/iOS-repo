"""Check a stopped cached H4 guest after a standard three-pair cold boot tour."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
# Do not schedule any of these RAM scans concurrently with the input test.
CHECKS = (
    ("verify-pvr-full-vm.py", "--pvr-bridge"),
    ("verify-pvr-pitch-vm.py", "--bind"),
    ("verify-app-buffer-vm.py", "--pvr-import"),
    ("verify-app-yuv-vm.py", "--success"),
    ("verify-preopt-vm.py",),
    ("verify-extservices-vm.py",),
    ("verify-h4-pressure-vm.py",),
    ("read-vm-logd.py", "--check-exit"),
)
SWIPES = ("down", "up", "down2", "up2", "down3", "up3")


def stopped(path):
    work = path.parent
    if (path.name != "ram" or path.resolve(strict=True) != path or work.parent != Path("/dev/shm")
            or not re.fullmatch(r"j72t-staged-[a-zA-Z0-9]{8}", work.name)
            or work.stat().st_uid != os.getuid() or work.stat().st_mode & 0o077
            or not path.is_file() or path.stat().st_size != 2 << 30
            or any(os.path.lexists(work / s) for s in ("state.sock", "wake.sock"))):
        raise ValueError("Expected a stopped private H4 VM with retained memory")


def verify_route(data, recorder):
    if data.get("scroll_pairs") != 3:
        raise ValueError("Three scroll pairs required")
    route = recorder["scroll_route"](3)
    events = data["events"]
    if len(events) == len(route) + 1:
        route.insert(2, recorder["TIP_TAP"])
    due = 1.7
    for (label, points, up), (name, _, y, end, hold, interval) in zip(events, route, strict=True):
        start = points[0][0]
        expected = recorder["moves"](y, end, hold) if y != end else 0
        if (label != name or len(points) != expected + 1 or not -.01 <= start - due <= .10
                or not -.01 <= up - start - hold <= .10):
            raise ValueError("Unexpected gesture or idle period")
        due = start + interval
    if not -.01 <= data["duration"] - due <= .10:
        raise ValueError("Truncated or extended tour")


def link_frames(boot, data, history):
    times = {row[0]: row[4] for row in history}
    if len(times) != len(history):
        raise ValueError("Duplicate DRM sequence")
    for stream in (boot, data):
        for (_, seq), stamp in zip(stream["frames"], stream["guest_ns"], strict=True):
            if type(stamp) is not int or stamp <= 0 or times.get(seq) != stamp:
                raise ValueError("Frame from a different guest timeline")
    if boot["frames"][-1][1] > data["frames"][0][1]:
        raise ValueError("Overlapping boot and tour frame history")


def summarize(boot, data, rows, composer):
    home, checked, focus = boot["home"], boot["boot_checked"], boot["focus"]
    if not 0 < home <= checked <= focus <= boot["duration"] or focus >= 30:
        raise ValueError("Expected verified, focused Home in under 30 seconds")
    if not composer.get("direct") or any(row["black_frames"] for row in rows.values()):
        raise ValueError("Missing direct composition or black frames")
    results = {}
    for key in SWIPES:
        row = rows[key]
        if (row["missed_captures"] or row["drm"]["commits"] != composer[key]["commits"]
                or row["changes"] < 3):
            raise ValueError("Unconfirmed motion for " + key)
        results[key] = {k: row[k] for k in ("guest_changes_per_s", "max_gap_without_capture_loss_ms",
                                            "first_change_ms", "changes")}
    drawer = boot["duration"] + data["events"][0][1][0][0] + rows["drawer"]["first_ms"]/1000
    return dict(home_s=home, boot_confirmed_by_s=checked, focus_s=focus, drawer_s=drawer,
                frames=len(data["frames"]), swipes=results)


def audit(path, folder, profile=None, map_mode=None, *, home_composer=False, transitions=False,
          keyboard=False, probe690=False, probe706=False):
    if probe690 and probe706:
        raise ValueError("Choose a single graphics probe")
    if (probe690 or probe706) and not keyboard:
        raise ValueError("Graphics probes require keyboard verification")
    if keyboard and not transitions:
        raise ValueError("Keyboard profile requires transition verification")
    if transitions and not home_composer:
        raise ValueError("Transitions require Home compositor verification")
    stopped(path)
    if probe706:
        images = runpy.run_path(str(HERE / "derive-h4-motion-vm.py"))
        images["check"]((path.parent / "guest.gz").read_bytes(), images["PROBE_TILES"].ramdisk)
    tour = runpy.run_path(str(HERE / "audit-h4-tour.py"))
    video = runpy.run_path(str(HERE / "render-h4-tour.py"))
    comp = runpy.run_path(str(HERE / "audit-h4-composer.py"))
    boot = json.loads((folder / "tour.json").read_text())
    sub = folder / "tour"
    data = json.loads((sub / "tour.json").read_text())
    video["boot_timeline"](boot)
    tour["timings"](data)
    verify_route(data, tour["recorder"])
    history = json.loads((sub / "commits.json").read_text())
    link_frames(boot, data, history)
    seq, = [k for t, k in boot["frames"] if t == boot["home"]]
    pixel = folder / f"{seq}.rgb"
    if (pixel.is_symlink() or not pixel.is_file() or pixel.stat().st_size != tour["size"]
            or not tour["checks"]["vk"]["launcher_sample"]("AR24", pixel.read_bytes())):
        raise ValueError("Home pixels missing from timed boot")
    layout = "transitions" if transitions else "home" if home_composer else None
    if keyboard:
        layout = "probe690" if (probe690 or probe706) else "keyboard"
    rows, composer = comp["audit"](path, sub, direct=True, include_tour=True, profile=layout)
    result = summarize(boot, data, rows, composer)
    if home_composer:
        if profile != "shift" or map_mode != "hold":
            raise ValueError("Home composer requires the shift profile and retained Canvas mappings")
        result["routes"] = composer["routes"]
    if map_mode and ("timeline" not in data or profile != "shift"):
        raise ValueError("Canvas measurements need the timed shift profile")
    if "timeline" in data:
        timeline = runpy.run_path(str(HERE / "audit-h4-timeline.py"))
        result["timeline"] = timeline["audit"](path.parent, data, rows, history, SWIPES, comp, map_mode)
    if profile is not None:
        pacing = runpy.run_path(str(HERE / "h4-vm-pacing.py"))
        if profile not in pacing["OFFSETS"]:
            raise ValueError("Expected an explicit cached compositor scheduling profile")
        nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
        with nav["guest_memory"](path.parent) as mem:
            pacing["confirm_properties"](mem, profile)
            if probe706:
                frames, layers = comp["entries"](mem), comp["layouts"](mem)
                saved, tiles = {}, {}
                copies = comp["copy_entries"](mem, frames, saved=saved, tiles=tiles)
                result["copy_release"] = comp["copy_report"](
                    copies, frames, history, rows, tiles=tiles, layers=layers)
                result["still"] = comp["still_report"](saved, layers)
        result["settings"] = pacing["OFFSETS"][profile]
        result["refresh_gaps"] = {key: composer[key]["refresh_gaps"] for key in SWIPES}
        if any(not data for data in result["refresh_gaps"].values()):
            raise ValueError("Missing requested presentation timestamps")
    if probe706:
        stopped(path)
        result["services"] = json.loads(subprocess.check_output(
            [sys.executable, "-IB", HERE / "audit-graphics-services.py", "--panel-probes", path.parent]))
    for script, *args in CHECKS:
        stopped(path)
        subprocess.run([sys.executable, "-IB", HERE / script, *args, path], check=True, stdout=sys.stderr)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ram", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--profile", help="Require the named cached scheduling profile in guest properties")
    parser.add_argument("--canvas-map", choices=("trace", "hold"))
    parser.add_argument("--home-composer", action="store_true")
    parser.add_argument("--transitions", action="store_true")
    parser.add_argument("--keyboard", action="store_true", help="Allow trial 632 screen layouts")
    probes = parser.add_mutually_exclusive_group()
    probes.add_argument("--probe706", action="store_true", help="Check the 699 tile compositor on the 637 probe build")
    probes.add_argument("--probe690", action="store_true", help="Check 686 compositor on the 637 probe build")
    args = parser.parse_args()
    for key in list(os.environ):
        if key.startswith("J72T_VM_") and key != "J72T_VM_NATIVE_SCAN":
            del os.environ[key]
    for key in ("TABLET_STYLE", "LAUNCHER_CANVAS", "APP_CANVAS", "PANEL_TIMING", "CLOCK_CANVAS"):
        os.environ["J72T_VM_"+key] = "1"
    if args.home_composer:
        os.environ["J72T_VM_HOME_COMPOSER"] = "1"
    print(json.dumps(audit(args.ram.absolute(), args.capture, args.profile, args.canvas_map,
                           home_composer=args.home_composer, transitions=args.transitions,
                           keyboard=args.keyboard, probe690=args.probe690, probe706=args.probe706), indent=2))
