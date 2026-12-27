"""Apply checked split policy outputs to copies of the J72t responsive images."""
from pathlib import Path
import hashlib
import runpy
import shutil
import sys
import tempfile

tools = runpy.run_path(str(Path(__file__).with_name("trial-policy.py")))
img = tools["images"]
check, sha = img["check"], img["digest"]
PINS = {
    "plat.new": "c5769861b03eb2a227778454c8c868adac02e2f7fee273af0482ba96a4e42479",
    "vendor.new": "0374f0e28e68a272f361bdf81938f98b14ab4c2f959169ab9bf51afcd33a9349",
    "hash.new": "3e29723deaf58b0191667f2f210bccaf925aeeb1bb989a2d1195c3ed34b4e5be",
    "props.new": "8841b49d6d26577869230b79a8e47342734c5a48c62915104f08ab36a7536277",
    "compiled.new": "c738d3c03c274ba2d0c6588143657bca50176506324d0725048f225d1600fe44",
}
OLD_HASH = "ceebec5f9850ab8f854ffaaaef5b974dc93836a7fca3572acbd91cc10390f6d8"


def create(pair, policy, output):
    check(not output.exists() and not output.is_symlink(), "Destination must be new")
    check(sha(policy / "compiled") == tools["POLICY"], "Original compilation did not match")
    contents = {k: (policy / k).read_bytes() for k in PINS}
    check(all(hashlib.sha256(v).hexdigest() == PINS[k] for k, v in contents.items()), "Changed outputs")
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        root = Path(folder) / "pair"
        root.mkdir(mode=0o700)
        for name, pin in (("system.img", img["READY_SYSTEM"]), ("vendor.img", img["READY_VENDOR"])):
            src = pair / name
            check(src.is_file() and not src.is_symlink(), "Use regular image files")
            shutil.copyfile(src, root / name)
            check(sha(root / name) == pin, "Unexpected source")
        for filename, label, old, new in (
                ("plat_sepolicy.cil", "sepolicy_file", tools["PLAT"], "plat.new"),
                ("plat_sepolicy_and_mapping.sha256", "system_file", OLD_HASH, "hash.new"),
                ("vendor_sepolicy.cil", "vendor_configs_file", tools["VENDOR"], "vendor.new"),
                ("vendor_property_contexts", "vendor_configs_file", tools["PROPS"], "props.new"),
                ("precompiled_sepolicy", "vendor_configs_file", tools["POLICY"], "compiled.new"),
                ("precompiled_sepolicy.plat_sepolicy_and_mapping.sha256", "vendor_configs_file",
                 OLD_HASH, "hash.new")):
            is_vendor = label == "vendor_configs_file"
            prefix = "" if is_vendor else "/system"
            image = root / ("vendor.img" if is_vendor else "system.img")
            img["update"](image, prefix + "/etc/selinux/" + filename, label, old, lambda _: contents[new])
        print("system.img", sha(root / "system.img"))
        print("vendor.img", sha(root / "vendor.img"))
        root.rename(output)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Expected PAIR COMPILED_POLICY_DIR NEW_OUTPUT")
    create(*(Path(p).absolute() for p in sys.argv[1:]))
