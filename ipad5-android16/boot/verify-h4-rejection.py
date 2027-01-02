"""Verify the fallback after one deliberately refused virtual panel request."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import struct

HERE = Path(__file__).resolve().parent
BASE = {
    "check": "b51c60992e2626566cec6df3cba1ca89b38de185dd4cadac08ca7037a27c28c6",
    "prepare": "3ecb6f598231de5faf5aec22e02b923e28a801bfccb22625ac596b7fdd543d19",
}
RETRY = {
    "check": "c9f3e57648c929b95b071f4e0ab73f53d6121323ac38492c176e060a4fee164a",
    "prepare": "b8d531eba042b199df8fff0de3416699a3391a4a06721d121ecc1d63bc37adf2",
}
PAIRS = {
    "89748a5203e49740a5b0dde162f3fbda89971883b37dbe8957628200ff80a99f": BASE,
    "97f79ee708bfd754c4abe934b5daffa9f6e56885395a221dc9317df371011010": RETRY,
}
REASONS = {
    "check": (5, b"J72t ADBE direct validation failed, using client composition"),
    "prepare": (6, b"J72t ADBE direct present failed after validation"),
}
MARKER = re.compile(rb"J72VM (reject check|arm prepare|reject prepare) pid=([1-9]\d*) fb=([1-9]\d*) end")


def verify_refusal(stage, kernel, messages, counts):
    records = MARKER.findall(kernel)
    expected = [b"reject check"] if stage == "check" else [b"arm prepare", b"reject prepare"]
    if ([r[0] for r in records] != expected or len({r[1:] for r in records}) != 1
            or kernel.count(b"J72VM reject ") != 1):
        raise ValueError("Missing or repeated refusal, or framebuffer mismatch")
    pid = int(records[0][1])
    messages = set(messages)
    signals = {(uid, p, seq, level, msg.rstrip(b"\r\n")) for uid, p, seq, level, msg in messages
               if msg.startswith(b"J72t ADBE direct ") and b"failed" in msg}
    if len(signals) != 1:
        raise ValueError("Expected one composer fallback")
    uid, caller, seq, level, reason = signals.pop()
    if uid != 1000 or pid != caller or (level, reason) != REASONS[stage]:
        raise ValueError("Composer fallback did not match the injected failure")
    if stage == "prepare":
        errors = sorted((order, msg.rstrip(b"\r\n")) for u, p, order, level, msg in messages
                        if u == 1000 and p == pid and level >= 6)
        if (len(errors) != 3 or not errors[0][0] < errors[1][0] < errors[2][0] == seq
                or errors[0][1] != b"Failed to commit pset ret=-12"
                or errors[1][1] != b"Composite failed for pipeline Virtual-1"):
            raise ValueError("Unconfirmed prepare failure or unexpected retry")
    wanted = {} if stage == "check" else {"atomic commit": 1, "composition": 1}
    if {key: value for key, value in counts.items() if value} != wanted:
        raise ValueError("Unexpected DRM errors")
    return pid, int(records[0][2]), seq


def client_frames(records, commits, stage):
    # The DRM backend disables the plane once on a failed real commit.
    # That submission has no successful Composer3 present. Account for it
    # separately between the first client frame and the revalidated frame.
    count = len(commits) - int(stage == "prepare")
    if not 22 <= count <= 1024 or set(records) != set(range(1, count+1)):
        raise ValueError("Incomplete HWC or VKMS history")
    previous = 0
    gap = None
    for index, row in enumerate(commits, 1):
        if (len(row) != 7 or row[:2] != (2*index, 0x31544b56)
                or list(row[2:]) != sorted(row[2:]) or row[2] <= previous):
            raise ValueError("Invalid display submission")
        if stage == "prepare" and index == 2:
            previous = row[-1]
            gap = (commits[2][2] - row[2])/1e6
            continue
        number = index - int(gap is not None)
        start, end, target, present, done, _ = records[number]
        if not previous < start <= end <= target <= present <= row[2] <= done:
            raise ValueError(f"Expected client target and matching display submission at frame {number}")
        previous = done
    return count, gap


def verify(work, stage, capture=False):
    work = work.resolve(strict=True)
    if (work.parent != Path("/dev/shm") or not re.fullmatch("j72t-staged-[A-Za-z0-9]{8}", work.name)
            or (work / "state.sock").exists() != capture):
        raise ValueError("Expected the matching live or stopped private H4 VM")
    disk = sha256((work / "disk1.qcow2").read_bytes()).hexdigest()
    if disk not in PAIRS or sha256((work / "guest.gz").read_bytes()).hexdigest() != PAIRS[disk][stage]:
        raise ValueError("Unexpected VM pair")
    nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
    check = runpy.run_path(str(HERE / "check-h4-systemui.py"))
    log = check["decoder"]
    trace = runpy.run_path(str(HERE / "audit-h4-composer.py"))
    preview = runpy.run_path(str(HERE / "read-vkms-preview.py"))
    report = (work / "run.log").read_text().splitlines()
    if not capture and (report.count("VM test exit 0") != 1
            or report.count("PASS rendered Home, confirmed focus and sampled drawer target before 30 seconds") != 1):
        raise ValueError("Missing successful navigation run")
    with nav["guest_memory"](work) as mem:
        nav["require_boot"](mem, log)
        anchor = next(log["literal_offsets"](mem, b"Run /j72t-preinit as init process", 0))
        kernel = mem[max(0, anchor-200000):anchor+1000000]
        counts = log["drm_counts"](mem)
        messages = list(log["text_entries"](mem, b"drmhwc"))
        # The early log ring can wrap before the last of 22 navigation actions.
        early = work / "early.log"
        inode = (work / "ram").stat().st_ino
        if capture:
            verify_refusal(stage, kernel, messages, counts)
            signals = [[u, p, s, level, msg.decode("ascii")] for u, p, s, level, msg in messages
                       if level >= 5 and (msg.startswith(b"J72t ADBE direct ") or level >= 6)]
            with early.open("x") as out:
                json.dump(dict(inode=inode, counts=counts, signals=signals), out)
            return dict(captured=True, stage=stage)
        if early.exists():
            saved = json.loads(early.read_text())
            if (saved["inode"] != inode or set(saved["counts"]) != set(counts)
                    or any(n > saved["counts"][key] for key, n in counts.items())):
                raise ValueError("Mismatched snapshot or additional DRM errors")
            counts = saved["counts"]
            messages.extend((u, p, s, level, msg.encode("ascii")) for u, p, s, level, msg in saved["signals"])
        pid, fb, seq = verify_refusal(stage, kernel, messages, counts)
        offset = preview["OFFSET"] + 0xd0000
        commits = sorted(row for row in struct.iter_unpack("<II5Q", mem[offset:offset+48*2048]) if row[0])
        frames, gap = client_frames(trace["entries"](mem), commits, stage)
        if not check["launcher_focused"](mem, *check["service_record"](mem, stable=True)[:2]):
            raise ValueError("Launcher did not regain focus")
    return dict(stage=stage, composer=pid, framebuffer=fb, fallback_sequence=seq,
                client_frames=frames, drm_errors=counts, cleanup_to_next_submit_ms=gap)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    os.umask(0o077)
    parser.add_argument("stage", choices=BASE)
    parser.add_argument("--capture", action="store_true", help="Retain early DRM evidence while Home is visible")
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.work, args.stage, args.capture), sort_keys=True))
