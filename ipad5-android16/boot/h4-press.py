"""Build Launcher3 touch feedback for the software Canvas variant only."""
import argparse
import hashlib
from pathlib import Path
import runpy
import subprocess
import struct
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


def instant_search(dex):
    """Use Launcher3's existing zero-duration transition for the search grid."""
    check(hashlib.sha256(dex).hexdigest() ==
          "20d57814fa6f95dd7ff885f5f1fd795775799c6c56431c40751ea72bfcb1f263",
          "Unexpected Canvas launcher code")
    # ActivityAllAppsContainerView.animateToSearchState(boolean) delegates to
    # the (boolean, long) overload. Only change the default 300 ms argument.
    site = bytes.fromhex("1600 2c01 6e40 a55b 3210 0e00")
    check(dex[0x2a0af4:0x2a0b00] == site and dex.count(site) == 1,
          "Unexpected search transition")
    data = bytearray(dex)
    struct.pack_into("<H", data, 0x2a0af6, 0)
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into("<I", data, 8, zlib.adler32(data[12:]))
    return bytes(data)


def current_query(aosp, temp, dex):
    """Compile the changed callback against API 36 and keep the real Launcher3 class."""
    work = temp / "query"
    work.mkdir()
    src = Path("src/com/android/launcher3/allapps")
    for rel, fingerprint in [
        (src / "ActivityAllAppsContainerView.java",
         "bc28651127eee721bd63497a2b3f570b58b10b62069c8f60893946bc4ab96297"),
        (src / "search/AppsSearchContainerLayout.java",
         "8e26b73de6c6f54a67ba4dbe291193757d6a1e9503919920e5cddcc955cc4ec0"),
    ]:
        original = aosp / "packages/apps/Launcher3" / rel
        check(base["digest"](original) == fingerprint, "Unexpected search callback sources")
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_bytes(original.read_bytes())
    subprocess.run(["patch", "-s", "--batch", "--fuzz=0", "-p1"], check=True, cwd=work,
                   input=(here / "launcher3-j72t-search.patch").read_bytes())
    source = (work / src / "search/AppsSearchContainerLayout.java").read_text()
    start = source.index("    public void onSearchResult(")
    method = source[start:source.index("\n    }", start) + 6]
    check("TextUtils.equals(query, getText())" in method, "Missing query comparison")
    # The adapter's generic element type is erased. Only the callback's code
    # is used in the guest. Compile against the real Android EditText API.
    (work / "AppsSearchContainerLayout.java").write_text("""
package com.android.launcher3.allapps.search;
import java.util.ArrayList;
import com.android.launcher3.allapps.ActivityAllAppsContainerView;
public class AppsSearchContainerLayout extends android.widget.EditText {
    public AppsSearchContainerLayout(android.content.Context c) { super(c); }
    private ActivityAllAppsContainerView mAppsView;
""" + method.replace("<AdapterItem>", "") + "\n}\n")
    (work / "ActivityAllAppsContainerView.java").write_text("""
package com.android.launcher3.allapps;
public abstract class ActivityAllAppsContainerView {
    public abstract void setSearchResults(java.util.ArrayList items);
}
""")
    (work / "input.dex").write_bytes(dex)
    jdk = aosp / "prebuilts/jdk/jdk21/linux-x86/bin"
    sdk = aosp / "prebuilts/sdk/36/public/android.jar"
    external = aosp / "prebuilts/cmdline-tools/tools/lib/external/com"
    libs = os.pathsep.join(str(external / n) for n in (
        "android/tools/smali/smali-dexlib2/3.0.3/smali-dexlib2-3.0.3.jar",
        "google/guava/guava/32.0.1-jre/guava-32.0.1-jre.jar",
        "google/guava/failureaccess/1.0.1/failureaccess-1.0.1.jar"))
    def run(*args):
        subprocess.run(args, cwd=work, check=True)
    run(jdk / "javac", "-Xlint:-options", "-g:none", "-source", "8", "-target", "8",
        "-bootclasspath", sdk, "-d", "api", "ActivityAllAppsContainerView.java",
        "AppsSearchContainerLayout.java")
    run(jdk / "java", "-cp", aosp / "prebuilts/r8/r8.jar", "com.android.tools.r8.D8",
        "--release", "--min-api", "36", "--lib", sdk, "--classpath", "api", "--output", ".",
        "api/com/android/launcher3/allapps/search/AppsSearchContainerLayout.class")
    run(jdk / "java", "-Xmx1g", "-cp", libs, here / "LauncherSearch.java")
    return (work / "result.dex").read_bytes()


def prepare(aosp, original, temp, dest, *, immediate=False, search=False, guard=False):
    check(not guard or search, "Current-query handling requires the search variant")
    check(not (immediate and search), "Select a single Launcher3 experiment")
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
        if search:
            controller = (aosp / "packages/apps/Launcher3/src/com/android/launcher3"
                          / "allapps/ActivityAllAppsContainerView.java")
            check(base["digest"](controller) ==
                  "bc28651127eee721bd63497a2b3f570b58b10b62069c8f60893946bc4ab96297",
                  "Unexpected Launcher3 app drawer")
            edits["classes.dex"] = instant_search(edits["classes.dex"])
            if guard:
                edits["classes.dex"] = current_query(aosp, temp, edits["classes.dex"])
        edits["AndroidManifest.xml"] = base["canvas_manifest"](apk.read("AndroidManifest.xml"))
    base["repack"](aosp, original, temp, dest, edits, "testkey", base["CERT"])


def build(system, aosp, output, validate, *, immediate=False, search=False, guard=False):
    base["build_app"](system, aosp, output, base["REL"],
                      lambda *args: prepare(aosp, *args, immediate=immediate, search=search,
                                            guard=guard), validate)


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


SEARCH = {ext: (PINS[ext][1], new) for ext, new in {
    ".apk": "29580b6ca7df2cf0e296462ecbd5b951d22d68eed8f902b0fadaaef355ea920c",
    ".odex": "c79ff714f76a4cdc530911a12b2a8ba89eb55ed65d32e55c005f8a7abd7a39a0",
    ".vdex": "f52d7760d63a4cb73f2fa4801407848313ef8464e275f13c481e4b2bc89449b7",
}.items()}


CURRENT = {ext: (PINS[ext][1], new) for ext, new in {
    ".apk": "d1d86675f9eb9ae2b82aa01100435e6350dd7ac74e16957b5dd960e9734d890a",
    ".odex": "0e79f3fc622b1e138064129c8fe4ea2367be17cb2f2f405eef904c1547af5eb0",
    ".vdex": "46246ab6273be00fd85f5e8b1d9fe2e452e529ff27312cc67b0234452f7d1107",
}.items()}


def inventory(folder, *, immediate=False, search=False, guard=False):
    check(not (immediate and search), "Select a single Launcher3 experiment")
    check(not guard or search, "Current-query handling requires the search variant")
    if search:
        return base["inventory"](folder, CURRENT if guard else SEARCH)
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
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--immediate-taskbar", action="store_true")
    mode.add_argument("--instant-search", action="store_true", help="Only remove the search grid fade")
    mode.add_argument("--current-search", action="store_true",
                      help="Remove the search grid fade and discard stale queries")
    for name in ("system", "aosp", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    options = dict(immediate=args.immediate_taskbar,
                   search=args.instant_search or args.current_search, guard=args.current_search)
    build(args.system.absolute(), args.aosp.absolute(), args.output.absolute(),
          lambda f: inventory(f, **options), **options)
