#!/usr/bin/env python3
"""Prepare an isolated J72t Android kernel source and config seed. Never run make."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

REVISION = "e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df"
ARCHIVE = "a49075fe9a63fd72be9055e57eceb706411590f2acc572fe37798e369aa65751"
ADBE = "drivers/gpu/drm/adbe/adbe_drv.c"
PATCHES = {
    "j72t-android-storage.patch": "b46b6750b69ef9e277ca8dd1eb77d004d6b514206a76ef39188f3cb63d0fc9a2",
    "j72t-android-services.patch": "23d96566337c61cd3c01caed61fe9752e97d6ad36a23a79a4b243459168842f9",
    "j72t-ashmem.patch": "ad642557f5334fc20ba8cc7ac0eec4cc196e31d0d0b6621af4c4e5e45dfa6919",
    "j72t-drm-fence-names.patch": "81b3698afdf98984f6e2f89046fdbd811b566daa62fc16ff579ef817553198c6",
}
INPUTS = Path(__file__).resolve().parents[1] / "kernel"
SEED = "fd71826ff8046ac14305d9d23ec6cf8eabd4e8394f672068dab34f21ea7b03d5"
ENABLE = ("APPLE_D2333_ADC", "SENSORS_IIO_HWMON", "APPLE_MCC_S5L8960X",
          "CPU_THERMAL", "CPU_FREQ_THERMAL", "DEVFREQ_THERMAL", "THERMAL_GOV_POWER_ALLOCATOR")
REQUIRED = ENABLE + (
    "ARM64_16K_PAGES", "ANDROID_BINDER_IPC", "ANDROID_BINDERFS", "SECURITY_SELINUX",
    "DM_DEFAULT_KEY", "MEMFD_ASHMEM_SHIM", "UID_SYS_STATS", "ASHMEM", "KEXEC_FILE",
    "APPLE_S8003_THERMAL", "THERMAL_OF", "THERMAL_DEFAULT_GOV_STEP_WISE",
    "PM_DEVFREQ", "DEVFREQ_GOV_SIMPLE_ONDEMAND", "DRM_POWERVR_APPLE", "DRM_APPLE_ADBE",
    "PCIE_APPLE_H9P", "APPLE_DART", "BATTERY_BQ27XXX_HDQ", "APPLE_D2365_CHARGER",
    "APPLE_TRISTAR_CHARGER", "IIO", "MFD_SIMPLE_MFD_I2C",
)


def verify(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Digest mismatch for " + path.name)


def check_config(text):
    wanted = {"CONFIG_" + opt + "=y" for opt in REQUIRED}
    wanted.update(("CONFIG_DRM_POWERVR=m", "CONFIG_BLK_DEV_NVME=m", "CONFIG_NVME_CORE=m"))
    missing = wanted - set(text.splitlines())
    if missing:
        raise ValueError("Missing options " + ", ".join(sorted(missing)))


def config_seed():
    path = INPUTS / "j72t-ci.config"
    verify(path, SEED)
    rows = path.read_text().splitlines()
    for opt in ENABLE:
        key = "CONFIG_" + opt
        rows = [row for row in rows if not row.startswith(key + "=") and row != "# " + key + " is not set"]
        rows.append(key + "=y")
    text = "\n".join(rows) + "\n"
    check_config(text)
    return text


def patch_display(path):
    verify(path, "cb879887b8d7127552b54eea5520b39f7acd4b6f4b76dbf0c1ab3be4a51826bc")
    # The previous patch assumed a single plane. Preserve the full-layer path
    # and overlay list. Offer the opaque client target only on J72t's A9 pipe.
    text = path.read_text()
    replacements = (
        ("static const u32 adbe_formats[] = {",
         "static const u32 j72t_primary_formats[] = {\n"
         "\tDRM_FORMAT_XRGB8888,\n"
         "\tDRM_FORMAT_ARGB8888, /* Same bytes on the opaque A9 primary. */\n"
         "};\n\nstatic const u32 adbe_formats[] = {"),
        ("static int adbe_modeset_init(struct adbe *adbe)\n{",
         "static int adbe_modeset_init(struct adbe *adbe)\n{\n"
         "\tbool j72t = adbe->hw == &adbe_hw_s8000 && !adbe->full_layer &&\n"
         "\t\t    of_machine_is_compatible(\"apple,j72t\") &&\n"
         "\t\t    of_machine_is_compatible(\"apple,s8003\");"),
        ("&adbe_plane_funcs, adbe_formats,\n\t\t\t\t       adbe->full_layer ? ARRAY_SIZE(adbe_formats) : 1,",
         "&adbe_plane_funcs,\n"
         "\t\t\t\t       j72t ? j72t_primary_formats : adbe_formats,\n"
         "\t\t\t\t       j72t ? ARRAY_SIZE(j72t_primary_formats) :\n"
         "\t\t\t\t       (adbe->full_layer ? ARRAY_SIZE(adbe_formats) : 1),"),
    )
    for old, new in replacements:
        if text.count(old) != 1:
            raise ValueError("Unexpected ADBE source")
        text = text.replace(old, new)
    path.write_text(text)


def patch_source(root):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_CEILING_DIRECTORIES"] = str(root.parent)
    for name, digest in PATCHES.items():
        source = INPUTS / name
        verify(source, digest)
        patch = source.read_bytes()
        if name == "j72t-android-storage.patch":
            # Replace only the incompatible v0.3.8 display hunk.
            patch = patch[patch.index(b"--- a/drivers/md/Kconfig\n"):]
        subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], check=True,
                       cwd=root, input=patch, env=env)
    patch_display(root / ADBE)
    for path, marker in (
        ("drivers/md/dm-default-key.c", "dm_default_key"),
        ("drivers/gpu/drm/drm_crtc.c", "drm_crtc_named_fence"),
        ("drivers/gpu/drm/imagination/pvr_apple.c", "of_devfreq_cooling_register"),
        ("drivers/iio/adc/apple-d2333-adc.c", "apple,d2365-adc"),
        ("drivers/soc/apple/Kconfig", "config APPLE_MCC_S5L8960X"),
        ("arch/arm64/boot/dts/apple/s8003-j72t.dts", '"apple,j72t", "apple,s8003"'),
        ("arch/arm64/boot/dts/apple/s800x-ipad5.dtsi", "apple,charge-currents"),
        ("arch/arm64/boot/dts/apple/s8003.dtsi", "opp-table-gpu"),
    ):
        if marker not in (root / path).read_text():
            raise ValueError("Missing source marker in " + path)


def restore_netfilter(root, reference):
    """Restore lowercase match files duplicated from uppercase targets in e136b3f."""
    verify(reference, "2f4c537bbe415c4c44eb6a660ced546bab66e87c6b07a72a282996c0fb1512a7")
    paths = ["include/uapi/linux/netfilter_ipv6/ip6t_hl.h",
             "include/uapi/linux/netfilter_ipv4/ipt_ecn.h",
             "include/uapi/linux/netfilter_ipv4/ipt_ttl.h"]
    paths += ["include/uapi/linux/netfilter/xt_" + n + ".h" for n in ("dscp", "tcpmss", "rateest")]
    paths += ["net/netfilter/xt_" + n + ".c" for n in ("hl", "tcpmss", "rateest", "dscp")]
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        subprocess.run(["tar", "-xzf", reference, "-C", tmp, "--no-same-owner",
                        *("./" + name for name in paths)], check=True)
        for name in paths:
            lower = root / name
            prefix, suffix = lower.stem.split("_")
            upper = lower.with_name(prefix + "_" + suffix.upper() + lower.suffix)
            if (lower.samefile(upper) or lower.read_bytes() != upper.read_bytes()
                    or lower.read_bytes() == (Path(tmp) / name).read_bytes()):
                raise ValueError("Unexpected Netfilter source pair " + name)
        for name in paths:
            (root / name).write_bytes((Path(tmp) / name).read_bytes())


def prepare(archive, output, reference):
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output directory")
    verify(archive, ARCHIVE)
    seed = config_seed()
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        stage = Path(temporary) / "candidate"
        root = stage / "src"
        root.mkdir(parents=True)
        subprocess.run(["tar", "-xzf", archive, "-C", root, "--strip-components=1",
                        "--no-same-owner", "linux-" + REVISION], check=True)
        restore_netfilter(root, reference)
        patch_source(root)
        (stage / "build").mkdir()
        (stage / "build/.config").write_text(seed)
        (stage / "REVISION").write_text(REVISION + "\n")
        stage.rename(output)
    print("Prepared separate J72t sources and seed only. No compilation or boot performed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-config", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--netfilter-reference", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.check_config and not (args.archive or args.output or args.netfilter_reference):
        check_config(args.check_config.read_text())
        print("Required J72t options present")
    elif args.archive and args.output and args.netfilter_reference and not args.check_config:
        prepare(args.archive.absolute(), args.output.absolute(), args.netfilter_reference.absolute())
    else:
        parser.error("Use --archive, --netfilter-reference and --output together, or --check-config alone")
