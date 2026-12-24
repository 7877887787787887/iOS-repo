#!/usr/bin/env python3
"""Test the real local trial archive with isolated synthetic export metadata."""
import gzip
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

tool = runpy.run_path(str(Path(__file__).with_name("bind-export.py")))
digest = tool["digest"]
trial, source = map(Path, sys.argv[1:3])
trusted = sys.argv[3]
hashes, raw, files = tool["inspect"](trial, trusted)


def sums(folder, paths):
    (folder / "SHA256SUMS").write_text("".join(
        f"{digest(folder / path)}  {path}\n" for path in paths), encoding="ascii", newline="\n")


def reject(reason, operation):
    try:
        operation()
    except ValueError as exc:
        if reason not in str(exc):
            raise
        print("Rejected", reason)
        return
    raise AssertionError(reason)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    export = root / "synthetic"
    kernel = export / "kernel"
    first = export / "first-stage-inputs"
    kernel.mkdir(parents=True)
    first.mkdir()
    overlay = "j72t-internal-nvme-overlay.tar.gz"
    shutil.copyfile(source / overlay, kernel / overlay)
    shutil.copyfile(trial / "linux", kernel / "Image.gz")
    shutil.copyfile(trial / "s8003-j72t.dtb", kernel / "s8003-j72t.dtb")
    sums(kernel, ["Image.gz", "s8003-j72t.dtb", overlay])
    (export / "init").write_bytes(files["init"])
    (first / "android-init.input").write_bytes(files["init"])
    report = dict(board="apple,j72t", transport="internal-nvme",
                  init_sha256=digest(export / "init"), storage_overlay_sha256=digest(kernel / overlay))
    for part in ("system", "vendor"):
        image = export / (part + ".img")
        image.write_bytes(bytes(1080) + b"\x53\xef" + part.encode())
        report[part + "_sha256"] = digest(image)
    for name in ("ui-check.json", "validated-inputs.json", "vendor.img.drivers.json"):
        (export / name).write_text("{}")

    def stage():
        (first / "first-stage-inputs.json").write_text(json.dumps(report))
        sums(first, ["first-stage-inputs.json", "android-init.input"])
        sums(export, ["system.img", "vendor.img", "init", "kernel/SHA256SUMS",
                      "first-stage-inputs/SHA256SUMS", "ui-check.json", "validated-inputs.json",
                      "vendor.img.drivers.json"])

    def run():
        tool["bind"](trial, trusted, export, root / "bound")

    stage()
    run()
    output = root / "bound"
    archive = output / "initrd"
    def read_archive(name=None):
        if shutil.which("cpio"):
            args = ["-it"] if name is None else ["-i", "--to-stdout", name]
            return subprocess.check_output(["cpio", "--quiet", *args],
                                           input=gzip.decompress(archive.read_bytes()))
        return subprocess.check_output(["tar", "-tf", str(archive)] if name is None else
                                       ["tar", "-xOf", str(archive), name])

    listing = read_archive().decode().splitlines()
    assert set(listing) == set(files) | {"images.sha256"}
    for name in ("images.sha256", "init", "fstab.j72t", "j72t-preinit"):
        expected = (output / name).read_bytes() if name == "images.sha256" else files[name]
        assert read_archive(name) == expected
    print("Independent CPIO reader verified the bound archive")
    reject("new destination", run)
    reject("Already bound", lambda: tool["insert"](gzip.decompress(archive.read_bytes()), b"x"))
    reject("Different trial", lambda: tool["inspect"](trial, "0" * 64))
    shutil.rmtree(output)
    report["board"] = "apple,j72s"
    stage()
    reject("Unexpected board", run)
    report["board"] = "apple,j72t"
    stage()
    (export / "vendor.img").write_bytes(b"changed")
    reject("Checksum mismatch", run)
    stage()
    reject("reports differ", run)
    assert not output.exists()
