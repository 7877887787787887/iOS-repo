#!/usr/bin/env python3
"""Inspect AOSP userdebug reference services without activating them."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import xml.etree.ElementTree as ET

here = Path(__file__).resolve().parent
check_elf = runpy.run_path(str(here / "check-j72t-ui.py"))["check_elf"]
declarations = runpy.run_path(str(here / "check-j72t-services.py"))["declarations"]
targets = {
    "gatekeeper": ("nonsecure", "android.hardware.gatekeeper",
                   {"android.hardware.security.sharedsecret": "ISharedSecret/gatekeeper"}),
    "keymint": ("rust_nonsecure", "android.hardware.security.keymint",
                {"android.hardware.security.sharedsecret": "ISharedSecret/default",
                 "android.hardware.security.secureclock": "ISecureClock/default"}),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def audit(out, name):
    suffix, hal, extra = targets[name]
    host = out / "host/linux-x86/bin"
    base = "com.android.hardware." + name
    module = base + "." + suffix
    apex = (out / "target/product/j72t-port/obj/ETC" /
            (module + "_intermediates") / (module + ".apex"))
    tools = [host / "deapexer", "--debugfs_path", "/usr/sbin/debugfs",
             "--blkid_path", "/usr/sbin/blkid", "--fsckerofs_path", host / "fsck.erofs"]
    manifest = json.loads(subprocess.check_output(tools + ["info", apex]))
    require(manifest["name"] == base and manifest.get("vendorBootstrap") is True,
            f"Unexpected bootstrap manifest for {name}")
    subprocess.run([host / "host_apex_verifier", f"--deapexer={tools[0]}",
                    "--debugfs=/usr/sbin/debugfs", f"--fsckerofs={tools[-1]}",
                    "--sdk_version=36", f"--apex={apex}", "--partition_tag=vendor"],
                   check=True, stdout=subprocess.DEVNULL)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "payload"
        subprocess.run(tools + ["extract", apex, root], check=True, stdout=subprocess.DEVNULL)
        exe = "bin/hw/" + hal + "-service.nonsecure"
        binaries = [root / exe, *(root / "lib64").rglob("*.so")]
        for file in binaries:
            require(file.resolve().is_relative_to(root), "Library outside payload")
            check_elf(file.read_bytes(), str(file))
        init = "\n".join(f.read_text() for f in (root / "etc").rglob("*.rc"))
        service = re.search(r"^service\s+\S+\s+" + re.escape(f"/apex/{base}/{exe}") +
                            r"[ \t]*$((?:\n[ \t]+[^\n]*)*)", init, re.M)
        require(service and re.search(r"^\s*class\s+early_hal\s*$", service[1], re.M),
                f"Missing early HAL launch for {name}")
        provided, interfaces = set(), set()
        for f in (root / "etc/vintf").rglob("*.xml"):
            xml = f.read_bytes()
            provided.update(declarations(xml))
            for item in ET.fromstring(xml).findall("hal"):
                if item.get("format") == "aidl":
                    interfaces.update((item.findtext("name"), fq.text) for fq in item.findall("fqname"))
        require(hal in provided, f"Missing VINTF declaration for {hal}")
        require(set(extra.items()) <= interfaces, f"Missing interfaces {set(extra.items()) - interfaces}")
    return dict(module=module, sha256=hashlib.sha256(apex.read_bytes()).hexdigest(),
                arm64_elfs=len(binaries), interfaces=sorted(provided), additional=extra,
                vendor_bootstrap=True, runtime_verified=False, hardware_backed=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    print(json.dumps([audit(args.out.resolve(), name) for name in targets], indent=2))
