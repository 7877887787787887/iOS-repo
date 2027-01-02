"""Build a timing-only Launcher3 for disposable Android 16 Pi/KVM trials."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
feedback = runpy.run_path(str(HERE / "h4-feedback.py"))
base, motion = feedback["base"], feedback["motion"]
check, digest = base["check"], base["digest"]
vm = feedback["original"]
DEX = "24dcf794f47c693e415e7eb31849f6c9157fb5b1c54461fab8fd57b32b0c41a4"
HEADER = "96d62bf133aaa2fb2238bbaff17a8097886da0db11f7ccebc8da658cd3bdfba3"
SYSTEM = "714a03b9dd8cbf7d8b7205058b8d2ace7ead1aca1382995e7e3f26f5c18e6fe4"
PINS = {ext: (feedback["PINS"][ext][1], pin) for ext, pin in {
    ".apk": "5c8bc557dd18ead96c3a125ee30f5224daec67a8658ad6eec680c7ad820ce98a",
    ".odex": "2407a841e20e9b5786b85d22d40b20f57e551dd1815783616d6188621c62e37f",
    ".vdex": "71179506dcac011fa5905d26e4d717c5b72fea606bf5196981df2d50174e6652",
}.items()}


def header(text):
    text = feedback["header"](text)
    anchor = "    private int dp(int n)"
    press = "                v.setPressed(true);"
    check(text.count(anchor) == text.count(press) == 1, "Unexpected header press site")
    text = text.replace(press, "                tracePress(v, event);\n"+press)
    return text.replace(anchor, """    // One synthetic press, no coordinates or content. Defer logging until
    // the traversal returns so that logging does not hold up the first draw.
    public static void tracePress(View v, MotionEvent event) {
        final long delivered = System.nanoTime();
        final long down = event.getEventTimeNanos();
        final ViewTreeObserver tree = v.getViewTreeObserver();
        if (!tree.isAlive() || event.getActionMasked() != MotionEvent.ACTION_DOWN) return;
        tree.addOnPreDrawListener(new ViewTreeObserver.OnPreDrawListener() {
            @Override public boolean onPreDraw() {
                final long draw = System.nanoTime();
                tree.removeOnPreDrawListener(this);
                v.post(() -> android.util.Log.i("J72PressNs",
                        down + " " + delivered + " " + draw + " " + System.nanoTime()));
                return true;
            }
        });
    }

""" + anchor)


def inventory(folder):
    return base["inventory"](folder, PINS)


def build(system, aosp, dock, output):
    motion["inventory"](dock, dock=True)

    def prepare(source, tmp, dest):
        check(digest(source) == base["BASE"], "Unexpected original launcher")
        apk = dock / source.name
        with zipfile.ZipFile(apk) as package:
            dex = feedback["feedback_dex"](aosp, tmp / "feedback", package.read("classes.dex"), timing_pin=DEX)
        with zipfile.ZipFile(source) as package:
            widget = feedback["press"]["tablet"]["resources"](aosp, package, tmp, press=header)["classes2.dex"]
        check(hashlib.sha256(widget).hexdigest() == HEADER, "Unexpected timing header")
        base["repack"](aosp, apk, tmp, dest, {"classes.dex": dex, "classes2.dex": widget}, "testkey", base["CERT"])

    base["build_app"](system, aosp, output, base["REL"], prepare, inventory)


def stage(system, bundle, dest):
    stage_launcher(system, inventory(bundle), dest, SYSTEM)


def stage_launcher(system, files, dest, expected):
    check(system.is_file() and not system.is_symlink() and digest(system) == vm["GRID"].system,
          "Expected the pinned system keyboard build")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        image = Path(tmp) / "system.img"
        shutil.copyfile(system, image)
        for path, (old, data) in files.items():
            base["art"]["images"]["update"](image, path, "system_file", old, lambda _, data=data: data)
        subprocess.run(["e2fsck", "-fn", image], check=True)
        check(digest(image) == expected, "Unexpected VM trace system")
        os.link(image, dest)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for name, keys in (("build", ("system", "aosp", "dock", "output")),
                       ("stage", ("system", "bundle", "output"))):
        mode = modes.add_parser(name)
        for key in keys:
            mode.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.system, args.aosp, args.dock, args.output)
    else:
        stage(args.system, args.bundle, args.output)
