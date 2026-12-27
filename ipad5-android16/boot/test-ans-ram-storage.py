"""Run the same ash topology checks against synthetic sysfs using ARM64 BusyBox."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import sys

with TemporaryDirectory() as temp:
    root = Path(temp)
    ctrl = root / "controller"
    pci = ctrl / "device"
    group = pci / "iommu_group"
    peers = group / "devices"
    peers.mkdir(parents=True)
    (peers / "endpoint").symlink_to(pci)
    for field, value in ((ctrl / "state", "live"), (ctrl / "transport", "pcie"),
                         (pci / "vendor", "0x106b"), (pci / "device", "0x2002"),
                         (pci / "class", "0x018002"), (group / "type", "DMA")):
        field.write_text(value + "\n")
    for i in range(1, 8):
        disk = root / "block" / f"nvme0n{i}"
        disk.mkdir(parents=True)
        (disk / "device").symlink_to(ctrl)
        (disk / "nsid").write_text(f"{8-i}\n")

    def check(valid):
        rc = run([sys.argv[1], "sh", Path(__file__).with_name("ans-ram-storage.sh"), root]).returncode
        if rc != (0 if valid else 1):
            raise RuntimeError(f"Unexpected topology result {rc} for valid={valid}")

    check(True)
    (group / "type").write_text("DMA-FQ\n")
    check(True)
    for field, value in ((disk / "nsid", "2"), (disk / "nsid", "0"),
                         (pci / "class", "0x010802"), (group / "type", "identity"),
                         (ctrl / "state", "deleting"), (ctrl / "transport", "tcp"),
                         (pci / "vendor", "0xffff"), (pci / "device", "0x2001")):
        saved = field.read_text()
        field.write_text(value + "\n")
        check(False)
        field.write_text(saved)
    (peers / "other").symlink_to(ctrl)
    check(False)
    (peers / "other").unlink()
    (disk / "device").unlink()
    (disk / "device").symlink_to(root)
    check(False)
    disk.rename(root / "removed")
    check(False)
    print("PASS shuffled namespaces, two DMA types and 11 storage topology refusals")
