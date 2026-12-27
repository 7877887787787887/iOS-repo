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
    marker = b"progress first-stage-init\n"
    sequence = script[script.index(b"progress temporary-storage\n"):script.index(marker)+len(marker)]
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
        if b"handoff_failure()" in script:
            check_cleanup(bb, script.split(marker, 1)[1])
    print("PASS six simulated failures, successful handoff marker and final USB delay")


def check_cleanup(bb, tail):
    # Stub all privileged actions. Run the real shell trap with the packaged ash.
    tail = tail.replace(b"[ -f /orchard/armed ]", b"true")
    tail = tail.replace(b"exec /orchard/return return", b"trap - EXIT; echo recovery; exit 33")
    tail = tail.replace(b"exec /init", b"trap - EXIT; echo android; exit 0")
    fixture = b'''set -eu
bb=fixture
fail=$1
usb_bound=0
usb_mounted=0
usb_owned=0
stage=first-stage-init
stop_status() { [ "$stage" != "$fail" ]; }
start_status() { echo reconnect; }
progress() { echo "J72T $1"; }
fixture() {
    case "$1" in
        umount) [ "$stage" != "$fail" ] ;;
        mount) echo "restore $5" ;;
        sleep) echo "delay $2" ;;
        *) exit 42 ;;
    esac
}
'''
    for fail, restored in (("usb-cleanup", []), ("proc-unmount", []),
                           ("sys-unmount", ["restore /proc"]),
                           ("dev-unmount", ["restore /sys", "restore /proc"]),
                           ("none", [])):
        result = subprocess.run(["qemu-aarch64", bb, "sh", "-c", fixture + tail, "sh", fail],
                                capture_output=True, timeout=4)
        lines = result.stdout.decode().splitlines()
        if fail == "none":
            if result.returncode or lines[-2:] != ["delay 2", "android"]:
                raise AssertionError(result)
        elif (result.returncode != 33 or
              lines != restored + ["reconnect", "J72T failed-" + fail, "delay 5", "recovery"]):
            raise AssertionError((fail, lines, result.stderr))
    print("PASS four simulated cleanup failures and successful init dispatch")


if __name__ == "__main__":
    test(Path(sys.argv[1]))
