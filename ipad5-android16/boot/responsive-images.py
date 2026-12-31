"""Create bounded edits in private, verified ext4 copies for the J72t trial."""
import hashlib
from pathlib import Path
import subprocess
import tempfile


SYSTEM = "5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae"
PRODUCT = "3d05584710298cbb3cc89255e762413882fa0c3cc9c969779bd8d2cd3847aba5"
BACK = b"persist.wm.debug.predictive_back=0\n"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for buf in iter(lambda: f.read(4 << 20), b""):
            h.update(buf)
        return h.hexdigest()


def update(image, path, label, pin, transform, remove=(), *, mode="0644"):
    """Only called on a scratch image, never on a source or block device."""
    check(image.is_file() and not image.is_symlink() and image.stat().st_nlink == 1,
          "Expected a private regular image")
    executable = (path, label) in (
        ("/system/bin/surfaceflinger", "surfaceflinger_exec"),
        ("/bin/hw/android.hardware.composer.hwc3-service.drm", "hal_graphics_composer_default_exec"),
        ("/bin/hw/android.hardware.graphics.allocator-service.minigbm", "hal_graphics_allocator_default_exec"),
    )
    check(mode == "0755" if executable else mode in ("0644", "0600"), "Unexpected file mode")
    gid = 2000 if executable else 0
    image = image.resolve()
    with tempfile.TemporaryDirectory(dir=image.parent) as tmp:
        def cmd(*args, data=None):
            return subprocess.run(args, input=data, cwd=tmp, check=True, capture_output=True).stdout

        def read():
            return cmd("debugfs", "-R", "cat " + path, image)

        def verify_attrs(name):
            cmd("debugfs", "-R", f"ea_get -f {name} {path} security.selinux", image)
            check((Path(tmp) / name).read_bytes() == f"u:object_r:{label}:s0\0".encode(),
                  "Unexpected label")
            stat = cmd("debugfs", "-R", "stat " + path, image)
            check(f"Type: regular    Mode:  {mode}".encode() in stat and f"User:     0   Group:  {gid:4d} ".encode() in stat,
                  "Unexpected file permissions")

        src = read()
        check(hashlib.sha256(src).hexdigest() == pin, "Unexpected file to replace")
        verify_attrs("attr")
        data = transform(src)
        (Path(tmp) / "content").write_bytes(data)
        lines = ["set_current_time @1798420000", *(f"rm {item}" for item in remove),
                 f"rm {path}", f"write content {path}",
                 f"sif {path} mode 010{mode}", f"sif {path} uid 0", f"sif {path} gid {gid}",
                 f"ea_set -f attr {path} security.selinux"]
        for field in ("atime", "mtime", "ctime", "crtime"):
            lines.extend([f"sif {path} {field} @1798420000", f"sif {path} {field}_extra 0"])
        image.chmod(0o600)
        try:
            cmd("debugfs", "-w", "-f", "-", image, data=("\n".join(lines) + "\n").encode())
        finally:
            image.chmod(0o400)
        check(read() == data, "Image readback failed")
        verify_attrs("readback")
        for item in remove:
            check(not cmd("debugfs", "-R", "stat " + item, image), "Unexpected precompiled file")
        cmd("e2fsck", "-fn", image)


READY_SYSTEM = "3c384513b00500424c0ac21b5a2a78e03db0d2c05bf8a76b0ddb0ae1e13a1076"
READY_VENDOR = "bfa87c5c9b349a42725480148fbb64a24789a71bb5cd5c2db5998e54938b7a45"


def regular_back(image):
    # The vendor_init property domain cannot set persist.wm.debug.*.
    def edit(src):
        check(src.endswith(b"\n") and BACK.split(b"=")[0] not in src, "Unexpected Back setting")
        return src + BACK

    update(image, "/product/etc/build.prop", "system_file", PRODUCT, edit)
    check(digest(image) == READY_SYSTEM, "Unexpected system build, check debugfs version")
    return READY_SYSTEM


