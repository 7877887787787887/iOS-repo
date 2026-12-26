"""Test the private packager with published Orchard files and an inert initrd."""
from argparse import ArgumentParser, Namespace
import gzip
import io
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
from uuid import UUID
import zipfile

tool = runpy.run_path(str(Path(__file__).with_name("prepare-return.py")))
sha, entries = tool["sha"], tool["entries"]


def fixture(root, reference, binding):
    version, board = tool["RELEASE"].decode(), tool["BOARD"]
    token = "omarchy-00000000"
    options = f"root=PARTUUID={UUID(int=1)} rw rootwait fbcon=font:TER16x32"
    modules = root / "usr/lib/modules" / version
    boot = root / "boot" / token / version
    config = root / "boot/loader/entries" / f"{token}-{version}.conf"
    extra = root / "etc/orchard/initrd.d"
    for path in (modules / "dtb", boot / "initrd.d", config.parent, extra):
        path.mkdir(parents=True)
    linux = (reference / "Image.gz").read_bytes()
    tree = (reference / board).read_bytes()
    trailer = tool["record"](1, "TRAILER!!!", 0, b"")
    base = trailer + b"\0"
    for target, source, data in (("linux", "vmlinuz", linux), (board, "dtb/" + board, tree),
                                 ("initrd", "initrd", base)):
        (modules / source).write_bytes(data)
        (boot / target).write_bytes(data)
    prefix = f"/{token}/{version}/"
    head = (f"title Omarchy\nversion {version}\nsort-key omarchy\nlinux {prefix}linux\n"
            f"initrd {prefix}initrd\n")
    tail = f"devicetree {prefix}{board}\noptions {options}\narchitecture aa64\n"
    read = tool["installed_files"]
    args = root, token, (options + "\n").encode(), binding
    config.write_bytes((head + tail).encode())
    if read(*args)["initrd"] != base:
        raise AssertionError("Single initrd changed")
    (extra / "01-test").write_bytes(trailer)
    saved = boot / "initrd.d/01-test"
    saved.write_bytes(trailer)
    entry = head + f"initrd {prefix}initrd.d/01-test\n" + tail
    config.write_bytes(entry.encode())
    reject("Extra initrd mismatch", read, *args)
    saved.write_bytes(bytes(3) + trailer)
    original = read(*args)
    if original["initrd"] != base + bytes(3) + trailer:
        raise AssertionError("Extra initrd or alignment changed")
    for reason, bad in (("Unsafe extra", entry.replace("01-test", "../test")),
                        ("Duplicate or unordered", entry.replace(tail, f"initrd {prefix}initrd.d/01-test\n" + tail)),
                        ("duplicate boot", entry + "linux /other\n"),
                        ("Wrong boot entry paths", entry.replace(board, "other.dtb")),
                        ("Boot options", entry.replace(" rw ", " ro ")),
                        ("entry format", entry.replace("aa64", "arm"))):
        reject(reason, tool["check_entry"], dict(original, entry=bad.encode()))
    reject("Unexpected published", tool["check_entry"], dict(original, **{board: tree[:-1]}))
    (boot / board).write_bytes(tree[:-1])
    reject("Boot copy mismatch", read, *args)
    mount = "33 22 259:2 / /boot rw - vfat /dev/nvme0n1p2 rw"
    tool["check_mount"](mount, "259:2")
    reject("not mounted", tool["check_mount"], mount, "259:3")
    reject("not mounted", tool["check_mount"], mount.replace("vfat", "autofs"), "259:2")
    reject("not mounted", tool["check_mount"], mount + "\n" + mount, "259:2")
    reject("nested boot", tool["check_mount"], mount.replace("/boot", "/boot/loader"), "259:2")
    return original


def capture_bytes(original):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name in tool["FILES"]:
            archive.writestr(name, original[name])
    return stream.getvalue()


