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


def striped_frame(rgb):
    """Catch the repeated narrow stripes seen in the portrait VM drawer."""
    if len(rgb) != WIDTH * HEIGHT * 3:
        raise ValueError("Expected a complete VM sample")
    stride = WIDTH * 3
    hits = [0] * 8
    for y in range(64, 448):
        row = y * stride
        # A narrow band across most of the display, repeated at the
        # same 8-row phase. Exclude the outer margins and navigation.
        if sum(abs(rgb[p] - rgb[p-3*stride]) > 70 and abs(rgb[p] - rgb[p+3*stride]) > 70
               for p in range(row + 48*3 + 1, row + 336*3, 12*3)) >= 18:
            hits[y % 8] += 1
            if hits[y % 8] >= 12:
                return True
    return False


def launcher_sample(fmt, rgb):
    """Heuristic for the fixed portrait VM image, alongside the logd activity event."""
    if fmt != "AR24" or len(rgb) != WIDTH * HEIGHT * 3:
        return False

    def count(x, y, w, h, test):
        return sum(test(*rgb[i:i+3]) for row in range(y, y + h)
                   for i in range((row * WIDTH + x)*3, (row * WIDTH + x + w)*3, 3))

    # White and blue dock icons, the dark gap between them and the navigation dots.
    def white(r, g, b):
        return min(r, g, b) > 224
    return (count(83, 444, 27, 28, white) > 180
            and count(127, 444, 27, 28, lambda r, g, b: b > 180 and b > r + 52) > 130
            and count(214, 444, 28, 28, white) > 180
            and count(160, 444, 42, 28, white) < 30
            and count(260, 452, 84, 15, white) > 55
            and not striped_frame(rgb))


def png(rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    rows = b"".join(b"\0" + rgb[n:n+WIDTH*3] for n in range(0, len(rgb), WIDTH*3))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b"")


def snapshot(work):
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
                    return result
                time.sleep(0.02)
    raise SystemExit("No stable, supported primary plane")


def read(work, output):
    seq, fb, fmt, uptime, rgb = snapshot(work)
    with output.open("xb") as out:
        out.write(png(rgb))
    print(f"Primary update {seq}, FB {fb}, {fmt}, guest {uptime:.3f}s, samples {min(rgb)}..{max(rgb)}")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("guest", type=Path)
    parser.add_argument("png", type=Path)
    args = parser.parse_args()
    read(args.guest, args.png)
