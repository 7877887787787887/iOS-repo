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


def compile_app(compiler, system, payloads, reference, apk, output, relative, *,
                wake=False, dropbox=False, timing=False, settings_variant=None, app_profile=None):
    check(digest(compiler) == "65bcf721ca8a4b7eea753f1110829d05cd79d00232d9df9a2abd308ae779ac96",
          "Expected the Android 16 host dex2oat64")
    service = relative == "framework/services"
    check(service or re.fullmatch(r"(?:(?:product|system_ext)/)?(?:priv-)?app/[A-Za-z0-9]+", relative),
          "Unexpected precompiled app path")
    name = Path(relative).name
    if timing:
        check(settings_variant is None, "Ambiguous Settings experiment")
        settings_variant = "timing"
    if app_profile is not None:
        check(not (settings_variant or wake or dropbox) and relative == "system_ext/priv-app/Settings"
              and digest(reference) == "8f28c7d631a788ee3c3a093970fd3e509f092b6478276153a11929c072d7cda4"
              and digest(apk) == "9abb0d38bfae9ec4317ea15dd569113ebb0bdeccf50220b2650d0650335a8130"
              and digest(app_profile) == "fa615620b2f4a8d6fc2c6ab9110cd3bded73a9bbcba66db1cea87f1b4604a2fe",
              "Unexpected Settings startup profile")
    if settings_variant is not None:
        expected = {
            "timing": "d7a47c8759d3cdca093ba0f55fa7b6123c76107cbeaa8319ca74ee32e72de792",
            "views": "5554390350071f29e75992ad6f7a752ff03f31fd8dbd6c00a0dd481c2ae3cd5c",
            "layout": "1d8bd8f2bf2e8a712695cd2793dcc6b4b35472875cbdc316f87daae912844696",
            "pointer": "333191ec2e0ef8382ba551dfd7fa05cbebdc5b8adcc41139e8812d8739f30f5c",
        }[settings_variant]
        check(relative == "system_ext/priv-app/Settings"
              and digest(reference) == "8f28c7d631a788ee3c3a093970fd3e509f092b6478276153a11929c072d7cda4"
              and digest(apk) == expected,
              "Unexpected experimental Settings package")
    header = reference.read_bytes()[:32768]
    bcp = header.split(b"bootclasspath\0")[1].split(b"\0")[0].decode()
    context = "PCL" + header.split(b"classpath\0PCL")[1].split(b"\0")[0].decode()
    context = re.sub(r"\*\d+", "", context)
    local = [p.lstrip("/") for p in bcp.split(":")]
    check(not wake or service, "Wake-lock change requires the H4 services jar")
    check(not dropbox or wake, "DropBox guard requires the wake variant")
    filter_name = "speed-profile" if wake else "speed"
    if service:
        jar = ("277623c4138d9ced216656ba0cde449a87f668c9c81ab8d403b2587e5e4ac8cb" if wake
               else "06b8a41c4f434e3ca99c2c4d7898dcd4f7929a4397eaeb06a2599a87d588513f")
        profile = ("4cec6c847d7438e6af3d850e7b77c0082db3b43bfc5e078f71c789e1fa4107bb" if wake
                   else "9e5417f5f5031c7da905c48a7e8981c2f32e531ae10c4d0ab672eef1b7c48788")
        if dropbox:
            jar = "72889305fafa1d8ec3946d8c11fd25c79cc026d845db9e684bbe528a382d74cf"
            profile = "854ced2c5610af380aad725e29a4dfde760ec1ccb948b060bde1ab39b7a5b04b"
        check(digest(reference) == "8f6ea644042194a502c90cd3d9e76661ce04e04f33b806ad6dd342edfe0e22d1"
              and digest(apk) == jar and digest(apk.with_suffix(".jar.prof")) == profile,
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
                "--oat-location=" + package + "oat/arm64/" + name + ".odex", "--compiler-filter=" + filter_name,
                "--compilation-reason=prebuilt", "--class-loader-context=" + context.replace("/system/", "system/"),
                "--stored-class-loader-context=" + context, "--no-generate-debug-info", "--force-determinism",
                "--avoid-storing-invocation", "--copy-dex-files=false"]
        if service:
            args.extend(["--app-image-file=services.art", "--image-format=lz4",
                         "--resolve-startup-const-strings=true", "--no-generate-mini-debug-info",
                         "--profile-file=" + str(apk.with_suffix(".jar.prof"))])
        if app_profile is not None:
            args.extend(["--app-image-file=Settings.art", "--image-format=lz4",
                         "--resolve-startup-const-strings=true", "--profile-file=" + str(app_profile.resolve())])
        proc = subprocess.run(args, cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        check(not proc.returncode and b"imageless" not in proc.stdout and b" E dex2oat" not in proc.stdout,
              proc.stdout[-1500:].decode(errors="replace"))
        if name == "Settings" and settings_variant is None and app_profile is None:
            helpers["settings_art"](work)
        else:
            new_header = (work / (name + ".odex")).read_bytes()[:32768]
            for field in (b"bootclasspath", b"bootclasspath-checksums", b"classpath"):
                key = b"\0" + field + b"\0"
                check(key in header and key in new_header and
                      header.split(key)[1].split(b"\0")[0] == new_header.split(key)[1].split(b"\0")[0],
                      "Changed ART context " + field.decode())
            check(b"\0compiler-filter\0" + filter_name.encode() + b"\0" in new_header and
                  b"\0compilation-reason\0prebuilt\0" in new_header, "Expected prebuilt ARM64 speed code")
        output.mkdir(mode=0o700)
        for ext in (("odex", "vdex", "art") if service or app_profile is not None else ("odex", "vdex")):
            leaf = name + "." + ext
            (work / leaf).rename(output / leaf)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("compiler", "system", "payloads", "reference", "apk", "output"):
        parser.add_argument(name, type=Path)
    build(**{key: path.absolute() for key, path in vars(parser.parse_args()).items()})
