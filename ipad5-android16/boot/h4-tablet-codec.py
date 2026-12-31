"""Bind the tested Codec2 property to a separate, offline J72t tablet package."""
import gzip
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
tablet = runpy.run_path(str(HERE / "h4-tablet-package.py"))
codec = runpy.run_path(str(HERE / "h4-codec-candidate.py"))
dual, c, require, sha = (tablet[k] for k in ("dual", "c", "require", "sha"))
PAIR = {**tablet["PAIR"], "vendor.img": codec["TARGET"]}
SCRIPT = "91419db2fa60adc02c601dbd40af67daf3ea3e33e5270efdcff263d72658b02e"
INITRD = "db8617831c863193bd0ee2405b3eb5c6a3e46894b844a2417de16f7963a7a02c"
LIST = "652778c45a525a538e5aa4a753ebeb4bf8ddf57e5189fc59daf82732c59b1ac7"


def stage_name(pair):
    require(pair == PAIR, "Expected the Codec2 tablet pair")
    return c["stage_name"](pair) + "-" + pair["vendor.img"][:8]


def image_root(script, pair):
    name = stage_name(pair)
    require(sha(script) == SCRIPT and script.count(name.encode()) == 4,
            "Unexpected Codec2 tablet preinit")
    return Path("/") / name


def payload(src):
    for folder in (src, src / "trial", src / "pair"):
        require(folder.is_dir() and not folder.is_symlink(), "Expected tablet308 directories")
    trial = src / "trial"
    listing = tablet["regular"](trial / "SHA256SUMS").read_bytes()
    require(sha(listing) == tablet["LIST"], "Expected tablet308 manifest")
    data = {}
    for row in listing.decode().splitlines():
        digest, name = row.split("  ")
        data[name] = tablet["regular"](trial / name).read_bytes()
        require(sha(data[name]) == digest, "Changed tablet308 file " + name)
    old, files, _ = c["verify_inputs"](data["linux"], data["initrd"], dual["KERNEL"], tablet["INITRD"])
    before = tablet["image_root"](files["j72t-preinit"], old).name.encode()
    after = stage_name(PAIR).encode()
    require(files["images.sha256"] == data["images.sha256"] and before != after
            and old["vendor.img"] == codec["BASE"], "Wrong original tablet binding")
    edits = {"j72t-preinit": files["j72t-preinit"].replace(before, after),
             "images.sha256": files["images.sha256"].replace(codec["BASE"].encode(), codec["TARGET"].encode())}
    data["images.sha256"] = edits["images.sha256"]
    data["initrd"] = dual["merge"]["replace"](gzip.decompress(data["initrd"]), edits)
    pair, actual, _ = c["verify_inputs"](data["linux"], data["initrd"], dual["KERNEL"], INITRD)
    require(actual == {**files, **edits}, "Unrelated boot or recovery changes")
    image_root(actual["j72t-preinit"], pair)
    listing = "".join(f"{sha(body)}  {name}\n" for name, body in data.items()).encode()
    require(sha(listing) == LIST, "Unexpected Codec2 manifest")
    return {**data, "SHA256SUMS": listing}


def build(src, dest):
    require(not os.path.lexists(dest), "Use a new private output directory")
    data = payload(src)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        root = Path(tmp) / "candidate"
        trial, pair = root / "trial", root / "pair"
        root.mkdir(mode=0o700)
        trial.mkdir()
        pair.mkdir()
        for name, body in data.items():
            (trial / name).write_bytes(body)
            (trial / name).chmod(0o400)
        for name, pin in PAIR.items():
            source = tablet["regular"](src / "pair" / name)
            image = pair / name
            if name == "vendor.img":
                codec["build"](source, image)
            else:
                require(source.stat().st_size == 1409286144, "Unexpected tablet system length")
                shutil.copyfile(source, image)
            image.chmod(0o400)
            with image.open("rb") as f:
                c["verify_image"](f, pin, name)
            subprocess.run(["e2fsck", "-fn", image], check=True)
        require(not os.path.lexists(dest), "Output appeared during build")
        root.rename(dest)
    print("PASS offline Codec2 tablet package", LIST)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 3:
        sys.exit("Expected TABLET308 NEW_PRIVATE_PACKAGE")
    build(Path(sys.argv[1]), Path(sys.argv[2]))
