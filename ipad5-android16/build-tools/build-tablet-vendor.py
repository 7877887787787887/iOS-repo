"""Match a 1024x768 VirtIO screen to the logical size of the 2048x1536 J72t."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile

STATIC = "d8115f9c66dc4010a268be1a7516d5005fdc74de0e65fa0210cb3c90d3a19459"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vm_input", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    src, dest = args.vm_input, args.destination
    if not (src / "VM-ONLY.txt").is_file():
        raise ValueError("Expected VM-only input")
    content = (src / "vendor.img").read_bytes()
    if hashlib.sha256(content).hexdigest() != STATIC:
        raise ValueError("Expected the pinned static VirtIO reference vendor")
    original = b"\nro.sf.lcd_density=320\n"
    scaled = b"\nro.sf.lcd_density=160\n"
    before = subprocess.check_output(["debugfs", "-R", "cat /build.prop", src / "vendor.img"])
    if content.count(original) != 1 or before.count(original) != 1:
        raise ValueError("Density must have one unique occurrence in /build.prop")
    dest.mkdir(mode=0o700, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        image = Path(tmp) / "vendor.img"
        # Equal-size substitution preserves the pinned inode, extents, labels and permissions.
        image.write_bytes(content.replace(original, scaled))
        subprocess.run(["e2fsck", "-fn", image], check=True)
        after = subprocess.check_output(["debugfs", "-R", "cat /build.prop", image])
        if after != before.replace(original, scaled):
            raise ValueError("Vendor property readback mismatch")
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        (dest / "VM-ONLY.txt").write_text("Offline 160 dpi VirtIO tablet trial only. Never use on hardware.\n")
        (dest / "SHA256SUMS").write_text(f"{digest}  vendor.img\n")
        image.rename(dest / "vendor.img")
        print(digest, dest / "vendor.img")


if __name__ == "__main__":
    main()
