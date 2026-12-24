"""Add Android's platform BGRA format to the VM-only SwiftShader library."""
import os
from pathlib import Path
import shlex
import subprocess
import sys

out = Path(os.environ.get("OUT_DIR", "out-j72t"))
target = (out / "soong/.intermediates/external/swiftshader/src/vulkan.pastel"
          / "android_vendor_arm64_armv8-a_shared")
lib = target / "unstripped/vulkan.pastel.so"
source = Path("external/swiftshader/src/Vulkan/VkDeviceMemoryExternalAndroid.cpp")
obj = target / "obj" / source.with_suffix(".o")
stage = Path(sys.argv[1]).resolve()
stage.mkdir(mode=0o700, exist_ok=False)
src = stage / source.name
code = source.read_text()
# AHARDWAREBUFFER_FORMAT_* lacks the Android platform BGRA enum.
for anchor, extra in (
    ("case VK_FORMAT_R8G8B8A8_UNORM:",
     "case VK_FORMAT_B8G8R8A8_UNORM:\n\t\treturn HAL_PIXEL_FORMAT_BGRA_8888;"),
    ("case AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM:",
     "case HAL_PIXEL_FORMAT_BGRA_8888:\n\t\treturn VK_FORMAT_B8G8R8A8_UNORM;"),
):
    if code.count(anchor) != 1:
        raise RuntimeError("Unexpected SwiftShader hardware buffer mapping")
    code = code.replace(anchor, extra + "\n\t" + anchor)
src.write_text("#include <system/graphics.h>\n" + code)
so = stage / lib.name
new_obj = src.with_suffix(".o")
rsp = Path(str(lib) + ".rsp").read_text()
if rsp.split().count(str(obj)) != 1:
    raise RuntimeError("Unexpected SwiftShader linker inputs")
Path(str(so) + ".rsp").write_text(rsp.replace(str(obj), str(new_obj)))
commands = (Path(sys.argv[2]).read_text() if len(sys.argv) == 3 else
            subprocess.check_output([
                "prebuilts/build-tools/linux-x86/bin/ninja", "-f", out / "combined-j72t_ui.ninja",
                "-t", "commands", lib], text=True)).splitlines()
for old, new in [(obj, new_obj), (lib, so)]:
    cmd, = [c for c in commands if f" -o {old} " in c + " "]
    args = shlex.split(cmd.removeprefix("PWD=/proc/self/cwd ").replace(str(old), str(new)))
    if old == obj:
        index = args.index(str(source))
        args[index:index + 1] = ["-I" + str(source.parent), str(src)]
    else:
        args.append("-Wl,--thinlto-jobs=4")
    subprocess.run(args, check=True)
subprocess.run([Path(args[0]).with_name("llvm-strip"), "--strip-unneeded", so], check=True)
