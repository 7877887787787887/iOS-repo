"""Verify the module imports in a pinned H4 launch package without booting it."""
from pathlib import Path
import runpy
import sys
import tempfile

here = Path(__file__).resolve().parent
dual = runpy.run_path(str(here / "bind-h4-dual.py"))
require = dual["require"]
versions = runpy.run_path(str(here.parent / "kernel/check-module-versions.py"))


def check(package, kernel, modules, *, tablet=False, codec=False):
    tablet = tablet or codec
    module = "h4-tablet-codec.py" if codec else "h4-tablet-package.py"
    variant = runpy.run_path(str(here / module)) if tablet else None
    expected = variant["PAIR"] if tablet else dual["LAUNCH"]
    initrd_pin = variant["INITRD"] if tablet else dual["LAUNCH_INITRD"]
    image = (package / "trial/linux").read_bytes()
    hashes, initrd, _ = dual["c"]["verify_inputs"](
        image, (package / "trial/initrd").read_bytes(), dual["KERNEL"], initrd_pin)
    require(hashes == expected, "Unexpected H4 image bindings")
    require(image == (kernel / "arch/arm64/boot/Image.gz").read_bytes(), "Different kernel build")
    exports = (kernel / "vmlinux.symvers").read_text().splitlines()
    table = (modules / "Module.symvers").read_bytes()
    require(dual["sha"](table) == "d0ed122661f5c054abbb401f6845254ccda0bbdfbc9c24660c3fc59757faf387",
            "Wrong module export table")
    require(sorted(exports) == sorted(row for row in table.decode().splitlines()
                                      if row.split()[2] == "vmlinux"), "Kernel export mismatch")
    vendor = package / "pair/vendor.img"
    with vendor.open("rb") as stream:
        dual["c"]["verify_image"](stream, hashes["vendor.img"], "vendor.img")
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="h4-crc-") as name:
        root = Path(name)
        early = root / "early"
        early.mkdir()
        for module in ("nvme.ko", "nvme-core.ko"):
            (early / module).write_bytes(initrd["storage/" + module])
        audit = runpy.run_path(str(here / "audit-h4-package.py"))
        audit["extract"](vendor, root / "vendor")
        drivers = root / "vendor/lib/modules"
        counts = versions["check"](modules, early, drivers)
        require(len(counts) == 43, "Incomplete early or vendor module set")
    print("PASS", len(exports), "kernel exports matched and", sum(counts.values()),
          "imports checked across", len(counts), "early and vendor modules")
    for name in ("nvme-core.ko", "nvme.ko", "apple_z2.ko", "powervr.ko", "brcmfmac.ko", "snd-soc-cs42l81.ko"):
        print(name, counts[name])


if __name__ == "__main__":
    tablet = sys.argv[1:2] in (["--tablet"], ["--codec-tablet"])
    args = sys.argv[1 + int(tablet):]
    if len(args) != 3:
        sys.exit("Expected [--tablet|--codec-tablet] H4_LAUNCH_PACKAGE KERNEL_BUILD_DIR MODULE_BUILD_DIR")
    check(*(Path(p) for p in args), tablet=tablet, codec=sys.argv[1] == "--codec-tablet")
