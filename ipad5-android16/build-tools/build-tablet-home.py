"""Install the J72t tablet home overlays on a new private copy of a pinned ext4 image."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1] / "j72t-ui-product" / "tablet-home"
PINS = {
    "paired": "ca1bb8e04a178e67cac789bc23d33adb0d2cfe9d101ec13eef1c2f6a2b40ec7f",
    "native": "b00be207923112ef891210ee88986092c7e94b3241b5084bdebfc3b30b925aac",
}
PRODUCT = Path("out-j72t/target/product/j72t-port/system")
HOST = Path("out-j72t/host/linux-x86")
AAPT = HOST / "bin/aapt2"
JAVA = Path("prebuilts/jdk/jdk21/linux-x86/bin/java")
SECURITY = Path("build/make/target/product/security")
FOLDER = "/system/product/overlay"
LABEL = b"u:object_r:system_file:s0\0"
NS = "{http://schemas.android.com/apk/res/android}"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(image, command):
    return subprocess.check_output(["debugfs", "-R", command, image], stderr=subprocess.DEVNULL)


def build(folder, tmp):
    name = "J72tTabHome" + folder.name
    manifest = folder / "AndroidManifest.xml"
    root = ET.parse(manifest).getroot()
    target = root.find("overlay").attrib[NS + "targetPackage"]
    if root.find("application").get(NS + "hasCode") != "false" or root.find("overlay").get(NS + "isStatic") != "true":
        raise ValueError(f"Invalid static overlay {name}")
    if target == "com.android.documentsui":
        # DocumentsUI is the one target in this image with an explicit resource allowlist.
        policy = subprocess.check_output([AAPT, "dump", "overlayable",
                                          PRODUCT / "priv-app/DocumentsUI/DocumentsUI.apk"], text=True)
        group = root.find("overlay").get(NS + "targetName")
        if group != "DocumentsUICustomization" or f'name="{group}"' not in policy:
            raise ValueError("Missing DocumentsUI customization policy")
        allowed = set()
        active = permitted = False
        for line in map(str.strip, policy.splitlines()):
            if line.startswith("name="):
                active, permitted = line.startswith(f'name="{group}"'), False
            elif line.startswith("policies="):
                permitted = "product" in line.split('"')[1].split("|")
            elif active and permitted:
                allowed.add(line)
        for xml in (folder / "res").glob("*/*"):
            if not xml.parent.name.startswith("values") or any(
                    f"{item.tag}/{item.get('name')}" not in allowed for item in ET.parse(xml).getroot()):
                raise ValueError(f"Files overlay requests unsupported resources in {xml}")
    compiled, unsigned, apk = (tmp / (name + suffix) for suffix in (".zip", ".unsigned", ".apk"))
    subprocess.run([AAPT, "compile", "--dir", folder / "res", "-o", compiled], check=True)
    subprocess.run([AAPT, "link", "--manifest", manifest, "-I", PRODUCT / "framework/framework-res.apk",
                    "--auto-add-overlay", "--no-resource-removal", "--no-resource-deduping",
                    "-o", unsigned, compiled], check=True)
    subprocess.run([JAVA, f"-Djava.library.path={HOST}/lib64", "-jar", HOST / "framework/signapk.jar",
                    SECURITY / "platform.x509.pem", SECURITY / "platform.pk8", unsigned, apk], check=True)
    with zipfile.ZipFile(apk) as z:
        if z.testzip() or any(x.endswith((".dex", ".so")) for x in z.namelist()):
            raise ValueError(f"Unexpected executable or corrupt file in {apk.name}")
    if subprocess.check_output([AAPT, "dump", "packagename", apk], text=True).strip() != root.get("package"):
        raise ValueError(f"Package mismatch in {apk.name}")
    print(name, target, apk.stat().st_size, flush=True)
    return apk


def install(image, tmp, packages):
    existing = f"{FOLDER}/CompanionDeviceManager__tablet__auto_generated_characteristics_rro.apk"
    if read(image, f"ea_get -f /dev/stdout {existing} security.selinux") != LABEL:
        raise ValueError("Unexpected product overlay context")
    (tmp / "label").write_bytes(LABEL)
    commands = []
    for apk in packages:
        dest = f"{FOLDER}/{apk.name}"
        commands.extend([f"write {apk.name} {dest}", f"sif {dest} uid 0", f"sif {dest} gid 0",
                         f"sif {dest} mode 0100644", f"ea_set -f label {dest} security.selinux"])
    subprocess.run(["debugfs", "-w", "-f", "-", image], input="\n".join(commands) + "\n",
                   text=True, check=True, cwd=tmp, stdout=subprocess.DEVNULL)
    for apk in packages:
        dest = f"{FOLDER}/{apk.name}"
        stats = read(image, "stat " + dest).split()
        if (read(image, f"ea_get -f /dev/stdout {dest} security.selinux") != LABEL
                or read(image, "cat " + dest) != apk.read_bytes()
                or any(stats[stats.index(k) + 1] != v for k, v in
                       [(b"Mode:", b"0644"), (b"User:", b"0"), (b"Group:", b"0")])):
            raise ValueError(f"Bad metadata or bytes at {dest}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=PINS)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    os.environ["E2FSPROGS_FAKE_TIME"] = "1798153200"
    out = args.destination.resolve()
    out.mkdir(mode=0o700, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        tmp = Path(temp)
        dirs = sorted(m.parent for m in ROOT.glob("*/AndroidManifest.xml"))
        names = {"J72tTabHome" + item.name for item in dirs}
        for config in (ROOT / "Android.bp", ROOT.parent / "j72t_ui.mk"):
            if not names or set(re.findall(r"J72tTabHome\w+", config.read_text())) != names:
                raise ValueError(f"Inconsistent overlay list in {config}")
        image = tmp / "system.img"
        if not args.source.is_file():
            raise ValueError("Expected regular input image")
        shutil.copyfile(args.source, image)
        if digest(image) != PINS[args.profile]:
            raise ValueError(f"Expected pinned {args.profile} system.img")
        subprocess.run(["e2fsck", "-fn", image], check=True)
        if args.profile == "paired":
            # VM software graphics only. Task and activity snapshots can create
            # a hardware bitmap inside system_server, where JIT is forbidden.
            framework = tmp / "Framework"
            shutil.copytree(ROOT / "Framework", framework)
            (framework / "res/values/emulation.xml").write_text(
                '<resources><bool name="config_disableTaskSnapshots">true</bool></resources>\n')
            dirs[dirs.index(ROOT / "Framework")] = framework
        install(image, tmp, [build(folder, tmp) for folder in dirs])
        subprocess.run(["e2fsck", "-fn", image], check=True)
        checksum = digest(image)
        (out / "SHA256SUMS").write_text(f"{checksum}  system.img\n")
        image.rename(out / "system.img")
        print(args.profile, checksum, out / "system.img")


if __name__ == "__main__":
    main()
