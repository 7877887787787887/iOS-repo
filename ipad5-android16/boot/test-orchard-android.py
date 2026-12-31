"""Exercise Orchard's reference reader in memory. Never emit an installable entry."""
from pathlib import Path
import argparse
import gzip
import runpy
import uuid
import zlib


def check_kernel_config(kernel, require):
    # Inspect the same verified compressed Image used by the trial, never a
    # development checkout that could contain a different .config.
    image = gzip.decompress(kernel)
    start = image.index(b"IKCFG_ST\x1f\x8b") + 8
    config = set(zlib.decompress(image[start:], 31).decode("ascii").splitlines())
    early = """ARM64_16K_PAGES CPU_FREQ CPU_FREQ_STAT CPU_FREQ_TIMES ARM_APPLE_SOC_CPUFREQ
        ARM64_CRC32_EMULATION PCIE_APPLE_H9P APPLE_DART IOMMU_IO_PGTABLE_DART
        APPLE_USBCOMPLEX PHY_APPLE_AUSB USB_DWC2_DUAL_ROLE USB_GADGET
        USB_CONFIGFS_ACM USB_CONFIGFS_NCM USB_CONFIGFS_F_FS
        KEYBOARD_GPIO KEYBOARD_GPIO_POLLED DRM_APPLE_ADBE DRM_APPLE_ADBE_H4
        BACKLIGHT_APPLE_DWI DRM_POWERVR_APPLE BRCMFMAC_PCIE
        APPLE_D2365_CHARGER APPLE_TRISTAR_CHARGER APPLE_S8003_THERMAL"""
    modular = """NVME_CORE BLK_DEV_NVME TOUCHSCREEN_APPLE_Z2 DRM_POWERVR
        APPLE_AOP_ACCEL APPLE_AOP_GYRO APPLE_AOP_PRESSURE TSL2583
        SND_SOC_CS42L81 BRCMFMAC"""
    for keys, mode in ((early, "y"), (modular, "m")):
        for key in keys.split():
            require(f"CONFIG_{key}={mode}" in config, f"Expected CONFIG_{key}={mode}")
    print("PASS embedded J72t kernel configuration for storage, USB, display, input, sensors, audio, Wi-Fi and power")


def check(reader, trial, pin):
    t = runpy.run_path(str(Path(__file__).with_name("prepare-return.py")))
    c = t["checks"]
    require = c["require"]
    kernel = (trial / "linux").read_bytes()
    initrd = (trial / "initrd").read_bytes()
    dual = runpy.run_path(str(Path(__file__).with_name("bind-h4-dual.py")))
    launch = pin == dual["LAUNCH_INITRD"]
    builtin = pin == t["BUILTIN_INITRD"]
    service = pin in (t["SERVICE_INITRD"], t["ADBE_INITRD"])
    h4 = pin == t["ADBE_INITRD"] and t["sha"](kernel) == t["H4_TIMER"]
    expected = t["H4_TIMER"] if h4 else t["SERVICE_TIMER"] if service else t["BUILTIN_TIMER"] if builtin else t["DEV_TIMER"]
    if launch:
        expected = dual["KERNEL"]
        require(t["sha"](reader.read_bytes()) == "5845af8d5d3a6ac1c33e8d1ae50d52346593edf53e426a2e110d8b5e3d785e21",
                "Unexpected Orchard reference reader")
    hashes, files, _ = c["verify_inputs"](kernel, initrd, expected, pin)
    check_kernel_config(kernel, require)
    if launch:
        image = gzip.decompress(kernel)
        require(hashes == dual["LAUNCH"] and dual["CHECK"] in files["j72t-preinit"] and
                files["images.sha256"] == (trial / "images.sha256").read_bytes() and
                t["sha"](files["orchard/return"]) == t["HELPER"] and
                all(x in image for x in (b"J72t dual timed trial enabled for 420 seconds",
                                         b"420-dual", b"j72t_renew", b"android_usb")),
                "Unexpected launch recovery or image binding")
    else:
        t["check_tools"](kernel, files["orchard/return"], True, builtin=builtin, service=service, h4=h4)
    require(t["sha"](files["orchard/Image"]) == t["ORCHARD_IMAGE"], "Wrong recovery kernel")
    stage = c["image_root"](files["j72t-preinit"], hashes)
    require(stage.name == c["stage_name"](hashes), "Missing staged pair")
    board = t["BOARD"]
    tree = (trial / board).read_bytes()
    require(t["sha"](tree) == t["ORCHARD_DTB"] == c["DEV_DTB"], "Wrong DTB")
    args = (trial / "required-args.txt").read_text("ascii").strip()
    console = "console=null" if h4 else "console=tty0 fbcon=nodefer loglevel=7"
    timeout = 420 if service else 300
    cpu_timer = "nr_cpus=2 j72t_return=420-dual" if launch else f"nr_cpus=1 j72t_return={timeout}"
    if launch:
        console = "console=null"
    require(args == "rdinit=/j72t-preinit androidboot.hardware=j72t androidboot.fstab_suffix=j72t "
            f"{cpu_timer} {console} j72t.usbtrace=1",
            "Unexpected trial options")
    r = runpy.run_path(str(reader))
    # The staged image folder is NOT an arm64 root partition. Model a
    # separate synthetic root exclusively for the positive parser control.
    root = str(uuid.uuid4())
    prefix = f"/android-{root[:8]}/test"
    blobs = {prefix + "/linux": kernel, prefix + "/initrd": initrd, prefix + "/" + board: tree}

    class Fixture:
        def file(self, path):
            if path not in blobs:
                raise r["BootDiskError"]("unknown payload")
            return blobs[path]

    text = (f"title Android trial\nversion test\narchitecture aa64\nsort-key android\n"
            f"linux {prefix}/linux\ninitrd {prefix}/initrd\ndevicetree {prefix}/{board}\noptions ")

    def problems(options, roots, device=board):
        entry = r["parse_entry"]("trial", text + options)
        r["validate"](entry, Fixture(), roots, device)
        return entry.problems

    options = f"root=PARTUUID={root} ro rootflags=noload " + args
    require(not problems(options, {root}), "Synthetic Orchard entry rejected")
    require(problems(args, {root}), "Reader accepted RAM args without a root")
    require(problems(options, set()), "Reader accepted missing partition")
    require(problems(options, {root}, "s8000-j72s.dtb"), "Reader accepted wrong board")
    print("PASS synthetic entry, missing root, unknown partition and wrong board controls")
    print("RAM-only arguments cannot be installed unchanged. No real Android root tested.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader", type=Path, help="Trusted Orchard tests/boot_reader.py")
    parser.add_argument("trial", type=Path)
    parser.add_argument("pin", help="Independently recorded SHA-256 of trial initrd")
    a = parser.parse_args()
    check(a.reader, a.trial, a.pin)
