"""Supply the AOSP test guest's patch metadata to its software KeyMint HAL."""
from datetime import date
import json
from pathlib import Path
import sys


def value(text, key):
    entries = [line.split("=", 1)[1] for line in text.splitlines() if line.startswith(key + "=")]
    if len(entries) != 1:
        raise ValueError(f"Expected one {key}")
    return entries[0]


def configure(config, system, vendor):
    # Same convention as AOSP device/google/cuttlefish/shared/minidroid.
    # This is a disposable software fixture. Never apply it to a board image.
    build = config["BuildId"]
    if not build or config["Platform_sdk_version"] != 36:
        raise ValueError("Expected an Android 16 build")
    for text, partition in ((system, "system"), (vendor, "vendor")):
        for field, expected in (("id", build), ("version.sdk", "36"),
                                ("type", "userdebug"), ("tags", "test-keys")):
            if value(text, f"ro.{partition}.build.{field}") != expected:
                raise ValueError(f"Unexpected {partition} build {field}")
    if value(vendor, "ro.hardware.vulkan") != "pastel":
        raise ValueError("Expected the software VM profile")
    patch = config["Platform_security_patch"]
    if date.fromisoformat(patch).isoformat() != patch or value(system, "ro.build.version.security_patch") != patch:
        raise ValueError("Inconsistent platform security patch level")
    key = "ro.vendor.build.security_patch"
    boot = "ro.vendor.boot_security_patch"
    if value(vendor, key) or any(line.startswith(boot + "=") for line in vendor.splitlines()):
        raise ValueError("Refusing to replace existing patch metadata")
    return "".join(f"{key}={patch}\n" if line.rstrip("\n") == key + "=" else line
                   for line in vendor.splitlines(keepends=True)) + f"\n{boot}={patch}\n"


if __name__ == "__main__":
    config, system, staged = map(Path, sys.argv[1:])
    staged.write_text(configure(json.loads(config.read_text()), system.read_text(), staged.read_text()))
