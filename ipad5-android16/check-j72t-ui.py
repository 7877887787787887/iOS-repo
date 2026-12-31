#!/usr/bin/env python3
"""Read-only J72t UI preflight. A plan check cannot establish image or hardware status."""
import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import os
import zipfile
import zlib
from pathlib import Path

VULKAN = "vendor/lib64/hw/vulkan.j72s.so"
FIRMWARE = "vendor/firmware/apple/gfx-s8003.bin"
FW_LABEL = "u:object_r:vendor_j72t_firmware_file:s0"
FW_DIRS = ("/firmware", "/firmware/apple", "/firmware/brcm")
# SwitchRoot moves the mounts from first-stage init onto a read-only root.
ROOT_DIRS = ("/dev", "/proc", "/sys", "/mnt", "/debug_ramdisk", "/second_stage_resources",
             "/system", "/vendor", "/data", "/metadata", "/apex", "/linkerconfig")
ROOT_LINKS = {"/init": "/system/bin/init", "/product": "/system/product",
              "/system_ext": "/system/system_ext"}
TOUCH_IDC = "/usr/idc/iPad6_11_Touchscreen.idc"
HAL_LABELS = {
    "/bin/hw/android.hardware.light-service.j72s": "hal_light_j72s_exec",
    "/bin/hw/android.hardware.power-service.j72t": "hal_power_default_exec",
    "/bin/hw/android.hardware.health-service.j72s": "hal_health_default_exec",
    "/lib64/hw/vulkan.j72s.so": "same_process_hal_file",
    "/lib64/hw/mapper.minigbm.so": "same_process_hal_file",
    "/lib64/libminigbm_gralloc.so": "same_process_hal_file",
    "/lib64/libdrm.so": "same_process_hal_file",
    "/bin/hw/android.hardware.composer.hwc3-service.drm": "hal_graphics_composer_default_exec",
    "/bin/hw/android.hardware.graphics.allocator-service.minigbm": "hal_graphics_allocator_default_exec",
}
SYSTEM_PROPERTIES = {"debug.renderengine.backend": "skiavkthreaded"}
HAL_MANIFESTS = {
    "android.hardware.light-service.j72s.xml": ("aidl", "android.hardware.light", "2", "ILights", "default"),
    "power-j72t.xml": ("aidl", "android.hardware.power", "6", "IPower", "default"),
    "android.hardware.health-service.j72s.xml": ("aidl", "android.hardware.health", "4", "IHealth", "default"),
    "allocator.xml": ("aidl", "android.hardware.graphics.allocator", "2", "IAllocator", "default"),
    "hwc3-drm.xml": ("aidl", "android.hardware.graphics.composer3", "4", "IComposer", "default"),
    "mapper.minigbm.xml": ("native", "mapper", "5.0", "", "minigbm"),
}
ARM64 = (
    "vendor/lib64/android.hardware.light-V2-ndk.so",
    "vendor/lib64/android.hardware.power-V6-ndk.so",
    "system/bin/audioserver",
    "system/bin/init", "system/bin/vold", "system/bin/vdc", "system/bin/apexd", "system/bin/keystore2",
    *("vendor" + path for path in HAL_LABELS),
    "vendor/lib64/libwifi-hal-j72s.so", "vendor/lib64/libwifi-hal.so",
    "vendor/bin/hw/android.hardware.wifi-service", "vendor/bin/hw/wpa_supplicant",
    "vendor/bin/hw/hostapd", "system/bin/wificond",
    "system/bin/surfaceflinger", "system/bin/app_process64", "system/bin/j72t-display-probe",
    "system/lib64/libvulkan.so", "system/lib64/libEGL.so",
    "system/lib64/libEGL_angle.so", "system/lib64/libGLESv1_CM_angle.so",
    "system/lib64/libGLESv2_angle.so",
)
UI_ARCHIVES = (
    "system/framework/framework.jar", "system/framework/services.jar",
    "system/framework/framework-res.apk",
    *(f"system/system_ext/priv-app/{name}/{name}.apk"
      for name in ("SystemUI", "Launcher3QuickStep", "Settings")),
)
FILES = ARM64 + UI_ARCHIVES + (
    "system/etc/init/audioserver.rc", "vendor/apex/com.android.hardware.audio.apex",
    *(f"vendor/lib/modules/{name}.ko" for name in
      ("clk-apple-nco", "snd-soc-apple-s8000-mca", "snd-soc-cs42l81", "snd-soc-simple-card")),
    "system/product/etc/build.prop", "vendor/lib/modules/apple_z2.ko",
    "system/etc/init/hw/init.rc", "system/etc/init/vold.rc", "system/etc/init/apexd.rc",
    "system/etc/init/keystore2.rc",
    FIRMWARE, "vendor/lib/modules/powervr.ko",
    *(f"vendor/lib/modules/{name}.ko" for name in
      ("brcmfmac", "brcmfmac-wcc", "brcmutil", "cfg80211", "rfkill")),
    "system/apex/com.android.wifi.capex", "system/etc/init/wificond.rc",
    "vendor/etc/permissions/android.hardware.wifi.xml",
    "vendor/etc/init/android.hardware.wifi-service.rc", "vendor/etc/init/hostapd.android.rc",
    "vendor/etc/init/android.hardware.wifi.supplicant-service.rc",
    *(f"vendor/etc/vintf/manifest/android.hardware.wifi{name}.xml"
      for name in ("-service", ".supplicant", ".hostapd")),
    *("vendor/etc/vintf/manifest/" + name for name in HAL_MANIFESTS),
    "system/etc/init/hw/init.zygote64.rc",
)
PROPERTIES = {
    "ro.zygote": "zygote64", "ro.hardware.egl": "angle", "ro.hardware.vulkan": "j72s",
    "dalvik.vm.dex2oat64.enabled": "true",
    "media.c2.hal.selection": "aidl",
    "ro.surface_flinger.default_composition_pixel_format": "5",
}
VENDOR_IMAGE_PROPERTIES = {"ro.sf.lcd_density": "320", "ro.vendor.product.cpu.abilist": "arm64-v8a"}
PRODUCT_PROPERTIES = {"ro.product.page_size": "16384", "ro.product.cpu.pagesize.max": "16384",
                      "ro.build.characteristics": "tablet"}


