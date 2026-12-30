"""Build a private VM add-on from a verified Launcher3 Canvas trial."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import zipfile

here = Path(__file__).resolve().parent
style = runpy.run_path(str(here / "h4-tablet-style.py"))
apps = runpy.run_path(str(here / "report-h4-apps.py"))


def verified_runs(paths, static=False, app_canvas=False):
    if app_canvas and not static:
        raise ValueError("App Canvas requires the static progress layout")
    if len(paths) < 3:
        raise ValueError("Supply at least three completed fresh guest logs")
    guests = set()
    runs = []
    for path in paths:
        text = path.read_text()
        guest, profile, home, actions = apps["read"](text)
        expected = "tablet-canvas-static" if static else "tablet-canvas"
        if app_canvas:
            expected = "tablet-canvas-apps"
        if profile != expected or guest in guests:
            raise ValueError("Repeated guest or wrong launcher profile")
        guests.add(guest)
        drawer = apps["drawer_time"](text, home, actions)
        if drawer is None or drawer >= 30 or home >= 30 or any(v is None for v in actions.values()):
            raise ValueError("Incomplete navigation or missed deadline")
        boot, display, _, launcher = apps["startup"](text)
        runs.append(dict(boot_completed_s=boot, launcher_duration_ms=launcher,
                         launcher_displayed_s=display, home_s=home, drawer_open_s=round(drawer, 4),
                         actions_ms=actions))
    return runs


def series(directory):
    # Consume a whole numbered runner directory, including timing misses.
    logs = list(directory.glob("guest-*.log"))
    ordered = [directory / f"guest-{i}.log" for i in range(1, len(logs) + 1)]
    if set(ordered) != set(logs) or any(not p.is_file() or p.is_symlink() for p in ordered):
        raise ValueError("Incomplete or unexpected guest log sequence")
    return ordered


def package(folder, output, directory, layout=None, app_bundle=None):
    # Inventory returns the exact reviewed bytes. Do not recopy a path
    # after validating it. Keep guest names, paths and raw captures private.
    inputs = style["canvas_inventory"](folder.absolute())
    entries = {"bundle/" + Path(name).name: data for name, (_, data) in inputs.items()}
    if layout is not None:
        stage = runpy.run_path(str(here / "staged-software-display.py"))
        entries["progress/J72tVmfallback.apk"] = stage["static_progress_apk"](layout)
    runs = verified_runs(series(directory), layout is not None, app_bundle is not None)
    if app_bundle is not None:
        app = runpy.run_path(str(here / "h4-app-canvas.py"))
        entries.update({"apps/" + name + ".apk": data
                        for name, data in app["inventory"](app_bundle.absolute()).items()})
    entries["trials.json"] = (json.dumps(runs, indent=2, sort_keys=True) + "\n").encode()
    entries["README.md"] = (here / "tablet-style" / "CANVAS.md").read_bytes()
    entries["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(entries.items())).encode()
    with output.open("xb") as stream, zipfile.ZipFile(stream, "w") as archive:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo(name, (2009, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(output) as archive:
        if sorted(archive.namelist()) != sorted(entries) or any(
                archive.read(name) != payload for name, payload in entries.items()):
            raise ValueError("VM package verification failed")
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("new_zip", type=Path)
    parser.add_argument("log_directory", type=Path)
    parser.add_argument("--static-progress", type=Path)
    parser.add_argument("--apps", type=Path)
    a = parser.parse_args()
    package(a.bundle, a.new_zip, a.log_directory, a.static_progress, a.apps)
