"""Record a cold H4 VM boot and navigation, including any first-run taskbar tip."""
import json
import os
from pathlib import Path
import re
import runpy
import socket
import struct
import sys
import time


HERE = Path(__file__).resolve().parent
tour = runpy.run_path(str(HERE / "record-h4-tour.py"))
vk = tour["vk"]
nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
check = runpy.run_path(str(HERE / "check-h4-systemui.py"))


def boot(work, dest, origin):
    frames, pixels, stamps = [], [], []
    home = boot_checked = focus = record = None
    with nav["guest_memory"](work) as ram:
        with memoryview(ram)[vk["OFFSET"]:vk["OFFSET"] + vk["SIZE"]] as window:
            while time.monotonic() - origin < 60:
                seq, = struct.unpack_from("<I", window)
                if seq and not seq & 1 and (not frames or seq > frames[-1][1]):
                    sample = vk["sample"](window)
                    if sample:
                        update, _, fmt, guest, rgb = sample
                        stamp = time.monotonic() - origin
                        if len(frames) >= 600:
                            raise ValueError("Boot capture limit")
                        frames.append((stamp, update * 2))
                        pixels.append(rgb)
                        stamps.append(round(guest * 1e9))
                        if home is None and vk["launcher_sample"](fmt, rgb):
                            home = stamp
                            print(f"Rendered Home at {home:.4f} s", flush=True)
                            nav["require_boot"](ram, check["decoder"])
                            boot_checked = time.monotonic() - origin
                            print(f"Boot completion and enforcing SELinux confirmed by {boot_checked:.4f} s", flush=True)
                            record = check["service_record"](ram)
                if record and check["launcher_focused"](ram, *record[:2]):
                    focus = time.monotonic() - origin
                    print(f"Launcher focus observed at {focus:.4f} s", flush=True)
                    break
                time.sleep(.003 if home is None else .05)
            else:
                raise TimeoutError("No rendered and focused Home within 60 seconds")

            with socket.socket(socket.AF_UNIX) as sock:
                sock.settimeout(5)
                sock.connect(str(work / "state.sock"))
                with sock.makefile("rwb", buffering=0) as stream:
                    if "QMP" not in json.loads(stream.readline()):
                        raise RuntimeError("Invalid QMP greeting")
                    tour["command"](stream, "qmp_capabilities")
                    if not tour["command"](stream, "query-status")["running"]:
                        raise RuntimeError("Guest stopped")
                    try:
                        output = dest / "tour"
                        output.mkdir(mode=0o700)
                        start = tour["record"](window, stream, output, first_launch=True)
                    finally:
                        tour["command"](stream, "quit")
            data = dict(frames=frames, duration=start - origin, guest_ns=stamps,
                        home=home, boot_checked=boot_checked, focus=focus)
            tour["save_capture"](dest, data, pixels)
            tour["save_timing"](output, lambda offset, size: ram[offset:offset + size])
            if check["service_record"](ram) != record or not check["launcher_focused"](ram, *record[:2]):
                raise ValueError("SystemUI changed or Launcher lost focus")
            if check["decoder"]["check_exit"](ram):
                raise ValueError("Guest exit scan failed")
            print("PASS enforcing Android boot, same SystemUI and final launcher focus")


if __name__ == "__main__":
    os.umask(0o077)
    work = Path.cwd()
    if len(sys.argv) != 3:
        raise SystemExit("Expected LAUNCH_MONOTONIC_NS NEW_PRIVATE_CAPTURE_DIRECTORY")
    origin = int(sys.argv[1]) / 1e9
    endpoint = work / "state.sock"
    if (not 0 <= time.monotonic() - origin < 5 or work.parent != Path("/dev/shm")
            or not re.fullmatch(r"j72t-staged-[a-zA-Z0-9]{8}", work.name)
            or work.stat().st_uid != os.getuid() or work.stat().st_mode & 0o077
            or not all((work / flag).is_file() for flag in
                       ("adbe-preview", "touch-enabled", "input-enabled", "preview-enabled", "h4-selftest"))):
        raise SystemExit("Expected a newly launched private disposable H4 VM")
    while not endpoint.exists() and time.monotonic() - origin < 5:
        time.sleep(.01)
    if endpoint.is_symlink() or not endpoint.is_socket() or endpoint.stat().st_uid != os.getuid():
        raise SystemExit("Invalid VM input endpoint")
    for name in ("TABLET_STYLE", "LAUNCHER_CANVAS", "APP_CANVAS", "CLOCK_CANVAS", "BOUND_TABLET"):
        os.environ["J72T_VM_" + name] = "1"
    dest = Path(sys.argv[2])
    dest.mkdir(mode=0o700)
    boot(work, dest, origin)
