"""Compare every extracted system path in the original and offline H4 tablet pair."""
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import stat
import sys
import tempfile

HERE = Path(__file__).resolve().parent
tablet = runpy.run_path(str(HERE / "h4-tablet-package.py"))
require = tablet["require"]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def snapshot(root):
    result = {}
    for path in root.rglob("*"):
        name = "/" + path.relative_to(root).as_posix()
        kind = stat.S_IFMT(path.lstat().st_mode)
        content = None
        if kind == stat.S_IFLNK:
            content = os.readlink(path)
        elif kind == stat.S_IFREG:
            content = digest(path)
        result[name] = kind, content
    return result


def expected_files():
    press = runpy.run_path(str(HERE / "h4-press.py"))
    apps = runpy.run_path(str(HERE / "h4-app-canvas.py"))
    clock = runpy.run_path(str(HERE / "h4-clock-canvas.py"))
    base = press["base"]
    result = {clock["PATH"]: clock["NEW"]}
    for name, (path, _) in apps["originals"].items():
        result[path] = apps["pins"][name]
    for ext, (_, pin) in press["PINS"].items():
        folder = "/" if ext == ".apk" else "/oat/arm64/"
        result["/system/" + base["REL"] + folder + base["NAME"] + ext] = pin
    require(len(result) == 6, "Unexpected app inventory")
    return result


def compare(before, after):
    require(before.keys() == after.keys(), "Added or missing system path")
    require(all(before[k][0] == after[k][0] for k in before), "System path type changed")
    changed = {k: after[k][1] for k in before if before[k] != after[k]}
    require(changed == expected_files() and all(after[k][0] == stat.S_IFREG for k in changed),
            "Unexpected app or system content change")
    return sorted(changed)


def check(original, candidate):
    audit = runpy.run_path(str(HERE / "audit-h4-package.py"))
    # Reproduce the two permitted archive edits, including every recovery member.
    for name, body in tablet["payload"](original).items():
        require(tablet["regular"](candidate / "trial" / name).read_bytes() == body,
                "Unexpected tablet trial input " + name)
    require(shutil.disk_usage("/dev/shm").free > 3 << 30, "Need 3 GiB of temporary RAM")
    with tempfile.TemporaryDirectory(dir="/dev/shm") as work:
        copies = []
        for label, src, pins in (("original", original, tablet["dual"]["LAUNCH"]),
                                 ("tablet", candidate, tablet["PAIR"])):
            pair = src / "pair"
            for name, pin in pins.items():
                require(digest(tablet["regular"](pair / name)) == pin, "Unexpected image " + name)
            root = Path(work) / label
            audit["extract"](pair / "system.img", root)
            copies.append(snapshot(root))
        changed = compare(*copies)
        print("PASS", len(copies[0]), "system paths and", len(changed), "expected content changes")
        print(*changed, sep="\n")


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 3:
        sys.exit("Expected ORIGINAL_LAUNCH104 TABLET_CANDIDATE")
    check(*(Path(p).absolute() for p in sys.argv[1:]))
