"""Verify the private ARM64 kernel, module ABI and paired build artifacts."""
from pathlib import Path
import gzip
import hashlib
import subprocess
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(root, create=False):
    release = (root / "include/config/kernel.release").read_text().strip()
    require(release == "7.3.0-rc1-j72t-android-dev16k", "Wrong build release")
    image = Path("arch/arm64/boot/Image")
    archive = image.with_suffix(".gz")
    raw = (root / image).read_bytes()
    require(raw[56:60] == b"ARM\x64" and (int.from_bytes(raw[24:32], "little") >> 1) & 3 == 2,
            "Expected a 16 KiB ARM64 Image")
    require(gzip.decompress((root / archive).read_bytes()) == raw, "Kernel compression mismatch")
    symbols = {row.split()[-1] for row in (root / "System.map").read_text().splitlines() if row}
    required = {"j72t_timer", "smp_spin_table_cpu_die", "smp_spin_table_cpu_kill",
                "j72t_ans_preflight", "j72t_ans_nvme_done", "j72t_ans_host_done",
                "j72t_ans_receive", "j72t_ans_isolate", "apple_ans_dart_stop"}
    require(required <= symbols, f"Missing kernel symbols {required - symbols}")
    versions = {}
    for row in (root / "Module.symvers").read_text().splitlines():
        crc, sym, *_ = row.split()
        versions[sym] = int(crc, 16)
    modules = [Path(line).with_suffix(".ko") for line in
               (root / "modules.order").read_text().splitlines()]
    require(set(modules) == {p.relative_to(root) for p in root.rglob("*.ko")}, "Module set mismatch")
    require({"nvme-core.ko", "nvme.ko", "powervr.ko"} <= {p.name for p in modules},
            "Missing storage or GPU module")
    total = 0
    for name in modules:
        path = root / name
        magic = subprocess.check_output(["modinfo", "-F", "vermagic", path], text=True)
        require(magic.split()[0] == release, f"{name} release mismatch")
        refs = subprocess.check_output(["modprobe", "--show-modversions", path], text=True)
        imports = {}
        for row in refs.splitlines():
            crc, sym = row.split()
            imports[sym] = int(crc, 16)
            require(versions.get(sym) == imports[sym], f"{name} has incompatible {sym}")
        require("module_layout" in imports, f"No versioned module layout in {name}")
        if name.name == "nvme.ko":
            require({"j72t_ans_nvme_done", "j72t_ans_sending", "j72t_ans_begin",
                     "j72t_ans_confirm", "apple_ans_dart_stop"} <= imports.keys(),
                    "Missing NVMe handoff imports")
        total += len(imports)
    files = [image, archive, Path(".config"), Path("Module.symvers"), *modules]
    lines = [f"{hashlib.sha256((root / p).read_bytes()).hexdigest()}  {p}\n" for p in files]
    manifest = root / "ans-kernel.sha256"
    if create:
        with manifest.open("x") as stream:
            stream.writelines(lines)
    else:
        require(manifest.read_text() == "".join(lines), "Kernel or module changed after build")
    print(f"PASS 16 KiB ARM64 kernel, {len(modules)} modules and {total} versioned imports")


if __name__ == "__main__":
    require(len(sys.argv) == 2 or (len(sys.argv) == 3 and sys.argv[2] == "--create"),
            "Expected FULL_BUILD [--create]")
    verify(Path(sys.argv[1]).resolve(strict=True), len(sys.argv) == 3)
