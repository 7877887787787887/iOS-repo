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
CONFIG = SOURCE.parent.parent / "content/res/Configuration.java"
USER = SOURCE.with_name("UserHandle.java")
USER_METHODS = b"""
    public int semGetIdentifier() { return getIdentifier(); }
    public static int semGetCallingUserId() { return getCallingUserId(); }
    public static int semGetMyUserId() { return myUserId(); }
    public static int semGetUserId(int uid) { return getUserId(uid); }
    public static UserHandle semOf(int userId) { return of(userId); }
"""
USER_MEMBERS = {
    ("Landroid/os/UserHandle;", "semGetIdentifier", "()I", "PUBLIC"),
    ("Landroid/os/UserHandle;", "semGetCallingUserId", "()I", "PUBLIC STATIC"),
    ("Landroid/os/UserHandle;", "semGetMyUserId", "()I", "PUBLIC STATIC"),
    ("Landroid/os/UserHandle;", "semGetUserId", "(I)I", "PUBLIC STATIC"),
    ("Landroid/os/UserHandle;", "semOf", "(I)Landroid/os/UserHandle;", "PUBLIC STATIC"),
}
DISPLAY_API = b"Landroid/content/res/Configuration;->semDisplayDeviceType:I,public-api,sdk,system-api,test-api\n"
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


def rebuild_debug(dest, display=False, users=False):
    check(SOURCE, "1e73fe5954f1d72bf59b5996d3ab926625eba967a2eef9f60e473a9299b41093")
    check(BASE, "44fb50b311a23e1d519cf429868950b39807654ea942d609185c72bf7e22a2ad")
    # Use the actual Android build flag. Leave the guest identity unchanged.
    original = SOURCE.read_bytes()
    marker = b"    private static final String TAG = \"Debug\";"
    if original.count(marker) != 1:
        raise ValueError("Missing Debug class insertion point")
    source = dest / "Debug.java"
    source.write_bytes(original.replace(marker, METHOD + marker))
    sources = [source]
    config_class = "android/content/res/Configuration.class"
    if display:
        check(CONFIG, "75bfabc9cba9b2f18404fddf03dbc0a7375e23594a17deec90a548925fe00401")
        marker = b"    public int orientation;"
        config = CONFIG.read_bytes()
        if config.count(marker) != 1:
            raise ValueError("Unexpected Configuration fields")
        # Unknown OEM display type on AOSP. Do not alter the parcel format.
        sources.append(dest / CONFIG.name)
        sources[-1].write_bytes(config.replace(marker, marker + b"\n    public final int semDisplayDeviceType = -1;"))
    user_class = "android/os/UserHandle.class"
    if users:
        check(USER, "d6ec4faef9b196b61a9387e8b98de50be3b58fbab681e99aa859ecb304b56adb")
        marker = b"public final class UserHandle implements Parcelable {"
        original = USER.read_bytes()
        if original.count(marker) != 1:
            raise ValueError("Unexpected UserHandle definition")
        sources.append(dest / USER.name)
        sources[-1].write_bytes(original.replace(marker, marker + USER_METHODS))
    core = INTER / "libcore/core-all/android_common/withres/core-all.jar"
    cp = ":".join(map(str, [FW / "combined/framework.jar", FW / "turbine-combined/framework.jar", core]))
    classes = dest / "classes"
    run(JDK / "javac", "-J-Xmx384m", "-proc:none", "-XDstringConcat=inline", "-source", "17", "-target", "17",
        "--system", INTER / "libcore/core-all-system-modules/android_common/system",
        "-classpath", cp, "-d", classes, *sources)
    target = "android/os/Debug.class"
    new = (classes / target).read_bytes()
    if b"semIsProductDev" not in new or b"IS_DEBUGGABLE" not in new:
        raise ValueError("Missing build flag query")
    with zipfile.ZipFile(BASE) as src, zipfile.ZipFile(dest / "classes.jar", "x") as result:
        if src.namelist().count(target) != 1:
            raise ValueError("Missing or duplicate Debug class")
        for entry in src.infolist():
            if users and entry.filename == user_class:
                result.writestr(entry, (classes / user_class).read_bytes())
            elif display and entry.filename == config_class:
                result.writestr(entry, (classes / config_class).read_bytes())
            else:
                result.writestr(entry, new if entry.filename == target else src.read(entry))
    def members(path, name="android.os.Debug"):
        listing = subprocess.check_output(
            [JDK / "javap", "-private", "-classpath", path, name], text=True)
        return set(listing.splitlines())

    original_members = members(BASE)
    probe_members = members(dest / "classes.jar")
    if (probe_members - original_members != {"  public static boolean semIsProductDev();"}
            or original_members - probe_members):
        raise ValueError("Unexpected change to Debug members")
    if display:
        name = "android.content.res.Configuration"
        if members(dest / "classes.jar", name) != members(BASE, name) | {"  public final int semDisplayDeviceType;"}:
            raise ValueError("Unexpected change to Configuration members")
    if users:
        name = "android.os.UserHandle"
        extra = {"  public int semGetIdentifier();", "  public static int semGetCallingUserId();",
                 "  public static int semGetMyUserId();", "  public static int semGetUserId(int);",
                 "  public static android.os.UserHandle semOf(int);"}
        if members(dest / "classes.jar", name) != members(BASE, name) | extra:
            raise ValueError("Unexpected change to UserHandle members")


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


