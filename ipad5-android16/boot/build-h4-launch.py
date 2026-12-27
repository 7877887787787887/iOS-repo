"""Generate a private offline H4 launch pair and bind its recovery archive."""
import gzip
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
d = runpy.run_path(str(here / "bind-h4-dual.py"))
reproduce = runpy.run_path(str(here / "test-h4-launch-image.py"))["reproduce"]
c, sha, require = d["c"], d["sha"], d["require"]


def build(src, original, dest):
    require(not dest.exists() and not dest.is_symlink(), "Expected unused output")
    listing = (src / "SHA256SUMS").read_bytes()
    require(sha(listing) == "cd50ac79c268b262cef69a3135e0c51cf4ef8108cc1cffc2ef1420993bdd99bb",
            "Expected offline direct H4 trial")
    payload = {}
    for line in listing.decode().splitlines():
        pin, name = line.split("  ")
        path = src / name
        require(path.is_file() and not path.is_symlink(), "Expected regular payload")
        payload[name] = path.read_bytes()
        require(sha(payload[name]) == pin, "Changed " + name)
    old, members, _ = c["verify_inputs"](payload["linux"], payload["initrd"], d["KERNEL"], d["DIRECT_INITRD"])
    require(old == d["service"]["ADBE"] and members["images.sha256"] == payload["images.sha256"],
            "Inconsistent direct input")
    new = d["LAUNCH"]
    before = c["image_root"](members["j72t-preinit"], old).name.encode()
    after = c["stage_name"](new).encode()
    edits = {"j72t-preinit": members["j72t-preinit"].replace(before, after),
             "images.sha256": members["images.sha256"].replace(old["system.img"].encode(),
                                                               new["system.img"].encode())}
    raw = gzip.decompress(payload["initrd"])
    payload["images.sha256"] = edits["images.sha256"]
    payload["initrd"] = d["merge"]["replace"](raw, edits)
    hashes, files, _ = c["verify_inputs"](payload["linux"], payload["initrd"], d["KERNEL"], d["LAUNCH_INITRD"])
    require(hashes == new and files == {**members, **edits} and
            c["image_root"](files["j72t-preinit"], new).name.encode() == after, "Bad launch binding")
    listing = "".join(f"{sha(data)}  {name}\n" for name, data in payload.items()).encode()
    require(sha(listing) == d["LAUNCH_LIST"], "Unexpected trial digest")
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        root = Path(scratch) / "candidate"
        trial, pair = root / "trial", root / "pair"
        trial.mkdir(parents=True)
        pair.mkdir()
        for name, data in payload.items():
            (trial / name).write_bytes(data)
        (trial / "SHA256SUMS").write_bytes(listing)
        for name, pin in new.items():
            source, image = original / name, pair / name
            require(source.is_file() and not source.is_symlink(), "Expected regular input")
            if name == "system.img":
                reproduce(source, image)
            else:
                shutil.copyfile(source, image)
                image.chmod(0o400)
            with image.open("rb") as stream:
                c["verify_image"](stream, pin, name)
            subprocess.run(["e2fsck", "-fn", image], check=True)
        root.rename(dest)
    print("PASS offline H4 launch package", sha(listing))


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 4:
        raise SystemExit("Expected DIRECT_TRIAL ORIGINAL_ADBE_PAIR NEW_OUTPUT")
    build(*(Path(arg).absolute() for arg in sys.argv[1:]))
