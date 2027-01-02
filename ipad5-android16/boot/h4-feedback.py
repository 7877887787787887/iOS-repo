"""Rebuild the direct icon and header feedback experiment on a disposable VM image."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
motion = runpy.run_path(str(HERE / "h4-motion.py"))
press, base, check = motion["press"], motion["base"], motion["check"]
original = runpy.run_path(str(HERE / "derive-h4-motion-vm.py"))
SYSTEM = "7b258fa182a3f3d69c0103f08eac995b80aaebdc070154137a5ca0ba7cd5d27b"
GUEST = "515de5f160ec5ee03d780c34ad149ba105813478808ee733d8ae4702a649a5b2"
DEX = "abcf32d0c1dd0d9357acdb7c05c7a348c328ed4cdcb8183df6f43ce5824915b1"
HEADER = "f19732e256cec80da65d80e48d8386d475db503b163a954e900300a687f6f76c"
PINS = {ext: (motion["DOCK_PINS"][ext][1], pin) for ext, pin in {
    ".apk": "66d2cdae64d9971ee1ca730bca5afeba373d28d534fe54aee463f32d042128b5",
    ".odex": "8f8280052884176eb02d036977abbaf408685e5874821091aa107d81d434d3af",
    ".vdex": "dce886a861d101e9b2906ff12c54b7422c1f5bceb13edc92e7cae25def6b178b",
}.items()}


def header(text):
    text = press["press_header"](text)
    target = '        open(timeGroup, "com.android.deskclock");'
    listener = '        view.setOnClickListener(v -> {'
    launch = 'getContext().startActivity(launch);'
    check(all(text.count(t) == 1 for t in (target, listener, launch)), "Unexpected tablet controls")
    text = text.replace(target, """        GradientDrawable backdrop = new GradientDrawable();
        backdrop.setCornerRadius(dp(20));
        backdrop.setColor(new android.content.res.ColorStateList(
                new int[][] {{android.R.attr.state_pressed}, {android.R.attr.state_focused}, {}},
                new int[] {0x3cffffff, 0x22ffffff, 0x00000000}));
        timeGroup.setBackground(backdrop);
""" + target)
    text = text.replace(listener, """        view.setOnTouchListener((v, event) -> {
            if (event.getAction() == MotionEvent.ACTION_DOWN && v.isEnabled() && v.isClickable()) {
                v.setPressed(true);
            }
            return false;
        });
""" + listener)
    return text.replace(launch, """getContext().startActivity(launch,
                        android.app.ActivityOptions.makeCustomAnimation(getContext(), 0, 0).toBundle());""")


def feedback_dex(aosp, work, dex, *, timing_pin=None):
    check(hashlib.sha256(dex).hexdigest() == motion["DOCK_RESULT"], "Unexpected launcher")
    work.mkdir()
    (work / "input.dex").write_bytes(dex)
    java = aosp / "prebuilts/jdk/jdk21/linux-x86/bin/java"
    external = aosp / "prebuilts/cmdline-tools/tools/lib/external/com"
    libs = os.pathsep.join(str(external / name) for name in (
        "android/tools/smali/smali-dexlib2/3.0.3/smali-dexlib2-3.0.3.jar",
        "google/guava/guava/32.0.1-jre/guava-32.0.1-jre.jar",
        "google/guava/failureaccess/1.0.1/failureaccess-1.0.1.jar"))
    flags = ["--vm-timing"] if timing_pin is not None else []
    subprocess.run([java, "-Xmx1g", "-cp", libs, HERE / "LauncherFeedback.java", *flags], cwd=work, check=True)
    result = (work / "result.dex").read_bytes()
    check(hashlib.sha256(result).hexdigest() == (timing_pin if flags else DEX), "Unexpected feedback code")
    return result


def inventory(folder):
    return base["inventory"](folder, PINS)


def build(system, aosp, current, output):
    motion["inventory"](current, dock=True)

    def prepare(source, tmp, dest):
        check(base["digest"](source) == base["BASE"], "Unexpected original launcher")
        apk = current / source.name
        with zipfile.ZipFile(apk) as package:
            dex = feedback_dex(aosp, tmp / "feedback", package.read("classes.dex"))
        with zipfile.ZipFile(source) as package:
            widget = press["tablet"]["resources"](aosp, package, tmp, press=header)["classes2.dex"]
        check(hashlib.sha256(widget).hexdigest() == HEADER, "Unexpected header")
        base["repack"](aosp, apk, tmp, dest, {"classes.dex": dex, "classes2.dex": widget}, "testkey", base["CERT"])

    base["build_app"](system, aosp, output, base["REL"], prepare, inventory)


def rebind(image, guest):
    """Change the last image manifest in the 642 KVM ramdisk only."""
    check(base["digest"](image) == SYSTEM, "Wrong feedback system")
    check(guest.is_file() and not guest.is_symlink() and guest.stat().st_size < 32 << 20,
          "Expected a KVM ramdisk")
    data = guest.read_bytes()
    source = original["HISTORY"]
    original["check"](data, source.ramdisk)
    raw = gzip.decompress(data)
    prior = original["manifest"](source.vendor)
    check(raw.count(prior) == 1, "Missing stock manifest")
    manifest = prior.replace(original["SYSTEM"].encode(), SYSTEM.encode())
    entry = original["policy"]["entry"]
    extra = entry(1, "images.sha256", 0o100600, manifest) + entry(0, "TRAILER!!!", 0, b"")
    extra += bytes(-len(extra) % 512)
    tail = bytearray(gzip.compress(extra, 6, mtime=0))
    tail[9] = 3
    result = data + tail
    original["check"](result, GUEST)
    check(gzip.decompress(result) == raw + extra, "Unexpected initramfs changes")
    return result


def stage(system, bundle, dest):
    check(system.is_file() and not system.is_symlink() and system.stat().st_size == 1409286144,
          "Expected stock system image")
    files = inventory(bundle)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        image = Path(tmp) / "system.img"
        with system.open("rb") as src, image.open("xb") as out:
            shutil.copyfileobj(src, out, length=4 << 20)
        check(base["digest"](image) == original["SYSTEM"], "Unexpected system image")
        for path, (old, data) in files.items():
            motion["image_tools"]["replace"](image, path, old, data, b"object_r:system_file:s0", same_blocks=True)
        subprocess.run(["e2fsck", "-fn", image], check=True)
        check(base["digest"](image) == SYSTEM, "Unexpected VM system hash")
        os.link(image, dest)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for name, keys in (("build", ("system", "aosp", "current", "output")),
                       ("stage", ("system", "bundle", "output")),
                       ("rebind", ("system", "guest", "output"))):
        mode = modes.add_parser(name)
        for key in keys:
            mode.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.system.absolute(), args.aosp.absolute(), args.current.absolute(), args.output.absolute())
    elif args.mode == "rebind":
        data = rebind(args.system, args.guest)
        with args.output.open("xb") as f:
            f.write(data)
    else:
        stage(args.system.absolute(), args.bundle.absolute(), args.output.absolute())
