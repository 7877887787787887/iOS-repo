"""Rebuild only the VM allocator from the existing, trusted AOSP build graph."""
import os
from pathlib import Path
import shlex
import subprocess
import sys

out = Path(os.environ.get("OUT_DIR", "out-j72t"))
target = out / "soong/.intermediates/external/minigbm/libminigbm_gralloc/android_vendor_arm64_armv8-a_shared"
source = Path("external/minigbm/cros_gralloc/cros_gralloc_driver.cc")
obj = target / "obj" / source.with_suffix(".o")
lib = target / "unstripped/libminigbm_gralloc.so"
stage = Path(sys.argv[1]).resolve()
stage.mkdir(mode=0o700, exist_ok=False)
code = source.read_text()
start = code.index("// Try render nodes...")
end = code.index("// Try card nodes...", start)
if "init_try_node(i, render_nodes_fmt)" not in code[start:end]:
    raise RuntimeError("Unexpected minigbm node selection")
# The 2D VirtIO backend uses MODE_CREATE_DUMB, unavailable on render nodes.
# Scope this change to the private VM library.
code = code[:start] + code[end:]
code = code.replace('char const *render_nodes_fmt = "%s/renderD%d";', '')
code = code.replace("uint32_t min_render_node = DRM_RENDER_NODE_START;", "")
code = code.replace("uint32_t max_render_node = (min_render_node + num_nodes);", "")
old = "drv_resolve_format_and_use_flags(drv_.get(), descriptor->drm_format, descriptor->use_flags,"
new = "drv_resolve_format_and_use_flags(drv_.get(), descriptor->drm_format, use_flags,"
if code.count(old) != 1:
    raise RuntimeError("Unexpected minigbm usage resolution")
# Preserve CPU access flags added above for the software renderer.
code = code.replace(old, new)
anchor = "drv = drv_create(fd);"
if code.count(anchor) != 1:
    raise RuntimeError("Unexpected minigbm DRM initialization")
# The first primary-node opener may become DRM master automatically.
# Leave modesetting to the composer, even if the allocator starts first.
code = code.replace(anchor, """if (drmIsMaster(fd) && drmDropMaster(fd) != 0) {
        close(fd);
        return nullptr;
    }
    drv = drv_create(fd);""")
src = stage / "vm.cc"
src.write_text(code)
so = stage / lib.name
rsp = Path(str(lib) + ".rsp").read_text()
if rsp.split().count(str(obj)) != 1:
    raise RuntimeError("Expected one allocator object in retained linker response file")
Path(str(so) + ".rsp").write_text(rsp.replace(str(obj), str(stage / "vm.o")))
commands = subprocess.check_output([
    "prebuilts/build-tools/linux-x86/bin/ninja", "-f", out / "combined-j72t_ui.ninja",
    "-t", "commands", lib], text=True).splitlines()
for original, replacement in [(obj, stage / "vm.o"), (lib, so)]:
    cmd, = [c for c in commands if f" -o {original} " in c + " "]
    args = shlex.split(cmd.removeprefix("PWD=/proc/self/cwd ").replace(str(original), str(replacement)))
    if original == obj:
        index = args.index(str(source))
        args[index:index + 1] = ["-I" + str(source.parent), str(src)]
    subprocess.run(args, check=True)
strip = Path(args[0]).with_name("llvm-strip")
subprocess.run([strip, "--strip-unneeded", so], check=True)