def property_errors(lines, expected):
    errors = []
    for key, value in expected.items():
        explicit = [x.split("=", 1)[1] for x in lines if x.startswith(key + "=")]
        defaults = [x.split("=", 1)[1] for x in lines if x.startswith(key + "?=")]
        actual = explicit or defaults[-1:]
        if actual != [value]:
            errors.append(f"Expected {key}={value}, found {actual}")
    return errors


def check_elf(blob, path):
    if blob[:6] != b"\x7fELF\x02\x01" or blob[18:20] != b"\xb7\x00":
        raise ValueError(f"Not little-endian ARM64 ELF: {path}")
    import struct
    offset, = struct.unpack_from("<Q", blob, 32)
    size, count = struct.unpack_from("<HH", blob, 54)
    if size != 56 or offset + size * count > len(blob):
        raise ValueError(f"Invalid program headers: {path}")
    loads = 0
    for i in range(count):
        kind, _, file_pos, address, _, length, _, align = struct.unpack_from(
            "<IIQQQQQQ", blob, offset + i * size)
        if kind == 1:
            loads += 1
            if (align < 16384 or align & (align - 1) or (file_pos - address) % align
                    or file_pos + length > len(blob)):
                raise ValueError(f"Invalid or incompatible 16 KiB LOAD segment: {path}")
    if not loads:
        raise ValueError(f"No LOAD segments: {path}")


def read_fs(image, command, *, allow_missing=False):
    result = subprocess.run(["debugfs", "-R", command, str(image)], capture_output=True, check=True)
    diagnostics = [line.strip() for line in result.stderr.splitlines()
                   if line.strip() and not line.startswith(b"debugfs ")]
    if allow_missing and command.startswith("stat ") and not result.stdout and diagnostics == [
            command[5:].encode() + b": File not found by ext2_lookup"]:
        return b""
    if not result.stdout or diagnostics:
        raise ValueError(f"{image.name} failed {command}: {result.stderr.decode(errors='replace')}")
    return result.stdout


