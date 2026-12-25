#!/usr/bin/env python3
"""Encode clean ext4 templates as nonzero 16 KiB chunks for a private tmpfs."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

chunk = 16384
blank = bytes(chunk)
out = Path(sys.argv[1])
out.mkdir()
with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
    for name, mib in (("data", 384), ("metadata", 32)):
        image = Path(tmp) / name
        with image.open("xb") as stream:
            stream.truncate(mib * 1024**2)
        options = []
        extended = "lazy_itable_init=0,lazy_journal_init=0"
        if name == "data":
            # vold assigns project IDs to application directories on /data/media.
            options = ["-I", "256", "-O", "encrypt,verity,quota,project"]
            extended += ",quotatype=usrquota:grpquota:prjquota"
        subprocess.run(["/usr/sbin/mkfs.ext4", "-q", "-b", "4096", "-m", "0",
                        "-E", extended, "-L", name,
                        *options, str(image)], check=True)
        if name == "data":
            header = subprocess.check_output(["/usr/sbin/dumpe2fs", "-h", str(image)],
                                             text=True, env={**os.environ, "LC_ALL": "C"})
            fields = dict(row.split(":", 1) for row in header.splitlines() if ":" in row)
            if (not {"project", "quota", "encrypt", "verity"} <=
                    set(fields["Filesystem features"].split()) or
                    int(fields["Inode size"]) < 256 or
                    any(int(fields.get(k + " quota inode", "0")) <= 0
                        for k in ("User", "Group", "Project"))):
                raise RuntimeError("Missing Android /data project quota support")
        subprocess.run(["/usr/sbin/e2fsck", "-fn", str(image)], check=True)
        directory = out / name
        directory.mkdir()
        digest = hashlib.sha256()
        with image.open("rb") as stream:
            for index in range(image.stat().st_size // chunk):
                block = stream.read(chunk)
                digest.update(block)
                if block != blank:
                    (directory / str(index)).write_bytes(block)
        (out / (name + ".size")).write_text(str(image.stat().st_size) + "\n")
        (out / (name + ".sha256")).write_text(f"{digest.hexdigest()}  {name}.img\n")
