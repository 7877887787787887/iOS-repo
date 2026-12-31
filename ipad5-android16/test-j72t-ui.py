#!/usr/bin/env python3
"""Exercise the raw ext4 reader using temporary files only. No hardware tests."""
import os
import runpy
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path

check = runpy.run_path(str(Path(__file__).with_name("check-j72t-ui.py")))
device = Path(os.environ["J72T_WORK"]) / "aosp/device/apple/j72t-port"
inputs = check["staged_inputs"](device)
properties = check["PROPERTIES"]
assert not check["property_errors"](["ro.zygote?=zygote32"] + [
    k + "=" + v for k, v in properties.items()], properties)
assert len(check["property_errors"](["ro.zygote=zygote32"], properties)) == len(properties)
codec = "media.c2.hal.selection"
assert properties[codec] == "aidl"
for values in ([], ["hidl"], ["aidl", "hidl"], ["aidl", "aidl"]):
    assert check["property_errors"]([codec + "=" + value for value in values], {codec: "aidl"})
bad = bytearray(inputs[check["VULKAN"]])
bad[18] = 40
try:
    check["check_elf"](bad, "wrong-arch")
except ValueError:
    pass
else:
    raise AssertionError("Accepted the wrong architecture")

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    # Give the services private inodes because their SELinux labels differ.
    source = root / "placeholder"
    source.write_bytes(inputs[check["VULKAN"]])
    # Exercise Android's real root creation recipe, with the J72t board setting.
    # Stub out the unrelated module install rules, and write only in the fixture.
    setting, = [s for s in (device / "BoardConfig.mk").read_text().splitlines()
                if s.startswith("BOARD_ROOT_EXTRA_SYMLINKS ")]
    assert setting.split() == ["BOARD_ROOT_EXTRA_SYMLINKS", "+=", "/vendor/firmware:lib/firmware"]
    folders, = [s for s in (device / "BoardConfig.mk").read_text().splitlines()
                if s.startswith("BOARD_ROOT_EXTRA_FOLDERS ")]
    assert "metadata" in folders.split()[2:]
    (root / "base_rules.mk").touch()
    makefile = f"""CLEAR_VARS := /dev/null
BUILD_SYSTEM := {root}
TARGET_ROOT_OUT := {root}/root
LOCAL_BUILT_MODULE := {root}/init.environ.rc
BOARD_USES_VENDORIMAGE := true
space := $(empty) $(empty)
word-colon = $(word $(1),$(subst :,$(space),$(2)))
{setting}
{folders}
include system/core/rootdir/create_root_structure.mk
.PHONY: fixture
fixture:
\t@set -e; $(LOCAL_POST_INSTALL_CMD)
"""
    subprocess.run(["make", "-f", "-", "fixture"], input=makefile, text=True,
                   cwd=device.parents[2], check=True, env={"PATH": "/usr/bin:/bin"})
    link = root / "root/lib/firmware"
    assert os.readlink(link) == "/vendor/firmware"
    assert (root / "root/vendor").is_dir() and not (root / "root/vendor").is_symlink()
    assert os.readlink(root / "root/init") == "/system/bin/init"
    assert (root / "root/metadata").is_dir()
    for path in set(check["FILES"]).union(inputs):
        dest = root / ("root" if path.startswith("system/") else "vendor") / (
            path if path.startswith("system/") else path.split("/", 1)[1])
        dest.parent.mkdir(parents=True, exist_ok=True)
        if path.startswith("vendor/bin/") and path.removeprefix("vendor") in check["HAL_LABELS"]:
            dest.write_bytes(source.read_bytes())
        elif path in check["ARM64"]:
            os.link(source, dest)
        elif path in check["UI_ARCHIVES"]:
            with zipfile.ZipFile(dest, "w") as package:
                if path.endswith(".apk"):
                    for name, kind in (("AndroidManifest.xml", 3), ("resources.arsc", 2)):
                        package.writestr(name, struct.pack("<HHII", kind, 8, 12, 0))
                else:
                    package.writestr("META-INF/MANIFEST.MF", b"Manifest-Version: 1.0\n")
        else:
            dest.write_bytes(inputs.get(path, b"fixture"))
    props = root / "vendor/build.prop"
    props.write_text("ro.product.vendor.device=j72t-port\nro.sf.lcd_density=320\n"
                     "ro.vendor.product.cpu.abilist=arm64-v8a\n" +
                     "".join(f"{k}={v}\n" for k, v in properties.items()))
    product = root / "root/system/product/etc/build.prop"
    product.write_text("ro.product.page_size=16384\nro.product.cpu.pagesize.max=16384\n"
                       "ro.build.characteristics=tablet\n")
    sysprops = root / "root/system/build.prop"
    sysprops.write_text("debug.renderengine.backend=skiavkthreaded\n")
    contexts = root / "vendor/etc/selinux/vendor_service_contexts"
    contexts.parent.mkdir(parents=True, exist_ok=True)
    contexts.write_bytes((device / "android-hal/graphics/sepolicy/service_contexts").read_bytes())
    file_contexts = contexts.with_name("vendor_file_contexts")
    file_contexts.write_bytes((device / "android-stage/memory/sepolicy/file_contexts").read_bytes())
    manifests = root / "vendor/etc/vintf/manifest"
    light = manifests / "android.hardware.light-service.j72s.xml"
    light.write_bytes((device / "android-hal/lights" / light.name).read_bytes())
    (manifests / "power-j72t.xml").write_bytes(
        (device / "android-stage/power/power-j72t.xml").read_bytes())
    health = manifests / "android.hardware.health-service.j72s.xml"
    health.write_bytes((device / "android-hal/power" / health.name).read_bytes())
    external = device.parents[2] / "external"
    for fragment in ("minigbm/cros_gralloc/aidl/allocator.xml",
                     "minigbm/cros_gralloc/mapper_stablec/mapper.minigbm.xml",
                     "drm_hwcomposer/hwc3/hwc3-drm.xml"):
        (manifests / Path(fragment).name).write_bytes((external / fragment).read_bytes())

    def ext4(part):
        tree = root / ("root" if part == "system" else "vendor")
        # Each HAL label needs its own inode. Count each backing file once
        # and leave space for ext4 metadata, the journal and test mutations.
        inodes = {}
        for file in tree.rglob("*"):
            if not file.is_symlink() and file.is_file():
                info = file.stat()
                inodes[(info.st_dev, info.st_ino)] = info.st_size
        size_mib = (sum(inodes.values()) + (1 << 20) - 1) // (1 << 20) + 32
        subprocess.run(["mke2fs", "-q", "-t", "ext4", "-d", tree, str(root / (part + ".img")),
                        f"{size_mib}M"], check=True)
        if part == "vendor":
            names = [p.removeprefix("vendor") for p in inputs if p.startswith("vendor/firmware/")]
            commands = "".join(f"ea_set {p} security.selinux {check['FW_LABEL']}\n"
                               for p in [*check["FW_DIRS"], *names])
            commands += "".join(f"ea_set {p} security.selinux u:object_r:{label}:s0\n"
                                for p, label in check["HAL_LABELS"].items())
            commands += f"ea_set {check['TOUCH_IDC']} security.selinux u:object_r:vendor_idc_file:s0\n"
            subprocess.run(["debugfs", "-w", "-f", "-", str(root / "vendor.img")],
                           input=commands, text=True, capture_output=True, check=True)

    ext4("system")
    ext4("vendor")
    assert check["verify_images"](root, inputs) == []
    # Keep the touchscreen file contents valid and change only its security label.
    touch = check["TOUCH_IDC"]
    subprocess.run(["debugfs", "-w", "-R",
                    f"ea_set {touch} security.selinux u:object_r:vendor_file:s0",
                    str(root / "vendor.img")], capture_output=True, check=True)
    assert check["verify_images"](root, inputs) == [f"Wrong SELinux label for /vendor{touch}"]
    contexts.write_bytes(b"")
    file_contexts.write_text("/dev/block/zram0 u:object_r:ram_device:s0\n")
    props.write_text(props.read_text().replace("zygote64", "zygote32").replace(
        "default_composition_pixel_format=5", "default_composition_pixel_format=1"))
    (root / check["FIRMWARE"]).write_bytes(b"wrong firmware")
    (root / "vendor/etc/permissions/j72t-audio-features.xml").write_text("<permissions/>\n")
    (root / "vendor/etc/permissions/android.software.app_widgets.xml").write_text("<permissions/>\n")
    (root / "vendor/etc/primary_audio_policy_configuration.xml").write_text("<module/>\n")
    (root / "vendor/apex/com.android.hardware.audio.apex").unlink()
    props.write_text(props.read_text().replace("lcd_density=320", "lcd_density=160"))
    product.write_text(product.read_text().replace("page_size=16384", "page_size=4096")
                       .replace("characteristics=tablet", "characteristics=default"))
    (root / "vendor/usr/idc/iPad6_11_Touchscreen.idc").write_text("touch.deviceType = pointer\n")
    (root / "vendor/etc/wifi/wpa_supplicant_overlay.conf").write_text("p2p_disabled=0\n")
    (root / "vendor/etc/wifi/vendor_hals/j72s.xml").unlink()
    health.write_text(health.read_text().replace("IHealth/default", "IHealth/wrong"))
    (root / "vendor/etc/init/android.hardware.health-service.j72s.rc").unlink()
    sysprops.write_text("debug.renderengine.backend=skiagl\n")
    composer = manifests / "hwc3-drm.xml"
    composer.write_text(composer.read_text().replace("IComposer", "IIncorrect"))
    link.unlink()
    link.symlink_to("/vendor/incorrect")
    (root / "root/metadata").rmdir()
    (root / "root/data").rmdir()
    (root / "root/data").symlink_to("/system")
    (root / "root/init").unlink()
    (root / "root/init").symlink_to("/system/bin/other")
    (root / "root/system/etc/init/hw/init.zygote64.rc").write_text(
        "service zygote /system/bin/app_process32 -Xzygote /system/bin --zygote\n")
    props.write_text(props.read_text().replace("abilist=arm64-v8a", "abilist=arm64-v8a,armeabi-v7a"))
    framework = root / "root/system/framework"
    (framework / "services.jar").write_bytes(b"interrupted")
    jar = framework / "framework.jar"
    jar.write_bytes(jar.read_bytes().replace(b"Version: 1.0", b"Version: 2.0"))
    with zipfile.ZipFile(framework / "framework-res.apk", "w") as package:
        package.writestr("AndroidManifest.xml", struct.pack("<HHII", 3, 8, 12, 0))
    with zipfile.ZipFile(root / "root/system/system_ext/priv-app/SystemUI/SystemUI.apk", "w") as package:
        package.writestr("AndroidManifest.xml", b"invalid header")
    ext4("system")
    ext4("vendor")
    subprocess.run(["debugfs", "-w", "-R",
                    "ea_set /firmware/apple/j72t-fwstart.z2fw security.selinux u:object_r:vendor_file:s0",
                    str(root / "vendor.img")], capture_output=True, check=True)
    subprocess.run(["debugfs", "-w", "-R",
                    "ea_set /bin/hw/android.hardware.graphics.allocator-service.minigbm security.selinux u:object_r:vendor_file:s0",
                    str(root / "vendor.img")], capture_output=True, check=True)
    subprocess.run(["debugfs", "-w", "-R",
                    "ea_set /bin/hw/android.hardware.health-service.j72s security.selinux u:object_r:vendor_file:s0",
                    str(root / "vendor.img")], capture_output=True, check=True)
    errors = check["verify_images"](root, inputs)
    for expected in ("Invalid Android archive system/framework/services.jar",
                     "Corrupt archive member in system/framework/framework.jar",
                     "Missing or duplicate resources.arsc in system/framework/framework-res.apk",
                     "Invalid resource header for AndroidManifest.xml in system/system_ext/priv-app/SystemUI"):
        assert any(error.startswith(expected) for error in errors), errors
    assert "Different from staged file: system/etc/init/hw/init.zygote64.rc" in errors
    assert any(e.startswith("Expected ro.vendor.product.cpu.abilist=") for e in errors)
    assert "Missing, duplicate or incorrect mapper/minigbm service context" in errors
    assert "Expected a single swap_block_device label for /dev/block/zram0" in errors
    assert "Different from staged file: vendor/etc/permissions/android.software.app_widgets.xml" in errors
    assert len(errors) == 32 and all(any(key in e for e in errors) for key in
                                    ("zygote", "gfx-s8003", "/lib/firmware", "j72t-fwstart",
                                     "j72t-audio-features.xml", "primary_audio_policy_configuration.xml",
                                     "com.android.hardware.audio.apex",
                                     "lcd_density", "page_size", "characteristics", "Touchscreen.idc",
                                     "directory /metadata", "directory /data", "/init to point",
                                     "health-service.j72s.xml", "health-service.j72s.rc",
                                     "label for /vendor/bin/hw/android.hardware.health-service.j72s",
                                     "wpa_supplicant_overlay.conf", "vendor_hals/j72s.xml",
                                     "default_composition_pixel_format", "debug.renderengine.backend",
                                     "hwc3-drm.xml", "allocator-service.minigbm")), errors
print("Temporary ext4 checks passed, including corrupt archives, resource headers and touchscreen labels.")
