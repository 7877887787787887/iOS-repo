"""Exercise the packaged dual CPU checks with ARM64 BusyBox and simulated sysfs."""
import gzip
from pathlib import Path
import platform
import runpy
import subprocess
import sys
import tempfile

tools = runpy.run_path(str(Path(__file__).with_name("bind-h4-dual.py")))
sha = tools["sha"]
if not __debug__:
    sys.exit("Enable assertions")
tablet = sys.argv[1:2] in (["--tablet"], ["--codec-tablet"])
args = sys.argv[1 + int(tablet):]
if len(args) != 1:
    sys.exit("Expected [--tablet|--codec-tablet] TRIAL")
trial = Path(args[0])
module = "h4-tablet-codec.py" if sys.argv[1] == "--codec-tablet" else "h4-tablet-package.py"
variant = runpy.run_path(str(Path(__file__).with_name(module))) if tablet else None
listing = (trial / "SHA256SUMS").read_bytes()
launch = sha(listing) == tools['LAUNCH_LIST']
if tablet:
    assert sha(listing) == variant["LIST"]
direct = tablet or launch or sha(listing) == "cd50ac79c268b262cef69a3135e0c51cf4ef8108cc1cffc2ef1420993bdd99bb"
assert direct or sha(listing) == "50f358ec249d32359078fc77f4209cf8df00e51a4603b279a51def665fd78d1c"
for line in listing.decode().splitlines():
    pin, name = line.split("  ")
    assert not (trial / name).is_symlink() and sha((trial / name).read_bytes()) == pin
files, _ = tools["t"]["entries"](gzip.decompress((trial / "initrd").read_bytes()), {})
script = files["j72t-preinit"]
if direct:
    assert script.endswith(b'Android init next"\nexec /init\n')
    try:
        tools["direct_init"](script)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted repeated init edit")
pins = tools["LAUNCH"] if launch else tools["service"]["ADBE"]
image_root = tools["c"]["image_root"]
if tablet:
    pins = variant["PAIR"]
    image_root = variant["image_root"]
stage_name = (variant or {}).get("stage_name", tools["c"]["stage_name"])
assert image_root(script, pins).name == stage_name(pins)
for changed, pair in ((script + b" ", pins), (script, {**pins, "vendor.img": "0" * 64}),
                      (script, {**pins, "system.img": "1" * 64})):
    try:
        image_root(changed, pair)
    except ValueError:
        continue
    raise AssertionError("Accepted changed preinit or image pair")
print("PASS rejection of modified preinit and incorrect system or vendor")
check = tools["CHECK"]
assert script.count(b"        : > armed\n        cd /\n" + check + tools["ARMED"]) == 1
assert script.index(check) < script.index(b"progress storage-drivers")
assert b"set -e" in script[:script.index(check)]
fixture = b"""set -eu
bb=fixture
possible=$1
online=$2
timer=$3
fixture() {
    case "$2" in
        /sys/devices/system/cpu/possible) value=$possible ;;
        /sys/devices/system/cpu/online) value=$online ;;
        /sys/kernel/j72t_renew) value=$timer ;;
        *) exit 99 ;;
    esac
    [ "$value" != missing ] || return 1
    echo "$value"
}
trap 'echo recovery' EXIT
""" + check + b"trap - EXIT\necho ready\n"
cases = [("0-1", "0-1", value, value in ("420000", "419234", "1"))
         for value in ("420000", "419234", "1", "0", "420001", "bad", "-1", "", "missing")]
for cpu in ("0", "0-2", "missing", ""):
    cases.extend([(cpu, "0-1", "419234", False), ("0-1", cpu, "419234", False)])
with tempfile.TemporaryDirectory() as work:
    bb = Path(work) / "busybox"
    bb.write_bytes(files["bin/busybox"])
    bb.chmod(0o700)
    cmd = ([] if platform.machine() == "aarch64" else ["qemu-aarch64"]) + [bb, "sh"]
    subprocess.run(cmd + ["-n"], input=script, check=True, timeout=5)
    for possible, online, timer, valid in cases:
        r = subprocess.run(cmd + ["-c", fixture, "sh", possible, online, timer],
                           stdout=subprocess.PIPE, timeout=5)
        assert (r.returncode == 0) == valid and r.stdout == (b"ready\n" if valid else b"recovery\n"), (
            possible, online, timer, r)
print("PASS dual H4 packaged CPU and timer checks", len(cases), "cases")
