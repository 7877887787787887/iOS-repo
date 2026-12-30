"""Exercise the packaged VM driver allowlist without launching Android."""
from pathlib import Path
import os
import runpy
import shutil
import sys
import tempfile

module = runpy.run_path(str(Path(__file__).with_name("staged-software-display.py")))
digest = module["digest"]
package, donor, other, *extra = (Path(arg).absolute() for arg in sys.argv[1:])
if len(extra) not in (0, 2, 3):
    raise SystemExit("Expected optional GEOMETRY TIMING [SMALL] inputs")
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
        rejected = "Require the reviewed H4 conversion driver"
        inputs = [(other, "off", rejected),
                  ("alias.so", "off", "Expected the ARM64 VM queue driver"),
                  (image, "off", "Expected the ARM64 VM queue driver")]
        if extra:
            geometry, timing = extra[:2]
            if [digest(p.read_bytes()) for p in extra[:2]] != [module["GEOMETRY"], module["TIMING"]]:
                raise ValueError("Wrong geometry or timing input")
            inputs.extend([(geometry, "trace", rejected), (timing, "check", rejected)])
        if len(extra) == 3:
            small = extra[2]
            if digest(small.read_bytes()) != module["SMALL"]:
                raise ValueError("Wrong small-target driver")
            inputs.extend([(small, "trace", rejected), (small, "off", rejected)])
        style_error = "Unexpected driver for styled Home"
        inputs.append((other, "check", style_error))
        if extra:
            inputs.extend([(geometry, "trace", style_error), (timing, "check", style_error)])
        if len(extra) == 3:
            inputs.append((small, "check", style_error))
        for candidate, pacing, expected in inputs:
            try:
                module["prepare"](image, donor, manifest, packaged=True, adbe=True,
                                  home=True, tablet=True, kms_allocator=True, motion=True,
                                  panel_props=True, dual_driver=candidate, pacing=pacing,
                                  retain_system=True, settings_probe=True, tablet_style=expected == style_error)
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
print("PASS incompatible tablet driver rejected before mutation")
print("PASS unrelated reviewed driver, symlink and wrong size rejected before mutation")
if extra:
    print("PASS geometry and timing driver mix-ups rejected before mutation")
if len(extra) == 3:
    print("PASS small-target driver rejected outside timing check")
