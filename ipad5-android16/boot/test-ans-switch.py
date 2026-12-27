"""Offline fixtures for the read-only J72t sender inspection."""
from pathlib import Path
import runpy
import tempfile

inspect = runpy.run_path(str(Path(__file__).with_name("check-ans-boards.py")))["switch_blockers"]
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    for sub in ("1", "sys/kernel", "block/nvme0n1p3"):
        (root / sub).mkdir(parents=True)
    names = "j72t_ans_preflight j72t_ans_nvme_done j72t_ans_host_done j72t_ans_sending apple_ans_dart_stop"
    symbols = "".join(f"0 T {name}\n" for name in names.split())
    (root / "kallsyms").write_text(symbols)
    (root / "modules").write_text("nvme 1 1 - Live 0\n")
    (root / "block/nvme0n1p3/dev").write_text("259:3\n")
    (root / "sys/kernel/kexec_load_disabled").write_text("0\n")
    mounts = root / "1/mountinfo"
    mounts.write_text("1 0 0:1 / / rw - tmpfs tmpfs rw\n")
    assert not list(inspect(root, root / "block"))
    mounts.write_text("1 0 259:3 / / ro shared:1 - ext4 /dev/root ro\n")
    (root / "modules").write_text("powervr 1 1 - Live 0\n")
    (root / "kallsyms").write_text(symbols.replace("preflight", "preflight [module]"))
    (root / "sys/kernel/kexec_load_disabled").write_text("1\n")
    errors = list(inspect(root, root / "block"))
    assert len(errors) == 5 and all(any(word in line for line in errors) for word in
        ("j72t_ans_preflight", "powervr", "nvme0n1p3", "ext4", "disabled")), errors
    print("PASS RAM root and five independent switch blockers including aliased read-only NVMe")
