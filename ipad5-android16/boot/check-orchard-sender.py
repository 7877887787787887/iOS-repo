"""Verify an Orchard-configured J72t outgoing build, separate from Android."""
from pathlib import Path
import gzip
import hashlib
import subprocess
import sys

RELEASE = "7.3.0-rc1-orchard-j72t-ans-16k"
CONFIG = "9d7e8d5a90c5e82bea799ebbd8582fb6c37d0c01ee4631686f0830d8889dac92"
ORDER = "85274ebfcc0c62b713b37f6bdaa45e027c83844cdefef9b14c58e20b0c5ead7a"


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def settings(path):
    return dict(line.split("=", 1) for line in path.read_text().splitlines()
                if line.startswith("CONFIG_"))


def verify(root, original=None):
    config = root / ".config"
    if original:
        require(digest(original) == CONFIG, "Unrecognized iPad configuration")
        before, after = settings(original), settings(config)
        changed = {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
        require(changed <= {"CONFIG_" + name for name in (
            "CC_VERSION_TEXT", "CLANG_VERSION", "AS_VERSION", "LLD_VERSION", "CC_CAN_LINK")},
            f"Unexpected configuration differences {changed}")
    require(digest(config) == "abd194965323a8cd655232ea24880ba648262c71fcb8e022a81320ae05b91f7b",
            "Unreviewed sender configuration")
    require((root / "include/config/kernel.release").read_text().strip() == RELEASE, "Wrong release")
    image = Path("arch/arm64/boot/Image")
    raw = (root / image).read_bytes()
    require(raw[56:60] == b"ARM\x64" and (int.from_bytes(raw[24:32], "little") >> 1) & 3 == 2,
            "Wrong ARM64 page size or image")
    require(gzip.decompress((root / image.with_suffix(".gz")).read_bytes()) == raw, "Bad compression")
    symbols = {line.split()[-1] for line in (root / "System.map").read_text().splitlines() if line}
    required = {"j72t_ans_preflight", "j72t_ans_status_show", "j72t_ans_sending", "j72t_ans_host_done",
                "j72t_ans_nvme_done", "apple_ans_dart_stop", "j72t_ans_begin", "j72t_ans_confirm"}
    require(required <= symbols, f"Missing sender symbols {required - symbols}")
    require("j72t_request" not in symbols, "Unexpected Android timed reboot hook")
    modules = [Path(name).with_suffix(".ko") for name in (root / "modules.order").read_text().splitlines()]
    require(len(modules) == len(set(modules)) == 209, "Unexpected module count")
    installed = "".join(sorted(f"kernel/{name}\n" for name in modules))
    require(hashlib.sha256(installed.encode()).hexdigest() == ORDER,
            "Module paths differ from installed Orchard inventory")
    if original:
        require(digest(original.with_name("modules.order")) == ORDER,
                "Wrong installed Orchard module inventory")
    require(set(modules) == {f.relative_to(root) for f in root.rglob("*.ko")}, "Unexpected module files")
    for name in modules:
        magic = subprocess.check_output(["modinfo", "-F", "vermagic", root / name], text=True)
        require(magic.split()[0] == RELEASE, f"Mismatched release {name}")
    nvme = root / "drivers/nvme/host/nvme.ko"
    refs = subprocess.check_output(["nm", "-u", nvme], text=True)
    require({"j72t_ans_nvme_done", "j72t_ans_sending", "j72t_ans_begin", "j72t_ans_confirm",
             "apple_ans_dart_stop"} <= set(refs.split()), "Missing NVMe handoff references")
    files = [image, image.with_suffix(".gz"), Path(".config"), Path("Module.symvers"),
             Path("modules.order"), Path("System.map"), *modules]
    data = "".join(f"{digest(root / name)}  {name}\n" for name in files)
    manifest = root / "orchard-sender.sha256"
    if original:
        with manifest.open("x") as stream:
            stream.write(data)
    else:
        require(manifest.read_text() == data, "Changed sender bundle")
    print("PASS Orchard sender, 16 KiB pages, 209 matching module paths and separate kernel release")


if __name__ == "__main__":
    require(len(sys.argv) in (2, 3), "Expected [ORIGINAL_CONFIG] BUILD")
    verify(Path(sys.argv[-1]), Path(sys.argv[1]) if len(sys.argv) == 3 else None)
