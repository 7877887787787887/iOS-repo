"""Recreate the 714 VM pair on an independent, synthetic NVMe disk."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import uuid

vm = runpy.run_path(str(Path(__file__).with_name("derive-h4-motion-vm.py")))
profile = vm["POINTER_ROWS"]
stage = "j72t-android-stage-7158b701-2e13bba1"
volume = uuid.uuid5(uuid.NAMESPACE_DNS, "j72t-715.ext4.invalid")
partition = uuid.uuid5(uuid.NAMESPACE_DNS, "j72t-715.gpt.invalid")


def guest_bytes(original):
    vm["check"](original, profile.ramdisk)
    base = gzip.decompress(original)
    if (b"cd " + stage.encode() + b"\n" not in base
            or vm["manifest"](profile.vendor, profile.target_system) not in base):
        raise ValueError("Missing 714 stage or manifest")
    entry = vm["policy"]["entry"]
    binding = hashlib.sha256(volume.bytes).hexdigest().encode()+b"\n"
    raw = entry(1, "omarchy.uuid.sha256", 0o100600, binding) + entry(0, "TRAILER!!!", 0, b"")
    raw += bytes(-len(raw) % 512)
    overlay = bytearray(gzip.compress(raw, 6, mtime=0))
    overlay[9] = 3
    result = original + overlay
    if gzip.decompress(result) != base + raw:
        raise ValueError("Bad UUID overlay")
    vm["check"](result, "70a7351f70fa93ca14fa991577b65d7302ed041e48a9a863cb1fbb10fbd2ca97")
    return result


def inspect_disk(disk):
    subprocess.run(["sgdisk", "-v", disk], check=True)
    layout = json.loads(subprocess.check_output(["sfdisk", "-J", disk]))["partitiontable"]
    parts = layout["partitions"]
    if (layout["label"] != "gpt" or layout["sectorsize"] != 512
            or [(p["start"], p["size"]) for p in parts] != [(2048,2048),(4096,4096),(94799872,155199488)]
            or uuid.UUID(parts[2]["uuid"]) != partition or parts[2]["name"] != "omarchy-a"):
        raise ValueError("Wrong synthetic NVMe geometry")
    with os.fdopen(os.memfd_create("outer"), "wb+") as outer:
        fd = outer.fileno()
        image = f"/proc/self/fd/{fd}"
        subprocess.run(["dd", "if="+str(disk), "bs=1M", f"skip={vm['OFFSET'] // (1 << 20)}", "count=2048",
                        "status=none"], stdout=outer, check=True)
        if os.pread(fd, 16, 1128) != volume.bytes:
            raise ValueError("UUID mismatch")
        subprocess.run(["e2fsck", "-fn", image], check=True, pass_fds=[fd])
        for name, expected in (("system.img",profile.target_system), ("vendor.img",profile.vendor)):
            with os.fdopen(os.memfd_create(name), "wb+") as inner:
                subprocess.run(["debugfs", "-R", f"cat /{stage}/{name}", image],
                               pass_fds=[fd], check=True, stdout=inner)
                inner.seek(0)
                if hashlib.file_digest(inner, "sha256").hexdigest() != expected:
                    raise ValueError("Wrong staged image "+name)
                n = inner.fileno()
                subprocess.run(["e2fsck", "-fn", f"/proc/self/fd/{n}"], check=True, pass_fds=[n])


def build(system, vendor, guest, dest):
    payload = guest_bytes(guest.read_bytes())
    for src, pin in ((system, profile.target_system), (vendor, profile.vendor)):
        if not src.is_file() or src.is_symlink():
            raise ValueError("Expected a private image")
        with src.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest() != pin:
                raise ValueError("Image mismatch")
    dest.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        work = Path(tmp)
        fs = work/"fs"
        (fs/stage).mkdir(parents=True)
        for src, name in ((system,"system.img"), (vendor,"vendor.img")):
            subprocess.run(["cp","--reflink=auto","--sparse=always","--",src,fs/stage/name],check=True)
        disk = work/"disk1"
        with disk.open("xb") as f:
            f.truncate(120 << 30)
        subprocess.run(["sgdisk","-n","1:2048:4095","-n","2:4096:8191","-n","3:94799872:249999359",
                        "-c","3:omarchy-a","-t","3:8305","-u",f"3:{partition}",disk],check=True)
        subprocess.run(["mkfs.ext4","-q","-F","-b","4096","-d",fs,"-U",str(volume),
                        "-E",f"offset={vm['OFFSET']}",disk,"524288"],check=True)
        inspect_disk(disk)
        (work/"guest.gz").write_bytes(payload)
        (work/"root-args").write_text(f"root=PARTUUID={partition} ro rootflags=noload\n")
        for name in ("guest.gz","root-args","disk1"):
            (work/name).chmod(0o400)
            os.link(work/name,dest/name)
    print("PASS synthetic NVMe readback and guest", hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("system","vendor","guest","dest"):
        parser.add_argument(key,type=Path)
    build(**vars(parser.parse_args()))