def audio_inputs(device):
    audio = device / "android-stage/audio-primary"
    aosp = device.parents[2]
    config = aosp / "frameworks/av/services/audiopolicy/config"
    aidl = aosp / "hardware/interfaces/audio/aidl/default"
    features = Path(__file__).resolve().parent / "j72t-ui-product/android-stage/audio-primary/j72t-audio-features.xml"
    return {
        "vendor/etc/permissions/j72t-audio-features.xml": features.read_text().encode(),
        "vendor/etc/audio_effects_config.xml": (aidl / "audio_effects_config.xml").read_bytes(),
        **{"vendor/etc/" + name: (config / name).read_bytes() for name in
           ("audio_policy_volumes.xml", "default_volume_tables.xml")},
        **{"vendor/etc/" + name: (audio / name).read_bytes() for name in
           ("audio_policy_configuration.xml", "primary_audio_policy_configuration.xml",
            "r_submix_audio_policy_configuration.xml", "bluetooth_audio_policy_configuration_7_0.xml")},
    }


def staged_inputs(device):
    sys.path.insert(0, str(device / "scripts"))
    from stage_j72s_firmware import FIRMWARE as inventory, validate
    firmware = device / "vendor-inputs/firmware"
    validate(firmware)
    inputs = {"vendor/firmware/" + name: (firmware / name).read_bytes() for name in inventory}
    inputs.update(audio_inputs(device))
    widget = "android.software.app_widgets.xml"
    feature = (device.parents[2] / "frameworks/native/data/etc" / widget).read_bytes()
    if not any(node.get("name") == "android.software.app_widgets"
               for node in ET.fromstring(feature).findall("feature")):
        raise ValueError("Launcher3 requires the AOSP app widget feature")
    inputs["vendor/etc/permissions/" + widget] = feature
    inputs["system/etc/init/hw/init.zygote64.rc"] = (
        device.parents[2] / "system/core/rootdir/init.zygote64.rc").read_bytes()
    wifi = device / "android-stage/wifi"
    regdb = wifi / "regdb"
    external = device.parents[2] / "external"
    supplicant = external / "wpa_supplicant_8/wpa_supplicant"
    inputs.update({
        "vendor/etc/init/android.hardware.light-service.j72s.rc":
            (device / "android-hal/lights/android.hardware.light-service.j72s.rc").read_bytes(),
        "vendor/etc/init/power-j72t.rc":
            (device / "android-stage/power/power-j72t.rc").read_bytes(),
        "vendor" + TOUCH_IDC:
            (device / "android-hal/input/iPad6_11_Touchscreen.idc").read_bytes(),
        "vendor/etc/permissions/android.hardware.touchscreen.multitouch.distinct.xml":
            (device.parents[2] / "frameworks/native/data/etc/android.hardware.touchscreen.multitouch.distinct.xml").read_bytes(),
        "system/usr/keylayout/Generic.kl":
            (device.parents[2] / "frameworks/base/data/keyboards/Generic.kl").read_bytes(),
        "vendor/etc/init/android.hardware.health-service.j72s.rc":
            (device / "android-hal/power/android.hardware.health-service.j72s.rc").read_bytes(),
        "vendor/etc/wifi/vendor_hals/j72s.xml": (wifi / "j72s-vendor-hal.xml").read_bytes(),
        "vendor/etc/init/init.j72s.wifi.rc": (wifi / "init.j72s.wifi.rc").read_bytes(),
        "vendor/etc/wifi/wpa_supplicant.conf": (supplicant / "wpa_supplicant_template.conf").read_bytes(),
        "vendor/etc/wifi/wpa_supplicant_overlay.conf": (wifi / "wpa_supplicant_overlay.conf").read_bytes(),
        VULKAN: (device / "vendor-vulkan/vulkan.j72s.so").read_bytes(),
        "vendor/firmware/regulatory.db": (regdb / "regulatory.db.bin").read_bytes(),
        "vendor/firmware/regulatory.db.p7s": (regdb / "regulatory.db.p7s").read_bytes(),
        "vendor/etc/init/init.j72s.modules.rc": (device / "init.j72s.modules.rc").read_bytes(),
        "vendor/etc/init/init.j72t.fs.rc": (device / "init.j72t.fs.rc").read_bytes(),
        "vendor/etc/fstab.j72t": (device / "fstab.j72t").read_bytes(),
        "vendor/etc/fstab.j72s.zram": (device / "android-stage/memory/fstab.j72s.zram").read_bytes(),
        "vendor/etc/init/allocator.rc": (external / "minigbm/cros_gralloc/aidl/allocator.rc").read_bytes(),
        "vendor/etc/init/hwc3-drm.rc": (external / "drm_hwcomposer/hwc3/hwc3-drm.rc").read_bytes(),
        "vendor/etc/ueventd.rc": (device / "ueventd.rc").read_bytes(),
        "vendor/etc/ueventd.j72s-lights.rc": (device / "android-hal/lights/ueventd.j72s-lights.rc").read_bytes(),
        "vendor/etc/ueventd.j72s-sensors.rc": (device / "android-stage/sensors/ueventd.j72s-sensors.rc").read_bytes(),
    })
    return inputs


