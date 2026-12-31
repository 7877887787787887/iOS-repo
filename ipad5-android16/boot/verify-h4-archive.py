"""Verify every file in the pinned responsive H4 archive before staging."""
import hashlib
from pathlib import Path
import re
import sys

PIN = "4eafd4bc43e591d00fcde74ebfcc666018e0e74404bb487bd9e60504c85978fb"


def verify(root, pin=PIN):
    listing = (root / "SHA256SUMS").read_bytes()
    if hashlib.sha256(listing).hexdigest() != pin:
        raise ValueError("Wrong H4 archive manifest")
    seen = set()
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
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != match[1].decode("ascii"):
            raise ValueError("Wrong H4 archive digest for " + str(name))
    if not seen:
        raise ValueError("Empty H4 manifest")
    return len(seen)


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("Run from the responsive H4 archive root")
    verify(Path.cwd())
    print("SHA256SUMS: OK")
