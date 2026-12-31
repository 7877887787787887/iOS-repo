"""Classify retained H4 gralloc diagnostics without treating format queries as allocations."""
import json
from pathlib import Path
import runpy
import sys

here = Path(__file__).resolve().parent
reader = runpy.run_path(str(here / "audit-h4-volume.py"))
entries = reader["entries"]
SERVICE = b"android.hardware.graphics.allocator-service.minigbm"
FORMATS = {b"0x3b": "RGBA_10101010", b"0x3c": "YCBCR_P210"}
PREFIX = b"Failed to convert descriptor. Unsupported format "
CLIENTS = (b"GraphicBufferAllocator", b"C2AllocatorGralloc", b"C2SoftHevcDec")


def classify(service, clients):
    counts = {name: 0 for name in FORMATS.values()}
    unknown = other = 0
    rows = set(service)
    if not rows or len({row[:2] for row in rows}) != 1:
        raise ValueError("Missing or inconsistent allocator service records")
    for _, _, _, level, msg in rows:
        if level < 5:
            continue
        if msg.startswith(PREFIX):
            name = FORMATS.get(msg[len(PREFIX):])
            if name:
                counts[name] += 1
            else:
                unknown += 1
        else:
            other += 1
    # AIDL isSupported and allocation share the descriptor converter.
    # Only report observable failures. A missing log does not establish
    # support for any pixel format or identify which method was called.
    errors = {}
    for tag in CLIENTS:
        errors[tag.decode()] = sum(level >= 6 for _, _, _, level, _ in set(clients[tag]))
    return dict(unsupported_descriptors=counts, unknown_or_incomplete_format=unknown,
                other_service_warnings_or_errors=other, retained_client_errors=errors)


def audit(ram):
    return classify(entries(ram, SERVICE), {tag: entries(ram, tag) for tag in CLIENTS})


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: audit-h4-gralloc.py PRIVATE_H4_GUEST_DIR")
    print(json.dumps(reader["inspect"](Path(sys.argv[1]), audit), indent=2))
