"""Build an offline Settings ART image for the two-core Android VM."""
import argparse
import os
from pathlib import Path
import runpy
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile

here = Path(__file__).resolve().parent
base = runpy.run_path(str(here / "h4-settings-timing.py"))
checked = base["checked"]
PREFIXES = ("Lcom/android/settings/homepage/", "Lcom/android/settings/dashboard/",
            "Lcom/android/settings/core/", "Lcom/android/settings/widget/",
            "Lcom/android/settingslib/widget/", "Lcom/android/settingslib/core/",
            "Landroidx/preference/", "Landroidx/recyclerview/widget/",
            "Landroidx/fragment/app/", "Landroidx/appcompat/widget/",
            "Lcom/google/android/material/appbar/", "Landroidx/coordinatorlayout/")


def descriptors(apk):
    names = set()
    with zipfile.ZipFile(apk) as z:
        for item in z.namelist():
            if not re.fullmatch(r"classes[0-9]*\.dex", item):
                continue
            data = z.read(item)

            def word(pos):
                return struct.unpack_from("<I", data, pos)[0]

            for i in range(word(96)):
                cls = word(word(100) + 32*i)
                idx = word(word(68) + 4*cls)
                offset = word(word(60) + 4*idx)
                while data[offset] & 128:
                    offset += 1
                name = data[offset+1:data.index(0, offset+1)].decode("ascii", "replace")
                if name.startswith(PREFIXES):
                    names.add(name)
    return "".join(n+"\n" for n in sorted(names)).encode("ascii")


def add_art(copy, art):
    """Install a new ART image beside the existing odex in our private system copy."""
    if not copy.is_file() or copy.is_symlink() or copy.stat().st_nlink != 1:
        raise ValueError("Expected private image")
    copy = copy.resolve()
    target = "/system/system_ext/priv-app/Settings/oat/arm64/Settings.art"
    with tempfile.TemporaryDirectory(dir=copy.parent) as temp:
        def run(cmd):
            return subprocess.run(["debugfs", "-R", cmd, copy], cwd=temp,
                                  capture_output=True, check=True).stdout
        if run("stat " + target):
            raise ValueError("Unexpected preexisting ART image")
        label = b"u:object_r:system_file:s0\0"
        (Path(temp) / "label").write_bytes(label)
        shutil.copyfile(art, Path(temp) / "data")
        cmds = ["set_current_time @1798420000", f"write data {target}",
                f"sif {target} mode 0100644", f"sif {target} uid 0", f"sif {target} gid 0",
                f"ea_set -f label {target} security.selinux"]
        for field in ("atime", "mtime", "ctime", "crtime"):
            cmds.extend([f"sif {target} {field} @1798420000", f"sif {target} {field}_extra 0"])
        copy.chmod(0o600)
        try:
            subprocess.run(["debugfs", "-w", "-f", "-", copy], input=("\n".join(cmds)+"\n").encode(),
                           cwd=temp, capture_output=True, check=True)
        finally:
            copy.chmod(0o400)
        run(f"ea_get -f attrs {target} security.selinux")
        meta = run("stat " + target)
        if ((Path(temp) / "attrs").read_bytes() != label or run("cat " + target) != art.read_bytes()
                or b"Type: regular    Mode:  0644" not in meta or b"User:     0   Group:     0 " not in meta):
            raise ValueError("ART readback or permissions failed")
        subprocess.run(["e2fsck", "-fn", copy], check=True, capture_output=True)


def prepare(compiler, tree, apex, app, work, copy):
    apk = app / "Settings.apk"
    tool = compiler.with_name("profman")
    checked(tool, "b7d07c0f8e0e3d8ba923a6fefdd0b9bc08a8fdcad7bd28a6fb1e7676ff1c423f")
    tags = work / "start.txt"
    profile = work / "start.prof"
    tags.write_bytes(descriptors(apk))
    checked(tags, "e8a4ae7b936b0b1e1e1ba7829e60bb88d95ee490d7ba64c3cd9f817f71869c10")
    subprocess.run([tool, "--apk=" + str(apk), "--dex-location=/system/system_ext/priv-app/Settings/Settings.apk",
                    "--create-profile-from=" + str(tags), "--reference-profile-file=" + str(profile)], check=True)
    oat = work / "startoat"
    base["api"]["compile_app"](compiler, tree, apex, app / base["FILES"][1][0], apk, oat,
                               base["REL"], app_profile=profile)
    checked(oat / "Settings.art", "249c12de56595fde161f0a9e9dd09822058f13efe4f8317dac68b5d19ee3b77c")
    checked(oat / "Settings.odex", "f0206cb81e38d090d4865be8d0d5fd8173150979cebbacb5e5cdff76ddbbc623")
    checked(oat / "Settings.vdex", base["FILES"][2][1])
    base["im"]["update"](copy, "/system/" + base["REL"] + "/" + base["FILES"][1][0], "system_file",
                         base["FILES"][1][1], lambda _: (oat / "Settings.odex").read_bytes())
    add_art(copy, oat / "Settings.art")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("system", "aosp", "output"):
        parser.add_argument(name, type=Path)
    ns = parser.parse_args()
    base["stage"](ns.system.absolute(), ns.aosp.resolve(strict=True), ns.output.absolute(),
                  base["vm"]["SETTINGS_IMAGE"], prepare)
