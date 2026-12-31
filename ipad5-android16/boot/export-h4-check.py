"""Create a private, read-only test data archive for the iPad file checker."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent.parent
PATHS = ("trial/HOST-ONLY.txt", "trial/SHA256SUMS", "trial/images.sha256",
         "trial/required-args.txt", "trial/s8003-j72t.dtb", "trial/linux",
         "trial/initrd", "pair/vendor.img", "pair/system.img")


def profile(tablet):
    if tablet == "tablet321":
        return "tablet321"
    if type(tablet) is not bool:
        raise ValueError("Invalid offline tablet profile")
    return "tablet308" if tablet else "launch104"


def inventory(tablet=False):
    source = (ROOT / "ipad-app/BundleCheck.swift").read_text(encoding="utf-8")
    matches = re.findall(r'H4File\(path: "([^"]+)", length: (\d+), hash: "([a-f0-9]{64})"\)', source)
    original = matches[:len(PATHS)]
    changes, codec = matches[len(PATHS):len(PATHS)+4], matches[len(PATHS)+4:]
    if (tuple(path for path, _, _ in original) != PATHS
            or tuple(path for path, _, _ in changes) != ("trial/SHA256SUMS", "trial/images.sha256",
                                                          "trial/initrd", "pair/system.img")
            or tuple(path for path, _, _ in codec) != ("trial/SHA256SUMS", "trial/images.sha256",
                                                       "trial/initrd", "pair/vendor.img")):
        raise ValueError("Unexpected iPad package inventory")
    rows = {"launch104": original, "tablet308": original + changes, "tablet321": matches}
    return {path: (int(size), digest) for path, size, digest in rows[profile(tablet)]}


def check_archive(archive, tablet=False):
    specs = inventory(tablet)
    prefix = profile(tablet) + "/"
    with zipfile.ZipFile(archive) as source:
        if source.namelist() != [prefix + path for path in specs]:
            raise ValueError("Unexpected ZIP member list")
        for (name, (size, pin)), info in zip(specs.items(), source.infolist(), strict=True):
            if info.file_size != size or info.external_attr >> 28 != 8:
                raise ValueError("Invalid archive member " + name)
            with source.open(info) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != pin:
                    raise ValueError("Invalid content " + name)
    print("PASS archive matches all nine iPad app digests")


def export(root, destination, tablet=False):
    if root.is_symlink() or not root.is_dir() or destination.exists() or destination.is_symlink():
        raise ValueError("Expected a real package folder and a new destination")
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        path = Path(tmp) / "copy.zip"
        with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as out:
            for name, (size, _) in inventory(tablet).items():
                item = root / name
                if item.parent.is_symlink() or item.is_symlink() or not item.is_file() or item.stat().st_size != size:
                    raise ValueError("Missing or unexpected input " + name)
                meta = zipfile.ZipInfo(profile(tablet) + "/" + name)
                meta.create_system = 3
                meta.external_attr = 0o100400 << 16
                meta.compress_type = zipfile.ZIP_DEFLATED
                with item.open("rb") as reader, out.open(meta, "w") as writer:
                    shutil.copyfileobj(reader, writer, 1 << 20)
        check_archive(path, tablet)
        # Publish without replacing a file created concurrently.
        os.link(path, destination)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--tablet", action="store_true", help="Use the offline tablet308 profile")
    group.add_argument("--codec-tablet", dest="tablet", action="store_const", const="tablet321",
                       help="Use the offline tablet321 profile")
    parser.add_argument("--from-package", type=Path, help="Export the private package directory")
    args = parser.parse_args()
    if args.from_package:
        export(args.from_package, args.archive, args.tablet)
    else:
        check_archive(args.archive, args.tablet)
