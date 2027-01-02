"""Offline checks for the ExtServices assembly and the VM process evidence."""
from pathlib import Path
import runpy
import struct
import unittest
from unittest.mock import patch

here = Path(__file__).resolve().parent
module = runpy.run_path(str(here / "build-h4-extservices.py"))
probe = runpy.run_path(str(here / "verify-extservices-vm.py"))
decoder = probe["ui"]["decoder"]
key = probe["NAME"]


def string(value):
    return struct.pack("<BI", 2, len(value)) + value


def event(seq, start, pid=1477, server=834, nsec=11, extra=b""):
    data = struct.pack("<IBBBiBi", 30014 if start else 30010, 3, 6 if start else 3, 0, 0, 0, pid)
    data += (struct.pack("<Bi", 0, 10090) if start else b"") + string(key)
    if start:
        data += string(b"on-hold") + string(b"")
    data += extra
    return decoder["HEADER"].pack(1000, server, 834, seq, 1798142400, nsec, len(data)) + data


class Cleanup(unittest.TestCase):
    def test_reassemble_initial_cleanup_only_with_the_next_matching_result(self):
        def entry(i, seq, pid=1399, ns=900, success=True):
            priority, msg = probe["STEPS"][i]
            if not success:
                msg = msg.replace(b"true", b"fail")
            data = bytes([priority])+b"extservices\0"+msg+b"\0"
            return decoder["HEADER"].pack(10085,pid,pid,seq,55,ns,len(data))+data
        first = entry(0, 12561)
        for tail in (1, 19, 32):
            def read(next_entry, repeat=False):
                head = first[:-tail].rjust(16384, b"x")
                right = (first[-tail:]+next_entry).ljust(16384, b"x")
                data = head + bytes([255])*16384 + right + (right if repeat else b"")
                return [r[3:] for r in probe["cleanup_entries"](data)]
            self.assertIn(probe["STEPS"][0], read(entry(1,12562)))
            for bad in (entry(1,12563), entry(1,12562,pid=1001), entry(1,12562,ns=200000000),
                        entry(1,12562,success=False)):
                self.assertNotIn(probe["STEPS"][0], read(bad))
            self.assertNotIn(probe["STEPS"][0], read(entry(1,12562), repeat=True))

    def test_split_ext_start_needs_both_slow_operation_neighbors(self):
        def row(seq, msg):
            return decoder["HEADER"].pack(1000,830,846,seq,111,seq*100,len(msg))+msg
        slow = b"\x05ActivityManager\0Slow operation: 80ms so far, now at startProcess: "
        msg = b"Start proc 1400:android.ext.services/u0a94 for on-hold"
        body = row(101,b"\x04ActivityManager\0"+msg+b"\0")
        for suffix in (2, 12):
            split = decoder["HEADER"].size-suffix
            head = row(100,slow+b"building log message\0")+body[:split]
            tail = body[split:]+row(102,slow+b"starting to update pids map\0")
            mem = bytearray(65536)
            mem[16384-len(head):16384] = head
            mem[32768:32768+len(tail)] = tail
            scan = probe["split_manager_start"]
            self.assertEqual(list(scan(mem,830)), [(1000,830,101,4,msg)])
            self.assertFalse(list(scan(mem,831)))
            for i in (16384-len(head),16384-split-3,16384-split+12,32768,32777,32768+len(tail)-4):
                damaged = bytearray(mem)
                damaged[i] ^= 1
                self.assertFalse(list(scan(damaged,830)))
            mem[49152:49152+len(tail)] = tail
            self.assertFalse(list(scan(mem,830)))


    def test_bound_name_split_requires_unique_system_event_and_started_pid(self):
        def records(cut=25, server=834, pid=1477, seq=30, ns=149362311, duplicate=False):
            buf = bytearray(65536)
            first = event(10, True)
            bound = event(12, False, pid=pid)
            after = event(seq, True, pid=1949, server=server, nsec=ns)
            split = decoder["HEADER"].size + cut
            buf[:len(first)] = first
            buf[16384-split:16384] = bound[:split]
            suffix = bound[split:]+after
            buf[32768:32768+len(suffix)] = suffix
            if duplicate:
                buf[49152:49152+len(suffix)] = suffix
            return list(decoder["process_events"](buf, 834, key))

        result = (12, 1477, None, None, None)
        for cut in (22, 25, 34, 40):
            self.assertEqual(records(cut).count(result), 1)
        for bad in (dict(server=835), dict(pid=1478), dict(seq=12), dict(seq=100),
                    dict(ns=240000000), dict(duplicate=True)):
            self.assertFalse(any(row[2] is None for row in records(**bad)))

    events = [event(10, True), event(12, False)]
    manager = [(1000, 834, 11, 4, b"Start proc 1477:android.ext.services/u0a90 for on-hold")]
    receiver = [(10090, 1477, i, *step) for i, step in enumerate(probe["STEPS"], 14)]

    def check(self, events=events, manager=manager, receiver=receiver):
        history = decoder["process_events"](b"".join(events), 834, key)
        return probe["check"](834, history, manager, receiver)

    def test_live_extservices_start_has_to_match_final_server_and_binary_events(self):
        verify = probe["verify"]
        calls = verify.__globals__
        memory = b"".join(self.events)
        manager = []
        with patch.dict(calls["ui"], service_record=lambda mem: (834,)), \
                patch.dict(decoder, text_entries=lambda mem, tag: manager), \
                patch.dict(calls, cleanup_entries=lambda mem: self.receiver):
            with self.assertRaisesRegex(ValueError, "missing ActivityManager"):
                verify(memory)
            self.assertEqual(verify(memory, live_server=834, live_manager=self.manager), (1477, 10, 12, 17))
            manager.extend(self.manager)
            self.assertEqual(verify(memory, live_server=834, live_manager=self.manager), (1477, 10, 12, 17))
            for bad in (None, 835):
                with self.assertRaises(ValueError):
                    verify(memory, live_server=bad, live_manager=self.manager)
            for row in ((1000, 835, 11, 4, self.manager[0][-1]),
                        (1000, 834, 13, 4, self.manager[0][-1]),
                        (1000, 834, 13, 4, b"android.ext.services has died")):
                with self.assertRaises(ValueError):
                    verify(memory, live_server=834, live_manager=[row])

    def test_split_cleanup_header_requires_unique_proven_adjacent_pages(self):
        def entry(seq, msg, pid=1477, level=3):
            payload = bytes([level])+b"extservices\0"+msg+b"\0"
            return decoder["HEADER"].pack(10090, pid, pid, seq, 12, seq, len(payload)) + payload

        def fixture(cut, *, pid=1477, next_seq=17, result=b"true"):
            first = entry(14, probe["STEPS"][0][1], level=4) + entry(15, b"interleaved", 1888)
            split = entry(16, probe["STEPS"][1][1].replace(b"true", result), pid)
            tail = split[cut:] + entry(next_seq, b"following")
            buf = bytearray(65536)
            buf[16384-cut-len(first):16384] = first+split[:cut]
            buf[32768:32768+len(tail)] = tail
            return buf

        def read(buf):
            return probe["cleanup_entries"](bytes(buf))

        for cut in (16, 29):
            data = fixture(cut)
            self.assertIn((10090, 1477, 16, *probe["STEPS"][1]), read(data))
            data[49152:] = data[32768:49152]
            with self.assertRaisesRegex(ValueError, "Ambiguous"):
                read(data)
            for bad in (fixture(cut, pid=1777), fixture(cut, next_seq=18)):
                self.assertNotIn((10090, 1477, 16, *probe["STEPS"][1]), read(bad))
            with self.assertRaisesRegex(ValueError, "Boot cleanup failed"):
                self.check(receiver=read(fixture(cut, result=b"false")))

    def test_split_schedule_requires_disable_and_correlated_system_entries(self):
        def entry(seq, step, uid=10090, pid=1477, tag=b"extservices"):
            level, msg = step
            payload = bytes([level])+tag+b"\0"+msg+b"\0"
            return decoder["HEADER"].pack(uid, pid, pid, seq, 12, seq, len(payload)) + payload

        steps = probe["STEPS"]
        def fixture(extra=(17, 18), disable=steps[3], pid=1477, dupe=False):
            buf = bytearray(65536)
            first = entry(14, steps[0])+entry(15, steps[1])
            split = entry(16, steps[2])
            buf[16384-16-len(first):16384] = first+split[:16]
            tail = split[16:]+entry(19, disable, pid=pid)
            buf[32768:32768+len(tail)] = tail
            sys = b"".join(entry(n, (3,b"other"), 1000, 834, b"PackageManager") for n in extra)
            buf[:len(sys)] = sys
            if dupe:
                buf[49152:49152+len(tail)] = tail
            return probe["cleanup_entries"](bytes(buf))

        scheduled = (10090, 1477, 16, *steps[2])
        self.assertIn(scheduled, fixture())
        self.assertEqual(self.check(receiver=fixture()), (1477, 10, 12, 19))
        for bad in (dict(extra=(17,)), dict(extra=(16, 18)), dict(disable=(3,b"other")),
                    dict(pid=1777)):
            self.assertNotIn(scheduled, fixture(**bad))
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            fixture(dupe=True)

    def test_coherent_history(self):
        self.assertEqual(self.check(events=self.events[::-1]*2), (1477, 10, 12, 17))
        extra = (1000, 834, 18, 4, b"Start proc 1800:.adservices/u0a90 for broadcast {android.ext.services/other}")
        self.assertEqual(self.check(manager=self.manager+[extra]), (1477, 10, 12, 17))

    def test_missing_ambiguous_or_invalid_process(self):
        for bad in ([], [event(12, False, 1551)], [event(12, False, server=835)],
                    [event(12, False, nsec=10**9)], [event(12, False, extra=b"x")],
                    [event(12, False), event(13, True)], [event(8, False)]):
            with self.assertRaises(ValueError):
                self.check(events=self.events[:1]+bad)
        with self.assertRaises(ValueError):
            self.check(manager=[])

    def test_restart_or_incomplete_cleanup(self):
        for msg in (b"Killing 1477:android.ext.services/u0a90 (adj 0): change android.ext.services",
                    b"Scheduling restart of crashed service android.ext.services/.notification.Assistant",
                    b"Start proc 1852:android.ext.services/u0a90 for service"):
            with self.assertRaises(ValueError):
                self.check(manager=self.manager+[(1000, 834, 18, 4, msg)])
        for i in range(4):
            with self.assertRaises(ValueError):
                self.check(receiver=self.receiver[:i]+self.receiver[i+1:])
        for bad in ((10090, 1550, 17), (10091, 1477, 17), (10090, 1477, 13)):
            with self.assertRaises(ValueError):
                self.check(receiver=self.receiver[:3]+[(*bad, *probe["STEPS"][-1])])

    def test_pinned_code_and_manifest(self):
        with self.assertRaises(ValueError):
            module["receiver_flag"](bytes(1024))
        with self.assertRaises(ValueError):
            module["alias_flag"](bytes(1024))
        original = module["OLD_ROOT"]
        prefix = b"test\x62\x42\x0a\x40"
        change = module["compressed_manifest"]
        self.assertEqual(change(prefix + original, b"e"*64), prefix + b"e"*64)
        for bad in (original, b"a"*63, b"z"*64):
            with self.assertRaises(ValueError):
                change(prefix + original, bad)


