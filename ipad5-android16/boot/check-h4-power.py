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


def paired_records(primary, copy):
    """Require one intact log stream. Never combine incomplete streams to pass."""
    streams = [sorted(set(rows), key=lambda row: row[2]) for rows in (primary, copy)]
    counts = [len(rows) for rows in streams]
    if sorted(counts) not in ([3, 4], [4, 4]):
        raise ValueError(f"Incomplete or extra VM sample records {counts}")
    complete = streams[counts.index(4)]
    index = {row[4]: i for i, row in enumerate(complete)}
    order = []
    for channel, rows in enumerate(streams):
        for uid, pid, seq, priority, msg in rows:
            if (uid != 2000 or not 1 < pid < 4194304 or priority != 4
                    or not 0 < seq < 1 << 48 or msg not in index):
                raise ValueError("Conflicting VM sample")
            order.append((seq, index[msg], channel))
    order.sort()
    if (len({seq for seq, _, _ in order}) != len(order)
            or any(a[1:] >= b[1:] for a, b in zip(order, order[1:]))):
        raise ValueError("Duplicated or out-of-order VM sample")
    return complete, counts


def paired(primary, copy):
    complete, counts = paired_records(primary, copy)
    verify(complete)
    return dict(primary=counts[0], copy=counts[1],
                uptime_s=[float(row[4].split()[0]) for row in complete])
