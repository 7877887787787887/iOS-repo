#!/usr/bin/env python3
"""Integrate selected Android Common Kernel services in a second Orchard tree."""
import difflib
import hashlib
import re
import subprocess
import sys
import os
from pathlib import Path

BASE = Path(os.environ["J72T_WORK"])
SOURCE = BASE / "kernel-android-source"
ORIGINAL = BASE / "kernel-source"
UPSTREAM = BASE / "ack-reference"
FILES = (
    "net/netfilter/xt_quota2.c", "include/linux/netfilter/xt_quota2.h",
    "net/netfilter/xt_IDLETIMER.c", "include/uapi/linux/netfilter/xt_IDLETIMER.h",
    "drivers/misc/uid_sys_stats.c", "drivers/cpufreq/cpufreq_times.c", "include/linux/cpufreq_times.h",
)
PARTS = {
    "net/netfilter/Kconfig": "NETFILTER_XT_MATCH_QUOTA2",
    "net/netfilter/Makefile": "NETFILTER_XT_MATCH_QUOTA2",
    "drivers/misc/Makefile": "CONFIG_UID_SYS_STATS",
    "drivers/cpufreq/Kconfig": "CPU_FREQ_TIMES",
    "drivers/cpufreq/Makefile": "CONFIG_CPU_FREQ_TIMES",
    "drivers/cpufreq/cpufreq.c": "cpufreq_times",
    "include/linux/sched.h": "CONFIG_CPU_FREQ_TIMES",
    "fs/proc/base.c": "cpufreq_times|CONFIG_CPU_FREQ_TIMES",
}
MANUAL = ("drivers/misc/Kconfig", "kernel/fork.c", "kernel/sched/cputime.c")
INPUTS = (*FILES, *PARTS, *MANUAL)
SHARED_FILES = ("drivers/staging/android/ashmem-legacy.c", "drivers/staging/android/ashmem.h",
                "drivers/staging/android/uapi/ashmem.h", "drivers/staging/android/Kconfig",
                "drivers/staging/android/Makefile", "mm/memfd-ashmem-shim.c")
SHARED_PARTS = {
    "drivers/staging/Kconfig": "staging/android/Kconfig",
    "drivers/staging/Makefile": "CONFIG_ASHMEM",
    "mm/Kconfig": "MEMFD_ASHMEM_SHIM",
    "mm/Makefile": "MEMFD_ASHMEM_SHIM",
    "mm/memfd.c": "SHMEM_F_MEMFD",
    "mm/shmem.c": "CONFIG_ASHMEM",
    "include/linux/shmem_fs.h": "SHMEM_F_MEMFD",
}
SHARED_INPUTS = (*SHARED_FILES, *SHARED_PARTS)


def once(content, old, new, count=1):
    if content.count(old) != count:
        raise ValueError("Unexpected Orchard context: " + old)
    return content.replace(old, new)


def integrate(name, original, ack):
    if name in SHARED_FILES:
        if original:
            raise ValueError("Unexpected existing file " + name)
        # Only the C implementation is used in this Clang-based device build.
        if name == "drivers/staging/android/Kconfig":
            return (ack.split("config ASHMEM_RUST")[0].replace("\tselect ANDROID_STAGING\n", "")
                    + "config ASHMEM_C\n\tdef_bool ASHMEM\n")
        if name == "drivers/staging/android/Makefile":
            return ack.split("obj-$(CONFIG_ASHMEM_RUST)")[0]
        return ack
    if name in FILES:
        if original and "IDLETIMER" not in name:
            raise ValueError("Would overwrite an existing driver: " + name)
        return ack
    if name == "drivers/misc/Kconfig":
        block = ack[ack.index("config UID_SYS_STATS\n"):ack.index("config OPEN_DICE\n")]
        return once(original, "config OPEN_DICE\n", block + "config OPEN_DICE\n")
    if name == "kernel/fork.c":
        # Clear the copied parent pointer before any copy_exec_state error exit.
        result = original
        for needle, insert in (
                ("#include <linux/pidfs.h>\n", "#include <linux/cpufreq_times.h>\n"),
                ("\trelease_user_cpus_ptr(tsk);\n", "\tcpufreq_task_times_exit(tsk);\n"),
                ("\tretval = copy_exec_state(clone_flags, p);\n", "\tcpufreq_task_times_init(p);\n"),
                ("\t/*\n\t * Do this prior waking up", "\tcpufreq_task_times_alloc(p);\n\n")):
            if insert.strip() not in ack:
                raise ValueError("Missing Android task integration: " + insert)
            result = once(result, needle, insert + needle)
        return result
    if name == "kernel/sched/cputime.c":
        update = "\tcpufreq_acct_update_power(p, cputime);\n"
        if ack.count(update) != 2:
            raise ValueError("Missing Android CPU accounting calls")
        result = once(original, '#include "sched.h"\n',
                      '#include "sched.h"\n#include <linux/cpufreq_times.h>\n')
        anchor = "\tacct_account_cputime(p);\n"
        return once(result, anchor, anchor + update, 2)
    raise ValueError(name)


def main():
    if SOURCE.resolve() == ORIGINAL.resolve() or not (SOURCE / "drivers/md/dm-default-key.c").is_file():
        raise SystemExit("Expected an independent storage-patched Orchard source tree")
    changes = []
    shared = "--shared-memory" in sys.argv
    inputs, parts = (SHARED_INPUTS, SHARED_PARTS) if shared else (INPUTS, PARTS)
    for name in inputs:
        before = (ORIGINAL / name).read_text() if (ORIGINAL / name).exists() else ""
        after = (UPSTREAM / name).read_text()
        if name not in parts:
            after = integrate(name, before, after)
        patch = "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                             "a/" + name if before else "/dev/null", "b/" + name))
        if name in parts:
            header, *hunks = re.split(r"(?m)(?=^@@ -)", patch)
            selected = [h for h in hunks if re.search(parts[name], h)]
            if not selected:
                raise ValueError("No matching changes for " + name)
            patch = header + "".join(selected)
        changes.append(patch)
    delta = "".join(changes)
    binary = ["patch", "--batch", "--fuzz=0", "-p1"]
    def apply(*opts, check=True):
        return subprocess.run([*binary, *opts], input=delta, text=True, cwd=SOURCE, check=check,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if apply("--dry-run", "--force", "--reverse", check=False).returncode:
        check = apply("--dry-run", "--forward", check=False)
        if check.returncode:
            raise SystemExit(check.stdout)
        apply("--forward")
    apply("--dry-run", "--force", "--reverse")
    path = Path(__file__).with_name("j72t-ashmem.patch" if shared else "j72t-android-services.patch")
    path.write_text(delta)
    print(len(inputs), "Android files included, patch SHA256", hashlib.sha256(delta.encode()).hexdigest())


if __name__ == "__main__":
    main()
