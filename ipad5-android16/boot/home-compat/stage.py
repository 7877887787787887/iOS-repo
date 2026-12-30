#!/usr/bin/env python3
"""Build an optional library on an isolated VM clone. Never edit an APK."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

SOURCE = Path(__file__).resolve().parent / "src"
LIB = "org.j72t.home.compat"
CONFIG = "/system/system_ext/etc/permissions/androidx.window.extensions.xml"
JAR = "/system/system_ext/framework/" + LIB + ".jar"
LABEL = b"u:object_r:system_file:s0\0"
FRAMEWORK_SET = "13bb7476d85102b44399cfe4490785cd58ba9fc9045bc6cbf3e46e44f7e63db2"
DISPLAY_SET = "0a5a257b04423c73f30bdea241e9b70075a26a926ec9e199768322eb9cc69036"


USER_SET = "355fb522189be1f56e822d6b9daf396c1ca29972398d5443215a38557e4858bc"


def read(image, cmd):
    return subprocess.check_output(["debugfs", "-R", cmd, image], stderr=subprocess.DEVNULL)


def compile_library(root, tmp, performance=False, edge=False, roles=False, window=False, blur=False,
                    *, prebuilt_tools=False, tips=False):
    java = root / "prebuilts/jdk/jdk21/linux-x86/bin"
    sdk = root / "prebuilts/sdk/36/public/android.jar"
    classes = tmp / "classes"
    classes.mkdir()
    sources = sorted(SOURCE.rglob("*.java"))
    if performance:
        sources.extend(sorted(SOURCE.with_name("performance").rglob("*.java")))
    if edge:
        sources.extend(sorted(SOURCE.with_name("edge").rglob("*.java")))
    if roles:
        sources.extend(sorted(SOURCE.with_name("roles").rglob("*.java")))
    if window:
        sources.extend(sorted(SOURCE.with_name("window").rglob("*.java")))
    if blur:
        sources.extend(sorted(SOURCE.with_name("blur").rglob("*.java")))
    if tips:
        sources.extend(sorted(SOURCE.with_name("tips").rglob("*.java")))
    subprocess.run([java / "javac", "--release", "17", "-proc:none", "-cp", sdk,
                    "-d", classes, *sources], check=True)
    tools = root / "prebuilts/sdk/tools/linux"
    d8 = root / "prebuilts/r8/r8.jar" if prebuilt_tools else root / "out-j72t/host/linux-x86/framework/d8.jar"
    align = tools / "bin/zipalign" if prebuilt_tools else root / "out-j72t/host/linux-x86/bin/zipalign"
    subprocess.run([java / "java", "-Xmx512m", "-cp", d8,
                    "com.android.tools.r8.D8", "--min-api", "36", "--lib", sdk,
                    "--output", tmp / "raw.jar", *sorted(classes.rglob("*.class"))], check=True)
    subprocess.run([align, "4",
                    tmp / "raw.jar", tmp / "compat.jar"], check=True)


def framework_changes(bundle, tmp, image, display=False, users=False):
    files = [Path("framework.jar")]
    files += [path.relative_to(bundle) for path in bundle.glob("dex_*jars/android/system/framework/arm64/boot*")
              if path.suffix in (".vdex", ".oat", ".art")]
    manifest = hashlib.sha256()
    replacements = []
    for index, entry in enumerate(sorted(files)):
        source = bundle / entry
        if not source.is_file() or source.is_symlink():
            raise ValueError(f"Missing runtime input {entry}")
        data = source.read_bytes()
        manifest.update(f"{hashlib.sha256(data).hexdigest()}  {entry}\n".encode())
        local = f"platform-{index}"
        (tmp / local).write_bytes(data)
        directory = "/system/framework/"
        if entry.suffix in (".art", ".oat"):
            directory += "arm64/"
        replacements.append((directory + entry.name, local))
    if len(files) != 46 or manifest.hexdigest() != (USER_SET if users else DISPLAY_SET if display else FRAMEWORK_SET):
        raise ValueError("Expected the complete J72t ARM64 framework and boot image set")
    for name, _ in replacements:
        meta = read(image, "stat " + name)
        if (b"Type: regular" not in meta or b"Mode:  0644" not in meta or b"Links: 1 " not in meta
                or read(image, f"ea_get -f /dev/stdout {name} security.selinux") != LABEL):
            raise ValueError(f"Unexpected runtime input metadata for {name}")
    return replacements


def stage(root, image, bundle=None, performance=False, edge=False, display=False, roles=False, users=False,
          window=False, blur=False, *, prebuilt_tools=False, tips=False):
    if (not image.is_file() or image.is_symlink() or image.stat().st_nlink != 1
            or image.resolve().parent != Path.cwd() / "fs/j72t-android"
            or Path.cwd().parent != Path("/dev/shm") or not Path.cwd().name.startswith("nvme-vm-")):
        raise ValueError("Expected a private RAM-backed VM image")
    config = ET.fromstring(read(image, "cat " + CONFIG))
    entries = config.findall("library")
    if (len(entries) != 1 or entries[0].attrib != {
            "name": "androidx.window.extensions",
            "file": "/system_ext/framework/androidx.window.extensions.jar"}
            or read(image, "stat " + JAR)
            or read(image, "ea_get -f /dev/stdout " + CONFIG + " security.selinux") != LABEL):
        raise ValueError("Unexpected VM library profile")
    # Android resolves the existing optional extension and its dependencies.
    # Avoid changing the platform boot class path or exposing a global library.
    entries[0].set("dependency", LIB)
    ET.SubElement(config, "library", name=LIB, file=JAR.removeprefix("/system"))
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as scratch:
        tmp = Path(scratch)
        compile_library(root, tmp, performance, edge, roles, window, blur,
                        prebuilt_tools=prebuilt_tools, tips=tips)
        (tmp / "label").write_bytes(LABEL)
        (tmp / "config.xml").write_bytes(ET.tostring(config))
        changes = [(JAR, "compat.jar"), (CONFIG, "config.xml")]
        commands = [f"rm {CONFIG}"]
        if bundle:
            platform = framework_changes(bundle, tmp, image, display, users)
            commands.extend(f"rm {target}" for target, _ in platform)
            changes.extend(platform)
        for target, local in changes:
            commands.extend([f"write {local} {target}", f"sif {target} mode 0100644",
                             f"sif {target} uid 0", f"sif {target} gid 0",
                             f"ea_set -f label {target} security.selinux"])
        subprocess.run(["debugfs", "-w", "-f", "-", image], cwd=tmp, check=True,
                       text=True, input="\n".join(commands) + "\n", stdout=subprocess.DEVNULL)
        for target, local in changes:
            if (read(image, "cat " + target) != (tmp / local).read_bytes()
                    or read(image, f"ea_get -f /dev/stdout {target} security.selinux") != LABEL):
                raise ValueError(f"Verification failed for {target}")
    print("PASS VM library and conditional dependency readback")
    if bundle:
        print("PASS framework and 45 matching ARM64 runtime artifacts read back")


if __name__ == "__main__":
    os.umask(0o077)
    options = ["--performance", "--edge", "--display", "--roles", "--users", "--window", "--blur"]
    if sys.argv[4:] != options[:len(sys.argv[4:])]:
        raise SystemExit("Unexpected probe options")
    stage(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).absolute(),
          Path(sys.argv[3]).resolve() if len(sys.argv) >= 4 else None,
          *(option in sys.argv[4:] for option in options))
