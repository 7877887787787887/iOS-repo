"""Check the ordinary-app log records from the J72t VM image import experiment."""
import argparse
import mmap
import os
from pathlib import Path
import re
import runpy


TAGS = ("J72AppBuffer", "J72PvrPitch", "J72AppPvrBridge", "J72AppPvrImport", "J72PvrBind")


def split_bind_records(ram, header):
    """Handle a torn Bind entry only when an adjacent Pitch record anchors its tail.

    logd serializes records consecutively in guest virtual memory. Adjacent
    16 KiB pages can be far apart in the stopped VM's physical RAM file.
    No payload bytes come from the expected test results.
    """
    page = 16384
    bind, pitch = b"\x04J72PvrBind\0", b"\x04J72PvrPitch\0"
    # Mesa may log this immediately before the rollback result. When
    # the header itself straddles two pages, require both neighbours.
    mesa = b"\x04MESA\0Using fallback gralloc implementation\0"
    heads, tails = {}, {}
    # The last physical page can contain the first part of a virtual record.
    for edge in range(0, len(ram) + 1, page):
        # The boundary can fall inside the tag or its payload.
        if edge:
            pos = ram.rfind(bind[:5], edge - 159, edge)
            if pos >= 0 and ram[pos:min(edge, pos + len(bind))] == bind[:edge-pos]:
                start = pos - header.size
                fields = header.unpack_from(ram, start)
                uid, pid, tid, seq, sec, ns, length = fields
                if (10000 <= uid < 100000 and 0 < pid < 4194304 and 0 < tid < 4194304
                        and 0 < seq < 1 << 48 and ns < 10**9
                        and max(len(bind), edge - pos) < length <= 160):
                    key = uid, pid, tid, seq
                    heads.setdefault(key, []).append((start, ram[start:edge], fields))
            pos = ram.rfind(mesa, edge - len(mesa) - header.size + 1, edge)
            if pos >= 0 and pos + len(mesa) < edge:
                start = pos + len(mesa)
                fields = header.unpack_from(ram, pos - header.size)
                uid, pid, tid, seq, sec, ns, length = fields
                if (10000 <= uid < 100000 and 0 < pid < 4194304 and 0 < tid < 4194304
                        and 0 < seq < (1 << 48) - 1 and ns < 10**9 and length == len(mesa)):
                    key = uid, pid, tid, seq + 1
                    heads.setdefault(key, []).append((start, ram[start:edge], fields))
        # The next complete log entry must start exactly after the remaining
        # bytes. Index it independently by writer and consecutive sequence.
        limit = min(edge + 160 + header.size + len(pitch), len(ram))
        pos = ram.find(pitch, edge + header.size + 1, limit)
        if pos < 0:
            continue
        start = pos - header.size
        fields = header.unpack_from(ram, start)
        uid, pid, tid, seq, sec, ns, length = fields
        if (ns < 10**9 and len(pitch) < length <= 160 and pos + length <= len(ram)
                and ram[pos + length - 1] == 0):
            key = uid, pid, tid, seq - 1
            tails.setdefault(key, []).append((edge, ram[edge:pos + length], fields))
    for key in heads.keys() & tails.keys():
        if len(heads[key]) != 1 or len(tails[key]) != 1:
            raise ValueError("Ambiguous split PowerVR evidence")
        start, first, prior = heads[key][0]
        edge, second, following = tails[key][0]
        tail_size = len(second) - header.size - following[6]
        body = first + second[:tail_size]
        if len(body) <= header.size:
            continue
        if len(first) < header.size:
            # This is the preceding log's header. Validate the exact
            # middle header bytes without inferring any fields.
            prev = start - header.size - len(mesa)
            middle = header.unpack_from(body)
            delta = (middle[4] - prior[4]) * 10**9 + middle[5] - prior[5]
            if (middle[:4] != key or not 0 <= delta <= 250_000_000
                    or middle[5] >= 10**9 or not len(bind) < middle[6] <= 160
                    or header.unpack_from(ram, prev) != prior
                    or ram[prev+header.size:start] != mesa):
                continue
            prior = middle
        elapsed = (following[4] - prior[4]) * 10**9 + following[5] - prior[5]
        if not 0 <= elapsed <= 250_000_000 or start // page == edge // page:
            continue
        payload = body[header.size:]
        if (len(payload) != prior[6] or not payload.startswith(bind)
                or not payload.endswith(b"\0") or b"\0" in payload[len(bind):-1]
                or ram[start:start+len(first)] != first or ram[edge:edge+len(second)] != second):
            continue
        yield key[0], key[1], key[3], payload[0], "J72PvrBind", payload[len(bind):-1].decode("ascii")


