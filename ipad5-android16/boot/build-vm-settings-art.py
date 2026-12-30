"""Precompile guarded Android 16 apps using their original ARM64 loader contexts."""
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
    check(digest(apk) == "ff7b3dc7d81286f29fac08a8899aa45f5a71a2357b6867f44c6cd4283329444a",
          "Expected guarded Settings")
    check(digest(reference) == helpers["SETTINGS_ART"]["odex"][0], "Expected original speed Settings.odex")
    compile_app(compiler, system, payloads, reference, apk, output, "system_ext/priv-app/Settings")
    helpers["settings_art"](output)
    print("PASS verified Android 16 ARM64 Settings ART pair")


def compile_app(compiler, system, payloads, reference, apk, output, relative):
    check(digest(compiler) == "65bcf721ca8a4b7eea753f1110829d05cd79d00232d9df9a2abd308ae779ac96",
          "Expected the Android 16 host dex2oat64")
    service = relative == "framework/services"
    check(service or re.fullmatch(r"(?:(?:product|system_ext)/)?(?:priv-)?app/[A-Za-z0-9]+", relative),
          "Unexpected precompiled app path")
    name = Path(relative).name
    header = reference.read_bytes()[:32768]
    bcp = header.split(b"bootclasspath\0")[1].split(b"\0")[0].decode()
    context = "PCL" + header.split(b"classpath\0PCL")[1].split(b"\0")[0].decode()
    context = re.sub(r"\*\d+", "", context)
    local = [p.lstrip("/") for p in bcp.split(":")]
    if service:
        check(digest(reference) == "8f6ea644042194a502c90cd3d9e76661ce04e04f33b806ad6dd342edfe0e22d1"
              and digest(apk) == "06b8a41c4f434e3ca99c2c4d7898dcd4f7929a4397eaeb06a2599a87d588513f"
              and digest(apk.with_suffix(".jar.prof")) == "9e5417f5f5031c7da905c48a7e8981c2f32e531ae10c4d0ab672eef1b7c48788",
              "Unexpected system server input")
    package = "/system/framework/" if service else "/system/" + relative + "/"
    location = package + name + (".jar" if service else ".apk")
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
                "--dex-file=" + str(apk), "--dex-location=" + location, "--oat-file=" + name + ".odex",
                "--oat-location=" + package + "oat/arm64/" + name + ".odex", "--compiler-filter=speed",
                "--compilation-reason=prebuilt", "--class-loader-context=" + context.replace("/system/", "system/"),
                "--stored-class-loader-context=" + context, "--no-generate-debug-info", "--force-determinism",
                "--avoid-storing-invocation", "--copy-dex-files=false"]
        if service:
            args.extend(["--app-image-file=services.art", "--image-format=lz4",
                         "--resolve-startup-const-strings=true", "--no-generate-mini-debug-info",
                         "--profile-file=" + str(apk.with_suffix(".jar.prof"))])
        proc = subprocess.run(args, cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        check(not proc.returncode and b"imageless" not in proc.stdout and b" E dex2oat" not in proc.stdout,
              proc.stdout[-1500:].decode(errors="replace"))
        if name == "Settings":
            helpers["settings_art"](work)
        else:
            new_header = (work / (name + ".odex")).read_bytes()[:32768]
            for field in (b"bootclasspath", b"bootclasspath-checksums", b"classpath"):
                key = b"\0" + field + b"\0"
                check(key in header and key in new_header and
                      header.split(key)[1].split(b"\0")[0] == new_header.split(key)[1].split(b"\0")[0],
                      "Changed ART context " + field.decode())
            check(b"\0compiler-filter\0speed\0" in new_header and
                  b"\0compilation-reason\0prebuilt\0" in new_header, "Expected prebuilt ARM64 speed code")
        output.mkdir(mode=0o700)
        for ext in (("odex", "vdex", "art") if service else ("odex", "vdex")):
            leaf = name + "." + ext
            (work / leaf).rename(output / leaf)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("compiler", "system", "payloads", "reference", "apk", "output"):
        parser.add_argument(name, type=Path)
    build(**{key: path.absolute() for key, path in vars(parser.parse_args()).items()})
