"""Stage the J72t CPU-only AudioService wake lock in a disposable H4 system."""
from pathlib import Path
import hashlib
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import zipfile

here = Path(__file__).resolve().parent
art = runpy.run_path(str(here / "h4-app-art.py"))
check, digest = art["check"], art["digest"]
SYSTEM = "e209418f5a2d7ef387c473cdafd3b76fdc9088f926bfc41435f149d2736f82a4"
PINS = {
    "services.jar": ("06b8a41c4f434e3ca99c2c4d7898dcd4f7929a4397eaeb06a2599a87d588513f",
                     "277623c4138d9ced216656ba0cde449a87f668c9c81ab8d403b2587e5e4ac8cb"),
    "services.jar.prof": ("9e5417f5f5031c7da905c48a7e8981c2f32e531ae10c4d0ab672eef1b7c48788",
                          "4cec6c847d7438e6af3d850e7b77c0082db3b43bfc5e078f71c789e1fa4107bb"),
    "services.odex": ("8f6ea644042194a502c90cd3d9e76661ce04e04f33b806ad6dd342edfe0e22d1",
                      "00a442bfaf147d9c18862293797eb08faf1823ed963e4a29062a77c217a975a5"),
    "services.vdex": ("2d5648cf6053132c6ce0d7dce83027915ee8d99ac37aef6b99353115408ccbbf",
                      "ff473c54ded8f88e98d7e6fd8bd583c828ee4ab5e6120e01cff75ecc5572193f"),
    "services.art": ("4166375fc5e5164e5fca0800ac06f9152a1e430d25d7352229be0094c2645bdd",
                     "e56515bd461bd6de3435b3e0bf79ab7fdd2bd516bf19adba3a05a7661ec48027"),
}


READY = {
    "services.art": "dc1a1f891e5854f186f9c7ced351b665c732361d2a3959a1a77a0d2d542cf1ae",
    "services.jar": "72889305fafa1d8ec3946d8c11fd25c79cc026d845db9e684bbe528a382d74cf",
    "services.jar.prof": "854ced2c5610af380aad725e29a4dfde760ec1ccb948b060bde1ab39b7a5b04b",
    "services.odex": "6d510971d434efd19823d33e09f5cef71d075f6b5e3efa7fb675bee054554e0b",
    "services.vdex": "fee2e70df4ba636204665f8ff84b048ef9152887862760d3bd5fda6a0006e6ed",
}
READY_SYSTEM = "51623603aaec2904ec7497a63d763ced3666b577431f1bb3c839cec1d822aa60"


def inventory(folder, *, dropbox=False):
    check(folder.is_absolute() and not folder.is_symlink() and folder.is_dir()
          and {p.name for p in folder.iterdir()} == set(PINS), "Expected only five wake test files")
    files = {}
    for name, (old, new) in PINS.items():
        if dropbox:
            old, new = new, READY[name]
        p = folder / name
        check(p.is_file() and not p.is_symlink() and p.stat().st_size < 24 << 20, "Invalid " + name)
        data = p.read_bytes()
        check(hashlib.sha256(data).hexdigest() == new, "Unexpected " + name)
        prefix = "" if name.startswith("services.jar") else "oat/arm64/"
        files["/system/framework/" + prefix + name] = old, data
    return files


def stage(image, folder):
    camera = runpy.run_path(str(here / "h4-camera.py"))
    art["check_copy"](image, camera["SYSTEM"])
    for path, (old, data) in inventory(folder).items():
        art["images"]["update"](image, path, "system_file", old, lambda _, data=data: data)
    check(digest(image) == SYSTEM, "Unexpected H4 wake test system")
    print("VM AudioService partial wake lock and ARM64 services verified")
    return SYSTEM


def stage_ready(image, folder):
    video = runpy.run_path(str(here / "h4-video-codecs.py"))
    art["check_copy"](image, video["SYSTEM"])
    for path, (old, data) in inventory(folder, dropbox=True).items():
        art["images"]["update"](image, path, "system_file", old, lambda _, data=data: data)
    check(digest(image) == READY_SYSTEM, "Unexpected DropBox guard system")
    print("VM early error reporting readiness guard verified")
    return READY_SYSTEM