def encode(dest, display=False, users=False):
    # Use the platform policy intact. The single new SDK method is project-owned.
    existing = (OUT / "soong/hiddenapi/hiddenapi-flags.csv").read_bytes()
    if not existing.endswith(b"\n") or ADDITION.split(b",")[0] in existing:
        raise ValueError("Unexpected Android API list")
    policy = dest / "api.csv"
    if display and DISPLAY_API.split(b",")[0] in existing:
        raise ValueError("Unexpected display field in baseline")
    additions = ADDITION + (DISPLAY_API if display else b"")
    if users:
        for owner, name, descriptor, _ in sorted(USER_MEMBERS):
            signature = f"{owner}->{name}{descriptor}".encode()
            if signature in existing:
                raise ValueError("Unexpected user alias in baseline")
            additions += signature + b",public-api,sdk,system-api,test-api\n"
    policy.write_bytes(existing + additions)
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
    verify_classes(dest, display, users)


def verify_members(jar, display, users=False):
    # References and strings alone can survive removal of a member. Inspect
    # the actual definitions that the Android class loader will resolve.
    wanted = {("Landroid/os/Debug;", "semIsProductDev", "()Z", "PUBLIC STATIC")}
    if display:
        wanted.add(("Landroid/content/res/Configuration;", "semDisplayDeviceType", "I", "PUBLIC FINAL"))
    if users:
        wanted.update(USER_MEMBERS)
    seen = []
    with subprocess.Popen(["prebuilts/sdk/tools/linux/bin/dexdump", jar],
                          stdout=subprocess.PIPE, errors="replace") as proc:
        previous = ""
        for line in proc.stdout:
            if "name " in line and any(f"'{entry[1]}'" in line for entry in wanted):
                record = previous + line + proc.stdout.readline() + proc.stdout.readline()
                match = re.search(r"\(in ([^)]*)\)\s+name\s+: '([^']+)'\s+type\s+: '([^']+)'"
                                  r"\s+access\s+: 0x[0-9a-fA-F]+ \(([^)]+)\)", record)
                if match and match.groups() in wanted:
                    seen.append(match.groups())
            previous = line
        if proc.wait() or sorted(wanted) != sorted(seen):
            raise ValueError(f"Unexpected DEX member declarations: {seen}")
    print(f"Verified {len(seen)} public DEX declarations", flush=True)


def verify_classes(dest, display=False, users=False):
    helper = Path(__file__).resolve().parents[2] / "build-tools/check-tablet-framework.py"
    classes = runpy.run_path(str(helper))["classes"]
    original = classes(FW / "hiddenapi/framework.jar")[1]
    if not original or original != classes(dest / "framework.jar")[1]:
        raise ValueError("Android framework class inventory changed")
    verify_members(dest / "framework.jar", display, users)
    print(f"Verified all {len(original)} framework classes", flush=True)


def compile_boot_images(dest, display=False):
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
        if display and group == "dex_bootjars":
            # Recreate the Soong system profile using this exact DEX set.
            # The separate mainline ART profile is unchanged.
            boot = INTER / "build/soong/dex_bootjars/android_common/boot"
            index = args.index(f"--profile-file={boot}/boot.prof")
            files = [a.replace("--dex-file=", "--apk=", 1) for a in args if a.startswith("--dex-file=")]
            locations = [a for a in args if a.startswith("--dex-location=")]
            if len(files) != len(locations) or f"--apk={dest}/framework.jar" not in files:
                raise ValueError("Unexpected boot profile inputs")
            profile = dest / "boot.prof"
            run(HOST / "bin/profman", "--output-profile-type=boot",
                f"--create-profile-from={boot}/boot-image-profile.txt", *files, *locations,
                f"--reference-profile-file={profile}")
            if not profile.stat().st_size:
                raise ValueError("Empty boot profile")
            args[index] = f"--profile-file={profile}"
        run(*args, "-j4")
        required = {p.name for p in saved.parent.glob("boot*") if p.suffix in (".art", ".oat", ".vdex")}
        actual = {p.name for p in target.glob("boot*") if p.suffix in (".art", ".oat", ".vdex")}
        if not required or required != actual:
            raise ValueError(f"Unexpected {group} outputs: {required ^ actual}")
        print(f"Verified {len(actual)} files for {group}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--display", action="store_true")
    parser.add_argument("--users", action="store_true", help="Include the display and user ID additions")
    args = parser.parse_args()
    args.display = args.display or args.users
    dest = args.output.absolute()
    dest.mkdir(mode=0o700)
    rebuild_debug(dest, args.display, args.users)
    compile_dex(dest)
    encode(dest, args.display, args.users)
    compile_boot_images(dest, args.display)
