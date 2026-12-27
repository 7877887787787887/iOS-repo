"""Build a private Orchard cold trial using the exact reviewed image pair and built-in J72t firmware."""
from pathlib import Path
import argparse
import gzip
import os
import runpy
import tempfile

here = Path(__file__).parent
binding = runpy.run_path(str(here / "bind-pvr-recovery.py"))
tools, merge, checks = (binding[key] for key in ("tools", "merge", "c"))
sha, require = binding["sha"], binding["require"]
SOURCE = "c0f7c5f7ee2aaa5e1355b9250d18a6a000c539c9318f02488ceb0876b9455d12"


def read_verified(trial):
    table = (trial / "SHA256SUMS").read_bytes()
    require(sha(table) == SOURCE, "Expected original firmware trial")
    files = {}
    for line in table.decode("ascii").splitlines():
        digest, name = line.split("  ")
        path = trial / name
        require(path.is_file() and not path.is_symlink(), "Invalid source file")
        files[name] = path.read_bytes()
        require(sha(files[name]) == digest, "Changed input " + name)
    return files


def build(source, image, output):
    require(not output.exists() and not output.is_symlink(), "Choose a new private output")
    data = read_verified(source / "trial")
    old, files, _ = checks["verify_inputs"](data["linux"], data["initrd"], tools["DEV_TIMER"], binding["FW_INITRD"])
    require(old == {"system.img": binding["FW_SYSTEM"], "vendor.img": binding["FW_VENDOR"]},
            "Unexpected staged images")
    require(files["images.sha256"] == data["images.sha256"], "Manifest differs")
    require(sha(files["orchard/Image"]) == tools["ORCHARD_IMAGE"] and "orchard/armed" not in files,
            "Recovery changed or already armed")
    for name, pin in old.items():
        path = source / "pair" / name
        require(path.is_file() and not path.is_symlink(), "Invalid image")
        with path.open("rb") as stream:
            checks["verify_image"](stream, pin, name)
    script = files["j72t-preinit"]
    path_hook = (here / "trace-firmware-path.sh").read_bytes().replace(b"\r\n", b"\n")
    require(script.count(path_hook) == 1 and script.count(b"first-stage-init) step=10") == 1,
            "Unexpected preinit")
    fixed = script.replace(path_hook, b"").replace(b"first-stage-init) step=10", b"preinit-cleanup) step=10")
    require(b"firmware_class/parameters/path" not in fixed and b"progress firmware-path" not in fixed
            and b"preinit-cleanup|failed-*)" in fixed, "Inspect or progress regression")
    edits = {"j72t-preinit": fixed}
    data["initrd"] = merge["replace"](gzip.decompress(data["initrd"]), edits)
    data["linux"] = image.read_bytes()
    new, checked, _ = checks["verify_inputs"](data["linux"], data["initrd"],
                                             tools["BUILTIN_TIMER"], tools["BUILTIN_INITRD"])
    tools["check_tools"](data["linux"], checked["orchard/return"], True, builtin=True)
    require(new == old and checked == {**files, **edits}
            and checks["image_root"](fixed, new).name == checks["stage_name"](old), "Unexpected payload change")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        trial = Path(tmp) / "trial"
        trial.mkdir(mode=0o700)
        for name, payload in data.items():
            (trial / name).write_bytes(payload)
        (trial / "SHA256SUMS").write_text("".join(f"{sha(payload)}  {name}\n" for name, payload in data.items()))
        trial.rename(output)
    print("Verified J72t embedded firmware trial", sha(data["linux"]), sha(data["initrd"]))


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("source", "image", "output"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    build(args.source, args.image, args.output)
