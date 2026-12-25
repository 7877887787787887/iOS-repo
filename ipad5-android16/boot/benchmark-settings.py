"""Open Settings with Meta+I on a disposable J72t VM and time the captured frames."""
import json
from pathlib import Path
import runpy
import socket
import sys
import time


def measure(destination):
    helpers = runpy.run_path(str(Path(__file__).with_name("capture-vm-frame.py")))
    command = helpers["command"]
    destination.mkdir(mode=0o700, exist_ok=False)
    helpers["capture"](destination / "before.png")
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(10)
        sock.connect("control.sock")
        with sock.makefile("rwb", buffering=0) as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("Missing QMP greeting")
            command(stream, "qmp_capabilities")
            if not command(stream, "query-status")["running"]:
                raise RuntimeError("Guest is not running")
            if not any(m["name"] == "QEMU Virtio Tablet" and m["current"]
                       for m in command(stream, "query-mice")):
                raise RuntimeError("Expected the J72t VirtIO tablet")
            start = time.monotonic()
            command(stream, "send-key", keys=[{"type": "qcode", "data": k}
                                              for k in ("meta_l", "i")],
                    **{"hold-time": 200})
    with (destination / "timings.tsv").open("x") as times:
        print("file\trequest_seconds\tcomplete_seconds", file=times)
        for seconds in (1, 3, 5, 8, 12, 16, 20, 26, 32, 40, 55):
            time.sleep(max(0, start + seconds - time.monotonic()))
            path = destination / f"frame-{seconds:02}.png"
            request = time.monotonic() - start
            helpers["capture"](path)
            elapsed = time.monotonic() - start
            print(f"{path.name}\t{request:.3f}\t{elapsed:.3f}", file=times, flush=True)
    print("Inspect the frames to distinguish a splash, a transition and the Settings list.")


if __name__ == "__main__":
    measure(Path(sys.argv[1]))
