"""Inspect resource mappings in the isolated guest. No images are modified."""
import argparse
import mmap
from pathlib import Path
import tempfile

from overlay_tables import OVERLAP, PROFILES, scan, targets


def response(sock):
    data = b""
    while not data.endswith(b"(qemu) "):
        buf = sock.recv(16384)
        if not buf:
            raise IOError("Monitor closed")
        data += buf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES)
    args = parser.parse_args()
    marker = Path("vm-profile")
    if marker.exists():
        profile = marker.read_text(encoding="ascii").strip()
        if profile not in PROFILES or (args.profile and args.profile != profile):
            parser.error("This guest profile does not match the requested overlay check")
    else:
        startup = Path("stage/backing/j72t-android").is_dir()
        profile = args.profile or ("startup-previews-off" if startup else "previews-off")
    expected = targets(profile)
    print("Checking", profile, flush=True)
    from guest import private_monitor, connect
    found = set()
    tail = b""
    with private_monitor(), connect() as sock, tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
        response(sock)
        path = Path(folder) / "tmp"
        for addr in range(0x40000000, 0x1C0000000, 0x4000000):
            sock.sendall(f'pmemsave {addr:#x} 0x4000000 "{path}"\n'.encode())
            response(sock)
            if path.stat().st_size != 0x4000000:
                raise IOError("Incomplete guest sample")
            with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as block:
                matches = scan(block, expected) | scan(tail + block[:OVERLAP], expected)
                tail = block[-OVERLAP:]
            path.unlink()
            for name in sorted(matches - found):
                print("Observed mapping", name, hex(expected[name][1]), flush=True)
            found.update(matches)
            if found == expected.keys():
                break
    missing = sorted(expected.keys() - found)
    if missing:
        raise SystemExit("Mappings not observed in this sample: " + ", ".join(missing))
    print("Matching tables", len(found))


if __name__ == "__main__":
    main()
