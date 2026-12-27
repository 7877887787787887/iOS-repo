"""Host-only checks for cross-pairing Android vendor and NVMe receiver files."""
from pathlib import Path
import os
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
bind = runpy.run_path(str(here / "bind-pvr-recovery.py"))
prepare = runpy.run_path(str(here / "prepare-ans-pair.py"))
require = bind["require"]


def test(source, default, opaque):
    files = bind["load_trial"](source)
    for mode, good, wrong in ((False, default, opaque), (True, opaque, default)):
        trial, hashes = bind["rebind"](files, mode)
        require(trial["initrd"] == (good / "trial/initrd").read_bytes(), "Nonrepeatable trial")
        require(hashes["vendor.img"] != bind["sha"]((wrong / "pair/vendor.img").read_bytes()),
                "Expected distinct vendor images")
        try:
            prepare["verify_vendor_digest"](wrong / "pair/vendor.img", hashes["vendor.img"])
        except ValueError as exc:
            if str(exc) != "Incorrect vendor":
                raise
        else:
            raise AssertionError("Accepted the other vendor")
    print("PASS both ramdisk rebuilds and both cross-vendor refusals")


def test_receiver(good, wrong):
    verify = here / "verify-ans-receiver.sh"
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for path in good.iterdir():
            (root / path.name).symlink_to(path)
        def check():
            return subprocess.run(["bash", "-e", verify], cwd=root, capture_output=True,
                                  env=dict(os.environ, LC_ALL="C"))
        require(check().returncode == 0, "Valid receiver rejected")
        (root / "initrd").unlink()
        (root / "initrd").symlink_to(wrong / "initrd")
        result = check()
        require(result.returncode and b"initrd: FAILED" in result.stdout, "Mixed initrd accepted")
        (root / "SHA256SUMS").unlink()
        (root / "SHA256SUMS").write_text("changed\n")
        result = check()
        require(result.returncode and b"Unexpected receiver manifest" in result.stderr, "Unknown manifest")
    print("PASS receiver and rejection of mixed initrd and untrusted manifest")


if __name__ == "__main__":
    src, old, new, pair_old, pair_new = (Path(a).resolve(strict=True) for a in sys.argv[1:])
    test(src, old, new)
    test_receiver(pair_old, pair_new)
    test_receiver(pair_new, pair_old)
