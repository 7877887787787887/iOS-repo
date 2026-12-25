"""Collect private guest frames. Key events require explicit test flags."""
import argparse
from pathlib import Path
import re
import struct
import tempfile
import time
import zlib

READY = re.compile(rb"OnBootPhase_(500|520|550|600)|AppWidgetServiceImpl|FallbackHome|"
                   rb"TaskbarManager|StartAppWidgetService|Start proc \d+:com.android.systemui")
POWER = re.compile(rb"^\d{8} \d+\.\d+ \d+ \d+ [VDIWEF] (PowerManagerService|PowerGroup): (.+)$")


def latest_power(lines):
    state = None
    seq = -1
    for line in lines:
        event = POWER.match(line)
        if not event:
            continue
        message = event[2]
        if not message.startswith((b"Going to sleep due to ", b"Sleeping power group",
                                   b"Waking up from ", b"Waking up power group")):
            continue
        sleep = (message.startswith(b"Going to sleep due to timeout ") or
                 message.startswith(b"Sleeping power group (groupId=0,") and b"reason=timeout" in message)
        current = int(line[:8])
        if current > seq or (current == seq and not sleep):
            state, seq = sleep, current
    return state


class Input:
    def __init__(self, keep_awake=False, wake_once=False):
        self.keep_awake = keep_awake
        self.wake_once = wake_once

    def send(self, sock, armed, black, sleeping):
        if not armed:
            return
        if self.wake_once and black >= 2 and sleeping:
            # Consume before sending. A lost reply must never toggle power twice.
            self.wake_once = False
            sock.sendall(b"system_powerdown\n")
            reply(sock)
        elif self.keep_awake and not sleeping:
            sock.sendall(b"sendkey shift 50\n")
            reply(sock)


def reply(sock):
    data = b""
    while not data.endswith(b"(qemu) "):
        part = sock.recv(4096)
        if not part:
            raise IOError("Monitor closed")
        data += part


def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))


def encode(data):
    header, size, colors, pixels = data.split(b"\n", 3)
    if (header, size, colors, len(pixels)) != (b"P6", b"1536 2048", b"255", 1536 * 2048 * 3):
        raise ValueError("Waiting for the Android framebuffer")
    thumb = bytearray()
    for y in range(0, 2048, 4):
        base = y * 1536 * 3
        scan = pixels[base:base + 1536 * 3]
        row = bytearray(1536 * 3 // 4)
        for ch in range(3):
            row[ch::3] = scan[ch::12]
        thumb += b"\0" + row
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 384, 512, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(thumb, 3)) + chunk(b"IEND", b""))
    return png, pixels.count(0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-awake", action="store_true", help="Send Shift while the guest is awake")
    parser.add_argument("--wake-once", action="store_true", help="Try one virtual power press after sleep")
    args = parser.parse_args()
    from guest import valid, private_monitor, connect
    if not valid():
        raise SystemExit("Expected the isolated J72t guest")
    folder = Path("preview-boot/frames")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    controls = Input(args.keep_awake, args.wake_once)
    armed = False
    black = 0
    for n in range(475):
        if not valid():
            break
        logs = list(Path(".").glob("logcat.preview*"))
        if not armed:
            armed = any(READY.search(path.read_bytes()) for path in logs)
        sleeping = None
        if armed and (controls.keep_awake or (controls.wake_once and black >= 2)):
            sleeping = latest_power(line for path in logs for line in path.read_bytes().splitlines())
        try:
            with private_monitor(), tempfile.TemporaryDirectory(dir="/dev/shm") as work:
                target = Path(work) / "frame.ppm"
                with connect() as sock:
                    sock.settimeout(4)
                    reply(sock)
                    controls.send(sock, armed, black, sleeping)
                    sock.sendall(f'screendump "{target}"\n'.encode())
                    reply(sock)
                data = target.read_bytes()
            png, zeroes = encode(data)
            (folder / f"{n:03d}.png").write_bytes(png)
            black = black + 1 if zeroes > 9430000 else 0
            print(time.strftime("%H:%M:%S"), n, len(png), zeroes, armed, sleeping, flush=True)
        except (OSError, ValueError) as error:
            print(time.strftime("%H:%M:%S"), type(error).__name__, flush=True)
        time.sleep(5 if armed else 25)


if __name__ == "__main__":
    main()
