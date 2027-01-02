"""Build the private, host-only J72t keyboard and search trial from the YUV archive."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import stat
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
yuv = runpy.run_path(str(HERE / "export-h4-yuv.py"))
launcher = runpy.run_path(str(HERE / "h4-press.py"))
ime = runpy.run_path(str(HERE / "h4-latinime.py"))
package = yuv["package"]
images = package["IMAGES"]
check, sha = package["require"], package["sha"]
PREFIX = "j72t-search-diagnostic/"
SYSTEM = "5d470d18b08adfb3c90b588e2aebe1cbba15552ffaa479c6583df8c5a6c09a77"
INITRD = "53f868ed313fb80a3341cb21be6d29b00a156bb960b94d37c31738ce95022677"
PREINIT = "113cee1b7e0016bd16e6c3dd80093381c7385a679a6998e3122ac11beff0ac47"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + package["VENDOR"][:8]


def inventory():
    specs = yuv["inventory"]()
    specs["pair/system.img"] = (specs["pair/system.img"][0], SYSTEM)
    specs["trial/initrd"] = (14934883, INITRD)
    specs["trial/images.sha256"] = (
        154, "8e20ab0a9f48590323a875a138861c6a59ea03c42e5c21a2c505c08ffdfe7b77")
    specs["trial/SHA256SUMS"] = (
        470, "0eca65f4d6223be0ab2bf1be0678bd1279384d556275f71f881c69fa500d3bd4")
    return specs


def check_trial(trial, original=None, *, system=SYSTEM, initrd=INITRD, preinit=PREINIT, stage=STAGE,
                vendor=package["VENDOR"]):
    tablet = package["TABLET"]
    pair, files, _ = tablet["c"]["verify_inputs"](
        trial["linux"], trial["initrd"], tablet["dual"]["KERNEL"], initrd)
    check(pair == {"system.img": system, "vendor.img": vendor}
          and files["images.sha256"] == trial["images.sha256"], "Wrong device image binding")
    check(sha(files["j72t-preinit"]) == preinit and files["j72t-preinit"].count(stage.encode()) == 4,
          "Unexpected staging or mount logic")
    if original is not None:
        check(files == original, "Unexpected recovery payload change")
    listing = "".join(f"{sha(trial[n])}  {n}\n" for n in package["TRIAL_NAMES"]).encode()
    check(listing == trial["SHA256SUMS"], "Wrong trial checksums")


def rebind(trial, *, prior=package, system=SYSTEM, stage=STAGE, validate=check_trial, vendor=package["VENDOR"]):
    tablet = package["TABLET"]
    pair, files, _ = tablet["c"]["verify_inputs"](
        trial["linux"], trial["initrd"], tablet["dual"]["KERNEL"], prior["INITRD"])
    prior_vendor = prior.get("VENDOR", package["VENDOR"])
    check(pair == {"system.img": prior["SYSTEM"], "vendor.img": prior_vendor}
          and files["images.sha256"] == trial["images.sha256"]
          and sha(files["j72t-preinit"]) == prior["PREINIT"], "Wrong original binding")
    edits = {"j72t-preinit": files["j72t-preinit"].replace(prior["STAGE"].encode(), stage.encode()),
             "images.sha256": trial["images.sha256"].replace(prior["SYSTEM"].encode(), system.encode())
                              .replace(prior_vendor.encode(), vendor.encode())}
    trial["images.sha256"] = edits["images.sha256"]
    trial["initrd"] = tablet["dual"]["merge"]["replace"](gzip.decompress(trial["initrd"]), edits)
    trial["SHA256SUMS"] = "".join(f"{sha(trial[n])}  {n}\n" for n in package["TRIAL_NAMES"]).encode()
    validate(trial, {**files, **edits})


def changes(home, keyboard):
    updates = launcher["inventory"](home, search=True, guard=True)
    check(keyboard.is_dir() and not keyboard.is_symlink()
          and {p.name for p in keyboard.iterdir()} == set(ime["FILES"]), "Unexpected LatinIME bundle")
    old = {"LatinIME.apk": ime["BASE"],
           "oat/arm64/LatinIME.odex": "0a17c04504ce2ca3aea2d4013725c1e3d4fb3762029592e72ea0b4dfa27c18b6",
           "oat/arm64/LatinIME.vdex": "a0af8c82310cff92aa0e6ad8a93c61ff77731a08e1ec744f8075c253e8a4da77"}
    for path, pin in old.items():
        file = keyboard / Path(path).name
        check(file.is_file() and not file.is_symlink(), "Expected regular keyboard file")
        content = file.read_bytes()
        check(sha(content) == ime["FILES"][file.name], "Untested keyboard file")
        updates["/system/product/app/LatinIME/" + path] = (pin, content)
    return updates


def verify(archive, *, prefix=PREFIX, inventory=inventory, validate=check_trial):
    with zipfile.ZipFile(archive) as source:
        specs = inventory()
        check(source.namelist() == [prefix + n for n in specs], "Unexpected archive inventory")
        trial = {}
        for name, (size, pin) in specs.items():
            info = source.getinfo(prefix + name)
            check(stat.S_ISREG(info.external_attr >> 16) and info.file_size == size,
                  "Wrong member type or size")
            with source.open(info) as stream:
                if name.startswith("trial/"):
                    content = stream.read()
                    trial[Path(name).name] = content
                    found = sha(content)
                else:
                    found = hashlib.file_digest(stream, "sha256").hexdigest()
                check(found == pin, "Unexpected archive member " + name)
        validate(trial)
    print("PASS all nine device files, boot checksums and J72t image bindings")
    print("LIMIT host-only candidate. No physical display, recovery or boot timing verified.")


def build(source, home, keyboard, output):
    check(not os.path.lexists(output) and output.parent.is_dir(), "Expected unused output path")
    assemble(source, output, changes(home, keyboard), prior=yuv, prefix=PREFIX,
             inventory=inventory, rebind=rebind, verify=verify)


def assemble(source, output, updates, *, prior, prefix, inventory, rebind, verify, edit_pair=None):
    """Check the prior archive and publish a new, separately bound image pair."""
    check(not os.path.lexists(output) and output.parent.is_dir(), "Expected unused output path")
    check(shutil.disk_usage("/dev/shm").free > 2 << 30, "Need 2 GiB of scratch space")
    with tempfile.TemporaryDirectory(dir="/dev/shm") as tmp, \
            tempfile.TemporaryDirectory(dir=output.parent) as partial, zipfile.ZipFile(source) as old:
        # Read only known paths from the source and verify every member before edits.
        specs = prior["inventory"]()
        check(old.namelist() == [prior["PREFIX"] + n for n in specs], "Wrong source layout")
        root = Path(tmp)
        for name, (size, pin) in specs.items():
            info = old.getinfo(prior["PREFIX"] + name)
            check(info.file_size == size and stat.S_ISREG(info.external_attr >> 16), "Wrong source type")
            file = root / name
            file.parent.mkdir(exist_ok=True)
            with old.open(info) as src, file.open("xb") as dest:
                shutil.copyfileobj(src, dest, 4 << 20)
            check(images["digest"](file) == pin, "Wrong input " + name)
        system = root / "pair/system.img"
        for path, (pin, content) in updates.items():
            images["update"](system, path, "system_file", pin, lambda _, body=content: body)
        vendor = root / "pair/vendor.img"
        if edit_pair is not None:
            edit_pair(system, vendor)
        for image in (system, vendor):
            check(images["digest"](image) == inventory()["pair/" + image.name][1], "Unexpected patched image")
            subprocess.run(["e2fsck", "-fn", image], check=True, capture_output=True)
        trial = {file.name: file.read_bytes() for file in (root / "trial").iterdir()}
        rebind(trial)
        for name in ("initrd", "images.sha256", "SHA256SUMS"):
            (root / "trial" / name).write_bytes(trial[name])
        target = Path(partial) / "candidate.zip"
        with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as out:
            for name in inventory():
                info = zipfile.ZipInfo(prefix + name, date_time=(2027, 1, 1, 0, 0, 0))
                info.external_attr = (stat.S_IFREG | 0o400) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                with (root / name).open("rb") as src, out.open(info, "w", force_zip64=True) as dest:
                    shutil.copyfileobj(src, dest, 4 << 20)
        verify(target)
        with target.open("rb") as f:
            os.fsync(f.fileno())
        os.link(target, output)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("build")
    for name in ("source", "home", "keyboard", "output"):
        create.add_argument(name, type=Path)
    modes.add_parser("verify").add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.source, args.home.absolute(), args.keyboard, args.output)
    else:
        verify(args.archive)
