"""Extract the pinned H4 classic touch decoder into a private VM module build."""
from pathlib import Path
import hashlib
import re
import sys


def extract(data):
    if hashlib.sha256(data).hexdigest() != "c77611b3a10b27b8890482e99778bb88e83735bec2f880f7ad5d6d6e81c3cf34":
        raise ValueError("Wrong H4 Apple Z2 source")
    source = data.decode()
    rows = re.findall(r"^#define APPLE_Z2_(?:TOUCH_STARTED|TOUCH_MOVED|CLASSIC_\w+)\s+\S+", source, re.M)
    if len(rows) != 8:
        raise ValueError("Unexpected classic frame constants")
    for start in ("static bool apple_z2_gen2_packet_valid(", "static bool apple_z2_scale_iphone7_coord(",
                  "static void apple_z2_parse_classic_touches("):
        i = source.index(start)
        rows.append(source[i:source.index("\n}", i) + 2])
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    source, dest = map(Path, sys.argv[1:])
    text = extract(source.read_bytes())
    with dest.open("x") as output:
        output.write(text)
