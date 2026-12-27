"""Build the private, offline two-core H4 candidate from the checked one-core trial."""
import gzip
import os
from pathlib import Path
import runpy
import sys
import tempfile

service = runpy.run_path(str(Path(__file__).with_name("bind-service.py")))
merge, t, c = (service[k] for k in ("merge", "t", "c"))
require, sha = t["require"], t["sha"]
LAUNCH_INITRD = "65acc02e1d3533b42a787e50c2f33a06d51082d126c306d4b316eaa97a44986c"
LAUNCH = {**service["ADBE"], "system.img": "65f9956e2abb3115c7c4b9b95f9e715f8208dd1bc3b1522aaf0e567104bc2f91"}
LAUNCH_LIST = "7374c43ab7eaf48661f2344eedad72454d5648ac130c237776ebbd3f7da2ca58"
DIRECT_INITRD = "39fdd299bd62e59d804f946e6bca2e365794951a633b37c27663a2bf4cf4c350"
DUAL_INITRD = "ea703e58237a08a473065a8c194cfe35e2b49a1d1d61d53c1730de595e138495"
BASE = "971142b1f2510c1bfa2830aed7e48d150caed60faf72eefee132239c7e57bf38"
KERNEL = "7325b5681056368d4bbca65af459992f832ad65a77fd30cc8516c45f9393c0b1"
CPU = b'        [ "$("$bb" cat /sys/devices/system/cpu/possible)" = 0 ]\n'
ARMED = b"        progress recovery-armed\n"
CHECK = b'''        [ "$("$bb" cat /sys/devices/system/cpu/possible)" = 0-1 ]
        [ "$("$bb" cat /sys/devices/system/cpu/online)" = 0-1 ]
        remaining=$("$bb" cat /sys/kernel/j72t_renew)
        case "$remaining" in ""|*[!0-9]*) exit 1 ;; esac
        [ "$remaining" -gt 0 ] && [ "$remaining" -le 420000 ] || exit 1
'''


def direct_init(script):
    tail = b'echo "J72t handoff: cleanup complete, executing Android init next"\n"$bb" sleep 2\nexec /init\n'
    require(script.endswith(tail) and script.count(tail) == 1, "Unexpected init dispatch")
    return script[:-len(tail)] + tail.replace(b'"$bb" sleep 2\n', b"")


def prepare(src, kernel, pair, *, direct=False):
    listing = (src / "SHA256SUMS").read_bytes()
    require(sha(listing) == BASE, "Expected original H4 trial")
    payload = {}
    for line in listing.decode().splitlines():
        pin, name = line.split("  ")
        p = src / name
        require(p.is_file() and not p.is_symlink(), "Expected regular " + name)
        payload[name] = data = p.read_bytes()
        require(sha(data) == pin, "Changed " + name)
    hashes, members, _ = c["verify_inputs"](payload["linux"], payload["initrd"],
                                            t["H4_TIMER"], t["ADBE_INITRD"])
    t["check_tools"](payload["linux"], members["orchard/return"], True, service=True, h4=True)
    require(hashes == service["ADBE"], "Wrong H4 pair")
    for name, pin in hashes.items():
        image = pair / name
        require(image.is_file() and not image.is_symlink(), "Expected regular image")
        with image.open("rb") as stream:
            c["verify_image"](stream, pin, name)
    require(kernel.is_file() and not kernel.is_symlink(), "Expected regular kernel")
    payload["linux"] = kernel.read_bytes()
    image = c["verified_bytes"](payload["linux"], KERNEL, "dual H4")
    for marker in (b"J72t dual timed trial enabled for 420 seconds", b"420-dual",
                   b"j72t_renew", b"android_usb"):
        require(marker in image, "Missing dual service feature")
    old = members["j72t-preinit"]
    require(old.count(CPU) == old.count(ARMED) == 1 and
            old.index(CPU) < old.index(b"./return load") < old.index(b": > armed") <
            old.index(ARMED) < old.index(b"progress storage-drivers"), "Unexpected recovery order")
    # Load the verified return image before testing secondary CPU and timer state.
    script = old.replace(CPU, b"").replace(ARMED, CHECK + ARMED)
    if direct:
        script = direct_init(script)
    payload["initrd"] = merge["replace"](gzip.decompress(payload["initrd"]), {"j72t-preinit": script})
    args = payload["required-args.txt"]
    require(args.count(b"nr_cpus=1 j72t_return=420 ") == 1, "Wrong H4 arguments")
    payload["required-args.txt"] = args.replace(b"nr_cpus=1 j72t_return=420 ",
                                                 b"nr_cpus=2 j72t_return=420-dual ")
    after, files, _ = c["verify_inputs"](payload["linux"], payload["initrd"], KERNEL,
                                         DIRECT_INITRD if direct else DUAL_INITRD)
    require(c["image_root"](script, hashes).name == c["stage_name"](hashes), "Wrong H4 stage")
    require(after == hashes and files == {**members, "j72t-preinit": script},
            "Unexpected dual recovery contents")
    return payload


def build(src, kernel, pair, output, *, direct=False):
    require(not output.exists() and not output.is_symlink(), "Expected unused output")
    payload = prepare(src, kernel, pair, direct=direct)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        trial = Path(tmp) / "trial"
        trial.mkdir(mode=0o700)
        for name, data in payload.items():
            (trial / name).write_bytes(data)
        listing = "".join(f"{sha(data)}  {name}\n" for name, data in payload.items())
        (trial / "SHA256SUMS").write_text(listing)
        trial.rename(output)
    print("Offline H4 dual trial", sha(listing.encode()))


if __name__ == "__main__":
    os.umask(0o077)
    direct = sys.argv[1:2] == ["--direct-init"]
    if direct:
        del sys.argv[1]
    if len(sys.argv) != 5:
        raise SystemExit("Expected ORIGINAL_H4 DUAL_IMAGE_GZ ADBE_PAIR NEW_DIRECTORY")
    build(*(Path(a).absolute() for a in sys.argv[1:]), direct=direct)
