"""Compare compiled Orchard boards in RAM or inspect live J72t storage properties."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import re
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


def storage_controller(block):
    disks = [p for p in block.glob("nvme*n*") if re.fullmatch(r"nvme[0-9]+n[0-9]+", p.name)]
    ids = sorted(int((p / "nsid").read_text()) for p in disks)
    check(ids == list(range(1, 8)), f"Unexpected NVMe namespace IDs {ids}")
    controllers = {(p / "device").resolve(strict=True) for p in disks}
    check(len(controllers) == 1, "NVMe namespaces span multiple controllers")
    ctrl = controllers.pop()
    check((ctrl / "state").read_text().strip() == "live", "NVMe controller unavailable")
    pci = (ctrl / "device").resolve(strict=True)
    identity = tuple(int((pci / field).read_text(), 16) for field in ("vendor", "device", "class"))
    check(identity == (0x106b, 0x2002, 0x018002), "Unexpected Apple storage endpoint")
    group = pci / "iommu_group"
    check((group / "type").read_text().strip() in ("DMA", "DMA-FQ"), "Unexpected IOMMU domain")
    check([p.resolve(strict=True) for p in (group / "devices").iterdir()] == [pci],
          "Storage IOMMU group not isolated")


def switch_blockers(proc, block):
    """Mirror observable sender prerequisites. Never authorize a transition."""
    required = {"j72t_ans_preflight", "j72t_ans_nvme_done", "j72t_ans_host_done",
                "j72t_ans_sending", "apple_ans_dart_stop"}
    with (proc / "kallsyms").open() as symbols:
        for line in symbols:
            fields = line.split()
            if len(fields) == 3:  # built-in, not a module
                required.discard(fields[2])
    if required:
        yield "Missing outgoing kernel symbols " + ", ".join(sorted(required))
    modules = {line.split()[0] for line in (proc / "modules").read_text().splitlines() if line}
    busy = modules & {"powervr", "apple_vxd", "apple_aop"}
    if busy:
        yield "Loaded drivers excluded by sender " + ", ".join(sorted(busy))
    try:
        storage_controller(block)
    except (OSError, ValueError, RuntimeError) as exc:
        yield f"Storage controller check failed: {exc}"
    else:
        print("PASS NVMe namespaces 1-7 on one live Apple controller with an isolated DMA group")
    devices = {(p / "dev").read_text().strip(): p.name for p in block.glob("nvme*n*")}
    if not devices:
        yield "NVMe namespace unavailable"
    roots = []
    for line in (proc / "1/mountinfo").read_text().splitlines():
        left, right = line.split(" - ", 1)
        fields = left.split()
        if fields[4] == "/":
            roots.append(right.split()[0])
        if fields[2] in devices:
            yield f"Mounted {devices[fields[2]]} at {fields[4]} ({fields[5]})"
    if roots not in (["tmpfs"], ["ramfs"]):
        yield "PID 1 needs a RAM root, found " + (", ".join(roots) or "unknown")
    if (proc / "sys/kernel/kexec_load_disabled").read_text().strip() != "0":
        yield "Kernel loading disabled"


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
    if sys.argv[1:] in (["--live"], ["--live-switch"]):
        errors = []
        try:
            live(Path("/proc/device-tree"))
        except (ValueError, OSError, struct.error) as exc:
            errors.append(str(exc))
        if sys.argv[1] == "--live-switch":
            try:
                errors.extend(switch_blockers(Path("/proc"), Path("/sys/class/block")))
            except (ValueError, OSError, IndexError) as exc:
                errors.append(f"Incomplete kernel inspection {exc}")
            print("Snapshot only. Cannot verify openers, shutdown callbacks or recovery.")
        for error in errors:
            print(f"BLOCK {error}")
        sys.exit(int(bool(errors)))
    elif len(sys.argv) == 2:
        compare(Path(sys.argv[1]))
    else:
        raise SystemExit("Supply a compiled board directory or --live")
