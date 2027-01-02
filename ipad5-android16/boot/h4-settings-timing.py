"""Build a private VM experiment for the first Settings launch."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import tempfile

HERE = Path(__file__).resolve().parent
api = runpy.run_path(str(HERE / "build-vm-settings-art.py"))
im = api["helpers"]
check, digest = im["check"], im["digest"]
vm = runpy.run_path(str(HERE / "derive-h4-motion-vm.py"))
profile = vm["SETTINGS_TIMING"]
REL = "system_ext/priv-app/Settings"
# The unmodified development package, followed by the matching trace build.
FILES = (
    ("Settings.apk", "9abb0d38bfae9ec4317ea15dd569113ebb0bdeccf50220b2650d0650335a8130",
     "d7a47c8759d3cdca093ba0f55fa7b6123c76107cbeaa8319ca74ee32e72de792"),
    ("oat/arm64/Settings.odex", "8f28c7d631a788ee3c3a093970fd3e509f092b6478276153a11929c072d7cda4",
     "ab73ee3a47dfa0ea731c07986a2910cf9ce7099ba750357c5771acb8346147b2"),
    ("oat/arm64/Settings.vdex", "941e19e51e8d2b547cc7ad1939b9149b1078e334c622450562815f0a7778e19a",
     "54cdddebadea73b4fa22e8ca7e86c5fc7e078791fa0e55407f656cf56edd0114"),
)


VIEWS = (
    "5554390350071f29e75992ad6f7a752ff03f31fd8dbd6c00a0dd481c2ae3cd5c",
    "ff2af89b589f14f73fb57d789312fb4272b0a07d8d24f88d56358d9886dc7ff1",
    "3c4e0ed7eb356ad947926eb38e09e943a173d783c199094c54ab0ae54fbab3e8",
)


LAYOUT = (
    "1d8bd8f2bf2e8a712695cd2793dcc6b4b35472875cbdc316f87daae912844696",
    "c211f072034c012d50b2f4802156286f94fde76ab0ebc68619cabe5f28901a6b",
    "6d961e6c8c7199093387b99d87b2db389529cd62ca0792cc66ee274881d5e280",
)


POINTER = (
    "333191ec2e0ef8382ba551dfd7fa05cbebdc5b8adcc41139e8812d8739f30f5c",
    "7625a960f1c72437c807d9446c7b86d5e885479f78a1898e21a11c0847bfe72a",
    "ef720d2b0379465c2927ae496428b8b6db36219596cf90929133c3947f0279c6",
)


def checked(path, pin):
    check(path.is_file() and not path.is_symlink() and digest(path) == pin,
          "Expected matching regular file " + path.name)


def prepare(compiler, tree, apex, app, work, copy, *, apk, variant):
    pins = {"views": VIEWS, "layout": LAYOUT, "pointer": POINTER, "timing": [entry[2] for entry in FILES]}[variant]
    checked(apk, pins[0])
    oat = work / "oat"
    api["compile_app"](compiler, tree, apex, app / FILES[1][0], apk, oat, REL, settings_variant=variant)
    for (rel, original, _), traced in zip(FILES, pins, strict=True):
        path = apk if rel == FILES[0][0] else oat / Path(rel).name
        checked(path, traced)
        im["update"](copy, "/system/" + REL + "/" + rel, "system_file", original,
                     lambda _, src=path: src.read_bytes())


def stage(system, aosp, output, profile, action):
    checked(system, profile.parent.system)
    check(not output.exists() and not output.is_symlink(), "Use a new output image")
    check(shutil.disk_usage("/dev/shm").free > 2 << 30, "Insufficient RAM workspace")
    audit = runpy.run_path(str(HERE / "audit-h4-package.py"))
    avb = runpy.run_path(str(aosp / "external/avb/avbtool.py"))
    compiler = aosp / "prebuilts/module_sdk/art/current/host-exports/x86_64/bin/dex2oat64"
    with tempfile.TemporaryDirectory(dir="/dev/shm") as td, tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(td)
        audit["extract"](system, root / "src")
        tree = root / "src/system"
        for name in ("apex", "originals"):
            (root / name).mkdir()
        for path in sorted((tree / "apex").iterdir()):
            if path.suffix in (".apex", ".capex"):
                audit["unpack_apex"](path, root / "apex", avb, root / "originals")
        app = tree / REL
        for rel, original, _ in FILES:
            checked(app / rel, original)
        work = Path(tmp)
        copy = work / "system.img"
        shutil.copyfile(system, copy)
        action(compiler, tree, root / "apex", app, work, copy)
        checked(copy, profile.target_system)
        copy.rename(output)
    print("PASS Settings system", profile.target_system)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("system", "aosp", "apk", "output"):
        parser.add_argument(name, type=Path)
    mode = parser.add_mutually_exclusive_group()
    for variant in ("views", "layout", "pointer"):
        mode.add_argument("--" + variant, action="store_const", const=variant, dest="variant")
    parser.set_defaults(variant="timing")
    ns = parser.parse_args()
    from functools import partial
    stage(ns.system.absolute(), ns.aosp.resolve(strict=True), ns.output.absolute(),
          vm["SETTINGS_" + ns.variant.upper()],
          partial(prepare, apk=ns.apk.absolute(), variant=ns.variant))
