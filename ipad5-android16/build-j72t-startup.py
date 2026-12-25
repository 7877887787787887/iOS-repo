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
SECOND_STAGE = "8ed8af6fe770c0055a9371b3d922848e211ce6209050482e1c021ebb25bbbe74"
SEEDER = "9aadec3bf3428b55a1c65a71858f6e37deee3ab96e8aa11d57fe18af2924c9fb"
CONTEXTS = "414c42d502b75062337e20b9e5e515baf1be2a83561d3a1c90cd058fadc5a516"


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
    fields = read(image, "stat " + name).split()
    mode = fields[fields.index(b"Mode:") + 1]
    group = fields[fields.index(b"Group:") + 1]
    expected = (b"0755", b"2000") if name == "/system/bin/init" else (b"0644", b"0")
    if ((mode, group) != expected or fields[fields.index(b"User:") + 1] != b"0"
            or fields[fields.index(b"Links:") + 1] != b"1"):
        raise ValueError(f"Unexpected file metadata for {name}")
    local = work / "payload"
    shutil.copyfile(src, local)
    (work / "label").write_bytes(wanted)
    commands = [f"rm {name}", f"write payload {name}", f"sif {name} mode 010{mode.decode()}",
                f"sif {name} uid 0", f"sif {name} gid {group.decode()}", f"ea_set -f label {name} security.selinux"]
    subprocess.run(["debugfs", "-w", "-f", "-", image], cwd=work, check=True,
                   input="\n".join(commands) + "\n", text=True, stdout=subprocess.DEVNULL)
    stat = read(image, "stat " + name).split()
    if (read(image, attr) != wanted or read(image, "cat " + name) != local.read_bytes()
            or any(stat[stat.index(field) + 1] != expected
                   for field, expected in [(b"Type:", b"regular"), (b"Mode:", mode),
                                           (b"User:", b"0"), (b"Group:", group)])):
        raise ValueError(f"Failed to verify replacement of {name}")


def install_startup(image, init, work):
    # Keep this profile independent of any Pi pairing or emulator configuration.
    seeder = "/system/etc/init/prng_seeder.rc"
    contexts = "/system/system_ext/etc/selinux/system_ext_service_contexts"
    service = b"service prng_seeder /system/bin/prng_seeder\n"
    rc = read(image, "cat " + seeder)
    if rc.count(service) != 1 or read(image, "cat " + contexts):
        raise ValueError("Unrecognized seeder or existing system_ext service contexts")
    config = work / "prng_seeder.rc"
    config.write_bytes(rc.replace(service, service.rstrip() + b" --source /dev/random\n"))
    mapping = work / "system_ext_service_contexts"
    mapping.write_bytes(b"android.hardware.security.sharedsecret.ISharedSecret/gatekeeper "
                        b"u:object_r:hal_gatekeeper_service:s0\n")
    if (digest(init), digest(config), digest(mapping)) != (SECOND_STAGE, SEEDER, CONTEXTS):
        raise ValueError("Startup files differ from the tested J72t inputs")
    replace(image, "/system/bin/init", init, "init_exec", work)
    replace(image, seeder, config, "system_file", work)
    replace(image, contexts, mapping, "service_contexts_file", work)


def compile_app(out, work, image, name, jobs=4):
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
            "--compiler-filter=speed") for s in args] + [f"-j{jobs}"]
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
    parser.add_argument("--second-stage", type=Path, required=True,
                        help="J72t system/bin/init rebuilt with boot/j72t-init.patch")
    args = parser.parse_args()
    out = Path(os.environ.get("OUT_DIR", "out-j72t"))
    source = out / "target/product/j72t-port/system.img"
    if digest(args.second_stage) != SECOND_STAGE or digest(args.library) != PATCHED or digest(source) != SYSTEM:
        raise ValueError("Unexpected second-stage init, framework library or system image")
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
        install_startup(image, args.second_stage, work)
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
