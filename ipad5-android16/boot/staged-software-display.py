"""Swap Vulkan only in the staged VM's disposable ext4 copy. No hardware export."""
from pathlib import Path
import hashlib
import subprocess

VENDOR = "1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d"
FIXED_VENDOR = "98d32674324b52833557a7c9eb48f31edde54a80555ca445e74f4362b4d24ab3"
DONOR = "d91efc793f3c301b54b7153c2cb744092a8783fe48d1076f1c43211ebfcdfae9"
DRIVER = "6a29cffd058ebfdf16245a0d73d66eba12cafe0652b70f64ed70d88420e4f580"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def prepare(image, donor, manifest, *, display_donor=None):
    def check(ok, detail):
        if not ok:
            raise ValueError(detail)

    work = Path.cwd()
    check(not image.is_symlink(), "Unexpected guest symlink")
    image = image.resolve()
    check(work.parent == Path("/dev/shm") and work.name.startswith("j72t-staged-")
          and image.parent.parent == work / "fs" and image.name == "vendor.img"
          and image.stat().st_nlink == 1, "Expected a disposable guest copy")
    pin = digest(image.read_bytes())
    check(pin in (VENDOR, FIXED_VENDOR) and manifest.count(pin.encode()) == 1,
          "Unexpected native vendor")
    check(donor.is_file() and digest(donor.read_bytes()) == DONOR, "Unexpected VM donor")
    reserved = ("vulkan.pastel.so", "build.prop", "same_process_hal_file", "vendor_file",
                "same_process_hal_file.check", "vendor_file.check", "display.commands",
                "vendor_sepolicy.cil", "vendor_configs_file", "vendor_configs_file.check")
    check(not any(Path(name).exists() or Path(name).is_symlink() for name in reserved),
          "Guest graphics scratch paths already occupied")

    def run(*args):
        return subprocess.run(args, check=True, capture_output=True).stdout

    def read(path, source=image):
        return run("debugfs", "-R", "cat " + path, source)

    target = "/lib64/hw/vulkan.pastel.so"
    driver = read(target, donor)
    check(digest(driver) == DRIVER, "Wrong SwiftShader binary")
    props = read("/build.prop")
    check(props.count(b"\nro.hardware.vulkan=j72s\n") == 1, "Unexpected graphics properties")
    props = props.replace(b"\nro.hardware.vulkan=j72s\n", b"\nro.hardware.vulkan=pastel\n")
    vm_props = read("/build.prop", donor).splitlines()
    props += b"\n".join(line for line in vm_props if line.startswith((
        b"ro.hw_timeout_multiplier=", b"debug.renderengine.backend=",
        b"debug.hwui.renderer=", b"debug.sf.prime_shader_cache."))) + b"\n"
    # Match the offline reference VM's two SwiftShader JIT domains. Keep
    # the J72t board rules and let enforcing Android init rebuild its policy.
    cil = "/etc/selinux/vendor_sepolicy.cil"
    compiled = "/etc/selinux/precompiled_sepolicy"
    policy = read(cil)
    rules = (b"(allow surfaceflinger self (process (execmem)))\n"
             b"(allow bootanim self (process (execmem)))\n")
    check(policy.endswith(b"\n") and read(cil, donor).endswith(rules),
          "Unexpected VM graphics policy")
    image.chmod(0o600)
    run("resize2fs", image, "128M")
    cmds = ["rm /lib64/hw/vulkan.j72s.so", "rm /build.prop"]
    cmds += ["rm " + cil, "rm " + compiled]
    files = [(target, driver, "same_process_hal_file"), ("/build.prop", props, "vendor_file"),
             (cil, policy + rules, "vendor_configs_file")]
    if display_donor:
        # Import only these three resource overlays from the retained VM.
        # Leave lockscreen policy, system apps and board drivers alone.
        pins = {
            "display": "358f2e5aa3e906c75741aa0e20c891eebca76cc31ee1b4548974adb87b477a15",
            "idle": "f356183e4ebd6e58fa905a81b8b0d755753998d09ac1f089185ace5509c4aba3",
            "minimum": "5393879342352bc700d88e6823db81fb4e75b2e7671016d25a9d5105712fe434",
        }
        check(b"/overlay/" not in run("debugfs", "-R", "ls -p /", image),
              "Existing VM overlays")
        cmds += ["mkdir /overlay", "sif /overlay mode 040755",
                 "ea_set -f vendor_overlay_file /overlay security.selinux"]
        for suffix, expected in pins.items():
            path = f"/overlay/J72tVm{suffix}.apk"
            source = Path(display_donor)
            apk = ((source / Path(path).name).read_bytes() if source.is_dir()
                   else read(path, source))
            check(digest(apk) == expected, "Unexpected display overlay")
            files.append((path, apk, "vendor_overlay_file"))
    for path, data, context in files:
        name = Path(path).name
        Path(name).write_bytes(data)
        Path(context).write_bytes(f"u:object_r:{context}:s0\0".encode())
        cmds += [f"write {name} {path}", f"sif {path} mode 0100644", f"sif {path} uid 0",
                 f"sif {path} gid 0", f"ea_set -f {context} {path} security.selinux"]
    Path("display.commands").write_text("\n".join(cmds) + "\n")
    run("debugfs", "-w", "-f", "display.commands", image)
    image.chmod(0o400)
    run("e2fsck", "-fn", image)
    check(b"/precompiled_sepolicy/" not in run("debugfs", "-R", "ls -p /etc/selinux", image),
          "Stale compiled VM policy")
    for path, data, context in files:
        check(read(path) == data, "Guest readback mismatch")
        run("debugfs", "-R", f"ea_get -f {context}.check {path} security.selinux", image)
        check(Path(context + ".check").read_bytes() == Path(context).read_bytes(), "Bad guest label")
    return manifest.replace(pin.encode(), digest(image.read_bytes()).encode())
