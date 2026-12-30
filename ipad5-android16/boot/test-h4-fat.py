"""Exercise H4 publication on a throwaway RAM-backed FAT32 copy on the Pi."""
import io
import os
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch

source = Path(__file__).resolve().parent
trial = Path(sys.argv[1]).resolve(strict=True)
work = Path.cwd()
volume = work / "volume"
image = work / "copy.fat"


def check(ok):
    if not ok:
        raise RuntimeError("Invalid boot copy or launch result")


def find(field):
    return subprocess.check_output(["findmnt", "-nro", field, volume], text=True).strip()


check(os.geteuid() != 0 and work.parent == Path("/dev/shm") and work.name.startswith("j72t-bootcopy-"))
check(volume.is_mount() and find("FSTYPE") == "vfat" and find("SOURCE").startswith("/dev/loop"))
device = Path(find("SOURCE")).name
check(Path("/sys/block", device, "loop/backing_file").read_text().strip() == str(image))
check(image.is_file() and not image.is_symlink() and image.stat().st_size == 512 << 20)
app = runpy.run_path(str(source / "orchard-panel-entry.py"))
reader = app["r"]
listing = (trial / "SHA256SUMS").read_bytes()
names = ("linux", "initrd", "s8003-j72t.dtb", "images.sha256", "required-args.txt", "HOST-ONLY.txt")
files = app["read_launch"](io.BytesIO(listing + b"".join((trial / n).read_bytes() for n in names)))
header = Path("header").read_bytes()
check(len(header) == 6 * 4096)


def inspect_copy(expected=None):
    subprocess.run(["sync", "-f", volume], check=True)
    with image.open("rb") as disk:
        def block(n):
            if 0 <= n < 6:
                return header[n * 4096:(n + 1) * 4096]
            start = 93751296 // 8
            check(start <= n < start + 131072)
            return os.pread(disk.fileno(), 4096, (n - start) * 4096)
        parts, fat, entries = reader["read_boot"](reader["Disk"](block), "s8003-j72t.dtb")
        default = reader["default_entry"](entries, reader["loader_default"](fat))
        check(default and default.id.startswith("omarchy-a-") and not any(e.problems for e in entries))
        ids = {e.id for e in entries}
        check(len(ids) == len(entries))
        if expected:
            tag, blobs, text = app["launch_files"](files, default.root)
            check((default.id, default.root, ids) == (expected[0], expected[1], expected[2] | {tag}))
            check(fat.read_file("/loader/entries/" + tag + ".conf", 4096) == text.encode())
            for path, data in blobs.items():
                check(fat.read_file(path, len(data)) == data)
        return default.id, default.root, ids


def inventory():
    return {p.relative_to(volume): app["digest"](p) if p.is_file() else None
            for p in volume.rglob("*")}


original = inspect_copy()
before = inventory()
tag, blobs, text = app["launch_files"](files, original[1])
check(tag not in original[2] and len(original[2]) < reader["MAX_ENTRIES"])
print("PASS Orchard FAT32 copy,", len(original[2]), "existing entries", flush=True)


def inject():
    raise OSError("injected")


for failure in range(5):
    try:
        # Abort during each of the four writes or immediately after publication.
        with patch.object(os, "fsync", side_effect=[None] * failure + [OSError("injected")]):
            app["publish_launch"](volume, files, original[1], inject)
    except OSError as exc:
        check(str(exc) == "injected")
    else:
        raise AssertionError("Missing injected failure")
    check(inventory() == before and inspect_copy() == original)
print("PASS rollback after four write failures and post-publication failure", flush=True)
app["publish_launch"](volume, files, original[1], lambda: inspect_copy(original))
after = inventory()
check(all(after.get(name, False) == value for name, value in before.items()))
check(len(after) == len(before) + 5)
try:
    app["publish_launch"](volume, files, original[1], inject)
except RuntimeError as exc:
    check(str(exc) == "Launch path occupied")
else:
    raise AssertionError("Duplicate entry accepted")
check(inventory() == after)
inspect_copy(original)
print("PASS new entry, payload extents and bytes, preserved files, default and collision rejection")
