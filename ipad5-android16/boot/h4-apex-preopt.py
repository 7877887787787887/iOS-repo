"""Build verified ARM64 preopt files for the APKs embedded in trial 619 APEXes."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
helpers = runpy.run_path(str(HERE / "responsive-images.py"))
check, digest = helpers["check"], helpers["digest"]
SYSTEM = "e37230ab046381eea38867ba4a26e9c3a8338922870cd9eb8ecdc62fab935c08"
OAT = "/system/framework/oat/arm64/"
MANIFEST = "c30cf5b569d8d370ce68a5bfb4a87444b3cc8f942fe1cd8529e6ef81e4ffbb93"
WINDOW = ("/system_ext/framework/androidx.window.extensions.jar",
          "/system_ext/framework/androidx.window.sidecar.jar")
HTTP = ("/system/framework/org.apache.http.legacy.jar",)
# Ordered class loaders from Android 16 artd on this build. Match the exact
# installed APEX APK locations. Package updates require fresh verification.
APPS = {
    "adservices/app/SdkSandbox": (),
    "adservices/priv-app/AdServicesApk": WINDOW,
    "appsearch/priv-app/com.android.appsearch.apk": (),
    "bt/app/Bluetooth": (),
    "devicelock/priv-app/DeviceLockController": HTTP + WINDOW,
    "extservices/priv-app/ExtServices-sminus": WINDOW,
    "healthfitness/app/HealthConnectBackupRestore": (),
    "healthfitness/priv-app/HealthConnectController": WINDOW + HTTP,
    "mediaprovider/priv-app/MediaProvider": WINDOW,
    "mediaprovider/priv-app/Photopicker": WINDOW,
    "nfcservices/priv-app/NfcNciApex": (),
    "ondevicepersonalization/app/FederatedCompute": (),
    "ondevicepersonalization/priv-app/OnDevicePersonalization": (),
    "permission/priv-app/PermissionController": WINDOW + HTTP,
    "rkpd/priv-app/rkpdapp": (),
    "tethering/priv-app/TetheringNext": (),
    "wifi/app/OsuLogin": (),
    "wifi/app/WifiDialog": (),
}


def locations():
    result = {}
    for key, jars in APPS.items():
        path = "/apex/com.android." + key + "@BP2A.250605.031.A2/" + Path(key).name + ".apk"
        context = "PCL[]"
        if jars:
            context += "{" + "#".join("PCL[" + jar + "]" for jar in jars) + "}"
        result[path] = context
    return result


def encoded(path):
    check(path in locations(), "Unexpected APEX app")
    return path[1:].replace("/", "@") + "@classes"


def field(header, name):
    key = b"\0" + name + b"\0"
    check(header.count(key) == 1, "Missing or ambiguous OAT header field " + name.decode())
    return header.split(key)[1].split(b"\0")[0].decode()


def compile_all(compiler, system, apex, output):
    check(digest(compiler) == "65bcf721ca8a4b7eea753f1110829d05cd79d00232d9df9a2abd308ae779ac96",
          "Expected AOSP 16 dex2oat64")
    reference = system / "product/app/DeskClock/oat/arm64/DeskClock.odex"
    check(digest(reference) == "925c6bb05f1360519fa1b8d0a451c24e9b4000f53df66a7d45a7f0246c12e34b",
          "Expected the trial 619 boot class path reference")
    header = reference.read_bytes()[:32768]
    bcp = field(header, b"bootclasspath")
    paths = locations()
    present = set()
    for apk in apex.rglob("*.apk"):
        with zipfile.ZipFile(apk) as z:
            if "classes.dex" in z.namelist():
                present.add("/apex/" + apk.relative_to(apex).as_posix())
    check(present == set(paths), "Changed APEX APK inventory")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        (work / "system").symlink_to(system)
        (work / "system_ext").symlink_to(system / "system_ext")
        (work / "apex").symlink_to(apex)
        env = dict(os.environ, ANDROID_ROOT=str(work / "system"),
                   ANDROID_ART_ROOT=str(work / "apex/com.android.art"))
        local = [jar.lstrip("/") for jar in bcp.split(":")]
        check(all((work / jar).is_file() for jar in local), "Incomplete boot class path")
        stage = work / "preopt"
        stage.mkdir()
        for path, context in paths.items():
            name = encoded(path)
            args = [compiler, "--host", "-j2", "--runtime-arg", "-Xgc:CMC",
                    "--android-root=" + env["ANDROID_ROOT"],
                    "--runtime-arg", "-Xbootclasspath:" + ":".join(local),
                    "--runtime-arg", "-Xbootclasspath-locations:" + bcp,
                    "--boot-image=system/framework/boot.art:system/framework/boot-framework-adservices.art",
                    "--instruction-set=arm64", "--instruction-set-variant=generic",
                    "--instruction-set-features=default", "--dex-file=" + path[1:], "--dex-location=" + path,
                    "--oat-file=preopt/" + name + ".odex", "--oat-location=" + OAT + name + ".odex",
                    "--compiler-filter=verify", "--compilation-reason=prebuilt",
                    "--class-loader-context=" + context.replace("[/", "["),
                    "--stored-class-loader-context=" + context, "--no-generate-debug-info",
                    "--force-determinism", "--avoid-storing-invocation", "--copy-dex-files=false"]
            p = subprocess.run(args, cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            check(not p.returncode and b"imageless" not in p.stdout and b" E dex2oat" not in p.stdout,
                  p.stdout[-1600:].decode(errors="replace"))
            oat = (stage / (name + ".odex")).read_bytes()[:32768]
            vdex = (stage / (name + ".vdex")).read_bytes()
            check(oat.startswith(b"\x7fELF\x02\x01") and oat[18:20] == b"\xb7\0"
                  and vdex.startswith(b"vdex") and field(oat, b"compiler-filter") == "verify"
                  and field(oat, b"compilation-reason") == "prebuilt", "Unexpected ART output")
            for key in (b"bootclasspath", b"bootclasspath-checksums"):
                check(field(oat, key) == field(header, key), "Boot class path changed")
            check(re.sub(r"\*\d+", "", field(oat, b"classpath")) == context, "Wrong loader order")
            print("Verified", name, len(vdex), flush=True)
        stage.rename(output)


def checked_files(z):
    paths = [encoded(p) + ext for p in locations() for ext in (".odex", ".vdex")]
    check(sorted(z.namelist()) == sorted(paths), "Unexpected preopt bundle")
    h = hashlib.sha256()
    files = {}
    for name in sorted(paths):
        info = z.getinfo(name)
        check(0 < info.file_size < 1 << 20, "Unexpected ART file size")
        files[name] = z.read(info)
        h.update((hashlib.sha256(files[name]).hexdigest() + "  " + name + "\n").encode())
    check(h.hexdigest() == MANIFEST, "Wrong preopt content")
    return files


def install(image, bundle):
    """Insert verified files only into an unpublished system image in scratch space."""
    check(image.is_file() and not image.is_symlink() and image.stat().st_nlink == 1
          and digest(image) == SYSTEM, "Expected private, unchanged 619 system image")
    check(bundle.is_file() and not bundle.is_symlink(), "Expected a preopt archive")
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(bundle) as z:
        root = Path(tmp)
        files = checked_files(z)
        for name, data in files.items():
            (root / name).write_bytes(data)

        def query(cmd):
            r = subprocess.run(["debugfs", "-R", cmd, image], cwd=tmp, capture_output=True, check=True)
            check(len(r.stderr.splitlines()) == 1, "debugfs readback " + cmd)
            return r.stdout

        before = query("ls -p " + OAT.rstrip("/"))
        (root / "label").write_bytes(b"u:object_r:system_file:s0\0")
        lines = ["set_current_time @1798420000"]
        for name in files:
            path = OAT + name
            check(name.encode() not in before, "Existing preopt file")
            lines.extend([f"write {name} {path}", f"sif {path} mode 0100644", f"sif {path} uid 0",
                          f"sif {path} gid 0", f"ea_set -f label {path} security.selinux"])
            for field in ("atime", "mtime", "ctime", "crtime"):
                lines.extend([f"sif {path} {field} @1798420000", f"sif {path} {field}_extra 0"])
        image.chmod(0o600)
        try:
            r = subprocess.run(["debugfs", "-w", "-f", "-", image], cwd=tmp,
                               input=("\n".join(lines) + "\n").encode(), capture_output=True, check=True)
        finally:
            image.chmod(0o400)
        check(len(r.stderr.splitlines()) == 1, "Failed to write preopt bundle " + str(r.stderr[:300]))
        for name, data in files.items():
            stat = query("stat " + OAT + name)
            check(b"Type: regular    Mode:  0644" in stat and b"User:     0   Group:     0 " in stat
                  and b"u:object_r:system_file:s0" in stat and query("cat " + OAT + name) == data,
                  "Wrong ART payload or attributes " + name)
        print("Verified 18 ARM64 APK verification pairs", flush=True)


def build(image, aosp, output):
    audit = runpy.run_path(str(HERE / "audit-h4-package.py"))
    check(not os.path.lexists(output) and output.parent.is_dir(), "Expected unused output")
    check(image.is_file() and digest(image) == SYSTEM, "Expected trial 619 system image")
    check(shutil.disk_usage("/dev/shm").free > 2 << 30, "Need free space for private APEX extraction")
    avb = runpy.run_path(str(aosp / "external/avb/avbtool.py"))
    compiler = aosp / "prebuilts/module_sdk/art/current/host-exports/x86_64/bin/dex2oat64"
    with tempfile.TemporaryDirectory(dir="/dev/shm") as tmp:
        root = Path(tmp)
        audit["extract"](image, root / "source")
        system = root / "source/system"
        for name in ("apex", "originals"):
            (root / name).mkdir()
        for path in (system / "apex").iterdir():
            if path.suffix in (".apex", ".capex"):
                audit["unpack_apex"](path, root / "apex", avb, root / "originals")
        stage = root / "preopt"
        compile_all(compiler, system, root / "apex", stage)
        with tempfile.TemporaryDirectory(dir=output.parent) as tmpout:
            bundle = Path(tmpout) / "preopt.zip"
            with zipfile.ZipFile(bundle, "x") as z:
                for path in sorted(stage.iterdir()):
                    info = zipfile.ZipInfo(path.name, date_time=(2027, 1, 1, 0, 0, 0))
                    z.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
            with zipfile.ZipFile(bundle) as z:
                checked_files(z)
            os.link(bundle, output)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("system", "aosp", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    build(args.system.resolve(strict=True), args.aosp.resolve(strict=True), args.output.absolute())
