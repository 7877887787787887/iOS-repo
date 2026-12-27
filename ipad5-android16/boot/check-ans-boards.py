"""Compare compiled Orchard boards and test the two storage properties in scratch RAM."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import subprocess
import sys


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
    print("PASS four board differences, identical storage definitions and two temporary handoff properties")


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
