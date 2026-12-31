"""Derive a VM-only display variant of a verified expanded-log fixture."""
from hashlib import sha256
from pathlib import Path
import gzip
import os
import runpy
import tempfile
import zlib

prepared = runpy.run_path(str(Path(__file__).with_name("prepared-h4.py")))
ORIGINAL = "ad08da87c17c9432e673c81bd472b041ed0f77a23221190abb1a4066ba08d1eb"
PANEL = "7dedc9e40ba491a9304557bda4ac8d4a93f5437a4bfd8aeefd5898b2b7899452"


def replace_driver(blob, module):
    if sha256(module).hexdigest() != PANEL:
        raise ValueError("Unrecognized panel module")
    stream = zlib.decompressobj(31)
    stream.decompress(blob)
    if not stream.eof or not stream.unused_data:
        raise ValueError("Missing VM initramfs overlay")
    core = blob[:-len(stream.unused_data)]
    raw = gzip.decompress(stream.unused_data)
    pos, found = 0, []
    while raw[pos:pos+6] == b"070701":
        size = int(raw[pos+54:pos+62], 16)
        namesize = int(raw[pos+94:pos+102], 16)
        name = raw[pos+110:pos+110+namesize]
        start = (pos+110+namesize+3) & ~3
        end = (start+size+3) & ~3
        if name == b"vkms.ko\0":
            found.append((pos, start, size, end))
        if name == b"TRAILER!!!\0":
            break
        pos = end
    else:
        raise ValueError("Invalid VM cpio overlay")
    if len(found) != 1:
        raise ValueError("Expected one virtual display module")
    pos, start, size, end = found[0]
    if sha256(raw[start:start+size]).hexdigest() != ORIGINAL:
        raise ValueError("Unexpected original VKMS")
    replaced = (raw[:pos+54] + f"{len(module):08X}".encode() + raw[pos+62:start]
                + module + bytes(-len(module) % 4) + raw[end:])
    return core + gzip.compress(replaced + bytes(-len(replaced) % 512), compresslevel=6, mtime=0)


def derive(token, module, root=prepared["ROOT"]):
    if os.environ.get("J72T_VM_INIT_LOG") != "1":
        raise ValueError("Expected expanded init logging")
    with tempfile.TemporaryDirectory(dir=root, prefix="h4-display-") as folder:
        work = Path(folder)
        prepared["attach"](work, token, root)
        path = work / "guest.gz"
        new = replace_driver(path.read_bytes(), module)
        path.unlink()
        with path.open("xb") as out:
            out.write(new)
        path.chmod(0o400)
        variant = prepared["identity"](work)
        target = root / ("h4-boot-" + variant)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        work.rename(target)
        return variant


if __name__ == "__main__":
    module = Path(__file__).with_name("vkms-panel.ko").read_bytes()
    print("Prepared H4 digest", derive(os.environ["J72T_VM_PREPARED"].removeprefix("panel-"), module))
