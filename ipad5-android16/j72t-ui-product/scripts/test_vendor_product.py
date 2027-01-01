import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from shlex import split as split_words
from xml.etree import ElementTree

from stage_j72s_firmware import FIRMWARE
from vendor_modules import AUDIO_DRIVERS, COPROCESSOR_DRIVERS, DRIVERS, WIRELESS_DRIVERS


REPO = Path(__file__).resolve().parent.parent
DEVICE = Path("device/apple/j72t-port")
MODULES = DRIVERS + COPROCESSOR_DRIVERS + AUDIO_DRIVERS + WIRELESS_DRIVERS
AUDIO_PRIMARY = Path("hardware/interfaces/audio/aidl/default/primary")
BLUETOOTH_DEFAULT = Path("hardware/interfaces/bluetooth/aidl/default")
SENSORS = Path("android-stage/sensors")
WIFI = Path("android-stage/wifi")
REGDB = {"regulatory.db", "regulatory.db.p7s", "regulatory.db.LICENSE"}


@unittest.skipUnless(shutil.which("make"), "GNU Make is required")
class VendorProductTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.device = self.root / DEVICE
        for path in (
            "AndroidProducts.mk", "j72t_vendor.mk", "j72t_ui.mk", "BoardConfig.mk",
            "vendor-inputs.mk", "j72t_desktop.mk",
            "manifest.xml", "ueventd.rc", "init.j72s.modules.rc",
            "fstab.j72t", "init.j72t.fs.rc",
            "android-hal/BoardConfigJ72sHal.mk", "android-hal/j72s-hal.mk",
        ):
            destination = self.device / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / path, destination)
        for path in (
            "vendor-vulkan/Android.bp", "vendor-vulkan/vulkan.j72s.so",
            *(f"vendor-inputs/modules/{name}.ko" for name in MODULES),
            *(f"vendor-inputs/firmware/{name}" for name in FIRMWARE),
        ):
            destination = self.device / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text("fixture\n", encoding="utf-8")
        base = self.root / "aosp/product/base_vendor.mk"
        base.parent.mkdir(parents=True)
        base.write_text("PRODUCT_PACKAGES += selinux_policy_vendor\n", encoding="utf-8")
        (base.parent / "core_64_bit_only.mk").write_text(
            "PRODUCT_PACKAGES += init.zygote64.rc\n"
            "PRODUCT_VENDOR_PROPERTIES += ro.zygote=zygote64 dalvik.vm.dex2oat64.enabled=true\n",
            encoding="utf-8",
        )
        (base.parent / "full_base.mk").write_text(
            "PRODUCT_DEVICE := generic\nPRODUCT_BRAND := generic\n", encoding="utf-8",
        )
        (base.parent / "updatable_apex.mk").touch()
        primary = self.root / AUDIO_PRIMARY
        primary.mkdir(parents=True)
        for file in ("alsa_endpoint.c", "alsa_endpoint.h"):
            shutil.copyfile(REPO / "android-stage" / file, primary / file)
        for file in ("alsa_controls.c", "alsa_controls.h"):
            shutil.copyfile(REPO / "android-stage/audio-primary" / file, primary / file)
        bluetooth = self.root / BLUETOOTH_DEFAULT
        bluetooth.mkdir(parents=True)
        for file in ("j72s_hci_transport.cpp", "j72s_hci_transport.h"):
            shutil.copyfile(REPO / "android-stage/bluetooth" / file, bluetooth / file)
        (self.root / "check.mk").write_text(
            f"LOCAL_DIR := {DEVICE.as_posix()}\n"
            "TARGET_PRODUCT ?= j72t_vendor\n"
            "SRC_TARGET_DIR := aosp\n"
            "inherit-product = $(eval include $(strip $(1)))\n"
            "soong_config_set = $(eval soong_$(1)_$(2) := $(3))\n"
            "soong_config_set_bool = $(eval soong_$(1)_$(2) := $(3))\n"
            "include $(LOCAL_DIR)/AndroidProducts.mk\n"
            "include $(LOCAL_DIR)/BoardConfig.mk\n"
            "include $(filter %/$(TARGET_PRODUCT).mk,$(PRODUCT_MAKEFILES))\n"
            "check:\n"
            "\t@printf '%s\\n' '$(COMMON_LUNCH_CHOICES)' '$(PRODUCT_PACKAGES)' "
            "'$(BOARD_VENDOR_KERNEL_MODULES_LOAD)' '$(PRODUCT_COPY_FILES)' "
            "'$(DEVICE_MANIFEST_FILE)' '$(PRODUCT_MAX_PAGE_SIZE_SUPPORTED)' "
            "'$(PRODUCT_BUILD_VENDOR_IMAGE) $(PRODUCT_BUILD_BOOT_IMAGE) "
            "$(BOARD_VENDORIMAGE_FILE_SYSTEM_TYPE) $(TARGET_USERIMAGES_SPARSE_EXT_DISABLED) "
            "$(TARGET_SUPPORTS_64_BIT_APPS) $(TARGET_SUPPORTS_32_BIT_APPS)' "
            "'$(BOARD_VENDOR_SEPOLICY_DIRS)' "
            "'$(soong_wifi_hal_interface_combinations)' "
            "'$(soong_wpa_supplicant_8_wifi_hidl_unified_supplicant_service_rc_entry) "
            "$(soong_wpa_supplicant_8_wpa_build_hostapd)' '$(PRODUCT_VENDOR_PROPERTIES)'\n"
            "identity:\n"
            "\t@printf '%s\\n' '$(PRODUCT_NAME)' '$(PRODUCT_DEVICE)' "
            "'$(PRODUCT_MODEL)' '$(TARGET_BOARD_PLATFORM)'\n"
            "firmware:\n"
            "\t@printf '%s\\n' '$(BOARD_ROOT_EXTRA_SYMLINKS)' '$(BOARD_KERNEL_CMDLINE)'\n"
            "panel:\n"
            "\t@printf '%s\\n' '$(TARGET_SCREEN_DENSITY)' '$(PRODUCT_CHARACTERISTICS)' "
            "'$(PRODUCT_AAPT_PREF_CONFIG)' '$(TARGET_BOOTS_16K)' '$(PRODUCT_MAX_PAGE_SIZE_SUPPORTED)'\n"
            "mount-points:\n"
            "\t@printf '%s\\n' '$(BOARD_ROOT_EXTRA_FOLDERS)' '$(BOARD_USES_METADATA_PARTITION)'\n"
            "overlays:\n"
            "\t@printf '%s\\n' '$(PRODUCT_PACKAGE_OVERLAYS)'\n"
            "debug-packages:\n"
            "\t@printf '%s\\n' '$(PRODUCT_PACKAGES_DEBUG)'\n"
            "startup:\n"
            "\t@printf '%s\\n' '$(PRODUCT_COPY_FILES)' '$(PRODUCT_DEXPREOPT_SPEED_APPS)'\n"
            "ui:\n"
            "\t@printf '%s\\n' '$(PRODUCT_NAME)' '$(PRODUCT_DEVICE)' '$(TARGET_BOARD_PLATFORM)' "
            "'$(PRODUCT_BUILD_SYSTEM_IMAGE) $(PRODUCT_BUILD_VENDOR_IMAGE) "
            "$(PRODUCT_BUILD_PRODUCT_IMAGE) $(PRODUCT_BUILD_SYSTEM_EXT_IMAGE)' "
            "'$(BOARD_SYSTEMIMAGE_FILE_SYSTEM_TYPE)' '$(PRODUCT_PACKAGES)'\n",
            encoding="utf-8",
        )

    def read_target(self, target="check", product="j72t_vendor"):
        return subprocess.run(
            ["make", "--no-print-directory", "-f", "check.mk", f"TARGET_PRODUCT={product}", target],
            cwd=self.root, capture_output=True, text=True,
        )

    def test_ui_loads_nco_clock_before_mca(self):
        (self.device / "vendor-inputs/modules/clk-apple-nco.ko").touch()
        result = self.read_target(product="j72t_ui")
        self.assertEqual(result.returncode, 0, result.stderr)
        modules = [Path(item).stem for item in result.stdout.splitlines()[2].split()]
        expected = list(MODULES)
        expected.insert(expected.index("snd-soc-apple-s8000-mca"), "clk-apple-nco")
        self.assertEqual(modules, expected)

    def test_product_identifies_j72t_and_s8003(self):
        result = self.read_target("identity")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "j72t_vendor", "j72t-port", "iPad (5th generation) J72t", "s8003",
        ])

    def test_desktop_keeps_board_and_limits_windows_without_disabling_multitasking(self):
        desktop = "j72t_desktop"
        (self.device / "vendor-inputs/modules/clk-apple-nco.ko").touch()
        ui = self.read_target("ui", desktop)
        self.assertEqual(ui.returncode, 0, ui.stderr)
        self.assertEqual(ui.stdout.splitlines()[:5], [
            desktop, "j72t-port", "s8003", "true true false false", "ext4"])
        for app in ("Launcher3QuickStep", "SystemUI", "Settings"):
            self.assertIn(app, ui.stdout.split())
        for product in (desktop, "j72t_ui"):
            result = self.read_target("check", product)
            self.assertEqual(result.returncode, 0, result.stderr)
            fields = result.stdout.splitlines()
            self.assertIn("clk-apple-nco.ko", fields[2])
            self.assertIn("dalvik.vm.heapgrowthlimit=128m", fields[-1])
            self.assertEqual([v for v in fields[-1].split() if v.startswith("ro.config.low_ram=")],
                             ["ro.config.low_ram=" + ("false" if product == desktop else "true")])
            for feature in ("picture_in_picture", "freeform_window_management"):
                self.assertEqual(f"vendor/etc/permissions/android.software.{feature}.xml" in fields[3],
                                 product == desktop)
            self.assertEqual(self.read_target("overlays", product).stdout.strip(),
                             str(DEVICE / "desktop-overlay") if product == desktop else "")
        config = REPO / "desktop-overlay/frameworks/base/core/res/res/values/config.xml"
        values = {e.get("name"): e.text for e in ElementTree.parse(config).getroot()}
        for key in ("config_isDesktopModeSupported", "config_canInternalDisplayHostDesktops",
                    "config_supportsMultiWindow", "config_supportsSplitScreenMultiWindow",
                    "config_dragToMaximizeInDesktopMode"):
            self.assertEqual(values[key], "true")
        self.assertEqual(values["config_maxDesktopWindowingActiveTasks"], "2")

    def test_ui_product_keeps_j72t_identity_and_packages_the_framework_ui(self):
        result = self.read_target("ui", "j72t_ui")
        self.assertEqual(result.returncode, 0, result.stderr)
        name, device, platform, images, filesystem, packages = result.stdout.splitlines()
        self.assertEqual((name, device, platform), ("j72t_ui", "j72t-port", "s8003"))
        self.assertEqual(images, "true true false false")
        self.assertEqual(filesystem, "ext4")
        self.assertTrue({"Launcher3QuickStep", "Settings", "SystemUI"}.issubset(packages.split()))

    def test_launcher_widget_and_startup_compilation(self):
        for product in ("j72t_ui", "j72t_desktop"):
            result = self.read_target("startup", product)
            self.assertEqual(result.returncode, 0, result.stderr)
            files, speed = result.stdout.splitlines()
            xml = "android.software.app_widgets.xml"
            self.assertEqual(files.split().count(
                f"frameworks/native/data/etc/{xml}:vendor/etc/permissions/{xml}"), 1)
            self.assertCountEqual(speed.split(), ["SystemUI", "Launcher3QuickStep", "Settings",
                                                  "TeleService", "LatinIME", "DeskClock"])

    def test_ui_can_find_vendor_firmware_with_or_without_boot_argument(self):
        result = self.read_target("firmware", "j72t_ui")
        self.assertEqual(result.returncode, 0, result.stderr)
        links, arguments = result.stdout.splitlines()
        self.assertEqual([x for x in links.split() if x.endswith(":lib/firmware")],
                         ["/vendor/firmware:lib/firmware"])
        self.assertIn("firmware_class.path=/vendor/firmware", arguments.split())
        baseline = self.read_target("firmware", "j72t_vendor")
        self.assertEqual(baseline.returncode, 0, baseline.stderr)
        self.assertNotIn(":lib/firmware", baseline.stdout)

    def test_ui_uses_panel_density_and_native_kernel_page_size(self):
        result = self.read_target("panel", "j72t_ui")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["320", "tablet", "xhdpi", "true", "16384"])
        vendor = self.read_target("panel", "j72t_vendor")
        self.assertEqual(vendor.returncode, 0, vendor.stderr)
        self.assertEqual(vendor.stdout.splitlines(), ["", "", "", "true", "16384"])

    def test_ui_reserves_metadata_without_claiming_a_partition(self):
        for product, count in (("j72t_ui", 1), ("j72t_vendor", 0)):
            with self.subTest(product=product):
                result = self.read_target("mount-points", product)
                self.assertEqual(result.returncode, 0, result.stderr)
                folders, partition = result.stdout.splitlines()
                self.assertEqual(folders.split().count("metadata"), count)
                self.assertEqual(partition, "")

    def test_ui_uses_only_the_16k_aligned_arm64_runtime(self):
        result = self.read_target("check", "j72t_ui")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual([p for p in lines[1].split() if p.startswith("init.zygote")],
                         ["init.zygote64.rc"])
        self.assertEqual(lines[6].split()[-2:], ["true", "false"])
        self.assertIn("dalvik.vm.dex2oat64.enabled=true", lines[-1].split())
        self.assertEqual([p for p in lines[-1].split() if p.startswith("ro.zygote=")],
                         ["ro.zygote=zygote64"])
        product = (self.device / "j72t_ui.mk").read_text()
        self.assertLess(product.index("/core_64_bit_only.mk"), product.index("/full_base.mk"))

    def test_display_probe_only_in_ui_debug_packages(self):
        for product, count in (("j72t_vendor", 0), ("j72t_ui", 1)):
            result = self.read_target("debug-packages", product)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.split().count("j72t-display-probe"), count)
        self.assertNotIn("j72t-display-probe", self.read_target("ui", "j72t_ui").stdout.split())

    def test_ui_selects_system_angle_and_board_vulkan(self):
        result = self.read_target("check", "j72t_ui")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        properties = lines[-1].split()
        self.assertEqual([p for p in properties if p.startswith("ro.hardware.egl=")],
                         ["ro.hardware.egl=angle"])
        self.assertEqual([p for p in properties if p.startswith("ro.hardware.vulkan=")],
                         ["ro.hardware.vulkan=j72s"])
        self.assertEqual([p for p in properties if p.startswith("ro.surface_flinger.default_composition_pixel_format=")],
                         ["ro.surface_flinger.default_composition_pixel_format=5"])
        self.assertIn("vulkan.j72s", lines[1].split())

    def test_product_wires_vendor_modules_and_verified_firmware_inventory(self):
        result = self.read_target()
        self.assertEqual(result.returncode, 0, result.stderr)
        lunch, packages, modules, copies, manifest, pages, images, policies, *_ = result.stdout.splitlines()
        self.assertEqual(lunch.split(), [
            "j72t_vendor-aosp_current-userdebug", "j72t_ui-aosp_current-userdebug",
            "j72t_desktop-aosp_current-userdebug",
        ])
        self.assertEqual(policies.split(), [(DEVICE / path).as_posix() for path in (
            "android-hal/lights/sepolicy",
            "android-hal/power/sepolicy",
            "android-hal/graphics/sepolicy",
            "android-stage/sensors/sepolicy",
            "android-stage/firmware/sepolicy",
            "android-stage/memory/sepolicy",
        )])
        self.assertTrue({
            "selinux_policy_vendor", "android.hardware.light-service.j72s",
            "android.hardware.composer.hwc3-service.drm",
            "android.hardware.graphics.allocator-service.minigbm", "mapper.minigbm", "vulkan.j72s",
            "com.android.hardware.audio",
            "toolbox_vendor",
        }.issubset(packages.split()))
        self.assertEqual([Path(item).stem for item in modules.split()], list(MODULES))
        paths = dict(value.split(":") for value in copies.split())
        self.assertEqual(
            {value.removeprefix("vendor/firmware/") for value in paths.values()
             if value.startswith("vendor/firmware/")},
            set(FIRMWARE) | REGDB,
        )
        self.assertEqual(paths[(DEVICE / "ueventd.rc").as_posix()], "vendor/etc/ueventd.rc")
        idc = "iPad6_11_Touchscreen.idc"
        self.assertEqual(paths[(DEVICE / "android-hal/input" / idc).as_posix()],
                         f"vendor/usr/idc/{idc}")
        touch_features = "android.hardware.touchscreen.multitouch.distinct.xml"
        self.assertEqual(paths[f"frameworks/native/data/etc/{touch_features}"],
                         f"vendor/etc/permissions/{touch_features}")
        loader = "init.j72s.modules.rc"
        self.assertEqual(paths[(DEVICE / loader).as_posix()], f"vendor/etc/init/{loader}")
        rc = (REPO / loader).read_text(encoding="utf-8")
        self.assertIn("on early-init && property:ro.debuggable=1 && "
                      "property:ro.product.vendor.device=j72t-port && property:ro.board.platform=s8003\n"
                      "    export PVR_I_WANT_A_BROKEN_VULKAN_DRIVER 1\n", rc)
        self.assertEqual(rc.count("PVR_I_WANT_A_BROKEN_VULKAN_DRIVER"), 1)
        self.assertIn("exec_start vendor.j72s-modules", rc)
        self.assertIn("--all=/vendor/lib/modules/modules.load", rc)
        for rel in ("etc/init/init.j72t.fs.rc", "etc/fstab.j72t"):
            self.assertEqual(paths[(DEVICE / Path(rel).name).as_posix()], f"vendor/{rel}")
        actions = [line.strip() for line in (REPO / "init.j72t.fs.rc").read_text().splitlines()
                   if line.strip() and not line.lstrip().startswith("#")]
        self.assertEqual(actions, [
            "on late-fs && property:ro.boot.hardware=j72t && property:ro.boot.fstab_suffix=j72t",
            "mount_all /vendor/etc/fstab.j72t --late",
        ])
        rows = [line.split() for line in (REPO / "fstab.j72t").read_text().splitlines()]
        self.assertEqual(rows, [
            [f"/dev/block/loop{i}", "/" + name, "ext4",
             "ro,noload" if i < 2 else "noatime,nosuid,nodev", "wait,first_stage_mount"]
            for i, name in enumerate(("system", "vendor", "data", "metadata"))
        ])
        policy = REPO / "android-stage/audio-primary/audio_policy_configuration.xml"
        includes = {
            element.get("href")
            for element in ElementTree.parse(policy).iter("{http://www.w3.org/2001/XInclude}include")
        }
        self.assertEqual(includes, {
            "primary_audio_policy_configuration.xml", "r_submix_audio_policy_configuration.xml",
            "bluetooth_audio_policy_configuration_7_0.xml", "audio_policy_volumes.xml",
            "default_volume_tables.xml",
        })
        self.assertTrue({
            f"vendor/etc/{name}" for name in includes | {"audio_policy_configuration.xml",
                                                        "audio_effects_config.xml"}
        }.issubset(paths.values()))
        for name in ("r_submix_audio_policy_configuration.xml",
                     "bluetooth_audio_policy_configuration_7_0.xml"):
            relative = DEVICE / "android-stage/audio-primary" / name
            self.assertEqual(paths[relative.as_posix()], f"vendor/etc/{name}")
            profiles = ElementTree.parse(REPO / "android-stage/audio-primary" / name).iter("profile")
            self.assertTrue(all("name" not in profile.attrib for profile in profiles))
        self.assertEqual(ElementTree.parse(self.root / manifest).getroot().get("target-level"), "202504")
        self.assertEqual(pages, "16384")
        self.assertEqual(images, "true false ext4 true true true")

    def test_low_ram_settings_and_zram_are_packaged_in_vendor(self):
        result = self.read_target()
        self.assertEqual(result.returncode, 0, result.stderr)
        _, _, _, copies, *_, properties = result.stdout.splitlines()
        self.assertTrue({
            "ro.config.low_ram=true", "dalvik.vm.heapgrowthlimit=128m", "dalvik.vm.heapsize=256m",
        }.issubset(properties.split()))
        paths = dict(value.split(":") for value in copies.split())
        memory = Path("android-stage/memory")
        fstab = "fstab.j72s.zram"
        rc = "init.j72s.memory.rc"
        self.assertEqual(paths[(DEVICE / memory / fstab).as_posix()], f"vendor/etc/{fstab}")
        self.assertEqual(paths[(DEVICE / memory / rc).as_posix()], f"vendor/etc/init/{rc}")
        entries = [line.split() for line in (REPO / memory / fstab).read_text().splitlines()
                   if line.strip() and not line.startswith("#")]
        self.assertEqual(len(entries), 1)
        device, mount_point, fs_type, mount_flags, fs_mgr_flags = entries[0]
        self.assertEqual((device, mount_point, fs_type, mount_flags),
                         ("/dev/block/zram0", "none", "swap", "defaults"))
        self.assertNotIn(b"\r", (REPO / memory / fstab).read_bytes())
        self.assertEqual((REPO / memory / "sepolicy/file_contexts").read_text().split(),
                         [device, "u:object_r:swap_block_device:s0"])
        self.assertEqual(set(fs_mgr_flags.split(",")),
                         {"wait", "zramsize=805306368", "max_comp_streams=-1", "swapprio=100"})
        self.assertIn(f"on post-fs-data\n    swapon_all /vendor/etc/{fstab}",
                      (REPO / memory / rc).read_text())

    def test_sensor_service_is_packaged_with_discovery_permissions(self):
        result = self.read_target()
        self.assertEqual(result.returncode, 0, result.stderr)
        _, packages, _, copies, _, _, _, policies, *_ = result.stdout.splitlines()
        service = "android.hardware.sensors-service.j72s"
        self.assertIn(service, packages.split())
        self.assertIn((DEVICE / SENSORS / "sepolicy").as_posix(), policies.split())
        paths = dict(value.split(":") for value in copies.split())
        rules = "ueventd.j72s-sensors.rc"
        self.assertEqual(paths[(DEVICE / SENSORS / rules).as_posix()], f"vendor/etc/{rules}")
        self.assertIn(f"import /vendor/etc/{rules}", (REPO / "ueventd.rc").read_text())
        for kind in ("accelerometer", "gyroscope", "barometer", "light"):
            feature = f"android.hardware.sensor.{kind}.xml"
            self.assertEqual(paths[f"frameworks/native/data/etc/{feature}"],
                             f"vendor/etc/permissions/{feature}")
        hal = ElementTree.parse(REPO / SENSORS / f"{service}.xml").getroot().find("hal")
        self.assertEqual(hal.get("format"), "aidl")
        self.assertEqual(hal.findtext("name"), "android.hardware.sensors")
        self.assertEqual(hal.findtext("version"), "3")
        self.assertEqual(hal.findtext("fqname"), "ISensors/default")
        rc = (REPO / SENSORS / f"{service}.rc").read_text()
        self.assertIn(f"/vendor/bin/hw/{service}", rc)
        self.assertIn("interface aidl android.hardware.sensors.ISensors/default", rc)

    def test_usb_host_and_adb_functionfs_are_packaged(self):
        result = self.read_target()
        self.assertEqual(result.returncode, 0, result.stderr)
        _, _, _, copies, *_ = result.stdout.splitlines()
        paths = dict(value.split(":") for value in copies.split())
        rc = Path("android-stage/usb/init.j72s.usb.rc")
        self.assertEqual(paths[(DEVICE / rc).as_posix()], f"vendor/etc/init/{rc.name}")
        host = "android.hardware.usb.host.xml"
        self.assertEqual(paths[f"frameworks/native/data/etc/{host}"], f"vendor/etc/permissions/{host}")

        commands = [split_words(line, comments=True) for line in (REPO / rc).read_text().splitlines()]
        commands = [command for command in commands if command]
        self.assertEqual(commands[0], ["on", "post-fs"])
        self.assertIn(["mkdir", "/config/usb_gadget/g1/functions/ffs.adb"], commands)
        self.assertIn(["mkdir", "/config/usb_gadget/g1/configs/b.1/strings/0x409", "0770", "root", "root"], commands)
        self.assertEqual(commands[-3][:4], ["mount", "functionfs", "adb", "/dev/usb-ffs/adb"])
        self.assertEqual(sum(command[0] == "mount" for command in commands), 1)
        self.assertEqual([command for command in commands if command[0] == "setprop"], [
            ["setprop", "sys.usb.controller", "20c100000.usbdev"],
            ["setprop", "sys.usb.configfs", "1"],
        ])
        self.assertTrue({command[0] for command in commands} <= {"on", "mkdir", "write", "mount", "setprop"})

    def test_samsung_firmware_filenames_cannot_satisfy_the_j72t_product(self):
        for file in ("brcm/BCM.apple,j72t.hcd", "apple/j72t-fwstart.z2fw"):
            with self.subTest(file=file):
                j72t = self.device / "vendor-inputs/firmware" / file
                j72s = j72t.with_name(j72t.name.replace("j72t", "j72s"))
                j72t.rename(j72s)
                result = self.read_target()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(file, result.stderr)
                j72s.rename(j72t)

    def test_power_service_registers_board_capabilities(self):
        result = self.read_target()
        self.assertEqual(result.returncode, 0, result.stderr)
        packages = result.stdout.splitlines()[1].split()
        service = "android.hardware.power-service.j72t"
        self.assertIn(service, packages)
        self.assertNotIn("android.hardware.power-service.example", packages)
        power = REPO / "android-stage/power"
        hal = ElementTree.parse(power / "power-j72t.xml").getroot().find("hal")
        self.assertEqual(hal.get("format"), "aidl")
        self.assertEqual(hal.findtext("name"), "android.hardware.power")
        self.assertEqual(hal.findtext("version"), "6")
        self.assertEqual(hal.findtext("fqname"), "IPower/default")
        self.assertIn(f"/vendor/bin/hw/{service}", (power / "power-j72t.rc").read_text())
        self.assertIn(f'name: "{service}"', (power / "Android.bp").read_text())

    def test_health_service_packages_one_battery_and_charger_registration(self):
        result = self.read_target()
        self.assertEqual(result.returncode, 0, result.stderr)
        _, packages, _, _, _, _, _, policies, *_ = result.stdout.splitlines()
        service = "android.hardware.health-service.j72s"
        self.assertIn(service, packages.split())
        self.assertNotIn("android.hardware.health-service.example", packages.split())
        power = Path("android-hal/power")
        self.assertIn((DEVICE / power / "sepolicy").as_posix(), policies.split())
        hal = ElementTree.parse(REPO / power / f"{service}.xml").getroot().find("hal")
        self.assertEqual(hal.get("format"), "aidl")
        self.assertEqual(hal.findtext("name"), "android.hardware.health")
        self.assertEqual(hal.findtext("version"), "4")
        self.assertEqual(hal.findtext("fqname"), "IHealth/default")
        rc = (REPO / power / f"{service}.rc").read_text()
        path = f"/vendor/bin/hw/{service}"
        self.assertIn(f"service vendor.health-default {path}\n", rc)
        self.assertIn("interface aidl android.hardware.health.IHealth/default", rc)
        self.assertIn(f"service vendor.charger {path} --charger\n", rc)

    def test_bluetooth_service_and_radio_features_are_packaged(self):
        result = self.read_target()
        self.assertEqual(result.returncode, 0, result.stderr)
        _, packages, _, copies, *_ = result.stdout.splitlines()
        self.assertIn("android.hardware.bluetooth-service.default", packages.split())
        paths = dict(value.split(":") for value in copies.split())
        for kind in ("bluetooth", "bluetooth_le"):
            feature = f"android.hardware.{kind}.xml"
            self.assertEqual(paths[f"frameworks/native/data/etc/{feature}"],
                             f"vendor/etc/permissions/{feature}")

    def test_missing_bluetooth_sources_fail_before_packaging(self):
        (self.root / BLUETOOTH_DEFAULT / "j72s_hci_transport.h").unlink()
        result = self.read_target()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("scripts/stage-j72s-bluetooth.sh", result.stderr)

    def test_wifi_services_use_one_kernel_netdev_and_signed_regdb(self):
        result = self.read_target()
        self.assertEqual(result.returncode, 0, result.stderr)
        _, packages, _, copies, _, _, _, _, combinations, daemons, _ = result.stdout.splitlines()
        self.assertTrue({"android.hardware.wifi-service", "libwifi-hal-j72s",
                         "wpa_supplicant", "hostapd"}.issubset(packages.split()))
        self.assertEqual(combinations, "{{{STA, AP}, 1}}")
        self.assertEqual(daemons, "true true")
        paths = dict(value.split(":") for value in copies.split())
        self.assertEqual(paths[(DEVICE / WIFI / "j72s-vendor-hal.xml").as_posix()],
                         "vendor/etc/wifi/vendor_hals/j72s.xml")
        self.assertEqual(paths[(DEVICE / WIFI / "init.j72s.wifi.rc").as_posix()],
                         "vendor/etc/init/init.j72s.wifi.rc")
        self.assertEqual(paths["frameworks/native/data/etc/android.hardware.wifi.xml"],
                         "vendor/etc/permissions/android.hardware.wifi.xml")
        for source, target in (("regulatory.db.bin", "regulatory.db"),
                               ("regulatory.db.p7s", "regulatory.db.p7s")):
            path = WIFI / "regdb" / source
            self.assertEqual(paths[(DEVICE / path).as_posix()], f"vendor/firmware/{target}")
            self.assertGreater((REPO / path).stat().st_size, 0)
        loader = ElementTree.parse(REPO / WIFI / "j72s-vendor-hal.xml").getroot()
        self.assertEqual(loader.findtext("path"), "/vendor/lib64/libwifi-hal-j72s.so")
        self.assertEqual(loader.findtext("primary"), "1")

    def test_j72t_supplicant_skips_unsupported_p2p_device(self):
        overlay = WIFI / "wpa_supplicant_overlay.conf"
        config = (REPO / overlay).read_text().splitlines()
        self.assertEqual([s.strip() for s in config if s.strip() and not s.startswith("#")],
                         ["p2p_disabled=1"])
        for product in ("j72t_vendor", "j72t_ui"):
            with self.subTest(product=product):
                result = self.read_target("check", product)
                self.assertEqual(result.returncode, 0, result.stderr)
                copies = result.stdout.splitlines()[3].split()
                dest = "vendor/etc/wifi/" + overlay.name
                self.assertEqual([s for s in copies if s.endswith(":" + dest)],
                                 [f"{(DEVICE / overlay).as_posix()}:{dest}"])
                self.assertFalse(any("android.hardware.wifi.direct.xml" in s for s in copies))

    def test_j72t_audio_features_match_attached_routes(self):
        audio = Path("android-stage/audio-primary")
        source = audio / "j72t-audio-features.xml"
        features = ElementTree.parse(REPO / source).getroot()
        self.assertEqual(features.tag, "permissions")
        self.assertEqual([node.get("name") for node in features.findall("feature")],
                         ["android.hardware.audio.output", "android.hardware.microphone"])
        module = ElementTree.parse(REPO / audio / "primary_audio_policy_configuration.xml")
        routes = {(r.get("sources"), r.get("sink")) for r in module.findall("./routes/route")}
        self.assertTrue({("primary output", "Speaker"), ("Built-In Mic", "primary input")} <= routes)
        for product in ("j72t_vendor", "j72t_ui"):
            with self.subTest(product=product):
                result = self.read_target("check", product)
                self.assertEqual(result.returncode, 0, result.stderr)
                copies = result.stdout.splitlines()[3].split()
                dest = "vendor/etc/permissions/" + source.name
                self.assertEqual([s for s in copies if s.endswith(":" + dest)],
                                 [f"{(DEVICE / source).as_posix()}:{dest}"])

    def test_missing_audio_sources_fails_before_packaging(self):
        (self.root / AUDIO_PRIMARY / "alsa_controls.h").unlink()
        result = self.read_target()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("scripts/stage-j72s-audio.sh", result.stderr)

    def test_mic_is_attached_and_headphones_wait_for_an_external_connection(self):
        path = REPO / "android-stage/audio-primary/primary_audio_policy_configuration.xml"
        module = ElementTree.parse(path).getroot()
        attached = {item.text for item in module.findall("./attachedDevices/item")}
        self.assertEqual(attached, {"Speaker", "Built-In Mic"})
        devices = {port.get("tagName"): port for port in module.findall("./devicePorts/devicePort")}
        self.assertEqual(devices["Built-In Mic"].get("address"), "j72s-mic")
        self.assertEqual(devices["Wired Headphones"].get("type"), "AUDIO_DEVICE_OUT_WIRED_HEADPHONE")
        for name, mask in (("Built-In Mic", "AUDIO_CHANNEL_IN_STEREO"),
                           ("Wired Headphones", "AUDIO_CHANNEL_OUT_STEREO")):
            self.assertEqual(devices[name].find("profile").attrib, {
                "format": "AUDIO_FORMAT_PCM_16_BIT", "samplingRates": "48000", "channelMasks": mask,
            })
        routes = {route.get("sink"): route.get("sources") for route in module.findall("./routes/route")}
        self.assertEqual(routes, {"Speaker": "primary output", "Wired Headphones": "primary output",
                                  "primary input": "Built-In Mic"})

    def test_missing_coprocessor_firmware_fails_before_packaging(self):
        file = "apple/aop-ipad6f-ext.bin"
        (self.device / "vendor-inputs/firmware" / file).unlink()
        result = self.read_target()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(file, result.stderr)
