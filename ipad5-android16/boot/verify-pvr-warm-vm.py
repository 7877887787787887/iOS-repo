"""Correlate controlled mapper waits with Android app import and bind results."""
import argparse
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
probe = runpy.run_path(str(HERE / "verify-pvr-pitch-vm.py"))
MODES = {"control": (75000, 50, "timeout"), "delay": (75000, 150, "resolved"),
         "stall": (225000, 150, "timeout")}
TARGET = "format=1 width=1233 height=48 ahb=5120 image=5120"
TRACE = re.compile(r"fourcc=34324241 width=1233 height=48 pitch=5120 first=0 "
                   r"delay_us=(\d+) limit_ms=(\d+) elapsed_us=(\d+) result=(\w+)")


def read(mem):
    yield from probe["records"](mem)
    decoder = runpy.run_path(str(HERE / "read-vm-logd.py"))

    def trace_tail(ram, start, header):
        return decoder["tagged_continuation"](
            ram, start, header, b"\x04J72M5Trace\0",
            (b"\x04J72M5Time\0", b"\x04J72PvrPitch\0", b"\x04J72PvrBind\0", b"\x05MESA\0"))

    for tag in ("J72M5Trace", "J72M5Time"):
        for uid, pid, seq, level, msg in decoder["text_entries"](
                mem, tag.encode(), continuation=trace_tail if tag == "J72M5Trace" else None):
            if not msg.isascii() or b"\0" in msg:
                raise ValueError(f"Unresolved timing record at sequence {seq}")
            yield uid, pid, seq, level, tag, msg.decode("ascii")


def check(records, mode):
    delay, limit, outcome = MODES[mode]
    rows = sorted(set(records), key=lambda r: r[2])
    app = [r for r in rows if r[4] in probe["TAGS"]]
    if (not app or len(set(r[2] for r in rows)) != len(rows)
            or len(set(r[:2] for r in app)) != 1):
        raise ValueError("Ambiguous app process or sequence")
    uid, pid = app[0][:2]
    if not 10000 <= uid < 100000 or pid <= 0 or app[0][3:] != (
            4, "J72AppBuffer", f"PASS real RGBA and RGBX hardware buffers uid={uid}"):
        raise ValueError("Missing ordinary app allocation")
    delayed = [r for r in rows if r[4] == "J72M5Trace" and " delay_us=0 " not in r[5]]
    if len(delayed) != 1 or delayed[0][:2] != (uid, pid) or delayed[0][3] != 4:
        raise ValueError("Expected exactly one delayed call from the same app")
    trace = delayed[0]
    match = TRACE.fullmatch(trace[5])
    if (not match or (int(match[1]), int(match[2]), match[4]) != MODES[mode]
            or int(match[3]) < (delay if outcome == "resolved" else 1000 * limit)):
        raise ValueError("Unexpected timing or resolver outcome")
    target = [r for r in app if r[4] == "J72PvrPitch" and r[5].startswith(TARGET + " ")]
    if len(target) != 1 or not app[0][2] < trace[2] < target[0][2] or target[0][3] != 4:
        raise ValueError("Missing ordered import result")
    if outcome == "resolved":
        probe["check"](app, bind=True)
        if any(r[4] == "J72M5Trace" and not r[5].endswith(" result=resolved") for r in rows):
            raise ValueError("Another lookup failed during the delayed run")
    else:
        if (target[0][5] != TARGET + " result=-1000072003 stage=13"
                or app[-1][3:] != (5, "J72AppPvrBridge",
                                     f"UNAVAILABLE app ICD mapper lookup stage=113 uid={uid}")
                or any(r[4] == "J72AppPvrImport" or
                       (r[4] == "J72PvrBind" and r[5].startswith("format=1 width=1233 "))
                       for r in app)):
            raise ValueError("Timeout did not reject the padded image")
        if not any(r[2] > target[0][2] and r[3:] == (
                4, "J72PvrPitch", "format=5 width=1536 height=2048 ahb=6144 image=6144 result=0 stage=0")
                for r in app):
            raise ValueError("No subsequent full-size recovery")
    return int(match[3])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=tuple(MODES))
    parser.add_argument("ram", type=Path)
    args = parser.parse_args()
    path = args.ram.absolute()
    if (path.name != "ram" or path.parent.parent != Path("/dev/shm")
            or not re.fullmatch("j72t-staged-[a-zA-Z0-9]{8}", path.parent.name)
            or path.resolve(strict=True) != path or path.parent.stat().st_mode & 0o077):
        raise SystemExit("Expected a private staged VM memory file")
    guest = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))["guest_memory"]
    with guest(path.parent) as mem:
        us = check(read(mem), args.mode)
    print("Delayed import and all six pairs passed" if args.mode == "delay"
          else "Confirmed expected import rejection and later recovery", us, "us")
