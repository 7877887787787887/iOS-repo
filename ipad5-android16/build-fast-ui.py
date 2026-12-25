"""Precompile the three UI apps on the pinned paired J72t test image."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paired", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    tools = runpy.run_path(str(Path(__file__).with_name("build-j72t-startup.py")))
    target = args.destination.resolve()
    target.mkdir(mode=0o700, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=target) as scratch:
        work = Path(scratch)
        image = work / "system.img"
        shutil.copyfile(args.paired, image)
        if tools["digest"](image) != "ca1bb8e04a178e67cac789bc23d33adb0d2cfe9d101ec13eef1c2f6a2b40ec7f":
            raise ValueError("Expected paired test system.img")
        # Stabilize filesystem timestamps for comparisons across rebuilds.
        os.environ["E2FSPROGS_FAKE_TIME"] = "1798153200"
        subprocess.run(["e2fsck", "-fn", image], check=True)
        subprocess.run(["resize2fs", image, "1320M"], check=True)
        for name in ("Launcher3QuickStep", "Settings", "SystemUI"):
            tools["compile_app"](Path("out-j72t"), work, image, name, jobs=8)
        subprocess.run(["e2fsck", "-fn", image], check=True)
        checksum = tools["digest"](image)
        print(checksum, " system.img")
        image.rename(target / "system.img")
        (target / "SHA256SUMS").write_text(f"{checksum}  system.img\n")


if __name__ == "__main__":
    main()
