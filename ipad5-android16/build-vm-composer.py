"""Build a private VirtIO 2D composer using the existing J72t AOSP graph."""
import os
from pathlib import Path
import shlex
import subprocess
import sys

out = Path(os.environ.get("OUT_DIR", "out-j72t"))
name = "android.hardware.composer.hwc3-service.drm"
root = Path("external/drm_hwcomposer")
target = out / "soong/.intermediates" / root / name / "android_vendor_arm64_armv8-a"
exe = target / "unstripped" / name
stage = Path(sys.argv[1]).resolve()
stage.mkdir(mode=0o700, exist_ok=False)
commands = subprocess.check_output([
    "prebuilts/build-tools/linux-x86/bin/ninja", "-f", out / "combined-j72t_ui.ninja",
    "-t", "commands", exe], text=True).splitlines()


def command(old, new):
    cmd, = [c for c in commands if f" -o {old} " in c + " "]
    return shlex.split(cmd.removeprefix("PWD=/proc/self/cwd ").replace(str(old), str(new)))


def replace_once(code, before, after):
    if code.count(before) != 1:
        raise RuntimeError(f"Unexpected composer source or link inputs at {before!r}")
    return code.replace(before, after)


# The VM's sole primary plane supports XRGB8888. Request Android BGRA for
# the completed client target and ignore its alpha on the opaque primary.
# Never reinterpret RGBA as BGRA or discard alpha from individual layers.
manager = root / "backend/BackendManager.cpp"
client = root / "hwc3/ComposerClient.cpp"
backend = replace_once(manager.read_text(), '    "adbe",', '    "virtio_gpu",\n    "adbe",')
code = replace_once(client.read_text(), 'display->GetPipe().device->IsAdbe()) {',
                    '(display->GetPipe().device->IsAdbe() || '
                    'display->GetPipe().device->GetName() == "virtio_gpu")) {')
code = replace_once(code, '  client_layer.SetLayerProperties(properties.value());', '''
  if (!display->IsInHeadlessMode() && properties->slot_buffer &&
      properties->slot_buffer->bi &&
      display->GetPipe().device->GetName() == "virtio_gpu") {
    auto& format = properties->slot_buffer->bi->format;
    if (format == DRM_FORMAT_ARGB8888) {
      format = DRM_FORMAT_XRGB8888;
      ALOGI("VirtIO client target uses opaque XRGB8888 scanout");
    } else if (format != DRM_FORMAT_XRGB8888) {
      ALOGE("Unexpected VirtIO client target format 0x%x", format);
    }
  }
  client_layer.SetLayerProperties(properties.value());''')
rsp = Path(str(exe) + ".rsp").read_text()
for path, contents in [(manager, backend), (client, '#include <drm/drm_fourcc.h>\n' + code)]:
    obj = target / "obj" / path.with_suffix(".o")
    src = stage / path.name
    output = src.with_suffix(".o")
    src.write_text(contents)
    rsp = replace_once(rsp, str(obj), str(output))
    args = command(obj, output)
    index = args.index(str(path))
    args[index:index + 1] = ["-I" + str(path.parent), str(src)]
    subprocess.run(args, check=True)
binary = stage / name
Path(str(binary) + ".rsp").write_text(rsp)
args = command(exe, binary)
subprocess.run(args, check=True)
subprocess.run([Path(args[0]).with_name("llvm-strip"), "--strip-unneeded", binary], check=True)
