"""Build the optional tablet home style for the pinned AOSP H4 VM."""
from pathlib import Path
import hashlib
import os
import runpy
import subprocess
import sys
import zipfile

here = Path(__file__).resolve().parent
base = runpy.run_path(str(here / "h4-launcher-shadow.py"))
check = base["check"]
art = base["art"]
NAME = base["NAME"]
REL = base["REL"]


def launcher_types(temp):
    # Compile-time signatures for the pinned AOSP classes. Never package the
    # stubs. The inherited behavior always comes from the original classes.dex.
    api = {
        "model.data.ItemInfo": """public int itemType;
            public android.os.UserHandle user;
            public native String getTargetPackage();""",
        "model.data.ItemInfoWithIcon extends ItemInfo": """public int runtimeStatusFlags;
            public native boolean isDisabled();""",
        "icons.FastBitmapDrawable": """public FastBitmapDrawable(android.graphics.Bitmap b) {}""",
        "BubbleTextView extends android.widget.TextView": """
            public BubbleTextView(android.content.Context c, android.util.AttributeSet s) {super(c,s);}
            public native void applyIconAndLabel(com.android.launcher3.model.data.ItemInfoWithIcon item);
            protected native void setIcon(com.android.launcher3.icons.FastBitmapDrawable icon);""",
        "views.DoubleShadowBubbleTextView extends com.android.launcher3.BubbleTextView": """
            public DoubleShadowBubbleTextView(android.content.Context c, android.util.AttributeSet s) {super(c,s);}""",
    }
    for decl, body in api.items():
        package, _, name = ("com.android.launcher3." + decl.split()[0]).rpartition(".")
        stub = temp / (name + ".java")
        stub.write_text(f"package {package}; public class {name}{decl[len(decl.split()[0]):]} {{{body}}}")
        yield stub


def icon_layouts(original):
    for filename in ("all_apps_icon", "all_apps_icon_twoline", "app_icon", "taskbar_app_icon"):
        path = f"res/layout/{filename}.xml"
        if filename.startswith("all_apps"):
            old = b"com.android.launcher3.BubbleTextView"
            new = b"org.j72t.home.DrawerApplicationBadge"
        else:
            old = b"com.android.launcher3.views.DoubleShadowBubbleTextView"
            new = b"org.j72t.home.WorkspaceApplicationIconWithDoubleShadow"
        data = original.read(path)
        # Keep every resource identifier, style and binary XML offset stable.
        check(len(old) == len(new) and data.count(old) == 1, "Unexpected icon layout")
        yield path, data.replace(old, new)


def resources(aosp, original, temp, *, pinch=False, press=None):
    src = here / "tablet-style"
    jdk = aosp / "prebuilts/jdk/jdk21/linux-x86/bin"
    sdk = aosp / "prebuilts/sdk/36/public/android.jar"
    tools = aosp / "prebuilts/sdk/tools/linux/bin"
    aapt = tools / "aapt2"
    classes = temp / "javac"
    classes.mkdir()
    def run(*args):
        subprocess.run(args, cwd=temp, check=True)
    stubs = temp / "api"
    stubs.mkdir()
    compile_java = [jdk / "javac", "-Xlint:-options", "-g:none", "-source", "8", "-target", "8",
                    "-bootclasspath", str(sdk) + ":" + str(tools / "core-lambda-stubs.jar")]
    run(*compile_java, "-d", stubs, *launcher_types(temp))
    sources = sorted(src.glob("*.java"))
    extra = {}
    if press:
        check(not pinch, "Cannot combine press and pinch variants")
        header = src / "TabletHeader.java"
        (temp / header.name).write_text(press(header.read_text()))
        sources[sources.index(header)] = temp / header.name
        nav = "res/drawable/taskbar_icon_click_feedback_roundrect.xml"
        (temp / nav).parent.mkdir(parents=True)
        (temp / nav).write_bytes((src / "feedback" / Path(nav).name).read_bytes())
    if pinch:
        sources.append(src / "diagnostic/PinchHeader.java")
    run(*compile_java, "-cp", stubs, "-d", classes, *sources)
    run(jdk / "java", "-cp", aosp / "prebuilts/r8/r8.jar", "com.android.tools.r8.D8",
        "--release", "--min-api", "36", "--lib", sdk, "--classpath", stubs, "--output", temp,
        *sorted(classes.rglob("*.class")))
    layout = "res/layout/search_container_workspace.xml"
    workspace = "res/xml/default_workspace_6x5.xml"
    profile = "res/xml/device_profiles.xml"
    normal = (aosp / "packages/apps/Launcher3" / workspace).read_text()
    shortcuts = (src / workspace).read_text().strip().removeprefix("<favorites>").removesuffix("</favorites>")
    check(normal.count("</favorites>") == 1 and shortcuts.count("<favorite ") == 4,
          "Unexpected default workspace")
    (temp / workspace).parent.mkdir(parents=True)
    (temp / workspace).write_text(normal.replace("</favorites>", shortcuts + "</favorites>"))
    (temp / layout).parent.mkdir(parents=True)
    widget = (src / layout).read_text()
    if pinch:
        widget = ('<org.j72t.home.PinchHeader xmlns:android="http://schemas.android.com/apk/res/android" '
                  'android:layout_width="match_parent" android:layout_height="match_parent">'
                  + widget + '</org.j72t.home.PinchHeader>')
    (temp / layout).write_text(widget)
    (temp / "AndroidManifest.xml").write_text('<manifest package="com.android.launcher3"/>')
    run(aapt, "compile", "--dir", "res", "-o", "resources.zip")
    run(aapt, "link", "-I", sdk, "--manifest", "AndroidManifest.xml",
        "--min-sdk-version", "36", "-o", "layouts.apk", "resources.zip")
    # The bound tablet grid has six columns and reserves three for search.
    # Change just the typed numSearchContainerColumns value on the 6x5 grid.
    data = original.read(profile)
    old = bytes.fromhex("35000000 ffffffff 08000010 03000000")
    check(hashlib.sha256(data).hexdigest() == "db4857784d1c3d28a9f74770b13a55bd7a5793fe4a99280792d085a80a64cfb0"
          and data.count(old) == 1, "Unexpected H4 tablet grid")
    with zipfile.ZipFile(temp / "layouts.apk") as linked:
        if press:
            extra[nav] = linked.read(nav)
        return {**extra, **dict(icon_layouts(original)), "classes2.dex": (temp / "classes.dex").read_bytes(),
                workspace: linked.read(workspace), layout: linked.read(layout),
                profile: data.replace(old, old[:-4] + bytes([6, 0, 0, 0]))}