def reject(reason, fn, *args):
    try:
        fn(*args)
    except ValueError as exc:
        if reason not in str(exc):
            raise
        print("PASS rejected", reason)
    else:
        raise AssertionError(f"Accepted invalid input: {reason}")


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("archive", "timer", "helper", "reference"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--development", action="store_true")
    args = parser.parse_args()
    with zipfile.ZipFile(args.archive) as archive:
        pin = tool["checks"]["DEV_INITRD" if args.development else "INITRD"]
        raw = tool["checks"]["verified_bytes"](archive.read("bound/initrd"), pin, "initrd")
    base, _ = entries(raw)
    with tempfile.TemporaryDirectory() as temp:
        original = fixture(Path(temp), args.reference, base["omarchy.uuid.sha256"].strip())
    payload = capture_bytes(original)
    helper = args.helper.read_bytes()
    timer = args.timer.read_bytes()
    tool["check_tools"](timer, helper, args.development)
    reject("Unexpected timer", tool["check_tools"], timer, helper, not args.development)
    reject("Unexpected timer", tool["check_tools"], timer[:-1], helper, args.development)
    reject("Unexpected timer", tool["check_tools"], timer, helper[:-1], args.development)
    reject("Capture digest", tool["unpack_capture"], payload[:-1], sha(payload))
    reject("Different Omarchy", tool["pack"], raw, dict(original, binding=b"a" * 64), helper)
    reject("Wrong Orchard", tool["check_original"], dict(original, Image=original["Image"].replace(b"16k", b"64k")))
    other = capture_bytes(dict(original, entry=original["entry"].replace(b"aa64", b"arm")))
    reject("entry format", tool["unpack_capture"], other, sha(other))
    reject("initrd", tool["check_original"], dict(original, initrd=b""))
    reject("Expected one Orchard root", tool["check_original"], dict(original, cmdline=b"root=/dev/test rw rootwait\n"))
    reject("override", tool["check_original"],
           dict(original, cmdline=original["cmdline"].rstrip() + b" rdinit=/init\n"))
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        capture = path / "test-fixture.zip"
        capture.write_bytes(payload)
        out = path / "trial"
        request = Namespace(**vars(args), output=out, capture=capture, capture_sha256=sha(payload), staged_pair=False)
        if not args.development:
            staged = tool["staged_pair"](raw)
            staged_files, _ = entries(staged)
            script = staged_files["j72t-preinit"]
            checks = tool["checks"]
            hashes = checks["manifest"](base["images.sha256"])
            name = checks["stage_name"](hashes)
            if script.count(name.encode()) != 4 or checks["image_root"](script, hashes) != Path("/") / name:
                raise AssertionError("Staged paths disagree")
            reject("Unexpected source preinit", tool["staged_pair"], staged)
            reject("Unexpected staged", checks["image_root"], script + b" ", hashes)
            reject("Unexpected staged", checks["image_root"], script, {**hashes, "system.img": "0" * 64})
        tool["assemble"](request)
        reject("new private directory", tool["assemble"], request)
        rebuilt = gzip.decompress((out / "initrd").read_bytes())
        files, _ = entries(rebuilt)
        reject("Already has recovery", tool["pack"], rebuilt, original, helper)
        if (out / "linux").read_bytes() != timer or "orchard/armed" in files:
            raise AssertionError("Unsafe initial timer or armed state")
        if {n: data for n, data in files.items() if not n.startswith("orchard")} != base:
            raise AssertionError("Original files changed")
        sums = files["orchard/SHA256SUMS"].decode().splitlines()
        if len(sums) != 4 or any(sha(files["orchard/" + name]) != digest
                                 for digest, name in (line.split() for line in sums)):
            raise AssertionError("Invalid recovery manifest")
        for name in ("orchard/return", "orchard/Image", "orchard/initrd", "orchard/cmdline",
                     "orchard/SHA256SUMS", "images.sha256", "j72t-preinit"):
            if shutil.which("cpio"):
                actual = subprocess.check_output(["cpio", "--quiet", "-i", "--to-stdout", name],
                                                 input=rebuilt)
            else:
                actual = subprocess.check_output(["tar", "-xOf", str(out / "initrd"), name])
            if actual != files[name]:
                raise AssertionError(f"CPIO readback failed for {name}")
        print("PASS independent archive reader. No real Orchard boot or return tested.")


if __name__ == "__main__":
    main()
