"""Check the capture reader against Orchard's own boot-entries in a temporary Linux tree."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile
from uuid import UUID

tool = runpy.run_path(str(Path(__file__).with_name("prepare-return.py")))


def check(root, published, script):
    modules = root / "usr/lib/modules" / tool["RELEASE"].decode()
    board = tool["BOARD"]
    etc = root / "etc/orchard"
    boot = root / "boot"
    for directory in (modules / "dtb", etc / "initrd.d", boot):
        directory.mkdir(parents=True)
    (modules / "dtb" / board).write_bytes((published / "dtbs" / board).read_bytes())
    (modules / "vmlinuz").write_bytes((published / "Image.gz").read_bytes())
    trailer = tool["record"](1, "TRAILER!!!", 0, b"")
    (modules / "initrd").write_bytes(trailer + bytes(1))
    (etc / "initrd.d/01-test").write_bytes(trailer + bytes(2))
    (etc / "initrd.d/02-test").write_bytes(trailer)
    token = "omarchy-00000000"
    options = f"root=PARTUUID={UUID(int=1)} rw rootwait"
    (etc / "boot-entry").write_text(
        f"token={token}\ntitle=Omarchy\nsort_key=omarchy\ndevicetree={board}\noptions={options}\nboot_partuuid=\n")
    subprocess.run(["sh", script, "--root", root, "--boot", boot, "sync"], check=True)
    args = root, token, (options + "\n").encode(), b"a" * 64
    result = tool["installed_files"](*args)
    if result["initrd"] != trailer + bytes(4) + trailer + bytes(4) + trailer:
        raise AssertionError("Incorrect alignment or order")
    print("PASS Orchard-generated entry and two extra parts, length", len(result["initrd"]))
    (modules / "initrd").rename(modules / "test-initrd")
    (modules / "initrd").symlink_to("test-initrd")
    try:
        tool["installed_files"](*args)
    except ValueError as exc:
        if "Symlink" not in str(exc):
            raise
        print("PASS rejected symlink")
    else:
        raise AssertionError("Symlink accepted")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published", type=Path, required=True)
    parser.add_argument("--boot-entries", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder), args.published, args.boot_entries)