def firmware_errors(system, vendor, inputs):
    errors = []
    link = read_fs(system, "stat /lib/firmware")
    if (b"Type: symlink" not in link or
            b'Fast link dest: "/vendor/firmware"' not in link.splitlines()):
        errors.append("Expected /lib/firmware to point to /vendor/firmware")
    names = [p.removeprefix("vendor") for p in inputs if p.startswith("vendor/firmware/")]
    for name in [*FW_DIRS, *names]:
        label = read_fs(vendor, f"ea_get -f /dev/stdout {name} security.selinux").rstrip(b"\0")
        if label != FW_LABEL.encode():
            errors.append(f"Wrong SELinux label for /vendor{name}")
    return errors


def hal_errors(system, vendor):
    errors = property_errors(read_fs(system, "cat /system/build.prop").decode().splitlines(),
                             SYSTEM_PROPERTIES)
    # Empty service contexts still need a mapper diagnostic, and must not
    # prevent the rest of the package and firmware checks from running.
    path = "/etc/selinux/vendor_service_contexts"
    info = read_fs(vendor, "stat " + path, allow_missing=True)
    contexts = []
    if b"Type: regular" in info and re.search(rb"\bSize:\s+[1-9]\d*", info):
        contexts = read_fs(vendor, "cat " + path).splitlines()
    bindings = [row.partition(b"#")[0].split() for row in contexts]
    mapper = [row[1:] for row in bindings if row and row[0] == b"mapper/minigbm"]
    if mapper != [[b"u:object_r:hal_graphics_mapper_service:s0"]]:
        errors.append("Missing, duplicate or incorrect mapper/minigbm service context")
    for name, expected in {**HAL_LABELS, TOUCH_IDC: "vendor_idc_file"}.items():
        if name in HAL_LABELS and not read_fs(vendor, "stat " + name, allow_missing=True):
            continue  # The required-file inventory reports absent binaries.
        label = read_fs(vendor, f"ea_get -f /dev/stdout {name} security.selinux").rstrip(b"\0")
        if label != f"u:object_r:{expected}:s0".encode():
            errors.append(f"Wrong SELinux label for /vendor{name}")
    for filename, (kind, name, version, interface, instance) in HAL_MANIFESTS.items():
        try:
            manifest = ET.fromstring(read_fs(vendor, "cat /etc/vintf/manifest/" + filename))
        except (ET.ParseError, ValueError):
            errors.append(f"Invalid HAL manifest {filename}")
            continue
        def matches(hal):
            if kind == "native" and not interface and hal.findall("fqname"):
                return (hal.get("format") == kind and hal.findtext("name") == name
                        and [f.text for f in hal.findall("fqname")] == [f"@{version}/{instance}"]
                        and all(v.text == version for v in hal.findall("version")))
            if (hal.get("format") != kind or hal.findtext("name") != name
                    or version not in [v.text for v in hal.findall("version")]):
                return False
            if interface and any(f.text == f"{interface}/{instance}" for f in hal.findall("fqname")):
                return True
            return any(i.findtext("name", "") == interface and
                       any(x.text == instance for x in i.findall("instance"))
                       for i in hal.findall("interface"))
        if manifest.get("type") != "device" or not any(matches(h) for h in manifest.findall("hal")):
            errors.append(f"Unexpected HAL service in {filename}")
    return errors


