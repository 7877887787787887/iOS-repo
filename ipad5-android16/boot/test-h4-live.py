"""Pi-side read-only preflight of a bound launch package against the live J72t."""
import inspect
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
spec = runpy.run_path(str(here / "bind-h4-dual.py"))
c, require = spec["c"], spec["require"]


def remote(command, payload=b""):
    return subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
                           "ipad", command], input=payload, capture_output=True, timeout=90, check=True).stdout


def probe(package, current, profile="launch104"):
    require(profile in ("launch104", "tablet321"), "Unknown preflight profile")
    variant = runpy.run_path(str(here / "h4-tablet-codec.py")) if profile == "tablet321" else None
    require(re.fullmatch(r"/run/j72t-display-[a-zA-Z0-9]+/panel7/trial", current),
            "Expected the private installed H4 validation workspace")
    trial = package / "trial"
    listing = (trial / "SHA256SUMS").read_bytes()
    require(spec["sha"](listing) == (variant["LIST"] if variant else spec["LAUNCH_LIST"]),
            "Unexpected launch trial")
    payload = {}
    for line in listing.decode("ascii").splitlines():
        pin, name = line.split()
        file = trial / name
        require(file.is_file() and not file.is_symlink(), "Unexpected payload type")
        payload[name] = file.read_bytes()
        require(spec["sha"](payload[name]) == pin, "Changed " + name)
    hashes, files, needed = c["verify_inputs"](payload["linux"], payload["initrd"], spec["KERNEL"],
                                                variant["INITRD"] if variant else spec["LAUNCH_INITRD"])
    require(hashes == (variant["PAIR"] if variant else spec["LAUNCH"])
            and files["images.sha256"] == payload["images.sha256"],
            "Wrong launch manifest")
    if variant:
        variant["image_root"](files["j72t-preinit"], hashes)
    for name, pin in hashes.items():
        image = package / "pair" / name
        require(image.is_file() and not image.is_symlink(), "Expected regular image")
        with image.open("rb") as stream:
            c["verify_image"](stream, pin, name)

    identity = "cat /proc/sys/kernel/random/boot_id"
    initial = remote(identity)
    require(re.fullmatch(rb"[0-9a-f-]{36}\n", initial), "Missing session identity")
    # The original FDT contains private properties. Keep it in temporary RAM.
    with tempfile.TemporaryDirectory(dir="/dev/shm") as tmp:
        blob = Path(tmp) / "fdt"
        blob.write_bytes(remote("sudo -n cat /sys/firmware/fdt"))
        original = c["boot_properties"](blob)
    # Reuse the checked functions on the tablet, without installing tools or
    # exporting the partition identity, raw disk contents or device files.
    code = "import os, stat, struct, hashlib\nfrom pathlib import Path\n"
    for key in ("HMB", "PCIE"):
        code += f"{key} = {c[key]!r}\n"
    for key in ("require", "memory_properties", "ranges", "memory_banks", "check_memory",
                "orchard_namespace", "check_layout", "check_binding", "check_storage"):
        code += inspect.getsource(c[key]) + "\n"
    code += f"check_memory(Path('/proc/device-tree'), {needed}, {original!r})\n"
    code += f"check_storage(Path('/'), {files['omarchy.uuid.sha256']!r})\n"
    code += """for state in ('possible', 'online'):
    require(Path('/sys/devices/system/cpu', state).read_text().strip() == '0-1', 'CPU mismatch')
print('PASS live 2-CPU layout and root filesystem identity.')
"""
    print(remote("sudo -n python3 -I -B -", code.encode()).decode(), end="")
    runner = (here / "orchard-panel-entry.py").read_bytes()
    mode = "--simulate-tablet321" if variant else "--simulate-launch"
    command = (f"sudo -n sh -c 'cd {current} && exec python3 -I -B -c "
               f"\"import sys;exec(sys.stdin.buffer.read({len(runner)}))\" {mode}'")
    result = remote(command, runner + listing + b"".join(payload.values()))
    require(initial == remote(identity), "The tablet rebooted during observation")
    print(result.decode(), end="")
    print("PASS unchanged tablet boot session throughout the check")


if __name__ == "__main__":
    os.umask(0o077)
    args = sys.argv[1:]
    profile = "tablet321" if args[:1] == ["--codec-tablet"] else "launch104"
    if profile == "tablet321":
        args = args[1:]
    if len(args) != 2:
        raise SystemExit("Expected [--codec-tablet] OFFLINE_PACKAGE LIVE_H4_VALIDATION_DIRECTORY")
    try:
        probe(Path(args[0]), args[1], profile)
    except subprocess.CalledProcessError as exc:
        # Never echo the remote script or private board data.
        raise SystemExit(f"Preflight command failed ({exc.returncode}): "
                         + exc.stderr.decode(errors="replace").splitlines()[-1][:160]
                         if exc.stderr else "Preflight command failed") from None
