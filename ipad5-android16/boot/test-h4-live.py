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
STANDALONE = {
    "panel-diagnostic": "export-h4-panel.py",
    "revalidate-diagnostic": "export-h4-revalidate.py",
    "bands-diagnostic": "export-h4-bands.py",
    "shade-diagnostic": "export-h4-shade.py",
    "lift-diagnostic": "export-h4-lift.py",
    "opaque-diagnostic": "export-h4-opaque.py",
    "restore-diagnostic": "export-h4-restore.py",
    "bar-blend-diagnostic": "export-h4-bar-blend.py",
    "scroll-tiles-diagnostic": "export-h4-scroll-tiles.py",
    "launch-rows-diagnostic": "export-h4-launch-rows.py",
    "flat-fade-diagnostic": "export-h4-flat-fade.py",
    "workspace-diagnostic": "export-h4-workspace.py",
    "rows-diagnostic": "export-h4-rows.py",
    "fade-diagnostic": "export-h4-fade.py",
}
DIAGNOSTICS = {
    "prime-diagnostic": "h4-prime-diagnostic-package.py",
    "display-diagnostic": "h4-dumb-device-package.py",
    "layers-diagnostic": "h4-layers-diagnostic-package.py",
    "yuv-diagnostic": "h4-yuv-diagnostic-package.py",
}


def remote(command, payload=b""):
    return subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
                           "ipad", command], input=payload, capture_output=True, timeout=90, check=True).stdout


def probe(package, current, profile="launch104", *, source=None, allocator=None):
    require(profile in ("launch104", "tablet321") or profile in STANDALONE or profile in DIAGNOSTICS,
            "Unknown preflight profile")
    variant = runpy.run_path(str(here / "h4-tablet-codec.py")) if profile == "tablet321" else None
    prime = None
    if profile in STANDALONE:
        require(source is None and allocator is None, "Expected a standalone panel package")
        prime = runpy.run_path(str(here / STANDALONE[profile]))
    if profile in DIAGNOSTICS:
        package_module = runpy.run_path(str(here / DIAGNOSTICS[profile]))
        # The wrappers update the original verifier's globals.
        prime = package_module.get("module", package_module)["verify"].__globals__
    require(re.fullmatch(r"/run/j72t-display-[a-zA-Z0-9]+/panel7/trial", current),
            "Expected the private installed H4 validation workspace")
    if profile in DIAGNOSTICS:
        require(source is not None and allocator is not None, "Expected original tablet321 and diagnostic allocator")
        prime["verify"](source, allocator, package)
    trial = package / "trial"
    listing = (trial / "SHA256SUMS").read_bytes()
    require(spec["sha"](listing) == (prime["LIST"] if prime else variant["LIST"] if variant else spec["LAUNCH_LIST"]),
            "Unexpected launch trial")
    payload = {}
    for line in listing.decode("ascii").splitlines():
        pin, name = line.split()
        file = trial / name
        require(file.is_file() and not file.is_symlink(), "Unexpected payload type")
        payload[name] = file.read_bytes()
        require(spec["sha"](payload[name]) == pin, "Changed " + name)
    hashes, files, needed = c["verify_inputs"](payload["linux"], payload["initrd"], spec["KERNEL"],
                                                prime["INITRD"] if prime else variant["INITRD"] if variant else spec["LAUNCH_INITRD"])
    expected = ({"system.img": prime["SYSTEM"], "vendor.img": prime["VENDOR"]} if prime else
                variant["PAIR"] if variant else spec["LAUNCH"])
    require(hashes == expected
            and files["images.sha256"] == payload["images.sha256"],
            "Wrong launch manifest")
    if variant:
        variant["image_root"](files["j72t-preinit"], hashes)
    if prime:
        require(spec["sha"](files["j72t-preinit"]) == prime["PREINIT"]
                and files["j72t-preinit"].count(prime["STAGE"].encode()) == 4,
                "Wrong diagnostic image binding")
    for name, pin in hashes.items():
        image = ((source / "pair/system.img" if name == "system.img" else package / "vendor.img")
                 if profile in DIAGNOSTICS else package / "pair" / name)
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
        if profile in ("scroll-tiles-diagnostic", "launch-rows-diagnostic"):
            # Use the FDT passed to the booted kernel. The archive's template
            # deliberately has no initialized scanout memory.
            display = runpy.run_path(str(here / "check-h4-display-tree.py"))
            display["check"](blob, runtime=True)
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
    mode = "--simulate-launch" if profile == "launch104" else "--simulate-" + profile
    command = (f"sudo -n sh -c 'cd {current} && exec python3 -I -B -c "
               f"\"import sys;exec(sys.stdin.buffer.read({len(runner)}))\" {mode}'")
    result = remote(command, runner + listing + b"".join(payload.values()))
    require(initial == remote(identity), "The tablet rebooted during observation")
    print(result.decode(), end="")
    print("PASS unchanged tablet boot session throughout the check")


if __name__ == "__main__":
    os.umask(0o077)
    args = sys.argv[1:]
    flags = {"--codec-tablet": "tablet321", **{"--" + key: key for key in STANDALONE},
             **{"--" + key: key for key in DIAGNOSTICS}}
    profile = flags.get(args[0], "launch104") if args else "launch104"
    if profile != "launch104":
        args = args[1:]
    if len(args) != (4 if profile in DIAGNOSTICS else 2):
        raise SystemExit("Expected [--codec-tablet|--panel-diagnostic|--revalidate-diagnostic|--bands-diagnostic|--shade-diagnostic|--lift-diagnostic|--fade-diagnostic|--rows-diagnostic|--workspace-diagnostic|--opaque-diagnostic|--flat-fade-diagnostic|--restore-diagnostic|--bar-blend-diagnostic|--scroll-tiles-diagnostic|--launch-rows-diagnostic] PACKAGE LIVE_DIR or " +
                         "|".join("--" + key for key in DIAGNOSTICS) + " CANDIDATE TABLET321 ALLOCATOR LIVE_DIR")
    try:
        if profile in DIAGNOSTICS:
            probe(Path(args[0]), args[3], profile, source=Path(args[1]), allocator=Path(args[2]))
        else:
            probe(Path(args[0]), args[1], profile)
    except subprocess.CalledProcessError as exc:
        # Never echo the remote script or private board data.
        raise SystemExit(f"Preflight command failed ({exc.returncode}): "
                         + exc.stderr.decode(errors="replace").splitlines()[-1][:160]
                         if exc.stderr else "Preflight command failed") from None
