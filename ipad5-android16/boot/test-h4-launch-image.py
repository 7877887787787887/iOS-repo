"""Reproduce the packaged VM startup image in disposable tmpfs, with no hardware writes."""
from pathlib import Path
import os
import runpy
import shutil
import sys
import tempfile

here = Path(__file__).resolve().parent
dots = runpy.run_path(str(here / "vm-boot-dots.py"))
helpers = runpy.run_path(str(here / "responsive-images.py"))
digest = helpers["digest"]


def reproduce(source, output=None):
    if not source.is_file() or digest(source) != "ef78dcf8b103b7d1103d892acce0c7a4e282a580db9ecb6eb2df3b2dbb8eb969":
        raise ValueError("Expected original H4 system image")
    if shutil.disk_usage("/dev/shm").free < source.stat().st_size + (256 << 20):
        raise ValueError("Insufficient temporary space")
    start = Path.cwd()
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="j72t-staged-") as tmp:
        try:
            os.chdir(tmp)
            image = Path(tmp) / "fs" / "trial" / "system.img"
            image.parent.mkdir(parents=True)
            shutil.copyfile(source, image)
            image.chmod(0o400)
            dots["install"](image, digest, 2, packaged=True)
            helpers["update"](image, "/system/build.prop", "system_file",
                              "8222f749328efe1d9d4bcbc4968e72aded8d79293f798d5319925e6a95acb2e8",
                              helpers["early_gl"], mode="0600")
            result = digest(image)
            if result != "65f9956e2abb3115c7c4b9b95f9e715f8208dd1bc3b1522aaf0e567104bc2f91":
                raise ValueError("Startup image differs from the ARM64 KVM run")
            if output is not None:
                with image.open("rb") as inp, output.open("xb") as dst:
                    shutil.copyfileobj(inp, dst, 1 << 20)
                output.chmod(0o400)
            print("PASS reproduced VM startup system", result)
        finally:
            os.chdir(start)


if __name__ == "__main__":
    reproduce(Path(sys.argv[1]).resolve(strict=True))
