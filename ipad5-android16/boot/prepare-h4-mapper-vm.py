"""Build trial 621's untimed VM-only vendor image in a new regular file."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile


BASE = "4ac22f5d852f4b865cbfcd54b5f648e8a8123a182c95bdb6f2024265e9de5b8c"
VENDOR = "9c65b4ea0ae41d32c6df3980c9222f4be0bcbd533d354985c699219b9ffd334b"
OLD_MAPPER = "88b694650f86b9f425b041615e6004ba692279fb50e1e15012a2671b56ed31cc"
MAPPER = "ab1874bddf46f14b5e62ff27a033936c9c43b68dfa77a1d1631028693e51c6b1"
OLD_PROP = "a72708d413a85b8735498872274fcb32711f8af7ba24f7f52493cb06abe43fc8"
PROP = "5c4c304fbaa750f72c6be31eff932dabdde61ca4195af66626d5da380cac3d00"
SETTING = b"\nro.lmk.delay_monitors_until_boot=true\n"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verified(path, length, pin):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == length,
            f"Unexpected regular file or length for {path.name}")
    data = path.read_bytes()
    require(digest(data) == pin, f"Unexpected content for {path.name}")
    return data


def debug(image, command, *, write=False):
    args = ["debugfs"] + (["-w"] if write else []) + ["-R", command, image]
    ret = subprocess.run(args, check=True, capture_output=True)
    require(len(ret.stderr.splitlines()) == 1 and ret.stderr.startswith(b"debugfs "),
            "Unexpected debugfs diagnostics")
    return ret.stdout


def replace(image, path, old_pin, data, label, *, same_blocks=False):
    old = debug(image, "cat " + path)
    if same_blocks:
        require((len(old)+4095)//4096 == (len(data)+4095)//4096, "File block count changed")
    else:
        require(len(old) <= len(data), "Unexpected VM file length")
    require(digest(old) == old_pin, "Unexpected VM file")
    info = debug(image, "stat " + path)
    require(label in info and b"Type: regular" in info and b"EXTENTS:" in info, "Wrong inode")
    # All updates fit in already allocated 4 KiB blocks. Preserve the inodes,
    # mode, labels, ownership and existing placement on this pinned image.
    extents = info.split(b"EXTENTS:")[1]
    blocks = {}
    for a, b, start, end in re.findall(rb"\((\d+)(?:-(\d+))?\):(\d+)(?:-(\d+))?", extents):
        require(int(b or a) - int(a) == int(end or start) - int(start), "Nonlinear extent")
        for n in range(int(a), int(b or a)+1):
            blocks[n] = int(start) + n - int(a)
    limit = image.stat().st_size // 4096
    with image.open("r+b") as out:
        for pos in range(0, len(data), 4096):
            if data[pos:pos+4096] == old[pos:pos+4096]:
                continue
            block = blocks.get(pos // 4096, 0)
            require(0 < block < limit, "Missing file block")
            out.seek(4096 * block)
            out.write(data[pos:pos+4096])
    if len(old) != len(data):
        debug(image, f"sif {path} size {len(data)}", write=True)
    require(debug(image, "cat " + path) == data, "Readback mismatch")
    require(label in debug(image, "stat " + path), "Lost SELinux label")


def build(vendor, mapper, output):
    lib = verified(mapper, 33632, MAPPER)
    require(not output.exists() and not output.is_symlink(), "Use a new output path")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        image = Path(temp) / "scratch.img"
        image.write_bytes(verified(vendor, 192 << 20, BASE))
        prop = debug(image, "cat /build.prop") + SETTING
        require(digest(prop) == PROP, "Unexpected low-RAM profile")
        replace(image, "/lib64/libj72t_mapper5.so", OLD_MAPPER, lib, b"same_process_hal_file")
        replace(image, "/build.prop", OLD_PROP, prop, b"vendor_file")
        subprocess.run(["e2fsck", "-fn", image], check=True, capture_output=True)
        with image.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        require(actual == VENDOR, f"Unexpected guest image digest {actual}")
        image.chmod(0o600)
        os.link(image, output)
    print("VM only", VENDOR, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("vendor", "mapper", "output"):
        parser.add_argument(name, type=Path)
    build(**vars(parser.parse_args()))
