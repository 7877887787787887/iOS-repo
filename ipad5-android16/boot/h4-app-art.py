"""Build ARM64 precompiled code for additional H4 apps, or stage it in a VM copy."""
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
images = runpy.run_path(str(here / "responsive-images.py"))
digest, check = images["digest"], images["check"]
SYSTEM = "65f9956e2abb3115c7c4b9b95f9e715f8208dd1bc3b1522aaf0e567104bc2f91"
BUNDLE = "8e6d2da1f392ebaea1d03ae9a19da5c9cf11a1e78fe207071941944febde1f47"
PRECOMPILED = "983b059309ea849f102c837384426c84039a30b86e0b0f0609ac9bcfbbbe998c"
APPS = ("priv-app/ContactsProvider", "priv-app/DocumentsUI", "priv-app/DownloadProvider",
        "priv-app/ExternalStorageProvider", "product/app/LatinIME", "priv-app/NetworkStack",
        "product/priv-app/SettingsIntelligence")


def inventory(folder):
    check(folder.is_dir() and not folder.is_symlink(), "Expected a private ART directory")
    check({p.name for p in folder.iterdir()} == {Path(a).name for a in APPS}, "Wrong app set")
    files = {}
    manifest = hashlib.sha256()
    for relative in APPS:
        name = Path(relative).name
        sub = folder / name
        check(sub.is_dir() and not sub.is_symlink() and
              {p.name for p in sub.iterdir()} == {name + ".odex", name + ".vdex"}, "Unexpected ART set")
        for ext in (".odex", ".vdex"):
            path = sub / (name + ext)
            check(path.is_file() and not path.is_symlink() and path.stat().st_size < 10 << 20,
                  "Expected regular H4 ART file")
            data = path.read_bytes()
            manifest.update((hashlib.sha256(data).hexdigest() + "  " + path.name + "\n").encode())
            files["/system/" + relative + "/oat/arm64/" + path.name] = data
    check(manifest.hexdigest() == BUNDLE, "Unexpected H4 app ART digest")
    return files


def build(system, aosp, output):
    check(system.is_file() and not system.is_symlink() and digest(system) == SYSTEM,
          "Expected the original two-core H4 system")
    check(not output.exists() and not output.is_symlink(), "Expected a new output directory")
    check(shutil.disk_usage("/dev/shm").free > 2 << 30, "Insufficient workspace")
    compiler = aosp / "prebuilts/module_sdk/art/current/host-exports/x86_64/bin/dex2oat64"
    compiler_api = runpy.run_path(str(here / "build-vm-settings-art.py"))
    audit = runpy.run_path(str(here / "audit-h4-package.py"))
    avb = runpy.run_path(str(aosp / "external/avb/avbtool.py"))
    with tempfile.TemporaryDirectory(dir="/dev/shm") as ram, tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(ram)
        stage = Path(tmp) / "bundle"
        stage.mkdir()
        audit["extract"](system, root / "source")
        sysroot = root / "source/system"
        for name in ("apex", "originals"):
            (root / name).mkdir()
        for path in sorted((sysroot / "apex").iterdir()):
            if path.suffix in (".apex", ".capex"):
                audit["unpack_apex"](path, root / "apex", avb, root / "originals")
        for relative in APPS:
            name = Path(relative).name
            src = sysroot / relative
            original = src / "oat/arm64" / (name + ".odex")
            check(b"\0compiler-filter\0verify\0" in original.read_bytes()[:32768], "Unexpected original ART")
            compiled = stage / name
            compiler_api["compile_app"](compiler, sysroot, root / "apex", original,
                                        src / (name + ".apk"), compiled, relative)
            check(original.with_suffix(".vdex").read_bytes() == (compiled / (name + ".vdex")).read_bytes(),
                  "VDEX changed for " + name)
            print("PASS speed and unchanged VDEX", name, (compiled / original.name).stat().st_size)
        inventory(stage)
        stage.rename(output)
    print("PASS H4 app ART bundle", BUNDLE)


def stage(image, directory):
    root = Path.cwd()
    check(root.parent == Path("/dev/shm") and root.name.startswith("j72t-staged-")
          and image.name == "system.img" and image.resolve(strict=True).parent.parent == root / "fs"
          and image.is_file() and not image.is_symlink() and image.stat().st_nlink == 1
          and digest(image) == SYSTEM, "Expected a private H4 system copy")
    files = inventory(directory)
    replacements = {}
    for path, data in files.items():
        old = subprocess.run(["debugfs", "-R", "cat " + path, image], check=True, capture_output=True).stdout
        if path.endswith(".vdex"):
            check(old == data, "Wrong VDEX in image")
        else:
            check(b"\0compiler-filter\0verify\0" in old[:32768], "Expected verification-only source")
            replacements[path] = hashlib.sha256(old).hexdigest()
    for path, pin in replacements.items():
        images["update"](image, path, "system_file", pin, lambda _, value=files[path]: value)
    updated = digest(image)
    check(updated == PRECOMPILED, "VM system differs from reproduced ART image")
    return updated


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 4:
        raise SystemExit("Expected H4_SYSTEM_IMG AOSP NEW_BUNDLE_DIRECTORY")
    build(*(Path(x).absolute() for x in sys.argv[1:]))