def root_errors(system):
    errors = []
    for name in ROOT_DIRS:
        stat = read_fs(system, "stat " + name, allow_missing=True)
        if b"Type: directory" not in stat:
            errors.append(f"Missing root directory {name}")
    for name, target in ROOT_LINKS.items():
        stat = read_fs(system, "stat " + name, allow_missing=True)
        if (b"Type: symlink" not in stat or
                f'Fast link dest: "{target}"'.encode() not in stat.splitlines()):
            errors.append(f"Expected {name} to point to {target}")
    return errors


def archive_errors(path, data):
    # ART may move DEX code into preoptimized files. Check the container and
    # resource chunks without assuming that every installed archive holds DEX.
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            bad = package.testzip()
            if bad is not None:
                return [f"Corrupt archive member in {path}: {bad}"]
            if path.endswith(".apk"):
                for name, chunk in (("AndroidManifest.xml", 3), ("resources.arsc", 2)):
                    if package.namelist().count(name) != 1:
                        return [f"Missing or duplicate {name} in {path}"]
                    info = package.getinfo(name)
                    with package.open(info) as stream:
                        header = stream.read(8)
                    if (len(header) != 8 or int.from_bytes(header[:2], "little") != chunk
                            or not 8 <= int.from_bytes(header[2:4], "little") < info.file_size
                            or int.from_bytes(header[4:], "little") != info.file_size):
                        return [f"Invalid resource header for {name} in {path}"]
    except (zipfile.BadZipFile, EOFError, RuntimeError, zlib.error) as exc:
        return [f"Invalid Android archive {path}: {exc}"]
    return []


