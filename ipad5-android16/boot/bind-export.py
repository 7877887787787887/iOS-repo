#!/usr/bin/env python3
"""Bind a checked Pi ramdisk to the completed local AOSP export, without installation."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tempfile


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    require(path.is_file() and not path.is_symlink(), f"Expected regular file {path}")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def checked(folder, required):
    hashes = {}
    for line in (folder / "SHA256SUMS").read_text("ascii").splitlines():
        value, name = line.split(maxsplit=1)
        require(re.fullmatch(r"[a-zA-Z0-9_./+-]+", name) and
                not PurePosixPath(name).is_absolute() and ".." not in name.split("/")
                and name not in hashes, "Invalid manifest entry")
        require(digest(folder / name) == value, f"Checksum mismatch for {name}")
        hashes[name] = value
    require(set(required) <= hashes.keys(), "Incomplete manifest")
    return hashes


def entries(raw, modes=None, offsets=None):
    pos = 0
    files = {}
    while True:
        header = raw[pos:pos+110]
        require(len(header) == 110 and header[:6] == b"070701", "Expected newc")
        fields = [int(header[i:i+8], 16) for i in range(6, 110, 8)]
        size, length = fields[6], fields[11]
        end = pos + 110 + length
        require(length > 1 and end <= len(raw) and raw[end-1] == 0, "Invalid CPIO name")
        name = raw[pos+110:end-1].decode("ascii").removeprefix("./")
        offset = (end + 3) & ~3
        require(offset + size <= len(raw) and name not in files, "Invalid CPIO payload")
        if name == "TRAILER!!!":
            require(size == 0 and not any(raw[offset:]), "Unexpected trailer data")
            return files, pos
        if modes is not None:
            modes[name] = fields[1]
        if offsets is not None:
            offsets[name] = (pos, offset)
        files[name] = raw[offset:offset+size]
        pos = (offset + size + 3) & ~3


def insert(raw, payload):
    before, trailer = entries(raw)
    require("images.sha256" not in before, "Already bound")
    name = b"images.sha256\0"
    fields = (0x70000001, 0o100400, 0, 0, 1, 0, len(payload), 0, 0, 0, 0, len(name), 0)
    record = b"070701" + "".join(f"{x:08x}" for x in fields).encode() + name
    record += bytes(-len(record) % 4) + payload
    result = raw[:trailer] + record + bytes(-len(record) % 4) + raw[trailer:]
    result += bytes(-len(result) % 512)
    require(entries(result)[0] == {**before, "images.sha256": payload}, "Archive changed")
    return result


def inspect(trial, trusted):
    hashes = checked(trial, ["linux", "initrd", "s8003-j72t.dtb", "required-args.txt"])
    require(hashes["initrd"] == trusted, "Different trial ramdisk")
    raw = gzip.decompress((trial / "initrd").read_bytes())
    modes = {}
    files, _ = entries(raw, modes)
    for name in ("dev", "proc", "sys", "mnt", "debug_ramdisk", "second_stage_resources",
                 "system", "vendor", "data", "metadata"):
        require(modes.get(name, 0) & 0o170000 == 0o040000, f"Missing mount directory {name}")
    for name in ("init", "j72t-preinit", "storage/nvme-core.ko", "storage/nvme.ko",
                 "omarchy.uuid.sha256", "restore-volatile", "templates/data.sha256",
                 "templates/metadata.sha256", "bin/busybox"):
        require(files.get(name), f"Missing {name}")
    mounts = [line.split()[:2] for line in files["fstab.j72t"].decode().splitlines()]
    require(mounts == [[f"/dev/block/loop{i}", "/" + part] for i, part in
                       enumerate(("system", "vendor", "data", "metadata"))], "Wrong loop assignments")
    require("images.sha256" not in files, "Expected an unbound trial")
    return hashes, raw, files


def bind(trial, trusted, export, output):
    hashes, raw, files = inspect(trial, trusted)
    require(not output.exists() and not output.is_symlink(), "Choose a new destination")
    first = export / "first-stage-inputs"
    completed = checked(export, ["system.img", "vendor.img", "init", "ui-check.json",
                                 "validated-inputs.json", "vendor.img.drivers.json",
                                 "kernel/SHA256SUMS", "first-stage-inputs/SHA256SUMS"])
    kernel = checked(export / "kernel", ["Image.gz", "s8003-j72t.dtb", "j72t-internal-nvme-overlay.tar.gz"])
    stages = checked(first, ["first-stage-inputs.json", "android-init.input"])
    report = json.loads((first / "first-stage-inputs.json").read_bytes())
    require(report["board"] == "apple,j72t" and report["transport"] == "internal-nvme",
            "Unexpected board or transport")
    require(kernel["Image.gz"] == hashes["linux"] and
            kernel["s8003-j72t.dtb"] == hashes["s8003-j72t.dtb"] and
            kernel["j72t-internal-nvme-overlay.tar.gz"] == report["storage_overlay_sha256"] ==
            "54dc165c1956811f4e3067ced9024e97b24dfb25e027195cc9d0cb12128d3b44",
            "Kernel or storage mismatch")
    require(completed["init"] == stages["android-init.input"] == report["init_sha256"] ==
            hashlib.sha256(files["init"]).hexdigest(), "First-stage init changed, rebuild trial")
    lines = []
    for part in ("system", "vendor"):
        filename = part + ".img"
        value = completed[filename]
        require(value == report[part + "_sha256"], "Image and first-stage reports differ")
        with (export / filename).open("rb") as image:
            image.seek(1080)
            require(image.read(2) == b"\x53\xef", "Expected raw ext4")
        lines.append(f"{value}  {filename}\n")
    payload = "".join(lines).encode("ascii")
    patched = insert(raw, payload)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        dest = Path(tmp) / "candidate"
        dest.mkdir()
        for name in ("linux", "s8003-j72t.dtb", "required-args.txt"):
            (dest / name).write_bytes((trial / name).read_bytes())
            require(digest(dest / name) == hashes[name], f"Changed {name}")
        (dest / "initrd").write_bytes(gzip.compress(patched, mtime=0))
        require(gzip.decompress((dest / "initrd").read_bytes()) == patched, "Compression error")
        (dest / "images.sha256").write_bytes(payload)
        (dest / "HOST-ONLY.txt").write_text("Unbooted J72t candidate. Images remain in the verified export. No installation.\n")
        sums = "".join(f"{digest(p)}  {p.name}\n" for p in sorted(dest.iterdir()))
        (dest / "SHA256SUMS").write_text(sums, encoding="ascii", newline="\n")
        checked(dest, hashes.keys())
        dest.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("trusted_initrd_sha256")
    parser.add_argument("export", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    bind(args.trial, args.trusted_initrd_sha256, args.export, args.output)
    print("Bound the J72t images to a host-only candidate at", args.output)
