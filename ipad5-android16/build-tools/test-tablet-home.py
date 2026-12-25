"""Test Launcher3 placement and verify the actual native and VM overlay APKs."""
import argparse
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

build = runpy.run_path(str(Path(__file__).with_name("build-tablet-home.py")))
root = build["ROOT"]
read = build["read"]
aapt = build["AAPT"]
ns = "{http://schemas.android.com/apk/res-auto/com.android.launcher3}"


def layout():
    xml = ET.parse(root / "Launcher/res/xml/default_workspace_6x5.xml")
    occupied = {(0, 0), (1, 0), (2, 0)}
    dock = set()
    components = {}
    for item in xml.getroot():
        package = item.attrib[ns + "packageName"]
        cls = item.attrib[ns + "className"]
        components.setdefault(package, []).append((item.tag, cls))
        x, y, screen = [int(item.attrib[ns + key]) for key in ("x", "y", "screen")]
        if item.get(ns + "container") == "-101":
            if x != screen or y or screen in dock:
                raise ValueError(f"Bad dock position for {cls}")
            dock.add(screen)
            continue
        if y < 0:
            y += 5
        w, h = [int(item.get(ns + key, 1)) for key in ("spanX", "spanY")]
        cells = {(c, r) for c in range(x, x + w) for r in range(y, y + h)}
        if screen or not cells or occupied & cells or x < 0 or y < 0 or x+w > 6 or y+h > 5:
            raise ValueError(f"Invalid placement for {cls}")
        occupied.update(cells)
    if dock != set(range(5)) or len(components) != 8:
        raise ValueError("Expected five visible dock positions, two shortcuts and the clock")
    return components


def verify(image, vm, tmp):
    modules = sorted(root.glob("*/AndroidManifest.xml"))
    if len(modules) != 12:
        raise ValueError("Expected twelve overlays")
    for manifest in modules:
        name = "J72tTabHome" + manifest.parent.name + ".apk"
        apk = tmp / name
        apk.write_bytes(read(image, "cat " + build["FOLDER"] + "/" + name))
        if subprocess.check_output([aapt, "dump", "packagename", apk], text=True).strip() != ET.parse(manifest).getroot().get("package"):
            raise ValueError(f"Package mismatch in {name}")
        if manifest.parent.name == "Framework":
            res = subprocess.check_output([aapt, "dump", "resources", apk], text=True)
            if ("bool/config_disableTaskSnapshots" in res) != vm or "drawable/default_wallpaper" not in res:
                raise ValueError("Wrong device profile")
        if manifest.parent.name == "Launcher":
            with zipfile.ZipFile(apk) as archive:
                if [p for p in archive.namelist() if "default_workspace" in p] != ["res/xml/default_workspace_6x5.xml"]:
                    raise ValueError("Unexpected launcher override")
        if manifest.parent.name == "Search":
            res = subprocess.check_output([aapt, "dump", "resources", apk], text=True)
            if not re.search(r"\(sw600dp[^)]*\).*search_widget.xml", res):
                raise ValueError("Missing tablet override for the legacy xlarge search widget")
    for pkg, items in layout().items():
        apk = tmp / (pkg + ".apk")
        paths = {"com.android.contacts": "product/priv-app/Contacts",
                 "com.android.calendar": "product/app/Calendar",
                 "com.android.camera2": "product/app/Camera2",
                 "com.android.deskclock": "product/app/DeskClock",
                 "com.android.documentsui": "priv-app/DocumentsUI",
                 "com.android.gallery3d": "product/app/Gallery2",
                 "com.android.settings": "system_ext/priv-app/Settings",
                 "org.chromium.webview_shell": "product/app/Browser2"}
        path = paths[pkg]
        apk.write_bytes(read(image, f"cat /system/{path}/{Path(path).name}.apk"))
        package = subprocess.check_output([aapt, "dump", "packagename", apk], text=True).strip()
        if package != pkg:
            raise ValueError(f"Missing target {pkg}")
        xml = subprocess.check_output([aapt, "dump", "xmltree", "--file", "AndroidManifest.xml", apk], text=True)
        for kind, cls in items:
            tag = "receiver" if kind == "appwidget" else "activity(?:-alias)?"
            blocks = re.split(r"(?m)(?=^ +E: (?:activity(?:-alias)?|receiver|service|provider) )", xml)
            marker = "android.appwidget.action.APPWIDGET_UPDATE" if kind == "appwidget" else "android.intent.category.LAUNCHER"
            if not any(re.match(rf"^ +E: {tag} ", block) and marker in block
                       and re.search(rf'android:name\([^)]*\)="{re.escape(cls)}"', block) for block in blocks):
                raise ValueError(f"Missing {kind} {cls}")
    print("PASS", image, "12 overlays, 5 dock slots, 7 launch targets, clock provider and snapshot profile")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("vm", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as scratch:
        verify(args.native, False, Path(scratch))
        verify(args.vm, True, Path(scratch))
