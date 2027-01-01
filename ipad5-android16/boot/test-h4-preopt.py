"""Fault tests for the J72t preopt archive and corresponding Android runtime records."""
import io
from pathlib import Path
import runpy
import unittest
import zipfile

here = Path(__file__).resolve().parent
export = runpy.run_path(str(here / "export-h4-preopt.py"))
vm = runpy.run_path(str(here / "verify-preopt-vm.py"))
pre = vm["pre"]


class Preopt(unittest.TestCase):
    def test_split_daemon_tag_and_payload_need_one_same_thread_followup(self):
        header = vm["ui"]["decoder"]["HEADER"]
        msg = (b"GetBestInfo: odex next to the dex file (/system/framework/oat/arm64/app.odex) "
               b"is kOatUpToDate with filter 'verify' executable 'false'")
        first = b"\x04artd\0" + msg + b"\0"
        second = b"\x04artd\0Should not recompile\0"
        head = header.pack(1082, 966, 975, 5042, 12, 428291703, len(first))
        follow = header.pack(1082, 966, 975, 5043, 12, 428492777, len(second))
        for cut in (1, 4, 6, 23, len(first)-13, len(first)-1):
            buf = bytearray(65536)
            buf[16384-cut-len(head):16384] = head + first[:cut]
            fragment = first[cut:] + follow + second
            buf[32768:32768+len(fragment)] = fragment
            self.assertEqual(list(vm["split_artd"](buf)), [(1082, 966, 5042, 4, msg)])
            self.assertIn((1082, 966, 5042, 4, msg), list(vm["artd_entries"](buf)))
            for index in (0, 4, 8, 12, 20, 28, 32):
                pos = 32768 + len(first) - cut + index
                buf[pos] ^= 1
                self.assertEqual(list(vm["split_artd"](buf)), [])
                buf[pos] ^= 1
            buf[49152:49152+len(fragment)] = fragment
            self.assertEqual(list(vm["split_artd"](buf)), [])

    def test_preopt_bundle_rejects_missing_extra_and_corrupt_files(self):
        names = [pre["encoded"](p) + ext for p in pre["locations"]() for ext in (".odex", ".vdex")]
        for contents in (names[:-1], names + ["../bad"], names):
            with zipfile.ZipFile(io.BytesIO(), "w") as z:
                for name in contents:
                    z.writestr(name, b"substituted")
                with self.assertRaisesRegex(ValueError, "Wrong preopt content" if contents == names
                                            else "Unexpected preopt bundle"):
                    pre["checked_files"](z)

    def test_result_split_requires_the_following_artd_log(self):
        header = vm["ui"]["decoder"]["HEADER"]
        first = b"\x04ArtService\0Dexopt result: verify, status=SKIPPED\0"
        after = (b"\x04artd\0GetBestInfo: odex next to the dex file (/system/framework/oat/arm64/"
                 b"apex@com.android.healthfitness@priv-app@HealthConnectController.apk@classes.odex)\0")
        fields = (1000, 836, 952, 4701, 1798142391, 240816388, len(first))
        second = header.pack(1082, 958, 961, 4702, 1798142391, 242854222, len(after))
        buf = bytearray(65536)
        offset = 16384-len(first)+10
        buf[offset:16384] = first[:-10]
        suffix = first[-10:] + second + after
        buf[32768:32768+len(suffix)] = suffix
        self.assertEqual(vm["art_continuation"](buf, offset, fields), first)
        buf[49152:49152+len(suffix)] = suffix
        self.assertIsNone(vm["art_continuation"](buf, offset, fields))
        buf[32778] ^= 1
        buf[49162+12] ^= 1
        self.assertIsNone(vm["art_continuation"](buf, offset, fields))

    def test_resource_only_neighbor_is_not_an_accepted_artifact(self):
        header = vm["ui"]["decoder"]["HEADER"]
        first = b"\x04ArtService\0Dexopt result: verify, status=SKIPPED\0"
        after = (b"\x04artd\0GetBestInfo: /apex/com.android.permission/priv-app/"
                 b"SafetyCenterResources@BP2A.250605.031.A2/"
                 b"SafetyCenterResources.apk has no usable artifacts\0")
        fields = (1000, 837, 956, 5384, 12, 341224240, len(first))
        second = header.pack(1082, 959, 966, 5385, 12, 344180833, len(after))
        buf = bytearray(65536)
        offset = 16384-len(first)+10
        buf[offset:16384] = first[:-10]
        suffix = first[-10:] + second + after
        buf[32768:32768+len(suffix)] = suffix
        self.assertEqual(vm["art_continuation"](buf, offset, fields), first)
        with self.assertRaisesRegex(ValueError, "Incomplete ARM64 preopt evidence"):
            vm["accepted"](837, [(1082, 959, 5385, 4, after[6:-1])], [])
        buf[32768+len(suffix)-4] ^= 1
        self.assertIsNone(vm["art_continuation"](buf, offset, fields))

    def test_interleaved_compilation_needs_both_neighbors(self):
        header = vm["ui"]["decoder"]["HEADER"]
        first = b"\x04ArtService\0Dexopt result: verify, status=SKIPPED\0"
        fields = (1000, 833, 949, 5849, 12, 650173629, len(first))
        timing = (b"\x04dex2oat64\0dex2oat took 170.100ms (54.727ms cpu) (threads: 2) "
                  b"arena alloc=0B (0B) java alloc=32KB (32768B)\0")
        status = b"\x04artd\0dex2oat returned code 0\0"
        prefix = header.pack(1082, 975, 975, 5850, 12, 661798536, len(timing)) + timing
        follow = header.pack(1082, 955, 963, 5851, 12, 664771518, len(status)) + status
        buf = bytearray(65536)
        offset = 16384-len(first)+10
        buf[offset:16384] = first[:-10]
        suffix = first[-10:] + prefix + follow
        buf[32768:32768+len(suffix)] = suffix
        self.assertEqual(vm["art_continuation"](buf, offset, fields), first)
        for index in (0, 12, 20, len(follow)-2):
            pos = 32778+len(prefix)+index
            buf[pos] ^= 1
            self.assertIsNone(vm["art_continuation"](buf, offset, fields))
            buf[pos] ^= 1

    def test_preserves_kernel_recovery_and_board(self):
        old, new = export["startup"]["inventory"](), export["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({n for n in new if new[n] != old[n]}, {
            "pair/system.img", "pair/vendor.img", "trial/initrd", "trial/SHA256SUMS", "trial/images.sha256"})
        self.assertEqual(export["STAGE"], "j72t-android-stage-8d94cb5d-694312eb")
        self.assertEqual(export["startup"]["SYSTEM"], pre["SYSTEM"])
        for name in ("system", "vendor"):
            key = "pair/" + name + ".img"
            self.assertEqual(old[key][0], new[key][0])

    def test_sensor_trigger_only_changes_known_service(self):
        source = (b"service vendor.sensors-hal-j72s /vendor/bin/hw/android.hardware.sensors-service.j72s\r\n"
                  b"    class hal\r\n    user system\r\n    group system\r\n"
                  b"    interface aidl android.hardware.sensors.ISensors/default\r\n")
        result = export["earlier"](source)
        self.assertEqual(result, source + b"\non early-fs\n    start vendor.sensors-hal-j72s\n")
        for other in (result, source.replace(b"user system", b"user root"), b""):
            with self.assertRaises(ValueError):
                export["earlier"](other)

    def test_class_loaders_and_guest_names(self):
        paths = pre["locations"]()
        self.assertEqual(len(paths), 18)
        self.assertEqual(len({pre["encoded"](p) for p in paths}), 18)
        for loc, context in paths.items():
            self.assertEqual(pre["encoded"](loc), loc[1:].replace("/", "@") + "@classes")
            if loc.endswith("PermissionController.apk"):
                self.assertLess(context.index("extensions"), context.index("legacy"))
            if loc.endswith("DeviceLockController.apk"):
                self.assertGreater(context.index("extensions"), context.index("legacy"))
        with self.assertRaises(ValueError):
            pre["encoded"]("/apex/other.apk")

    def test_requires_every_accepted_pair_and_a_corresponding_skip(self):
        daemons, results = [], []
        for i, path in enumerate(pre["locations"]()):
            name = pre["OAT"] + pre["encoded"](path) + ".odex"
            daemons.append((1082, 960, 100+i, 4, (
                f"GetBestInfo: odex next to the dex file ({name}) is kOatUpToDate "
                "with filter 'verify' executable 'false'").encode()))
            results.append((1000, 836, 200+i, 4, (
                "Dexopt result: DexContainerFileDexoptResult{dexContainerFile=" + path +
                ", primaryAbi=true, abi=arm64-v8a, actualCompilerFilter=verify, status=SKIPPED, "
                "dex2oatWallTimeMillis=0, dex2oatCpuTimeMillis=0, sizeBytes=0}").encode()))
        check = vm["accepted"]
        self.assertEqual(check(836, daemons, results), 18)
        for key, bad in enumerate((1083, 962, 500, 5, b"wrong")):
            with self.assertRaises(ValueError):
                check(836, [(*daemons[0][:key], bad, *daemons[0][key+1:]), *daemons[1:]], results)
        for a, b in ((daemons[1:], results), (daemons, results[:-1]),
                     (daemons, [*results, (*results[0][:4], results[0][-1].replace(b"SKIPPED", b"FAILED"))]),
                     (daemons + [(1082, 960, 166, 4, b"Running dex2oat: --zip-location=/apex/foo")], results)):
            with self.assertRaises(ValueError):
                check(836, a, b)

    def test_requires_early_registration_in_the_sensor_domain(self):
        events = [
            b"processing action (early-fs) from (/vendor/etc/init/android.hardware.sensors-service.j72s.rc:7)",
            b"started service 'vendor.sensors-hal-j72s' has pid 504",
            b"starting service 'zygote'...",
            b"servicemanager: Caller(pid=504,uid=1000,sid=u:r:hal_sensors_j72s:s0) "
            b"Found android.hardware.sensors.ISensors/default in device VINTF manifest.",
            b"servicemanager: Caller(pid=838,uid=1000,sid=u:r:system_server:s0) "
            b"Found android.hardware.sensors.ISensors/default in device VINTF manifest."]
        check = vm["registration"]
        self.assertEqual(check(b"\0".join(events), 838), 504)
        for bad in (events[1:], events[:-1], [*events, events[1]], events[:3]+events[3:][::-1],
                    events + [b"Since 'android.hardware.sensors.ISensors/default' could not be found"]):
            with self.assertRaises(ValueError):
                check(b"\0".join(bad), 838)


if __name__ == "__main__":
    unittest.main()
