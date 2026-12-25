"""Test the private packager with an inert synthetic Orchard fixture. Never load a kernel."""
from argparse import ArgumentParser, Namespace
import gzip
import io
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile
from uuid import UUID
import zipfile

tool = runpy.run_path(str(Path(__file__).with_name("prepare-return.py")))
sha, entries = tool["sha"], tool["entries"]


def fixture(binding):
    kernel = bytearray(64)
    struct.pack_into("<QQQ", kernel, 8, 0, 16384, 4)
    kernel[56:60] = b"ARMd"
    kernel.extend(b"Linux version " + tool["RELEASE"] + b" test only")
    # A trailer alone cannot boot Linux userspace.
    initrd = tool["record"](1, "TRAILER!!!", 0, b"")
    return {"Image": bytes(kernel), "initrd": initrd,
            "cmdline": f"root=PARTUUID={UUID(int=1)} rw rootwait\n".encode(), "binding": binding}


def capture_bytes(original):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, data in original.items():
            archive.writestr(name, data)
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
    for name in ("archive", "timer", "helper"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    with zipfile.ZipFile(args.archive) as archive:
        raw = tool["checks"]["verified_bytes"](archive.read("bound/initrd"), tool["checks"]["INITRD"], "initrd")
    base, _ = entries(raw)
    original = fixture(base["omarchy.uuid.sha256"].strip())
    payload = capture_bytes(original)
    helper = args.helper.read_bytes()
    timer = args.timer.read_bytes()
    tool["check_tools"](timer, helper)
    reject("Unexpected timer", tool["check_tools"], timer[:-1], helper)
    reject("Unexpected timer", tool["check_tools"], timer, helper[:-1])
    reject("Capture digest", tool["unpack_capture"], payload[:-1], sha(payload))
    reject("Different Omarchy", tool["pack"], raw, dict(original, binding=b"a" * 64), helper)
    reject("Wrong Orchard", tool["check_original"], dict(original, Image=original["Image"].replace(b"16k", b"64k")))
    reject("initrd", tool["check_original"], dict(original, initrd=b""))
    reject("Expected one Orchard root", tool["check_original"], dict(original, cmdline=b"root=/dev/test rw rootwait\n"))
    reject("override", tool["check_original"],
           dict(original, cmdline=original["cmdline"].rstrip() + b" rdinit=/init\n"))
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        capture = path / "test-fixture.zip"
        capture.write_bytes(payload)
        out = path / "trial"
        request = Namespace(**vars(args), output=out, capture=capture, capture_sha256=sha(payload))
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
