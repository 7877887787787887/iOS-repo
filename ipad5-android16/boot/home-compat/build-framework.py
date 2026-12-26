#!/usr/bin/env python3
"""Build the offline Home probe's Android 16 framework from AOSP intermediates."""
from pathlib import Path
import argparse
import hashlib
import subprocess
import runpy
import zipfile
import re

OUT = Path("out-j72t")
INTER = OUT / "soong/.intermediates"
FW = INTER / "frameworks/base/framework-minus-apex/android_common"
HOST = OUT / "host/linux-x86"
JDK = Path("prebuilts/jdk/jdk21/linux-x86/bin")
SOURCE = Path("frameworks/base/core/java/android/os/Debug.java")
BASE = FW / "jarjar/framework.jar"
METHOD = b"""    public static boolean semIsProductDev() {
        return Build.IS_DEBUGGABLE;
    }

"""
ADDITION = b"Landroid/os/Debug;->semIsProductDev()Z,public-api,sdk,system-api,test-api\n"
ART = OUT / "soong/dexpreopt_arm64"
INVOCATIONS = {
    "dex_bootjars": "c3f3cf248bbd8c368fbb66cd2cf26e6b9a6d533379dfdd2b1081c9e5fa81c49b",
    "dex_mainlinejars": "7551b05ca320a01f6a07dd4cf337566ba261986d23989986ffe2f5e7bf75129c",
}


def run(*args):
    subprocess.run(args, check=True)


