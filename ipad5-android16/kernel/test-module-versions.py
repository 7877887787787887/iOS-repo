#!/usr/bin/env python3
"""Build tiny ARM64 objects to test the module version check without an iPad."""
import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

check = runpy.run_path(str(Path(__file__).with_name("check-module-versions.py")))["check"]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--zig", type=Path)
args = parser.parse_args()
compiler = [str(args.zig), "cc"] if args.zig else ["clang"]


def reject(reason):
    try:
        check(build, early, vendor)
    except ValueError as exc:
        if reason in str(exc):
            return
        raise
    raise AssertionError("Accepted " + reason)


with tempfile.TemporaryDirectory() as tmp:
    build = Path(tmp)
    early, vendor = build / "early", build / "vendor"
    early.mkdir()
    vendor.mkdir()
    (build / ".config").write_text("CONFIG_ARM64_16K_PAGES=y\nCONFIG_MODVERSIONS=y\n"
                                   "CONFIG_BASIC_MODVERSIONS=y\n")
    symvers = build / "Module.symvers"
    valid = "0x12345678\tfixture_one\tvmlinux\tEXPORT_SYMBOL\t\n0xabcdef09\tfixture_two\tvmlinux\tEXPORT_SYMBOL\t\n"
    symvers.write_text(valid)
    source = build / "fixture.c"
    source.write_text('''
        struct record { unsigned long crc; char name[56]; };
        __attribute__((used, section("__versions"))) static const struct record versions[] = {
            {0x12345678, "fixture_one"}, {0xabcdef09, "fixture_two"}
        };
    ''')
    module = early / "nvme.ko"
    subprocess.run(compiler + ["-target", "aarch64-linux-gnu", "-c", str(source), "-o", str(module)],
                   check=True)
    shutil.copyfile(module, early / "nvme-core.ko")
    driver = vendor / "test.ko"
    shutil.copyfile(module, driver)
    assert check(build, early, vendor) == {"nvme.ko": 2, "nvme-core.ko": 2, "test.ko": 2}
    symvers.write_text(valid.replace("12345678", "12345679"))
    reject("mismatched export fixture_one")
    symvers.write_text(valid.splitlines()[0])
    reject("mismatched export fixture_two")
    symvers.write_text(valid)
    driver.write_bytes(module.read_bytes().replace(b"__versions", b"__disabled"))
    reject("test.ko: Missing")
    driver.write_bytes(module.read_bytes()[:64])
    reject("Invalid ELF section table")
    driver.write_bytes(b"not ELF")
    reject("Expected ARM64 ELF")
    module.unlink()
    reject("Expected exactly")
    print("PASS matching ARM64 tables and six rejected module fixture errors")
