"""Regression tests for the default-lock-screen VM and retained startup history."""
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
history = runpy.run_path(str(HERE/"audit-h4-history.py"))
build = runpy.run_path(str(HERE/"derive-h4-motion-vm.py"))


class History(unittest.TestCase):
    def test_probe_parent_is_distinct_from_device_and_timing_tests(self):
        p = build["PROBE_RESTORE"]
        self.assertNotIn(p, build["DRIVERS"])
        self.assertEqual(p.parent.system, p.target_system)
        self.assertNotEqual(p.target_system, build["RESTORE"].target_system)
        self.assertNotEqual(p.vendor, build["RESTORE"].vendor)
        self.assertEqual(len({p.outer_block(i) for i in p.changes}), 81)
        self.assertNotIn(p.ramdisk, history["keyguard"]["GUESTS"])
        with self.assertRaisesRegex(ValueError, "Unexpected VM"):
            build["pack"](b"invalid", b"data", p)

    def test_probe_tile_image_stays_separate_from_the_interactive_build(self):
        base, tile = build["PROBE_RESTORE"], build["PROBE_TILES"]
        self.assertEqual(tile.parent, base.parent)
        self.assertEqual(tile.target_system, base.target_system)
        self.assertEqual(tile.changes, (*base.changes, 14874, 14875, 14876))
        self.assertEqual(len({tile.outer_block(i) for i in tile.changes}), 84)
        self.assertNotIn(tile, build["DRIVERS"])
        self.assertNotIn(tile.ramdisk, history["keyguard"]["GUESTS"])
        for other in (base, build["SCROLL_TILES"], build["POINTER_WORK"]):
            self.assertNotEqual(tile.ramdisk, other.ramdisk)
            self.assertNotEqual(tile.vendor, other.vendor)
        with self.assertRaisesRegex(ValueError, "Unexpected VM"):
            build["pack"](b"bad", b"data", tile)

    def test_paired_offsets_keep_the_restored_driver_and_original_heap(self):
        tools = history["load"]("h4-vm-pacing")
        update = build["property_bytes"]
        offsets = tools["OFFSETS"]
        heap = update(b"base\n", build["HEAP"], offsets)
        for name, app, trial in (("sync", 7, "687"), ("budget", 4, "688")):
            profile = build[name.upper()]
            self.assertNotIn(name, tools["SETTINGS"])
            self.assertEqual(profile.parent.vendor, build["RESTORE"].vendor)
            self.assertEqual(profile.parent.guest, build["RESTORE"].ramdisk)
            self.assertEqual(profile.changes, (18, 10609))
            self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], trial)
            changed = update(heap, profile, offsets)
            self.assertEqual(changed, heap+b"ro.surface_flinger.vsync_sf_event_phase_offset_ns=7000000\n"
                             +f"ro.surface_flinger.vsync_event_phase_offset_ns={app}000000\n".encode())
            for bad in (changed, b"base\n", heap[:-1], b"ro.surface_flinger.vsync_event_phase_offset_ns=1\n"+heap):
                with self.assertRaises(ValueError):
                    update(bad, profile, offsets)

    def test_work_duration_does_not_mix_phase_offsets_or_device_settings(self):
        api = history["load"]("h4-vm-pacing")
        update = build["property_bytes"]
        offsets = api["OFFSETS"]
        heap = update(b"base\n", build["HEAP"], offsets)
        expected = (heap + b"debug.sf.use_phase_offsets_as_durations=true\n"
                    b"debug.sf.late.sf.duration=9666667\ndebug.sf.late.app.duration=12500000\n")
        mode, trial = "work", "691"
        self.assertNotIn("692", history["keyguard"]["GUESTS"].values())
        profile = build[mode.upper()]
        self.assertEqual(build["RESTORE_TIMING"][profile], mode)
        self.assertEqual(profile.parent, build["RESTORE_PARENT"])
        self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], trial)
        self.assertNotIn(mode, api["SETTINGS"])
        self.assertEqual(profile.changes, (18, 10609))
        data = update(heap, profile, offsets)
        self.assertEqual(data, expected)
        for prior in ("sync", "work", "budget"):
            with self.assertRaises(ValueError):
                update(update(heap, build[prior.upper()], offsets), profile, offsets)
        for key in ("ro.surface_flinger.vsync_event_phase_offset_ns",
                    "ro.surface_flinger.vsync_sf_event_phase_offset_ns",
                    "debug.sf.late.app.duration", "ro.input.resampling"):
            with self.assertRaises(ValueError):
                update(key.encode()+b"=1\n"+heap, profile, offsets)

    def test_pointer_timing_replaces_the_whole_pair_only_on_the_704_parent(self):
        offsets = history["load"]("h4-vm-pacing")["OFFSETS"]
        profile, parent = build["POINTER_WORK"], build["SETTINGS_POINTER"]
        update = build["property_bytes"]
        heap = update(b"base\n", build["HEAP"], offsets)
        sync = update(heap, build["SYNC"], offsets)
        base = update(sync, build["HEADROOM"], offsets)
        self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], "705")
        self.assertEqual(profile.parent.guest, parent.ramdisk)
        self.assertEqual(profile.target_system, parent.target_system)
        self.assertEqual(profile.parent.vendor, parent.vendor)
        self.assertEqual(profile.changes, (18, 10609))
        self.assertNotIn(profile, build["DRIVERS"])
        result = update(base, profile, offsets)
        self.assertEqual(result, update(heap, build["WORK"], offsets))
        earlier = build["POINTER_EARLIER"]
        self.assertEqual(history["keyguard"]["GUESTS"][earlier.ramdisk], "707")
        self.assertEqual(earlier.parent, profile.parent)
        self.assertEqual(earlier.changes, profile.changes)
        self.assertNotEqual(earlier.ramdisk, profile.ramdisk)
        self.assertEqual(update(base, earlier, offsets), result.replace(
            b"debug.sf.late.sf.duration=9666667\n", b"debug.sf.late.sf.duration=12666667\n"))
        self.assertNotIn(earlier, build["DRIVERS"])
        for bad in (sync, heap, result, base[:-1], base+base, b"debug.sf.late.app.duration=10\n"+base,
                    update(base, build["RESERVE"], offsets)):
            with self.assertRaises(ValueError):
                update(bad, profile, offsets)
            with self.assertRaises(ValueError):
                update(bad, earlier, offsets)

    def test_previous_fence_requires_a_matched_pair_of_successful_copies(self):
        comp = history["load"]("audit-h4-composer")
        frames = {i: (1,2,0,i*20,i*20+9,0) for i in range(1,14)}
        def pack(i, direct=1, fenced=1, count=3, changed=3, offset=0):
            return comp["ENTRY"].pack(b"H4COPY01", i, i*20+offset, i*20+9, direct, fenced, count, changed)
        first = pack(1,changed=0)
        tail = b"".join(pack(i) for i in range(3,14))
        read = comp["copy_entries"]
        rows = read(first+pack(2)+tail, frames)
        for bad in (first+tail, first+pack(2,offset=1)+tail, first+pack(2)*2+tail,
                    pack(1)+pack(2)+tail, first+pack(2,changed=2)+tail,
                    pack(1,direct=0,changed=0)+pack(2)+tail,
                    pack(1,fenced=0,count=0,changed=0)+pack(2)+tail):
            with self.assertRaises(ValueError):
                read(bad,frames)
        names = ("down", "up", "down2", "up2", "down3", "up3")
        tour = {name: dict(drm=dict(first_sequence=4+i*4,last_sequence=6+i*4,commits=2))
                for i,name in enumerate(names)}
        commits = [(2*i,0,20*i+4) for i in frames]
        check = comp["copy_report"]
        self.assertEqual(check(rows,frames,commits,tour)["up2"]["changed_layers"],6)
        rows[2] = rows[3] = (1,1,3,0)
        with self.assertRaises(ValueError):
            check(rows,frames,commits,tour)

    def test_scroll_tiles_require_the_two_verified_noncontiguous_blocks(self):
        profile, parent = build["SCROLL_TILES"], build["STILL_ROWS"]
        self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], "699")
        self.assertEqual(profile.parent.vendor, parent.vendor)
        self.assertEqual(profile.parent.guest, parent.ramdisk)
        self.assertEqual(profile.target_system, parent.target_system)
        self.assertEqual(len({profile.outer_block(n) for n in profile.changes}), 77)
        self.assertEqual([profile.outer_block(n) for n in (28892,28893)], [386928,386929])
        for n in (28891,28894,32767):
            with self.assertRaises(ValueError):
                profile.outer_block(n)
        with self.assertRaises(ValueError):
            parent.outer_block(28892)

    def test_device_pair_matches_release_and_uses_the_vm_harness(self):
        p, parent = build["DEVICE_PAIR"], build["SCROLL_TILES"]
        release = runpy.run_path(str(HERE/"export-h4-scroll-tiles.py"))
        self.assertEqual(history["keyguard"]["GUESTS"][p.ramdisk], "709")
        self.assertEqual((p.parent.guest, p.parent.vendor), (parent.ramdisk, parent.vendor))
        self.assertEqual(p.target_system, parent.target_system)
        self.assertEqual((p.target_system, p.vendor), (release["SYSTEM"], release["VENDOR"]))
        self.assertNotEqual(p.ramdisk, release["INITRD"])
        self.assertNotEqual(p.vendor, parent.vendor)
        self.assertNotIn(p, build["DRIVERS"])

    def test_only_add_the_logging_hook_to_the_device_pair(self):
        p, parent = build["PAIR_HISTORY"], build["DEVICE_PAIR"]
        self.assertEqual(history["keyguard"]["GUESTS"][p.ramdisk], "710")
        self.assertEqual(p.parent.system, parent.target_system)
        self.assertEqual(p.target_system, parent.target_system)
        self.assertEqual((p.parent.vendor, p.parent.guest), (parent.vendor, parent.ramdisk))
        self.assertNotEqual(p.vendor, parent.vendor)
        self.assertEqual(p.changes, (21, 10750))
        self.assertEqual(p.delta, build["HISTORY"].delta)
        self.assertEqual([p.outer_block(n) for n in p.changes], [358056, 368785])
        self.assertNotIn(p, build["DRIVERS"])
        with self.assertRaisesRegex(ValueError, "retention profile"):
            build["history_blocks"](None, parent)

    def test_711_tunes_only_art_free_space_on_retained_pair(self):
        p, parent = build["PAIR_RESERVE"], build["PAIR_HISTORY"]
        self.assertEqual(history["keyguard"]["GUESTS"][p.ramdisk], "711")
        self.assertEqual(p.target_system, parent.target_system)
        self.assertEqual((p.parent.vendor, p.parent.guest), (parent.vendor, parent.ramdisk))
        self.assertEqual(p.changes, (18, 10609))
        self.assertNotIn(p, build["DRIVERS"])
        api = history["load"]("h4-vm-pacing")["OFFSETS"]
        start = b"ro.hardware.vulkan=pastel\n"
        expected = (start + b"dalvik.vm.heaptargetutilization=0.75\n"
                    b"dalvik.vm.heapminfree=512k\ndalvik.vm.heapmaxfree=4m\n")
        self.assertEqual(build["property_bytes"](start, p, api), expected)
        for invalid in (expected, start[:-1], start + b"dalvik.vm.heapminfree=1m\n",
                        start + b"ro.surface_flinger.vsync_event_phase_offset_ns=4000000\n"):
            with self.assertRaisesRegex(ValueError, "Unexpected base"):
                build["property_bytes"](invalid, p, api)

    def test_launch_rows_only_changes_the_composer_on_the_711_pair(self):
        p, parent = build["LAUNCH_ROWS"], build["PAIR_RESERVE"]
        self.assertEqual(history["keyguard"]["GUESTS"][p.ramdisk], "712")
        self.assertEqual(p.parent.guest, parent.ramdisk)
        self.assertEqual(p.parent.vendor, parent.vendor)
        self.assertEqual(p.target_system, parent.target_system)
        self.assertNotEqual(build["DRIVERS"][p], build["DRIVERS"][build["SCROLL_TILES"]])
        self.assertEqual(len({p.outer_block(n) for n in p.changes}), 71)
        self.assertEqual(max(p.changes), 28890)
        for n in (18, 21, 10609, 10750):
            self.assertNotIn(n, p.changes)
        for n in (28891, 28892, 32767):
            with self.assertRaises(ValueError):
                p.outer_block(n)

    def test_pointer_rows_reuses_touch_guest_and_pins_both_extents(self):
        p = build["POINTER_ROWS"]
        self.assertEqual(history["keyguard"]["GUESTS"][p.ramdisk], "714")
        self.assertEqual(p.parent, build["POINTER_EARLIER"].parent)
        self.assertEqual(p.target_system, build["SETTINGS_POINTER"].target_system)
        self.assertEqual(build["DRIVERS"][p], build["DRIVERS"][build["LAUNCH_ROWS"]])
        self.assertEqual(len({p.outer_block(n) for n in p.changes}), 73)
        self.assertEqual(set(p.changes) - set(build["POINTER_EARLIER"].changes),
                         (set(build["LAUNCH_ROWS"].changes) - {28890}) | {28893})
        self.assertEqual(p.outer_block(28893), build["SCROLL_TILES"].outer_block(28893))
        self.assertEqual(p.outer_block(28893), 386929)
        for n in (28891, 28892, 28894, 32767):
            with self.assertRaises(ValueError):
                p.outer_block(n)

    def test_standalone_guest_is_distinct_and_rejects_other_inputs(self):
        standalone = runpy.run_path(str(HERE/"build-h4-standalone.py"))
        self.assertEqual(history["keyguard"]["GUESTS"][
            "70a7351f70fa93ca14fa991577b65d7302ed041e48a9a863cb1fbb10fbd2ca97"], "715")
        self.assertNotEqual(standalone["volume"], standalone["partition"])
        with self.assertRaises(ValueError):
            standalone["guest_bytes"](b"wrong guest")

    def test_log_buffers_stay_bound_to_the_correct_guest(self):
        with self.assertRaisesRegex(ValueError, "Unexpected VM log hook"):
            history["log_profile"]("709", iter([(2000, 42, 5, 4, b"resized")]), None)
        for trial in ("699", "705", "707", "710", "711", "712", "714", "715", "unknown"):
            with self.assertRaisesRegex(ValueError, "Missing or ambiguous"):
                history["log_profile"](trial, [], None)

    def test_device_pair_never_overwrites_the_last_vendor_block(self):
        p = build["DEVICE_PAIR"]
        mapped = [p.outer_block(n) for n in p.changes]
        self.assertEqual(len(set(mapped)), 16)
        self.assertEqual(mapped[-4:], [386925, 386927, 386928, 386929])
        self.assertNotIn(386926, mapped)
        for n in (-1, 28894, 28901, 32767):
            with self.assertRaises(ValueError):
                p.outer_block(n)
        with self.assertRaisesRegex(ValueError, "Unexpected VM"):
            build["pack"](b"invalid", b"data", p)

    def test_two_kinds_of_reuse_cannot_overlap(self):
        comp = history["load"]("audit-h4-composer")
        def read(count, legacy=1, magic=b"H4COPY03"):
            entry = comp["ENTRY"].pack(magic,1,100,200,4096*count+legacy,1,3,0)
            saved, tiles = {}, {}
            comp["copy_entries"](entry,{1:(70,90,0,100,200,0)},saved=saved,tiles=tiles)
            return saved, tiles
        self.assertEqual(read(21192), ({1:0},{1:21192}))
        self.assertEqual(read(0,3465), ({1:1732},{1:0}))
        for bad in ((21193,),(-1,),(17,0),(20,3),(0,3467),(0,1,b"H4COPY02")):
            with self.assertRaises(ValueError):
                read(*bad)

    def test_scroll_reuse_needs_a_matching_opaque_layout_in_each_swipe(self):
        comp = history["load"]("audit-h4-composer")
        label = ("down", "up", "down2", "up2", "down3", "up3")
        layer = lambda n,h,y,f: (n,196610,1536,h,int.from_bytes(f,"little"),6144,
                                  2 if n else 1,25,0,y,1536,y+h)
        planes = [layer(0,2048,0,b"XB24"),layer(1,48,0,b"AB24"),layer(2,234,1814,b"AB24")]
        tour = {key:dict(drm=dict(first_sequence=4*i+2,last_sequence=4*i+4,commits=2))
                for i,key in enumerate(label)}
        frames = {i:(1,2,0,20*i,20*i+8,0) for i in range(1,13)}
        rows = {i:(1,1,3,3) for i in frames}
        commits = [(2*i,0,20*i+4) for i in frames]
        tiles = {i:16000 if i%2 else 0 for i in frames}
        layers = dict.fromkeys(frames,planes)
        def report():
            return comp["copy_report"](rows,frames,commits,tour,tiles=tiles,layers=layers)
        self.assertEqual(report()["up2"]["tiles"],16000)
        panel_cost = history["load"]("replay-h4-spacing")["panel_cost"]
        records = [[2*i,i,i*20-8,i*20-5,0,i*20,i*20+8,0,"compact",planes] for i in frames]
        reuse = {str(i): tiles[i] for i in frames}
        saved = {str(i): 0 for i in frames}
        copies = {str(i): list(rows[i]) for i in frames}
        self.assertEqual(panel_cost(tour, records)["retained_tiles"],None)
        measured = panel_cost(tour,records,reuse,saved,copies)
        self.assertEqual(measured,dict(frames=12, retained_tiles=96000, retained_frames=6,
                                       validate_to_present_ns=[8]*12))
        for bad in (21193, -1, True, None, 0):
            with self.assertRaises(ValueError):
                panel_cost(tour,records,{**reuse,"1":bad},saved,copies)
        with self.assertRaises(ValueError):
            panel_cost(tour,records,reuse,{**saved,"1":1},copies)
        layers[7] = planes[1:]
        with self.assertRaisesRegex(ValueError, "Unexpected screen"):
            report()
        layers[7] = planes
        tiles[7] = 0
        with self.assertRaisesRegex(ValueError, "No verified tile reuse"):
            report()
        del tiles[7]
        with self.assertRaisesRegex(ValueError, "Incomplete scroll"):
            report()

    def test_only_premultiplied_three_plane_targets_can_reuse_rows(self):
        profile = build["STILL_ROWS"]
        parent = build["COPY_RELEASE"]
        self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], "697")
        self.assertEqual((profile.parent.guest,profile.parent.vendor,profile.target_system),
                         (parent.ramdisk,parent.vendor,parent.target_system))
        self.assertEqual(len(set(profile.changes)),70)
        comp = history["load"]("audit-h4-composer")
        def entry(n, prepared=1, magic=b"H4COPY02"):
            return comp["ENTRY"].pack(magic,1,100,200,n*2+prepared,1,3,0)
        frames = {1:(70,90,0,100,200,0)}
        saved = {}
        comp["copy_entries"](entry(1732),frames,saved=saved)
        self.assertEqual(saved,{1:1732})
        layer = lambda n,h,y: (n,196610,1536,h,875708993,6144,2,25,0,y,1536,y+h)
        planes = [layer(0,2048,0),layer(1,48,0),layer(2,268,1780)]
        self.assertEqual(comp["still_report"](saved,{1:planes})["rows"],1732)
        for row in (entry(-1),entry(1733),entry(1,0),entry(0,magic=b"H4COPY01")):
            with self.assertRaises(ValueError):
                comp["copy_entries"](row,frames,saved={})
        for layers in ({1:planes[:2]}, {}, {1:[*planes,layer(3,48,10)]}):
            with self.assertRaises(ValueError):
                comp["still_report"](saved,layers)
        with self.assertRaises(ValueError):
            comp["still_report"]({1:0},{1:planes})

    def test_launch_time_requires_matching_expanded_frame_and_continuity(self):
        check = history["load"]("replay-h4-spacing")["launch_cost"]
        events = [(app,[[i+1.,10,15]],i+1.04)
                  for i,app in enumerate(("Settings","Files","Clock","Home"))]
        data = dict(rapid=True,events=events,frames=[[.9,2],[1.1,4],[2.1,6],[3.1,8]])
        audit = {a:dict(first_ms=100.) for a in ("settings","files","clock")}
        layer = lambda n,h,y: [n,196610,1536,h,875708993,6144,2,25,0,y,1536,y+h]
        planes = [layer(0,2048,0),layer(1,48,0),layer(2,268,1780)]
        frames = [[n,n,20,25,0,60,70,0,"premult_expanded",planes] for n in (4,6,8)]
        commits = [[n,0,63] for n in (4,6,8)]
        def report(saved):
            return check(data,commits,audit,frames,saved)
        saved = {"4":25,"6":100,"8":28}
        self.assertEqual(report(saved)["Files"]["retained_rows"],100)
        self.assertEqual(report(None)["Clock"]["validate_to_present_ns"],[40])
        for count in (1733,True,-1):
            with self.assertRaises(ValueError):
                report({**saved,"4":count})
        commits[0][2] = 72
        with self.assertRaises(ValueError):
            report(saved)
        commits[0][2] = 63
        del data["frames"][2]
        self.assertIsNone(report(saved)["Files"])
        self.assertIsNone(report(saved)["Clock"])

    def test_scaled_launch_replay_separates_plane_alpha_and_rejects_bad_evidence(self):
        check = history["load"]("replay-h4-spacing")["launch_cost"]
        events = [(name, [[i+1., 10, 15]], i+1.04)
                  for i, name in enumerate(("Settings", "Files", "Clock", "Home"))]
        data = dict(rapid=True, events=events, frames=[[.9, 2], [1.02, 4], [1.06, 6],
                                                     [1.1, 8], [2.1, 10], [3.1, 12]])
        audit = {a: dict(first_ms=100.) for a in ("settings", "files", "clock")}
        layer = lambda n,h,y: [n,196610,1536,h,875708993,6144,2,25,0,y,1536,y+h]
        full = [layer(0,2048,0),layer(1,48,0),layer(2,268,1780)]
        def launch(flags):
            def plane(n, h, y):
                return [n, (5 << 16) | 2, *layer(n,h,y)[2:]]
            return [[0,(5 << 16) | 2,2160,2400,875708993,8704,2,59,0,0,1536,2048],
                    plane(1,2048,0), [*plane(2,2048,0)[:7],flags,183,244,1353,1804],
                    plane(3,48,0),plane(4,268,1780)]
        frames = [[4,4,20,25,0,60,70,0,"scaled_launch",launch(26)],
                  [6,6,73,77,0,110,120,0,"scaled_launch",launch(27)[::-1]]]
        frames += [[n,n,100*n,100*n+5,0,100*n+20,100*n+28,0,"premult_expanded",full]
                   for n in (8,10,12)]
        # Later apps need complete scaled evidence too.
        frames[-2][-2:] = ["scaled_launch", launch(26)]
        frames[-1][-2:] = ["scaled_launch", launch(27)]
        commits = [[r[0],0,r[5]+1] for r in frames]
        saved = {str(r[1]):0 for r in frames}
        def measured():
            return check(data,commits,audit,frames,saved,scaled_only=True)["Settings"]
        self.assertEqual(measured()["scaled_validate_to_present_ns"],
                         {"unit": [37], "non_unit": [40]})
        with self.assertRaisesRegex(ValueError, "No comparable frames during Files"):
            check(data,commits,audit,frames,saved)
        with self.assertRaisesRegex(ValueError, "No scaled frames during Settings"):
            check(data,commits,audit,[[*r[:8],"premult_expanded",full]
                  for r in frames],saved,scaled_only=True)
        for index, value in ((4,1),(3,65),(8,"premult_expanded"),(9,launch(28))):
            previous, frames[0][index] = frames[0][index], value
            with self.assertRaises(ValueError):
                measured()
            frames[0][index] = previous
        saved["4"] = 1
        with self.assertRaises(ValueError):
            measured()
        saved["4"] = 0
        del data["frames"][1]
        self.assertIsNone(measured())

    def test_copy_release_is_bound_to_headroom_and_changes_only_the_driver(self):
        profile = build["COPY_RELEASE"]
        parent = build["HEADROOM"]
        self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], "696")
        self.assertEqual(profile.parent.guest, parent.ramdisk)
        self.assertEqual(profile.parent.vendor, parent.vendor)
        self.assertEqual(profile.target_system, parent.target_system)
        self.assertEqual(len(set(profile.changes)), 69)
        self.assertTrue(set(parent.changes).isdisjoint(profile.changes))
        self.assertNotEqual(build["DRIVERS"][profile], build["DRIVERS"][build["BAR_BLEND"]])

    def test_reserve_changes_one_byte_for_still_rows_only(self):
        profile, parent = build["RESERVE"], build["STILL_ROWS"]
        self.assertEqual(profile.parent.vendor, parent.vendor)
        self.assertEqual(profile.parent.guest, parent.ramdisk)
        self.assertEqual(profile.target_system, parent.target_system)
        self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], "698")
        self.assertEqual(profile.changes, (10609,))
        self.assertNotIn(profile, build["DRIVERS"])
        update = build["property_bytes"]
        offsets = history["load"]("h4-vm-pacing")["OFFSETS"]
        heap = update(b"base\n", build["HEAP"], offsets)
        sync = update(heap, build["SYNC"], offsets)
        old = update(sync, build["HEADROOM"], offsets)
        new = update(old, profile, offsets)
        self.assertEqual(new, old.replace(b"heapmaxfree=8m", b"heapmaxfree=4m"))
        self.assertEqual(sum(x != y for x, y in zip(old, new)), 1)
        for bad in (heap, sync, new, old[:-1], b"dalvik.vm.heapmaxfree=8m\n"+old,
                    old.replace(b"4000000", b"7000000", 1), b"ro.input.resampling=true\n"+old):
            with self.assertRaises(ValueError):
                update(bad, profile, offsets)

    def test_headroom_changes_only_two_digits_on_original_blend_vendor(self):
        profile = build["HEADROOM"]
        api = history["load"]("h4-vm-pacing")
        update, offsets = build["property_bytes"], api["OFFSETS"]
        self.assertEqual(profile.parent.vendor, build["BAR_BLEND"].vendor)
        self.assertEqual(profile.parent.guest, build["BAR_BLEND"].ramdisk)
        self.assertEqual(profile.target_system, build["BAR_BLEND"].target_system)
        self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], "695")
        self.assertEqual(profile.changes, (10609,))
        self.assertNotIn("headroom", api["SETTINGS"])
        heap = update(b"base\n", build["HEAP"], offsets)
        original = update(heap, build["SYNC"], offsets)
        result = update(original, profile, offsets)
        self.assertEqual(result, original.replace(b"=7000000\n", b"=4000000\n"))
        self.assertEqual(result.count(b"=4000000\n"), 2)
        for bad in (heap, result, original[:-1], original.replace(b"7000000", b"4000000", 1),
                    b"ro.input.resampling=false\n"+original, original+original,
                    update(heap, build["BUDGET"], offsets)):
            with self.assertRaises(ValueError):
                update(bad, profile, offsets)

    def test_bar_blend_changes_only_the_composer_on_sync(self):
        parent = build["SYNC"]
        p = build["BAR_BLEND"]
        self.assertEqual(history["keyguard"]["GUESTS"][p.ramdisk], "693")
        self.assertEqual(p.parent.vendor, parent.vendor)
        self.assertEqual(p.parent.guest, parent.ramdisk)
        self.assertEqual(p.target_system, parent.target_system)
        self.assertEqual(len({p.outer_block(i) for i in p.changes}), 64)
        self.assertTrue(set(p.changes).isdisjoint(parent.changes))
        self.assertNotEqual(build["DRIVERS"][p], build["DRIVERS"][build["RESTORE"]])

    def test_restored_app_preserves_system_and_needs_a_matched_present(self):
        p = build["RESTORE"]
        self.assertEqual(p.parent.vendor, build["QUICK"].vendor)
        self.assertEqual(p.target_system, build["HEAP"].target_system)
        self.assertEqual(len({p.outer_block(n) for n in p.changes}), 74)
        self.assertEqual(history["keyguard"]["GUESTS"][p.ramdisk], "686")
        comp = history["load"]("audit-h4-composer")
        layers = [(0,393218,2160,2400,875708993,8704,2,59,0,0,1536,2048),
                  (1,393218,1536,2048,875708993,6144,2,25,0,0,1536,2048),
                  (2,393218,1536,2048,875709016,6144,2,26,148,198,1388,1850),
                  (3,393218,1536,2048,875708993,6144,2,26,148,198,1388,1850),
                  (4,393218,1536,48,875708993,6144,2,25,0,0,1536,48),
                  (5,393218,1536,268,875708993,6144,2,25,0,1780,1536,2048)]
        data = {"frames": [[0, 6], [.02, 8]]}
        records = {43: (1, 5, 6, 8, 10, 0), 44: (11, 5000, 0, 7011, 7012, 0)}
        commits = [[n, 0x31544b56, *([t]*5)] for n, t in ((6, 9), (8, 7011))]
        def audit():
            return comp["restore_frames"](records, commits, {43: layers, 44: layers}, data)
        self.assertEqual(audit(), {"client_ms": [0.0], "direct_ms": [.007],
                                   "all_client_frames": 1, "submissions": 2})
        layers[3] = (*layers[3][:-1], 1849)
        self.assertEqual(audit()["direct_ms"], [])
        records[45] = records[44]
        with self.assertRaises(ValueError):
            audit()
        del records[45]
        commits.pop()
        with self.assertRaises(ValueError):
            audit()

    def test_quick_transition_comparison_is_independent_of_files(self):
        p = build["QUICK"]
        self.assertEqual(p.parent, build["FILES"].parent)
        self.assertEqual(p.target_system, build["HEAP"].target_system)
        self.assertNotEqual(p.target_system, build["FILES"].target_system)
        self.assertNotEqual(p.vendor, p.parent.vendor)
        self.assertEqual(p.changes, build["HALF"].changes)
        self.assertEqual(history["keyguard"]["GUESTS"][p.ramdisk], "685")
        self.assertEqual(p.outer_block(28891), 386927)
        with self.assertRaises(ValueError):
            p.outer_block(28902)

    def test_files_system_update_is_scoped(self):
        p = build["FILES"]
        self.assertEqual(p.parent.guest, build["HEAP"].ramdisk)
        self.assertEqual(p.vendor, build["HEAP"].vendor)
        self.assertNotEqual(p.target_system, p.parent.system)
        self.assertNotIn(p, build["DRIVERS"])
        self.assertEqual(history["keyguard"]["GUESTS"][p.ramdisk], "683")
        self.assertEqual(len(p.changes), 2064)
        self.assertEqual(len({p.outer_block(n) for n in p.changes}), len(p.changes))
        self.assertEqual(p.outer_block(334615), 387696)
        self.assertEqual(p.outer_block(336660), 391701)
        for n in (-1, 2, 183198, 196622, 327681, 334611, 336661):
            with self.assertRaises(ValueError):
                p.outer_block(n)
        with self.assertRaises(ValueError):
            build["files_clusters"](None, b"bad delta")

    def test_files_speed_is_prior_to_the_launcher_request(self):
        info = b"GetBestInfo: odex next to the dex file ("
        app = b"/system/priv-app/DocumentsUI/oat/arm64/DocumentsUI.odex"
        msg = info + app + b") is kOatUpToDate with filter 'speed' executable 'false'"
        row = (1082, 966, 3722, 4, msg)
        other = (1082, 966, 3500, 4, info+b"/system/framework/oat/arm64/apex@foo.odex)")
        span = dict(start_seq=15011, display_seq=15155)
        check = history["files_speed"]
        self.assertEqual(check([row, other, row], span)["selection_seq"], 3722)
        for change in ([row], [other], [row, other, (*row[:4], msg.replace(b"speed", b"verify"))],
                       [other, (1082, 967, *row[2:])], [other, (1082, 966, 15200, 4, msg)],
                       [other, row, (1082, 966, 3723, 4, b"Running dex2oat: "+app)]):
            with self.assertRaises(ValueError):
                check(change, span)

    def test_vm_mapper_stays_out_of_device_package(self):
        baseline, mapped = build["LIFT"], build["REUSE"]
        self.assertEqual(mapped.parent.guest, baseline.ramdisk)
        self.assertEqual(mapped.parent.vendor, baseline.vendor)
        self.assertEqual(mapped.target_system, baseline.target_system)
        self.assertNotEqual(mapped.vendor, baseline.vendor)
        self.assertNotIn(mapped, build["DRIVERS"])
        device = history["load"]("export-h4-bands")
        with self.assertRaisesRegex(ValueError, "Unsupported diagnostic profile"):
            device["remove_vm_log_hook"](None, profile=mapped)
        shifted = build["SHIFT"]
        self.assertEqual(shifted.parent.guest, mapped.ramdisk)
        self.assertEqual(shifted.parent.vendor, mapped.vendor)
        self.assertEqual(shifted.target_system, mapped.target_system)
        with self.assertRaisesRegex(ValueError, "Unsupported diagnostic profile"):
            device["remove_vm_log_hook"](None, profile=shifted)

    def test_shared_draws(self):
        def record(frame, count=14, pid=684):
            msg = f"J72Bands shared frame {frame} helper bands {count}"
            return (1000, pid, 10+frame, 4, msg.encode())
        sample = [record(33),record(65)]
        check = history["band_work"]
        self.assertEqual(check(sample+sample), (684,65))
        for invalid in ([],sample[:1],sample+[record(97,32)],sample+[record(33,12)],
                        sample+[record(44)],sample+[record(97,pid=685)]):
            with self.assertRaises(ValueError):
                check(invalid)

    def test_half_overlay_preserves_vendor_tail_and_device_profile(self):
        shifted, half = build["SHIFT"], build["HALF"]
        self.assertEqual(half.parent.guest, shifted.ramdisk)
        self.assertEqual(half.parent.vendor, shifted.vendor)
        self.assertEqual(half.target_system, shifted.target_system)
        self.assertEqual(half.outer_block(28890), 386925)
        self.assertEqual(half.outer_block(28891), 386927)
        self.assertNotIn(386926, [half.outer_block(n) for n in half.changes])
        for n in (-1, 28902, 32767):
            with self.assertRaisesRegex(ValueError, "vendor extent"):
                half.outer_block(n)
        with self.assertRaisesRegex(ValueError, "vendor extent"):
            shifted.outer_block(28891)
        with self.assertRaisesRegex(ValueError, "Unsupported diagnostic profile"):
            history["load"]("export-h4-bands")["remove_vm_log_hook"](None, profile=half)
        fade = build["FADE"]
        self.assertEqual(fade.parent.guest, half.ramdisk)
        self.assertEqual(fade.parent.vendor, half.vendor)
        self.assertEqual(fade.target_system, half.target_system)
        self.assertEqual(fade.changes, (28884,28885,28886))
        with self.assertRaisesRegex(ValueError, "Unsupported diagnostic profile"):
            history["load"]("export-h4-bands")["remove_vm_log_hook"](None, profile=fade)

    def test_fade_only_preserves_original_mapper_and_timing(self):
        isolated, fade = build["FADE_ONLY"], build["FADE"]
        self.assertEqual(isolated.parent, build["REUSE"].parent)
        self.assertEqual(isolated.parent.vendor, build["LIFT"].vendor)
        self.assertEqual(isolated.parent.guest, build["LIFT"].ramdisk)
        self.assertEqual(isolated.delta, fade.delta)
        self.assertEqual(isolated.changes, fade.changes)
        self.assertNotEqual(isolated.vendor, fade.vendor)
        with self.assertRaisesRegex(ValueError, "Unsupported diagnostic profile"):
            history["load"]("export-h4-bands")["remove_vm_log_hook"](None, profile=isolated)

    def test_tiles_change_only_composer_on_fade_baseline(self):
        tiles, base = build["TILES"], build["FADE_ONLY"]
        rows = build["ROWS"]
        self.assertEqual(rows.parent, tiles.parent)
        self.assertNotEqual(build["DRIVERS"][rows], build["DRIVERS"][tiles])
        self.assertTrue(set(rows.changes).isdisjoint(base.changes))
        self.assertEqual(tiles.parent.guest, base.ramdisk)
        self.assertEqual(tiles.parent.vendor, base.vendor)
        self.assertEqual(tiles.target_system, base.target_system)
        self.assertTrue(set(tiles.changes).isdisjoint(base.changes))
        self.assertNotEqual(build["DRIVERS"][tiles], build["DRIVERS"][build["LIFT"]])
        with self.assertRaisesRegex(ValueError, "Unsupported diagnostic profile"):
            history["load"]("export-h4-bands")["remove_vm_log_hook"](None, profile=tiles)

    def test_keyboard_grid_pins_and_extent(self):
        grid, solid = build["GRID"], build["SOLID"]
        self.assertEqual(grid.parent.guest, solid.ramdisk)
        self.assertEqual(grid.vendor, solid.vendor)
        self.assertEqual(grid.parent.system, solid.target_system)
        self.assertNotEqual(grid.target_system, grid.parent.system)
        self.assertEqual(grid.outer_block(203309), 212569)
        for n in (187603,220116):
            with self.assertRaisesRegex(ValueError, "system extent"):
                grid.outer_block(n)
        with self.assertRaisesRegex(ValueError, "shifted"):
            history["timing"](dict(trial="651"), dict(events=[["Settings", [[3.,168,168]], 3.07]]), {}, 0)
        with self.assertRaisesRegex(ValueError, "manifest"):
            history["load"]("h4-grid")["manifest"](b"wrong")

    def test_profile_pins(self):
        for version, profile in (("641", build["MOTION"]), ("642", build["HISTORY"]),
                                 ("647", build["LAUNCH"]), ("648", build["DIRECT"]),
                                 ("649", build["SCALE"]), ("650", build["SOLID"]),
                                 ("651", build["GRID"]), ("652", build["BANDS"]),
                                 ("654", build["SHADE"]), ("656", build["LIFT"]),
                                 ("658", build["REUSE"]), ("659", build["SHIFT"]),
                                 ("660", build["HALF"]), ("661", build["FADE"]),
                                 ("662", build["FADE_ONLY"]), ("664", build["TILES"]),
                                 ("665", build["ROWS"]), ("667", build["PRESS_TRACE"]),
                                 ("668", build["HOME_MAP"]), ("669", build["HOME_HOLD"]), ("670", build["WALL"]),
                                 ("671", build["PLAIN"]), ("673", build["OPAQUE"]),
                                 ("675", build["PHASE"]),
                                 ("676", build["LEAD"]),
                                 ("677", build["HEAP"])):
            self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], version)
            self.assertEqual(tuple(sorted(set(profile.changes))), profile.changes)
            with self.assertRaisesRegex(ValueError, "Unexpected VM input"):
                build["pack"](b"wrong", b"wrong", profile)
        self.assertTrue(set(build["MOTION"].changes).isdisjoint(build["HISTORY"].changes))
        feedback = history["load"]("h4-feedback")
        for profile in (build["LAUNCH"], build["DIRECT"], build["SCALE"], build["SOLID"]):
            self.assertEqual(profile.parent.system, feedback["SYSTEM"])
            self.assertEqual(profile.parent.guest, feedback["GUEST"])
            self.assertEqual(profile.parent.vendor, build["HISTORY"].vendor)
            with self.assertRaises(ValueError):
                build["ramdisk"](b"wrong", profile)

    def test_trace_system_only(self):
        profile, rows = build["PRESS_TRACE"], build["ROWS"]
        self.assertEqual(profile.parent.guest, rows.ramdisk)
        self.assertEqual(profile.parent.system, rows.target_system)
        self.assertEqual(profile.vendor, rows.vendor)
        self.assertEqual(profile.target_system, history["load"]("h4-launch-trace")["SYSTEM"])
        self.assertNotIn(profile, build["DRIVERS"])
        with self.assertRaisesRegex(ValueError, "Unsupported diagnostic profile"):
            history["load"]("export-h4-bands")["remove_vm_log_hook"](None, profile=profile)
        self.assertEqual(len(profile.changes), 7353)
        self.assertEqual(len({profile.outer_block(n) for n in profile.changes}), 7353)
        for n in (-1, 2, 334613, 344064, 266730):
            with self.assertRaisesRegex(ValueError, "system extent"):
                profile.outer_block(n)

    def test_app_and_composer_phases_keep_the_mapper_and_launcher(self):
        for name in ("PHASE", "LEAD"):
            variant = build[name]
            self.assertEqual(variant.parent.guest, build["OPAQUE"].ramdisk)
            self.assertEqual(variant.parent.vendor, build["OPAQUE"].vendor)
            self.assertEqual(variant.target_system, build["PLAIN"].target_system)
            self.assertEqual(variant.changes, (18, 10609))
            self.assertNotIn(variant, build["DRIVERS"])
            self.assertNotIn(variant, build["HOME_MAPPERS"])
        self.assertNotEqual(build["PHASE"].delta, build["LEAD"].delta)
        with self.assertRaisesRegex(ValueError, "Unexpected phase profile"):
            build["install_shift"](None, None, build["OPAQUE"])

    def test_heap_profile_changes_only_three_free_space_targets(self):
        profile = build["HEAP"]
        self.assertEqual(profile.parent, build["PHASE"].parent)
        props = b"dalvik.vm.heapgrowthlimit=128m\ndalvik.vm.heapsize=256m\n"
        offsets = history["load"]("h4-vm-pacing")["OFFSETS"]
        update = build["property_bytes"]
        result = update(props, profile, offsets)
        self.assertEqual(result, props+b"dalvik.vm.heaptargetutilization=0.75\ndalvik.vm.heapminfree=512k\n"
                         b"dalvik.vm.heapmaxfree=8m\n")
        for trial in (profile, build["PHASE"], build["LEAD"]):
            for bad in (result, props[:-1], update(props, build["PHASE"], offsets)):
                with self.assertRaisesRegex(ValueError, "base settings"):
                    update(bad, trial, offsets)

    def test_pool_must_be_enabled_by_system_and_refilled_by_same_zygote(self):
        check = history["pool_evidence"]
        ask = (1000, 825, 64, 4, b"usapPoolEnabled = true")
        status = (0, 661, 65, 4, b"USAP Pool status change: ENABLED")
        fill = (0, 661, 66, 4, b"Delayed USAP Pool refill. New USAPs: 2")
        later = (0, 661, 101, 4, b"Priority USAP Pool refill. New USAPs: 1")
        self.assertEqual(check([ask], [status], [later, fill, fill], 825),
                         dict(zygote=661, enabled=65, refills=2))
        for client, server, rows in (([], [status], [fill]), ([ask], [], [fill]),
                ([(0, *ask[1:])], [status], [fill]), ([ask], [status], [later]),
                ([ask], [status], [fill, (0, 660, *later[2:])]),
                ([ask], [status], [fill, (*later[:4], later[4][:-1]+b"3")]),
                ([ask], [status], [fill, (*fill[:4], later[-1])])):
            with self.assertRaises(ValueError):
                check(client, server, rows, 825)
        with self.assertRaises(ValueError):
            check([ask], [status], [fill], 826)

    def test_pool_and_parallel_fade_remain_isolated(self):
        pool, fade, heap = build["POOL"], build["PARALLEL_FADE"], build["HEAP"]
        self.assertEqual(pool.parent, heap.parent)
        props = build["property_bytes"]
        offsets = history["load"]("h4-vm-pacing")["OFFSETS"]
        self.assertEqual(props(b"base\n", pool, offsets), props(b"base\n", heap, offsets) +
                         b"dalvik.vm.usap_pool_enabled=true\ndalvik.vm.usap_pool_size_max=2\n")
        self.assertEqual(fade.parent.vendor, heap.vendor)
        self.assertEqual(fade.parent.guest, heap.ramdisk)
        self.assertEqual(fade.target_system, heap.target_system)
        self.assertEqual(fade.parent.system, pool.target_system)
        self.assertFalse(set(fade.changes).intersection(heap.changes))
        self.assertNotIn(pool, build["DRIVERS"])
        self.assertNotEqual(build["DRIVERS"][fade], build["DRIVERS"][build["OPAQUE"]])
        with self.assertRaises(ValueError):
            props(b"base\n", fade, offsets)

    def test_parallel_fade_activity(self):
        def sample(number):
            return (1000, 658, number+100, 4,
                    f"J72Fade shared frame {number} helper bands 15".encode())
        read = history["band_work"]
        self.assertEqual(read([sample(1), sample(5)], marker=b"J72Fade", interval=4), (658, 5))
        with self.assertRaises(ValueError):
            read([sample(1), sample(5)])
        with self.assertRaises(ValueError):
            read([sample(1), sample(4)], marker=b"J72Fade", interval=4)

    def test_split_fade_needs_unique_record_and_anchored_neighbor(self):
        def sample(writer=836, after=14525, nano=85000000, copy=False):
            buf = bytearray(65536)
            h = history["decoder"]["HEADER"]
            tag = b"\x04drmhwc\0J72Flat frame "
            def row(pid, seq, stamp, data):
                return h.pack(1000, pid, pid, seq, 46, stamp, len(data))+data
            initial = row(699, 14522, 10000000, tag+b"1 repeated rows 1446\0")
            buf[:len(initial)] = initial
            report = row(699, 14524, 80000000, tag+b"5 repeated rows 1412\0")
            remaining = len(report)-14
            buf[16384-remaining:16384] = report[:remaining]
            tail = report[remaining:]+row(writer, after, nano, b"\x04ImeTracker\0sample\0")
            buf[32768:32768+len(tail)] = tail
            if copy:
                buf[49152:49152+len(tail)] = tail
            return bytes(buf)
        read = history["flat_reports"]
        self.assertEqual(read(sample(), 699, 836), dict(frames_min=5, rows=[1446, 1412]))
        for bad in (sample(writer=835), sample(after=14526), sample(nano=79000000),
                    sample(nano=281000000), sample(copy=True)):
            with self.assertRaises(ValueError):
                read(bad, 699, 836)

    def test_flat_fade_requires_the_active_composer_and_valid_rows(self):
        check = history["repeated_rows"]
        def row(seq, n, count, pid=681):
            msg = f"J72Flat frame {n} repeated rows {count}".encode()
            return 1000, pid, seq, 4, msg
        a, b = row(12, 1, 1446), row(21, 5, 1732)
        self.assertEqual(check([b, a, a], 681), {"frames_min": 5, "rows": [1446, 1732]})
        for bad in (row(10, 9, 1280), row(24, 9, 1767), row(22, 7, 512), row(22, 9, 0),
                    row(21, 5, 1234), row(22, 9, 1721, 682)):
            with self.assertRaises(ValueError):
                check([a, b, bad], 681)
        flat = build["FLAT_FADE"]
        self.assertEqual(flat.parent, build["PARALLEL_FADE"].parent)
        self.assertNotEqual(build["DRIVERS"][flat], build["DRIVERS"][build["PARALLEL_FADE"]])
        self.assertEqual(flat.target_system, build["HEAP"].target_system)
        for profile, trial in ((flat, "681"), (build["PARALLEL_FADE"], "679"), (build["POOL"], "678")):
            self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], trial)
            for n in profile.changes:
                self.assertEqual(profile.outer_block(n), n+build["VENDOR_BLOCK"])

    def test_launcher_mapper_is_vm_only(self):
        parent = build["PRESS_TRACE"]
        for name in ("HOME_MAP", "HOME_HOLD"):
            profile = build[name]
            self.assertEqual(profile.target_system, parent.target_system)
            self.assertEqual(profile.parent.vendor, parent.vendor)
            self.assertEqual(profile.parent.guest, parent.ramdisk)
            self.assertNotEqual(profile.vendor, parent.vendor)
            self.assertEqual(len({profile.outer_block(i) for i in profile.changes}), 26)
            self.assertNotIn(profile, build["DRIVERS"])
            with self.assertRaisesRegex(ValueError, "Unsupported diagnostic profile"):
                history["load"]("export-h4-bands")["remove_vm_log_hook"](None, profile=profile)
        self.assertEqual(len(set(build["HOME_MAPPERS"].values())), 2)

    def test_workspace_art_bounds(self):
        profile = build["WALL"]
        self.assertEqual(profile.parent.guest, build["HOME_MAP"].ramdisk)
        self.assertEqual(profile.vendor, build["HOME_MAP"].vendor)
        self.assertEqual(profile.parent.system, build["PRESS_TRACE"].target_system)
        self.assertLess(set(profile.changes), set(build["PRESS_BLOCKS"]))
        self.assertEqual(len({profile.outer_block(n) for n in profile.changes}), 3365)
        wall = history["load"]("h4-native-wall")
        source = (HERE / "tablet-style/TabletHeader.java").read_text()
        changed = wall["native_art"](source)
        self.assertIn("b.width() == 1536 && b.height() <= 2048", changed)
        self.assertIn("art.getWidth() == width && art.getHeight() == height", changed)
        self.assertEqual(changed.count("Bitmap.createScaledBitmap("), 1)
        self.assertIn("PorterDuff.Mode.DST_IN", changed)
        plain = build["PLAIN"]
        self.assertEqual(plain.parent.guest, build["ROWS"].ramdisk)
        self.assertEqual(plain.vendor, build["ROWS"].vendor)
        self.assertNotIn(plain, build["DRIVERS"])
        self.assertNotEqual(plain.target_system, profile.target_system)
        self.assertLess(set(plain.changes), set(build["PRESS_BLOCKS"]))
        self.assertEqual(len({plain.outer_block(n) for n in plain.changes}), 3382)
        clean = wall["native_art"](source, plain=True)
        self.assertNotIn("J72PressNs", clean)
        self.assertIn("Bitmap.createScaledBitmap(", clean)
        with self.assertRaises(ValueError):
            wall["native_art"](source.replace("art.getHeight()", "0"))

    def test_raised_premultiplied_taskbar_geometry(self):
        layout = history["load"]("audit-h4-composer")["screen_layout"]
        def plane(z, h, y=0):
            return (z, 196610, 1536, h, 875708993, 6144, 2, 25, 0, y, 1536, y+h)
        base = [plane(0,2048), plane(1,48)]
        self.assertEqual(layout(base+[plane(2,234,1780)]), "raised_premult")
        opaque = list(base[0])
        opaque[4], opaque[6] = 875709016, 1
        bars = [tuple(opaque), base[1]]
        self.assertEqual(layout(bars+[plane(2,234,1780)]), "raised_opaque")
        for y in (1779, 1781):
            self.assertEqual(layout(bars+[plane(2,234,y)]), "other")
        self.assertEqual(build["OPAQUE"].parent.guest, build["PLAIN"].ramdisk)
        self.assertEqual(build["OPAQUE"].parent.vendor, build["ROWS"].vendor)
        self.assertEqual(build["OPAQUE"].target_system, build["PLAIN"].target_system)
        self.assertEqual(len(build["OPAQUE"].changes), 66)
        self.assertEqual(layout(base+[plane(2,234,1814)]), "premult_compact")
        for y in (1779,1781):
            self.assertEqual(layout(base+[plane(2,234,y)]), "other")
        for field in (4,5,6,7,8,10):
            bad = list(base[0])
            bad[field] ^= 1
            self.assertNotEqual(layout([tuple(bad),base[1],plane(2,234,1780)]),
                                "raised_premult")

    def test_lock_prompt_must_have_a_matching_direct_present(self):
        api = history["load"]("audit-h4-composer")
        def plane(z,h,y=0):
            return (z, 4 << 16 | 2, 2160 if not z else 1536,h,
                    int.from_bytes(b"AB24", "little"),8704 if not z else 6144,2,
                    59 if not z else 25,0,y,1536,min(y+h,2048))
        lock = [plane(0,2400),plane(1,48),plane(2,2048),plane(3,252,1796)]
        layout = api["screen_layout"]
        self.assertEqual(layout(lock), "shade")
        self.assertEqual(layout(lock[:-1]+[plane(3,252,1814)]), "shade")
        self.assertEqual(layout(lock[:-1]+[plane(3,252,1813)]), "other")
        self.assertEqual(layout(lock[:-1]+[plane(3,234,1814)]), "shade")
        show = [(v[0],5 << 16 | 2,*v[2:]) for v in
                [lock[0],plane(1,2048),plane(2,48),plane(3,2048),plane(4,252,1796)]]
        self.assertEqual(layout(show), "shade_app")
        boot = dict(frames=[[1.,2],[2.,4],[3.,6]],locked=1.,home=3.)
        trace = [[2*n,0x31544b56,*(100*n+j for j in range(5))] for n in range(1,4)]
        records = {n: (100*n-20,100*n-10,0,100*n-5,100*n+5,0) for n in (1,2)}
        check = api["shade_frames"]
        layers = {1:lock, 2:show}
        self.assertEqual(check(records, trace, layers, boot)["with_app"], 1)
        for bad in ({**records, 1:(80,90,91,95,105,0)}, {**records, 5:records[1]}, {1:records[1]}):
            with self.assertRaises(ValueError):
                check(bad, trace, layers, boot)
        with self.assertRaises(ValueError):
            check(records, trace, {1:lock,2:lock[:-1]}, boot)

    def test_launch_geometry_reports_only_observed_stages(self):
        stages = history["load"]("audit-h4-composer")["launch_stages"]
        rows = [(3.7, "below_status_compact"), (3.1,"compact"), (3.2, "scaled_launch"),
                (4.2, "fade_compact"), (3.5,"paired_launch"), (4.23,"fade_compact"), (4.3,"compact")]
        self.assertEqual(stages(3,rows), dict(scale=200,stack=500,fade=1200,compact=1300,stack_to_fade=700))
        self.assertEqual(stages(3,rows[:3]), dict(scale=200,stack=700))
        with self.assertRaises(ValueError):
            stages(3.4,rows)

    def test_new_paths_require_matching_geometry_and_direct_submissions(self):
        composer = history["load"]("audit-h4-composer")
        def plane(z, h, y=0, *, wall=False, app=False, fade=False):
            return (z, 4 << 16 | 2, 2160 if wall else 1536, h,
                    int.from_bytes(b"XB24" if app else b"AB24", "little"),
                    8704 if wall else 6144, 1 if app else 2,
                    59 if wall else 24 if fade else 25, 0, y, 1536, min(y+h, 2048))
        drawer = [plane(0,2400,wall=True), plane(1,2048), plane(2,48), plane(3,252,1796)]
        fade = [plane(0,2048,app=True), plane(1,2048,fade=True), plane(2,48), plane(3,234,1814)]
        layout = composer["screen_layout"]
        self.assertEqual(layout(drawer), "home_initial")
        self.assertEqual(layout(drawer[:3]+[plane(3,268,1796)]), "home_clipped")
        self.assertEqual(layout(drawer[:3]+[plane(3,268,1795)]), "other")
        self.assertEqual(layout(fade), "fade_compact")
        self.assertEqual(layout(fade[:1]+[plane(1,2047,fade=True)]+fade[2:]), "other")
        layers = {n: (drawer if n == 1 else fade) for n in range(1,5)}
        data = dict(events=[[name, [[3*i,0,0]], 3*i+.1]
                            for i,name in enumerate(("Apps","Settings","Files","Clock"))],
                    frames=[(3*n-2.8,2*n) for n in layers])
        records = {n: (100*n-20, 100*n-10, 0, 100*n-5, 100*n+5, 0) for n in layers}
        trace = [[2*n,0x31544b56,*(100*n+j for j in range(5))] for n in layers]
        check = composer["launch_frames"]
        self.assertEqual(check(records, trace, layers, data)["Files"]["new_path"], 1)
        for invalid in ({**records, 5: records[1]}, {**records, 1: (80,90,92,95,105,0)}):
            with self.assertRaises(ValueError):
                check(invalid, trace, layers, data)
        with self.assertRaises(ValueError):
            check(records, trace[:-1], layers, data)
        with self.assertRaisesRegex(ValueError, "scaled launch"):
            check(records, trace, layers, data, require_scale=True)
        def scaled(x=30, y=40, flags=27, right=1506, bottom=2008):
            fg = (*plane(2, 2048)[:7], flags, x, y, right, bottom)
            return [(r[0], 5 << 16 | 2, *r[2:]) for r in
                    [*drawer[:2], fg, plane(3, 48), plane(4, 268, 1780)]]
        for flags in (26, 27):
            self.assertEqual(layout(scaled(flags=flags)), "scaled_launch")
        raised = fade[:-1]+[plane(3,234,1780)]
        self.assertEqual(layout(raised), "raised_taskbar")
        self.assertEqual(layout(raised[:-1]+[plane(3,234,1779)]), "other")
        rect = scaled()[2][7:]
        paired = [(r[0], 6 << 16 | 2, *r[2:]) for r in [
            *drawer[:2], (*plane(2,2048,app=True)[:7], *rect),
            (*plane(3,2048)[:7], *rect), plane(4,48), plane(5,268,1780)]]
        self.assertEqual(layout(paired), "paired_launch")
        paired[3] = (*paired[3][:-1], 2007)
        self.assertEqual(layout(paired), "other")
        for bad in [scaled(flags=24), scaled(right=1505), scaled(y=46,bottom=2002),
                    scaled(195,260,27,1341,1788), scaled()[:-1]]:
            self.assertEqual(layout(bad), "other")
        for n in (5, 6, 7):
            layers[n] = scaled()
            records[n] = (100*n-20, 100*n-10, 0, 100*n-5, 100*n+5, 0)
            trace.append([2*n,0x31544b56,*(100*n+j for j in range(5))])
            data["frames"].append((3*(n-4)+.4,2*n))
        report = check(records, trace, layers, data, require_scale=True)
        self.assertEqual(report["Clock"]["scale_frames"], 1)
        records[6] = (580, 590, 592, 595, 605, 0)
        with self.assertRaisesRegex(ValueError, "scaled launch for Files"):
            check(records, trace, layers, data, require_scale=True)

    @staticmethod
    def samples():
        return [(2000, 42, seq, 4, name + b": ring buffer is 8 MiB (2 MiB consumed, 76 KiB readable), "
                 b"max entry is 5120 B, max payload is 4068 B\n")
                for seq, name in enumerate((b"main", b"events", b"system"), 101)]

    def test_report(self):
        rows = self.samples()
        self.assertEqual(history["ring_writer"](rows + rows + [(2000, 42, 104, 4, b"")]), 42)

    def test_settings_tied_to_verified_system_server(self):
        check = history["load"]("audit-h4-timeline")["settings_identity"]
        def start(pid, seq, server=831):
            return (1000,server,seq,4,f"Start proc {pid}:com.android.settings/1000 for top-activity".encode())
        def bind(seq, pid=1275):
            return (seq,pid,None,None,None)
        first, bound = start(1275,8571), bind(8640)
        self.assertEqual(check(831,[first,first],[bound,bound]), 1275)
        for rows, events in (([],[bound]), ([first],[]), ([first],[bind(8500)]),
                             ([start(1275,8571,832)],[bound]), ([first],[bind(8640,1211)]),
                             ([first,start(1290,8600)],[bound]), ([first],[bound,bind(8800)])):
            with self.assertRaises(ValueError):
                check(831,rows,events)

    def test_empty_ring_trailer_needs_actual_uid_bytes_after_unique_reports(self):
        header = history["decoder"]["HEADER"]
        page = 16384
        tag = b"\x04J72VmRings\0"
        records = b""
        for uid, pid, seq, _, line in self.samples():
            payload = tag+line+b"\0"
            records += header.pack(uid,pid,pid,seq,83,seq,len(payload))+payload

        def guest(n=2, uid=2000, pid=42, seq=104, ns=104, text=b""):
            payload = tag+text+b"\0"
            end = header.pack(uid,pid,pid,seq,83,ns,len(payload))+payload
            return (records+end[:n]).rjust(page,b"\0")+bytes(page)+end[n:]

        def read(data):
            return history["ring_writer"](history["ring_records"](data))
        for n in range(1,5):
            self.assertEqual(read(guest(n)), 42)
        good = guest()
        for bad in (guest(uid=0), guest(uid=2001), guest(pid=43), guest(seq=108), guest(ns=102),
                    guest(ns=100000102), guest(text=b"failed"), good[:page]+good,
                    good.replace(b"8 MiB",b"4 MiB",1)):
            with self.assertRaises(ValueError):
                read(bad)

    def test_split_log_ring_requires_unique_adjacent_reports(self):
        decoder = history["decoder"]
        def record(i, pid=42, seq=None, sec=80):
            msg = b"\x04J72VmRings\0"+self.samples()[i][-1]+b"\0"
            return decoder["HEADER"].pack(2000, pid, pid, seq or 101+i, sec, 67+i, len(msg))+msg
        a, b, c = [record(i) for i in range(3)]
        split = len(a)-55
        first = a[:split].rjust(16384, b"\0")+bytes(16384)
        def read(extra):
            return history["ring_writer"](decoder["text_entries"](
                first+extra, b"J72VmRings", continuation=history["ring_continuation"]))
        tail = a[split:]
        page = (tail+b+c).ljust(16384,b"\0")
        self.assertEqual(read(page), 42)
        for invalid in (page+page, b"x"+page, tail+b, tail+record(1, seq=19)+c,
                        tail+b+record(2, pid=98), tail+record(1, sec=81)+c,
                        page.replace(b"consumed", b"consu\0ed"), page.replace(b"76 KiB", b"76\nKiB"),
                        page.replace(b"5120", b"5000", 1), page.replace(b"8 MiB", b"4 MiB", 1)):
            with self.assertRaises(ValueError):
                read(invalid)

    def test_half_scales_require_both_records_and_defaults(self):
        def field(i, key):
            return (b"/\0\x03\0\x02"+i+b"/\0\x04\0"+bytes([len(key)])+key+
                    b"/\0\x05\0\x030.5/\0\x06\0\x07android/\0\x07\0\x030.5\xcf\0\x083\0\x02")
        first = field(b"12", b"window_animation_scale")
        pair = first+field(b"13", b"transition_animation_scale")
        def check(data):
            return history["window_scales"](data, "707")
        full = pair.replace(b"0.5", b"1.0")
        for trial in ("709", "710", "711", "712"):
            self.assertEqual(history["window_scales"](full, trial),
                             dict(window_animation_scale=1., transition_animation_scale=1.))
            for invalid in (pair, full+first, full[:-1], full.replace(b"1.0", b"0.5", 1)):
                with self.assertRaises(ValueError):
                    history["window_scales"](invalid, trial)
        self.assertEqual(history["window_scales"](pair, "714"), check(pair))
        self.assertEqual(history["window_scales"](pair, "715"), check(pair))
        with self.assertRaises(ValueError):
            history["window_scales"](full, "714")
        self.assertEqual(check(pair+pair), dict(window_animation_scale=.5, transition_animation_scale=.5))
        for invalid in (first, pair[:-1], pair.replace(b"android", b"unknown"),
                        pair.replace(b"0.5", b"1.0", 1), pair+first.replace(b"0.5", b"0.0")):
            with self.assertRaises(ValueError):
                check(invalid)

    def test_incomplete_or_conflicting_reports(self):
        rows = self.samples()
        msg = rows[2][-1]
        for invalid in (rows[:2], rows + [(2000, 10, 104, 6, b"failed")],
                        rows + [(2000, 42, 107, 4, msg)], rows[:2] + [(2000, 43, 103, 4, msg)],
                        rows[:2] + [(2000, 42, 103, 4, msg.replace(b"8 MiB", b"256 KiB"))],
                        rows[:2] + [(0, 42, 103, 4, msg)], rows[:2] + [(2000, 42, 101, 4, msg)]):
            with self.assertRaises(ValueError):
                history["ring_writer"](invalid)

    def test_matching_frequency_interval(self):
        check = history["residency"]
        base = [2500000, 2, 500, 10, 5.]
        log = ("CPU policy kHz 2500000 verified residency seconds 65.0 samples "
               f"{base} [2500000, 2, 7000, 10, 70.0]\n")
        check(base, log, 2500000, 64.9)
        for change in (log.replace("65.0", "66.0"), log.replace("500,", "100,"),
                       log.replace("7000", "6800"), log + log, "missing\n"):
            with self.assertRaises(ValueError):
                check(base, change, 2500000, 64.9)
        with self.assertRaises(ValueError):
            check(base, log, 2500000, 65.1)

    def test_deadlines_and_black_frames(self):
        boot = dict(trial="642", policy_registered=4., boot_checked=19., home=25.,
                    events=[["Swipe", [], 23.]], duration=26.)
        data = dict(events=[["Drawer", [[.5, 192, 410]], 1.]])
        def check(start=boot, focus=25.5, ms=1000., black=0):
            rows = dict(drawer=dict(first_ms=ms, black_frames=black))
            return history["timing"](start, data, rows, focus)
        self.assertEqual(check()["drawer_s"], 27.5)
        retry = dict(events=[*data["events"], ["Retry apps", [[3.4, 192, 410]], 3.5]])
        rows = dict(drawer=dict(first_ms=1000., black_frames=0), retry_home=dict(black_frames=0))
        with self.assertRaisesRegex(ValueError, "Drawer"):
            history["timing"](boot, retry, rows, 25.5)
        for case in (dict(start=dict(boot, trial="640")), dict(start=dict(boot, policy_registered=12)),
                     dict(start=dict(boot, boot_checked=25)), dict(start=dict(boot, home=30)),
                     dict(focus=30), dict(focus=22), dict(ms=3500.), dict(ms=3499.99), dict(black=1)):
            with self.assertRaises(ValueError):
                check(**case)


if __name__ == "__main__":
    unittest.main()
