"""Build a separate H4 tablet app candidate with the original physical drivers. Offline only."""
import gzip
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
dual = runpy.run_path(str(HERE / "bind-h4-dual.py"))
require, sha, c = (dual[k] for k in ("require", "sha", "c"))
PAIR = {**dual["LAUNCH"], "system.img": "7158b7019d01b9c8684a20b19664f1162bb77652cc158324b492270d4560a774"}
SCRIPT = "b01dda06df2ff721534114b76482af74ffc679823a762129a28c89ec458d28cd"
INITRD = "23ea92c3363d922199275c1a667fff0d4f1c74eac262a79dcc6437de9f613c85"
LIST = "0477fc976e0140a01aedea36ea0c20384bf8bab4b7a979c8e8bf2a9628feb678"


def image_root(script, pair):
    name = c["stage_name"](PAIR)
    require(pair == PAIR and sha(script) == SCRIPT and script.count(name.encode()) == 4,
            "Unexpected tablet preinit or image binding")
    return Path("/") / name


def regular(path):
    require(path.is_file() and not path.is_symlink(), "Expected regular file " + path.name)
    return path


def payload(src):
    for folder in (src, src / "trial", src / "pair"):
        require(folder.is_dir() and not folder.is_symlink(), "Expected real package directories")
    listing = regular(src / "trial/SHA256SUMS").read_bytes()
    require(sha(listing) == dual["LAUNCH_LIST"], "Expected launch104 as input")
    data = {}
    for line in listing.decode().splitlines():
        pin, name = line.split("  ")
        data[name] = regular(src / "trial" / name).read_bytes()
        require(sha(data[name]) == pin, "Changed source file " + name)
    old, files, _ = c["verify_inputs"](data["linux"], data["initrd"], dual["KERNEL"], dual["LAUNCH_INITRD"])
    require(old == dual["LAUNCH"] and files["images.sha256"] == data["images.sha256"], "Unexpected source pair")
    before = c["image_root"](files["j72t-preinit"], old).name.encode()
    after = c["stage_name"](PAIR).encode()
    require(before != after and files["j72t-preinit"].count(before) == 4, "Unexpected source paths")
    edits = {"j72t-preinit": files["j72t-preinit"].replace(before, after),
             "images.sha256": data["images.sha256"].replace(old["system.img"].encode(), PAIR["system.img"].encode())}
    data["images.sha256"] = edits["images.sha256"]
    data["initrd"] = dual["merge"]["replace"](gzip.decompress(data["initrd"]), edits)
    hashes, actual, _ = c["verify_inputs"](data["linux"], data["initrd"], dual["KERNEL"], INITRD)
    require(actual == {**files, **edits}, "Recovery archive changed unexpectedly")
    image_root(actual["j72t-preinit"], hashes)
    listing = "".join(f"{sha(body)}  {name}\n" for name, body in data.items()).encode()
    require(sha(listing) == LIST, "Unexpected tablet manifest")
    return {**data, "SHA256SUMS": listing}


def stage_apps(system, canvas, clock, feedback, dest):
    # Keep the image writers' private-copy requirements. No virtual HALs,
    # test touch driver, camera override or synthetic power service.
    press = runpy.run_path(str(HERE / "h4-press.py"))
    apps = runpy.run_path(str(HERE / "h4-app-canvas.py"))
    desk = runpy.run_path(str(HERE / "h4-clock-canvas.py"))
    art = press["tablet"]["art"]
    require(shutil.disk_usage("/dev/shm").free > 2 << 30, "Not enough temporary RAM")
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="j72t-staged-") as tmp:
        previous = Path.cwd()
        try:
            os.chdir(tmp)
            image = Path(tmp) / "fs/pair/system.img"
            image.parent.mkdir(parents=True)
            shutil.copyfile(regular(system), image)
            press["tablet"]["stage_canvas"](image, canvas / "bundle")
            apps["stage"](image, canvas / "apps")
            desk["stage"](image, clock, False)
            art["check_copy"](image, desk["SYSTEM"])
            for path, (old, data) in press["inventory"](feedback).items():
                art["images"]["update"](image, path, "system_file", old, lambda _, body=data: body)
            art["check_copy"](image, PAIR["system.img"])
            shutil.copyfile(image, dest)
        finally:
            os.chdir(previous)


def build(src, canvas, clock, feedback, dest):
    require(not os.path.lexists(dest), "Use a new private output directory")
    data = payload(src)
    with tempfile.TemporaryDirectory(dir=dest.parent) as work:
        root = Path(work) / "candidate"
        root.mkdir(mode=0o700)
        pair, trial = root / "pair", root / "trial"
        pair.mkdir()
        trial.mkdir()
        for name, body in data.items():
            (trial / name).write_bytes(body)
            (trial / name).chmod(0o400)
        stage_apps(src / "pair/system.img", canvas, clock, feedback, pair / "system.img")
        shutil.copyfile(regular(src / "pair/vendor.img"), pair / "vendor.img")
        for name, pin in PAIR.items():
            image = pair / name
            image.chmod(0o400)
            with image.open("rb") as stream:
                c["verify_image"](stream, pin, name)
            subprocess.run(["e2fsck", "-fn", image], check=True)
        require(not os.path.lexists(dest), "Output appeared during build")
        root.rename(dest)
    print("PASS offline H4 tablet package", LIST)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 6:
        sys.exit("Expected LAUNCH104 CANVAS_DIR CLOCK_APK PRESS_BUNDLE NEW_OUTPUT")
    build(*(Path(a).absolute() for a in sys.argv[1:]))
