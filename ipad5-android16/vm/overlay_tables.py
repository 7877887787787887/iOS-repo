"""Read the single-resource Android 16 idmaps produced for the J72t VM."""
from pathlib import Path
import struct

SPEC = Path(__file__).resolve().parents[1] / "boot" / "vm-overlays.list"
SIGNATURE = b"IDMP\x0b\x00\x00\x00"
OVERLAY_ID = 0x7F010000
# Four bounded strings, up to 128 constraints, one mapping and its reverse.
OVERLAP = 18 * 1024
PROFILES = {"previews-off": 3, "startup-previews-off": 4, "home-trial": 5}


def targets(profile):
    if profile not in PROFILES:
        raise ValueError("Unknown guest profile")
    scopes = {"all", profile}
    if profile != "previews-off":
        scopes.add("archive")
    expected = {}
    for row in SPEC.read_text(encoding="ascii").splitlines():
        if not row.strip() or row.lstrip().startswith("#"):
            continue
        scope, name, _, path, resource, _, _, _ = row.split()
        if scope not in ("all", "archive", "home-trial"):
            raise ValueError("Unknown overlay scope")
        if scope in scopes:
            expected[name] = (Path(path).name.encode("ascii"), int(resource, 16))
    if len(expected) != PROFILES[profile]:
        raise ValueError("Unexpected overlay list")
    return expected


def parse(data, offset, expected):
    pos = offset + 24
    fields = []
    for _ in range(4):
        length, = struct.unpack_from("<I", data, pos)
        pos += 4
        if length > 4096:
            return None
        fields.append(data[pos:pos + length])
        pos += (length + 3) & ~3
    target, overlay = fields[:2]
    count, = struct.unpack_from("<I", data, pos)
    if count > 128:
        return None
    pos += 4 + 8 * count
    size, inline, values, configs, reverse, _ = struct.unpack_from("<6I", data, pos)
    if (size, inline, values, configs) != (1, 0, 0, 0) or reverse not in (0, 1):
        return None
    resource, mapped = struct.unpack_from("<II", data, pos + 24)
    if mapped != OVERLAY_ID:
        return None
    if reverse and struct.unpack_from("<II", data, pos + 32) != (mapped, resource):
        return None
    for name, (apk, wanted) in expected.items():
        if (resource == wanted and target.endswith(b"/" + apk)
                and overlay.endswith(b"/J72tVm" + name.encode("ascii") + b".apk")):
            return name
    return None


def scan(data, expected):
    found = set()
    offset = 0
    while True:
        offset = data.find(SIGNATURE, offset)
        if offset < 0:
            return found
        try:
            name = parse(data, offset, expected)
            if name:
                found.add(name)
        except struct.error:
            pass  # Partial record, possibly continued in the next block.
        offset += len(SIGNATURE)
