"""Regression checks for the disconnected One UI Home probe."""
from pathlib import Path
import runpy
import struct
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parent
result = runpy.run_path(str(ROOT / "check-home-launch.py"))["result"]
stage = runpy.run_path(str(ROOT / "home-compat/stage.py"))["stage"]
inventory = runpy.run_path(str(ROOT / "home-compat/check-members.py"))["inventory"]
APP = "com.sec.android.app.launcher"
START = f"100 678 ActivityManager 'Start proc 123:{APP}/u0a59 for top-activity'"
LOADED = "101 123 J72tHome 'Loaded 0 entries for SEC_FLOATING_FEATURE_'"
SHOWN = f"102 678 ActivityTaskManager 'Displayed {APP}/.activities.LauncherActivity for user 0'"
CRASH = (f"103 123 AndroidRuntime 'FATAL EXCEPTION: main\\nProcess: {APP}, PID: 123\\n"
         "java.lang.NoClassDefFoundError: Failed resolution of: Lcom/samsung/android/feature/SemFloatingFeature;\\n'")


class HomeProbe(unittest.TestCase):
    def test_policy_is_distinct_from_missing_members(self):
        policy = runpy.run_path(str(ROOT / "home-compat/scan-launcher.py"))["policy_findings"]
        with tempfile.TemporaryDirectory() as tmp:
            api = Path(tmp) / "api.csv"
            api.write_text("LA;-><init>()V,blocked,test-api\nLA;->f()Z,max-target-p\n"
                           "LA;->x:I,sdk,public-api\nLA;->y:I,unsupported\nLA;->z:I,blocked\n")
            found = policy(api, {"LA;-><init>()V": ["LA;-><init>()V"],
                                 "LA;->f()Z": ["LB;->f()Z"], "LA;->x:I": ["LA;->x:I"],
                                 "LA;->y:I": ["LA;->y:I"]})
            self.assertEqual(found["counts"], {"blocked": 1, "max_target": 1, "other_non_sdk": 1})
            self.assertEqual(found["sdk_references"], 1)
            item = found["findings"]["max_target"][0]
            self.assertEqual((item["reference"], item["declaration"]), ("LB;->f()Z", "LA;->f()Z"))

    def test_permission_sources_are_not_grants(self):
        perm = runpy.run_path(str(ROOT / "home-compat/scan-permissions.py"))
        manifest = ('E: permission (line=2)\n  A: android:name(1)="a"\n'
                    '  A: android:protectionLevel(2)=0x00000012\n'
                    'E: permission (line=3)\n  A: android:name(1)="b"\n')
        requested = "".join(f"uses-permission: name='{name}'\n" for name in "aabcd")
        rows = list(perm["compare"](requested, perm["declared"](manifest), {"c": 2}))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0], ("a", "Android", "signature", "0x12", True))
        self.assertEqual(rows[1][2], "normal")
        self.assertEqual(rows[2][1], "Home")
        self.assertEqual(rows[3][1], "other or absent")

    def test_instruction_index(self):
        read = runpy.run_path(str(ROOT / "home-compat/trace-references.py"))["instructions"]
        lines = [b"|[000b] test.App.run:()V",
                 b"|0000: invoke-static {v1}, Landroid/Test;.get:(I)Z // method@0001",
                 b"|0001: invoke-static {v2}, Landroid/Test;.get:(I)Z // method@0001",
                 b"|0002: sget-object v5, Landroid/Test;.state:Ljava/lang/String; // field@0001",
                 b"|0003: new-instance v0, Lother/Type; // type@0001",
                 b"|[00ab] test.App.run:(I)V",
                 b"|0000: check-cast v1, Landroid/Test; // type@0001"]
        found = read(lines, {"Landroid/Test;"})
        self.assertEqual(found["Landroid/Test;->get(I)Z"], {"test.App.run:()V invoke-static": 2})
        self.assertEqual(found["Landroid/Test;->state:Ljava/lang/String;"],
                         {"test.App.run:()V sget-object": 1})
        self.assertEqual(found["Landroid/Test;"]["test.App.run:(I)V check-cast"], 1)
        self.assertNotIn("Lother/Type;", found)

    def test_instruction_index_rejects_wrong_apk(self):
        trace = runpy.run_path(str(ROOT / "home-compat/trace-references.py"))["trace"]
        with self.assertRaisesRegex(ValueError, "different launcher"):
            trace(Path(__file__), {"inputs": [{"sha256": "wrong"}]}, ROOT, "unused")

    def test_inherited_lookup_and_constructor_rules(self):
        scan = runpy.run_path(str(ROOT / "home-compat/scan-launcher.py"))
        resolve = scan["resolve"]
        classes = {"Child": (["Parent", "Iface"], set()),
                   "Parent": ([], {"value:I", "<init>()V"}),
                   "Iface": (["Child"], {"query(I)Z"})}
        self.assertEqual(resolve(classes, "Child", "value:I"), "Parent")
        self.assertEqual(resolve(classes, "Child", "query(I)Z"), "Iface")
        self.assertIsNone(resolve(classes, "Child", "query()Z"))
        self.assertIsNone(resolve(classes, "Child", "<init>()V"))
        with self.assertRaisesRegex(ValueError, "Unsupported DEX"):
            scan["dex"](b"not-a-dex", True)

    def test_cached_scan_changes_with_content(self):
        scan = runpy.run_path(str(ROOT / "home-compat/scan-launcher.py"))["scan"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            apk = root / "app.apk"
            lib = root / "library.jar"
            data = b"dex\n039\0" + bytes(104)
            for path in [apk, lib]:
                with zipfile.ZipFile(path, "w") as out:
                    out.writestr("classes.dex", data)
            self.assertEqual(scan(apk, [lib], root)["cache_hits"], 0)
            self.assertEqual(scan(apk, [lib], root)["cache_hits"], 2)
            with zipfile.ZipFile(lib, "w") as out:
                out.writestr("classes.dex", data)
                out.writestr("classes2.dex", data)
            changed = scan(apk, [lib], root)
            self.assertEqual(changed["cache_hits"], 1)
            self.assertEqual(changed["inputs"][0]["dex"], 2)

    def test_selection_rejects_unrecognized_display(self):
        action = runpy.run_path(str(ROOT / "select-home-once.py"))["action"]
        with self.assertRaisesRegex(ValueError, "RGB size"):
            action(bytes(512 * 384 * 3))
        self.assertIsNone(action(bytes(1024 * 768 * 3)))
        self.assertIsNone(action(b"\xff" * (1024 * 768 * 3)))

    def test_member_signatures(self):
        # Minimal DEX tables for two methods with the same name and one field.
        data = bytearray(112)
        data[:8] = b"dex\n039\0"
        string_ids = []
        for item in (b"Landroid/test/A;", b"Z", b"I", b"semTest", b"SEM_TEST", b"other", b"semDisplayDeviceType"):
            string_ids.append((len(data),))
            data.extend(bytes([len(item)]) + item + b"\0")

        def table(header, fmt, rows):
            struct.pack_into("<II", data, header, len(rows), len(data))
            for row in rows:
                data.extend(struct.pack("<" + fmt, *row))

        table(56, "I", string_ids)
        table(64, "I", [(0,), (1,), (2,)])
        param = len(data)
        data.extend(struct.pack("<IH", 1, 2))
        table(72, "III", [(1, 1, 0), (1, 1, param)])
        table(80, "HHI", [(0, 2, 4), (0, 2, 6)])
        table(88, "HHI", [(0, 0, 3), (0, 1, 3), (0, 1, 5)])
        with tempfile.TemporaryDirectory() as directory:
            apk = Path(directory) / "test.apk"
            api = Path(directory) / "api.csv"
            with zipfile.ZipFile(apk, "w") as archive:
                archive.writestr("classes.dex", data)
                archive.writestr("classes2.dex", data)
            api.write_text("Landroid/test/A;->semTest(I)Z,public-api\n")
            found = inventory(apk, api)
            self.assertEqual(found["method_refs"], 2)
            self.assertEqual(found["field_refs"], 2)
            self.assertEqual(found["listed"], ["Landroid/test/A;->semTest(I)Z"])
            self.assertEqual(found["unlisted"], ["Landroid/test/A;->SEM_TEST:I",
                                                "Landroid/test/A;->semDisplayDeviceType:I",
                                                "Landroid/test/A;->semTest()Z"])
            struct.pack_into("<I", data, param, 0xffffffff)
            with zipfile.ZipFile(apk, "w") as archive:
                archive.writestr("classes.dex", data)
            with self.assertRaisesRegex(ValueError, "Truncated DEX parameter list"):
                inventory(apk, api)

    def test_other_launcher_cannot_pass(self):
        self.assertEqual(result([START, LOADED, SHOWN.replace(APP, "com.android.launcher3")], True)[0], 2)

    def test_display_without_process_cannot_confirm_library(self):
        self.assertEqual(result([SHOWN])[0], 0)
        self.assertEqual(result([SHOWN, LOADED], True)[0], 2)
        self.assertEqual(result([START, SHOWN, LOADED.replace("123", "231")], True)[0], 2)

    def test_feature_read_by_launcher(self):
        self.assertEqual(result([START, LOADED, SHOWN], True)[0], 0)

    def test_performance_manager_must_be_in_same_process(self):
        ready = "102 123 J72tHome 'Performance manager initialized, Android hint service false'"
        trial = [START, LOADED, SHOWN]
        self.assertEqual(result(trial, performance=True)[0], 2)
        self.assertEqual(result(trial + [ready.replace("123", "231")], performance=True)[0], 2)
        self.assertEqual(result(trial + [ready], performance=True)[0], 0)
        self.assertEqual(result(trial + [ready, CRASH], performance=True)[0], 1)

    def test_edge_lookup_requires_matching_process_and_display(self):
        trial = [START, LOADED, "102 123 J72tHome 'Performance manager initialized, service present=true'"]
        lookup = "103 123 J72tHome 'Edge panel lookup, no provider service'"
        self.assertEqual(result(trial + [SHOWN], edge=True)[0], 2)
        self.assertEqual(result(trial + [lookup], edge=True)[0], 2)
        self.assertEqual(result(trial + [SHOWN, lookup.replace("123", "321")], edge=True)[0], 2)
        self.assertEqual(result(trial + [SHOWN, lookup], edge=True)[0], 0)
        self.assertEqual(result(trial + [SHOWN, lookup, CRASH], edge=True)[0], 1)

    def test_default_lookup_from_launcher(self):
        trial = [START, LOADED, "102 123 J72tHome 'Performance manager initialized, service present=true'",
                 "103 123 J72tHome 'Edge panel lookup, no provider service'", SHOWN]
        lookup = "104 123 J72tHome 'Default app lookup requested'"
        self.assertEqual(result(trial, roles=True)[0], 2)
        self.assertEqual(result(trial + [lookup.replace("123", "321")], roles=True)[0], 2)
        self.assertEqual(result(trial + [lookup], roles=True)[0], 0)
        self.assertEqual(result(trial + [lookup, CRASH], roles=True)[0], 1)

    def test_crash_overrides_display_and_duplicate_samples(self):
        status, message = result([START, LOADED, SHOWN, CRASH, CRASH], True)
        self.assertEqual(status, 1)
        self.assertIn("1 fatal", message)
        self.assertIn("SemFloatingFeature", message)

    def test_nested_cause(self):
        nested = CRASH[:-1] + "Caused by: java.lang.NoSuchMethodError: unusualMethod\\n'"
        self.assertIn("unusualMethod", result([nested])[1])

    def test_unrelated_crash(self):
        self.assertEqual(result([START, LOADED, SHOWN, CRASH.replace(APP, APP + ".other")], True)[0], 0)

    def test_reject_non_vm_file_before_staging(self):
        with self.assertRaisesRegex(ValueError, "private RAM-backed"):
            stage(ROOT, Path(__file__).absolute())


if __name__ == "__main__":
    unittest.main()
