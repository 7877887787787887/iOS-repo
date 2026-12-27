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
RESPONSIVE_SYSTEM = "3c384513b00500424c0ac21b5a2a78e03db0d2c05bf8a76b0ddb0ae1e13a1076"
RESPONSIVE_VENDOR = "bfa87c5c9b349a42725480148fbb64a24789a71bb5cd5c2db5998e54938b7a45"
RESPONSIVE_INITRD = "f50348460a2b1924e7ae92488184317fe00237f6b9dceb7edea632eb5e5a6d5f"
CLEANUP_INITRD = "66736250a3ec1d652c466bcc2dd692510c4401b6df2037f8f2362b60073f5ae5"


FW_SYSTEM = "205e0e30e0a8f43e5ce04c7c9191dd363ce0d734131c5ce2bcb40618500eaa98"
FW_VENDOR = "a0e2080690a287486a0efb79f28e3ee866bbde60261c9b7f11df506b8059318a"
FW_INITRD = "c1e357f616fe5394cb144b6b3c746014e8e2bd6a9a1c85ae109631c94a515d83"


def bind_firmware(kernel, ramdisk, files, original):
    code = Path(__file__).with_name("trace-firmware-path.sh").read_bytes().replace(b"\r\n", b"\n")
    require(sha(code) == "2b9ef741ad8bb712ed397126e94a0ebea4cc8332731c25758cd56833c8be8ea7",
            "Unexpected firmware path hook")
    new = {"system.img": FW_SYSTEM, "vendor.img": FW_VENDOR}
    before = c["stage_name"](original).encode()
    target = c["stage_name"](new).encode()
    script = files["j72t-preinit"].replace(before, target)
    anchor = b'check_memory "$dt"\n'
    require(script.count(anchor) == 1, "Unexpected board check")
    script = script.replace(anchor, anchor + code)
    script = script.replace(b'first-stage-init|failed-*', b'preinit-cleanup|failed-*')
    manifest = files["images.sha256"]
    for name in original:
        manifest = manifest.replace(original[name].encode(), new[name].encode())
    edits = {"j72t-preinit": script, "images.sha256": manifest}
    rebuilt = merge["replace"](gzip.decompress(ramdisk), edits)
    hashes, checked, _ = c["verify_inputs"](kernel, rebuilt, tools["DEV_TIMER"], FW_INITRD)
    require(hashes == new and checked == {**files, **edits}
            and c["image_root"](script, hashes).name.encode() == target, "Firmware binding failed")
    return rebuilt, manifest, hashes


def detach_preinit(script):
    fix = Path(__file__).with_name("trace-dev-detach.sh").read_bytes().replace(b"\r\n", b"\n")
    require(sha(fix) == "961ec6043638a2ae07f6057935e5acab1c643afeec3c9a6fe16e00c43c273b79",
            "Unexpected devtmpfs cleanup")
    old = b'stage=dev-unmount\n"$bb" umount /dev\ndev_removed=1\n'
    hook = b'stage=proc-unmount\n'
    progress = b'progress first-stage-init\n'
    require(all(script.count(t) == 1 for t in (old, hook, progress)), "Unexpected handoff shape")
    return script.replace(old, b"").replace(hook, fix + hook).replace(progress, b"progress preinit-cleanup\n")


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


def rebind(files, opaque=False, responsive=False, cleanup=False, firmware=False):
    cleanup = cleanup or firmware
    responsive = responsive or cleanup
    require(not (opaque and responsive), "Choose one recovery profile")
    vendor_pin, ram_pin = (XRGB, XRGB_INITRD) if opaque else (PVR, PVR_INITRD)
    if responsive:
        vendor_pin, ram_pin = RESPONSIVE_VENDOR, RESPONSIVE_INITRD
    kernel, initrd = files["linux"], files["initrd"]
    old, members, _ = c["verify_inputs"](kernel, initrd, tools["DEV_TIMER"], BASE_INITRD)
    require(old == {"system.img": merge["SYSTEM"], "vendor.img": merge["FIXED_VENDOR"]}
            and members["images.sha256"] == files["images.sha256"], "Wrong source pair")
    tools["check_tools"](kernel, members["orchard/return"], True)
    require("orchard/armed" not in members and sha(members["orchard/Image"]) == tools["ORCHARD_IMAGE"],
            "Unexpected Orchard recovery state")
    new = {**old, "vendor.img": vendor_pin}
    if responsive:
        new["system.img"] = RESPONSIVE_SYSTEM
    script = members["j72t-preinit"]
    previous = c["image_root"](script, old).name.encode()
    target = c["stage_name"](new).encode()
    require(previous != target and script.count(previous) == 4, "Stage collision or wrong references")
    manifest = files["images.sha256"].replace(old["vendor.img"].encode(), vendor_pin.encode())
    if responsive:
        manifest = manifest.replace(old["system.img"].encode(), RESPONSIVE_SYSTEM.encode())
    edits = {"images.sha256": manifest, "j72t-preinit": script.replace(previous, target)}
    rebuilt = merge["replace"](gzip.decompress(initrd), edits)
    hashes, updated, _ = c["verify_inputs"](kernel, rebuilt, tools["DEV_TIMER"], ram_pin)
    require(hashes == new and updated == {**members, **edits}
            and c["image_root"](updated["j72t-preinit"], hashes).name.encode() == target,
            "Unexpected recovery changes")
    if cleanup:
        script = detach_preinit(updated["j72t-preinit"])
        rebuilt = merge["replace"](gzip.decompress(rebuilt), {"j72t-preinit": script})
        hashes, checked, _ = c["verify_inputs"](kernel, rebuilt, tools["DEV_TIMER"], CLEANUP_INITRD)
        require(hashes == new and checked == {**updated, "j72t-preinit": script}
                and c["image_root"](script, hashes).name.encode() == target,
                "Unexpected change outside preinit")
    if firmware:
        rebuilt, manifest, hashes = bind_firmware(kernel, rebuilt, checked, hashes)
    return {**files, "initrd": rebuilt, "images.sha256": manifest}, hashes


def build(source, system, vendor, output, opaque=False, responsive=False, cleanup=False, firmware=False):
    require(not output.exists() and not output.is_symlink(), "Use a new private output")
    files, hashes = rebind(load_trial(source), opaque, responsive, cleanup, firmware)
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
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument("--opaque-scanout", action="store_true")
    profiles.add_argument("--responsive", action="store_true")
    profiles.add_argument("--responsive-cleanup", action="store_true")
    profiles.add_argument("--firmware", action="store_true")
    a = parser.parse_args()
    build(a.source, a.system, a.vendor, a.output, a.opaque_scanout, a.responsive, a.responsive_cleanup, a.firmware)
