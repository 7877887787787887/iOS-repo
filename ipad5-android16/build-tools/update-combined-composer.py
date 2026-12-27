"""Produce a new combined J72t vendor with the ADBE headless-display fix."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

BASE = "1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d"
OLD = "bc55859b3eedbbfb9c47715e6cd0147b4894207178ac15f8b7dc102877e24329"
NEW = "fddd5330d3deec37c995763a817a72cf88ef152635600c4a88273549e40884a8"
SERVICE = "/bin/hw/android.hardware.composer.hwc3-service.drm"


def checked(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(original, replacement, output):
    checked(original.is_file() and sha(original.read_bytes()) == BASE, "Wrong vendor")
    payload = replacement.read_bytes()
    checked(sha(payload) == NEW, "Wrong composer")
    checked(not output.exists() and not output.is_symlink(), "Choose a new output")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        directory = Path(temp)
        image = directory / "vendor.img"
        shutil.copyfile(original, image)
        image.chmod(0o600)

        def run(*args):
            return subprocess.run(args, cwd=directory, check=True, capture_output=True,
                                  env=dict(os.environ, LC_ALL="C", E2FSPROGS_FAKE_TIME="1798329600")).stdout

        def verify(expected, label):
            run("e2fsck", "-fn", "vendor.img")
            checked(sha(run("debugfs", "-R", "cat " + SERVICE, "vendor.img")) == expected,
                    "Composer mismatch")
            meta = run("debugfs", "-R", "stat " + SERVICE, "vendor.img")
            checked(b"Mode:  0755" in meta and b"User:     0   Group:  2000" in meta,
                    "Wrong executable metadata")
            run("debugfs", "-R", f"ea_get -f {label} {SERVICE} security.selinux", "vendor.img")
            checked((directory / label).read_bytes() ==
                    b"u:object_r:hal_graphics_composer_default_exec:s0\0", "Wrong SELinux label")

        verify(OLD, "label")
        (directory / "composer").write_bytes(payload)
        (directory / "update").write_text("\n".join([
            f"rm {SERVICE}", f"write composer {SERVICE}", f"sif {SERVICE} mode 0100755",
            f"sif {SERVICE} uid 0", f"sif {SERVICE} gid 2000",
            f"ea_set -f label {SERVICE} security.selinux", ""]))
        run("debugfs", "-w", "-f", "update", "vendor.img")
        verify(NEW, "readback")
        os.link(image, output)
        print(sha(image.read_bytes()), output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("original", "replacement", "output"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    build(a.original, a.replacement, a.output)
