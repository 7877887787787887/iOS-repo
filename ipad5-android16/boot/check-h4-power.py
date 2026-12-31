"""Require actual retained BatteryService samples from the four VM power states."""
import re

# AC, USB, wireless, dock, max uA, max uV, uAh, status, health, present, %, mV, tenths C
EXPECTED = (
    (34, b"false false false false 0 0 4600000 3 2 true 62 3832 271"),
    (60, b"false true false false 500000 5000000 4601000 2 2 true 62 3832 271"),
    (90, b"true false false false 2100000 5000000 4610000 2 2 true 63 3832 271"),
    (120, b"false false false false 0 0 4609000 3 2 true 63 3832 271"),
)


def verify(entries):
    records = sorted({(seq, msg) for uid, _, seq, priority, msg in entries
                      if uid == 2000 and priority == 4})
    if len(records) != len(EXPECTED) or len({seq for seq, _ in records}) != len(records):
        raise ValueError(f"Missing or extra VM power samples ({len(records)})")
    for (_, msg), (deadline, expected) in zip(records, EXPECTED):
        fields = msg.split()
        if (not fields or not re.fullmatch(rb"[0-9]{1,3}\.[0-9]{2}", fields[0])
                or not deadline <= float(fields[0]) < deadline + 5
                or fields[1:] != expected.split()):
            raise ValueError(f"Bad VM power sample at {deadline}s")
