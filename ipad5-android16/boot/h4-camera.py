"""Build a zero-device guard for a disposable H4 Camera2, with matching ART."""
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import zipfile

here = Path(__file__).resolve().parent
base = runpy.run_path(str(here / "h4-launcher-shadow.py"))
art, digest, check = base["art"], base["digest"], base["check"]
REL = "product/app/Camera2"
FILES = {
    "Camera2.apk": ("f9fb853c26e2bd54ff8bae78f0d332f0f18c2a70d007c9a08cfb418d4f7ce319",
                    "ee750fb4abae4ffd3c0fac3619e9f524f59b7c56c01c2d5c2f3a1620c01c60db"),
    "Camera2.odex": ("bd35c0fdd79e20d022ab96096cf027ef8f4bb9ea589aafd1f719de5ab2f4f1a7",
                     "46cf6879d6985cb8e3cf309d8ba4951c0a583f09e538212d2c441820f30741a7"),
    "Camera2.vdex": ("5e867f518924320d19b0e649f28f407e9c50523a73743b66cad7b3f158d4dfe8",
                     "dae7ff3aea0ea892a1410120761052dde7375fd9000640204423eaa412395eb2"),
}
SYSTEM = "959741ea626ce5281b1dfe25b424a11fcedbfd4ce5d06875e2d016a8f63dea8f"


def inventory(folder):
    check(folder.is_absolute() and folder.is_dir() and not folder.is_symlink()
          and {p.name for p in folder.iterdir()} == set(FILES), "Unexpected Camera2 bundle")
    items = {}
    for name, (old, new) in FILES.items():
        path = folder / name
        check(path.is_file() and not path.is_symlink(), "Expected private Camera2 file")
        data = path.read_bytes()
        check(hashlib.sha256(data).hexdigest() == new, "Unexpected " + name)
        prefix = "/" if name.endswith(".apk") else "/oat/arm64/"
        items["/system/" + REL + prefix + name] = (old, data)
    return items


def stage(image, folder):
    apps = runpy.run_path(str(here / "h4-app-canvas.py"))
    art["check_copy"](image, apps["SYSTEM"])
    for path, (old, data) in inventory(folder).items():
        art["images"]["update"](image, path, "system_file", old, lambda _, data=data: data)
    check(digest(image) == SYSTEM, "Unexpected Camera2 system image")
    return SYSTEM


def build(system, aosp, output):
    def prepare(src, work, dest):
        check(digest(src) == FILES["Camera2.apk"][0], "Wrong original Camera2")
        pre = aosp / "prebuilts"
        java = pre / "jdk/jdk21/linux-x86/bin"
        jars = pre / "cmdline-tools/tools/lib/external"
        cp = os.pathsep.join(str(jars / path) for path in (
            "com/android/tools/smali/smali-dexlib2/3.0.3/smali-dexlib2-3.0.3.jar",
            "com/google/guava/guava/32.0.1-jre/guava-32.0.1-jre.jar"))
        resources = subprocess.check_output([pre / "sdk/tools/linux/bin/aapt", "dump", "resources", src])
        check(b"spec resource 0x7f0f005a com.android.camera2:string/error_cannot_connect_camera:" in resources,
              "Camera error string changed")
        original, patched = work / "old.dex", work / "new.dex"
        with zipfile.ZipFile(src) as apk:
            original.write_bytes(apk.read("classes.dex"))
        subprocess.run([java / "javac", "-cp", cp, "-d", work, here / "GuardCamera.java"], check=True)
        subprocess.run([java / "java", "-cp", cp + os.pathsep + str(work),
                        "GuardCamera", original, patched], check=True)
        check(digest(patched) == "7a26185f50c626cc6e7976dbbd77b4f610027359ce69aaf5acf4f77e77278a1d",
              "Unexpected Camera2 DEX")
        base["repack"](aosp, src, work, dest, {"classes.dex": patched.read_bytes()}, "testkey", base["CERT"])
    base["build_app"](system, aosp, output, REL, prepare, inventory)


if __name__ == "__main__":
    os.umask(0o077)
    build(*(Path(p).absolute() for p in sys.argv[1:]))
