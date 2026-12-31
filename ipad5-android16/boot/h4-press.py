"""Build Launcher3 touch feedback for the software Canvas variant only."""
import hashlib
from pathlib import Path
import runpy
import sys
import os
import zipfile

here = Path(__file__).resolve().parent
tablet = runpy.run_path(str(here / "h4-tablet-style.py"))
base = tablet["base"]
check = base["check"]
NAV = "res/drawable/taskbar_icon_click_feedback_roundrect.xml"


def press_header(text):
    # Only the search field uses a patterned ripple in our custom header.
    old = "search.setBackground(new RippleDrawable(android.content.res.ColorStateList.valueOf(0x284687ff), pill, null));"
    check(text.count(old) == 1, "Unexpected search field")
    return text.replace(old, """pill.setColor(new android.content.res.ColorStateList(
                new int[][] { {android.R.attr.state_pressed}, {android.R.attr.state_focused},
                              {android.R.attr.state_hovered}, {} },
                new int[] {0xffc9ddff, 0xffd9e9ff, 0xffedf4ff, 0xecffffff}));
        search.setBackground(pill);""")


def prepare(aosp, original, temp, dest):
    with zipfile.ZipFile(original) as apk:
        check(base["digest"](original) == base["BASE"], "Unexpected H4 launcher")
        check(hashlib.sha256(apk.read(NAV)).hexdigest() ==
              "bed85ea4d095cf0d3b0c26c773ad66a30dd202a663993ddf7b1cfef677a00b4c",
              "Unexpected navigation drawable")
        edits = tablet["resources"](aosp, apk, temp, press=press_header)
        edits["classes.dex"] = base["software_shadow"](apk.read("classes.dex"), dot=True)
        edits["AndroidManifest.xml"] = base["canvas_manifest"](apk.read("AndroidManifest.xml"))
    base["repack"](aosp, original, temp, dest, edits, "testkey", base["CERT"])


def build(system, aosp, output, validate):
    base["build_app"](system, aosp, output, base["REL"],
                      lambda *args: prepare(aosp, *args), validate)


PINS = {ext: (tablet["CANVAS_FILES"][ext][1], new) for ext, new in {
    ".apk": "34c0c8003ef1ba545f99618ba29db33e9102c245af89aedcc0d325776d62cff4",
    ".odex": "b39075fb2d5c349bc94aa40add8159a4dd6af8323b3741c07eaebaefefda7f50",
    ".vdex": "7a9cbe78e527d8cde0bd88d57c0d316567e4d6f0efc8fb841ebeeafc4f055b52",
}.items()}


def inventory(folder):
    return base["inventory"](folder, PINS)


def stage(image, folder):
    wake = runpy.run_path(str(here / "h4-audio-wake.py"))
    tablet["art"]["check_copy"](image, wake["READY_SYSTEM"])
    for path, (old, data) in inventory(folder).items():
        tablet["art"]["images"]["update"](image, path, "system_file", old, lambda _, data=data: data)
    updated = base["digest"](image)
    check(updated == "4cf028076912a42b744068890c02f8eb67b20e70c3b33ca3e9daae528f2ff387",
          "Unexpected Canvas press feedback image")
    print("VM software press feedback verified")
    return updated


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 4:
        raise SystemExit("Usage: h4-press.py SYSTEM AOSP NEW_DIR")
    build(*(Path(p).absolute() for p in sys.argv[1:]), inventory)
