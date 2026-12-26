"""Exercise Orchard's reference reader in memory. Never emit an installable entry."""
from pathlib import Path
import argparse
import runpy
import uuid


def check(reader, trial, pin):
    t = runpy.run_path(str(Path(__file__).with_name("prepare-return.py")))
    c = t["checks"]
    require = c["require"]
    kernel = (trial / "linux").read_bytes()
    initrd = (trial / "initrd").read_bytes()
    hashes, files, _ = c["verify_inputs"](kernel, initrd, t["DEV_TIMER"], pin)
    t["check_tools"](kernel, files["orchard/return"], True)
    require(t["sha"](files["orchard/Image"]) == t["ORCHARD_IMAGE"], "Wrong recovery kernel")
    stage = c["image_root"](files["j72t-preinit"], hashes)
    require(stage.name == c["stage_name"](hashes), "Missing staged pair")
    board = t["BOARD"]
    tree = (trial / board).read_bytes()
    require(t["sha"](tree) == t["ORCHARD_DTB"] == c["DEV_DTB"], "Wrong DTB")
    args = (trial / "required-args.txt").read_text("ascii").strip()
    require(args == "rdinit=/j72t-preinit androidboot.hardware=j72t androidboot.fstab_suffix=j72t "
            "nr_cpus=1 j72t_return=300 console=tty0 fbcon=nodefer loglevel=7 j72t.usbtrace=1",
            "Unexpected trial options")
    r = runpy.run_path(str(reader))
    # The staged image folder is NOT an arm64 root partition. Model a
    # separate synthetic root exclusively for the positive parser control.
    root = str(uuid.uuid4())
    prefix = f"/android-{root[:8]}/test"
    blobs = {prefix + "/linux": kernel, prefix + "/initrd": initrd, prefix + "/" + board: tree}

    class Fixture:
        def file(self, path):
            if path not in blobs:
                raise r["BootDiskError"]("unknown payload")
            return blobs[path]

    text = (f"title Android trial\nversion test\narchitecture aa64\nsort-key android\n"
            f"linux {prefix}/linux\ninitrd {prefix}/initrd\ndevicetree {prefix}/{board}\noptions ")

    def problems(options, roots, device=board):
        entry = r["parse_entry"]("trial", text + options)
        r["validate"](entry, Fixture(), roots, device)
        return entry.problems

    options = f"root=PARTUUID={root} ro rootflags=noload " + args
    require(not problems(options, {root}), "Synthetic Orchard entry rejected")
    require(problems(args, {root}), "Reader accepted RAM args without a root")
    require(problems(options, set()), "Reader accepted missing partition")
    require(problems(options, {root}, "s8000-j72s.dtb"), "Reader accepted wrong board")
    print("PASS synthetic entry, missing root, unknown partition and wrong board controls")
    print("RAM-only arguments cannot be installed unchanged. No real Android root tested.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", type=Path, help="Trusted Orchard tests/boot_reader.py")
    parser.add_argument("trial", type=Path)
    parser.add_argument("pin", help="Independently recorded SHA-256 of trial initrd")
    a = parser.parse_args()
    check(a.reader, a.trial, a.pin)
