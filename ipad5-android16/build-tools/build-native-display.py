"""Relink native ADBE components from a built J72t UI tree in private staging."""
from pathlib import Path
import os
import shlex
import shutil
import subprocess
import sys

PATCHES = Path(__file__).resolve().parents[1] / "j72t-ui-product/android-stage"
OUT = Path(os.environ.get("OUT_DIR", "out-j72t"))
NINJA = "prebuilts/build-tools/linux-x86/bin/ninja"
JOBS = (
    ("minigbm", "10d2dbeec1d248e7a040ecab225a075caa34b2bf",
     "cros_gralloc/cros_gralloc_driver.cc", "minigbm-adbe-master.patch",
     "libminigbm_gralloc", "_shared", "lib64/libminigbm_gralloc.so"),
    ("drm_hwcomposer", "002126e4cbf3e57c5375bf4106cde90a6977eeb0",
     "hwc2_device/HwcDisplay.cpp", "drm-hwc-headless-edid.patch",
     "android.hardware.composer.hwc3-service.drm", "", "bin/hw/android.hardware.composer.hwc3-service.drm"),
)


def stage_sources(directory):
    for name, rev, rel, patch, module, suffix, install in JOBS:
        root = Path("external") / name
        if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip() != rev:
            raise ValueError("Unexpected AOSP revision for " + name)
        private = directory / name
        src = private / rel
        src.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / rel, src)
        apply = ["git", "apply", "--no-index"]
        if subprocess.run([*apply, "--check", "--reverse", PATCHES / patch], cwd=private,
                          stderr=subprocess.DEVNULL).returncode:
            subprocess.run([*apply, PATCHES / patch], cwd=private, check=True)
        subprocess.run([*apply, "--check", "--reverse", PATCHES / patch], cwd=private, check=True)
        target = OUT / "soong/.intermediates" / root / module / ("android_vendor_arm64_armv8-a" + suffix)
        binary = target / "unstripped" / Path(install).name
        obj = target / "obj" / root / Path(rel).with_suffix(".o")
        yield root / rel, src, obj, binary, directory / install


def build(directory):
    directory.mkdir(mode=0o700, exist_ok=False)
    jobs = list(stage_sources(directory))
    outputs = [str(item) for job in jobs for item in job[2:4]]
    commands = {}
    # Read the existing build graph without running Ninja actions or updating the graph.
    with subprocess.Popen([NINJA, "-f", OUT / "combined-j72t_ui.ninja", "-t", "commands",
                           *(job[3] for job in jobs)], stdout=subprocess.PIPE, text=True) as proc:
        for line in proc.stdout:
            if " -o " not in line:
                continue
            for output in outputs:
                if " -o " + output + " " in line.rstrip() + " ":
                    if output in commands:
                        raise ValueError("Duplicate build output " + output)
                    commands[output] = line.removeprefix("PWD=/proc/self/cwd ").strip()
    if proc.returncode or set(commands) != set(outputs):
        raise ValueError("Missing J72t compile or link command")

    for original, src, obj, binary, installed in jobs:
        installed.parent.mkdir(parents=True, exist_ok=True)
        new_obj = src.with_suffix(".o")
        rsp = Path(str(binary) + ".rsp").read_text()
        if rsp.split().count(str(obj)) != 1:
            raise ValueError("Unexpected link response file for " + str(binary))
        Path(str(installed) + ".rsp").write_text(rsp.replace(str(obj), str(new_obj)))
        for old, new in ((obj, new_obj), (binary, installed)):
            args = shlex.split(commands[str(old)].replace(str(old), str(new)))
            if old == obj:
                idx = args.index(str(original))
                args[idx:idx+1] = ["-I" + str(original.parent), str(src)]
            subprocess.run(args, check=True)
        subprocess.run([Path(args[0]).with_name("llvm-strip"), "--strip-unneeded", installed], check=True)
        print("Built", installed)


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve())
