#!/usr/bin/env python3
"""Test tablet321 publication on a fresh, disposable loop-mounted FAT image.

The caller creates the empty 512 MiB FAT image and mounts it at ./volume in
/dev/shm/j72t-bootcopy-*. No physical disk or live iPad is accessed.
"""
import hashlib
import io
import os
from pathlib import Path
import runpy
import subprocess
import sys
import uuid
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
WORK = Path.cwd()
VOLUME = WORK / "volume"
IMAGE = WORK / "copy.fat"
NAMES = ("linux", "initrd", "s8003-j72t.dtb", "images.sha256", "required-args.txt", "HOST-ONLY.txt")


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def mount_field(field):
    return subprocess.check_output(["findmnt", "-nro", field, VOLUME], text=True).strip()


def main(trial, profile="tablet321"):
    check(profile in ("tablet321", "prime-diagnostic", "display-diagnostic", "layers-diagnostic",
                      "yuv-diagnostic", "search-diagnostic", "startup-diagnostic", "preopt-diagnostic",
                      "panel-diagnostic", "revalidate-diagnostic", "bands-diagnostic", "shade-diagnostic", "lift-diagnostic", "fade-diagnostic", "rows-diagnostic", "workspace-diagnostic", "opaque-diagnostic", "flat-fade-diagnostic", "restore-diagnostic", "bar-blend-diagnostic", "scroll-tiles-diagnostic", "launch-rows-diagnostic"),
          "Unknown test profile")
    check(os.geteuid() != 0 and WORK.parent == Path("/dev/shm")
          and WORK.name.startswith("j72t-bootcopy-") and WORK.resolve() == WORK,
          "Expected an unprivileged disposable workspace")
    check(IMAGE.is_file() and not IMAGE.is_symlink() and IMAGE.stat().st_size == 512 << 20,
          "Expected disposable FAT image")
    check(VOLUME.is_mount() and mount_field("FSTYPE") == "vfat", "Expected mounted FAT image")
    source = mount_field("SOURCE")
    check(source.startswith("/dev/loop") and
          Path("/sys/block", Path(source).name, "loop/backing_file").read_text().strip() == str(IMAGE),
          "Mount is not backed by the disposable image")
    check(not any(VOLUME.iterdir()), "Expected an empty disposable filesystem")
    plan = runpy.run_path(str(HERE / "plan-tablet321-entry.py"))
    check(plan["digest"](WORK / "boot_reader.py") == plan["READER_SHA256"], "Unexpected reader")
    app = runpy.run_path(str(HERE / "orchard-panel-entry.py"))
    reader = app["r"]
    listing = (trial / "SHA256SUMS").read_bytes()
    check(hashlib.sha256(listing).hexdigest() == app["LAUNCH_PROFILES"][profile][0], "Unexpected trial")
    rows = [line.split("  ") for line in listing.decode("ascii").splitlines()]
    check(tuple(name for _, name in rows) == NAMES, "Unexpected trial inventory")
    chunks = []
    for pin, name in rows:
        path = trial / name
        check(path.is_file() and not path.is_symlink(), "Missing regular trial file")
        data = path.read_bytes()
        check(hashlib.sha256(data).hexdigest() == pin, "Changed trial payload")
        chunks.append(data)
    stream = listing + b"".join(chunks)
    files = app["read_launch"](io.BytesIO(stream), profile)
    try:
        app["read_launch"](io.BytesIO(stream), "launch104")
    except RuntimeError:
        pass
    else:
        raise RuntimeError("Trial accepted as launch104")
    root = str(uuid.UUID(int=1))  # synthetic, never the iPad's root
    tag, blobs, entry_text = app["launch_files"](files, root, profile)
    if profile == "tablet321":
        check(tag == plan["TAG"] and entry_text == plan["make_entry"](root, files["required-args.txt"].decode("ascii")),
              "Writer does not match independently checked tablet321 entry")
        plan["validate_entry"](reader, root, entry_text, {Path(k).name: len(v) for k, v in blobs.items()})
    else:
        expected = {"prime-diagnostic": ("dev-j72t-android-e0e202e8", "PRIME diagnostic trial"),
                    "display-diagnostic": ("dev-j72t-android-f11dd516", "display diagnostic trial"),
                    "layers-diagnostic": ("dev-j72t-android-45d20036", "layers diagnostic trial"),
                    "yuv-diagnostic": ("dev-j72t-android-642b5692", "YUV diagnostic trial"),
                    "search-diagnostic": ("dev-j72t-android-53f868ed", "search diagnostic trial"),
                    "startup-diagnostic": ("dev-j72t-android-8fb2d503", "startup diagnostic trial"),
                    "preopt-diagnostic": ("dev-j72t-android-ac2ad69a", "preopt diagnostic trial"),
                    "panel-diagnostic": ("dev-j72t-android-6e61bb14", "panel diagnostic trial"),
                    "revalidate-diagnostic": ("dev-j72t-android-bbb83152", "display revalidation trial"),
                    "bands-diagnostic": ("dev-j72t-android-438bfb88", "dual CPU display trial"),
                    "shade-diagnostic": ("dev-j72t-android-527ba329", "lock screen display trial"),
                    "opaque-diagnostic": ("dev-j72t-android-9f83a61d", "opaque taskbar display trial"),
                    "scroll-tiles-diagnostic": ("dev-j72t-android-1c95d6bb", "scroll tile display trial"),
                    "launch-rows-diagnostic": ("dev-j72t-android-b0fac37a", "launch row display trial"),
                    "bar-blend-diagnostic": ("dev-j72t-android-aae2c13d", "status and taskbar display trial"),
                    "restore-diagnostic": ("dev-j72t-android-a3bfeee3", "app restore display trial"),
                    "flat-fade-diagnostic": ("dev-j72t-android-51b0adcf", "repeated-row display trial"),
                    "workspace-diagnostic": ("dev-j72t-android-2168a955", "workspace background trial"),
                    "rows-diagnostic": ("dev-j72t-android-ee40d88b", "scanline Home display trial"),
                    "fade-diagnostic": ("dev-j72t-android-d159db81", "short splash display trial"),
                    "lift-diagnostic": ("dev-j72t-android-44260bc1", "raised taskbar display trial")}[profile]
        check(tag == expected[0] and expected[1] in entry_text, "Wrong diagnostic entry")
    changed = dict(files)
    changed["initrd"] = changed["initrd"][:-1] + bytes([changed["initrd"][-1] ^ 1])
    try:
        app["launch_files"](changed, root, profile)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("Changed trial payload accepted")

    # These tiny placeholder files are only a synthetic pre-existing entry.
    old = "omarchy-a-offline"
    (VOLUME / old).mkdir()
    (VOLUME / "loader" / "entries").mkdir(parents=True)
    for name in ("linux", "initrd", plan["BOARD"]):
        (VOLUME / old / name).write_bytes(b"synthetic payload\n")
    (VOLUME / "loader" / "loader.conf").write_text("default omarchy-a-*\n")
    title = entry_text.splitlines()[0]
    check(title.startswith("title Android 16 J72t "), "Unexpected Android title")
    original_entry = entry_text.replace(tag, old).replace(title, "title Synthetic Omarchy", 1)
    (VOLUME / "loader" / "entries" / (old + ".conf")).write_text(original_entry)

    def inspect(expect_new):
        subprocess.run(["sync", "-f", VOLUME], check=True)
        with IMAGE.open("rb") as disk:
            disk_reader = reader["Disk"](lambda n: os.pread(disk.fileno(), 4096, n * 4096))
            part = reader["Partition"](1, reader["XBOOTLDR"], uuid.UUID(int=2), 0,
                                       IMAGE.stat().st_size // 4096 - 1, "synthetic")
            fat = reader["Fat32"](disk_reader, part)
            _, cluster, _ = fat.lookup("/loader/entries")
            names = [name for name, (directory, _, _) in fat.listdir(cluster).items()
                     if not directory and name.endswith(".conf")]
            entries = []
            for name in names:
                text = fat.read_file("/loader/entries/" + name, 65536).decode()
                entry = reader["parse_entry"](name[:-5], text)
                reader["validate"](entry, fat, {root}, plan["BOARD"])
                check(not entry.problems, "Reader rejected FAT entry")
                entries.append(entry)
            check({e.id for e in entries} == ({old, tag} if expect_new else {old}), "Unexpected entries")
            check(reader["default_entry"](reader["sort_entries"](entries), reader["loader_default"](fat)).id == old,
                  "Synthetic default changed")
            if expect_new:
                check(fat.read_file(f"/loader/entries/{tag}.conf", 65536) == entry_text.encode(), "Entry mismatch")
                for path, body in blobs.items():
                    check(fat.read_file(path, len(body)) == body, "Payload mismatch")

    def inventory():
        return {str(p.relative_to(VOLUME)): hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
                for p in VOLUME.rglob("*")}

    inspect(False)
    before = inventory()
    publish = app["publish_launch"]
    for failure in range(5):
        def fail():
            raise OSError("injected")
        try:
            with patch.object(os, "fsync", side_effect=[None] * failure + [OSError("injected")]):
                publish(VOLUME, files, root, fail, profile)
        except OSError as exc:
            check(str(exc) == "injected", "Unexpected failure")
        else:
            raise RuntimeError("Missing injected failure")
        check(inventory() == before, "Rollback changed synthetic files")
        inspect(False)
    print("PASS rollback across four writes and post-publication validation")
    publish(VOLUME, files, root, lambda: inspect(True), profile)
    after = inventory()
    check(all(after.get(name) == value for name, value in before.items()), "Existing synthetic files changed")
    try:
        publish(VOLUME, files, root, lambda: None, profile)
    except RuntimeError as exc:
        check(str(exc) == "Launch path occupied", "Unexpected collision result")
    else:
        raise RuntimeError("Collision accepted")
    check(inventory() == after, "Collision changed synthetic files")
    inspect(True)
    print(f"PASS bound {profile} reader and writer; mixed profile and changed initrd rejected")
    print(f"PASS {profile} payload bytes, entry, collision rejection and synthetic Omarchy default")
    print("LIMIT: disposable FAT only; live iPad storage and recovery remain untested")


if __name__ == "__main__":
    args = sys.argv[1:]
    profile = ("prime-diagnostic" if args[:1] == ["--prime-diagnostic"] else
               "display-diagnostic" if args[:1] == ["--display-diagnostic"] else
               "layers-diagnostic" if args[:1] == ["--layers-diagnostic"] else
               "yuv-diagnostic" if args[:1] == ["--yuv-diagnostic"] else
               "search-diagnostic" if args[:1] == ["--search-diagnostic"] else
               "startup-diagnostic" if args[:1] == ["--startup-diagnostic"] else
               "preopt-diagnostic" if args[:1] == ["--preopt-diagnostic"] else
               "panel-diagnostic" if args[:1] == ["--panel-diagnostic"] else
               "scroll-tiles-diagnostic" if args[:1] == ["--scroll-tiles-diagnostic"] else
               "launch-rows-diagnostic" if args[:1] == ["--launch-rows-diagnostic"] else
               "bar-blend-diagnostic" if args[:1] == ["--bar-blend-diagnostic"] else
               "restore-diagnostic" if args[:1] == ["--restore-diagnostic"] else
               "flat-fade-diagnostic" if args[:1] == ["--flat-fade-diagnostic"] else
               "opaque-diagnostic" if args[:1] == ["--opaque-diagnostic"] else
               "workspace-diagnostic" if args[:1] == ["--workspace-diagnostic"] else
               "rows-diagnostic" if args[:1] == ["--rows-diagnostic"] else
               "fade-diagnostic" if args[:1] == ["--fade-diagnostic"] else
               "lift-diagnostic" if args[:1] == ["--lift-diagnostic"] else
               "shade-diagnostic" if args[:1] == ["--shade-diagnostic"] else
               "bands-diagnostic" if args[:1] == ["--bands-diagnostic"] else
               "revalidate-diagnostic" if args[:1] == ["--revalidate-diagnostic"] else "tablet321")
    if profile != "tablet321":
        args = args[1:]
    if len(args) != 1:
        raise SystemExit("Expected [--prime-diagnostic|--display-diagnostic|--layers-diagnostic|--yuv-diagnostic|--search-diagnostic|--startup-diagnostic|--preopt-diagnostic|--panel-diagnostic|--revalidate-diagnostic|--bands-diagnostic|--shade-diagnostic|--lift-diagnostic|--fade-diagnostic|--rows-diagnostic|--workspace-diagnostic|--opaque-diagnostic|--flat-fade-diagnostic|--restore-diagnostic|--bar-blend-diagnostic|--scroll-tiles-diagnostic|--launch-rows-diagnostic] TRIAL")
    main(Path(args[0]).resolve(strict=True), profile)
