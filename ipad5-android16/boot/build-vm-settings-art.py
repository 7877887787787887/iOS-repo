"""Precompile only the guarded Android 16 Settings APK for the private H4 guest."""
import argparse
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

helpers = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))
check, digest = helpers["check"], helpers["digest"]


def build(compiler, system, payloads, reference, apk, output):
    check(digest(compiler) == "65bcf721ca8a4b7eea753f1110829d05cd79d00232d9df9a2abd308ae779ac96",
          "Expected the Android 16 host dex2oat64")
    check(digest(apk) == "ff7b3dc7d81286f29fac08a8899aa45f5a71a2357b6867f44c6cd4283329444a",
          "Expected guarded Settings")
    check(digest(reference) == helpers["SETTINGS_ART"]["odex"][0], "Expected original speed Settings.odex")
    header = reference.read_bytes()[:32768]
    bcp = header.split(b"bootclasspath\0")[1].split(b"\0")[0].decode()
    context = "PCL" + header.split(b"classpath\0PCL")[1].split(b"\0")[0].decode()
    context = re.sub(r"\*\d+", "", context)
    local = [p.lstrip("/") for p in bcp.split(":")]
    package = "/system/system_ext/priv-app/Settings/"
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        (work / "system").symlink_to(system)
        for jar in local:
            if jar.startswith("apex/"):
                matches = list(payloads.glob("*/javalib/" + Path(jar).name))
                check(len(matches) == 1, "Missing or ambiguous " + jar)
                (work / jar).parent.mkdir(parents=True, exist_ok=True)
                (work / jar).symlink_to(matches[0])
            check((work / jar).is_file(), "Missing " + jar)
        env = dict(os.environ, ANDROID_ROOT=str(work / "system"),
                   ANDROID_ART_ROOT=str(work / "apex/com.android.art"))
        args = [compiler, "--host", "-j4", "--runtime-arg", "-Xgc:CMC",
                "--android-root=" + env["ANDROID_ROOT"], "--runtime-arg", "-Xbootclasspath:" + ":".join(local),
                "--runtime-arg", "-Xbootclasspath-locations:" + bcp,
                "--boot-image=system/framework/boot.art:system/framework/boot-framework-adservices.art",
                "--instruction-set=arm64", "--instruction-set-variant=generic", "--instruction-set-features=default",
                "--dex-file=" + str(apk), "--dex-location=" + package + "Settings.apk", "--oat-file=Settings.odex",
                "--oat-location=" + package + "oat/arm64/Settings.odex", "--compiler-filter=speed",
                "--compilation-reason=prebuilt", "--class-loader-context=" + context.replace("/system/", "system/"),
                "--stored-class-loader-context=" + context, "--no-generate-debug-info", "--force-determinism",
                "--avoid-storing-invocation", "--copy-dex-files=false"]
        proc = subprocess.run(args, cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        check(not proc.returncode and b"imageless" not in proc.stdout and b" E dex2oat" not in proc.stdout,
              proc.stdout[-1500:].decode(errors="replace"))
        helpers["settings_art"](work)
        output.mkdir(mode=0o700)
        for ext in helpers["SETTINGS_ART"]:
            name = "Settings." + ext
            (work / name).rename(output / name)
        print("PASS verified Android 16 ARM64 Settings ART pair")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("compiler", "system", "payloads", "reference", "apk", "output"):
        parser.add_argument(name, type=Path)
    build(**{key: path.absolute() for key, path in vars(parser.parse_args()).items()})
