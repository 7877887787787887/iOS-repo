#!/usr/bin/env python3
"""Verify selected ARM64 objects and kernel symbol references before linking."""
import hashlib
import json
import subprocess
import os
from pathlib import Path

ROOT = Path(os.environ["J72T_WORK"])
OUT = ROOT / "kernel-android-v2"
DTB = OUT / "arch/arm64/boot/dts/apple/s8003-j72t.dtb"
OBJECTS = """
drivers/md/dm-default-key.o fs/verity/verify.o fs/fuse/dev.o
net/netfilter/xt_quota2.o net/netfilter/xt_IDLETIMER.o drivers/misc/uid_sys_stats.o
drivers/cpufreq/cpufreq_times.o drivers/cpufreq/cpufreq.o kernel/fork.o
kernel/sched/build_policy.o fs/proc/base.o net/sched/act_bpf.o net/sched/cls_bpf.o
net/ipv4/netfilter/iptable_filter.o net/ipv6/netfilter/ip6table_filter.o
drivers/gpu/drm/adbe/adbe_drv.o drivers/gpu/drm/imagination/pvr_apple_s8003.o
drivers/input/touchscreen/apple_z2.o drivers/nvme/host/pci.o
drivers/staging/android/ashmem-legacy.o mm/memfd.o mm/memfd-ashmem-shim.o mm/shmem.o
""".split()
ACCOUNTING = {
    "kernel/fork.o": ("cpufreq_task_times_exit", "cpufreq_task_times_init", "cpufreq_task_times_alloc"),
    "kernel/sched/build_policy.o": ("cpufreq_acct_update_power",),
    "fs/proc/base.o": ("proc_time_in_state_show",),
    "drivers/cpufreq/cpufreq.o": ("cpufreq_times_create_policy", "cpufreq_times_record_transition"),
}


def main():
    symbols = {}
    hashes = {}
    for name in OBJECTS:
        path = OUT / name
        blob = path.read_bytes()
        if blob[:6] != b"\x7fELF\x02\x01" or blob[16:20] != b"\x01\x00\xb7\x00":
            raise ValueError(f"Expected a little-endian AArch64 relocatable object in {path}")
        hashes[name] = hashlib.sha256(blob).hexdigest()
        data = subprocess.check_output(["nm", str(path)], text=True)
        rows = (row.split() for row in data.splitlines())
        symbols[name] = {row[-1]: row[-2] for row in rows if len(row) >= 2}

    def require(name, symbol, kind):
        if symbols[name].get(symbol) != kind:
            raise ValueError(f"Expected {kind} symbol {symbol} in {name}")

    if DTB.read_bytes() != (ROOT / "kernel" / DTB.name).read_bytes():
        raise ValueError("The rebuilt S8003 J72t device tree differs from the original")
    for caller, refs in ACCOUNTING.items():
        for symbol in refs:
            require(caller, symbol, "U")
            require("drivers/cpufreq/cpufreq_times.o", symbol, "T")
    require("drivers/misc/uid_sys_stats.o", "uid_process_exit", "t")
    require("mm/memfd-ashmem-shim.o", "ashmem_memfd_ioctl", "T")
    require("mm/shmem.o", "ashmem_memfd_ioctl", "U")
    for symbol in ("ashmem_init", "ashmem_ioctl", "ashmem_mmap"):
        require("drivers/staging/android/ashmem-legacy.o", symbol, "t")
    report = dict(scope="Selected kernel objects", arch="AArch64", objects=hashes,
                  config_sha256=hashlib.sha256((OUT / ".config").read_bytes()).hexdigest(),
                  matching_device_tree_sha256=hashlib.sha256(DTB.read_bytes()).hexdigest(),
                  accounting_symbol_pairs=sum(map(len, ACCOUNTING.values())),
                  ashmem_symbol_checks=True, final_link_tested=False, runtime_tested=False)
    Path(__file__).with_name("android-objects-v2.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified {len(OBJECTS)} ARM64 objects, the J72t device tree, accounting and ashmem symbols.")


if __name__ == "__main__":
    main()
