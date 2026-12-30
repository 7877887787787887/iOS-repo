"""Check the signed Samsung launcher against the APKs and JARs in the pinned H4 system."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
audit = runpy.run_path(str(HERE.parent / "audit-h4-package.py"))
scanner = runpy.run_path(str(HERE / "scan-launcher.py"))
check = audit["require"]
APK = "1bb1ad1cdfeeadd6d267b4e61b16e56adc1524b83caca74f71566a06f79c6c73"
CERT = "34df0e7a9f1cf1892e45c056b4973cd81ccf148a4050d11aea4ac5a65f900a42"
MANAGER = "Landroid/hardware/devicestate/DeviceStateManager;"
CONSTRUCTOR = "<init>()V"


def class_flags(data, count, index, members, *, allow_absent=False):
    """Read the API 36 ART HiddenapiClassData stream in class_data_item order."""
    def word(offset):
        check(0 <= offset <= len(data) - 4, "Truncated DEX")
        return struct.unpack_from("<I", data, offset)[0]

    check(0 <= index < count == word(96) and members > 0, "Bad DEX class index")
    table = word(52)
    entries = word(table)
    check(table >= 112 and entries <= (len(data) - table - 4) // 12, "Invalid DEX map")
    items = [i for i in range(table + 4, table + 4 + 12 * entries, 12)
             if word(i) & 0xffff == 0xf000]
    check(len(items) == 1 and word(items[0] + 4) == 1, "Missing or ambiguous API policy")
    start = word(items[0] + 8)
    size = word(start)
    header = 4 + 4 * count
    check(header <= size <= len(data) - start, "Invalid API policy size")
    offsets = struct.unpack_from(f"<{count}I", data, start + 4)
    offset = offsets[index]
    if allow_absent and offset == 0:
        return None
    check(header <= offset < size and offsets.count(offset) == 1, "No distinct flags for class")
    limit = min((x for x in offsets if x > offset), default=size)
    check(limit <= size, "Bad flags boundary")
    result = []
    # All defined Android 16 API list values and domain bits fit in six bits.
    for _ in range(members):
        check(offset < limit, "Truncated member flags")
        flags = data[start + offset]
        check(flags < 64 and (flags & 15) <= 7, "Unknown member policy")
        result.append(flags & 15)
        offset += 1
    return result


def blocked_members(data, definitions, refs):
    """Exact declaring-class matches only. Do not infer inherited policy or reachability."""
    result = set()
    for index, (owner, (_, members)) in enumerate(definitions.items()):
        matches = [(i, owner + "->" + member) for i, member in enumerate(members)
                   if owner + "->" + member in refs]
        if not matches:
            continue
        flags = class_flags(data, len(definitions), index, len(members), allow_absent=True)
        if flags is not None:
            result.update(ref for i, ref in matches if flags[i] == 2)
    return result


def inspect_startup(jars, apk, cache, expanded=False):
    # A declaration can exist and still be unavailable to an ordinary app.
    _, (_, refs, _), _ = scanner["load"](apk, cache, True)
    check(MANAGER + "->" + CONSTRUCTOR in refs, "Unexpected launcher API references")
    framework, = [p for p in jars if p.name == "framework.jar"]
    policies = []
    blocked = set()
    refs = set(refs)
    with zipfile.ZipFile(framework) as jar:
        for name in jar.namelist():
            if not name.endswith(".dex"):
                continue
            data = jar.read(name)
            if not expanded and MANAGER.encode() + b"\0" not in data:
                continue
            definitions, _ = scanner["dex"](data, False)
            if expanded:
                blocked.update(blocked_members(data, definitions, refs))
            if MANAGER not in definitions:
                continue
            _, members = definitions[MANAGER]
            check(members.count(CONSTRUCTOR) == 1, "Missing or duplicate constructor")
            flags = class_flags(data, len(definitions), list(definitions).index(MANAGER), len(members))
            policies.append(flags[members.index(CONSTRUCTOR)])
    check(policies == [2], "DeviceStateManager policy changed, recheck the launch failure")
    print("INCOMPATIBLE signed Home references DeviceStateManager() marked blocked in this framework")
    return blocked


def classpath(root):
    # Resolve the boot JARs used when compiling this particular system's Settings.
    odex = root / "system/system/system_ext/priv-app/Settings/oat/arm64/Settings.odex"
    with odex.open("rb") as f:
        header = f.read(32768)
    bcp = header.split(b"bootclasspath\0")[1].split(b"\0")[0].decode().split(":")
    check(len(bcp) == len(set(bcp)) == 45, "Unexpected J72t boot class path")
    bcp += ["/system/system_ext/framework/androidx.window." + name + ".jar"
            for name in ("extensions", "sidecar")]
    for name in bcp:
        check(name.startswith(("/apex/", "/system/")) and name.endswith(".jar"), "Bad class path")
        base = root if name.startswith("/apex/") else root / "system"
        path = base / name[1:]
        check(path.resolve(strict=True) == path and path.is_file(), "Unexpected library path")
        yield path


def verify_adapter(system, aosp):
    """Exercise the optional library on a private unmounted copy, then discard it."""
    stage = runpy.run_path(str(HERE / "stage.py"))["stage"]
    previous = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="nvme-vm-", dir="/dev/shm") as temp:
        image = Path(temp) / "fs/j72t-android/system.img"
        image.parent.mkdir(parents=True)
        shutil.copyfile(system, image)
        try:
            os.chdir(temp)
            stage(aosp, image, performance=True, edge=True, roles=True, window=True, blur=True,
                  prebuilt_tools=True, tips=True)
            subprocess.run(["e2fsck", "-fn", image], check=True, capture_output=True)
        finally:
            os.chdir(previous)
    with system.open("rb") as f:
        audit["c"]["verify_image"](f, audit["d"]["LAUNCH"]["system.img"], "system.img")
    print("PASS disposable adapter image filesystem and original image digest")


def direct_calls(lines, blocked=None):
    # A symbol in a type table alone does not show that any method invokes it.
    parse = runpy.run_path(str(HERE / "trace-references.py"))["instructions"]
    owners = {s.partition("->")[0] for s in blocked or ()}
    sites = parse(lines, owners | {MANAGER})
    if blocked is not None:
        used = [s for s in blocked if sites.get(s)]
        print("Blocked exact framework.jar references", len(blocked),
              "with matching instructions", len(used))
        print("These are static dependencies. The launch may use only a subset.")
    calls = sites.get(MANAGER + "->" + CONSTRUCTOR, {})
    result = {}
    for key, count in calls.items():
        caller, opcode = key.rsplit(" ", 1)
        if opcode in ("invoke-direct", "invoke-direct/range"):
            result[caller] = result.get(caller, 0) + count
    return result


def check_callers(tools, apk, blocked):
    check(MANAGER + "->" + CONSTRUCTOR in blocked, "Missing known startup dependency")
    tool = tools / "sdk/tools/linux/bin/dexdump"
    with subprocess.Popen([tool, "-d", apk], stdout=subprocess.PIPE) as proc:
        calls = direct_calls(proc.stdout, blocked)
        check(proc.wait() == 0, "Could not verify the launcher instructions")
    failed = "com.honeyspace.common.wrapper.DeviceStateManagerWrapper.<init>:()V"
    check(calls.get(failed) == 1, "Recheck device-state crash against the current APK")
    print("Confirmed direct constructor call in DeviceStateManagerWrapper and",
          sum(calls.values()) - 1, "additional call(s) in the signed APK")


def compare(system, apk, aosp, verify_copy=False, check_swap=False):
    tools = aosp / "prebuilts"
    check(apk.is_file() and not apk.is_symlink() and scanner["digest"](apk) == APK,
          "Expected signed One UI Home 17.0.11.95")
    result = audit["cmd"](tools / "jdk/jdk21/linux-x86/bin/java", "-jar",
                          tools / "sdk/tools/linux/lib/apksigner.jar", "verify", "--print-certs",
                          "--min-sdk-version", "36", "--max-sdk-version", "36", apk)
    check("Signer #1 certificate SHA-256 digest: " + CERT in result.splitlines(), "Wrong signer")
    print("PASS signed Samsung launcher and API 36 verification")
    check(system.is_file() and not system.is_symlink(), "Expected system.img")
    with system.open("rb") as f:
        audit["c"]["verify_image"](f, audit["d"]["LAUNCH"]["system.img"], "system.img")
    check(shutil.disk_usage("/dev/shm").free > 2 << 30, "Insufficient temporary space")
    avb = runpy.run_path(str(aosp / "external/avb/avbtool.py"))
    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="j72t-home-") as directory:
        root = Path(directory)
        for child in ("apex", "originals", "adapter", "tips"):
            (root / child).mkdir()
        audit["extract"](system, root / "system")
        for pkg in sorted((root / "system/system/apex").glob("*")):
            if pkg.suffix in (".apex", ".capex"):
                audit["unpack_apex"](pkg, root / "apex", avb, root / "originals")
        jars = list(classpath(root))
        check(len(jars) == 47, "Incomplete boot or window extension path")
        compile_library = runpy.run_path(str(HERE / "stage.py"))["compile_library"]
        for mode in ("adapter", "tips"):
            compile_library(aosp, root / mode, True, True, True, True, True,
                            prebuilt_tools=True, tips=mode == "tips")
        reports = []
        for name, libs in [("Packaged platform", jars),
                           ("With local adapters (analysis only)", jars + [root / "adapter/compat.jar"]),
                           ("With popup adapter (analysis only)", jars + [root / "tips/compat.jar"])]:
            report = scanner["scan"](apk, libs, root / "cache")
            print(name, "unresolved DEX references", report["counts"])
            reports.append(report)
        tip = "Lcom/samsung/android/widget/SemTipPopup;"
        def unresolved(row):
            return {s for group in row["missing"].values() for s in group if s.startswith(tip)}
        check(len(unresolved(reports[1])) == 9 and not unresolved(reports[2]), "Incomplete popup API")
        print("PASS popup class and eight referenced members resolved in offline DEX scan")
        blocked = inspect_startup(jars, apk, root / "cache", expanded=check_swap)
        if check_swap:
            check_callers(tools, apk, blocked)
        else:
            print("Audit completed. Only the previous failing constructor was checked for API policy.")
    if verify_copy:
        verify_adapter(system.absolute(), aosp)
    # This check is specific to the pinned pair. It cannot approve a new
    # version, which would also need a successful isolated launch and input test.
    if check_swap:
        print("NO SWAP. One UI Home requires a blocked constructor. Keep Launcher3 available.")
        return 2
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("system", "apk", "aosp"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--verify-adapter", action="store_true",
                        help="Check library staging and e2fsck on a new, disposable RAM copy")
    parser.add_argument("--check-swap", action="store_true",
                        help="Also check direct calls and exit 2 for the incompatible Home candidate")
    args = parser.parse_args()
    raise SystemExit(compare(args.system, args.apk, args.aosp.resolve(strict=True),
                             args.verify_adapter, args.check_swap))
