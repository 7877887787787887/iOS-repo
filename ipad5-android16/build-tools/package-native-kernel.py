#!/usr/bin/env python3
"""Stage a private J72t kernel and its drivers from an isolated Linux build."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
storage = runpy.run_path(str(HERE / "check-j72t-storage.py"))
candidate = runpy.run_path(str(HERE.parent / "boot/prepare-orchard-drivers.py"))
RELEASE = "7.3.0-rc1-j72t-android-dev16k"
DTB = "s8003-j72t.dtb"
OVERLAY = "j72t-internal-nvme-overlay.tar.gz"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checksums(kernel):
    sums = [f"{digest(path)}  {path.name}\n" for path in sorted(kernel.iterdir()) if path.name != "SHA256SUMS"]
    (kernel / "SHA256SUMS").write_text("".join(sums))


def archive(source, output, prefix):
    with tarfile.open(output, "w:gz", dereference=True) as tar:
        for path in sorted(source.rglob("*")):
            relative = path.relative_to(source)
            if relative.as_posix() in ("source", "build"):
                continue
            if path.is_symlink() or not (path.is_file() or path.is_dir()):
                raise ValueError("Unexpected module archive member " + str(relative))
            # First-stage verification requires explicit parent directories in the overlay.
            if path.is_file() or not prefix:
                tar.add(path, arcname="./" + prefix + relative.as_posix(), recursive=False)


def check_selected(build, source, modules, release, early):
    # Match the actual .ko bytes before the Android build strips them. A shared
    # kernel version and compatible symbol CRCs alone cannot identify a build.
    chosen = {path.stem.replace("-", "_") for path in modules}
    graph = {}
    for row in (source / "modules.dep").read_text().splitlines():
        entry, _, deps = row.partition(":")
        graph[entry] = {Path(path).stem.replace("-", "_") for path in deps.split()}
    if len(chosen) != len(modules):
        raise ValueError("Ambiguous module names")
    for module in modules:
        check_module_copy(build, source, module)
        early.verify_module(module, release)
        deps = subprocess.check_output(["modinfo", "-F", "depends", module], text=True).strip()
        listed = graph[module.relative_to(source).as_posix()]
        missing = {name.replace("-", "_") for name in deps.split(",") if name} - (chosen & listed)
        if missing:
            raise ValueError(f"Unstaged dependencies for {module.name} {sorted(missing)}")


def check_module_copy(build, source, module):
    relative = module.relative_to(source / "kernel")
    if module.is_symlink() or digest(module) != digest(build / relative):
        raise ValueError("Missing or mixed unstripped module " + module.name)


def check_profile(build):
    release = (build / "include/config/kernel.release").read_text().strip()
    if release != RELEASE:
        raise ValueError("Unexpected J72t kernel release")
    candidate["check_config"]((build / ".config").read_text())
    return release


def assemble(build, installed, output, vendor, early, release):
    source = installed / "lib/modules" / release
    roots = storage["vendor_roots"](vendor, True)
    modules = vendor.select_modules(source, roots)
    nvme = vendor.select_modules(source, ("nvme-core", "nvme"))
    check_selected(build, source, modules, release, early)
    check_selected(build, source, nvme, release, early)
    for path in set(source.rglob("*.ko")) - set(modules + nvme):
        check_module_copy(build, source, path)
    kernel = output / "kernel"
    kernel.mkdir(parents=True)
    for src, dest in ((".config", "candidate.config"), ("include/config/kernel.release", "kernel-release.txt"),
                      ("arch/arm64/boot/Image.gz", "Image.gz"), ("arch/arm64/boot/dts/apple/" + DTB, DTB)):
        shutil.copyfile(build / src, kernel / dest)
    storage["embedded_config"](kernel)
    compatible = subprocess.check_output(["fdtget", "-t", "s", kernel / DTB, "/", "compatible"], text=True)
    if compatible.split()[:2] != ["apple,j72t", "apple,s8003"]:
        raise ValueError("Unexpected device tree")
    archive(source, kernel / "modules.tar.gz", f"lib/modules/{release}/")
    checksums(kernel)
    overlay = output / "early"
    _, selected = early.stage_storage(kernel, overlay, transport="internal-nvme")
    if selected != ["nvme-core.ko", "nvme.ko"]:
        raise ValueError("Unexpected NVMe modules")
    archive(overlay, kernel / OVERLAY, "")
    checksums(kernel)
    drivers = output / "vendor-modules"
    drivers.mkdir()
    for path in modules:
        shutil.copyfile(path, drivers / path.name)
    counts = storage["check_build"](build, kernel, overlay, drivers)
    report = {"release": release, "vendor_roots": roots, "vendor_count": len(modules),
              "early": selected, "import_counts": counts, "boot_tested": False}
    (output / "driver-check.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified {len(modules)} vendor drivers, two NVMe drivers and {sum(counts.values())} imports")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("build", "installed", "scripts", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Use a new private output directory")
    sys.path.insert(0, str(args.scripts.resolve(strict=True)))
    import vendor_modules
    import stage_j72s_early_storage
    with tempfile.TemporaryDirectory(dir=args.output.parent) as directory:
        tree = Path(directory) / "bundle"
        release = check_profile(args.build)
        assemble(args.build.resolve(), args.installed.resolve(), tree, vendor_modules, stage_j72s_early_storage, release)
        tree.chmod(0o700)
        tree.rename(args.output)


if __name__ == "__main__":
    main()
