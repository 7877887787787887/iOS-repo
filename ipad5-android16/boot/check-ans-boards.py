"""Compare compiled Orchard boards in RAM or inspect live J72t storage properties."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import subprocess
import sys
import struct


HOST = "/soc/pcie@610000000"
DART = "/soc/iommu@601008000"
NODES = ((HOST, "apple,ans-kexec-handoff"), (DART, "apple,ans-dart-handoff"))
STORAGE = "39395e10b40e45bc89f4d2c1561fcf515df4d8a2013c05cd94919ed4e4237057"


def storage_digest(fields, read):
    digest = hashlib.sha256()
    flags = []
    for node, flag in NODES:
        names = set(fields(node))
        flags.append(flag in names)
        if flag in names:
            check(read(node, flag) == b"", "Malformed handoff property")
        for name in sorted(names - {"name", flag}):
            value = " ".join(format(b, "x") for b in read(node, name))
            digest.update(f"{node}/{name}={value}\n".encode())
    check(digest.hexdigest() == STORAGE, "Unexpected PCIe or storage DART properties")
    return flags


def live(root):
    def read(node, name):
        return (root / node.lstrip("/") / name).read_bytes()

    check(read("/", "compatible").split(b"\0")[:2] == [b"apple,j72t", b"apple,s8003"], "Wrong board")
    flags = storage_digest(lambda node: (p.name for p in (root / node[1:]).iterdir() if p.is_file()), read)
    hmb = "/reserved-memory/nvme-hmb@0"
    check(read(hmb, "phandle") == read(HOST, "apple,nvme-hmb") and read(hmb, "no-map") == b""
          and not (root / hmb[1:] / "reusable").exists(), "Invalid HMB binding")
    start, size = struct.unpack(">QQ", read(hmb, "reg"))
    check(start and size == 18 << 20, "Invalid HMB size or address")
    banks = [pair for bank in root.glob("memory@*")
             for pair in struct.iter_unpack(">QQ", read(bank.name, "reg"))]
    check(banks and all(n and (a + n <= start or a >= start + size) for a, n in banks),
          "Missing RAM or HMB overlap")
    print("PASS J72t PCIe and DART match the compiled boards, 18 MiB HMB outside reported RAM")
    print(f"Host opt-in={flags[0]} DART opt-in={flags[1]}")
    check(all(flags), "Missing storage opt-ins")
    print("Device-tree checks only. Kernel support and safe device release remain unverified.")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def render(path):
    return subprocess.check_output(["dtc", "-s", "-q", "-I", "dtb", "-O", "dts", path], text=True)


def compare(folder):
    wifi, cell = (folder / f"s8003-j7{i}t.dtb" for i in (1, 2))
    check(hashlib.sha256(cell.read_bytes()).hexdigest() ==
          "e7a0a0c4d77849ea73e15e35b755aec563d57eaa8ba56d6138c898f351189358",
          "J72t differs from installed Orchard DTB")
    original = render(cell)
    normalized = render(wifi)
    for before, after in ((r"apple,j71t\0apple,s8003", r"apple,j72t\0apple,s8003"),
                          ("(Wi-Fi)", "(Cellular)"),
                          ("j71t-fwstart.z2fw", "j72t-fwstart.z2fw"),
                          ("apple,feara", "apple,fearb")):
        check(normalized.count(before) == 1, f"Unexpected board property {before}")
        normalized = normalized.replace(before, after)
    check(normalized == original, "Unexpected board difference")

    def inspect(blob):
        def fields(node):
            return subprocess.check_output(["fdtget", "-p", blob, node], text=True).split()

        def read(node, name):
            data = subprocess.check_output(["fdtget", "-t", "bx", blob, node, name], text=True)
            return bytes(int(v, 16) for v in data.split())

        return storage_digest(fields, read)

    for blob in (wifi, cell):
        check(inspect(blob) == [False, False], "Unexpected board opt-in")
    with TemporaryDirectory(dir="/dev/shm") as tmp:
        test = Path(tmp) / "scratch.dtb"
        test.write_bytes(cell.read_bytes())
        for label, expected, prop in (
                ("pcie0", "/soc/pcie@610000000", "apple,ans-kexec-handoff"),
                ("pcie0_dart0", "/soc/iommu@601008000", "apple,ans-dart-handoff")):
            node = subprocess.check_output(["fdtget", "-t", "s", test, "/__symbols__", label], text=True).strip()
            check(node == expected and prop not in original, "Unexpected storage node or property")
            subprocess.run(["fdtput", test, node, prop], check=True)
            check(subprocess.check_output(["fdtget", test, node, prop]).strip() == b"", "Wrong property type")
        lines = render(test).splitlines(keepends=True)
        clean = "".join(s for s in lines if s.strip() not in ("apple,ans-kexec-handoff;", "apple,ans-dart-handoff;"))
        check(clean == original and len(lines) == len(original.splitlines()) + 2, "Unexpected DTB changes")
        check(inspect(test) == [True, True], "Missing scratch opt-ins")
    print("PASS four board differences, identical storage definitions and two temporary handoff properties")


if __name__ == "__main__":
    if sys.argv[1:] == ["--live"]:
        try:
            live(Path("/proc/device-tree"))
        except (ValueError, OSError, struct.error) as exc:
            raise SystemExit(f"BLOCK {exc}") from exc
    elif len(sys.argv) == 2:
        compare(Path(sys.argv[1]))
    else:
        raise SystemExit("Supply a compiled board directory or --live")
