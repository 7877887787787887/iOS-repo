"""Select Samsung Home once in the disposable English 1024x768 guest."""
import hashlib
import json
from pathlib import Path
import runpy
import socket
import tempfile
import time


frame = runpy.run_path(str(Path(__file__).with_name("capture-vm-frame.py")))
command = frame["command"]


def signature(rgb, x, y, width, height):
    rows = (rgb[(row * 1024 + x) * 3:(row * 1024 + x + width) * 3]
            for row in range(y, y + height))
    return hashlib.sha256(b"".join(rows)).hexdigest()[:24]


def action(rgb):
    # Match the title, both launcher labels and button state before Enter.
    if len(rgb) != 1024 * 768 * 3:
        raise ValueError("Unexpected RGB size")
    if signature(rgb, 290, 483, 152, 21) != "add10ad44ae09c59c7a34087":
        return None
    samsung = signature(rgb, 316, 546, 110, 23)
    quickstep = signature(rgb, 316, 600, 110, 24)
    once = signature(rgb, 582, 654, 79, 44)
    if quickstep == "ba59c036e336e629befd9eb1":
        if samsung == "f638a91671a6705f2e34778c" and once == "d7dc5759563a13f8cf4874ca":
            return "confirm"
        if samsung == "f21ea3818ec5435b82926af5" and once == "a35553fb739f278a9b6d02a8":
            return "select"
        if samsung == "92164388c4168beb40af98f6" and once == "a35553fb739f278a9b6d02a8":
            return "tab"
    if (quickstep == "6f803b4d3a9568472a24132d" and samsung == "92164388c4168beb40af98f6"
            and once == "a35553fb739f278a9b6d02a8"):
        return "up"
    return None


def choose():
    cwd = Path.cwd()
    if (cwd.parent != Path("/dev/shm") or not cwd.name.startswith("nvme-vm-")
            or not Path("home.label").is_file() or not Path("control.sock").is_socket()
            or "34df0e7a9f1cf1892e45c056b4973cd81ccf148a4050d11aea4ac5a65f900a42"
            not in Path("signer.txt").read_text()):
        raise ValueError("Expected the private Home VM directory")
    with socket.socket(socket.AF_UNIX) as sock, tempfile.TemporaryDirectory(dir=".") as tmp:
        sock.settimeout(8)
        sock.connect("control.sock")
        file = Path(tmp).resolve() / "screen.ppm"
        with sock.makefile("rwb", buffering=0) as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("Missing QMP greeting")
            command(stream, "qmp_capabilities")
            previous = None
            sent = set()
            if Path("SamsungOnce.png").exists():
                raise SystemExit("A selection has already been recorded")
            for _ in range(24):
                command(stream, "screendump", filename=str(file))
                data = file.read_bytes()
                header = b"P6\n1024 768\n255\n"
                if not data.startswith(header):
                    raise ValueError("Unexpected display profile")
                current = action(data[len(header):])
                if current and current == previous and current not in sent:
                    sent.add(current)
                    if current == "confirm":
                        with open("SamsungOnce.png", "xb") as out:
                            out.write(frame["png"](data))
                    key = "ret" if current in ("select", "confirm") else current
                    command(stream, "send-key", keys=[{"type": "qcode", "data": key}], **{"hold-time": 120})
                    print(current, flush=True)
                    if current == "confirm":
                        return
                    previous = None
                    time.sleep(2)
                else:
                    previous = current
                    time.sleep(0.45)
            raise SystemExit("INCONCLUSIVE No verified Just once selection")


if __name__ == "__main__":
    choose()