def compile_bundle(system, aosp, bundle, *, dropbox=False):
    compiler = aosp / "prebuilts/module_sdk/art/current/host-exports/x86_64/bin/dex2oat64"
    compile_app = runpy.run_path(str(here / "build-vm-settings-art.py"))["compile_app"]
    audit = runpy.run_path(str(here / "audit-h4-package.py"))
    avb = runpy.run_path(str(aosp / "external/avb/avbtool.py"))
    check(digest(system) == art["SYSTEM"] and shutil.disk_usage("/dev/shm").free > 2 << 30,
          "Expected H4 and 2 GiB of free RAM storage")
    with tempfile.TemporaryDirectory(dir="/dev/shm") as temp:
        root = Path(temp)
        audit["extract"](system, root / "source")
        sysroot = root / "source/system"
        for name in ("apex", "originals"):
            (root / name).mkdir()
        for path in sorted((sysroot / "apex").iterdir()):
            if path.suffix in (".apex", ".capex"):
                audit["unpack_apex"](path, root / "apex", avb, root / "originals")
        compile_app(compiler, sysroot, root / "apex", sysroot / "framework/oat/arm64/services.odex",
                    bundle / "services.jar", root / "compiled", "framework/services", wake=True, dropbox=dropbox)
        for p in (root / "compiled").iterdir():
            shutil.copyfile(p, bundle / p.name)


def build(system, aosp, dest, *, dropbox=False):
    check(digest(system) == art["SYSTEM"] and dest.parent.is_dir()
          and not os.path.lexists(dest), "Expected H4 and an unused output directory")
    pre = aosp / "prebuilts"
    tools = pre / "module_sdk/art/current/host-exports/x86_64"
    lib = pre / "cmdline-tools/tools/lib/external"
    cp = os.pathsep.join(str(lib / rel) for rel in (
        "com/android/tools/smali/smali-dexlib2/3.0.3/smali-dexlib2-3.0.3.jar",
        "com/google/guava/guava/32.0.1-jre/guava-32.0.1-jre.jar"))
    jdk = pre / "jdk/jdk21/linux-x86/bin"
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        tmp = Path(td)
        bundle = tmp / "bundle"
        bundle.mkdir()
        for name in ("services.jar", "services.jar.prof"):
            subprocess.run(["debugfs", "-R", "dump /system/framework/" + name + " " + name,
                            system], check=True, cwd=tmp)
            check(digest(tmp / name) == PINS[name][0], "Unrecognized " + name)
        with zipfile.ZipFile(tmp / "services.jar") as src:
            (tmp / "classes.dex").write_bytes(src.read("classes.dex"))
            check(digest(tmp / "classes.dex") ==
                  "2c29baf3acbb9bdc48427c4137aacf0e1bf6e8b68b3cd402d593c29029ec06ae", "Wrong service DEX")
            subprocess.run([jdk / "javac", "-cp", cp, "-d", ".", here / "AudioEventWake.java"],
                           cwd=tmp, check=True)
            subprocess.run([jdk / "java", "-cp", cp + ":.", "AudioEventWake", "classes.dex", "updated.dex",
                            *(["--dropbox"] if dropbox else [])],
                           cwd=tmp, check=True)
            expected = ("6754eb160b4bc57eeb062c90f862583e5353a4dbf89a8fa2e8697e0ac9dc6a42" if dropbox
                        else "bbfe50b7f94f5a2baf83987e51615ea24afb061821ebf94d4fe8361590aa8091")
            check(digest(tmp / "updated.dex") == expected, "Wrong rebuilt DEX")
            with zipfile.ZipFile(tmp / "raw.jar", "x") as dst:
                for item in src.infolist():
                    data = (tmp / "updated.dex").read_bytes() if item.filename == "classes.dex" else src.read(item)
                    dst.writestr(item, data)
        subprocess.run([pre / "sdk/tools/linux/bin/zipalign", "4", "raw.jar", "bundle/services.jar"],
                       cwd=tmp, check=True)

        def profile(cwd, *args):
            return subprocess.check_output([tools / "bin/profman", *args, "--apk=services.jar",
                                            "--dex-location=/system/framework/services.jar"],
                                           cwd=cwd, env=dict(os.environ, LD_LIBRARY_PATH=str(tools / "lib64")))

        dump = ("--dump-classes-and-methods", "--profile-file=services.jar.prof")
        original = profile(tmp, *dump)
        (tmp / "service-prof.txt").write_bytes(original)
        profile(bundle, "--create-profile-from=../service-prof.txt", "--reference-profile-file=services.jar.prof")
        check(len(original.splitlines()) == 4491 and profile(bundle, *dump) == original,
              "Profile changed during service rebuild")
        compile_bundle(system, aosp, bundle, dropbox=dropbox)
        inventory(bundle, dropbox=dropbox)
        check(not os.path.lexists(dest), "Output path appeared during build")
        bundle.rename(dest)
    print("Verified 4491 profile entries and all five compiled file hashes")


if __name__ == "__main__":
    args = sys.argv[1:]
    ready = args[:1] == ["--dropbox"]
    if ready:
        args.pop(0)
    if len(args) != 3:
        sys.exit("Usage: h4-audio-wake.py [--dropbox] H4_SYSTEM_IMG AOSP NEW_OUTPUT_DIR")
    build(*(Path(p).absolute() for p in args), dropbox=ready)
