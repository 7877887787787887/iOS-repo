"""Prepare a private Android runtime subset and compare the two H4 drawing drivers."""
import argparse
import hashlib
import os
from pathlib import Path
import platform
import re
import runpy
import shutil
from statistics import median
import subprocess
import tempfile

driver = runpy.run_path(str(Path(__file__).with_name("staged-software-display.py")))
MANIFEST = "15b12b4c62ebd3aaa679b8c4d98a172208240178bd7673e398115829371170cb"


def pin(path, expected):
    if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Unexpected input " + path.name)


def validate(folder):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Expected a private test directory")
    pin(folder / "MANIFEST", MANIFEST)
    files = {"MANIFEST"}
    for line in (folder / "MANIFEST").read_text().splitlines():
        checksum, name = line.split()
        pin(folder / name, checksum)
        files.add(name)
    if {p.name for p in folder.iterdir()} != files:
        raise ValueError("Unexpected runtime entries")


def prepare(rt, probe, geometry, destination):
    pin(geometry, driver["GEOMETRY"])
    pin(probe, "94cff086c574ca23ca1a4b64306ae57415944b79f161e9fd9c6a4ec22dec7ee7")
    if destination.exists() or destination.is_symlink():
        raise ValueError("Expected a new output directory")
    dirs = [rt / name for name in ("runtime/lib64/bionic", "vendor/lib64", "system/lib64")]
    todo = [probe, geometry, rt / "linker64"]
    checked = set()
    while todo:
        path = todo.pop()
        if path in checked:
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing regular input " + path.name)
        checked.add(path)
        info = subprocess.check_output(["readelf", "-d", path], env=dict(os.environ, LC_ALL="C"), text=True)
        for name in re.findall(r"Shared library: \[(.*?)\]", info):
            if name == "ld-android.so":
                continue
            if not re.fullmatch(r"[-+.@A-Za-z0-9_]+\.so", name):
                raise ValueError("Invalid library name")
            found = next((d / name for d in dirs if (d / name).is_file()), None)
            if not found:
                raise ValueError("Missing " + name)
            todo.append(found)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "draw"
        stage.mkdir()
        lines = []
        for path in sorted(checked - {geometry}, key=lambda p: p.name):
            target = stage / path.name
            shutil.copyfile(path, target)
            target.chmod(0o700 if target.name in ("linker64", "queue-probe") else 0o600)
            lines.append(hashlib.sha256(target.read_bytes()).hexdigest() + "  " + target.name + "\n")
        (stage / "MANIFEST").write_text("".join(lines))
        validate(stage)
        stage.rename(destination)
    print("PASS private H4 drawing probe and Android runtime")


def times(text):
    lines = text.splitlines()
    expected = "PASS cold and repeated triangle coverage, interpolation and clear pixels"
    if not lines or lines[-1] != expected:
        raise ValueError("Missing pixel verification")
    values = []
    for line in lines:
        if line.startswith("Draw "):
            match = re.fullmatch(r"Draw ([012]) submit to idle (\d+\.\d{3}) ms, mismatched pixels 0", line)
            if not match or int(match[1]) != len(values) or not 0 < float(match[2]) < 24000:
                raise ValueError("Invalid drawing measurement")
            values.append(float(match[2]))
    if len(values) != 3:
        raise ValueError("Incomplete draw sequence")
    return values


def compare_small(folder, small, control):
    compare(folder, small, control, small_targets=True)


def compare(folder, candidate, control, small_targets=False):
    if os.geteuid() == 0 or platform.machine() != "aarch64" or os.sysconf("SC_PAGE_SIZE") != 16384:
        raise ValueError("Expected an unprivileged ARM64 host with 16 KiB pages")
    validate(folder)
    pin(candidate, driver["SMALL" if small_targets else "GEOMETRY"])
    pin(control, driver["GEOMETRY" if small_targets else "SWIZZLE"])
    test = "small" if small_targets else "geometry"
    result = {test: [], "control": []}
    warning = False
    for name in (test, "control", "control", test, "control", test, test, "control"):
        proc = subprocess.run([folder / "linker64", folder / "queue-probe",
                               candidate if name == test else control],
                              cwd=folder, env={"LD_LIBRARY_PATH": str(folder)},
                              timeout=24, check=True, capture_output=True, text=True)
        if proc.stderr:
            if not all("failed to find generated linker configuration" in s for s in proc.stderr.splitlines()):
                raise RuntimeError("Unexpected Android runtime diagnostics")
            warning = True
        row = times(proc.stdout)
        result[name].append(row)
        print(name, *row)
    if warning:
        print("Offline linker warned about missing system linker configuration. Used private library path.")
    for name, rows in result.items():
        cold = median(r[0] for r in rows)
        warm = median(x for r in rows for x in r[1:])
        print(f"{name} cold median {cold:.3f} ms, repeated median {warm:.3f} ms")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(required=True)
    for name, op, params in (("prepare", prepare, ("rt", "probe", "geometry", "destination")),
                             ("compare-small", compare_small, ("folder", "small", "control")),
                             ("compare", compare, ("folder", "candidate", "control"))):
        sub = cmd.add_parser(name)
        sub.set_defaults(operation=op)
        for param in params:
            sub.add_argument(param, type=Path)
    args = vars(parser.parse_args())
    operation = args.pop("operation")
    operation(**{k: v.absolute() for k, v in args.items()})
