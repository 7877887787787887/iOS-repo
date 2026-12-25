#!/usr/bin/env python3
"""Report J72t keystore and credential HAL prerequisites without starting Android."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import xml.etree.ElementTree as ET

CLIENTS = ("system/bin/keystore2", "system/etc/init/keystore2.rc",
           "system/bin/gatekeeperd", "system/etc/init/gatekeeperd.rc")
SERVICES = {
    "android.hardware.security.keymint": ("aidl", "IKeyMintDevice"),
    "android.hardware.keymaster": ("hidl", "IKeymasterDevice"),
    "android.hardware.gatekeeper": ("aidl", "IGatekeeper"),
}


def declarations(xml):
    root = ET.fromstring(xml)
    if root.tag != "manifest" or root.get("type") != "device":
        return set()
    result = set()
    for hal in root.findall("hal"):
        name = hal.findtext("name", "").strip()
        if name not in SERVICES:
            continue
        kind, interface = SERVICES[name]
        fmt = hal.get("format", "hidl")
        if fmt != kind:
            continue
        target = interface + "/default"
        for text in hal.findall("fqname"):
            value = (text.text or "").strip()
            if fmt == "hidl":
                value = re.sub(r"^@\d+\.\d+::", "", value)
            if value == target:
                result.add(name)
        for node in hal.findall("interface"):
            if node.findtext("name", "").strip() == interface and any(
                    (i.text or "").strip() == "default" for i in node.findall("instance")):
                result.add(name)
    return result


def plan(paths):
    keywords = re.compile(r"keymint|keymaster|gatekeeper", re.I)
    candidates = sorted(p for p in paths if keywords.search(p) and
                        p.startswith(("vendor/", "odm/", "apex/")) and
                        ("/bin/" in p or "/etc/init/" in p or p.endswith((".apex", ".capex"))))
    return dict(scope="planned filenames only", missing_clients=sorted(set(CLIENTS)-paths),
                possible_providers=candidates, runtime_verified=False)


def verified_packages(read, vendor, out):
    reference = runpy.run_path(str(Path(__file__).with_name("check-j72t-reference.py")))
    results = []
    for name in reference["targets"]:
        item = reference["audit"](out, name)
        path = "/apex/" + item["module"] + ".apex"
        if hashlib.sha256(read(vendor, "cat " + path)).hexdigest() != item["sha256"]:
            raise ValueError(f"Different embedded APEX {path}")
        label = read(vendor, f"ea_get -f /dev/stdout {path} security.selinux")
        if label.rstrip(b"\0") != b"u:object_r:vendor_apex_file:s0":
            raise ValueError(f"Wrong vendor APEX label {path}")
        results.append(item)
    return results


def images(folder, reference_out=None):
    read = runpy.run_path(str(Path(__file__).with_name("check-j72t-ui.py")))["read_fs"]
    vendor = folder / "vendor.img"
    system = folder / "system.img"
    missing = []
    for path in CLIENTS:
        stat = read(system, "stat /" + path, allow_missing=True)
        if b"Type: regular" not in stat or not re.search(rb"\bSize:\s+[1-9]", stat):
            missing.append(path)
    base = "/etc/vintf/manifest"
    files = [base + ".xml"]
    for row in read(vendor, "ls -p " + base).decode().splitlines():
        fields = row.split("/")
        if len(fields) > 5 and fields[5].endswith(".xml"):
            if not re.fullmatch(r"[a-zA-Z0-9_.@+-]+", fields[5]):
                raise ValueError("Unexpected manifest fragment filename")
            files.append(base + "/" + fields[5])
    found = set()
    for file in files:
        found.update(declarations(read(vendor, "cat " + file)))
    packages = [] if reference_out is None else verified_packages(read, vendor, reference_out)
    for item in packages:
        found.update(item["interfaces"])
    return dict(scope="system clients and vendor VINTF declarations" +
                (" including checked reference APEXes" if packages else " in loose files only"),
                reference_packages=packages,
                missing_clients=missing, vendor_manifests_checked=len(files),
                declared_default_instances=sorted(found),
                missing_modern_declarations=sorted(set(SERVICES) - found - {"android.hardware.keymaster"}),
                runtime_verified=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--plan", type=Path, help="J72t product output directory")
    options.add_argument("--images", type=Path, help="Directory containing the raw image pair")
    parser.add_argument("--reference-out", type=Path, help="AOSP OUT_DIR for software APEX verification")
    args = parser.parse_args()
    if args.plan and args.reference_out:
        parser.error("--reference-out requires --images")
    if args.plan:
        report = plan(set((args.plan / ".installable_files").read_text().split()))
    else:
        report = images(args.images, args.reference_out)
    print(json.dumps(report, indent=2))
    if args.plan:
        # A filename match is only a lead. Never clear a device for boot from the plan.
        raise SystemExit(2)
    raise SystemExit(int(bool(report["missing_clients"] or report["missing_modern_declarations"])))
