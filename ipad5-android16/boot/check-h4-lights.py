"""Match DisplayManager brightness requests to virtual DWI writes under enforcing SELinux."""
import re

RECORD = re.compile(rb"\xff\xff\?J72VM DWI slot=(\d) sec=(\d{1,3}) uid=(\d{1,6}) pid=(\d{1,7}) level=(\d{1,4}) end")
READBACK = re.compile(rb"([1-4]) (\d{2,3}\.\d{2}) ([01]\.\d{1,10}) ([01]\.\d{1,10}) (\d{1,7})")


def dwi(value):
    # BrightnessSynchronizer maps to [1,255]. The HAL scales grayscale to [0,1973].
    gray = int(1.5 + 254 * value)
    return (gray * 1973 + 127) // 255


def verify(entries, kernel):
    records = sorted({(seq, msg) for uid, _, seq, priority, msg in entries
                      if uid == 2000 and priority == 4})
    rows = sorted(tuple(map(int, match.groups())) for match in RECORD.finditer(kernel))
    if len(records) != 4 or len({seq for seq, _ in records}) != 4 or len(rows) != 4:
        raise ValueError(f"Expected four display and kernel samples, saw {len(records)} and {len(rows)}")
    if len({row[3] for row in rows}) != 1 or not 1 < rows[0][3] < 4194304:
        raise ValueError("Unexpected backlight writer change")
    levels = []
    for i, ((_, msg), (slot, sec, uid, _, level)) in enumerate(zip(records, rows)):
        match = READBACK.fullmatch(msg)
        if not match or int(match[1]) != i + 1 or slot != i or uid != 1000 or int(match[5]) != rows[i][3]:
            raise ValueError(f"Invalid backlight sample {i}")
        now, target, actual = map(float, match.groups()[1:4])
        if not i:
            saved = target
        deadline = (95, 107, 123, 139)[i]
        if (target != (saved, .2, .8, saved)[i] or not 0 < target <= 1
                or abs(actual - target) > .002 or not deadline <= now < deadline + 5
                or not (1, 102, 118, 134)[i] <= sec <= now or level != dwi(target)):
            raise ValueError(f"Inconsistent backlight sample {i}, got {actual} and {level} at {sec}s")
        levels.append(level)
    if len(set(levels)) != 3:
        raise ValueError("Expected three distinct levels")
    return levels
