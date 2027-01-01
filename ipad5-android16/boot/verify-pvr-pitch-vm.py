"""Check the ordinary-app log records from the J72t VM image import experiment."""
import argparse
import mmap
import os
from pathlib import Path
import runpy


TAGS = ("J72AppBuffer", "J72PvrPitch", "J72AppPvrBridge", "J72AppPvrImport")


def records(ram):
    entries = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))["text_entries"]
    for tag in TAGS:
        for uid, pid, seq, level, msg in entries(ram, tag.encode()):
            yield uid, pid, seq, level, tag, msg.decode("ascii")


def check(rows, control):
    rows = sorted(set(rows), key=lambda row: row[2])
    if len(rows) != (8 if control else 9) or len({row[2] for row in rows}) != len(rows):
        raise ValueError("Missing or ambiguous app and pitch records")
    uid, pid = rows[0][:2]
    if not 10000 <= uid < 100000 or pid <= 0 or any(r[:2] != (uid, pid) for r in rows):
        raise ValueError("Expected a single ordinary app process")
    expected = [(4, "J72AppBuffer", f"PASS real RGBA and RGBX hardware buffers uid={uid}")]
    for width, height in [(1536, 48), (1233, 48), (1536, 2048)]:
        for fmt in (1, 5):
            mismatch = control and width == 1233
            ahb = 5120 if width == 1233 else 6144
            image, result, stage = (4932, -1000072003, 13) if mismatch else (ahb, 0, 0)
            expected.append((4, "J72PvrPitch",
                             f"format={fmt} width={width} height={height} ahb={ahb} "
                             f"image={image} result={result} stage={stage}"))
    if control:
        expected.append((5, "J72AppPvrBridge", f"UNAVAILABLE app ICD mapper lookup stage=113 uid={uid}"))
    else:
        expected.extend([
            (4, "J72AppPvrBridge", f"PASS app ICD mapper lookup valid and wrong-pitch rejected uid={uid}"),
            (4, "J72AppPvrImport", f"PASS app ICD real AHB import with simulated winsys uid={uid}")])
    for row, target in zip(rows, expected, strict=True):
        if row[3:] != target:
            raise ValueError(f"Unexpected result at logd sequence {row[2]}, expected {target}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", action="store_true", help="Require the two original 1233px failures")
    parser.add_argument("ram", type=Path)
    args = parser.parse_args()
    path = args.ram.resolve(strict=True)
    info = path.stat()
    if (path.name != "ram" or not path.is_relative_to(Path("/dev/shm")) or not path.is_file()
            or info.st_uid != os.getuid() or info.st_size != 2 << 30):
        raise SystemExit("Expected a private 2 GiB VM RAM file in /dev/shm")
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mem:
        for row in check(records(mem), args.control):
            print(*row)
    print("PASS reproduced both original pitch errors" if args.control else "PASS six VM imports and negative checks")
    print("LIMIT simulated PowerVR memory registration, no physical GPU rendering")
