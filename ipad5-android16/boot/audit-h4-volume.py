"""Check the retained J72t VM volume ranges and their order relative to silent playback."""
import json
import mmap
import os
from pathlib import Path
import re
import runpy
import stat
import sys

here = Path(__file__).resolve().parent
entries = runpy.run_path(str(here / "read-vm-logd.py"))["text_entries"]
service = runpy.run_path(str(here / "check-h4-systemui.py"))["service_record"]
# This H4 configuration has no separate Bluetooth SCO row (stream 6).
RANGES = {0: (1, 15), 1: (0, 7), 2: (0, 7), 3: (0, 15), 4: (1, 7), 5: (0, 7),
          7: (0, 7), 8: (0, 15), 9: (0, 15), 10: (1, 15), 11: (0, 15)}
RANGE = re.compile(rb"updateIndexFactors\(\) stream:(\d+) index min/max:(\d+)/(\d+) indexStepFactor:(\d+(?:\.\d+)?)")


def check(server, playback, audio, policy, effects, *, groups=None):
    seen = {}
    for uid, pid, seq, level, msg in set(audio):
        if uid != 1000 or pid != server:
            continue
        if b"Failed initStreamVolume" in msg:
            raise ValueError("Failed native volume initialization")
        if not msg.startswith(b"updateIndexFactors() stream:"):
            continue
        match = RANGE.fullmatch(msg)
        if not match or level != 4:
            raise ValueError("Incomplete volume range")
        stream, low, high = map(int, match.groups()[:3])
        if (RANGES.get(stream) != (low, high) or float(match[4]) <= 0 or stream in seen
                or not 0 < seq < playback):
            raise ValueError("Unexpected stream range or order")
        if groups is not None and float(match[4]) != (3.5 if stream == 0 else 1.0):
            raise ValueError("Unexpected volume step factor")
        seen[stream] = seq
    if set(seen) != set(RANGES) or len(set(seen.values())) != len(RANGES):
        raise ValueError("Missing or conflicting stream setup")
    start, finish = min(seen.values()), max(seen.values())
    result = dict(streams=len(seen), first_range=start, last_range=finish, playback=playback)
    for label, rows, prefix in (("invalid_curve", policy, b"invalid volume index range"),
                                ("move_effects", effects, b"moveEffects()")):
        events = {seq for _, _, seq, level, msg in rows if level >= 5 and msg.startswith(prefix)}
        result[label + "_before_ranges"] = sum(t < start for t in events)
        result[label + "_during_or_after"] = sum(t >= start for t in events)
    if groups is not None:
        configs = set()
        for uid, pid, seq, level, msg in groups:
            if not msg.startswith(b"getEngineConfig:"):
                continue
            if (uid != 1041 or not 1 < pid < 4194304 or pid == server or level != 3 or
                    not 0 < seq < start or msg != b"getEngineConfig: number of strategies parsed: 0, "
                    b"default strategy: -1, number of volume groups parsed: 15"):
                raise ValueError("Unexpected VM audio HAL configuration")
            configs.add((pid, seq))
        before, after = result["invalid_curve_before_ranges"], result["invalid_curve_during_or_after"]
        if len(configs) != 1 or before or after:
            raise ValueError(f"VM volume audit failed: distinct HAL configs={len(configs)}, "
                             f"invalid curves before ranges={before}, during or after={after}")
        result["engine_groups"] = 15
        result["engine_seq"] = configs.pop()[1]
    return result


def snapshot(ram):
    # Keep only the three kinds of early messages used by the final audit.
    return {tag: {entry for entry in entries(ram, tag) if entry[4].startswith(prefix)}
            for tag, prefix in ((b"AHAL_Config", b"getEngineConfig:"),
                                (b"APM_AudioPolicyManager", b"invalid volume index range"),
                                (b"AudioFlinger", b"moveEffects()"))}


def audit(ram, *, groups=False, early=None):
    server, start = service(ram)[:2]
    probes = set(entries(ram, b"J72PCM"))
    if len(probes) != 1:
        raise ValueError("Expected one retained PCM result")
    uid, pid, seq, level, msg = probes.pop()
    if (uid != 2000 or pid == server or seq <= start or level != 4 or
            msg != b"speaker frames=24000 rate=48000 channels=2"):
        raise ValueError("Unexpected PCM result")
    def retained(tag):
        records = set(entries(ram, tag))
        if early is not None:
            records.update(early[tag])
        return records

    return check(server, seq, entries(ram, b"AS.AudioService"),
                 retained(b"APM_AudioPolicyManager"), retained(b"AudioFlinger"),
                 groups=retained(b"AHAL_Config") if groups else None)


def inspect(root, callback=audit):
    if (root.parent != Path("/dev/shm") or not re.fullmatch("j72t-staged-[a-zA-Z0-9]{8}", root.name)
            or root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077
            or not (root / "h4-selftest").is_file()):
        raise ValueError("Expected a disposable private H4 test VM")
    with os.fdopen(os.open(root / "ram", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size != 2 << 30 or info.st_uid != os.getuid():
            raise ValueError("Expected the private H4 guest RAM file")
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as ram:
            return callback(ram)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--groups":
        result = inspect(Path(sys.argv[2]), lambda ram: audit(ram, groups=True))
        print("VM explicit volume policy verified", json.dumps(result, sort_keys=True))
    elif len(sys.argv) != 2:
        sys.exit("Usage: audit-h4-volume.py [--groups] PRIVATE_H4_GUEST_DIR")
    else:
        print(json.dumps(inspect(Path(sys.argv[1])), indent=2))
