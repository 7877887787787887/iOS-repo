"""Save a coherent 384 x 512 sample of the diagnostic VM primary plane."""
import argparse
import mmap
import os
from pathlib import Path
import re
import stat
import struct
import time
import zlib

HEADER = struct.Struct("<I4sII4sIQ")
OFFSET = 0x90000000 - 0x40000000
WIDTH, HEIGHT = 384, 512
SIZE = HEADER.size + WIDTH * HEIGHT * 4


def sample(window):
    before = window[:HEADER.size]
    seq, magic, width, height, fmt, fb, uptime = HEADER.unpack(before)
    if not seq or seq & 1 or not fb or not uptime:
        return None
    if (magic, width, height) != (b"J72V", WIDTH, HEIGHT):
        raise ValueError("Unexpected preview header")
    if fmt not in (b"XR24", b"AR24", b"XB24", b"AB24"):
        raise ValueError("Unsupported primary format")
    data = window[HEADER.size:SIZE]
    if before != window[:HEADER.size]:
        return None
    if len(data) != SIZE - HEADER.size:
        raise ValueError("Incomplete primary plane")
    rgb = bytearray(width * height * 3)
    for channel in range(3):
        component = 2 - channel if fmt[1] == ord("R") else channel
        rgb[channel::3] = data[component::4]
    return seq // 2, fb, fmt.decode(), uptime / 1e9, rgb


def png(rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    rows = b"".join(b"\0" + rgb[n:n+WIDTH*3] for n in range(0, len(rgb), WIDTH*3))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b"")


def read(work, output):
    work = work.resolve(strict=True)
    if (work.parent != Path("/dev/shm") or not re.fullmatch("j72t-staged-[a-zA-Z0-9]{8}", work.name)
            or work.stat().st_uid != os.getuid() or work.stat().st_mode & 0o077
            or not (work / "preview-enabled").is_file()):
        raise ValueError("Expected a private preview-enabled VM")
    with os.fdopen(os.open(work / "ram", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size != 2 << 30 or st.st_uid != os.getuid():
            raise ValueError("Unexpected guest RAM")
        with mmap.mmap(f.fileno(), SIZE, access=mmap.ACCESS_READ, offset=OFFSET) as window:
            for _ in range(20):
                result = sample(window)
                if result:
                    seq, fb, fmt, uptime, rgb = result
                    with output.open("xb") as out:
                        out.write(png(rgb))
                    print(f"Primary update {seq}, FB {fb}, {fmt}, guest {uptime:.3f}s, samples {min(rgb)}..{max(rgb)}")
                    return
                time.sleep(0.02)
    raise SystemExit("No stable, supported primary plane")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guest", type=Path)
    parser.add_argument("png", type=Path)
    args = parser.parse_args()
    read(args.guest, args.png)
