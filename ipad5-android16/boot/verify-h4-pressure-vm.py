"""Check PSI monitor startup and Permission Controller in the stopped trial VM."""
import argparse
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
ui = runpy.run_path(str(HERE / "check-h4-systemui.py"))
nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
CONTROLLER = b"com.android.permissioncontroller"
MONITORS = (
    b"Using psi monitors for memory pressure detection",
    b"Initialized monitors after boot completed.",
)


def join_pressure(live, stopped):
    """Keep coherent same-boot log rows when the original page rotates."""
    if not live:
        return stopped
    # Do not infer a missing monitor pair just from a matching PID.
    if live - stopped and not any(row[4] in MONITORS for row in live & stopped):
        raise ValueError("Missing shared LMKD monitor record")
    rows = live | stopped
    if len({row[2] for row in rows}) != len(rows):
        raise ValueError("Conflicting LMKD sequence")
    return rows


def pressure_report(rows, info):
    """Summarize only the same verified LMKD writer and post-monitor records."""
    _, _, pid, enabled, count = info
    seen = {}
    for uid, writer, seq, level, msg in rows:
        if not msg.startswith(b"Kill "):
            continue
        if ((uid, writer, level) != (1069, pid, 4) or seq <= enabled
                or seen.setdefault(seq, msg) != msg):
            raise ValueError("Conflicting LMKD records")
    if len(seen) != count:
        raise ValueError("LMKD count mismatch")
    details = []
    for seq, msg in sorted(seen.items()):
        # Older builds omit the reason and use lowercase kb for swap.
        match = re.fullmatch(
            rb"Kill '([a-zA-Z0-9._:]+)' \((\d+)\), uid (\d+), oom_score_adj (-?\d+) "
            rb"to free (\d+)kB rss, (\d+)k[bB] swap(?:; reason: ([ -~]+))?", msg)
        if match is None:
            details.append(dict(seq=seq, incomplete=True))
            continue
        details.append(dict(seq=seq, process=match[1].decode("ascii"), adj=int(match[4]),
                            rss_kb=int(match[5]), swap_kb=int(match[6]),
                            reason=match[7].decode("ascii") if match[7] else None))
    return details


def check(server, events, manager, pressure):
    history = sorted(set(events))
    if (len(history) != 2 or history[0][0] >= history[1][0]
            or history[0][1] != history[1][1] or history[1][2:] != (None, None, None)
            or history[0][3] != b"service" or not history[0][4].startswith(b"{" + CONTROLLER + b"/")):
        raise ValueError("Missing or repeated Permission Controller start or bind")
    start, pid, app_uid = history[0][:3]
    bound = history[1][0]
    starts = set()
    first = None
    freezes = set()
    for uid, writer, seq, _, msg in manager:
        if (uid, writer) != (1000, server):
            continue
        first = seq if first is None else min(first, seq)
        if CONTROLLER not in msg:
            continue
        if any(x in msg for x in (b"has died", b"crashed service", b"ANR in", b"Killing ")):
            raise ValueError(f"Permission Controller fault at sequence {seq}")
        if msg.startswith(b"Start proc ") and b":" + CONTROLLER + b"/" in msg:
            starts.add((seq, msg))
        if msg == f"freezing {pid} ".encode() + CONTROLLER:
            freezes.add(seq)
    expected = (f"Start proc {pid}:".encode() + CONTROLLER + f"/u0a{app_uid-10000} for service ".encode()
                + history[0][4])
    rolled = (not starts and first is not None and first > bound and freezes)
    if not rolled and (len(starts) != 1 or not any(
            start < seq < bound and msg == expected for seq, msg in starts)):
        raise ValueError("Unconfirmed Permission Controller start")
    rows = sorted(set(pressure), key=lambda row: row[2])
    seen = [r for r in rows if r[4] in MONITORS]
    if (tuple(r[4] for r in seen) != MONITORS or seen[0][:2] != seen[1][:2]
            or seen[0][0] != 1069 or seen[0][1] <= 0 or not bound < seen[0][2] < seen[1][2]):
        raise ValueError("Missing or inconsistent post-boot LMKD confirmation")
    kills = []
    for uid, writer, seq, level, msg in rows:
        if (uid, writer) != seen[0][:2]:
            raise ValueError("Multiple LMKD writers or corrupt header")
        if not msg.startswith(b"Kill "):
            continue
        match = re.match(rb"Kill '([^']+)' \((\d+)\), uid (\d+), oom_score_adj (-?\d+) ", msg)
        if (not match or seq <= seen[1][2] or match[1] == CONTROLLER or int(match[2]) == pid
                or int(match[3]) == app_uid or int(match[4]) <= 200):
            raise ValueError(f"Unexpected or foreground kill at sequence {seq}")
        kills.append(seq)
    return pid, bound, seen[0][1], seen[1][2], len(kills)


def verify(mem):
    decoder = ui["decoder"]
    nav["require_boot"](mem, decoder)
    server = ui["service_record"](mem)[0]
    return check(server, *decoder["controller_records"](mem, server, CONTROLLER),
                 decoder["text_entries"](mem, b"lowmemorykiller"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ram", type=Path)
    path = parser.parse_args().ram.absolute()
    if (path.name != "ram" or path.parent.parent != Path("/dev/shm") or path.resolve() != path
            or not re.fullmatch(r"j72t-staged-[a-zA-Z0-9]{8}", path.parent.name)
            or path.parent.stat().st_mode & 0o077):
        raise ValueError("Expected private staged VM RAM")
    with nav["guest_memory"](path.parent) as mem:
        pid, bound, lmkd, enabled, kills = verify(mem)
    print(f"PASS Permission Controller pid={pid} bound={bound}, LMKD pid={lmkd} monitors={enabled}")
    print(f"Retained later background kills={kills}. No protected kill seen in the retained log.")
