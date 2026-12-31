"""Confirm SystemUI service startup in the running disposable H4 VM."""
import mmap
import re
import runpy
import sys
from pathlib import Path

entries = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))["text_entries"]


def confirm(mem):
    starts = set()
    for uid, pid, seq, _, msg in entries(mem, b"ActivityManager"):
        if uid != 1000:
            continue
        match = re.match(rb"Start proc ([1-9][0-9]{0,6}):com\.android\.systemui/", msg)
        if match:
            starts.add((pid, seq, int(match[1])))
        if b"com.android.systemui" in msg and (b"has died" in msg or b"ANR in" in msg):
            raise ValueError("SystemUI crash or unresponsive process")
    if len(starts) != 1:
        raise ValueError("Expected one retained SystemUI process start")
    server, start, ui = starts.pop()
    if server == ui or ui >= 4194304:
        raise ValueError("Invalid SystemUI process")
    finishes = set()
    for _, pid, seq, _, msg in entries(mem, b"SystemUIBootTiming"):
        if pid != ui or seq <= start:
            continue
        match = re.fullmatch(rb"StartServices took to complete: ([0-9]+)ms", msg)
        if match:
            finishes.add((seq, int(match[1])))
    if len(finishes) != 1:
        raise ValueError("Expected one retained SystemUI StartServices result")
    return finishes.pop()[1]


def inspect(root):
    if (root.parent != Path("/dev/shm") or not re.fullmatch("j72t-staged-[a-zA-Z0-9]{8}", root.name)
            or root.is_symlink()):
        raise ValueError("Expected a disposable guest")
    ram = root / "ram"
    if (ram.is_symlink() or not ram.is_file() or ram.stat().st_size != 2 << 30):
        raise ValueError("Expected the H4 guest RAM file")
    with ram.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mem:
        return confirm(mem)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected the running H4 private guest directory")
    print("SystemUI process and StartServices verified", inspect(Path(sys.argv[1])), "ms")