def verify_images(folder, inputs):
    vendor, system = folder / "vendor.img", folder / "system.img"
    for image in (vendor, system):
        if not image.is_file() or image.is_symlink():
            raise ValueError(f"Expected a regular image: {image}")
        with image.open("rb") as stream:
            stream.seek(1080)
            if stream.read(2) != b"\x53\xef":
                raise ValueError(f"Expected raw ext4: {image}")
    props = read_fs(vendor, "cat /build.prop").decode().splitlines()
    errors = property_errors(props, dict(PROPERTIES, **{"ro.product.vendor.device": "j72t-port"}))
    errors.extend(property_errors(props, VENDOR_IMAGE_PROPERTIES))
    product = read_fs(system, "cat /system/product/etc/build.prop").decode().splitlines()
    errors.extend(property_errors(product, PRODUCT_PROPERTIES))
    errors.extend(root_errors(system))
    errors.extend(firmware_errors(system, vendor, inputs))
    errors.extend(hal_errors(system, vendor))
    path = "/etc/selinux/vendor_file_contexts"
    info = read_fs(vendor, "stat " + path, allow_missing=True)
    swap_rules = []
    if b"Type: regular" in info and re.search(rb"\bSize:\s+[1-9]\d*", info):
        for line in read_fs(vendor, "cat " + path).splitlines():
            rule = line.partition(b"#")[0].split()
            if rule and rule[0] == b"/dev/block/zram0":
                swap_rules.append(rule[1:])
    if swap_rules != [[b"u:object_r:swap_block_device:s0"]]:
        errors.append("Expected a single swap_block_device label for /dev/block/zram0")
    # Android's system-as-root filesystem places system files below /system.
    for path in sorted(set(FILES).union(inputs)):
        part, _, tail = path.partition("/")
        image, name = (vendor, "/" + tail) if part == "vendor" else (system, "/" + path)
        stat = read_fs(image, "stat " + name, allow_missing=True)
        if b"Type: regular" not in stat or not re.search(rb"\bSize:\s+[1-9]\d*", stat):
            errors.append(f"Expected nonempty regular file: {path}")
            continue
        if path in ARM64 or path in inputs or path in UI_ARCHIVES:
            data = read_fs(image, "cat " + name)
            if path in UI_ARCHIVES:
                errors.extend(archive_errors(path, data))
            if path in ARM64:
                check_elf(data, path)
            if path in inputs and data != inputs[path]:
                errors.append(f"Different from staged file: {path}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true", help="Check the J72t desktop profile")
    parser.add_argument("--aosp", type=Path, default=Path(os.environ.get("J72T_WORK", ".")) / Path("aosp"))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", type=Path, help="AOSP OUT_DIR")
    mode.add_argument("--images", type=Path, help="Folder containing raw system.img and vendor.img")
    args = parser.parse_args()
    device = args.aosp / "device/apple/j72t-port"
    driver = device / "vendor-vulkan/vulkan.j72s.so"
    inputs = staged_inputs(device)
    required = set(FILES).union(inputs)
    target = "j72t_desktop" if args.desktop else "j72t_ui"
    desktop_features = {
        f"vendor/etc/permissions/android.software.{name}.xml"
        for name in ("freeform_window_management", "picture_in_picture")
    }
    if args.desktop:
        required.update(desktop_features)
    check_elf(inputs[VULKAN], VULKAN)
    symbols = subprocess.check_output(["readelf", "--dyn-syms", "-W", str(driver)], text=True)
    if not re.search(r"OBJECT\s+GLOBAL\s+DEFAULT\s+\d+\s+HMI$", symbols, re.M):
        raise ValueError("Missing exported Vulkan HAL module descriptor")
    if not inputs[FIRMWARE]:
        raise ValueError("Empty GPU firmware")
    if args.plan:
        paths = set((args.plan / "target/product/j72t-port/.installable_files").read_text().split())
        vars_file = args.plan / f"soong/soong.{target}.extra.variables"
        config = json.loads(vars_file.read_text())
        errors = property_errors(config["PRODUCT_VENDOR_PROPERTIES"], PROPERTIES)
        soong = json.loads((args.plan / f"soong/soong.{target}.variables").read_text())
        if args.desktop:
            errors.extend(property_errors(config["PRODUCT_VENDOR_PROPERTIES"], {"ro.config.low_ram": "false"}))
        for values, key, value in (
                (config, "ScreenDensity", "320"), (config, "TargetBoots16K", True),
                (soong, "AAPTCharacteristics", "tablet"), (soong, "AAPTPreferredConfig", "xhdpi"),
                (soong, "DeviceMaxPageSizeSupported", "16384")):
            if values.get(key) != value:
                errors.append(f"Expected {key}={value}, found {values.get(key)!r}")
        errors.extend(property_errors(config["PRODUCT_SYSTEM_PROPERTIES"], SYSTEM_PROPERTIES))
        errors.extend("Not planned: " + path for path in sorted(required - paths))
    else:
        errors = verify_images(args.images, inputs)
        if args.desktop:
            vendor = args.images / "vendor.img"
            props = read_fs(vendor, "cat /build.prop").decode().splitlines()
            errors.extend(property_errors(props, {"ro.config.low_ram": "false"}))
            for path in sorted(desktop_features):
                content = read_fs(vendor, "cat " + path[len("vendor"):], allow_missing=True)
                if not content or not any(feature.get("name") == Path(path).stem
                                          for feature in ET.fromstring(content).findall("feature")):
                    errors.append("Missing desktop feature: " + path)
    print(json.dumps({"scope": "plan" if args.plan else "images", "runtime_tested": False,
                      "required_paths": len(required), "firmware_link_and_labels_checked": bool(args.images),
                      "staged_sha256": {
                          key: hashlib.sha256(value).hexdigest() for key, value in inputs.items()},
                      "errors": errors}, indent=2))
    return int(bool(errors))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, subprocess.CalledProcessError, ValueError, ET.ParseError) as exc:
        sys.exit(str(exc))
