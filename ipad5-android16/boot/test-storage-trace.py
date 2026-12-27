"""Exercise the packaged ARM64 shell with simulated failures and no device writes."""
import gzip
import platform
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).parent
RUN = [] if platform.machine() == "aarch64" else ["qemu-aarch64"]
entries = runpy.run_path(str(HERE / "prepare-return.py"))["entries"]
reader = runpy.run_path(str(HERE / "watch-j72t.py"))["EarlyReader"]


def test(path):
    files, _ = entries(gzip.decompress(path.read_bytes()))
    script = files["j72t-preinit"]
    # Only extract the reporting function and RAM storage sequence. All
    # BusyBox storage operations below resolve to the shell fixture.
    progress = script[script.index(b"    progress()"):script.index(b"    early_failure()")]
    progress = progress.replace(b"[ -c /dev/kmsg ]", b"false").replace(b"[ -c /dev/ttyGS0 ]", b"true")
    final = "preinit-cleanup" if b"progress preinit-cleanup\n" in script else "first-stage-init"
    marker = ("progress " + final + "\n").encode()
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
              "verify-writable", "detach-volatile", final]
    with tempfile.TemporaryDirectory() as temp:
        bb = Path(temp) / "busybox"
        bb.write_bytes(files["bin/busybox"])
        bb.chmod(0o700)
        subprocess.run([*RUN, bb, "sh", "-n"], input=script, timeout=5, check=True)
        for idx, stage in enumerate(stages):
            success = stage == final
            result = subprocess.run([*RUN, bb, "sh", "-c", fixture, "sh", stage],
                                    stdout=subprocess.PIPE, timeout=5)
            expected = stages[:idx+1] + ([] if success else ["failed-" + stage])
            observed = reader().feed(result.stdout)
            delayed = not success or (final + "|failed-*)").encode() in progress
            if (observed != expected or result.returncode != int(not success)
                    or ((result.stdout.splitlines()[-1:] == [b"delay 600000"]) != delayed)):
                raise AssertionError((stage, observed, result.returncode, result.stdout))
        if b"handoff_failure()" in script:
            helper = b""
            if b"recovery_report() {" in script:
                helper = script[script.index(b"recovery_report() {"):script.index(b"    early_failure()")]
                check_recovery(bb, helper)
            check_cleanup(bb, helper + script.split(marker, 1)[1])
    print("PASS six simulated failures, final marker and profile-specific USB timing")


def check_recovery(bb, helper):
    helper = helper.replace(b"[ -f /orchard/armed ]", b'[ "$armed" = 1 ]')
    helper = helper.replace(b"exec /orchard/return return", b"echo recovery; exit 33")
    fixture = b'''set -eu
bb=fixture
armed=$1
usb_owned=$2
usb_mounted=$2
usb_bound=$3
stage=attach-data
count=0
start_status() { echo reconnect; return 1; }
stop_status() { echo stop; return 1; }
progress() { stage=$1; echo "J72T $1"; return 1; }
fixture() {
    count=$((count+1))
    if [ "$count" -ge 6 ]; then exit 44; fi
}
'''
    for armed in ("0", "1"):
        for busy, bound in (("0", "0"), ("1", "0"), ("1", "1")):
            result = subprocess.run([*RUN, bb, "sh", "-c",
                                     fixture + helper + b"recovery_report\n", "sh", armed, busy, bound],
                                    capture_output=True, timeout=4)
            frames = reader().feed(result.stdout)
            expected = ["failed-attach-data"] * 3
            if armed == "1":
                expected += ["return-orchard"]
                assert result.returncode == 33 and result.stdout.endswith(b"stop\nrecovery\n")
            else:
                expected += ["recovery-unavailable", "failed-attach-data", "recovery-unavailable"]
                assert result.returncode == 44 and b"stop" not in result.stdout
            if frames != expected or result.stdout.count(b"reconnect") != int(busy == "0"):
                raise AssertionError(result)
    print("PASS armed and unarmed recovery with absent, busy and bound USB")


def check_cleanup(bb, tail):
    direct = tail.endswith(b'Android init next"\nexec /init\n')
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
        umount)
            if [ "$stage" = dev-unmount ] && [ "$fail" = dev-detach ]; then return 1; fi
            [ "$stage" != "$fail" ] ;;
        awk) [ "$stage" != "$fail" ] ;;
        mount) echo "restore $5" ;;
        sleep|usleep) echo "delay $2" ;;
        *) exit 42 ;;
    esac
}
'''
    cases = [("usb-cleanup", []), ("none", [])]
    if b"stage=dev-detach" in tail:
        cases.extend([("dev-layout", []), ("dev-detach", []), ("dev-check", ["restore /dev"]),
                      ("proc-unmount", ["restore /dev"]), ("sys-unmount", ["restore /dev", "restore /proc"]),
                      ("dev-unmount", [])])
    else:
        cases.extend([("proc-unmount", []), ("sys-unmount", ["restore /proc"]),
                      ("dev-unmount", ["restore /sys", "restore /proc"])])
    for fail, restored in cases:
        result = subprocess.run([*RUN, bb, "sh", "-c", fixture + tail, "sh", fail],
                                capture_output=True, timeout=4)
        lines = result.stdout.decode().splitlines()
        if fail == "none" or (fail == "dev-unmount" and b"stage=dev-detach" in tail):
            expected = ["android"] if direct else ["delay 2", "android"]
            if result.returncode or lines[-len(expected):] != expected or (direct and "delay 2" in lines):
                raise AssertionError(result)
        else:
            expected = restored + ["reconnect"]
            if b"recovery_report() {" in tail:
                expected += ["J72T failed-" + fail, "delay 1"] * 3
                expected += ["J72T return-orchard", "delay 600000", "recovery"]
            else:
                expected += ["J72T failed-" + fail, "delay 5", "recovery"]
            if result.returncode != 33 or lines != expected:
                raise AssertionError((fail, lines, result.stderr))
    print("PASS simulated cleanup and init dispatch outcomes", len(cases), "cases")


if __name__ == "__main__":
    test(Path(sys.argv[1]))
