"""Bind the packaged J72t PowerVR pair to a private, host-only recovery trial."""
import argparse
import gzip
from pathlib import Path
import runpy
import shutil
import tempfile

merge = runpy.run_path(str(Path(__file__).with_name("merge-orchard-trial.py")))
c, tools = merge["checks"], merge["tools"]
sha, require = tools["sha"], c["require"]
BASE_LIST = "d8c1732422de3a9281e6217ef0dc70eba2d2da609b6b3c0542630236ecd7fdcf"
BASE_INITRD = "8e0edbdb59ce1fda049e01558c0549e33a426f204e760dd6b598d168030b1d63"
PVR = "5584243cb3a261ca2e71c10063d1681e9a9adf1c645f4507d2d05697a2e3238a"
XRGB = "b08b039adb67ec17082dc88ae8640cdb11ac550eb67e8cf55c7fd07880af7a31"
XRGB_INITRD = "5c71dd13ab78cbabd23cce470db1a5b8bd84d7955dd5708b891cfb165eb842be"
PVR_INITRD = "7f0a3c10d660baef2f337bc3fdccaf28a7248cce2602a3f0564a4bcd2d47206a"


def load_trial(source):
    listing = (source / "SHA256SUMS").read_bytes()
    require(sha(listing) == BASE_LIST, "Expected the original USB recovery file list")
    files = {}
    for line in listing.decode("ascii").splitlines():
        digest, name = line.split("  ")
        path = source / name
        require(path.is_file() and not path.is_symlink(), "Expected regular trial file")
        files[name] = path.read_bytes()
        require(sha(files[name]) == digest, f"Changed recovery input {name}")
    return files


def rebind(files, opaque=False):
    vendor_pin, ram_pin = (XRGB, XRGB_INITRD) if opaque else (PVR, PVR_INITRD)
    kernel, initrd = files["linux"], files["initrd"]
    old, members, _ = c["verify_inputs"](kernel, initrd, tools["DEV_TIMER"], BASE_INITRD)
    require(old == {"system.img": merge["SYSTEM"], "vendor.img": merge["FIXED_VENDOR"]}
            and members["images.sha256"] == files["images.sha256"], "Wrong source pair")
    tools["check_tools"](kernel, members["orchard/return"], True)
    require("orchard/armed" not in members and sha(members["orchard/Image"]) == tools["ORCHARD_IMAGE"],
            "Unexpected Orchard recovery state")
    new = {**old, "vendor.img": vendor_pin}
    script = members["j72t-preinit"]
    previous = c["image_root"](script, old).name.encode()
    target = c["stage_name"](new).encode()
    require(previous != target and script.count(previous) == 4, "Stage collision or wrong references")
    manifest = files["images.sha256"].replace(old["vendor.img"].encode(), vendor_pin.encode())
    edits = {"images.sha256": manifest, "j72t-preinit": script.replace(previous, target)}
    rebuilt = merge["replace"](gzip.decompress(initrd), edits)
    hashes, updated, _ = c["verify_inputs"](kernel, rebuilt, tools["DEV_TIMER"], ram_pin)
    require(hashes == new and updated == {**members, **edits}
            and c["image_root"](updated["j72t-preinit"], hashes).name.encode() == target,
            "Unexpected recovery changes")
    return {**files, "initrd": rebuilt, "images.sha256": manifest}, hashes


def build(source, system, vendor, output, opaque=False):
    require(not output.exists() and not output.is_symlink(), "Use a new private output")
    files, hashes = rebind(load_trial(source), opaque)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp) / "bundle"
        root.mkdir(mode=0o700)
        trial, pair = root / "trial", root / "pair"
        trial.mkdir(mode=0o700)
        pair.mkdir(mode=0o700)
        for name, src in (("vendor.img", vendor), ("system.img", system)):
            require(src.is_file() and not src.is_symlink(), "Expected regular partition image")
            dst = pair / name
            shutil.copyfile(src, dst)
            dst.chmod(0o400)
            with dst.open("rb") as stream:
                c["verify_image"](stream, hashes[name], name)
        for name, data in files.items():
            (trial / name).write_bytes(data)
        (trial / "SHA256SUMS").write_text("".join(f"{sha(data)}  {name}\n" for name, data in files.items()))
        (root / "HOST-ONLY.txt").write_bytes(files["HOST-ONLY.txt"])
        root.rename(output)
    print("Host-only stage", c["stage_name"](hashes))
    print("Recovery initrd", sha(files["initrd"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("source", "system", "vendor", "output"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--opaque-scanout", action="store_true")
    a = parser.parse_args()
    build(a.source, a.system, a.vendor, a.output, a.opaque_scanout)
