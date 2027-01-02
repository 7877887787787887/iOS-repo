"""Synthetic Bionic property and logd records, including conflicting copies."""
import runpy
import struct
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

here = Path(__file__).parent
decoder = runpy.run_path(str(here / "read-vm-logd.py"))
audit = runpy.run_path(str(here / "audit-graphics-services.py"))
pacing = runpy.run_path(str(here / "h4-vm-pacing.py"))


def prop(key, value, counter=0):
    raw = counter.to_bytes(3, "little") + bytes([len(value)]) + value.ljust(92, b"\0") + key + b"\0"
    return raw + b"\0" * (-len(raw) % 4)


def fixture(*, counter=0, state=b"running", uid=1000, duplicate=False, extra=b""):
    buf = bytearray()
    for index, (service, tag) in enumerate(audit["SERVICES"].items()):
        pid = 660 if duplicate else 660 + index
        buf.extend(prop(b"init.svc." + service, state, counter))
        buf.extend(prop(b"init.svc_debug_pid." + service, str(pid).encode()))
        buf.extend(prop(b"ro.boottime." + service, b"6100000000"))
        msg = b"\x04" + tag + b"\0test\0"
        buf.extend(decoder["HEADER"].pack(uid, pid, pid, 10+index, 1, 0, len(msg)))
        buf.extend(msg)
        buf.extend(bytes(-len(buf) % 4))
    return bytes(buf) + extra