XRGB = "b08b039adb67ec17082dc88ae8640cdb11ac550eb67e8cf55c7fd07880af7a31"
ORIGINAL = "116fd2bed39610a6566c0b524a5d1cb493c36d7d6f39715337e1bb4a29003192"
TOUCH = "4334d52f166ea1cda67f742d1cf88b0902a859bb1b93e191224fef3565c73f60"


def rendering(props):
    old = b"debug.renderengine.backend=skiavkthreaded\n"
    check(props.count(old) == 1 and b"debug.hwui.renderer=" not in props
          and b"service.sf.prime_shader_cache=" not in props, "Conflicting renderer")
    return props.replace(old, b"debug.renderengine.backend=skiaglthreaded\n"
                         b"debug.hwui.renderer=skiagl\nservice.sf.prime_shader_cache=0\n")


def early_gl(props, *, cache_layers=False):
    check(hashlib.sha256(props).hexdigest() == "8222f749328efe1d9d4bcbc4968e72aded8d79293f798d5319925e6a95acb2e8",
          "Early GL preload requires the H4 GL profile")
    result = props + b"debug.hwui.early_preload_gl_context=true\n"
    check(hashlib.sha256(result).hexdigest() == "9a4f4c7ee7dee61f88ce2c00f0f4b6b0df91033bd99c1dbbacba932d048a01fe",
          "Unexpected GL preload properties")
    if cache_layers:
        result += b"debug.sf.enable_layer_caching=true\n"
        check(hashlib.sha256(result).hexdigest() == "8b8c96efcdba6c19e8758b37261e3f3e5d002648af6d72f08708f57a9ca0b9d9",
              "Unexpected layer cache properties")
    return result


def vm_sf_trace_off(image):
    # A userdebug build normally records every compositor transaction.
    # Change only this developer option, and only on the bound RAM copy.
    root = Path.cwd()
    check(root.parent == Path("/dev/shm") and root.name.startswith("j72t-staged-")
          and image.name == "system.img" and image.resolve(strict=True).parent.parent == root / "fs"
          and image.is_file() and not image.is_symlink() and image.stat().st_nlink == 1
          and digest(image) == "65f9956e2abb3115c7c4b9b95f9e715f8208dd1bc3b1522aaf0e567104bc2f91",
          "Expected a private bound H4 system copy")
    update(image, "/system/build.prop", "system_file",
           "9a4f4c7ee7dee61f88ce2c00f0f4b6b0df91033bd99c1dbbacba932d048a01fe",
           lambda p: p + b"debug.sf.enable_transaction_tracing=false\n", mode="0600")
    updated = digest(image)
    check(updated == "c7ee7504fc5feea98eea78e6821f461244c1d68dbeab097ba89105451802b380",
          "Unexpected H4 transaction tracing image")
    return updated


def panel_properties(image, *, direct_vk=False, preload=False, cache_layers=False):
    # Use the same SurfaceFlinger and HWUI defaults as the S8003 service pair.
    check(image.resolve().parent.parent == Path.cwd() / "fs" and Path.cwd().parent == Path("/dev/shm")
          and Path.cwd().name.startswith("j72t-staged-"), "Only edit disposable VM copies")

    def apply(data):
        out = rendering(data)
        check(hashlib.sha256(out).hexdigest() == "8222f749328efe1d9d4bcbc4968e72aded8d79293f798d5319925e6a95acb2e8",
              "H4 system properties differ")
        if preload:
            check(not direct_vk, "GL preload conflicts with direct Vulkan")
            return early_gl(out, cache_layers=cache_layers)
        if direct_vk:
            out = out.replace(b"debug.hwui.renderer=skiagl\n", b"debug.hwui.renderer=skiavk\n")
            check(hashlib.sha256(out).hexdigest() == "2f95ac4e04e945b9873f501ac43a3fb07c0edf3cc957334d26aad0dd06245eeb",
                  "Unexpected HWUI configuration")
        return out

    update(image, "/system/build.prop", "system_file",
           "78844e728ff186afed30efaa9d81f4e55d6081698b9b41ffbbfe678471e7bb45", apply, mode="0600")
    return digest(image)


