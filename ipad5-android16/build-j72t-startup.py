"""Build a separate J72t ARM64 system image from trusted Android 16 intermediates.

Use the AOSP root as the working directory. All ext4 writes go to a new copy.
This does not create a verified boot image or authorize an installation.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

APPS = {
    "SystemUI": "frameworks/base/packages/SystemUI",
    "Launcher3QuickStep": "packages/apps/Launcher3",
    "TeleService": "packages/services/Telephony",
    "Settings": "packages/apps/Settings",
}
SYSTEM = "b00be207923112ef891210ee88986092c7e94b3241b5084bdebfc3b30b925aac"
FRAMEWORK = "ef9e354fc4c83dc5bda1b28395da617c601cfcd0887e817916976aa253045591"
PATCHED = "e3e43b12d17a3e067a887b932feefdbb59e09b1afaf469d9518bbb4230fa7273"


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def dex_hashes(path):
    with zipfile.ZipFile(path) as app:
        files = [i for i in app.infolist() if i.filename.endswith(".dex")]
        result = {i.filename: hashlib.sha256(app.read(i)).digest() for i in files}
        if "classes.dex" not in result or len(files) != len(result):
            raise ValueError(f"Missing or duplicate DEX in {path}")
        return result


def read(image, cmd):
    return subprocess.check_output(["debugfs", "-R", cmd, image], stderr=subprocess.DEVNULL)


def replace(image, name, src, label, work):
    attr = f"ea_get -f /dev/stdout {name} security.selinux"
    wanted = f"u:object_r:{label}:s0\0".encode()
    if read(image, attr) != wanted:
        raise ValueError(f"Unexpected SELinux label for {name}")
    local = work / "payload"
    shutil.copyfile(src, local)
    (work / "label").write_bytes(wanted)
    commands = [f"rm {name}", f"write payload {name}", f"sif {name} mode 0100644",
                f"sif {name} uid 0", f"sif {name} gid 0", f"ea_set -f label {name} security.selinux"]
    subprocess.run(["debugfs", "-w", "-f", "-", image], cwd=work, check=True,
                   input="\n".join(commands) + "\n", text=True, stdout=subprocess.DEVNULL)
    stat = read(image, "stat " + name).split()
    if (read(image, attr) != wanted or read(image, "cat " + name) != local.read_bytes()
            or any(stat[stat.index(field) + 1] != expected
                   for field, expected in [(b"Mode:", b"0644"), (b"User:", b"0"), (b"Group:", b"0")])):
        raise ValueError(f"Failed to verify replacement of {name}")


def compile_app(out, work, image, name):
    folder = ("/system/" if name == "TeleService" else "/system/system_ext/") + "priv-app/" + name
    path = out / "soong/.intermediates" / APPS[name] / name / "android_common"
    old = path / "dexpreopt" / name / "oat/arm64"
    args = (old / "package.invocation").read_text().splitlines()
    jar = path / "dex-withres-aligned" / (name + ".jar")
    apk = f"{folder}/{name}.apk"
    if (args[0] != str(out / "host/linux-x86/bin/dex2oatd") or
            not {"--instruction-set=arm64", "--dex-location=" + apk, "--dex-file=" + str(jar),
                 "--compiler-filter=quicken", "--force-determinism"}.issubset(args)):
        raise ValueError(f"Unexpected retained compiler invocation for {name}")
    local = work / name
    local.mkdir()
    embedded = local / "base.apk"
    embedded.write_bytes(read(image, "cat " + apk))
    if dex_hashes(jar) != dex_hashes(embedded):
        raise ValueError(f"Stale DEX inputs for {name}")
    args = [s.replace(str(old), str(local)).replace("--compiler-filter=quicken",
            "--compiler-filter=speed") for s in args] + ["-j4"]
    for option in ("--write-invocation-to=", "--oat-file=", "--oat-symbols="):
        target, = [Path(s[len(option):]) for s in args if s.startswith(option)]
        if target.parent != local:
            raise ValueError("Compiler output must stay in the build directory")
    with (local / "build.log").open("wb") as log:
        result = subprocess.run(args, stdout=log, stderr=log)
    if result.returncode:
        raise RuntimeError((local / "build.log").read_text(errors="replace")[-1500:])
    preopt = f"{folder}/oat/arm64/{name}"
    if read(image, "cat " + preopt + ".vdex") != (local / "package.vdex").read_bytes():
        raise ValueError(f"VDEX mismatch for {name}")
    binary = local / "package.odex"
    elf = subprocess.check_output(["readelf", "-hlW", binary], text=True)
    pages = [int(line.split()[-1], 16) for line in elf.splitlines() if line.lstrip().startswith("LOAD ")]
    if ("AArch64" not in elf or not pages or min(pages) < 16384 or
            b"compiler-filter\0speed\0" not in binary.read_bytes()):
        raise ValueError(f"Invalid compiled file for {name}")
    replace(image, preopt + ".odex", binary, "system_file", work)
    print(name, binary.stat().st_size, digest(binary), flush=True)
    shutil.rmtree(local)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path, help="Output of build-j72t-psi.py")
    parser.add_argument("destination", type=Path, help="New private directory")
    args = parser.parse_args()
    out = Path(os.environ.get("OUT_DIR", "out-j72t"))
    source = out / "target/product/j72t-port/system.img"
    if digest(source) != SYSTEM or digest(args.library) != PATCHED:
        raise ValueError("Unexpected system image or framework library")
    result = args.destination.resolve()
    result.mkdir(mode=0o700, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=result) as tmp:
        work = Path(tmp)
        image = work / "system.img"
        shutil.copyfile(source, image)
        if digest(image) != SYSTEM:
            raise ValueError("Staged system image mismatch")
        subprocess.run(["e2fsck", "-fn", image], check=True)
        subprocess.run(["resize2fs", image, "1344M"], check=True)
        dest = "/system/lib64/libandroid_servers.so"
        if hashlib.sha256(read(image, "cat " + dest)).hexdigest() != FRAMEWORK:
            raise ValueError("Unexpected framework library")
        replace(image, dest, args.library, "system_lib_file", work)
        for app in APPS:
            compile_app(out, work, image, app)
        subprocess.run(["e2fsck", "-fn", image], check=True)
        print("system.img", digest(image), flush=True)
        image.rename(result / "system.img")


if __name__ == "__main__":
    main()
