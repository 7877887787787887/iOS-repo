"""Add the measured host CPU policy module to the disposable 639 KVM guest."""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import runpy


archive = runpy.run_path(str(Path(__file__).with_name("bind-export.py")))
require = archive["require"]
BASE = "326b1ed7ed8b77398817a1771e52bd068b339d830c607a429003287b5f0c731c"
MODULE = "ee7d44a8b2e3a3f5d00abdbf8ad7e30a9b56ded7e7074eda7d3cfc94eba42508"
PREINIT = "166416f85b35a78ff84b287691337a162da3b2b52c8f768ba42e5a89e3a281f5"
TOUCH = b'    echo "J72VM TRY j72t-vm-touch" >/dev/kmsg\n'
COMMAND = (b'    if ! "$bb" insmod /j72t-vm-freq.ko; then '
           b'echo "J72VM MODULE_FAIL j72t-vm-freq" >/dev/kmsg; exit 1; fi\n')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def entry(inode, name, mode, data):
    path = name.encode("ascii") + b"\0"
    fields = (inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(path), 0)
    header = b"070701" + "".join(f"{v:08x}" for v in fields).encode() + path
    return header + bytes(-len(header) % 4) + data + bytes(-len(data) % 4)


def overlay(script, module):
    require(script.count(TOUCH) == 1 and b"j72t-vm-freq" not in script, "Unexpected module hook")
    updated = script.replace(TOUCH, COMMAND + TOUCH)
    raw = (entry(1, "j72t-vm-freq.ko", 0o100600, module)
           + entry(2, "j72t-preinit", 0o100755, updated) + entry(0, "TRAILER!!!", 0, b""))
    raw += bytes(-len(raw) % 512)
    modes = {}
    files, _ = archive["entries"](raw, modes)
    require(files == {"j72t-vm-freq.ko": module, "j72t-preinit": updated}
            and modes == {"j72t-vm-freq.ko": 0o100600, "j72t-preinit": 0o100755},
            "Unexpected policy overlay")
    return raw


def build(guest, module):
    require(digest(guest) == BASE and digest(module) == MODULE, "Expected VM 639 and the KVM module")
    # The pinned guest contains more than one newc archive. The last
    # preinit is the one that checks every module load. Keep the original
    # archives intact, including the final system and vendor manifest.
    raw = gzip.decompress(guest)
    start = raw.rfind(b"j72t-preinit\0") - 110
    require(start >= 0 and raw[start:start+6] == b"070701", "Missing VM preinit")
    script_start = (start + 110 + len(b"j72t-preinit\0") + 3) & ~3
    script = raw[script_start:script_start + int(raw[start+54:start+62], 16)]
    require(digest(script) == PREINIT, "Unexpected active VM preinit")
    extra = overlay(script, module)
    stream = io.BytesIO()
    with gzip.GzipFile(fileobj=stream, mode="wb", compresslevel=6, mtime=0) as out:
        out.write(extra)
    result = guest + stream.getvalue()
    require(gzip.decompress(result) == raw + extra, "Unexpected ramdisk changes")
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("guest", "module", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    result = build(args.guest.read_bytes(), args.module.read_bytes())
    with args.output.open("xb") as stream:
        stream.write(result)
    print("VM guest SHA-256", digest(result))