def check(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected source revision for {path}")


def rebuild_debug(dest):
    check(SOURCE, "1e73fe5954f1d72bf59b5996d3ab926625eba967a2eef9f60e473a9299b41093")
    check(BASE, "44fb50b311a23e1d519cf429868950b39807654ea942d609185c72bf7e22a2ad")
    # Use the actual Android build flag. Leave the guest identity unchanged.
    original = SOURCE.read_bytes()
    marker = b"    private static final String TAG = \"Debug\";"
    if original.count(marker) != 1:
        raise ValueError("Missing Debug class insertion point")
    source = dest / "Debug.java"
    source.write_bytes(original.replace(marker, METHOD + marker))
    core = INTER / "libcore/core-all/android_common/withres/core-all.jar"
    cp = ":".join(map(str, [FW / "combined/framework.jar", FW / "turbine-combined/framework.jar", core]))
    classes = dest / "classes"
    run(JDK / "javac", "-J-Xmx384m", "-proc:none", "-XDstringConcat=inline", "-source", "17", "-target", "17",
        "--system", INTER / "libcore/core-all-system-modules/android_common/system",
        "-classpath", cp, "-d", classes, source)
    target = "android/os/Debug.class"
    new = (classes / target).read_bytes()
    if b"semIsProductDev" not in new or b"IS_DEBUGGABLE" not in new:
        raise ValueError("Missing build flag query")
    with zipfile.ZipFile(BASE) as src, zipfile.ZipFile(dest / "classes.jar", "x") as result:
        if src.namelist().count(target) != 1:
            raise ValueError("Missing or duplicate Debug class")
        for entry in src.infolist():
            result.writestr(entry, new if entry.filename == target else src.read(entry))
    def members(path):
        listing = subprocess.check_output(
            [JDK / "javap", "-private", "-classpath", path, "android.os.Debug"], text=True)
        return set(listing.splitlines())

    original_members = members(BASE)
    probe_members = members(dest / "classes.jar")
    if (probe_members - original_members != {"  public static boolean semIsProductDev();"}
            or original_members - probe_members):
        raise ValueError("Unexpected change to Debug members")


def d8_flags():
    # Consume only the platform build's file paths, never execute Ninja text.
    with (OUT / "soong/build.j72t_ui.4.ninja").open("rb") as src:
        key = str(FW / "dex/framework.jar").encode() + b":"
        for line in src:
            if line.strip().startswith(key):
                break
        else:
            raise ValueError("No framework D8 rule")
        for line in src:
            if not line.strip():
                break
            if line.startswith(b"    d8Flags = "):
                flags = line.decode().split(" = ", 1)[1].split()
                if flags[:3] != ["--min-api", "36", "--android-platform-build"]:
                    raise ValueError("Wrong API build")
                for option, value in zip(flags[3::2], flags[4::2], strict=True):
                    if (option != "--lib" or not Path(value).is_file()
                            or not Path(value).resolve().is_relative_to(INTER.resolve())):
                        raise ValueError(f"Unexpected D8 library {value}")
                return flags
    raise ValueError("No matching D8 flags")


def compile_dex(dest):
    raw = dest / "raw"
    raw.mkdir()
    run(JDK / "java", "-Xmx4096m", "-XX:ActiveProcessorCount=5", "-XX:TieredStopAtLevel=1",
        "-Dcom.android.tools.r8.emitRecordAnnotationsInDex",
        "-Dcom.android.tools.r8.emitPermittedSubclassesAnnotationsInDex", "-cp",
        HOST / "framework/d8.jar", "com.android.tools.r8wrappers.D8Wrapper", *d8_flags(),
        "--output", raw, "--no-dex-input-jar", dest / "classes.jar")


def encode(dest):
    # Use the platform policy intact. The single new SDK method is project-owned.
    existing = (OUT / "soong/hiddenapi/hiddenapi-flags.csv").read_bytes()
    if not existing.endswith(b"\n") or ADDITION.split(b",")[0] in existing:
        raise ValueError("Unexpected Android API list")
    policy = dest / "api.csv"
    policy.write_bytes(existing + ADDITION)
    encoded = dest / "encoded"
    encoded.mkdir()
    args = []
    for source in sorted((dest / "raw").glob("classes*.dex")):
        args.extend([f"--input-dex={source}", f"--output-dex={encoded / source.name}"])
    if not args:
        raise ValueError("No framework DEX")
    run(HOST / "bin/hiddenapi", "encode", f"--api-flags={policy}", *args)
    with zipfile.ZipFile(FW / "hiddenapi/framework.jar") as base, zipfile.ZipFile(
            dest / "unaligned.jar", "x") as output:
        for item in base.infolist():
            if not re.fullmatch(r"classes\d*\.dex", item.filename):
                output.writestr(item, base.read(item))
        for dex in sorted(encoded.glob("classes*.dex")):
            output.writestr(zipfile.ZipInfo(dex.name, (2008, 1, 1, 0, 0, 0)), dex.read_bytes())
    run(HOST / "bin/zipalign", "4", dest / "unaligned.jar", dest / "framework.jar")
    verify_classes(dest)


def verify_classes(dest):
    helper = Path(__file__).resolve().parents[2] / "build-tools/check-tablet-framework.py"
    classes = runpy.run_path(str(helper))["classes"]
    original = classes(FW / "hiddenapi/framework.jar")[1]
    if not original or original != classes(dest / "framework.jar")[1]:
        raise ValueError("Android framework class inventory changed")
    with zipfile.ZipFile(dest / "framework.jar") as jar:
        if not any(b"semIsProductDev" in jar.read(name) for name in jar.namelist()
                   if name.endswith(".dex")):
            raise ValueError("Missing Debug method in final DEX")
    print(f"Verified all {len(original)} framework classes", flush=True)


def compile_boot_images(dest):
    # Reuse only the original J72t ARM64 build recipes. Route every output
    # to a new private directory, leaving the build tree intact.
    check(ART / "dex_bootjars_input/framework.jar",
          "c4d994df0e1d12434cf756a8fd0695e24a1a27d066b5878ace055d6931816d9e")
    for group, digest in INVOCATIONS.items():
        relative = Path(group) / "android/system/framework/arm64"
        saved = ART / relative / "boot.invocation"
        check(saved, digest)
        target = dest / relative
        target.mkdir(parents=True)
        (dest / (group + "_unstripped/android/system/framework/arm64")).mkdir(parents=True)
        args = []
        for item in saved.read_text().splitlines():
            if item.startswith(("--write-invocation-to=", "--oat-symbols=", "--oat-file=",
                                "--image=", "--boot-image=", "--oat-location=")):
                item = item.replace(str(ART) + "/", str(dest) + "/")
                if not item.split("=", 1)[1].startswith(str(dest) + "/"):
                    raise ValueError("Unexpected ART path")
            item = item.replace(str(ART / "dex_bootjars_input/framework.jar"), str(dest / "framework.jar"))
            args.append(item)
        run(*args, "-j4")
        required = {p.name for p in saved.parent.glob("boot*") if p.suffix in (".art", ".oat", ".vdex")}
        actual = {p.name for p in target.glob("boot*") if p.suffix in (".art", ".oat", ".vdex")}
        if not required or required != actual:
            raise ValueError(f"Unexpected {group} outputs: {required ^ actual}")
        print(f"Verified {len(actual)} files for {group}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    dest = parser.parse_args().output.absolute()
    dest.mkdir(mode=0o700)
    rebuild_debug(dest)
    compile_dex(dest)
    encode(dest)
    compile_boot_images(dest)
