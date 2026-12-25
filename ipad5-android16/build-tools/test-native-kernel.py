"""Exercise packaging on the retained Android build without running a compiler."""
import argparse
from pathlib import Path
import runpy
import shutil
import sys
import tarfile
import tempfile

tools = runpy.run_path(str(Path(__file__).with_name("package-native-kernel.py")))


def reject(reason, function, *args):
    try:
        function(*args)
    except ValueError as exc:
        if reason not in str(exc):
            raise
        print("PASS rejected", reason)
    else:
        raise AssertionError("Failed to reject " + reason)


def exercise(build, installed, output, vendor, early):
    release = (build / "include/config/kernel.release").read_text().strip()
    if release != "7.3.0-rc1":
        raise ValueError("This regression test needs the archived Android baseline")
    reject("Unexpected J72t kernel release", tools["check_profile"], build)
    tools["assemble"](build, installed, output, vendor, early, release)
    kernel = output / "kernel"
    source = installed / "lib/modules" / release
    drivers = output / "vendor-modules"
    verify = tools["storage"]["verify_vendor_modules"]
    count, _ = verify(kernel, drivers, release, output, argparse.Namespace(candidate=output, vendor_image=None))
    expected = set(Path(__file__).resolve().parents[1].joinpath("j72t-vendor-modules.list").read_text().split())
    if count != len(expected) or {path.name for path in drivers.iterdir()} != expected:
        raise AssertionError("Baseline drivers changed")
    overlay = output / "early"
    with tarfile.open(kernel / tools["OVERLAY"]) as tar:
        expected_paths = {"./" + p.relative_to(overlay).as_posix() for p in overlay.rglob("*")}
        if sorted(tar.getnames()) != sorted(expected_paths):
            raise AssertionError("NVMe overlay must include each directory and file once")
        files = {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}
    if files != {"./" + p.relative_to(overlay).as_posix(): p.read_bytes()
                 for p in overlay.rglob("*") if p.is_file()}:
        raise AssertionError("NVMe overlay readback mismatch")
    tree = kernel / tools["DTB"]
    original = tree.read_bytes()
    tree.write_bytes(original[:-1])
    reject("Kernel build mismatch", tools["storage"]["check_build"], build, kernel, overlay, drivers)
    tree.write_bytes(original)

    # Damage only disposable copies, including an edge between two selected drivers.
    scratch = output / "scratch"
    selected = vendor.select_modules(source, ("powervr",))
    for path in [source / "modules.dep", *selected]:
        target = scratch / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    gpu = scratch / selected[-1].relative_to(source)
    index = scratch / "modules.dep"
    rows = index.read_text().splitlines()
    prefix = gpu.relative_to(scratch).as_posix() + ":"
    index.write_text("\n".join(prefix if row.startswith(prefix) else row for row in rows) + "\n")
    staged = [scratch / path.relative_to(source) for path in selected]
    reject("Unstaged dependencies", tools["check_selected"], build, scratch, staged, release, early)
    gpu.write_bytes(gpu.read_bytes()[:-1])
    reject("mixed unstripped module", tools["check_selected"], build, scratch, staged, release, early)
    print("PASS baseline driver inventory and early overlay readback")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("build", "installed", "scripts"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.scripts.resolve(strict=True)))
    import vendor_modules
    import stage_j72s_early_storage
    with tempfile.TemporaryDirectory() as tmp:
        exercise(args.build.resolve(), args.installed.resolve(), Path(tmp) / "bundle",
                 vendor_modules, stage_j72s_early_storage)