SETTINGS_ART = {
    "odex": ("8f28c7d631a788ee3c3a093970fd3e509f092b6478276153a11929c072d7cda4",
             "ed44dee3a1370b5ba590f57045f7c5d40aec6f2e6926757e0a90ebfda8e838b3"),
    "vdex": ("941e19e51e8d2b547cc7ad1939b9149b1078e334c622450562815f0a7778e19a",
             "df3755eee826f3e224ace67375fcaf1c0bc6dd9f3e23aa70af4cb30ad50b56f2"),
}


def settings_art(directory):
    result = {}
    for ext, (_, pin) in SETTINGS_ART.items():
        file = directory / ("Settings." + ext)
        check(file.is_file() and not file.is_symlink(), "Missing Settings ART file")
        data = file.read_bytes()
        check(hashlib.sha256(data).hexdigest() == pin, "Unexpected Settings ART file")
        result[ext] = data
    return result


def vm_settings(image, apk, *, compiled=None):
    check(image.resolve().parent.parent == Path.cwd() / "fs" and Path.cwd().parent == Path("/dev/shm")
          and Path.cwd().name.startswith("j72t-staged-"), "Only edit disposable VM copies")
    check(apk.is_file() and not apk.is_symlink(), "Expected a regular Settings APK")
    data = apk.read_bytes()
    check(hashlib.sha256(data).hexdigest() == "ff7b3dc7d81286f29fac08a8899aa45f5a71a2357b6867f44c6cd4283329444a",
          "Unexpected VM Settings")
    folder = "/system_ext/priv-app/Settings/"
    art = settings_art(compiled) if compiled is not None else {}
    oat = folder + "oat/arm64/Settings."
    update(image, folder + "Settings.apk", "system_file",
           "6abe4a35a6b03493ffc017a7199b278438ed770590b226633fe3f9aa44304f4e",
           lambda _: data, [] if art else [oat + ext for ext in SETTINGS_ART])
    for ext, content in art.items():
        update(image, oat + ext, "system_file", SETTINGS_ART[ext][0], lambda _, blob=content: blob)
    return digest(image)


def vm_bgra(image, engine):
    check(image.resolve().parent.parent == Path.cwd() / "fs" and Path.cwd().parent == Path("/dev/shm")
          and Path.cwd().name.startswith("j72t-staged-"), "Only edit disposable VM copies")
    check(engine.is_file() and not engine.is_symlink(), "Regular ARM64 input required")
    data = engine.read_bytes()
    check(hashlib.sha256(data).hexdigest() == "9d703d3846e8ec4f541b119265ae4f1c42fa6c814ddea78bb2381e0286079765",
          "Unknown ARM64 compositor")
    update(image, "/system/bin/surfaceflinger", "surfaceflinger_exec",
           "d0c262ebc44432152067185fa51f5828f4211fcb1231ce5a6d7c104bd2f42714",
           lambda _: data, mode="0755")
    return digest(image)


def create(pair, module, output):
    import shutil
    check(not output.exists() and not output.is_symlink(), "Expected a new private directory")
    check(module.is_file() and not module.is_symlink(), "Expected a touchscreen module")
    driver = module.read_bytes()
    check(hashlib.sha256(driver).hexdigest() == TOUCH, "Unexpected J72t touch driver")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp) / "images"
        root.mkdir(mode=0o700)
        for name, pin in (("system.img", SYSTEM), ("vendor.img", XRGB)):
            origin = pair / name
            check(origin.is_file() and not origin.is_symlink(), "Expected a partition image")
            shutil.copyfile(origin, root / name)
            check(digest(root / name) == pin, "Unexpected source " + name)
        system = regular_back(root / "system.img")
        vendor = root / "vendor.img"
        update(vendor, "/lib/modules/apple_z2.ko", "vendor_file", ORIGINAL, lambda _: driver)
        print("system.img", system)
        check(digest(vendor) == READY_VENDOR, "Unexpected vendor build, check debugfs version")
        print("vendor.img", READY_VENDOR)
        root.rename(output)


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("pair", "module", "output"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    create(a.pair, a.module, a.output)
