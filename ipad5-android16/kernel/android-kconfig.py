#!/usr/bin/env python3
"""Prepare and audit an isolated Orchard J72t kernel against the AOSP 16 reference."""
import argparse
import hashlib
import json
import re
import subprocess
import os
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(os.environ["J72T_WORK"])
REF = ROOT / "aosp/kernel/configs/b/android-6.12"
PINS = {
    "android-base.config": "36df37f260bc880ae66a45eeb899236f8979fe52cf9d0e635f00b5efd12ca3b3",
    "android-base-conditional.xml": "6a35967ebb67b8b7e3e142a0fc6cfcf9ccd28e7c4bb7d6f9abd8041adc98418d",
}
# The Apple kernel is newer than the AOSP reference. Keep driver delivery modes
# consistent with init, the vendor module builder and the 16 KiB device tree.
BUILTIN = """ARM64 ARM64_16K_PAGES COMPAT ANDROID_BINDER_IPC ANDROID_BINDERFS
SECURITY_SELINUX SECURITY_SELINUX_DEVELOP BLK_DEV_INITRD RD_GZIP BLK_DEV_LOOP BLK_DEV_DM
DM_VERITY DM_DEFAULT_KEY FS_VERITY EXT4_FS EXT4_FS_SECURITY F2FS_FS F2FS_FS_SECURITY
FS_ENCRYPTION FS_ENCRYPTION_INLINE_CRYPT BLK_INLINE_ENCRYPTION BLK_INLINE_ENCRYPTION_FALLBACK
FUSE_FS TMPFS SHMEM ASHMEM ASHMEM_C MEMFD_CREATE MEMFD_ASHMEM_SHIM
ZRAM SWAP PSI MEMCG CGROUP_BPF BPF_SYSCALL NET_SCHED NET_CLS_BPF NET_ACT_BPF
NET_SCH_INGRESS NETFILTER_XT_MATCH_BPF NETFILTER_XT_MATCH_OWNER IP_MULTIPLE_TABLES
IPV6_MULTIPLE_TABLES IP_NF_FILTER IP6_NF_FILTER USERFAULTFD HARDENED_USERCOPY
PCIE_APPLE_H9P DRM_POWERVR_APPLE DRM_APPLE_ADBE APPLE_BELLATRIX_POWER APPLE_S8003_THERMAL
NETFILTER_XT_MATCH_QUOTA2 NETFILTER_XT_MATCH_QUOTA2_LOG NETFILTER_XT_TARGET_IDLETIMER
CPU_FREQ_TIMES UID_SYS_STATS CFI SHADOW_CALL_STACK ARM64_SW_TTBR0_PAN
APPLE_TRISTAR_CHARGER APPLE_D2365_CHARGER BRCMFMAC_PCIE USB_CONFIGFS_F_FS"""
MODULAR = """NVME_CORE BLK_DEV_NVME TOUCHSCREEN_APPLE_Z2 DRM_POWERVR BT_HCIUART
BRCMFMAC SND_SOC_CS42L81 SND_SOC_APPLE_S8000_MCA SND_SIMPLE_CARD"""
# Linux 7.3 split out legacy tables and renamed the CFI option.
EXTRA = """NETFILTER_XTABLES_LEGACY IP_NF_IPTABLES_LEGACY IP6_NF_IPTABLES_LEGACY
NEW_LEDS LEDS_CLASS LEDS_CLASS_MULTICOLOR HID_MULTITOUCH INPUT_FF_MEMLESS UCLAMP_TASK UCLAMP_TASK_GROUP
DM_VERITY_FEC CRYPTO_SHA256 BPF_UNPRIV_DEFAULT_OFF"""
REQUIRED = {"CONFIG_" + key: state for state, keys in (("y", BUILTIN), ("m", MODULAR))
            for key in keys.split()}


def parse(text):
    values = {}
    for line in text.splitlines():
        match = re.fullmatch(r"(CONFIG_\w+)=(.*)", line)
        unset = re.fullmatch(r"# (CONFIG_\w+) is not set", line)
        if match:
            values[match[1]] = match[2]
        elif unset:
            values[unset[1]] = "n"
    return values


def reference(config):
    for name, digest in PINS.items():
        if hashlib.sha256((REF / name).read_bytes()).hexdigest() != digest:
            raise ValueError("AOSP kernel reference changed: " + name)
    result = parse((REF / "android-base.config").read_text())
    tree = ElementTree.fromstring("<groups>" + (REF / "android-base-conditional.xml").read_text()
                                  + "</groups>")
    for group in tree.findall("group"):
        if all(config.get(c.findtext("key"), "n") == c.findtext("value")
               for c in group.findall("conditions/config")):
            for node in group.findall("config"):
                result[node.findtext("key")] = node.findtext("value")
    return result


def difference(actual, expected):
    return {k: {"expected": v, "actual": actual.get(k, "n")}
            for k, v in sorted(expected.items()) if actual.get(k, "n") != v}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--config", type=Path, default=ROOT / "kernel-android-v2/.config")
    args = parser.parse_args()
    if args.prepare:
        if args.config.resolve() != ROOT / "kernel-android-v2/.config":
            parser.error("Only the independent Android kernel directory may be prepared")
        original = ROOT / "kernel-storage-build/.config"
        start = parse(original.read_text())
        changes = reference(start)
        changes.update({"CONFIG_" + key: "y" for key in EXTRA.split()})
        changes.update(REQUIRED)
        changes.update(CONFIG_DEFAULT_SECURITY_DAC="n", CONFIG_STATIC_USERMODEHELPER_PATH='""',
                       CONFIG_DEBUG_INFO_DWARF_TOOLCHAIN_DEFAULT="n", CONFIG_DEBUG_INFO_NONE="y")
        # Kconfig choice values must be resolved by olddefconfig before validation.
        clean = [line for line in original.read_text().splitlines()
                 if not (parse(line).keys() & changes.keys())]
        clean += [f"{k}={v}" if v != "n" else f"# {k} is not set" for k,v in changes.items()]
        args.config.parent.mkdir(exist_ok=True)
        with args.config.open("x") as output:
            output.write("\n".join(clean) + "\n")
        subprocess.run(["make", "-C", str(ROOT / "kernel-android-source"), "ARCH=arm64", "LLVM=1",
                        "O=" + str(args.config.parent), "olddefconfig"], check=True)
    actual = parse(args.config.read_text())
    target = reference(actual)
    missing = difference(actual, REQUIRED)
    if "selinux" not in actual.get("CONFIG_LSM", "").strip('"').split(","):
        missing["CONFIG_LSM"] = "selinux absent"
    gaps = difference(actual, target)
    print(json.dumps(dict(reference="AOSP 16 android-6.12", kernel_source="Orchard 7.3.0-rc1",
                          config=str(args.config), compared=len(target), differences=len(gaps),
                          reference_gaps=gaps, device_failures=missing,
                          android_runtime_tested=False), indent=2))
    return int(bool(missing))


if __name__ == "__main__":
    raise SystemExit(main())
