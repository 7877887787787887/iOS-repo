#!/usr/bin/env python3
"""Encode clean ext4 templates as nonzero 16 KiB chunks for a private tmpfs."""
import hashlib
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
        options = ["-O", "encrypt,verity,quota"] if name == "data" else []
        subprocess.run(["/usr/sbin/mkfs.ext4", "-q", "-b", "4096", "-m", "0",
                        "-E", "lazy_itable_init=0,lazy_journal_init=0", "-L", name,
                        *options, str(image)], check=True)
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
