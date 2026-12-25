"""Compare J72t Orchard configuration and Android module selection offline."""
import argparse
import json
import os
from pathlib import Path
import re

def config(path):
    return dict(re.findall(r"^CONFIG_(\w+)=(y|m)$", path.read_text(), re.M))

def audit(work):
    port = work / "aosp/device/apple/j72t-port"
    old = config(work / "kernel/candidate.config")
    new = config(work / "kernel-android-v2/.config")
    rules = (port / "android-hal/BoardConfigJ72sHal.mk").read_text()
    enabled = (port / "vendor-inputs.mk").read_text()
    roots = set(re.findall(r"([\w-]+)\.ko", "\n".join(
        line for line in rules.splitlines() if line.startswith("j72s_driver_names "))))
    expected = dict(zip(
        "apple_z2 powervr apple-sio-dma apple_aop_accel apple_aop_gyro apple_aop_pressure apple-vxd tsl2583 snd-soc-apple-s8000-mca snd-soc-cs42l81 snd-soc-simple-card brcmfmac brcmfmac-wcc hci_uart".split(),
        "TOUCHSCREEN_APPLE_Z2 DRM_POWERVR APPLE_SIO_DMA APPLE_AOP_ACCEL APPLE_AOP_GYRO APPLE_AOP_PRESSURE VIDEO_APPLE_VXD TSL2583 SND_SOC_APPLE_S8000_MCA SND_SOC_CS42L81 SND_SIMPLE_CARD BRCMFMAC BRCMFMAC BT_HCIUART".split(),
        strict=True))
    builtin = "ARM64_16K_PAGES DRM_APPLE_ADBE DRM_POWERVR_APPLE APPLE_TRISTAR_CHARGER APPLE_D2365_CHARGER APPLE_S8003_THERMAL APPLE_BELLATRIX_POWER BRCMFMAC_PCIE".split()
    modules = {path.stem for path in (port / "vendor-inputs/modules").glob("*.ko")}
    errors = []
    for group in ("WIRELESS", "AUDIO", "COPROCESSOR"):
        if not re.search(rf"^J72S_ENABLE_{group}_MODULES\s*:=\s*true\s*$", enabled, re.M):
            errors.append(group + " disabled")
    for name, option in expected.items():
        if name not in roots or name not in modules or old.get(option) != "m" or new.get(option) != "m":
            errors.append(name)
    for key in builtin:
        if new.get(key) != "y":
            errors.append(key)
    return dict(scope="configuration and baseline staging only", runtime_verified=False,
                baseline_files=len(modules), requested_drivers=sorted(roots),
                extra_roots_to_review=sorted(roots-expected.keys()),
                built_into_candidate=sorted(k for k in old if old[k]=="m" and new.get(k)=="y"),
                removed_options=sorted(old.keys()-new.keys()), errors=errors)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    report = audit(args.work)
    print(json.dumps(report, indent=2))
    raise SystemExit(int(bool(report["errors"] or report["extra_roots_to_review"])))
