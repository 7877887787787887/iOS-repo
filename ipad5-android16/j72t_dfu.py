#!/usr/bin/env python3
"""Offline J72t installer preparation and read-only Linux USB detection."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def probe(bus=Path("/sys/bus/usb/devices")):
    devices = []
    for dev in bus.iterdir():
        if (dev / "idVendor").is_file() and (dev / "idVendor").read_text().strip() == "05ac":
            devices.append(dev)
    require(len(devices) == 1, f"Expected one Apple USB device, found {len(devices)}")
    dev = devices[0]
    pid = (dev / "idProduct").read_text().strip()
    require(pid == "1227", f"Apple USB 05ac:{pid} is outside DFU mode")
    serial = (dev / "serial").read_text()
    for field, expected in (("CPID", 0x8003), ("BDID", 0x12)):
        values = re.findall(r"(?:^|\s)" + field + r":(\S+)", serial)
        require(len(values) == 1 and re.fullmatch("[0-9a-fA-F]{1,8}", values[0])
                and int(values[0], 16) == expected, f"Missing or incompatible {field}")
    print("DFU descriptors match iPad6,12 J72tAP (S8003). No transfer performed.")


def checked(root, name):
    require(name and all(part not in ("", ".", "..") and re.fullmatch(r"[\w.-]+", part)
                         for part in name.split("/")), "Unsafe manifest path")
    path = root
    for part in name.split("/"):
        path = path / part
        require(not path.is_symlink(), "Symlinks are not allowed")
    # depmod emits an empty index when the early modules have no soft dependencies.
    softdep = re.fullmatch(r"(?:first-stage-inputs/)?early-storage/lib/modules/[\w.-]+/modules\.softdep", name)
    require(path.is_file() and (path.stat().st_size or softdep), f"Missing or empty {name}")
    return path


def manifest(root, required):
    hashes = {}
    for line in checked(root, "SHA256SUMS").read_text("ascii").splitlines():
        digest, separator, name = line.partition("  ")
        require(separator and re.fullmatch("[0-9a-f]{64}", digest) and name not in hashes,
                "Malformed or duplicate SHA256SUMS entry")
        with checked(root, name).open("rb") as source:
            require(hashlib.file_digest(source, "sha256").hexdigest() == digest,
                    f"Checksum mismatch for {name}")
        hashes[name] = digest
    require(required <= hashes.keys(), f"Missing checksums for {sorted(required - hashes.keys())}")
    return hashes


def verify_early_storage(overlay, first):
    expected = {name.removeprefix("early-storage/"): digest for name, digest in first.items()
                if name.startswith("early-storage/")}
    seen = set()
    with tarfile.open(overlay, "r:gz") as archive:
        for item in archive:
            if item.isdir():
                continue
            name = item.name.removeprefix("./")
            require(item.isfile() and name in expected and name not in seen,
                    f"Unexpected or duplicate storage entry: {name}")
            with archive.extractfile(item) as source:
                require(hashlib.file_digest(source, "sha256").hexdigest() == expected[name],
                        f"Mixed early storage: {name}")
            seen.add(name)
    require(seen == expected.keys() and any(name.endswith("/modules.load") for name in seen),
            "Incomplete early storage")


def verify(root):
    main = manifest(root, {"system.img", "vendor.img", "init", "ui-check.json",
                           "kernel/SHA256SUMS", "first-stage-inputs/SHA256SUMS"})
    kernel = manifest(root / "kernel", {"Image.gz", "s8003-j72t.dtb", "candidate.config",
                                        "modules.tar.gz", "kernel-release.txt",
                                        "j72t-internal-nvme-overlay.tar.gz"})
    first = manifest(root / "first-stage-inputs", {"first-stage-inputs.json", "android-init.input"})
    require(first["android-init.input"] == main["init"], "Mixed first-stage init")
    verify_early_storage(root / "kernel/j72t-internal-nvme-overlay.tar.gz", first)
    report = json.loads((root / "first-stage-inputs/first-stage-inputs.json").read_text())
    ui = json.loads((root / "ui-check.json").read_text())
    require(isinstance(ui, dict) and ui.get("scope") == "images" and ui.get("errors") == []
            and ui.get("firmware_link_and_labels_checked") is True, "Missing UI image checks")
    require(isinstance(report, dict) and report.get("board") == "apple,j72t"
            and report.get("transport") == "internal-nvme", "Wrong target")
    for key in ("system", "vendor", "init"):
        require(report.get(key + "_sha256") == main[key if key == "init" else key + ".img"],
                f"Mixed {key} inputs")
    require(report.get("storage_overlay_sha256") == kernel["j72t-internal-nvme-overlay.tar.gz"],
            "Mixed storage overlay")
    for key in kernel:
        require(isinstance(report.get("kernel_artifacts"), dict)
                and report["kernel_artifacts"].get(key) == kernel[key], "Mixed kernel inputs")
    compat = subprocess.check_output(["fdtget", str(root / "kernel/s8003-j72t.dtb"),
                                      "/", "compatible"], text=True).split()
    require(compat[:2] == ["apple,j72t", "apple,s8003"], "Wrong device tree")
    with (root / "init").open("rb") as source:
        elf = source.read(20)
        require(elf[:6] == b"\x7fELF\x02\x01" and elf[18:] == b"\xb7\0", "Wrong init architecture")
    files = {"SHA256SUMS", *main}
    files.update("kernel/" + name for name in kernel)
    files.update("first-stage-inputs/" + name for name in first)
    return sorted(files)


def stage(root, destination):
    files = verify(root)
    with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
        temp = Path(directory) / "inputs.tar"
        with tarfile.open(temp, "w") as archive:
            for name in files:
                archive.add(checked(root, name), arcname="j72t-inputs/" + name, recursive=False)
        temp.chmod(0o600)
        destination.hardlink_to(temp)
    print(f"Prepared {len(files)} host files in {destination}. This is not a bootable image.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", type=Path, metavar="EXPORT")
    parser.add_argument("--output", type=Path, metavar="NEW_TAR")
    args = parser.parse_args()
    if bool(args.prepare) != bool(args.output):
        parser.error("Use --prepare and --output together")
    if args.prepare:
        stage(args.prepare, args.output)
    else:
        probe()
        print("Installation unavailable. No verified DFU boot or storage transfer.", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        sys.exit(f"Stopped before transfer. {exc}")
