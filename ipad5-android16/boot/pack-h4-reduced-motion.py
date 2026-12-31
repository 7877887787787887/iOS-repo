"""Combine three reviewed private add-ons for the ARM64 H4 test runner."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import zipfile

PINS = {
    "Canvas-Apps-H4": "a8bec34939b397de2adba1b81ddd90a6a9b22841bad5b9ba4392525c8b150a80",
    "Classic-Touch": "fe116c7afd214ab77e6c09d0891e4fd1b5397969b995d1bd14b0f7b8f77df780",
    "Pinch": "2d6ac6c6f57fce4c97bfcccd8cb5db4345b0e8eb0069fe5cc91e66364750b67b",
}

LAUNCH = b"""#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $# == 5 && ( $5 == classic || $5 == pinch ) ]] || {
    echo "Usage: $0 BOOT PACKAGE RESPONSIVE_VM H4_FILES classic|pinch" >&2
    exit 2
}
here=$(dirname "$(realpath -e "$0")")
(cd "$here" && sha256sum -c SHA256SUMS)
bash "$1/run-h4-reduced-motion.sh" "$2" "$3" "$4" "$here/canvas" "$here/$5" "$5"
"""

README = b"""# Reduced motion for Android 16 on the H4 VM

This private add-on requires the H4 ARM64 KVM base, a source checkout
with run-h4-reduced-motion.sh, and the configured QEMU environment.
Never flash it to a device. Extract in a new directory. Set BOOT to
the absolute path to ipad5-android16/boot. From this directory run

    bash launch.sh "$BOOT" "$PACKAGE" "$RESPONSIVE_VM" "$H4_FILES" classic

Use pinch as the last argument for the two-contact diagnostic.
Each run uses fresh guest data. The regular profile retains normal
touch behavior. Both modes use the styled Android launcher and Canvas
apps, with animator duration zero verified during Android startup.
The script prints the private log path. Look next to it for report.json.
For recovery, exit this test and run the original H4 VM in a clean
shell. No change is needed to the base disk or physical iPad.
"""


def collect(directory):
    result = {"launch.sh": LAUNCH, "README.md": README}
    for label, expected in PINS.items():
        src = directory / f"J72t-{label}-VM.zip"
        if not src.is_file() or src.is_symlink() or src.stat().st_size > 64 << 20:
            raise ValueError("Missing or invalid " + src.name)
        raw = src.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("Wrong archive " + src.name)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if label == "Canvas-Apps-H4":
                for name in z.namelist():
                    if name.startswith(("bundle/", "progress/", "apps/")):
                        result["canvas/" + name] = z.read(name)
            elif label == "Classic-Touch":
                result["classic/j72t-vm-touch.ko"] = z.read("j72t-vm-touch.ko")
            else:
                for name in z.namelist():
                    if name.startswith("bundle/") or name == "j72t-vm-touch.ko":
                        result["pinch/" + name] = z.read(name)
    result["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(result.items())).encode()
    return result


def build(directory, output):
    entries = collect(directory)
    with output.open("xb") as stream, zipfile.ZipFile(stream, "w") as archive:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo(name, (2009, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(output) as archive:
        if sorted(archive.namelist()) != sorted(entries) or any(
                archive.read(name) != data for name, data in entries.items()):
            raise ValueError("VM add-on readback failed")
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_directory", type=Path)
    parser.add_argument("new_zip", type=Path)
    args = parser.parse_args()
    build(args.input_directory, args.new_zip)
