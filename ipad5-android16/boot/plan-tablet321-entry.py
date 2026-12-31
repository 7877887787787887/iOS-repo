#!/usr/bin/env python3
"""Validate the offline tablet321 package and model a J72t Orchard entry.

This prints a proposed entry only. It does not inspect or write a boot volume,
stage images, select a default, restart the iPad, or prove the candidate boots.
"""
import argparse
import hashlib
from pathlib import Path
import runpy
import uuid

HERE = Path(__file__).resolve().parent
READER_SHA256 = "5845af8d5d3a6ac1c33e8d1ae50d52346593edf53e426a2e110d8b5e3d785e21"
TAG = "dev-j72t-android-db861783"
BOARD = "s8003-j72t.dtb"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_package(package):
    require(package.is_dir() and not package.is_symlink(), "Expected a package directory")
    export = runpy.run_path(str(HERE / "export-h4-check.py"))
    for name, (size, pin) in export["inventory"]("tablet321").items():
        path = package / name
        require(not path.parent.is_symlink() and not path.is_symlink() and path.is_file(),
                "Missing regular package file " + name)
        require(path.stat().st_size == size and digest(path) == pin, "Changed package file " + name)
    codec = runpy.run_path(str(HERE / "h4-tablet-codec.py"))
    trial = package / "trial"
    kernel = (trial / "linux").read_bytes()
    initrd = (trial / "initrd").read_bytes()
    pair, members, _ = codec["c"]["verify_inputs"](kernel, initrd, codec["dual"]["KERNEL"], codec["INITRD"])
    require(pair == codec["PAIR"] and members["images.sha256"] == (trial / "images.sha256").read_bytes(),
            "Image manifest and initrd disagree")
    stage = codec["image_root"](members["j72t-preinit"], pair)
    args = (trial / "required-args.txt").read_text(encoding="ascii")
    tokens = args.split()
    values = lambda key: [t.partition("=")[2] for t in tokens if t.startswith(key + "=")]
    require(values("nr_cpus") == ["2"] and values("j72t_return") == ["420-dual"]
            and values("androidboot.hardware") == ["j72t"]
            and values("androidboot.fstab_suffix") == ["j72t"]
            and not any(t.startswith("root=") or t == "maxcpus" or t.startswith("maxcpus=") for t in tokens),
            "Unexpected boot arguments")
    return stage, args, {name: (trial / name).stat().st_size for name in ("linux", "initrd", BOARD)}


def make_entry(root, args):
    root = str(uuid.UUID(root))
    require(root != str(uuid.UUID(int=0)), "Root PARTUUID must not be nil")
    return (f"title Android 16 J72t tablet321 trial\n"
            f"version 7.3.0-rc1-j72t-android-dev16k\n"
            f"sort-key zz-j72t-trial\narchitecture aa64\n"
            f"linux /{TAG}/linux\ninitrd /{TAG}/initrd\n"
            f"devicetree /{TAG}/{BOARD}\n"
            f"options root=PARTUUID={root} ro rootflags=noload {args.strip()}\n")


def validate_entry(reader, root, text, sizes):
    root = str(uuid.UUID(root))
    blobs = {f"/{TAG}/{name}": size for name, size in sizes.items()}

    class SimulatedFiles:
        def file(self, path):
            if path not in blobs:
                raise reader["BootDiskError"]("Missing simulated payload")
            return [], blobs[path]

    def parse(entry_text, roots, board):
        entry = reader["parse_entry"](TAG, entry_text)
        reader["validate"](entry, SimulatedFiles(), roots, board)
        return entry

    candidate = parse(text, {root}, BOARD)
    require(not candidate.problems and candidate.root == root, "Reader rejected candidate")
    require(parse(text, set(), BOARD).problems and parse(text, {root}, "s8000-j72s.dtb").problems
            and parse(text.replace(f"/{TAG}/initrd", f"/{TAG}/missing"), {root}, BOARD).problems,
            "Reader accepted a missing root, wrong board or absent initrd")
    # This is a synthetic default check, not an inspection of the live iPad.
    original = reader["parse_entry"]("omarchy-a-offline", text)
    reader["validate"](original, SimulatedFiles(), {root}, BOARD)
    require(not original.problems and
            reader["default_entry"](reader["sort_entries"]([original, candidate]), "omarchy-a-*").id == original.id,
            "Synthetic Omarchy default changed")
    return candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("boot_reader", type=Path)
    parser.add_argument("root_partuuid", help="PARTUUID to model; use a synthetic UUID for offline tests")
    args = parser.parse_args()
    require(args.boot_reader.is_file() and not args.boot_reader.is_symlink()
            and digest(args.boot_reader) == READER_SHA256, "Unexpected Orchard boot reader")
    root = str(uuid.UUID(args.root_partuuid))
    stage, boot_args, sizes = check_package(args.package)
    entry = make_entry(root, boot_args)
    validate_entry(runpy.run_path(str(args.boot_reader)), root, entry, sizes)
    print("PASS nine tablet321 package files, initrd image binding and J72t boot arguments")
    print("PASS simulated Orchard reader; wrong board, root and missing initrd rejected")
    print("PASS synthetic Omarchy default remains selected")
    print("Stage path:", stage)
    print("OFFLINE ONLY: no volume checked or modified; no boot or recovery demonstrated")
    print(entry, end="")


if __name__ == "__main__":
    main()
