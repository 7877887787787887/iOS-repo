"""Recompile the Android 16 low-memory detector without rewriting the AOSP tree."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

out = Path(os.environ.get("OUT_DIR", "out-j72t"))
soong = out / "soong"
base = soong / ".intermediates/frameworks/base/services"
source = Path("frameworks/base/services/core/jni/com_android_server_am_LowMemDetector.cpp")
static = base / "core/jni/libservices.core/android_arm64_armv8-a_static"
obj = static / "obj" / source.with_suffix(".o")
archive = static / "libservices.core.a"
library = base / "libandroid_servers/android_arm64_armv8-a_shared/unstripped/libandroid_servers.so"
patch = Path(__file__).resolve().parent / "boot/j72t-psi.patch"
ninja = "prebuilts/build-tools/linux-x86/bin/ninja"


def command(target, hint, temp):
    # Only parse the Soong shard that owns this target. Its index can change.
    shards = sorted(soong.glob("build.j72t_ui.[0-9]*.ninja"))
    preferred = soong / f"build.j72t_ui.{hint}.ninja"
    for shard in sorted(shards, key=lambda path: path != preferred):
        if subprocess.run(["grep", "-qF", str(target) + ":", shard],
                          env=dict(os.environ, LC_ALL="C")).returncode == 0:
            break
    else:
        raise ValueError(f"No build rule for {target}")
    partial = temp / "partial.ninja"
    with partial.open("wb") as f:
        with (out / "combined-j72t_ui.ninja").open("rb") as combined:
            for line in combined:
                if line.startswith(b"subninja "):
                    break
                f.write(line)
        with (soong / "build.j72t_ui.ninja").open("rb") as rules:
            for line in rules:
                if not line.startswith(b"subninja ") or line.strip() == b"subninja " + bytes(shard):
                    f.write(line)
    line, = subprocess.check_output([ninja, "-f", partial, "-t", "commands", "-s", target],
                                    text=True).splitlines()
    args = shlex.split(line.removeprefix("PWD=/proc/self/cwd "))
    if Path(args[0]).name != "clang++" or args[args.index("-o") + 1] != str(target):
        raise ValueError(f"Unexpected compiler invocation for {target}")
    return args


def build(stage, temp):
    compile_args = command(obj, 7, temp)
    link_args = command(library, 5, temp)
    tools = Path(compile_args[0]).parent
    modified = temp / source.relative_to("frameworks/base")
    modified.parent.mkdir(parents=True)
    shutil.copyfile(source, modified)
    subprocess.run(["git", "apply", patch], cwd=temp, check=True)
    output = temp / obj.name
    compile_args = [a.replace(str(obj), str(output)) for a in compile_args]
    i = compile_args.index(str(source))
    # Keep temporary directory names out of the linker's build ID.
    compile_args[i:i+1] = [f"-ffile-prefix-map={temp}=frameworks/base",
                           "-I" + str(source.parent), str(modified)]
    subprocess.run(compile_args, check=True)
    local = temp / archive.name
    shutil.copyfile(archive, local)
    ar = tools / "llvm-ar"
    if subprocess.check_output([ar, "t", local], text=True).splitlines().count(obj.name) != 1:
        raise ValueError("Missing or ambiguous LowMemDetector object")
    subprocess.run([ar, "r", local, output], check=True)
    target = temp / library.name
    rsp = Path(str(library) + ".rsp").read_text()
    if rsp.split().count(str(archive)) != 1 or "@" + str(library) + ".rsp" not in link_args:
        raise ValueError("Unexpected framework linker inputs")
    Path(str(target) + ".rsp").write_text(rsp.replace(str(archive), str(local)))
    subprocess.run([a.replace(str(library), str(target)) for a in link_args] +
                   ["-Wl,--thinlto-jobs=3"], check=True)
    subprocess.run([tools / "llvm-strip", "--strip-unneeded", target], check=True)
    original = out / "target/product/j72t-port/system/lib64" / library.name
    def abi(path):
        symbols = subprocess.check_output([tools / "llvm-nm", "-D", "--defined-only", path],
                                          text=True).splitlines()
        dynamic = subprocess.check_output(["readelf", "-dW", path], text=True).splitlines()
        return (sorted(tuple(s.split()[-2:]) for s in symbols),
                [s.split("[")[-1] for s in dynamic if "(NEEDED)" in s])
    if abi(original) != abi(target):
        raise ValueError("Exported symbols or library dependencies changed")
    headers = subprocess.check_output(["readelf", "-lW", target], text=True).splitlines()
    pages = [int(line.split()[-1], 16) for line in headers if line.lstrip().startswith("LOAD ")]
    if not pages or min(pages) < 16384:
        raise ValueError("Incorrect segment alignment")
    shutil.copyfile(target, stage / target.name)
    subprocess.run(["sha256sum", stage / target.name], check=True)


if __name__ == "__main__":
    destination = Path(sys.argv[1]).resolve()
    destination.mkdir(mode=0o700, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=destination) as work:
        build(destination, Path(work))