class HealthConnect(unittest.TestCase):
    name = probe["CONTROLLER"]
    destination = probe["RECEIVER"]
    events = [(40, 1880, 10083, b"broadcast", destination), (52, 1880, None, None, None)]
    manager = [(1000, 830, 41, 4, b"Start proc 1880:" + name + b"/u0a83 for broadcast " + destination),
               (1000, 830, 69, 3, b"freezing 1880 " + name)]

    def freeze(self, tag=30068, *, uid=1000, server=830, proc=1880, seq=70, extra=b""):
        data = struct.pack("<IBBBi", tag, 3, 2, 0, proc) + string(self.name) + extra
        return decoder["HEADER"].pack(uid, server, 830, seq, 1798142410, 10, len(data)) + data

    def check(self, events=events, manager=manager, **kw):
        cached = probe["cached_events"](self.freeze(**kw), 830)
        return probe["check_controller"](830, events, manager, cached)

    def test_same_process_cached_after_bind(self):
        self.assertEqual(self.check(), (1880, 40, 52, 70))
        for change in (dict(tag=30069), dict(server=842), dict(uid=10083), dict(proc=1881),
                       dict(seq=69), dict(extra=b"x"), dict(events=self.events[:1]),
                       dict(manager=self.manager[1:]), dict(manager=self.manager[:1])):
            with self.assertRaises(ValueError):
                self.check(**change)

    def test_rejects_original_kill_or_failed_freeze(self):
        for detail in (b"Unable to freeze binder for 1880: -11",
                       b"Killing 1880:" + self.name + b"/u0a83 (adj 0): change " + self.name,
                       b"Start proc 2055:" + self.name + b"/u0a83 for broadcast " + self.destination):
            with self.assertRaises(ValueError):
                self.check(manager=self.manager+[(1000, 830, 68, 6, detail)])
        changed = (40, 1880, 10083, b"broadcast", b"another receiver")
        with self.assertRaises(ValueError):
            self.check(events=[changed, self.events[1]])


if __name__ == "__main__":
    unittest.main()
