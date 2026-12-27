"""Send one test action to the disposable J72t guest's local QMP socket."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import socket
import time

command = runpy.run_path(str(Path(__file__).with_name("capture-vm-frame.py")))["command"]


def tap(stream, x, y):
    if not (0 <= x < 384 and 0 <= y < 512):
        raise ValueError("Expected a point on the 384 by 512 VKMS preview")
    move = [dict(type="abs", data=dict(axis=a, value=round(v * 32767 / n)))
            for a, v, n in (("x", x, 383), ("y", y, 511))]
    down, up = [dict(type="btn", data=dict(button="left", down=state)) for state in (True, False)]
    command(stream, "input-send-event", events=move + [down])
    try:
        time.sleep(0.08)
    finally:
        command(stream, "input-send-event", events=[up])


def send(work, point=None):
    path = work.resolve(strict=True)
    endpoint = path / "wake.sock"
    if (path.parent != Path("/dev/shm") or not re.fullmatch("j72t-staged-[A-Za-z0-9]{8}", path.name)
            or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077
            or not (path / "input-enabled").is_file() or not (path / "preview-enabled").is_file()
            or (point and not (path / "touch-enabled").is_file())
            or endpoint.is_symlink() or not endpoint.is_socket() or endpoint.stat().st_uid != os.getuid()):
        raise ValueError("Expected a private input-enabled J72t VM")
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(4)
        sock.connect(str(endpoint))
        with sock.makefile("rwb", buffering=0) as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("Missing QMP greeting")
            command(stream, "qmp_capabilities")
            if not command(stream, "query-status")["running"]:
                raise RuntimeError("VM is stopped")
            if point:
                if not any(m["current"] and m["absolute"] and m["name"] == "QEMU HID Tablet"
                           for m in command(stream, "query-mice")):
                    raise RuntimeError("Missing QEMU absolute input")
                tap(stream, *point)
            else:
                keys = [dict(type="qcode", data=k) for k in ("meta_l", "i")]
                command(stream, "send-key", keys=keys, **{"hold-time": 150})
    print("Input delivered to QEMU. Inspect a new frame to verify the response.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guest", type=Path)
    opts = parser.add_mutually_exclusive_group(required=True)
    opts.add_argument("--tap", nargs=2, type=int, metavar=("X", "Y"))
    opts.add_argument("--settings", action="store_true")
    args = parser.parse_args()
    send(args.guest, args.tap)
