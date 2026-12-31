"""Build Launcher3 touch feedback for the software Canvas variant only."""
import hashlib
from pathlib import Path
import runpy
import struct
import sys
import zlib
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


def immediate_taskbar(dex):
    # TaskbarLauncherStateController animates the whole bar. Its show
    # branch waits up to 250 ms, even after a virtual power-button wake.
    # Change only the const-wide/16 delay before Math.max and setStartDelay.
    check(hashlib.sha256(dex).hexdigest() ==
          "20d57814fa6f95dd7ff885f5f1fd795775799c6c56431c40751ea72bfcb1f263",
          "Unexpected Canvas launcher code")
    site = bytes.fromhex("71009b0800000b075301593ebc171601fa00bc7116070000714021dd87210b016e3020001602")
    check(dex[0x32f3bc:0x32f3e2] == site and dex.count(site) == 1, "Unexpected taskbar delay")
    data = bytearray(dex)
    data[0x32f3cc] = 0
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into("<I", data, 8, zlib.adler32(data[12:]))
    return bytes(data)


def prepare(aosp, original, temp, dest, *, immediate=False):
    with zipfile.ZipFile(original) as apk:
        check(base["digest"](original) == base["BASE"], "Unexpected H4 launcher")
        check(hashlib.sha256(apk.read(NAV)).hexdigest() ==
              "bed85ea4d095cf0d3b0c26c773ad66a30dd202a663993ddf7b1cfef677a00b4c",
              "Unexpected navigation drawable")
        edits = tablet["resources"](aosp, apk, temp, press=press_header)
        edits["classes.dex"] = base["software_shadow"](apk.read("classes.dex"), dot=True)
        if immediate:
            controller = (aosp / "packages/apps/Launcher3/quickstep/src/com/android/launcher3"
                          / "taskbar/TaskbarLauncherStateController.java")
            check(base["digest"](controller) ==
                  "8f1e8c180e5d684cd2e644007361bd6befd51fab410fdd42c1114fce8ac838b7",
                  "Unexpected taskbar controller")
            edits["classes.dex"] = immediate_taskbar(edits["classes.dex"])
        edits["AndroidManifest.xml"] = base["canvas_manifest"](apk.read("AndroidManifest.xml"))
    base["repack"](aosp, original, temp, dest, edits, "testkey", base["CERT"])


def build(system, aosp, output, validate, *, immediate=False):
    base["build_app"](system, aosp, output, base["REL"],
                      lambda *args: prepare(aosp, *args, immediate=immediate), validate)


PINS = {ext: (tablet["CANVAS_FILES"][ext][1], new) for ext, new in {
    ".apk": "34c0c8003ef1ba545f99618ba29db33e9102c245af89aedcc0d325776d62cff4",
    ".odex": "b39075fb2d5c349bc94aa40add8159a4dd6af8323b3741c07eaebaefefda7f50",
    ".vdex": "7a9cbe78e527d8cde0bd88d57c0d316567e4d6f0efc8fb841ebeeafc4f055b52",
}.items()}


IMMEDIATE = {ext: (PINS[ext][0], new) for ext, new in {
    ".apk": "add34445df1167c14b9bfda7cecfd63fe0fe75f3852d86b9b5fd47119d875efa",
    ".odex": "063b89e472307850c1293af6f4af5f85d6f54a807eccfb2eca385adc7cde7b17",
    ".vdex": "db7a4d0fea6d96edcf0aa36ee936bec2c76872608e8042bd20dbd0c59fb02743",
}.items()}


def inventory(folder, *, immediate=False):
    return base["inventory"](folder, IMMEDIATE if immediate else PINS)


def stage(image, folder, *, immediate=False):
    wake = runpy.run_path(str(here / "h4-audio-wake.py"))
    tablet["art"]["check_copy"](image, wake["READY_SYSTEM"])
    for path, (old, data) in inventory(folder, immediate=immediate).items():
        tablet["art"]["images"]["update"](image, path, "system_file", old, lambda _, data=data: data)
    updated = base["digest"](image)
    expected = ("93495d4d95d18b1d98845d45fe80cef889184fa489fb6fdc48a4363252e173d1" if immediate
                else "4cf028076912a42b744068890c02f8eb67b20e70c3b33ca3e9daae528f2ff387")
    check(updated == expected, "Unexpected Canvas press feedback image")
    if immediate:
        print("VM taskbar show delay removed")
    print("VM software press feedback verified")
    return updated


if __name__ == "__main__":
    os.umask(0o077)
    immediate = sys.argv[1:2] == ["--immediate-taskbar"]
    args = sys.argv[1 + int(immediate):]
    if len(args) != 3:
        raise SystemExit("Usage: h4-press.py [--immediate-taskbar] SYSTEM AOSP NEW_DIR")
    build(*(Path(p).absolute() for p in args), lambda f: inventory(f, immediate=immediate),
          immediate=immediate)
