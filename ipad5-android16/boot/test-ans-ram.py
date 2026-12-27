"""Exercise the offline J72t RAM sender with no guest disks or network."""
from pathlib import Path
from subprocess import run, Popen
from tempfile import TemporaryDirectory
import gzip
import mmap
import secrets
import re
import sys
import time

bundle = Path(sys.argv[1]).resolve(strict=True)
run(["sha256sum", "-c", "SHA256SUMS"], cwd=bundle, check=True)
args = ["-cpu", "max", "-smp", "2", "-m", "768", "-nodefaults", "-display", "none",
        "-nic", "none", "-no-reboot"]
machine = "virt,gic-version=3"
cmd = (bundle / "sender.args").read_text().strip() + " arm64.nomops nokaslr"


def trial(case):
    token = secrets.token_hex(8)
    prefix = b"J72RAM-" + token.encode() + b" "
    with TemporaryDirectory() as tmp:
        def call(*argv):
            run(argv, cwd=tmp, check=True)

        call("qemu-system-aarch64", "-machine", machine + ",dumpdtb=vm.dtb", *args)
        board = "apple,j71t" if case == "board" else "apple,j72t"
        call("fdtput", "-t", "s", "vm.dtb", "/", "compatible", board, "apple,s8003", "linux,dummy-virt")
        # Empty nodes exercise only the userspace property checks.
        call("fdtput", "-p", "vm.dtb", "/soc/pcie@610000000", "apple,ans-kexec-handoff")
        if case != "flags":
            call("fdtput", "-p", "vm.dtb", "/soc/iommu@601008000", "apple,ans-dart-handoff")
        # 768 MiB of VM RAM starts at 0x40000000. Keep the dummy HMB
        # outside it except in the overlap refusal case.
        hmb = "/reserved-memory/nvme-hmb@0"
        call("fdtput", "-p", "-t", "x", "vm.dtb", hmb, "phandle", "7070")
        call("fdtput", "-t", "x", "vm.dtb", "/soc/pcie@610000000",
             "apple,nvme-hmb", "7071" if case == "binding" else "7070")
        call("fdtput", "vm.dtb", hmb, "no-map")
        call("fdtput", "-t", "x", "vm.dtb", hmb, "reg", "0",
             "60000000" if case == "overlap" else "80000000", "0", "1200000")
        initrd = bundle / "initrd"
        if case == "malformed":
            call("fdtput", "-t", "i", "vm.dtb", "/soc/iommu@601008000", "apple,ans-dart-handoff", "1")
        if case == "integrity":
            data = gzip.decompress(initrd.read_bytes())
            token_bytes = b"j72t.ans=receive-v1 rdinit=/j72t-preinit "
            if data.count(token_bytes + b"androidboot.hardware=j72t") != 2:
                raise ValueError("Unexpected receiver command lines")
            # The archive has the loader and a separate checked receiver.args file.
            start = data.index(b"receiver/receiver.args\0")
            offset = data.index(token_bytes, start)
            data = data[:offset] + b"X" + data[offset + 1:]
            initrd = Path(tmp) / "damaged.gz"
            initrd.write_bytes(gzip.compress(data, compresslevel=1))
        with (Path(tmp) / "ram").open("w+b") as f:
            f.truncate(768 << 20)
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as ram:
                proc = Popen(["qemu-system-aarch64", "-machine", machine + ",memory-backend=ram",
                              "-object", "memory-backend-file,id=ram,size=768M,mem-path=ram,share=on",
                              *args, "-kernel", bundle / "Image", "-initrd", initrd,
                              "-dtb", "vm.dtb", "-append", cmd + " j72ram.id=" + token], cwd=tmp)
                try:
                    deadline = time.monotonic() + 60
                    while proc.poll() is None and time.monotonic() < deadline:
                        if re.search(prefix + rb"HOLD [a-z]+", ram) or re.search(rb"Kernel panic - not syncing: [A-Za-z]", ram):
                            break
                        time.sleep(0.25)
                    events = re.findall(prefix + rb"(HOLD [a-z]+|VERIFIED|DRIVERS|LOADED|RELEASED)", ram)
                    reason = {"overlap": "memory", "binding": "memory", "malformed": "flags"}.get(case, case)
                    expected = [b"HOLD " + reason.encode()]
                    if case == "absent":
                        expected[:0] = [b"VERIFIED", b"DRIVERS", b"LOADED", b"RELEASED"]
                    if (proc.poll() is not None or set(events) != set(expected)
                            or ram.find(b"Run /j72t-preinit as init process") >= 0
                            or re.search(rb"Kernel panic - not syncing: [A-Za-z]", ram)):
                        print(re.findall(rb"(?:/init:|Kernel panic - not syncing: [A-Za-z]|sha256sum: [^%]|Failed to execute /)[ -~]{1,120}", ram)[:6])
                        raise SystemExit(f"Unexpected {case} events {events[:10]}")
                    print("PASS", case, events[:8], flush=True)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait()


for scenario in ("absent", "binding", "overlap", "integrity", "malformed", "board", "flags"):
    trial(scenario)
