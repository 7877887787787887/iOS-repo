"""Verify every file in the pinned responsive H4 archive before staging."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import mmap
import os
from pathlib import Path
import re
import sys

PIN = "4eafd4bc43e591d00fcde74ebfcc666018e0e74404bb487bd9e60504c85978fb"


def verify_entry(entry):
    size, path, expected = entry
    with path.open("rb") as stream:
        if os.fstat(stream.fileno()).st_size != size:
            raise ValueError("Changed H4 archive size")
        if size >= 1 << 20:
            with mmap.mmap(stream.fileno(), size, access=mmap.ACCESS_READ) as area:
                digest = hashlib.sha256(area).hexdigest()
        else:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != expected or os.fstat(stream.fileno()).st_size != size:
            raise ValueError("Wrong H4 archive digest for " + str(path))


def verify(root, pin=PIN):
    listing = (root / "SHA256SUMS").read_bytes()
    if hashlib.sha256(listing).hexdigest() != pin:
        raise ValueError("Wrong H4 archive manifest")
    seen = set()
    entries = []
    for line in listing.splitlines():
        match = re.fullmatch(rb"([0-9a-f]{64})  ([a-zA-Z0-9_./+-]+)", line)
        if not match:
            raise ValueError("Malformed H4 archive entry")
        name = Path(match[2].decode("ascii"))
        if name.is_absolute() or ".." in name.parts or name in seen:
            raise ValueError("Unexpected H4 archive path")
        seen.add(name)
        path = root / name
        if not path.is_file() or path.is_symlink() or path.resolve() != path:
            raise ValueError("Expected a regular file for " + str(name))
        entries.append((path.stat().st_size, path, match[1].decode("ascii")))
    if not seen:
        raise ValueError("Empty H4 manifest")
    # Keep the big system image and the smaller inputs on separate cores.
    # Consume every result before the caller can start the VM.
    entries.sort(key=lambda row: row[0], reverse=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(verify_entry, entries))
    return len(seen)


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("Run from the responsive H4 archive root")
    verify(Path.cwd())
    print("SHA256SUMS: OK")
