"""Observe three-button navigation on wake in a disposable Canvas H4 VM."""
import json
import os
from pathlib import Path
import runpy
import sys
import time

here = Path(__file__).resolve().parent
vk = runpy.run_path(str(here / "read-vkms-preview.py"))
cycle = runpy.run_path(str(here / "check-h4-cycle.py"))
inspect = runpy.run_path(str(here / "audit-h4-volume.py"))["inspect"]
names = ("back", "home", "recents")


def buttons(rgb):
    if len(rgb) != 384 * 512 * 3:
        raise ValueError("Incomplete portrait sample")
    # The AOSP tablet in classic navigation mode puts the three white
    # glyphs at the right of the dock. Count each independently.
    return [sum(min(rgb[k:k+3]) > 224 for y in range(452, 467)
                for k in range((384*y+x)*3, (384*y+x+15)*3, 3))
            for x in (260, 295, 329)]


def summarize(frames, blank, restore):
    if restore - blank < 2000 or not frames:
        raise ValueError("No screen-off interval or frames")
    ref = frames[0]
    if not ref["launcher"] or ref["time_us"] >= (blank + 500) * 1000:
        raise ValueError("Missing reference Home before wake")
    expected = ref["buttons"]
    if len(expected) != 3 or any(n < 25 or n > 100 for n in expected):
        raise ValueError("Unrecognized reference buttons")
    missed = 0
    for a, b in zip(frames, frames[1:]):
        if b["seq"] <= a["seq"] or b["time_us"] <= a["time_us"]:
            raise ValueError("Out-of-order frame")
        missed += b["seq"] - a["seq"] - 1
    after = [f for f in frames if f["time_us"] >= (restore + 1) * 1000]
    # The first frame matching all Home markers also needs the same
    # three glyph counts as the reference. Don't accept a bright menu.
    for index, frame in enumerate(after):
        if frame["launcher"] and frame["buttons"] == expected:
            break
    else:
        raise ValueError("No verified Home with all three buttons after restore")
    through = after[:index+1]
    return dict(reference=dict(zip(names, expected, strict=True)),
                first_verified_home_us=frame["time_us"] - restore*1000,
                observed_before_home=index, skipped_updates=missed,
                absent_samples={key: sum(f["buttons"][i] == 0 for f in through)
                                for i, key in enumerate(names)},
                samples=[dict(seq=f["seq"], since_restore_us=f["time_us"] - restore*1000,
                              buttons=f["buttons"], launcher=f["launcher"]) for f in through])


def observe(ram, log):
    deadline = time.monotonic() + 240
    while "VM display blank observed" not in log.read_text().splitlines():
        if time.monotonic() >= deadline:
            raise ValueError("No blanking checkpoint")
        time.sleep(.1)
    off = vk["OFFSET"]
    frames = []
    previous = 0
    until = time.monotonic() + 5
    while time.monotonic() < until:
        seq = vk["HEADER"].unpack_from(ram, off)[0]
        if seq and not seq % 2 and seq // 2 != previous:
            block = ram[off:off+vk["SIZE"]]
            data = vk["sample"](block)
            if data and data[0] * 2 == seq == vk["HEADER"].unpack_from(ram, off)[0]:
                previous, _, fmt, uptime, rgb = data
                frames.append(dict(seq=previous, time_us=int(uptime * 1e6), buttons=buttons(rgb),
                                   launcher=vk["launcher_sample"](fmt, rgb)))
        time.sleep(.012)
    pos = ram.find(b"\xff\xff?J72VM DWI blank ms=")
    if pos < 0:
        raise ValueError("Missing retained brightness timing")
    window = ram[max(0, pos-524288):pos+524288]
    blank, restore = cycle["state"](window)
    cycle["suspend_evidence"](window)
    cycle["clocks"](window, restore-blank)
    return summarize(frames, blank, restore)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: audit-h4-taskbar.py PRIVATE_GUEST_LOG")
    log = Path(sys.argv[1])
    if not log.is_file() or log.is_symlink() or log.stat().st_uid != os.getuid():
        sys.exit("Expected private H4 guest log")
    roots = [line.removeprefix("Private guest: ") for line in log.read_text().splitlines()
             if line.startswith("Private guest: ")]
    if len(roots) != 1:
        sys.exit("Expected a single guest")
    root = Path(roots[0])
    os.environ.update(J72T_VM_TABLET_STYLE="classic", J72T_VM_LAUNCHER_CANVAS="1")
    print(json.dumps(inspect(root, lambda ram: observe(ram, log)), indent=2))
