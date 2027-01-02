"""Time three VM-only Launcher3 taps up to the first changed VKMS frame."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import struct
import zipfile

HERE = Path(__file__).resolve().parent
taps = runpy.run_path(str(HERE / "compare-h4-taps.py"))
timeline = runpy.run_path(str(HERE / "audit-h4-timeline.py"))
ms = timeline["ms"]


MAP_EVENT = struct.Struct("<8s4IQ4q")
MAP_TAG = b"J7CHMAP1"


def map_records(mem, offsets, pid):
    records = set()
    for pos in offsets(mem, MAP_TAG, 0):
        if pos % 64 or pos+MAP_EVENT.size > len(mem):
            continue
        tag, *row = MAP_EVENT.unpack_from(mem, pos)
        if tag == MAP_TAG and row[1] == pid and 0 < row[0] <= 1024:
            records.add(tuple(row))
    if not 0 < len(records) <= 1024:
        raise ValueError("No usable launcher mapping data")
    return sorted(records)


def collect(*, maps=False):
    """Emit only numeric launcher records from the stopped private guest."""
    history = runpy.run_path(str(HERE / "audit-h4-history.py"))
    work = Path.cwd()
    history["cold"]["stopped"](work/"ram")
    digest = hashlib.sha256((work/"guest.gz").read_bytes()).hexdigest()
    trial = history["keyguard"]["GUESTS"].get(digest)
    if trial not in ("667", "668", "669", "670") or (maps and trial == "667"):
        raise ValueError("Expected the VM timing ramdisk")
    with history["policy"]["nav"]["guest_memory"](work) as mem:
        entries = history["decoder"]["text_entries"](mem, b"J72PressNs")
        records = [[uid, pid, seq, level, msg.decode("ascii")]
                   for uid, pid, seq, level, msg in sorted(set(entries))
                   if re.fullmatch(rb"[0-9]+ [0-9]+ [0-9]+ [0-9]+", msg)]
        stamps = parse(records)
        if maps:
            return map_records(mem, history["decoder"]["literal_offsets"], stamps[0][1])
    return records


def parse(records):
    rows = []
    for uid, pid, seq, level, msg in records:
        if (not all(type(n) is int and n > 0 for n in (uid, pid, seq, level))
                or not 10000 <= uid <= 19999 or level != 4
                or not re.fullmatch(r"[1-9][0-9]{0,15}( [1-9][0-9]{0,15}){3}", msg)):
            raise ValueError("Unexpected VM launcher record")
        down, received, draw, callback = map(int, msg.split())
        if not down <= received <= draw <= callback:
            raise ValueError("Unordered press timestamps")
        rows.append((seq, pid, uid, down, received, draw, callback))
    rows.sort()
    if (len(rows) < 3 or len({r[1:3] for r in rows}) != 1
            or any(x[0] >= y[0] or x[-1] >= y[3] for x, y in zip(rows, rows[1:]))):
        raise ValueError("Incomplete or conflicting launcher records")
    return rows


def draw_interval(records, pid, draw, post, *, held):
    """Require the exact launcher Canvas lock and unlock inside this press."""
    canvas = runpy.run_path(str(HERE / "audit-h4-canvas-map.py"))
    if (not 0 < len(records) <= 1024
            or any(len(r) != 9 or any(type(n) is not int for n in r) for r in records)):
        raise ValueError("Invalid launcher buffer records")
    pairs, _ = canvas["pair"](records, pid)
    found = canvas["match"](pairs, post)
    if not found:
        raise ValueError("Missing launcher unlock")
    end, (serial, handle, fresh, retained, lock, wall, cpu, unlock) = found
    begin = end - lock - wall - unlock
    inside = [r for r in records if draw <= r[5] <= post]
    if (not draw <= begin < end <= post or retained != held or len(inside) != 2
            or sorted(r[0] for r in inside) != [serial, serial+1]):
        raise ValueError("Conflicting launcher draw")
    return dict(map_serial=serial, retained=retained, fresh=fresh,
                predraw_to_map_ms=ms(begin-draw), lock_ms=ms(lock),
                locked_ms=ms(wall), locked_cpu_ms=ms(cpu), unlock_ms=ms(unlock),
                unlock_to_post_ms=ms(post-end))


def match(rows, sample, hwc, commit, *, maps=None, held=False):
    # The preview sequence and direct route are checked in feedback_phases.
    seq, _, validate, _, _, _, done, expected, _, _ = hwc
    flip = commit[6]
    candidates = [r for r in rows if 0 < validate-r[3] < 500_000_000]
    if len(candidates) != 1:
        raise ValueError(f"No unique press preceding frame {seq}")
    index, pid, uid, down, received, draw, callback = candidates[0]
    displays = timeline["unique"](sample["display"], 7, 3)
    if expected not in displays:
        raise ValueError(f"Missing display history for {seq}")
    token, pred, deadline, _, wake, end, signal = displays[expected]
    if (not 0 < token < 1 << 40 or not 0 < pred < deadline == expected
            or not 0 < wake <= validate <= done <= end
            or not wake < signal <= flip or flip-signal >= timeline["PERIOD"]):
        raise ValueError(f"Display timing conflicts with frame {seq}")
    # Later transition frames can legitimately include separate surfaces
    # for one PID. Require one buffer for the actual press frame and check
    # for any earlier post that could have responded to the same press.
    own = [r for r in sample["surface"] if r[:2] == [pid, uid]]
    if any(len(r) != 13 or not all(type(n) is int for n in r) for r in own):
        raise ValueError("Invalid launcher surface record")
    surfaces = timeline["unique"]([r for r in own if r[10] == signal], 13, 10)
    if signal not in surfaces:
        raise ValueError(f"Missing launcher surface for {seq}")
    _, _, layer, app_token, start, due, target, begin, post, acquired, _, desired, _ = surfaces[signal]
    if (layer <= 0 or (app_token, start, due, target, begin) != (-1, 0, 0, 0, 0)
            or not draw <= desired <= post == acquired <= validate
            or any(draw <= s[8] < post for s in own)):
        raise ValueError(f"Unexpected first launcher post at {seq}")
    result = dict(log_seq=index, down_to_delivery_ms=ms(received-down),
                delivery_to_predraw_ms=ms(draw-received), predraw_to_post_ms=ms(post-draw),
                post_to_validate_ms=ms(validate-post), validate_to_flip_ms=ms(flip-validate),
                down_to_flip_ms=ms(flip-down))
    if maps is not None:
        result.update(draw_interval(maps, pid, draw, post, held=held))
    return result


def audit(capture, logs):
    raw = taps["Capture"](capture)
    try:
        phases = taps["feedback_phases"](raw, logs)
        taps["app_screens"](raw)
    finally:
        if raw.archive:
            raw.archive.close()
    with zipfile.ZipFile(logs) as z:
        trial = json.loads(z.read("tour.json"))["trial"]
        if len(set(z.namelist())) != len(z.namelist()) or trial not in ("667", "668", "669", "670"):
            raise ValueError("Expected launcher timing logs")
        data = json.loads(z.read("tour/tour.json"))
        stamps = parse(json.loads(z.read("press-stamps.log")))
        maps = None if trial == "667" else json.loads(z.read("launch-map.log"))
        records = json.loads(z.read(f"frames{trial}.log"))
        hwc = {r[0]: r for r in records}
        if len(hwc) != len(records):
            raise ValueError("Ambiguous composer sequence")
        commits = timeline["unique"](json.loads(z.read("tour/commits.json")), 7, 0)
    previous = 0
    for app in taps["APPS"]:
        result = phases[app]
        seq = result["seq"]
        sample = data["launch_timeline"][app]
        if sample["after_contact_s"] <= raw.metrics[app]["response"]:
            raise ValueError("Scan started before the visible response")
        result.update(match(stamps, sample, hwc[seq], commits[seq], maps=maps, held=trial == "669"))
        if result["log_seq"] <= previous:
            raise ValueError("Repeated or reordered launch timing")
        previous = result["log_seq"]
        result.update(screen_ms=round(1000*raw.metrics[app]["screen"], 3),
                      screen_missed=raw.metrics[app]["screen_missed"])
    return phases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--collect", action="store_true")
    mode.add_argument("--maps", action="store_true")
    parser.add_argument("capture", nargs="?", type=Path)
    parser.add_argument("logs", nargs="?", type=Path)
    args = parser.parse_args()
    if args.collect or args.maps:
        if args.capture or args.logs:
            parser.error("Use --collect or --maps by itself in the stopped VM directory")
        print(json.dumps(collect(maps=args.maps)))
        raise SystemExit
    if not (args.capture and args.logs):
        parser.error("Supply a capture and the corresponding logs ZIP")
    os.environ.update(J72T_VM_TABLET_STYLE="1", J72T_VM_LAUNCHER_CANVAS="1",
                      J72T_VM_APP_CANVAS="1", J72T_VM_CLOCK_CANVAS="1")
    print(json.dumps(audit(args.capture, args.logs), indent=2))
