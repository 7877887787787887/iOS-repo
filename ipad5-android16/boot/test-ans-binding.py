"""Host-only checks for cross-pairing Android vendor and NVMe receiver files."""
from pathlib import Path
import gzip
import os
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
bind = runpy.run_path(str(here / "bind-pvr-recovery.py"))
prepare = runpy.run_path(str(here / "prepare-ans-pair.py"))
require = bind["require"]
VERIFY = here / "verify-ans-receiver.sh"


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


def check(root, *args):
    return subprocess.run(["bash", "-e", *args], cwd=root, capture_output=True,
                          env=dict(os.environ, LC_ALL="C"))


def test_receiver(good, wrong, offline=False):
    args = [VERIFY, "--offline"] if offline else [VERIFY]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for path in good.iterdir():
            (root / path.name).symlink_to(path)
        require(check(root, *args).returncode == 0, "Valid receiver rejected")
        if offline:
            for command in ([VERIFY], ["-c", 'source "$1" --offline', "test", VERIFY]):
                result = check(root, *command)
                require(result.returncode and b"restricted to standalone" in result.stderr,
                        "Receiver accepted outside standalone offline check")
        (root / "initrd").unlink()
        (root / "initrd").symlink_to(wrong / "initrd")
        result = check(root, *args)
        require(result.returncode and b"initrd: FAILED" in result.stdout, "Mixed initrd accepted")
        (root / "SHA256SUMS").unlink()
        # Even a self-consistent but unreviewed list must be rejected.
        (root / "initrd").unlink()
        (root / "initrd").symlink_to(good / "initrd")
        rows = (good / "SHA256SUMS").read_text().splitlines(keepends=True)
        (root / "SHA256SUMS").write_text("".join(reversed(rows)))
        require(check(root, "-c", "sha256sum -c SHA256SUMS").returncode == 0, "Bad test manifest")
        result = check(root, *args)
        require(result.returncode and b"Unexpected receiver manifest" in result.stderr, "Unknown manifest")
    print("PASS receiver and rejection of mixed initrd and untrusted manifest")


def test_offline(source, reference, touch_bundle, fw_bundle, touch, firmware):
    """Check the first touch trial and later firmware experiment without loading either."""
    require(check(reference, VERIFY).returncode == 0, "Untrusted reference receiver")
    test_receiver(touch, firmware, offline=True)
    test_receiver(firmware, touch, offline=True)
    unpack = bind["tools"]["entries"]
    baseline, _ = unpack(gzip.decompress((reference / "initrd").read_bytes()))
    files = bind["load_trial"](source)
    for profile, bundle, good, wrong in (("responsive", touch_bundle, touch, firmware),
                                         ("firmware", fw_bundle, firmware, touch)):
        for name in ("Image", "receiver.args", "s8003-j72t.dtb", "HOST-ONLY.txt"):
            require((good / name).read_bytes() == (reference / name).read_bytes(),
                    "Changed receiver " + name)
        trial, hashes = bind["rebind"](files, **{profile: True})
        require(trial["initrd"] == (bundle / "trial/initrd").read_bytes(), "Wrong source trial")
        for name, digest in hashes.items():
            with (bundle / "pair" / name).open("rb") as image:
                bind["c"]["verify_image"](image, digest, name)
        modes, received_modes = {}, {}
        expected, _ = unpack(gzip.decompress(trial["initrd"]), modes)
        preinit = expected["j72t-preinit"]
        actual, _ = unpack(gzip.decompress((good / "initrd").read_bytes()), received_modes)
        for name in ("storage/nvme-core.ko", "storage/nvme.ko"):
            expected[name] = baseline[name]
        guard = b'cat /sys/devices/system/cpu/possible)" = 0 ]'
        require(preinit.count(guard) == 1, "Unknown CPU guard")
        expected["j72t-preinit"] = preinit.replace(guard, b'cat /sys/devices/system/cpu/possible)" = 0-1 ]')
        require(expected == actual and modes == received_modes, "Unexpected receiver ramdisk changes")
        other, _ = unpack(gzip.decompress((wrong / "initrd").read_bytes()))
        other_hashes = bind["c"]["manifest"](other["images.sha256"])
        require(all(other_hashes[n] != h for n, h in hashes.items()), "Unexpected image overlap")
        try:
            bind["c"]["image_root"](preinit, other_hashes)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted the other trial's staged images")
        print("PASS offline", profile, "receiver contents, modes and image bindings")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--offline"]:
        if len(sys.argv) != 8:
            raise SystemExit("Expected --offline BASE_TRIAL REFERENCE_PAIR TOUCH_BUNDLE FW_BUNDLE TOUCH_PAIR FW_PAIR")
        test_offline(*(Path(a).resolve(strict=True) for a in sys.argv[2:]))
    else:
        src, old, new, pair_old, pair_new = (Path(a).resolve(strict=True) for a in sys.argv[1:])
        test(src, old, new)
        test_receiver(pair_old, pair_new)
        test_receiver(pair_new, pair_old)
