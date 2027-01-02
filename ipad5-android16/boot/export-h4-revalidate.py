"""Package the VM-tested HWC3 recovery change for an offline J72t trial."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-panel.py"))
search, images = prior["search"], prior["images"]
tools = prior["motion"]["image_tools"]
PREFIX = "j72t-revalidate-diagnostic/"
SYSTEM = prior["SYSTEM"]
VENDOR = "9f69a6a3b8aca5838a63645e578eb71a43d576995ef61baddadfabbd927d6117"
INITRD = "bbb83152bef4012d4b51edf406fe918faa0ddfc191de4c3acc1bce7f96314c81"
PREINIT = "69d97cf91a36d701d842dde155fc146f33dbd8806402320df8cc323f8653dfc6"
LIST = "621fcaf5dd40ba1a1100b054600c264eeabaed48f8fdf21d93496a28a916389d"
COMPOSER = "4a41211024d820647985171d1207c889027570268017aa205a201e952f0ab6be"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]


def inventory():
    specs = prior["inventory"]()
    specs["pair/vendor.img"] = (specs["pair/vendor.img"][0], VENDOR)
    specs["trial/initrd"] = (14934849, INITRD)
    specs["trial/images.sha256"] = (
        154, "4766038161745c25e9b40c64e8c3d0802c21d2b40b034dd148d532c996cf4adb")
    specs["trial/SHA256SUMS"] = (470, LIST)
    return specs


def check_trial(trial, original=None):
    search["check_trial"](trial, original, system=SYSTEM, vendor=VENDOR, initrd=INITRD,
                          preinit=PREINIT, stage=STAGE)


def rebind(trial):
    search["rebind"](trial, prior=prior, system=SYSTEM, vendor=VENDOR, stage=STAGE,
                     validate=check_trial)


def verify(archive):
    search["verify"](archive, prefix=PREFIX, inventory=inventory, validate=check_trial)


def check_extracted(root):
    prior["check_extracted"](root, composer=COMPOSER)


def other_blocks(stream, size, owned):
    """Hash every byte outside the HWC allocation except ext4 s_kbytes_written."""
    prior["check"](size > 0 and size % 4096 == 0 and owned and min(owned) > 0
                   and max(owned) < size // 4096, "Unexpected HWC block map")
    digest = hashlib.sha256()
    for index in range(size // 4096):
        data = stream.read(4096)
        prior["check"](len(data) == 4096, "Truncated vendor image")
        if index in owned:
            continue
        if index == 0:
            # 1024-byte superblock offset plus 0x178 in ext4_super_block.
            data = data[:1400] + data[1408:]
        digest.update(data)
    prior["check"](not stream.read(1), "Trailing vendor bytes")
    return digest.hexdigest()


def vendor_snapshot(image):
    size = inventory()["pair/vendor.img"][0]
    prior["check"](image.stat().st_size == size, "Unexpected vendor length")
    result = subprocess.run(["debugfs", "-R", "blocks " + prior["HWC"], image],
                            capture_output=True, check=True)
    blocks = tuple(map(int, result.stdout.split()))
    prior["check"](len(blocks) == len(set(blocks)) == 75, "Unexpected composer allocation")
    with image.open("rb") as stream:
        return blocks, other_blocks(stream, size, set(blocks))


def build(source, composer, output):
    binary = tools["verified"](composer, 319240, COMPOSER)

    def edit_pair(system, vendor):
        before = vendor_snapshot(vendor)
        images["update"](vendor, prior["HWC"], "hal_graphics_composer_default_exec",
                         prior["COMPOSER"], lambda _: binary, mode="0755")
        prior["check"](vendor_snapshot(vendor) == before, "Unrelated changes to vendor image")
        print("PASS unchanged composer allocation and vendor bytes outside it except ext4 write accounting")

    search["assemble"](source, output, {}, prior=prior, prefix=PREFIX, inventory=inventory,
                       rebind=rebind, verify=verify, edit_pair=edit_pair)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("build")
    for name in ("source", "composer", "output"):
        create.add_argument(name, type=Path)
    modes.add_parser("verify").add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.source, args.composer, args.output)
    else:
        verify(args.archive)
