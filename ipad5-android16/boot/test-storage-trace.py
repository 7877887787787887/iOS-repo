"""Exercise the packaged ARM64 shell with simulated failures and no device writes."""
import gzip
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).parent
entries = runpy.run_path(str(HERE / "prepare-return.py"))["entries"]
reader = runpy.run_path(str(HERE / "watch-j72t.py"))["EarlyReader"]


def test(path):
    files, _ = entries(gzip.decompress(path.read_bytes()))
    script = files["j72t-preinit"]
    # Only extract the reporting function and RAM storage sequence. All
    # BusyBox storage operations below resolve to the shell fixture.
    progress = script[script.index(b"    progress()"):script.index(b"    early_failure()")]
    progress = progress.replace(b"[ -c /dev/kmsg ]", b"false").replace(b"[ -c /dev/ttyGS0 ]", b"true")
    sequence = script[script.index(b"progress temporary-storage\n"):script.index(b"\nstop_status\n")]
    fixture = b'''set -eu
bb=fixture
usb_bound=1
controller=fixture
fail=$1
panel_status() { :; }
fixture() {
    case "$1" in
        cat) echo configured ;;
        timeout) echo "J72T $stage" ;;
        usleep) echo "delay $2" ;;
        blockdev) [ "$stage" != "$fail" ] && echo 0 || echo 1 ;;
        mount|sh|losetup|umount) [ "$stage" != "$fail" ] ;;
        *) exit 42 ;;
    esac
}
''' + progress + b'''
trap 'progress "failed-$stage"' EXIT
''' + sequence + b'''
trap - EXIT
'''
    stages = ["temporary-storage", "restore-templates", "attach-data", "attach-metadata",
              "verify-writable", "detach-volatile", "first-stage-init"]
    with tempfile.TemporaryDirectory() as temp:
        bb = Path(temp) / "busybox"
        bb.write_bytes(files["bin/busybox"])
        bb.chmod(0o700)
        subprocess.run(["qemu-aarch64", bb, "sh", "-n"], input=script, timeout=5, check=True)
        for idx, stage in enumerate(stages):
            success = stage == "first-stage-init"
            result = subprocess.run(["qemu-aarch64", bb, "sh", "-c", fixture, "sh", stage],
                                    stdout=subprocess.PIPE, timeout=5)
            expected = stages[:idx+1] + ([] if success else ["failed-" + stage])
            observed = reader().feed(result.stdout)
            if (observed != expected or result.returncode != int(not success)
                    or result.stdout.splitlines()[-1:] != [b"delay 600000"]):
                raise AssertionError((stage, observed, result.returncode, result.stdout))
    print("PASS six simulated failures, successful handoff marker and final USB delay")


if __name__ == "__main__":
    test(Path(sys.argv[1]))
