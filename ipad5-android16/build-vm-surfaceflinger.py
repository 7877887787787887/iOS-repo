"""Rebuild a private ARM64 SurfaceFlinger for the BGRA VirtIO VM."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

out = Path(os.environ.get("OUT_DIR", "out-j72t"))
base = out / "soong/.intermediates"
target = base / "external/skia/libskia_renderengine/android_arm64_armv8-a_static_afdo-surfaceflinger"
source = Path("external/skia/src/gpu/ganesh/gl/AHardwareBufferGL.cpp")
obj = target / "obj" / source.with_suffix(".o")
archive = target / "libskia_renderengine.a"
exe = (base / "frameworks/native/services/surfaceflinger/surfaceflinger"
       / "android_arm64_armv8-a/unstripped/surfaceflinger")
stage = Path(sys.argv[1]).resolve()
stage.mkdir(mode=0o700, exist_ok=False)
commands = (Path(sys.argv[2]).read_text() if len(sys.argv) == 3 else
            subprocess.check_output([
                "prebuilts/build-tools/linux-x86/bin/ninja", "-f", out / "combined-j72t_ui.ninja",
                "-t", "commands", exe], text=True)).splitlines()


def command(old, new):
    cmd, = [c for c in commands if f" -o {old} " in c + " "]
    return shlex.split(cmd.removeprefix("PWD=/proc/self/cwd ").replace(str(old), str(new)))


# Match the frame's kBGRA_8888_SkColorType from AHardwareBufferUtils.cpp.
code = source.read_text()
anchor = "case AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM:"
if code.count(anchor) != 1 or "case AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM:" in code:
    raise RuntimeError("Unexpected Skia hardware buffer format table")
src = stage / source.name
src.write_text("#include <vndk/hardware_buffer.h>\n" + code.replace(anchor, """
        case AHARDWAREBUFFER_FORMAT_B8G8R8A8_UNORM:
            return GrBackendFormats::MakeGL(GR_GL_BGRA8, GR_GL_TEXTURE_EXTERNAL);
        """ + anchor))
args = command(obj, stage / obj.name)
index = args.index(str(source))
args[index:index + 1] = ["-I" + str(source.parent), str(src)]
subprocess.run(args, check=True)
ar = Path(args[0]).with_name("llvm-ar")
lib = stage / archive.name
shutil.copyfile(archive, lib)
if subprocess.check_output([ar, "t", lib], text=True).splitlines().count(obj.name) != 1:
    raise RuntimeError("Expected one GL hardware buffer object")
subprocess.run([ar, "r", lib, stage / obj.name], check=True)
binary = stage / exe.name
rsp = Path(str(exe) + ".rsp").read_text()
if rsp.split().count(str(archive)) != 1:
    raise RuntimeError("Unexpected SurfaceFlinger linker inputs")
Path(str(binary) + ".rsp").write_text(rsp.replace(str(archive), str(lib)))
args = command(exe, binary)
subprocess.run(args + ["-Wl,--thinlto-jobs=4"], check=True)
subprocess.run([ar.with_name("llvm-strip"), "--strip-unneeded", binary], check=True)
