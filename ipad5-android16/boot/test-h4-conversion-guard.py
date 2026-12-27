"""Exercise the packaged VM driver allowlist without launching Android."""
from pathlib import Path
import os
import runpy
import shutil
import sys
import tempfile

module = runpy.run_path(str(Path(__file__).with_name("staged-software-display.py")))
digest = module["digest"]
package, donor, other = (Path(arg).absolute() for arg in sys.argv[1:])
source = package / "pair/vendor.img"
manifest = (package / "trial/images.sha256").read_bytes()
before = digest(source.read_bytes())
start = Path.cwd()
with tempfile.TemporaryDirectory(prefix="j72t-staged-", dir="/dev/shm") as temp:
    try:
        os.chdir(temp)
        image = Path("fs/guard/vendor.img")
        image.parent.mkdir(parents=True)
        shutil.copyfile(source, image)
        image.chmod(0o400)
        Path("alias.so").symlink_to(other)
        for candidate, expected in (
            (other, "Require the reviewed H4 conversion driver"),
            ("alias.so", "Expected the ARM64 VM queue driver"),
            (image, "Expected the ARM64 VM queue driver"),
        ):
            try:
                module["prepare"](image, donor, manifest, packaged=True, adbe=True,
                                  home=True, tablet=True, kms_allocator=True, motion=True,
                                  panel_props=True, dual_driver=candidate)
            except ValueError as error:
                if str(error) != expected:
                    raise
            else:
                raise RuntimeError("Unexpected driver accepted")
            if digest(image.read_bytes()) != before or image.stat().st_mode & 0o222:
                raise RuntimeError("Rejected driver changed the VM copy")
    finally:
        os.chdir(start)
if digest(source.read_bytes()) != before:
    raise RuntimeError("Native input changed")
print("PASS unrelated reviewed driver, symlink and wrong size rejected before mutation")
