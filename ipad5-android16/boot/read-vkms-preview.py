"""Save a coherent 384 x 512 sample of the diagnostic VM primary plane."""
import argparse
import hashlib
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
CANVAS_APP_ROW = "cfe1b09d6c6b203de6f4c2295ccee30751f77b09f4ec08f394cb68541aaf94ce"
HOME_COMPOSER_ROW = "1a51f535d925258b9cf7053983b6eff07a6e26020641dc2e6af662ca606247c6"


def canvas_app_row():
    # A separately reviewed bilinear wallpaper raster. Only select this
    # exact digest for H4's four-layer composition experiment.
    return HOME_COMPOSER_ROW if os.getenv("J72T_VM_HOME_COMPOSER") == "1" else CANVAS_APP_ROW
SIZE = HEADER.size + WIDTH * HEIGHT * 4


def sample(window, *, packed=False):
    before = bytes(window[:HEADER.size])
    seq, magic, width, height, fmt, fb, uptime = HEADER.unpack(before)
    if not seq or seq & 1 or not fb or not uptime:
        return None
    if (magic, width, height) != (b"J72V", WIDTH, HEIGHT):
        raise ValueError("Unexpected preview header")
    if fmt not in (b"XR24", b"AR24", b"XB24", b"AB24"):
        raise ValueError("Unsupported primary format")
    data = bytes(window[HEADER.size:SIZE])
    if before != window[:HEADER.size]:
        return None
    if len(data) != SIZE - HEADER.size:
        raise ValueError("Incomplete primary plane")
    # In timed swipes, take an owned copy before accepting the header.
    # Byte slicing mmap already makes a copy. Do not retain a live view.
    fmt = fmt.decode()
    return seq // 2, fb, fmt, uptime / 1e9, data if packed else rgb_pixels(fmt, data)


def rgb_pixels(fmt, data):
    if fmt not in ("XR24", "AR24", "XB24", "AB24") or len(data) != SIZE - HEADER.size:
        raise ValueError("Invalid packed preview")
    rgb = bytearray(WIDTH * HEIGHT * 3)
    for channel in range(3):
        component = 2 - channel if fmt[1] == "R" else channel
        rgb[channel::3] = data[component::4]
    return rgb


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


def tablet_digest(standard, canvas):
    # Same rectangles, different rasterization and anti-aliasing. Never
    # accept a hash from the other renderer in a timed comparison.
    return canvas if os.getenv("J72T_VM_LAUNCHER_CANVAS") == "1" else standard


def launcher_sample(fmt, rgb, *, after_stock_app=False):
    """Heuristic for the fixed portrait VM image, alongside the logd activity event."""
    if fmt != "AR24" or len(rgb) != WIDTH * HEIGHT * 3:
        return False

    def count(x, y, w, h, test):
        return sum(test(*rgb[i:i+3]) for row in range(y, y + h)
                   for i in range((row * WIDTH + x)*3, (row * WIDTH + x + w)*3, 3))

    # White and blue dock icons, the dark gap between them and the navigation dots.
    def white(r, g, b):
        return min(r, g, b) > 224
    if os.environ.get("J72T_VM_TABLET_STYLE"):
        # The widget time is live. Compare the search field and the first
        # row of launch targets separately from the changing clock and dock.
        def region(x, y, right, bottom):
            return hashlib.sha256(b"".join(rgb[(r*WIDTH+x)*3:(r*WIDTH+right)*3]
                                            for r in range(y, bottom))).hexdigest()
        return (region(180, 35, 336, 53) == tablet_digest(
                    "3e867280c06628279b2c6e038b9a1bdd0d57fe6656c0122dcbaecdcdcd89db22",
                    "a129807ec58355f4058180a64b52d880b300a7e9566c9d53f5881f653da2af0a")
                and region(89, 377, 296, 419) == tablet_digest(
                    "b44847e70d70960f28bcbff4d094297718e20c219da703bd75e39a3cfcac917d",
                    HOME_COMPOSER_ROW if after_stock_app else canvas_app_row())
                and count(32, 24, 85, 40, white) > 100
                and count(260, 452, 84, 15, white) > 55
                and count(83, 444, 27, 28, lambda r, g, b: g > r + 50) > 110
                and count(127, 444, 27, 28, lambda r, g, b: r > g + 75) > 140
                and count(214, 444, 28, 28, lambda r, g, b: b > r + 50) > 140
                and not striped_frame(rgb))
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


def next_sample(window, after, deadline):
    """Wait for a committed sequence without repeatedly copying an unchanged plane."""
    while time.monotonic() < deadline:
        seq, = struct.unpack_from("<I", window)
        if not seq & 1 and seq // 2 > after:
            result = sample(window)
            if result and result[0] > after:
                return result
        time.sleep(.004)
    raise TimeoutError("No fresh committed primary plane before deadline")


def snapshot(work, *, after=None, deadline=None):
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
            if after is not None:
                return next_sample(window, after, deadline)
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
