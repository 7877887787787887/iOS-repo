"""Native-size workspace background for a disposable launcher timing VM."""
import argparse
from pathlib import Path
import hashlib
import os
import runpy
import zipfile

trace = runpy.run_path(str(Path(__file__).resolve().parent / "h4-launch-trace.py"))
base, feedback = trace["base"], trace["feedback"]
check, digest = trace["check"], trace["digest"]


WIDGET = "bce6d4658a0dbd617df76323b9563e82d5f46e913a4e602ed79fea82473bb9f3"
PINS = {ext: (trace["PINS"][ext][0], pin) for ext, pin in {
    ".apk": "dbf7a17dd93d0967c839ce7cd7c91726f59e951608c4e45ccbd04d052ace84e3",
    ".odex": "891f4216a9188a900ba4dd56ad3656bb40f7c82906e5df48cab6b18184a250fd",
    ".vdex": "e711a93162cffb5d17ce0ccd84aa948c3e245a860172fc0cf4c5a87c53893f20",
}.items()}


PLAIN_WIDGET = "58fc815c6fba3094adc21b79cc4fa9ab3798bd14df7e5e5d0af3a01d7a90392a"
PLAIN_PINS = {ext: (feedback["PINS"][ext][1], pin) for ext, pin in {
    ".apk": "8873ccca15d109d8a971aab9ef96de5b16a0d92ddb48d2da838b3969e2c2b595",
    ".odex": "c2ca4addee277b2874d984e7fc28e4d4ef30addd2d8ed28de3ddb648c8e15dea",
    ".vdex": "882f95e8bfbf59e6457c742e18d76e7c5e9c0facbe9ee4271f9e5f80e496fd7c",
}.items()}


def inventory(folder, *, plain=False):
    return base["inventory"](folder, PLAIN_PINS if plain else PINS)


def native_art(source, *, plain=False):
    """Resize the original artwork once at the J72t workspace size."""
    text = (feedback if plain else trace)["header"](source)
    before = "            if (art != null && art.getHeight() == h) return;"
    after = "            c.drawRect(0,905,1000,1300,p);"
    check(text.count(before) == text.count(after) == 1, "Unexpected artwork bounds")
    text = text.replace(before, """            // Keep the existing 768-wide fallback for oversized or unusual layouts.
            boolean panel = b.width() == 1536 && b.height() <= 2048;
            int width = panel ? b.width() : 768;
            int height = panel ? b.height() : h;
            if (art != null && art.getWidth() == width && art.getHeight() == height) return;""")
    return text.replace(after, after + """
            if (panel) {
                // Same filtered source and transparent gradient. Release the
                // low-resolution reference after creating the scaled image.
                c.setBitmap(null);
                art = Bitmap.createScaledBitmap(art, width, height, true);
            }""")


def build(system, aosp, bundle, output, *, plain=False):
    (feedback if plain else trace)["inventory"](bundle)
    pin = PLAIN_WIDGET if plain else WIDGET

    def prepare(source, tmp, dest):
        check(digest(source) == base["BASE"], "Unexpected original launcher")
        apk = bundle / source.name
        with zipfile.ZipFile(source) as package:
            resources = feedback["press"]["tablet"]["resources"]
            widget = resources(aosp, package, tmp, press=lambda s: native_art(s, plain=plain))["classes2.dex"]
        check(hashlib.sha256(widget).hexdigest() == pin, "Unexpected scaled launcher header")
        base["repack"](aosp, apk, tmp, dest, {"classes2.dex": widget}, "testkey", base["CERT"])

    base["build_app"](system, aosp, output, base["REL"], prepare, lambda root: inventory(root, plain=plain))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plain", action="store_true", help="Use 646 without VM timing hooks")
    for key in ("system104", "aosp", "launcher", "system651", "output"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    args.output.mkdir(mode=0o700)
    folder = args.output.resolve() / "launcher"
    build(args.system104, args.aosp, args.launcher, folder, plain=args.plain)
    trace["stage_launcher"](args.system651, inventory(folder, plain=args.plain), args.output / "system.img",
                            trace["vm"]["PLAIN" if args.plain else "WALL"].target_system)