STYLE = {
    ".apk": "2f4e33cfe7c1f7203790f3f716cefcf8c542461966e28f9de3fbdf24ffa61e57",
    ".odex": "c21218875642bf562a10107d83190b6b9047dbfa76a3763eb81273a55e2de3ef",
    ".vdex": "aea4355b68b40d82caf5f28a3901cba68b18afeaf47cfb507fd9b96f2c5b1446",
}
FILES = {ext: (base["FILES"][ext][0], pin) for ext, pin in STYLE.items()}
SYSTEM = "3f25b7569be3c37bb964a2d35329559a24385dbd8f2ccc649dbcc245f3adcf34"


CPU_FILES = {ext: (FILES[ext][0], pin) for ext, pin in {
    ".apk": "5ba6d601b011b953ada78074a9af7e9d807f2834a121d2d3a72a4156ad69c4cb",
    ".odex": "e8aa1dc9fc661118768e8f10ed8aa71f8b7e96472fdbf590182d0a2abce931ff",
    ".vdex": "ab7490c8d3afd4c806f6dfa02e795530d0f543a2e3568c2e2af9012d09d71d20",
}.items()}
CPU_SYSTEM = "e0e8b4044b179448cab6f5b6d47f55ad05f827d931775995b82596808839a215"


# Only the manifest differs from CPU_FILES. Their DEX and ART are identical.
CANVAS_FILES = dict(CPU_FILES, **{".apk": (FILES[".apk"][0],
    "6eaa6ff9723338233a75651154c65de0d711223bb84e35687322740edf6571fd")})
CANVAS_SYSTEM = "d65528d8f7b36626c5b4603c563676cd4aff5913bde998eb67f79d9ec69c3954"


PINCH_FILES = {ext: (FILES[ext][0], pin) for ext, pin in {
    ".apk": "fa1176f8a466c983b1cd9f755ee0a63196c419849bd98f63ec25e623b9bfd1b6",
    ".odex": "10272cbc25376a2ba62937dececebd0f4ac38343d92ac4325ab075094d50e926",
    ".vdex": "5292bfd667596d7614cce5ad7bb4d92692f8057b08e24277a7c592c8cd1f3b0b",
}.items()}
PINCH_SYSTEM = "4248e2c005d64f175af2aace681666cdc916b4b0e9f5a4d46383120145874f2b"


def pinch_inventory(folder):
    return base["inventory"](folder, PINCH_FILES)


def stage_pinch(image, folder):
    return base["stage"](image, folder, PINCH_FILES, PINCH_SYSTEM)


def canvas_inventory(folder):
    return base["inventory"](folder, CANVAS_FILES)


def stage_canvas(image, folder):
    return base["stage"](image, folder, CANVAS_FILES, CANVAS_SYSTEM)


def cpu_inventory(folder):
    return base["inventory"](folder, CPU_FILES)


def stage_cpu_icons(image, folder):
    return base["stage"](image, folder, CPU_FILES, CPU_SYSTEM)


def inventory(folder):
    return base["inventory"](folder, FILES)


def stage(image, folder):
    return base["stage"](image, folder, FILES, SYSTEM)


if __name__ == "__main__":
    os.umask(0o077)
    pinch = sys.argv[1:2] == ["--pinch"]
    canvas = pinch or sys.argv[1:2] == ["--canvas"]
    cpu = canvas or sys.argv[1:2] == ["--cpu-icons"]
    args = sys.argv[2:] if cpu else sys.argv[1:]
    if len(args) != 3:
        raise SystemExit("Expected [--cpu-icons | --canvas | --pinch] SYSTEM AOSP NEW_DIR")
    from functools import partial
    validate = pinch_inventory if pinch else canvas_inventory if canvas else cpu_inventory if cpu else inventory
    base["build"](*(Path(p).absolute() for p in args), style=partial(resources, pinch=pinch),
                  cpu_icons=cpu, canvas=canvas, validate=validate)