class ServiceCheck(unittest.TestCase):
    @staticmethod
    def page(offset=360):
        raw = bytearray(16384)
        struct.pack_into("<IIII", raw, 0, 16384, 0, 0x504f5250, 0xfc6ed0ab)
        # root -> init -> svc -> longer sibling -> shorter sibling -> target
        for pos, label, target, left, right, child in (
                (0, b"", 0, 0, 0, 112),
                (112, b"init", 0, 0, 0, 140),
                (140, b"svc", 0, 0, 0, 164),
                (164, b"aaaaaaaaaaaaaaaa", 0, 204, 0, 0),
                (204, b"zygote", 0, 0, 232, 0),
                (232, b"surfaceflinger", offset, 0, 0, 0)):
            struct.pack_into("<5I", raw, 128+pos, len(label), target, left, right, child)
            raw[148+pos:148+pos+len(label)] = label
        record = prop(b"init.svc.surfaceflinger", b"running")
        raw[128+offset:128+offset+len(record)] = record
        return raw

    def test_surfaceflinger_property_tree(self):
        find = audit["sf_area"]
        page = self.page()
        self.assertEqual(find(bytes(16384) + page), 488)
        self.assertEqual(find(self.page(16136)), 16264)
        other = self.page()
        struct.pack_into("<I", other, 4, 2)
        with self.assertRaisesRegex(ValueError, "found 2, .*identical_pages=True"):
            find(page + page)
        with self.assertRaisesRegex(ValueError, r"found 2, offset/used/serial=.*488, 16384, 2.*identical_pages=False"):
            find(page + other)
        # Even if the bytes after the first page look like the rest of
        # a property, no physical adjacency can establish a virtual link.
        for broken in (page+page, self.page(16140) + bytes(16384),
                       page.replace(b"running", b"stopped"), page[4:] + bytes(4),
                       page.replace(b"init.svc.surfaceflinger", b"init.svc.surfaceflingex")):
            with self.assertRaises(ValueError):
                find(broken)
        for at, value in ((0, 160), (128+164+8, 164), (128+204+12, 235),
                          (128+232+4, 16384), (488, 0x07000002)):
            bad = bytearray(page)
            struct.pack_into("<I", bad, at, value)
            with self.assertRaises(ValueError):
                find(bad)

    def test_verified_profile_requires_exact_record(self):
        key = b"init.svc.graphicsdriver"
        page = self.page().replace(b"surfaceflinger", b"graphicsdriver").replace(b"running", b"enabled")
        self.assertEqual(audit["property_offset"](page, key, b"enabled"), 488)
        check = pacing["confirm"]
        check(page + page, key, b"enabled")
        other = bytearray(page)
        other[4] = 2
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            check(page + other, key, b"enabled")
        with self.assertRaisesRegex(ValueError, "Missing"):
            check(prop(key, b"enabled"), key, b"enabled")
        for counter in (1, 2):
            broken = bytearray(page)
            broken[488] = counter
            with self.assertRaises(ValueError):
                check(page + broken, key, b"enabled")
        for value in (b"running", b"enable", b"", b"enabled\0", b"a" * 92):
            with self.assertRaises(ValueError):
                check(page, key, value)

    @staticmethod
    def single_property(key, value):
        raw = bytearray(16384)
        struct.pack_into("<IIII", raw, 0, 16384, 0, 0x504f5250, 0xfc6ed0ab)
        parts = [b"", *key.split(b".")]
        for i, label in enumerate(parts):
            pos = 128 + i*128
            last = i == len(parts)-1
            struct.pack_into("<5I", raw, pos, len(label), 768 if last else 0,
                             0, 0, 0 if last else (i+1)*128)
            raw[pos+20:pos+20+len(label)] = label
        record = prop(key, value)
        raw[896:896+len(record)] = record
        return raw

    def test_cached_offsets_require_matching_services_and_values(self):
        check = pacing["confirm_properties"]
        hwc = self.single_property(b"init.svc.vendor.hwcomposer-3", b"running")
        services = self.page() + hwc
        for name, other, key, value in (
                ("shift", "lead", b"vsync_sf_event_phase_offset_ns", b"4000000"),
                ("lead", "shift", b"vsync_event_phase_offset_ns", b"-2000000")):
            setting = self.single_property(b"ro.surface_flinger." + key, value)
            check(services + setting, name)
            self.assertEqual(pacing["COMPOSERS"][name], pacing["COMPOSERS"]["cached"])
            with self.assertRaises(ValueError):
                check(services + setting, other)
            for bad in (services, hwc + setting, self.page() + setting,
                        services + setting.replace(value, b"1"*len(value))):
                with self.assertRaises(ValueError):
                    check(bad, name)

    def test_driver_profiles_require_paired_artifacts_and_captures(self):
        self.assertEqual(set(pacing["SETTINGS"]), set(pacing["PINS"]))
        dummy = Path("unused")
        for mode in (*pacing["COMPOSERS"], *pacing["RENDERERS"]):
            with self.assertRaisesRegex(ValueError, "audit-h4-composer"):
                pacing["verify"](bytes(), mode)
            with self.assertRaisesRegex(ValueError, "composer"):
                pacing["build"](dummy, dummy, mode, dummy)
            with self.assertRaisesRegex(ValueError, "renderer"):
                extra = dummy if mode in pacing["COMPOSERS"] else None
                pacing["build"](dummy, dummy, mode, dummy, dummy, extra)

    def test_pacing_rejects_invalid_inputs_and_existing_destinations(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "wrong"
            source.write_bytes(b"unknown")
            output = Path(tmp) / "new"
            with self.assertRaisesRegex(ValueError, "timed trial"):
                pacing["build"](source, source, "phase", output)
            with patch.dict(pacing["os"].environ, J72T_VM_PANEL_TIMING="1", J72T_VM_PREFETCH="0"):
                with self.assertRaisesRegex(ValueError, "length"):
                    pacing["instrument"](source, source, output)
            self.assertFalse(output.exists())
            link = Path(tmp) / "broken"
            link.symlink_to(output)
            for path in (source, link):
                with self.assertRaisesRegex(ValueError, "Use a new"):
                    pacing["build"](source, source, "duration", path)
                with self.assertRaisesRegex(ValueError, "Use a new"):
                    pacing["instrument"](source, source, path)
            self.assertEqual(source.read_bytes(), b"unknown")
            self.assertFalse(output.exists())

    def test_live_duplicate_needs_an_unchanged_unique_rescan(self):
        from unittest.mock import patch
        live = audit["live_sf_area"]
        page = self.page()
        other = self.page()
        struct.pack_into("<I", other, 4, 2)
        for replacement, error in (
                (page, None), (page + page, audit["DuplicateSnapshot"]),
                (bytes(len(page)), audit["MissingProperty"]),
                (other, ValueError), (page + other, ValueError),
                (page.replace(b"running", b"stopped"), ValueError)):
            mem = bytearray(page + page)
            with patch.object(audit["time"], "sleep", side_effect=lambda _: mem.__setitem__(
                    slice(None), replacement)) as sleep:
                if error:
                    with self.assertRaises(error):
                        live(mem)
                else:
                    self.assertEqual(live(mem), 488)
                self.assertEqual(sleep.call_count, 3 if error is audit["DuplicateSnapshot"] else 1)
        with patch.object(audit["time"], "sleep") as sleep:
            for conflict in (page + other, page * 3):
                with self.assertRaises(ValueError):
                    live(conflict)
            sleep.assert_not_called()

    def test_checkpoint_rescan_rejects_persistent_or_changed_trees(self):
        from unittest.mock import patch
        page = self.page()
        other = self.page()
        struct.pack_into("<I", other, 4, 2)
        with patch.object(audit["time"], "sleep"):
            probe = audit["LiveProperty"]()
            self.assertIsNone(probe.sample(page + page))
            self.assertEqual(probe.sample(page), 488)
            probe = audit["LiveProperty"]()
            self.assertIsNone(probe.sample(page + page))
            with self.assertRaisesRegex(ValueError, "Changed SurfaceFlinger snapshot"):
                probe.sample(other)
            probe = audit["LiveProperty"]()
            self.assertIsNone(probe.sample(page + page))
            self.assertIsNone(probe.sample(page + page))
            with self.assertRaises(audit["DuplicateSnapshot"]):
                probe.sample(page + page)
            with self.assertRaises(audit["DuplicateSnapshot"]):
                audit["LiveProperty"]().sample(page + page, final=True)

    def test_missing_tree_diagnoses_orphan_without_accepting_it(self):
        page = self.page()
        struct.pack_into("<I", page, 128+16, 0)
        for expected, count in ((488, 1), (492, 0), (None, 0)):
            with self.assertRaisesRegex(audit["MissingProperty"],
                    f"headers=1, keyed=1, expected_offset={count}, running={count}"):
                audit["sf_area"](page, expected=expected)
        with self.assertRaisesRegex(audit["MissingProperty"], "headers=0, keyed=0"):
            audit["sf_area"](bytes(16384), expected=488)

    def test_post_stop_requires_same_tree_and_independent_service_checks(self):
        verify = audit["check_retained"]
        ids = {name.decode(): 660+i for i, name in enumerate(audit["SERVICES"])}
        page = bytes(self.page())
        with self.assertRaises(audit["MissingProperty"]):
            verify(fixture(), decoder, ids, 661, sf_start=488)
        with self.assertRaisesRegex(ValueError, "Changed SurfaceFlinger"):
            verify(page + fixture(), decoder, ids, 661, sf_start=492)
        with self.assertRaisesRegex(ValueError, "PID changed"):
            verify(page + fixture(), decoder, dict(ids, surfaceflinger=703), 661, sf_start=488)
        verify(page + fixture(), decoder, ids, 661, sf_start=488)

    def test_service_domains(self):
        start = b"\xff\xff?init: ... started service '%s' has pid %d\n"
        caller = (b"\xff\xff?servicemanager: Caller(pid=%d,uid=1000,sid=u:r:%s:s0) Found "
                  b"android.hardware.graphics.%s/default in device VINTF manifest.\n")
        alloc, comp = b"allocator.IAllocator", b"composer3.IComposer"
        log = b"".join(start % (name, 660+i) for i, name in enumerate(audit["SERVICES"]))
        log += caller % (660, b"hal_graphics_allocator_default", alloc)
        log += caller % (661, b"hal_graphics_composer_default", comp)
        log += caller % (662, b"surfaceflinger", alloc)
        log += caller % (662, b"surfaceflinger", comp)
        check = audit["live_domains"]
        self.assertEqual(check(log)["surfaceflinger"], 662)
        for bad in (log[:-1], log[1:], log+log, log.replace(b"uid=1000", b"uid=0"),
                    log.replace(b"pid=660", b"pid=665"), log.replace(b"composer_default", b"wrong"),
                    log + caller % (663, b"surfaceflinger", comp)):
            with self.assertRaises(ValueError):
                check(bad)

    def test_vm_probes_need_matching_process_lifetime_and_message(self):
        start = b"\xff\xff?init: ... started service '%s' has pid %d\n"
        call = (b"\xff\xff?servicemanager: Caller(pid=%d,uid=1000,sid=u:r:%s:s0) Found "
                b"android.hardware.graphics.%s/default in device VINTF manifest.\n")
        end = b"\xff\xff?init: Service '%s' (pid %d) exited with status 0 oneshot service took 0.1 seconds\n"
        alloc, comp = b"allocator.IAllocator", b"composer3.IComposer"
        sf = b"surfaceflinger"
        base = b"".join(start % (name, 660+i) for i, name in enumerate(audit["SERVICES"]))
        base += call % (660, b"hal_graphics_allocator_default", alloc)
        base += call % (661, b"hal_graphics_composer_default", comp)
        base += call % (662, sf, alloc) + call % (662, sf, comp)
        log, evidence = base, {}
        for pid, (name, (tag, body)) in enumerate(audit["VM_PROBES"].items(), 1200):
            log += start % (name, pid) + call % (pid, sf, alloc) + end % (name, pid)
            evidence[tag] = [(1000, pid, pid+20, 4, body)]
        verify = audit["live_domains"]
        with self.assertRaises(ValueError):
            verify(log)
        self.assertEqual(verify(log, probe_records=evidence.__getitem__), verify(base))
        for bad in (base, log + call % (1200, sf, alloc), log + call % (1400, sf, alloc),
                    log.replace(b"status 0", b"status 1", 1), log.replace(b"1200", b"662"),
                    log.replace(call % (1200, sf, alloc), call % (1200, sf, comp)),
                    log.replace(call % (662, sf, alloc), b""), log.replace(b"pid=1200,uid=1000", b"pid=1200,uid=0")):
            with self.assertRaises(ValueError):
                verify(bad, probe_records=evidence.__getitem__)
        for wrong in ([], [(1000, 1200, 1220, 4, b"PASS")],
                      [(1000, 1200, 1220, 4, audit["VM_PROBES"][b"j72t_vm_pvr_probe"][1])]):
            with self.assertRaises(ValueError):
                verify(log, probe_records=lambda tag: wrong)

    def test_panel_evidence(self):
        meta = b"\xff\xff?J72VM panel EDID 148x197 mm normal 60 Hz"
        prepared = b"\xff\xff?J72VM H4 AR24 prepared uid=1000 pid=661 end"
        self.assertEqual(audit["panel_pid"](meta + prepared), 661)
        for raw in (meta, prepared, meta+prepared*2, meta+prepared.replace(b"1000", b"0"),
                    meta+prepared+b"pixel format with alpha exposed but blend mode not setup"):
            with self.assertRaises(ValueError):
                audit["panel_pid"](raw)
        quiet = fixture().replace(b"drmhwc", b"quiet!")
        self.assertEqual(audit["check"](quiet, decoder, panel=661)["vendor.hwcomposer-3"][0], 661)
        with self.assertRaises(ValueError):
            audit["check"](quiet, decoder)
        with self.assertRaises(ValueError):
            audit["check"](quiet, decoder, panel=662)
        with self.assertRaises(ValueError):
            audit["check"](fixture().replace(b"\x04drmhwc", b"\x05drmhwc"), decoder, panel=661)

    def test_matching_copies(self):
        data = fixture(extra=bytes(96) + b"init.svc.surfaceflinger\0")
        data += bytes(-len(data) % 4)
        self.assertEqual(audit["check"](data + data, decoder)["vendor.hwcomposer-3"], (661, 6100000000))

    def test_missing_and_conflicting_evidence_are_distinct(self):
        check = audit["check_retained"]
        ids = {key.decode(): 660+i for i, key in enumerate(audit["SERVICES"])}
        original = fixture()
        name = b"init.svc.surfaceflinger\0"
        damaged = original.replace(name, b"x" * len(name))
        split = damaged + bytes(16384-len(damaged)) + name
        with self.assertRaisesRegex(audit["MissingProperty"], "names=1, aligned=1, crossing_16k=1"):
            check(split, decoder, ids, 661)
        for conflict in (fixture(state=b"stopped"), fixture(counter=1),
                         fixture(extra=prop(name[:-1], b"stopped"))):
            with self.assertRaises(ValueError) as exc:
                check(conflict, decoder, ids, 661)
            self.assertNotIsInstance(exc.exception, audit["MissingProperty"])
        with self.assertRaisesRegex(ValueError, "PID changed"):
            check(original, decoder, dict(ids, surfaceflinger=777), 661)
        check(original, decoder, ids, 661)

    def test_conflicts(self):
        for raw in (b"", fixture(counter=1), fixture(counter=2), fixture(state=b"stopped"),
                    fixture(uid=0), fixture(duplicate=True),
                    fixture(extra=prop(b"init.svc_debug_pid.surfaceflinger", b"400"))):
            with self.assertRaises(ValueError):
                audit["check"](raw, decoder)


if __name__ == "__main__":
    unittest.main()