def records(ram):
    decoder = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))

    def followed_by_mesa(mem, start, fields):
        # Bind and Pitch may both precede the next import. Reject an
        # unrelated tail even if physical RAM has a NUL at the right byte.
        after = b"\x05MESA\0Gralloc doesn't support lock_ycbcr (video buffers won't be supported)\0"
        if ((start - decoder["HEADER"].size) // 16384 != start // 16384
                or fields[1] != fields[2] or not fields[4]):
            return b""
        prefix = b"\x04" + tag.encode() + b"\0"
        return decoder["tagged_continuation"](mem, start, fields, prefix, (after,)) or b""

    for tag in TAGS:
        if tag in ("J72AppBuffer", "J72AppPvrImport"):
            for fields, body in decoder["app_entries"](ram, tag.encode()):
                msg = body.split(b"\0", 1)[1][:-1].decode("ascii")
                yield fields[0], fields[1], fields[3], body[0], tag, msg
            continue
        continuation = followed_by_mesa if tag in ("J72PvrBind", "J72PvrPitch") else None
        for uid, pid, seq, level, msg in decoder["text_entries"](ram, tag.encode(), continuation=continuation):
            yield uid, pid, seq, level, tag, msg.decode("ascii")
    yield from split_bind_records(ram, decoder["HEADER"])
    for entry, body in decoder["split_bridge_headers"](ram):
        msg = body.split(b"\0", 1)[1][:-1].decode("ascii")
        yield entry[0], entry[1], entry[3], body[0], "J72AppPvrBridge", msg


def check(rows, control=False, *, bind=False, bind_control=False):
    if sum((control, bind, bind_control)) > 1:
        raise ValueError("Choose one experiment")
    rows = sorted(set(rows), key=lambda row: row[2])
    if not rows or len({row[2] for row in rows}) != len(rows):
        raise ValueError("Missing or ambiguous app and pitch records")
    uid, pid = rows[0][:2]
    if not 10000 <= uid < 100000 or pid <= 0 or any(r[:2] != (uid, pid) for r in rows):
        raise ValueError("Expected a single ordinary app process")
    # Failed allocation skips the bind pair. Report the driver's actual
    # failure before the resulting count mismatch hides it.
    if bind:
        for _, _, seq, level, tag, message in rows:
            if level == 4 and tag == "J72PvrPitch" and re.fullmatch(
                    r"format=\d+ width=\d+ height=\d+ ahb=\d+ image=\d+ "
                    r"result=-?\d+ stage=[1-9]\d*", message):
                raise ValueError(f"Image probe failed at logd sequence {seq}, {message}")
    expected = [(4, "J72AppBuffer", f"PASS real RGBA and RGBX hardware buffers uid={uid}")]
    for width, height in [(1536, 48), (1233, 48), (1536, 2048)]:
        for fmt in (1, 5):
            mismatch = control and width == 1233
            ahb = 5120 if width == 1233 else 6144
            image, result, stage = (4932, -1000072003, 13) if mismatch else (ahb, 0, 0)
            if bind or bind_control:
                prefix = f"format={fmt} width={width} height={height}"
                expected.append((4, "J72PvrBind", prefix +
                                 " rollback=0 maps=2 unmaps=2 frees=2 stage=0"))
                # The unpatched control destroys an already rolled-back mapping.
                unmaps, frees, stage = (2, 3, 24) if bind_control else (1, 2, 0)
                expected.append((4, "J72PvrBind", prefix +
                                 f" rollback=1 maps=2 unmaps={unmaps} frees={frees} stage={stage}"))
            expected.append((4, "J72PvrPitch",
                             f"format={fmt} width={width} height={height} ahb={ahb} "
                             f"image={image} result={result} stage={stage}"))
    if control or bind_control:
        code = 124 if bind_control else 113
        expected.append((5, "J72AppPvrBridge", f"UNAVAILABLE app ICD mapper lookup stage={code} uid={uid}"))
    else:
        expected.extend([
            (4, "J72AppPvrBridge", f"PASS app ICD mapper lookup valid and wrong-pitch rejected uid={uid}"),
            (4, "J72AppPvrImport", f"PASS app ICD real AHB import with simulated winsys uid={uid}")])
    if len(rows) != len(expected):
        raise ValueError(f"Expected {len(expected)} records, found {len(rows)}")
    for row, target in zip(rows, expected, strict=True):
        if row[3:] != target:
            raise ValueError(f"Unexpected result at logd sequence {row[2]}, expected {target}")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--control", action="store_true", help="Require the two original 1233px failures")
    modes.add_argument("--bind", action="store_true", help="Require six bind and rollback pairs")
    modes.add_argument("--bind-control", action="store_true", help="Require the six original rollback errors")
    parser.add_argument("ram", type=Path)
    args = parser.parse_args()
    path = args.ram.resolve(strict=True)
    info = path.stat()
    if (path.name != "ram" or not path.is_relative_to(Path("/dev/shm")) or not path.is_file()
            or info.st_uid != os.getuid() or info.st_size != 2 << 30):
        raise SystemExit("Expected a private 2 GiB VM RAM file in /dev/shm")
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mem:
        for row in check(records(mem), args.control, bind=args.bind, bind_control=args.bind_control):
            print(*row)
    if args.bind or args.bind_control:
        print("PASS reproduced six rollback errors" if args.bind_control else
              "PASS six bind, export and rollback pairs with clean teardown")
    else:
        print("PASS reproduced both original pitch errors" if args.control else "PASS six VM imports and negative checks")
    print("LIMIT simulated PowerVR memory registration, no physical GPU rendering")
